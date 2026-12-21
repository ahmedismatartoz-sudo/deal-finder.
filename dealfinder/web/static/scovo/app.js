/* Scovo — sito per commercianti, pensato per il telefono.
   Una pagina sola: Affari, scheda auto, Vendi, Ricambi, Profilo. Dati dalle API /api/... */
"use strict";

/* ---------- utilità ---------- */
const $app = document.getElementById("app");
const store = {
  get(k, d) { try { const v = localStorage.getItem("scovo." + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem("scovo." + k, JSON.stringify(v)); } catch (e) {} },
  del(k) { try { localStorage.removeItem("scovo." + k); } catch (e) {} }
};
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num = n => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
const eur = n => num(n) + " €";
const cap = t => t ? t.charAt(0).toUpperCase() + t.slice(1) : t;
const plateOk = t => /^[A-Z]{2}\d{3}[A-Z]{2}$/.test(t);
const plateFix = t => String(t || "").toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 7);

const LOGO = (size, bg = "var(--tag)", fg = "var(--tag-ink)") => `<svg class="logo" width="${size}" height="${size}" viewBox="0 0 48 48" aria-hidden="true"><rect width="48" height="48" rx="13" fill="${bg}"/><circle cx="21" cy="21" r="10.5" fill="none" stroke="${fg}" stroke-width="4.2"/><path d="M29 29l8.5 8.5" stroke="${fg}" stroke-width="4.6" stroke-linecap="round"/><text x="21" y="26.2" text-anchor="middle" font-family="Barlow Semi Condensed, Arial, sans-serif" font-weight="800" font-size="15" fill="${fg}">€</text></svg>`;
const CAR_SVG = '<svg viewBox="0 0 72 40" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M6 28h60v-6l-8-3-8-9H24l-9 9-9 3z"/><circle cx="20" cy="30" r="5"/><circle cx="52" cy="30" r="5"/></svg>';
const ICON = {
  back: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m15 18-6-6 6-6"/></svg>',
  next: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 18 6-6-6-6"/></svg>',
  filter: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M3 6h18M6 12h12M10 18h4"/></svg>',
  refresh: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/></svg>',
  chat: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
  phone: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.7a2 2 0 0 1-.5 2.1L8 9.8a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.7.7a2 2 0 0 1 1.7 2z"/></svg>',
  cal: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4"/></svg>',
  eye: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7z"/><circle cx="12" cy="12" r="3"/></svg>',
  search: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
  sliders: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/></svg>',
  pin: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>',
  lock: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="3"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>',
  cardp: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="3"/><path d="M3 10h18M7 15h4"/></svg>',
  build: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 21V7l8-4 8 4v14"/><path d="M9 21v-5h6v5M9 10h.01M15 10h.01"/></svg>',
  info: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></svg>',
  shield: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3 5 6v6c0 4.5 3 7.5 7 9 4-1.5 7-4.5 7-9V6z"/></svg>',
  doc: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M10 13h6M10 17h6"/></svg>',
  out: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 17l-5-5 5-5M5 12h11"/></svg>',
  gear: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19 12a7 7 0 0 0-.1-1.2l2-1.6-2-3.4-2.4 1a7 7 0 0 0-2-1.2L14 3h-4l-.5 2.6a7 7 0 0 0-2 1.2l-2.4-1-2 3.4 2 1.6A7 7 0 0 0 5 12c0 .4 0 .8.1 1.2l-2 1.6 2 3.4 2.4-1a7 7 0 0 0 2 1.2L10 21h4l.5-2.6a7 7 0 0 0 2-1.2l2.4 1 2-3.4-2-1.6c.1-.4.1-.8.1-1.2z"/></svg>',
  spark: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/></svg>',
  quote: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 7h4v4c0 3-1.5 5-4 6M14 7h4v4c0 3-1.5 5-4 6"/></svg>',
  x: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>',
  camera: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7h3l2-3h8l2 3h3v13H3z"/><circle cx="12" cy="13" r="4"/></svg>'
};
const TABS = [["affari","Affari",'<path d="M3 12h4l3-8 4 16 3-8h4"/>'],
              ["trattare","Trattabili",'<path d="M7 11l3-3 3 2 4-4"/><path d="M3 14l4 4 3-2 3 3 3-2 5-5"/>'],
              ["incidentate","Incidentate",'<path d="M5 17h-1a1 1 0 0 1-1-1v-3l2-5h9l3 4h3a1 1 0 0 1 1 1v3a1 1 0 0 1-1 1h-1"/><circle cx="7.5" cy="17" r="1.8"/><circle cx="16.5" cy="17" r="1.8"/><path d="M12 3l-1 3 2 1-1 3"/>'],
              ["economiche","Sotto 3000",'<path d="M4 7h16v10H4z"/><circle cx="12" cy="12" r="2.5"/><path d="M7 10v4M17 10v4"/>'],
              ["vendute","Vendute",'<path d="M20 6 9 17l-5-5"/>'],
              ["supercar","Supercar",'<path d="M2 15l2-4c1-2 3-3 5-3h5c2 0 4 1 5.5 3L21 13c.6.2 1 .8 1 1.4V16a1 1 0 0 1-1 1h-1"/><path d="M4 17H3a1 1 0 0 1-1-1v-1"/><circle cx="7" cy="17" r="2"/><circle cx="17" cy="17" r="2"/><path d="M9 17h6"/>'],
              ["supercar-lombardia","Sportive e supercar",'<path d="M3 16l1.5-4.5C5.2 9.6 6.9 8.5 8.8 8.5h4.6c1.8 0 3.5.8 4.7 2.2L20 13c.9.3 1.5 1.1 1.5 2v1"/><circle cx="7.5" cy="16.5" r="2"/><circle cx="16.5" cy="16.5" r="2"/><path d="M9.5 16.5h5M12 3l.9 1.9 2.1.3-1.5 1.5.4 2.1L12 7.8l-1.9 1 .4-2.1L9 5.2l2.1-.3z"/>'],
              ["profilo","Profilo",'<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>']];
const BANDS = [
  {id:"tutti", label:"Tutti i prezzi", min:null, max:null},
  {id:"1", label:"Fino a 1.500 €", min:null, max:1500},
  {id:"2", label:"Fino a 2.000 €", min:null, max:2000},
  {id:"5", label:"2.000–5.000 €", min:2000, max:5000},
  {id:"10", label:"5.000–10.000 €", min:5000, max:10000},
  {id:"20", label:"Oltre 10.000 €", min:10000, max:null}
];

/* ---------- stato ---------- */
const RAGGIO_BASE = 100;
/* 27/11 sera: la posizione si tiene solo arrotondata (2 decimali, circa 1 km) con il nome del comune */
const r2 = x => Math.round(Number(x) * 100) / 100;
function posCarica(p){
  if (!p || typeof p !== "object") return null;
  if (p.fonte === "milano") return {fonte: "milano"};
  if (p.lat == null || p.lon == null || !isFinite(p.lat) || !isFinite(p.lon)) return null;
  return {lat: r2(p.lat), lon: r2(p.lon), comune: p.comune || "", fonte: p.fonte === "manuale" ? "manuale" : "gps"};
}
const saved = store.get("filtri", {});
const S = {
  token: store.get("token", null), user: store.get("user", null),
  route: "affari", sel: null, sheet: null, tip: store.get("tip", true),
  brands: saved.brands || [], min: saved.min || "", max: saved.max || "", stato: saved.stato || "tutte", zona: "tutte",
  /* 27/11 sera (cliente): di base le auto entro 100 km da chi guarda; 0 = "Tutte". rv:1 = scelta già fatta con il
     nuovo filtro (prima di oggi il default era "ovunque" e il valore salvato non conta) */
  raggio: saved.rv === 1 ? Number(saved.raggio) || 0 : RAGGIO_BASE, centro: "pos", modello: saved.modello || "",
  kmMin: saved.kmMin || "", kmMax: saved.kmMax || "", annoMin: saved.annoMin || "", annoMax: saved.annoMax || "", carb: saved.carb || [],
  pos: posCarica(store.get("pos", null)),
  sconto: ((saved.sv === 2 || saved.sv === 3) && saved.sconto != null) ? Number(saved.sconto) : 10, sort: "novita",   /* 24/11 (cliente): si entra SEMPRE con le auto più nuove in cima; "Più guadagno %" resta tra gli ordinamenti */
  cars: null, costs: 200, soglie: [[5000, 1500], [null, 2000]], loading: false, loadErr: "", loadedAt: 0, offline: !navigator.onLine,
  detail: {}, scroll: {}, descOpen: false, fbOpen: false
};
const V = {targa:"", km:"", note:"", cambio:"", foto:[], stato:"form", err:"", res:null};
const R = {targa:"", pezzo:"", pezzi:[], stato:"form", err:"", res:null, aperti:{}};
const L = {mode:"login", err:"", busy:false, sent:false, email:"", req:{}};

// Il token vive anche in un cookie, così le sezioni aperte come pagina (Incentivi) sanno chi sei.
function syncCookie(){
  try {
    if (S.token) document.cookie = "scovo_t=" + encodeURIComponent(S.token) + "; path=/; max-age=7776000; samesite=lax" + (location.protocol === "https:" ? "; secure" : "");
    else document.cookie = "scovo_t=; path=/; max-age=0; samesite=lax";
  } catch (e) { /* cookie non disponibili */ }
}
const perm = p => !!(S.user && (S.user.role === "admin" || (S.user.permessi || []).includes(p)));
const tabOk = id => id === "profilo" || (id === "incentivi" ? perm("incentivi") : id === "supercar" ? (!S.user || !S.user.permessi || perm("auto")) : (!S.user || !S.user.permessi || perm("auto")));
const guest = () => !S.token && !!(S.metodi && S.metodi.aperto);
const canBrowse = () => !!S.token || guest();
function saveFilters(){ store.set("filtri", {brands:S.brands, min:S.min, max:S.max, stato:S.stato, sconto:S.sconto, sv:3, sort:S.sort,
  modello:S.modello, kmMin:S.kmMin, kmMax:S.kmMax, annoMin:S.annoMin, annoMax:S.annoMax, carb:S.carb, raggio:S.raggio, rv:1}); }
function resetFilters(){ Object.assign(S, {brands:[], modello:"", min:"", max:"", kmMin:"", kmMax:"", annoMin:"", annoMax:"", carb:[], raggio:RAGGIO_BASE, stato:"tutte", zona:"tutte", bot:null}); }

/* ---------- API ---------- */
async function api(path, opts = {}) {
  const headers = {"Content-Type": "application/json"};
  if (S.token) headers.Authorization = "Bearer " + S.token;
  let res;
  try {
    res = await fetch(path, {method: opts.method || "GET", headers, body: opts.body ? JSON.stringify(opts.body) : undefined});
  } catch (e) {
    throw new Error(navigator.onLine ? "Il server non risponde, riprova tra poco" : "Sei senza connessione");
  }
  let data = null;
  try { data = await res.json(); } catch (e) {}
  // 12/11: il server rinnova il token con l'uso (90 giorni): si salva quello nuovo
  const nuovo = res.headers && res.headers.get("X-Scovo-Token");
  if (nuovo && S.token && nuovo !== S.token && headers.Authorization === "Bearer " + S.token) { S.token = nuovo; store.set("token", nuovo); syncCookie(); }
  if (res.status === 401 && S.token && !path.includes("/auth/")) { const m = (data && data.error) || "Accesso scaduto: entra di nuovo"; logout(m); throw new Error(m); }
  if (res.status === 402 && !(S.pagaStato && S.pagaStato.fase === "verifica")) { S.paywall = true; if (typeof render === "function") render({keep:true}); }
  if (!res.ok) { const e = new Error((data && (data.error || data.errore)) || "Errore " + res.status); e.data = data; e.status = res.status; throw e; }
  return data;
}

let toastT;
function toast(msg){
  let el = document.getElementById("toast");
  if (!el) { el = document.createElement("div"); el.id = "toast"; el.className = "toast"; el.setAttribute("role", "status"); document.body.appendChild(el); }
  el.textContent = msg; el.hidden = false;
  clearTimeout(toastT); toastT = setTimeout(() => { el.hidden = true; }, 2600);
}

/* ---------- conti: rivendita al X% sotto mercato e guadagno da–a ---------- */
const sezioneDi = r => r === "incidentate" || r === "economiche" || r === "supercar" || r === "trattare" ? r : "affari";
function numeri(c){
  // policy prudente (pv2): rivendita R e margine operativo arrivano già calcolati dal server, con tutti i costi
  if (c.trattare && c.pv) return {riv: c.pv.R_finale != null ? c.pv.R_finale : c.pv.R, gain: c.trattare.margine, gainMax: c.trattare.margine};
  if (c.pv) return c.pv.margine != null ? {riv: c.pv.R_finale != null ? c.pv.R_finale : c.pv.R, gain: c.pv.margine, gainMax: c.pv.margine}
                                       : {riv: 0, gain: -1e6, gainMax: -1e6};
  if (c.economica && !c.mercato) return {riv: 0, gain: -1e6, gainMax: -1e6};
  const riv = Math.round(c.mercato * (1 - S.sconto / 100));
  const base = riv - c.prezzo - S.costs;
  return {riv, gain: base - c.rip_hi, gainMax: base - c.rip_lo};
}
/* guadagno minimo per comparire, secondo il prezzo: fino a 5.000 € → 1.500, fino a 8.000 € → 2.000, fino a 12.000 € → 3.000, oltre → 4.000 */
function sogliaDi(prezzo){ const s = S.soglie.find(([lim]) => lim == null || prezzo <= lim); return s ? s[1] : 0; }
function bandId(){
  const b = BANDS.find(b => String(b.min ?? "") === S.min && String(b.max ?? "") === S.max);
  return b ? b.id : null;
}
function filtered(over){
  const s = Object.assign({}, S, over || {});
  const min = s.min === "" ? 0 : Number(s.min), max = s.max === "" ? Infinity : Number(s.max);
  const sec = s.sezione || sezioneDi(S.route), inc = sec === "incidentate", eco = sec === "economiche", sc = sec === "supercar", tr = sec === "trattare";
  return ordinaLista(Object.assign({}, s, {eco, sc}), (S.cars || []).filter(c => tr ? !!c.trattare : !c.trattare).filter(c => tr ? true : sc ? !!c.supercar : !c.supercar && (eco ? !!c.economica : (!inc && c.vetrina != null) || (!c.economica && !!c.incidentata === inc))).map(c => Object.assign({}, c, numeri(c), {_d: distKm(c)}))
    .filter(c => eco || c.pv || c.gain >= (c.soglia_min != null ? Math.min(c.soglia_min, sogliaDi(c.prezzo)) : sogliaDi(c.prezzo)))
    .filter(c => c.prezzo >= min && c.prezzo <= max)
    .filter(c => s.brands.length === 0 || s.brands.includes(c.marca))
    .filter(c => !s.modello || (c.modello || "") === s.modello)
    .filter(c => (s.kmMin === "" || (c.km || 0) >= Number(s.kmMin)) && (s.kmMax === "" || !c.km || c.km <= Number(s.kmMax)))
    .filter(c => (s.annoMin === "" || (c.anno || 0) >= Number(s.annoMin)) && (s.annoMax === "" || !c.anno || c.anno <= Number(s.annoMax)))
    .filter(c => !s.carb.length || s.carb.includes(carbKey(c.carb)))
    .filter(c => s.stato === "tutte" || (s.stato === "sane" ? c.rip_hi === 0 : c.rip_hi > 0))
    // 27/11 sera: con "Tutte le zone" niente più esclusione di Torino: decide il raggio dalla posizione di chi guarda
    .filter(c => inc || sc || ((!s.zona || s.zona === "tutte") ? true : s.zona === "novara" ? /\((NO|VC)\)\s*$/.test(c.zona || "") : (c.area || "milano") === s.zona))   // incidentate: tutta Italia; 9/11: Torino solo se scelta nei filtri
    .filter(c => botMatch(c, s.bot))
    .filter(c => !s.raggio || sc || c._d == null || c._d <= s.raggio)
    .sort((a,b) => s.sort === "prezzo" ? a.prezzo - b.prezzo : s.sort === "nuove" ? String(b.nuova).localeCompare(String(a.nuova))
      : s.sort === "km" ? (a.km || 9e9) - (b.km || 9e9) : perPct(a, b)));
}
/* vetrina in testa solo con l'elenco "normale" (nessun filtro, ordine per guadagno) */
/* Ordine: prima le 15 migliori "via di mezzo" (tra 1.500 e 12.000 €, guadagno alto rispetto al prezzo),
   poi tutte le altre dalla migliore, le troppo care sempre in fondo */
const CARE = 15000, TOP_MIN = 1500, TOP_MAX = 12000, PRIME = 15;
const topScore = c => c.gainMax * Math.min(1.6, 0.6 + c.gainMax / c.prezzo);   // guadagno, premiato se rende tanto sul prezzo
/* 18/10: "Più guadagno" = guadagno in percentuale sul prezzo (5.000 € su 3.000 € = 167%), dalla più alta;
   a parità di percentuale vince il guadagno in euro */
const rendePct = c => c.gainMax / Math.max(c.prezzo || 0, 1);
/* 26/10 (cliente): per prime le marche più note, che si vendono più in fretta; dentro ogni gruppo vale il guadagno */
const MARCHE_1 = ["bmw","mercedes","fiat","volkswagen","vw","audi","toyota"];
const MARCHE_2 = ["renault","peugeot","ford","opel","citro","dacia","jeep","kia","hyundai","skoda","škoda","seat","cupra","nissan","mini","lancia","alfa","volvo","land rover","suzuki","mazda","smart"];
const gruppoMarca = c => { const m = String(c.marca || c.nome || "").toLowerCase();
  return MARCHE_1.some(x => m.startsWith(x)) ? 0 : MARCHE_2.some(x => m.startsWith(x)) ? 1 : 2; };
const perPct = (a, b) => (gruppoMarca(a) - gruppoMarca(b)) || (rendePct(b) - rendePct(a)) || (b.gainMax - a.gainMax);
/* 4/11 pom. (cliente): supercar, prima gli affari col prezzo migliore rispetto al mercato */
const scontoM = c => c.pv && c.pv.M ? (c.pv.M - c.prezzo) / c.pv.M : -1;
/* ORDINE-NOVITA inizio
   24/11 (cliente): di base in cima le auto più NUOVE (annuncio online da meno tempo: visto_dal, altrimenti l'arrivo sul
   sito), a fasce: ultime 2 ore, oggi, ieri, ultimi 7 giorni, più vecchie. Dentro ogni fascia l'ordine è mescolato con un
   seme "chi guarda + ora": cambia a ogni ora e da un commerciante all'altro, ma è lo stesso finché l'ora non cambia
   (scorrere, aprire una scheda e tornare, cambiare filtro non spostano le auto). La posizione dipende solo da seme e id
   dell'auto, non dall'ordine in arrivo né da quante auto sono in elenco. Cambia solo l'ordine, mai quali auto si vedono. */
const ORA_MS = 3600000;
function hashOrdine(t){ let h = 2166136261; t = String(t);
  for (let i = 0; i < t.length; i++) { h ^= t.charCodeAt(i); h = Math.imul(h, 16777619); }
  h ^= h >>> 15; h = Math.imul(h, 2246822507); h ^= h >>> 13; h = Math.imul(h, 3266489909); h ^= h >>> 16;
  return h >>> 0; }
const dataNovita = c => { const t = Date.parse(c.visto_dal || c.nuova || ""); return isNaN(t) ? null : t; };
function fasciaNovita(c, ora){
  const t = dataNovita(c); if (t == null) return 4;
  const h = Math.floor(ora / ORA_MS) * ORA_MS;                     // inizio dell'ora: le fasce non si muovono dentro l'ora
  if (t >= h - 2 * ORA_MS) return 0;
  const g = new Date(h); g.setHours(0, 0, 0, 0); const oggi = g.getTime();
  return t >= oggi ? 1 : t >= oggi - 24 * ORA_MS ? 2 : t >= oggi - 7 * 24 * ORA_MS ? 3 : 4;
}
const semeNovita = (chi, ora) => String(chi || "") + ":" + Math.floor(ora / ORA_MS);
function ordinaNovita(arr, chi, ora){
  const seme = semeNovita(chi, ora);
  return arr.map(c => [fasciaNovita(c, ora), hashOrdine(seme + ":" + c.id), c])
    .sort((a, b) => (a[0] - b[0]) || (a[1] - b[1]) || (String(a[2].id) < String(b[2].id) ? -1 : 1))
    .map(x => Object.assign(x[2], {_grp: "n" + x[0]}));
}
/* ORDINE-NOVITA fine */
/* chi guarda: il commerciante entrato, altrimenti un codice a caso tenuto nel telefono (ospite) */
function chiOrdine(){
  if (S.user && (S.user.id != null || S.user.email)) return "u" + (S.user.id != null ? S.user.id : S.user.email);
  if (!S.ordChi) { S.ordChi = store.get("ordChi", null) || (Math.random().toString(36).slice(2) + Date.now().toString(36)); store.set("ordChi", S.ordChi); }
  return "o" + S.ordChi;
}
function ordinaLista(s, arr){
  // 24/11 sera (cliente): con "Più nuove" in cima SOLO le auto nuove: le scelte a mano (data/vetrina.json) seguono
  // l'ordine come tutte le altre; restano in cima solo con "Più guadagno %"
  if (s.sort === "novita") return ordinaNovita(arr, chiOrdine(), S.ordT || Date.now());
  // 27/11 sera: "Più vicine" (distanza dal centro scelto; le auto senza posizione in fondo, poi per guadagno)
  if (s.sort === "vicine") return arr.slice().sort((a, b) => ((a._d == null ? 1e9 : a._d) - (b._d == null ? 1e9 : b._d)) || perPct(a, b)).map(c => Object.assign(c, {_grp: "all"}));
  if (s.sc && s.sort === "guadagno") return arr.slice().sort((a, b) => scontoM(b) - scontoM(a)).map(c => Object.assign(c, {_grp: "all"}));
  // 17/10: con l'ordine "guadagno" (quello di default) le auto vanno SEMPRE dalla più alta per margine,
  // qualunque filtro sia attivo: niente gruppi, niente vetrina, niente auto care in fondo.
  if (s.sort === "guadagno") {
    // 26/10 (cliente): in cima le nostre migliori scelte a mano (data/vetrina.json), poi tutte le altre dalla migliore
    const vet = arr.filter(c => c.vetrina != null).sort((a, b) => a.vetrina - b.vetrina);
    const altre = arr.filter(c => c.vetrina == null).sort(perPct);
    if (!vet.length) return altre.map(c => Object.assign(c, {_grp: "all"}));
    return vet.map(c => Object.assign(c, {_grp: "top"})).concat(altre.map(c => Object.assign(c, {_grp: "rest"})));
  }
  const care = [], rest = [];
  for (const c of arr) (c.prezzo > CARE ? care : rest).push(c);
  let topIds = new Set();
  const scelte = rest.filter(c => c.vetrina != null);
  if (!s.eco && s.sort === "guadagno" && scelte.length >= 5) {
    // le auto scelte a mano (data/vetrina.json), nell'ordine deciso
    return scelte.sort((a, b) => a.vetrina - b.vetrina).map(c => Object.assign(c, {_grp: "top"}))
      .concat(rest.filter(c => c.vetrina == null).map(c => Object.assign(c, {_grp: "rest"})), care.map(c => Object.assign(c, {_grp: "care"})));
  }
  if (!s.eco && s.sort === "guadagno") {
    topIds = new Set(rest.filter(c => c.prezzo >= TOP_MIN && c.prezzo <= TOP_MAX && c.gainMax >= 800 && c.gainMax >= c.prezzo * 0.12)
      .sort((a, b) => topScore(b) - topScore(a)).slice(0, PRIME).map(c => c.id));
  }
  const top = rest.filter(c => topIds.has(c.id)).sort((a, b) => topScore(b) - topScore(a)).map(c => Object.assign(c, {_grp: "top"}));
  const altre = rest.filter(c => !topIds.has(c.id)).map(c => Object.assign(c, {_grp: "rest"}));
  return top.concat(altre, care.map(c => Object.assign(c, {_grp: "care"})));
}
const MILANO_C = {lat: 45.4642, lon: 9.19};
/* 27/11 sera: centro = posizione salvata (GPS o città scelta), altrimenti Milano */
const posOk = () => !!(S.pos && S.pos.lat != null && S.pos.lon != null);
function centro(){ return posOk() ? S.pos : MILANO_C; }
const centroNome = () => posOk() ? (S.pos.comune || "la tua posizione") : "Milano";
const daTe = () => posOk() && S.pos.fonte === "gps";
function distTxt(d){ if (d == null) return ""; const n = Math.max(1, Math.round(d)); return "a " + num(n) + " km da " + (daTe() ? "te" : centroNome()); }
function distKm(c){
  const o = centro();
  if (!c.geo) return null;
  return haversine(o.lat, o.lon, c.geo[0], c.geo[1]);
}
/* 27/11 sera (cliente): raggi 20, 50, 100 (default), 200, 500 km e "Tutte" (0) */
const RAGGI = [[20,"20 km"],[50,"50 km"],[100,"100 km"],[200,"200 km"],[500,"500 km"],[0,"Tutte"]];
const DIST_STEPS = [20, 50, 100, 200, 500];
/* 27/11 sera (cliente): appena si entra si chiede UNA volta la posizione, con un pannello prima della richiesta del
   browser. Si salva solo arrotondata (circa 1 km) e il nome del comune: nel telefono (localStorage) e, per chi ha
   l'account, sul server (PUT /api/me, colonne dealers.lat/lon/pos_comune/pos_fonte). Rifiutata o non disponibile:
   città o CAP a mano, oppure Milano; non si chiede più. Nessun servizio esterno: i comuni arrivano da /api/comuni. */
const POSP = {modo: "chiedi", q: "", err: "", busy: false};
function posDecisa(){ return !!S.pos || !!store.get("posChiesta", false) || !!store.get("posNo", false); }
function posServe(){ return canBrowse() && isList(S.route) && !S.sheet && !posDecisa() && (!S.token || S.meOk) && !S.posVisto; }
function apriPos(modo){ POSP.modo = modo || "chiedi"; POSP.err = ""; POSP.busy = false; S.posVisto = true; S.sheet = "pos"; if (POSP.modo === "manuale") caricaComuni(); }
async function caricaComuni(){
  if (S.comuni || S.comuniLoading) return S.comuni;
  S.comuniLoading = true;
  try { S.comuni = (await api("/api/comuni")).comuni || []; } catch (e) { S.comuni = null; }
  S.comuniLoading = false;
  if (S.sheet === "pos" && POSP.modo === "manuale") { const dl = document.getElementById("pos-dl"); if (dl) dl.innerHTML = comuniOpts(); }
  return S.comuni;
}
const chiaveLuogo = t => String(t || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().split(/[,(]/)[0].replace(/[^a-z]/g, "");
const comuniOpts = () => (S.comuni || []).map(c => `<option value="${esc(c[0])} (${esc(c[1])})"></option>`).join("");
function comuneVicino(lat, lon){
  let best = null, bd = 1e9;
  for (const c of S.comuni || []) { const d = haversine(lat, lon, c[2], c[3]); if (d < bd) { bd = d; best = c[0]; } }
  return best || "";
}
function posSalva(p, msg){
  S.pos = posCarica(p); store.set("pos", S.pos); store.set("posChiesta", true); store.del("posNo");
  if (S.token) api("/api/me", {method: "PUT", body: {posizione: S.pos}}).catch(() => {});
  if (S.sheet === "pos") S.sheet = null;
  if (posOk() && !S.raggio) S.raggio = RAGGIO_BASE;
  saveFilters(); render({keep: true});
  if (msg) toast(msg);
}
function chiediPosizione(){
  if (!navigator.geolocation) { POSP.modo = "manuale"; POSP.err = "Questo dispositivo non dà la posizione: scrivi la tua città o il CAP."; caricaComuni(); render({keep: true}); return; }
  POSP.busy = true; render({keep: true});
  navigator.geolocation.getCurrentPosition(async p => {
    const lat = r2(p.coords.latitude), lon = r2(p.coords.longitude);
    await caricaComuni();
    POSP.busy = false;
    posSalva({lat, lon, comune: comuneVicino(lat, lon), fonte: "gps"}, "Ti mostriamo le auto entro " + (S.raggio || RAGGIO_BASE) + " km da te");
  }, () => {
    POSP.busy = false; POSP.modo = "manuale"; POSP.err = "Posizione non concessa: scrivi la tua città o il CAP, oppure usa Milano.";
    store.set("posChiesta", true); caricaComuni(); render({keep: true});
    if (S.token) api("/api/me", {method: "PUT", body: {posizione: {fonte: "milano"}}}).catch(() => {});   // non si chiede più, anche su un altro telefono
  }, {enableHighAccuracy: false, timeout: 15000, maximumAge: 6 * 3600 * 1000});
}
async function posManuale(){
  const q = String(POSP.q || "").trim();
  if (!q) { POSP.err = "Scrivi una città o un CAP."; render({keep: true}); return; }
  await caricaComuni();
  const k = chiaveLuogo(q), c = (S.comuni || []).find(x => chiaveLuogo(x[0]) === k);
  if (c) { posSalva({lat: c[2], lon: c[3], comune: c[0], fonte: "manuale"}, "Auto entro " + (S.raggio || RAGGIO_BASE) + " km da " + c[0]); return; }
  try {
    const x = await api("/api/comuni?q=" + encodeURIComponent(q));
    posSalva({lat: x.lat, lon: x.lon, comune: x.comune, fonte: "manuale"}, "Auto entro " + (S.raggio || RAGGIO_BASE) + " km da " + x.comune);
  } catch (e) { POSP.err = "Non trovo “" + q + "”: prova il capoluogo di provincia o il CAP."; render({keep: true}); }
}
function posMilano(){ posSalva({fonte: "milano"}, "Centro: Milano. Puoi cambiarlo dai filtri"); }
function sheetPos(){
  const PIN = '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>';
  const man = POSP.modo === "manuale";
  return `<div class="sheet-wrap" data-act="close-bg"><div class="sheet pos-sheet" role="dialog" aria-modal="true" aria-labelledby="posh">
    <div class="sheet-head"><h2 id="posh">${man ? "Da dove guardi?" : "Le auto vicino a te"}</h2><button class="link" data-act="close">${man ? "Chiudi" : "Non ora"}</button></div>
    <div class="sheet-body">
      ${man ? "" : `<div class="pos-ic" aria-hidden="true">${PIN}</div>
      <p class="pos-q">Ti mostriamo le auto entro ${S.raggio || RAGGIO_BASE} km da te. Consenti la posizione?</p>`}
      ${POSP.err ? `<p class="pos-err" role="alert">${esc(POSP.err)}</p>` : ""}
      ${man ? `<label class="pos-lab" for="pos-q">Città o CAP</label>
      <div class="pos-row"><input id="pos-q" class="pos-in" list="pos-dl" autocomplete="off" inputmode="text" placeholder="Es. Bergamo o 24121" value="${esc(POSP.q)}"><datalist id="pos-dl">${comuniOpts()}</datalist>
        <button class="btn btn-dark" data-act="pos-man">Usa questa</button></div>
      <div class="pos-alt">${navigator.geolocation && !POSP.err ? `<button class="btn" data-act="pos-gps">Usa la mia posizione</button>` : ""}<button class="btn" data-act="pos-mi">Usa Milano</button></div>`
      : `<div class="pos-btns"><button class="btn btn-dark" data-act="pos-gps" ${POSP.busy ? "disabled" : ""}>${POSP.busy ? "Attendo il permesso…" : "Consenti"}</button>
        <button class="btn" data-act="pos-scegli">Scegli città a mano</button></div>`}
      <p class="hint pos-priv">Usiamo la posizione solo per mostrarti le auto vicine; salviamo solo il comune. Non la diamo a nessuno.</p>
    </div>
  </div></div>`;
}
function haversine(la1, lo1, la2, lo2){
  const R = Math.PI / 180, a1 = la1 * R, a2 = la2 * R, dla = a2 - a1, dlo = (lo2 - lo1) * R;
  const h = Math.sin(dla / 2) ** 2 + Math.cos(a1) * Math.cos(a2) * Math.sin(dlo / 2) ** 2;
  return 6371 * 2 * Math.asin(Math.sqrt(h));
}
function vetrinaOn(s){ return false; }
function vetrinaOnVecchia(s){ return S.route !== "incidentate" && !s.bot && s.sort === "guadagno" && !s.brands.length && s.min === "" && s.max === "" && s.stato === "tutte" && (!s.zona || s.zona === "tutte"); }
/* filtri in più che mette l'assistente (modello, guadagno minimo, anno, km, fonte) */
function botMatch(c, b){
  if (!b) return true;
  const norm = t => String(t || "").toLowerCase().replace(/[-_]/g, " ");
  if (b.modello && !norm(c.nome).includes(norm(b.modello))) return false;
  if (b.guadagno_min && c.gain < Number(b.guadagno_min)) return false;
  if (b.anno_min && (c.anno || 0) < Number(b.anno_min)) return false;
  if (b.km_max && c.km && c.km > Number(b.km_max)) return false;
  if (b.fonte && !norm(c.fonte).includes(norm(b.fonte))) return false;
  return true;
}
function brandsAll(){ return [...new Set((S.cars || []).map(c => c.marca))].sort((a,b) => (a === "Altro") - (b === "Altro") || a.localeCompare(b, "it")); }
function brandCounts(){ const o = {}; filtered({brands: []}).forEach(c => o[c.marca] = (o[c.marca] || 0) + 1); return o; }
const ZONE_ALL = [["tutte","Tutte le zone"],["milano","Milano e dintorni"],["torino","Torino e dintorni"],["novara","Novara e dintorni"],["ravenna","Ravenna e dintorni"],["roma","Roma e dintorni"]];   // 1/12 (cliente): Roma entro 100 km da CG Auto Roma Group
function zoneCounts(){ const o = {milano:0, torino:0, ravenna:0, roma:0, italia:0}; filtered({zona:"tutte"}).forEach(c => { const a = c.area || "milano"; o[a] = (o[a] || 0) + 1; }); o.tutte = o.milano + o.ravenna + o.roma + (o.italia || 0); return o; }
function zoneList(){ return ZONE_ALL.filter(([k]) => ["milano","torino","ravenna","roma"].includes(k)); }
function dueZone(){ return true; }       // Milano e Ravenna sempre visibili nei filtri
const CARB = [["benzina","Benzina"],["diesel","Diesel"],["gpl","GPL"],["metano","Metano"],["ibrida","Ibrida"],["elettrica","Elettrica"]];
const carbKey = t => { t = String(t || "").toLowerCase(); return t.startsWith("ibrid") ? "ibrida" : t; };
function nFiltri(){ return S.brands.length + (S.modello ? 1 : 0) + (S.min !== "" || S.max !== "" ? 1 : 0) + (S.kmMin !== "" || S.kmMax !== "" ? 1 : 0)
  + (S.annoMin !== "" || S.annoMax !== "" ? 1 : 0) + (S.carb.length ? 1 : 0) + (S.raggio !== RAGGIO_BASE ? 1 : 0) + (S.stato !== "tutte" ? 1 : 0); }
/* filtri attivi come chip che si tolgono con un tocco */
function activeChips(){
  const out = [], rng = (a, b, f, u) => a !== "" && b !== "" ? f(a) + "–" + f(b) + u : a !== "" ? "da " + f(a) + u : "fino a " + f(b) + u;
  if (S.brands.length) out.push(["marca", S.brands[0] + (S.modello ? " " + S.modello : "")]);
  if (S.min !== "" || S.max !== "") out.push(["prezzo", rng(S.min, S.max, num, " €")]);
  if (S.kmMin !== "" || S.kmMax !== "") out.push(["km", rng(S.kmMin, S.kmMax, num, " km")]);
  if (S.annoMin !== "" || S.annoMax !== "") out.push(["anno", rng(S.annoMin, S.annoMax, String, "")]);
  if (S.carb.length) out.push(["carb", S.carb.map(k => (CARB.find(c => c[0] === k) || [k, k])[1]).join(", ")]);
  if (S.raggio) out.push(["raggio", "Entro " + S.raggio + " km da " + (daTe() ? "te" : centroNome())]);
  if (S.stato !== "tutte") out.push(["stato", S.stato === "sane" ? "Senza danni" : "Con danni"]);
  return out;
}
function statoTxt(c){ if (c.incidentata) return c.danno === "grave" ? "Incidente pesante" : c.danno === "leggero" ? "Danno leggero" : "Incidentata"; return c.rip_hi === 0 ? (c.danno === "sconosciuto" ? "Senza danni dichiarati" : "Sana") : c.danno === "leggero" ? "Danno leggero" : "Da sistemare"; }
function ripTxt(c){ return c.rip_hi ? num(c.rip_lo) + "–" + num(c.rip_hi) + " €" : "Nessuna"; }
function gainTxt(c){
  if (c.trattare) return "+" + eur(c.trattare.margine);
  if (c.pv && c.pv.sconto_pct != null && c.pv.margine == null) return "−" + c.pv.sconto_pct + "% sulla media";
  if (c.pv) return c.pv.margine == null ? "Da valutare" : (c.pv.margine >= 0 ? "+" : "−") + eur(Math.abs(c.pv.margine));
  if (c.economica && (!c.mercato || c.gainMax <= 0)) return "Da valutare";
  const lo = Math.max(c.gain, 0);
  return c.gainMax !== c.gain ? (c.gain < 0 ? "fino a +" + eur(c.gainMax) : "+" + num(lo) + "–" + num(c.gainMax) + " €") : "+" + eur(c.gain);
}
function meta(c){ return [c.anno, c.km ? num(c.km) + " km" : "km da chiedere", c.carb, ...stRigaElenco(c), c.zona, distTxt(distKm(c))].filter(Boolean).join(" · "); }
function img(src, alt, eager){ return src ? `<img src="${esc(src)}" alt="${esc(alt)}" ${eager ? 'fetchpriority="high"' : 'loading="lazy"'} decoding="async">` : ""; }

/* ---------- dati ---------- */
async function loadCars(force){
  if (S.loading) return;
  if (!force && S.cars && Date.now() - S.loadedAt < 5 * 60 * 1000) return;
  S.loading = true; S.loadErr = ""; if (isList(S.route)) render({keep:true});
  try {
    const d = await api("/api/affari");
    S.cars = d.items || []; S.sclTot = d.supercar_lombardia != null ? d.supercar_lombardia : null; S.vetrinaTitolo = d.vetrina_titolo || null; S.loadedAt = Date.now(); S.ordT = S.loadedAt; S.policy = d.policy || null;
    if (d.soglie) S.soglie = d.soglie;
    S.oltreOn = d.oltre_raggio !== false;   // 9/12 (durata A): interruttore VB_MOSTRA_OLTRE_RAGGIO del server
    if (d.costi_fissi) S.costs = Object.values(d.costi_fissi).reduce((a,b) => a + b, 0);
    const known = new Set(S.cars.map(c => c.marca)); S.brands = S.brands.filter(b => known.has(b));
  } catch (e) { S.loadErr = e.message; }
  S.loading = false;
  if (isList(S.route)) render({keep:true});
}
async function loadDetail(id){
  if (S.detail[id] && !S.detail[id].err) return;
  try { S.detail[id] = await api("/api/affari/" + id); }
  catch (e) { S.detail[id] = {err: e.message}; }
  if (S.route === "auto" && S.sel === id) render({keep:true});
}

/* ---------- viste: Affari ---------- */
function header(title, sub, right, kick){
  return `<header class="top"><div class="top-row"><div class="hello">${String(kick || "Scovo").toLowerCase() === String(title).toLowerCase() ? "" : `<span class="kick">${LOGO(18)}<span>${kick || "Scovo"}</span></span>`}<span class="word" role="heading" aria-level="1">${title}</span><span class="sub" id="count">${sub}</span></div>${right || ""}</div>`;
}
function oggi(){ const t = new Date().toLocaleDateString("it-IT", {weekday: "long", day: "numeric", month: "long"}); return t.charAt(0).toUpperCase() + t.slice(1); }
function iniziali(){ const n = ((S.user && (S.user.name || S.user.email)) || "").trim(); return esc(n ? n.split(/[\s@.]+/).filter(Boolean).slice(0, 2).map(x => x[0].toUpperCase()).join("") : "·"); }
function avatarBtn(){ return S.token ? `<button class="avatar" data-act="tab" data-v="profilo" aria-label="Profilo">${iniziali()}</button>` : ""; }
function gainLbl(c, scheda){ return c.trattare ? "se la tratti a " + eur(c.trattare.prezzo_obiettivo) : c.pv ? (c.pv.margine != null ? "margine prudente" : "sotto la media") : c.economica ? "guadagno possibile" : scheda ? "al prezzo chiesto" : "guadagno stimato"; }
function nomeDue(c){
  // marca e modello sulla prima riga, allestimento sulla seconda
  const w = String(c.nome || "").trim().split(/\s+/), nm = String(c.marca || "").trim().split(/\s+/).length || 1;
  // 18/11: se il nome comincia con marca e modello (es. "Mercedes-Benz Classe A"), la prima riga li tiene interi
  const mw = String(c.modello || "").trim().split(/\s+/).filter(Boolean), low = x => String(x).toLowerCase();
  const conMod = mw.length > 1 && mw.length <= 3 && w.length > nm + mw.length && mw.every((x, j) => low(w[nm + j]) === low(x));
  const k = Math.min(w.length, nm + (conMod ? mw.length : 1));
  return `<span class="nm-1">${esc(w.slice(0, k).join(" "))}</span>${w.length > k ? `<span class="nm-2">${esc(w.slice(k).join(" "))}</span>` : ""}`;
}
function nomeCorto(c){
  // solo marca e modello (la prima riga di nomeDue); la versione completa sta nella scheda
  const w = String(c.nome || "").trim().split(/\s+/), nm = String(c.marca || "").trim().split(/\s+/).length || 1;
  const mw = String(c.modello || "").trim().split(/\s+/).filter(Boolean), low = x => String(x).toLowerCase();
  const conMod = mw.length > 1 && mw.length <= 3 && w.length > nm + mw.length && mw.every((x, j) => low(w[nm + j]) === low(x));
  return w.slice(0, Math.min(w.length, nm + (conMod ? mw.length : 1))).join(" ");
}
function segnoCard(c){
  // al massimo UN segnale sulla riga piccola, il più importante; il resto è nella scheda (sezioni Stato e Avvisi).
  // L'avviso "Verificare prima di pagare" (regola di sicurezza) ha una riga sua sulla card: qui niente altro segnale.
  if (c.avviso_verifica) return null;
  if (c.incidentata || c.rip_hi > 0) return {t: statoTxt(c), cls: "warn"};
  if (c.aperta) return {t: "Già contattata", cls: "seen"};
  if (c.chat_subito) return {t: "Chat Subito", cls: "chat"};   // 20/11: privato su Subito senza numero, si scrive in chat
  return null;
}
function carCard(c, i, hero){
  // 18/11 sera, variante 5 (cliente: "un'informazione all'inizio e il resto dentro, più dritto, in un piccolo posto sotto").
  // Stile app premium: foto, nome, prezzo, guadagno + UNA riga piccola di contesto. Tutto il resto nella scheda dell'auto.
  const zona = c.zona ? String(c.zona).replace(/\s*\([A-Z]{2}\)\s*$/, "") : "";
  const ctx = [c.anno, c.km ? num(c.km) + " km" : "km da chiedere", zona].filter(Boolean).join(" · ");
  const sg = segnoCard(c), dk = c._d !== undefined ? c._d : distKm(c), dt = distTxt(dk);
  return `<button class="card k5${hero ? " card-hero" : ""}${i === 0 && !hero ? " card-first" : ""}${c._grp === "top" ? " vet" : ""}" data-act="open" data-v="${c.id}" aria-label="${esc(c.nome)}, ${eur(c.prezzo)}, guadagno ${gainTxt(c)}${dt ? ", " + dt : ""}${c.avviso_verifica ? ", verificare prima di pagare" : ""}">
      <div class="photo${c.foto ? "" : " nofoto"}">${CAR_SVG}${img(c.foto, c.nome, hero || i < 2)}</div>
      <div class="card-body k5-b">
        <div class="k5-id"><span class="k5-nome">${esc(nomeCorto(c))}</span><span class="k5-ctx"><span class="k5-ct">${esc(ctx)}</span>${sg ? `<span class="k5-sg ${sg.cls}">${esc(sg.t)}</span>` : ""}</span>${dt ? `<span class="k5-dist">${esc(dt)}</span>` : ""}${c.avviso_verifica ? `<span class="k5-avv">⚠︎ Verificare prima di pagare</span>` : ""}</div>
        <div class="k5-soldi">
          <div class="k5-p"><b>${eur(c.prezzo)}</b><span>Prezzo</span></div>
          <div class="k5-g"><b>${gainTxt(c)}</b><span>${gainLbl(c)}</span></div>
        </div>
      </div>
    </button>`;
}
/* 9/12 (durata A, cliente: la distanza di base resta 100 km): quante auto ci sono in tutto con gli stessi filtri ma
   senza il raggio, per il conteggio doppio in testa ("N entro 100 km · M in totale") e il pulsante in fondo
   "Mostra anche le altre N auto oltre 100 km". null = niente da mostrare (raggio spento, supercar, interruttore spento). */
function oltreRaggio(list){
  if (S.oltreOn === false || !S.raggio || S.route === "supercar") return null;
  const tot = filtered({raggio: 0}).length;
  return tot > list.length ? {tot, oltre: tot - list.length} : null;
}
function oltreBtn(o){
  return o ? `<div class="oltre-box"><button class="btn btn-dark oltre-btn" data-act="raggio" data-v="0">Mostra anche le altre ${num(o.oltre)} auto oltre ${S.raggio} km</button></div>` : "";
}
function riassunto(list, o){
  // sottotitolo dell'elenco: numeri calcolati dalle auto caricate
  const g = list.map(c => c.gain).filter(x => x > -1e5 && isFinite(x));
  const media = g.length ? g.reduce((a, b) => a + b, 0) / g.length : null;
  const daCont = list.filter(c => !c.aperta).length;
  const rg = S.raggio && !["supercar"].includes(S.route) ? ` entro ${S.raggio} km` : "";
  return [o ? `${list.length}${rg} · ${num(o.tot)} in totale` : `${list.length} auto${rg}`, list.length ? `${daCont} da contattare` : "", media != null && list.length > 1 ? `<span class="only-wide">margine medio</span><span class="only-narrow">media</span> <b class="good">${eur(media)}</b>` : ""].filter(Boolean).join(" · ");
}
function topOggi(list){
  // le 5 con il margine più alto tra quelle in elenco (stessi dati, nessun conto nuovo)
  const top = list.filter(c => c.gain > -1e5 && c.foto).slice().sort((a, b) => b.gain - a.gain).slice(0, 5);
  if (top.length < 3) return "";
  return `<section class="hero-row" aria-label="Le migliori di oggi"><h2 class="sec-h"><b>Le migliori di oggi</b><span class="cnt">${top.length}</span><small>margine più alto</small></h2>
    <div class="hero-scroll">${top.map(c => carCard(c, 0, true)).join("")}</div></section>`;
}
function viewList(){
  if (!S.cars) {
    const sk = `<div class="skel" aria-hidden="true"><div class="photo"></div><div class="bar"></div><div class="bar s"></div><div class="bar"></div></div>`;
    return header(S.user && S.user.name ? "Ciao, " + esc(String(S.user.name).trim().split(/\s+/)[0]) : "Le auto di oggi", S.loadErr ? "Non riesco a caricare le auto" : "Carico le auto…", "", oggi()) + `</header><main class="list">${S.loadErr
      ? `<div class="empty"><strong style="font:700 19px var(--disp)">${esc(S.loadErr)}</strong><button class="btn" data-act="reload">Riprova</button></div>`
      : sk + sk + sk}</main>`;
  }
  const list = filtered(), bid = bandId(), nf = nFiltri(), avail = brandCounts(), oltre = oltreRaggio(list);   // 9/12: oltre il raggio
  const brandChips = brandsAll().filter(b => avail[b] || S.brands.includes(b)).map(b => `<button class="chip" data-act="brand" data-v="${esc(b)}" aria-pressed="${S.brands.includes(b)}">${esc(b)}</button>`).join("");
  const priceChips = BANDS.map(b => `<button class="chip" data-act="band" data-v="${b.id}" aria-pressed="${bid === b.id}">${b.label}</button>`).join("");
  const vOn = vetrinaOn(S) && list.some(c => c.vetrina != null);
  const zc = zoneCounts();
  const PIN = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>';
  const zoneBar = `<div class="zona-box" role="group" aria-label="Zona">${zoneList().map(([k,l]) =>
    `<button class="zona-btn" data-act="zona" data-v="${k}" aria-pressed="${S.zona === k}">${PIN}<span class="zona-txt"><b>${l.replace(" e dintorni","").replace("Resto d'Italia","Italia")}</b><small>${zc[k] || 0} auto</small></span></button>`).join("")}</div>`;
  const TIT = {all: "Margine più alto in cima", top: "⭐ Le 15 migliori di oggi · tra 1.500 e 12.000 €", rest: "Tutte le altre, dalla migliore", care: "Le più care (oltre 15.000 €)",
    n0: "Appena arrivate · ultime 2 ore", n1: "Di oggi", n2: "Di ieri", n3: "Degli ultimi 7 giorni", n4: "Le altre"};
  const cards = list.map((c, i) => `${!c.economica && (i === 0 || list[i-1]._grp !== c._grp) && (S.sort === "guadagno" || c._grp === "care") && list.length > 1 ? (c._grp === "all" ? `<h2 class="sr">Tutte le auto, ${TIT.all.toLowerCase()}</h2>` : `<h2 class="sec-h"><b>${c._grp === "top" && S.vetrinaTitolo ? esc(S.vetrinaTitolo) : TIT[c._grp]}</b></h2>`) : ""}
    ${carCard(c, i)}`).join("");
  const empty = `<div class="empty"><span class="empty-ic">${ICON.search}</span><strong style="font:700 19px var(--disp)">${S.cars.length ? "Nessuna auto con questi filtri" : "Nessuna auto in questo momento"}</strong>
      <span class="meta">${S.cars.length ? (S.raggio ? "Nessuna entro " + S.raggio + " km da " + (daTe() ? "te" : centroNome()) + ": allarga la distanza o togli qualche filtro." : "Allarga il prezzo, togli qualche marca o metti la rivendita a mercato pieno.") : "Cerchiamo nuove auto ogni 3 ore: riprova più tardi."}</span>
      ${S.cars.length && S.raggio ? `<button class="btn btn-dark" data-act="raggio" data-v="0">Mostra tutte le distanze</button>` : ""}${S.cars.length ? `<button class="btn" data-act="reset">Togli tutti i filtri</button>` : `<button class="btn" data-act="reload">Aggiorna</button>`}</div>`;
  const right = `<div class="top-act"><button class="refresh${S.loading ? " spinning" : ""}" data-act="reload" aria-label="Aggiorna l'elenco">${ICON.refresh}</button>${avatarBtn()}</div>`;
  const incV = S.route === "incidentate", ecoV = S.route === "economiche", scV = S.route === "supercar", trV = S.route === "trattare";
  const ac = activeChips();
  const SORTS = [["novita","Più nuove"],["guadagno","Più guadagno %"],["prezzo","Prezzo più basso"],["nuove","Più recenti"],["km","Meno km"],["vicine","Più vicine"]];
  const SEZ = TABS.filter(([id]) => ["affari","trattare","incidentate","economiche","supercar",SCL].includes(id) && tabOk(id));
  const fbar = `<button class="search-pill" data-act="filters" aria-label="Apri tutti i filtri${nf ? ", " + nf + " attivi" : ""}">${ICON.search}<span class="sp-t">Marca, modello, prezzo, km…</span><span class="sp-f">${nf ? `<span class="count-pill">${nf}</span>` : ICON.sliders}</span></button>
    <div class="ctl-row">${SEZ.length > 1 ? `<nav class="cats" aria-label="Sezioni">${SEZ.map(([id,l,p]) => `<button class="cat" data-act="tab" data-v="${id}" aria-current="${S.route === id ? "page" : "false"}"><span class="cat-ic"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg></span><span class="cat-l">${l}</span></button>`).join("")}</nav>` : ""}
    <div class="qf" role="group" aria-label="Ordinamento e filtri veloci">
      <label class="fsort"><span class="sr">Ordina</span><select id="f-sort" aria-label="Ordina">${SORTS.map(([v,l]) => `<option value="${v}" ${S.sort === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
      <label class="qsel ${S.max !== "" ? "on" : ""}"><span class="sr">Prezzo massimo</span><select id="q-pmax">${opts(P_STEPS.map(v => [v, "Fino a " + num(v) + " €"]), S.max, "Prezzo")}</select></label>
      <label class="qsel ${S.carb.length ? "on" : ""}"><span class="sr">Alimentazione</span><select id="q-carb">${S.carb.length > 1 ? `<option value="__multi" selected>${S.carb.length} alimentazioni</option>` : ""}${opts(CARB, S.carb.length === 1 ? S.carb[0] : "", "Alimentazione")}</select></label>
      <label class="qsel ${S.kmMax !== "" ? "on" : ""}"><span class="sr">Chilometri massimi</span><select id="q-kmax">${opts(KM_STEPS.map(v => [v, "Fino a " + num(v) + " km"]), S.kmMax, "Km")}</select></label>
      <label class="qsel ${S.raggio ? "on" : ""}"><span class="sr">Distanza</span><select id="q-raggio">${opts(DIST_STEPS.map(v => [v, "Entro " + v + " km"]), S.raggio || "", "Tutte le distanze")}</select></label>
    </div></div>
    ${ac.length ? `<div class="chips fchips" role="group" aria-label="Filtri attivi">${ac.map(([k,l]) => `<button class="chip on" data-act="unf" data-v="${k}" aria-label="Togli filtro ${esc(l)}">${esc(l)}<span aria-hidden="true">×</span></button>`).join("")}<button class="chip clear" data-act="reset">Azzera tutto</button></div>` : ""}
    ${!scV ? rsBarra() : ""}`;
  const nome1 = S.user && S.user.name ? esc(String(S.user.name).trim().split(/\s+/)[0]) : "";
  const mini = `<div class="minibar" id="minibar"><span class="mb-t">${trV ? "Da trattare" : scV ? "Supercar" : incV ? "Incidentate" : ecoV ? "Sotto 3.000" : "Affari"}<small>${list.length} auto</small></span><button class="mb-b" data-act="filters" aria-label="Filtri${nf ? ", " + nf + " attivi" : ""}">${ICON.sliders}${nf ? `<span class="count-pill">${nf}</span>` : ""}</button></div>`;
  return header(trV ? "Da trattare" : scV ? "Supercar Europa" : incV ? "Incidentate" : ecoV ? "Sotto 3.000" : nome1 ? "Ciao, " + nome1 : "Le auto di oggi", trV ? `${list.length} auto sotto 10.000 € e 100.000 km · con uno sconto piccolo diventano un affare` : scV ? `${list.length} supercar di privati in tutta Europa · prima i prezzi migliori sul mercato` : incV ? `${list.length} auto incidentate da riparare · ${S.policy ? "rivendita prudente" : "rivendita −" + S.sconto + "%"}` : ecoV ? `${list.length} auto con il numero, sotto i 3.000 €` : riassunto(list, oltre), right, trV || scV || incV || ecoV ? "Scovo" : oggi()) + `${mini}
    ${fbar}
  </header>
  <main class="list" aria-live="polite">${S.route === "affari" ? sclBanner() : ""}${cmNovita()}${!scV && !incV && !ecoV && !trV ? venduteBanner() : ""}${trV ? `<div class="tip inc-tip"><span class="eur" aria-hidden="true">€</span><span><b>Auto della fascia più richiesta</b> (sotto 10.000 €, meno di 100.000 km, benzina, ibride, GPL e diesel recenti), annunci degli ultimi 10 giorni, con il margine appena sotto il minimo. Su ogni auto c'è lo sconto da chiedere, al massimo 500 € fino a 7.000 € e 700 € sopra: se il venditore accetta, il guadagno arriva al minimo.</span></div>` : ""}${scV ? `<div class="tip inc-tip"><span class="eur" aria-hidden="true">★</span><span><b>Supercar e auto di lusso di privati in 8 paesi europei.</b> Ferrari, Lamborghini, Porsche, Aston Martin, McLaren, Bentley, Rolls-Royce e altre, confrontate con le auto uguali in Europa. Solo auto con un margine calcolato di almeno 10.000 € e del 15% del prezzo, già tolti i costi di import, e controllate dall'AI (foto vere, davvero in vendita). Niente leasing né rate.</span></div>` : ""}${ecoV ? `<div class="tip inc-tip"><span class="eur" aria-hidden="true">!</span><span><b>Auto di privati sotto i 3.000 €, tutte con il numero.</b> Solo quelle con un guadagno calcolato di almeno ${eur(S.soglie && S.soglie[0] ? S.soglie[0][1] : 1500)}. Non le abbiamo ancora controllate una per una: mercato e guadagno sono stime, guarda foto e auto dal vivo.</span></div>` : ""}${incV ? `<div class="tip inc-tip"><span class="eur" aria-hidden="true">!</span><span><b>Per carrozzieri e commercianti di incidentate.</b> Danni anche pesanti: il guadagno è già calcolato con i pezzi da cambiare (solo pezzi, manodopera esclusa). Guarda sempre l'auto dal vivo.</span></div>` : ""}${S.bot ? botBanner(list.length) : ""}${guest() && !S.bot ? `<div class="tip" style="font:600 16px/1.3 var(--body)"><span class="eur" aria-hidden="true">i</span><span>Sito aperto: puoi contattare i venditori anche senza account. <a href="#/entra" style="color:inherit;font-weight:800">Entra</a> per salvare le tue auto.</span></div>` : ""}${S.offline ? `<div class="banner">Sei senza connessione: vedi le auto dell'ultimo aggiornamento.</div>` : ""}${S.loadErr ? `<div class="banner">${esc(S.loadErr)}</div>` : ""}${list.length ? cards + oltreBtn(oltre) : empty}</main>`;
}

/* ---------- 31/10: "Già vendute" — affari passati da Skovo e spariti dagli annunci negli ultimi 7 giorni ---------- */
async function loadVendute(force){
  if (S.vendLoading || (!force && S.vend && Date.now() - S.vend._t < 10 * 60 * 1000)) return;
  S.vendLoading = true;
  try { S.vend = Object.assign(await api("/api/vendute"), {_t: Date.now()}); } catch (e) { S.vend = {items: [], errore: e.message, _t: Date.now()}; }
  S.vendLoading = false;
  if (S.route === "vendute" || S.route === "affari") render({keep:true});
}
function venduteBanner(){
  if (!S.vend) { if (canBrowse() && !S.vendLoading) setTimeout(() => loadVendute(), 0); return ""; }
  if (!S.vend.items || !S.vend.items.length) return "";
  return `<button class="tip vend-tip" data-act="tab" data-v="vendute" style="width:100%;text-align:left;cursor:pointer;border:0"><span class="eur" aria-hidden="true">✓</span><span><b>${S.vend.items.length} affari già andati negli ultimi ${S.vend.giorni} giorni: ${eur(S.vend.margine_totale)} di margine.</b> Guarda quali auto sono sparite dagli annunci →</span></button>`;
}
function viewVendute(){
  const v = S.vend, l = (v && v.items) || [];
  const sub = !v ? "Carico…" : l.length ? `${l.length} auto · ${eur(v.margine_totale)} di margine` : "Nessuna auto";
  const cards = l.map((c, i) => `<div class="card" style="cursor:default">
      <div class="photo">${CAR_SVG}${img(c.foto, c.nome, i < 2)}<span class="badge">${c.giorni ? (c.giorni === 1 ? "Sparita in 1 giorno" : `Sparita in ${c.giorni} giorni`) : "Sparita"}</span></div>
      <div class="card-body">
        <div><div class="name">${esc(c.nome || "")}</div><div class="meta">${esc([c.anno, c.km ? num(c.km) + " km" : "", c.carb, c.prov ? "provincia di " + c.prov : ""].filter(Boolean).join(" · "))}</div></div>
        <div class="trio">
          <div><span class="lbl">Prezzo</span><span class="val">${eur(c.prezzo)}</span></div>
          <div><span class="lbl">Mercato</span><span class="val">${c.mercato ? "~" + eur(c.mercato) : "—"}</span></div>
          <div><span class="lbl">Sparita il</span><span class="val">${c.sparita ? new Date(c.sparita).toLocaleDateString("it-IT", {day: "numeric", month: "short"}) : "—"}</span></div>
        </div>
        <div class="gain"><span>Margine prudente che c'era</span><b>+${eur(c.margine)}</b></div>
      </div>
    </div>`).join("");
  return header("Già vendute", sub) + `</header>
  <main class="list" aria-live="polite">
    <div class="tip inc-tip"><span class="eur" aria-hidden="true">✓</span><span><b>Affari trovati da Skovo negli ultimi ${(v && v.giorni) || 7} giorni e già spariti dagli annunci.</b> Auto di privati della zona con il margine minimo del sito. Quasi sempre vuol dire vendute: qualcuno le ha prese prima. Prezzo, mercato e margine sono quelli calcolati quando l'auto era online. Contatti e annunci non sono più disponibili.</span></div>
    ${!v ? `<div class="empty"><span class="meta">Carico le auto vendute…</span></div>` : l.length ? cards : `<div class="empty"><strong style="font:700 19px var(--disp)">Nessuna auto in questo momento</strong><span class="meta">${esc(v.errore || "Riprova più tardi.")}</span></div>`}
  </main>`;
}

/* ---------- 23/11: vetrina a parte "Sportive e supercar in Lombardia" ----------
   Annunci di privati e commercianti al prezzo del venditore: niente margine, niente stima. Il contatto passa dal link
   all'annuncio originale (nessun numero nel sito). Dati da /api/vetrina/supercar, separati dall'elenco degli affari. */
const SCL_PASSO = 60;
const SCL_PREZZI = [10000, 20000, 30000, 50000, 70000, 100000, 150000, 250000];
const SCL_F0 = () => ({marca: "", vend: "", pmin: "", pmax: "", gruppo: "", sotto: false, cong: false, ord: "guadagno"});
S.sclF = SCL_F0(); S.sclN = SCL_PASSO;
async function loadScl(force){
  if (S.sclLoading || (!force && S.scl && !S.scl.errore && !S.scl.in_caricamento && Date.now() - S.scl._t < 5 * 60 * 1000)) return;
  clearTimeout(S.sclT);
  S.sclLoading = true; if (S.route === SCL) render({keep:true});
  try { S.scl = Object.assign(await api("/api/vetrina/supercar"), {_t: Date.now()}); }
  catch (e) { S.scl = {items: [], errore: e.message, _t: Date.now()}; }
  S.sclLoading = false;
  // 23/11 sera: il server sta preparando l'elenco (lettura lunga): non è un errore, si riprova da soli ogni 20 secondi
  if (S.scl.in_caricamento) { delete S.scl.errore; S.sclT = setTimeout(() => { if (S.route === SCL) loadScl(true); }, 20000); }
  else if (!S.scl.errore && S.scl.totale != null) S.sclTot = S.scl.totale;
  if (S.route === SCL) render({keep:true});
}
/* mercato: solo se il server lo manda (valutazione salvata con almeno 5 confronti); la differenza è prezzo − mercato */
const sclDiff = c => c.mercato ? c.prezzo - c.mercato : null;
function sclFiltrate(senzaMarca){
  const f = S.sclF, l = (S.scl && S.scl.items) || [];
  const out = l.filter(c => (senzaMarca || !f.marca || c.marca === f.marca) && (!f.vend || c.venditore === f.vend)
    && (!f.gruppo || (f.gruppo === "supercar") === !!c.supercar) && (!f.sotto || (c.mercato && c.prezzo < c.mercato))
    && (!f.cong || (c.guadagno != null && c.guadagno > 0))
    && (f.pmin === "" || c.prezzo >= Number(f.pmin)) && (f.pmax === "" || c.prezzo <= Number(f.pmax)));
  if (f.ord === "prezzo") return out;                 // il server le manda già per prezzo
  // 23/11 sera (cliente): di base prima il guadagno più alto; senza guadagno stimato in fondo
  const q = f.ord === "sconto" ? (c => c.mercato ? c.prezzo / c.mercato : Infinity) : (c => c.guadagno != null ? -c.guadagno : Infinity);
  return out.map((c, i) => [c, i]).sort((a, b) => (q(a[0]) - q(b[0])) || (a[1] - b[1])).map(x => x[0]);
}
function sclMercato(c){
  if (!c.mercato) return `<div class="scl-m"><span class="scl-g">Guadagno: non stimato</span><span class="scl-m1">Mercato: non stimato</span></div>`;
  const d = sclDiff(c), cf = c.confronti ? `<small>${num(c.confronti)} confronti</small>` : "";
  const diff = d < 0 ? `<span class="scl-d giu">−${eur(-d)} sotto il mercato</span>` : d > 0 ? `<span class="scl-d su">+${eur(d)} sopra il mercato</span>` : `<span class="scl-d">In linea con il mercato</span>`;
  const g = c.guadagno == null ? `<span class="scl-g">Guadagno: non stimato</span>`
    : `<span class="scl-g ${c.guadagno > 0 ? "giu" : "su"}">Guadagno stimato: <b>${c.guadagno < 0 ? "−" : ""}${eur(Math.abs(c.guadagno))}</b></span>`;
  return `<div class="scl-m">${g}<span class="scl-m1">Mercato: <b>${eur(c.mercato)}</b> ${cf}</span>${diff}</div>`;
}
function sclCard(c, i){
  const riga = [c.anno, c.km != null ? num(c.km) + " km" : "", c.carb, c.cambio].filter(Boolean).join(" · ");
  const dove = [c.citta, c.provincia ? "(" + c.provincia + ")" : ""].filter(Boolean).join(" ");
  const chi = c.venditore === "commerciante" ? (c.salone || "Commerciante") : "Privato";
  const giorni = c.giorni == null ? "" : c.giorni === 0 ? "In vendita da oggi" : c.giorni === 1 ? "In vendita da 1 giorno" : `In vendita da ${c.giorni} giorni`;
  const titolo = [c.marca, c.modello].filter(Boolean).join(" ") || c.nome || "Auto";
  const dentro = `<div class="photo${c.foto ? "" : " nofoto"}">${CAR_SVG}${img(c.foto, c.nome || titolo, i < 2)}<span class="badge">${c.supercar ? "Supercar" : "Sportiva"}</span></div>
      <div class="card-body scl-b">
        <div><div class="scl-t">${esc(titolo)}</div>${c.versione ? `<div class="scl-v">${esc(c.versione)}</div>` : ""}</div>
        <div class="scl-p"><b>${eur(c.prezzo)}</b><span>prezzo dell'annuncio</span></div>
        ${sclMercato(c)}
        ${riga ? `<div class="scl-r">${esc(riga)}</div>` : ""}
        <div class="scl-chi">${dove ? `<span>${esc(dove)}</span>` : ""}<span>${c.venditore === "commerciante" ? "Salone: " : "Venditore: "}${esc(chi)}</span>${giorni ? `<span>${giorni}</span>` : ""}</div>
        <span class="btn scl-go">Apri la scheda ${ICON.next}</span>
      </div>`;
  // 23/11 sera (cliente): come le altre auto, la scheda completa di Scovo (studio, venditore, contatto), non il portale
  return `<button class="card scl-card" data-act="open" data-v="${c.id}" aria-label="${esc(titolo)}, ${eur(c.prezzo)}, apri la scheda">${dentro}</button>`;
}
/* riquadro in cima agli affari: porta alla vetrina; il numero c'è solo se il server lo ha già in memoria */
function sclBanner(){
  if (!canBrowse() || !tabOk(SCL)) return "";
  const n = S.sclTot;
  return `<button class="scl-banner" data-act="tab" data-v="${SCL}"><span class="scl-banner-ic" aria-hidden="true">🏎</span><span class="scl-banner-t"><b>Sportive e supercar in Lombardia${n ? `: ${num(n)} auto` : ""}</b><small>Solo opportunità di privati sotto i 180.000 €, con il guadagno</small></span><span class="scl-banner-go" aria-hidden="true">${ICON.next}</span></button>`;
}
function viewScl(){
  const v = S.scl, f = S.sclF, tutte = (v && v.items) || [], l = sclFiltrate(), n = Math.min(l.length, S.sclN || SCL_PASSO);
  const perMarca = {}; sclFiltrate(true).forEach(c => perMarca[c.marca] = (perMarca[c.marca] || 0) + 1);
  if (f.marca && !perMarca[f.marca]) perMarca[f.marca] = 0;          // la marca scelta resta nella tendina anche a zero
  const marche = Object.keys(perMarca).sort((a, b) => a.localeCompare(b, "it"));
  const attivi = !!(f.marca || f.vend || f.pmin !== "" || f.pmax !== "" || f.gruppo || f.sotto || f.cong);
  const prep = !!(v && v.in_caricamento);
  const sub = !v ? "Carico…" : prep ? "Sto preparando l'elenco…" : v.errore ? "Non riesco a caricare le auto" : attivi ? `${num(l.length)} di ${num(tutte.length)} auto` : `${num(tutte.length)} auto${v.totale > tutte.length ? " (le più care di " + num(v.totale) + ")" : ""}`;
  const chip = (act, val, cur, txt) => `<button class="chip" data-act="${act}" data-v="${val}" aria-pressed="${cur === val}">${txt}</button>`;
  const SEZ = TABS.filter(([id]) => ["affari","trattare","incidentate","economiche","supercar",SCL].includes(id) && tabOk(id));
  const right = `<div class="top-act"><button class="refresh${S.sclLoading ? " spinning" : ""}" data-act="scl-reload" aria-label="Aggiorna l'elenco">${ICON.refresh}</button>${avatarBtn()}</div>`;
  const filtri = `<div class="ctl-row">${SEZ.length > 1 ? `<nav class="cats" aria-label="Sezioni">${SEZ.map(([id,lb,p]) => `<button class="cat" data-act="tab" data-v="${id}" aria-current="${S.route === id ? "page" : "false"}"><span class="cat-ic"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg></span><span class="cat-l">${lb}</span></button>`).join("")}</nav>` : ""}
</div>
    <div class="scl-f" role="group" aria-label="Filtri">
      ${chip("scl-gruppo", "supercar", f.gruppo, "Supercar")}${chip("scl-gruppo", "sportive", f.gruppo, "Sportive")}
      <label class="qsel on"><span class="sr">Ordina per</span><select id="scl-ord"><option value="guadagno" ${!f.ord || f.ord === "guadagno" ? "selected" : ""}>Ordina: guadagno</option><option value="sconto" ${f.ord === "sconto" ? "selected" : ""}>Ordina: sconto sul mercato</option><option value="prezzo" ${f.ord === "prezzo" ? "selected" : ""}>Ordina: prezzo</option></select></label>
      <label class="qsel ${f.marca ? "on" : ""}"><span class="sr">Marca</span><select id="scl-marca">${opts(marche.map(m => [m, m + " (" + perMarca[m] + ")"]), f.marca, "Marca")}</select></label>
      <label class="qsel ${f.pmin !== "" ? "on" : ""}"><span class="sr">Prezzo minimo</span><select id="scl-pmin">${opts(SCL_PREZZI.map(x => [x, "Da " + num(x) + " €"]), f.pmin, "Prezzo da")}</select></label>
      <label class="qsel ${f.pmax !== "" ? "on" : ""}"><span class="sr">Prezzo massimo</span><select id="scl-pmax">${opts(SCL_PREZZI.map(x => [x, "Fino a " + num(x) + " €"]), f.pmax, "Prezzo fino a")}</select></label>
      ${attivi ? `<button class="chip clear" data-act="scl-reset">Azzera</button>` : ""}
    </div>`;
  const vuoto = !v ? `<div class="empty"><span class="meta">Carico le auto…</span></div>`
    : prep ? `<div class="empty" role="status"><strong style="font:700 19px var(--disp)">Sto preparando l'elenco…</strong><span class="meta">Ci vuole qualche minuto. La pagina si aggiorna da sola.</span></div>`
    : v.errore ? `<div class="empty"><strong style="font:700 19px var(--disp)">${esc(v.errore === "non disponibile" ? "Elenco non disponibile in questo momento" : v.errore)}</strong><button class="btn" data-act="scl-reload">Riprova</button></div>`
    : `<div class="empty"><span class="empty-ic">${ICON.search}</span><strong style="font:700 19px var(--disp)">${tutte.length ? "Nessuna auto con questi filtri" : "Nessuna auto in questo momento"}</strong>${tutte.length ? `<button class="btn" data-act="scl-reset">Togli i filtri</button>` : `<button class="btn" data-act="scl-reload">Aggiorna</button>`}</div>`;
  return header("Sportive e supercar in Lombardia", sub, right, "Scovo") + `${filtri}</header>
  <main class="list" aria-live="polite">
    <div class="tip inc-tip"><span class="eur" aria-hidden="true">★</span><span>Solo opportunità: sportive e supercar di privati in Lombardia, sotto i 180.000 €, con il prezzo sotto il mercato. Mercato e guadagno sono quelli calcolati da Scovo con almeno 5 auto di confronto, come per gli affari.</span></div>
    ${l.length ? `<div class="scl-grid">${l.slice(0, n).map(sclCard).join("")}</div>${l.length > n ? `<button class="btn scl-piu" data-act="scl-piu">Mostra altre ${Math.min(SCL_PASSO, l.length - n)} (${num(l.length - n)} rimaste)</button>` : ""}` : vuoto}
  </main>`;
}

function botBanner(n){
  const b = S.bot, bits = [];
  if (S.brands.length) bits.push(S.brands.join(", "));
  if (b.modello) bits.push(cap(b.modello));
  if (S.min !== "" || S.max !== "") bits.push(S.min !== "" && S.max !== "" ? eur(S.min) + "–" + eur(S.max) : S.min !== "" ? "da " + eur(S.min) : "fino a " + eur(S.max));
  if (b.guadagno_min) bits.push("guadagno da " + eur(b.guadagno_min));
  if (S.stato !== "tutte") bits.push(S.stato === "sane" ? "senza danni" : "con danni");
  if (S.zona && S.zona !== "tutte") bits.push((ZONE_ALL.find(z => z[0] === S.zona) || ["", ""])[1]);
  if (b.anno_min) bits.push("dal " + b.anno_min);
  if (b.km_max) bits.push("max " + num(b.km_max) + " km");
  if (b.fonte) bits.push(cap(b.fonte));
  return `<section class="bot-banner" aria-label="Risposta di Scovo">
    <div class="bb-top"><span class="bb-ic" aria-hidden="true">${MIC}</span><b>${n} ${n === 1 ? "auto" : "auto"} per te</b>
      ${A.speaking ? `<button class="link bb-stop" data-act="bot-zitto">Basta voce</button>` : b.testo ? `<button class="link bb-stop" data-act="bot-ripeti">Riascolta</button>` : ""}</div>
    ${b.testo ? `<p class="bb-txt${b.open ? " open" : ""}">${esc(b.testo)}</p>${!b.open && b.testo.length > 120 ? `<button class="link bb-more" data-act="bb-more">Leggi tutta la risposta</button>` : ""}` : ""}
    ${bits.length ? `<div class="bb-tags">${bits.map(t => `<span>${esc(t)}</span>`).join("")}</div>` : ""}
    <div class="bb-act"><button class="btn" data-act="reset">Togli filtri</button></div>
  </section>`;
}

/* ---------- scheda: conti ---------- */
function boxV1(c){ return `
      <div class="box">
        <div class="row"><span class="k">Prezzo richiesto</span><span class="v">${eur(c.prezzo)}</span></div>
        <div class="row"><span class="k">Riparazioni<span class="only-wide"> (solo pezzi)</span></span><span class="v ${c.rip_hi ? "warn" : ""}">${ripTxt(c)}</span></div>
        <div class="row" style="border-bottom:0"><span class="k">Rivendita veloce</span><span class="v">${c.economica && !c.mercato ? "da stimare" : eur(c.riv)}</span></div>
        <div class="note">${c.economica && !c.mercato ? "Per questa auto non abbiamo ancora un prezzo di mercato affidabile." : `Il ${S.sconto}% sotto la media del mercato (${eur(c.mercato)}): un prezzo giusto per rivendere.`}${c.economica ? " Auto non ancora controllata a mano: guarda bene foto e descrizione." : ""}</div>
        <div class="row total"><span class="k">Guadagno stimato</span><span class="v">${gainTxt(c)}</span></div>
        <div class="note" style="border:0;margin-top:-8px">Già tolti i costi del commerciante: al massimo ${eur(S.costs)} fissi (tagliando e pulizia) più i pezzi.${c.rip_hi ? " Più spendi in riparazioni, meno guadagni." : ""}</div>
      </div>`; }
const VOCI = {ricambi: "Ricambi", manodopera: "Manodopera e verniciatura", passaggio: "Passaggio e pratiche", trasporto: "Trasporto / ritiro",
  diagnosi_revisione: "Diagnosi e revisione", preparazione: "Preparazione e pulizia", vendita: "Costi di vendita", garanzia: "Garanzia (accantonamento)",
  giacenza: "Giacenza", iva_margine: "IVA (regime del margine)", costi_commerciante: "Tagliando e pulizia"};
const ORIG = {annuncio: "dall'annuncio", stima_ricambi: "ricerca prezzi pezzi", config: "impostazione", stima: "stima prudente"};
function pct(x){ return Math.round(x * 1000) / 10 + "%"; }
/* 12/11 margini precisi: guadagno netto stimato (secondo numero; il margine lordo resta quello sopra) */
const VOCI_NETTO = {trattativa: "Sconto di trattativa in vendita", passaggio: "Passaggio di proprietà",
  preparazione: "Preparazione (pulizia, tagliando, ritocchi)", garanzia: "Garanzia legale", ricambi_difetti: "Ricambi e difetti già stimati",
  iva_margine: "IVA sul margine (22/122)"};
function nettoTag(c){ return c.netto != null && !c.supercar ? `<small class="netto-tag">netto ${c.netto < 0 ? "−" : "~"}${eur(Math.abs(c.netto))}</small>` : ""; }
function boxNetto(c){
  if (c.netto == null || !c.costi_netto) return "";
  const k = c.costi_netto, voci = Object.keys(VOCI_NETTO).filter(x => k[x]).map(x => `<div class="row"><span class="k">${VOCI_NETTO[x]}${x === "trattativa" ? ` <small>· ${pct(k.sconto_pct || 0)}, ${esc(k.sconto_da || "")}</small>` : ""}</span><span class="v" style="font-size:16px">−${eur(k[x])}</span></div>`).join("");
  return `<details class="netto-box"><summary class="row total"><span class="k">Guadagno netto stimato</span><span class="v ${c.netto < 0 ? "warn" : ""}">${c.netto < 0 ? "−" : "~"}${eur(Math.abs(c.netto))}</span></summary>
    <div class="netto-voci">${voci}<div class="note" style="border:0">Rivendita meno prezzo e costi tipici di un commerciante. È una stima: i costi veri dipendono dalla tua attività.</div></div></details>`;
}
function rivComm(p, v){
  const r = (v && v.rivendita_commercianti) || p.rivendita_commercianti;
  if (!r || !r.R) return "";
  const t = r.fonte === "venduti" ? `ultimo prezzo di ${r.n_venduti} auto uguali vendute da commercianti${r.giorni_vendita != null ? `, in media in ${Math.round(r.giorni_vendita)} giorni` : ""}`
    : `${r.n_attivi} auto uguali in vendita da commercianti, meno lo sconto osservato (${pct(r.sconto || 0)})`;
  return p.R_da === "commercianti" ? `<div class="note">Rivendita abbassata dai commercianti: ${t}.</div>`
    : `<div class="note">Rivendita dei commercianti più alta del mercato: non usata (${t}); la rivendita resta quella del mercato.</div>`;
}
function boxPolicy(c, v){
  const p = c.pv, row = (k, val, cls) => `<div class="row"><span class="k">${k}</span><span class="v ${cls || ""}">${val}</span></div>`;
  const ok = p.categoria === "opportunita";
  let h = `<div class="box">
    <div class="row"><span class="k"><b>${esc(p.etichetta || "")}</b></span><span class="v ${ok ? "" : "warn"}" style="font-size:15px">${esc(p.campione || "")}</span></div>
    ${row("Prezzo di acquisto", eur(c.prezzo))}
    ${p.M != null ? row(`Prezzo di mercato M <small>(${v && v.metodo === "modello" ? "modello su " + p.n + " annunci dello stesso modello" : p.n + " confronti"}, per anno e km di questa auto)</small>`, eur(p.M)) : row("Confronti validi", p.n || 0)}
    ${p.L != null ? row("Prezzo basso L <small>(25° percentile)</small>", eur(p.L)) : ""}
    ${p.riduzione != null ? row(`Riduzione prudenziale <small>(fascia ${esc(p.fascia || "")})</small>`, "−" + pct(p.riduzione)) : ""}
    ${p.R != null ? (p.perizia_giu ? row(p.R_da === "commercianti" ? "Rivendita R <small>(dai commercianti)</small>" : "Rivendita prudente R", eur(p.R_calcolo)) + row("Stima del perito più bassa <small>(si usa la più prudente)</small>", "−" + eur(p.perizia_giu))
        : row(p.R_da === "commercianti" ? "Rivendita R <small>(dai commercianti)</small>" : "Rivendita prudente R", eur(p.R_finale != null ? p.R_finale : p.R))) : ""}
    ${rivComm(p, v)}`;
  if (v && v.R != null && p.R_da !== "commercianti") h += `<div class="note">R = il più basso tra M ridotto (${eur(v.centrale_ridotto)}) e L (${eur(v.L)})${v.perdita_storico_danno ? `, meno ${eur(v.perdita_storico_danno)} per lo storico del danno` : ""}. Sono prezzi richiesti negli annunci, non vendite concluse.</div>`;
  if (v && v.costi) {
    h += Object.entries(v.costi).filter(([, x]) => x.euro).map(([k, x]) => `<div class="row"><span class="k">${esc(VOCI[k] || k)} <small>· ${esc(ORIG[x.origine] || x.origine)}</small></span><span class="v" style="font-size:16px">−${eur(x.euro)}</span></div>`).join("");
    if (v.riserva && v.riserva.euro) h += row(`Riserva imprevisti <small>· ${esc(v.riserva.nota || "")}</small>`, "−" + eur(v.riserva.euro));
  } else if (p.totale_costi != null) h += row("Costi e riserva", "−" + eur(p.totale_costi + (p.riserva || 0)));
  h += p.margine != null ? `<div class="row total"><span class="k">Margine operativo prudente</span><span class="v" style="${p.margine < (p.soglia || 0) ? "color:var(--warn)" : ""}">${gainTxt(c)}</span></div>
    ${boxNetto(c)}
    <div class="note" style="border:0;margin-top:-8px">${p.difetto_costo ? `Già tolti ${eur(p.difetto_costo)} per un difetto scritto nell'annuncio${p.difetto ? " (" + esc(p.difetto) + ")" : ""}. ` : ""}${p.soglia ? `Soglia minima richiesta: ${eur(p.soglia)}.` : ""} Non è un utile netto dopo le imposte; l'auto e le condizioni d'acquisto vanno sempre verificate.</div>` : "";
  if (p.sconto_pct != null && p.margine == null) h += `<div class="note" style="border:0">Prezzo ${p.sconto_pct}% sotto la media di ${p.n} annunci uguali in Europa. Con la rivendita prudente e i costi di import il margine non è garantito: è un'auto da trattare.</div>`;
  h += `</div>`;
  if (!v) return h + `<div class="skel"><div class="bar"></div></div>`;
  const li = a => a.map(x => `<li>${esc(x)}</li>`).join("");
  if ((v.mancanti || []).length) h += `<div class="note" style="border:0">Dati mancanti: ${esc(v.mancanti.join(", "))}.</div>`;
  return h;
}

/* ---------- 12/11: parere del perito (perizia AI da commerciante, ai/perizia.py) ---------- */
const PERITO_RISCHI = {versione_dubbia: "Versione", km_sospetti: "Chilometri", difetti_dichiarati: "Difetti",
  prezzo_troppo_basso: "Prezzo basso", possibile_truffa: "Possibile truffa", altro: "Da sapere"};
function boxPerito(pe, c){
  if (!pe || !pe.giudizio) return "";
  const g = pe.giudizio, fb = pe.prezzo_vendita, gv = pe.giorni_vendita, p = c.pv || {};
  const col = g === "affare" ? "var(--good)" : g === "caro" || g === "da verificare" ? "var(--warn)" : "var(--ink)";
  const row = (k, v) => `<div class="row"><span class="k">${k}</span><span class="v" style="font-size:16px">${v}</span></div>`;
  const rischi = (pe.rischi || []).filter(r => r && r.nota);
  return `<section class="d-sec perito"><h2>Parere del perito</h2><div class="box">
    <div class="row"><span class="k">Giudizio</span><span class="v" style="color:${col};font-size:17px">${esc(g.charAt(0).toUpperCase() + g.slice(1))}</span></div>
    ${fb && pe.dati_sufficienti !== false ? row("Si rivende a <small>(forbice realistica)</small>", `${eur(fb.basso)} – ${eur(fb.alto)}`) + row("Stima media", eur(fb.medio)) : row("Prezzo di vendita", "dati insufficienti")}
    ${pe.acquisto_max ? row("Da commerciante, pagala al massimo", eur(pe.acquisto_max)) : ""}
    ${gv ? row("Tempi di vendita", gv.min === gv.max ? `circa ${gv.min} giorni` : `${gv.min}–${gv.max} giorni`) : ""}
    ${pe.motivazione ? `<div class="note" style="border:0">${esc(pe.motivazione)}</div>` : ""}
    ${p.perizia_giu ? `<div class="note" style="border:0">La stima del perito è più bassa della nostra rivendita (${eur(p.R_calcolo)}): il guadagno mostrato usa la cifra più prudente (−${eur(p.perizia_giu)}).</div>` : ""}
  </div>${rischi.length ? `<ul class="checks">${rischi.map(r => `<li${r.gravita === "alta" ? ' style="color:var(--warn)"' : ""}><b>${esc(PERITO_RISCHI[r.tipo] || "Da sapere")}:</b> ${esc(r.nota)}</li>`).join("")}</ul>` : ""}
  <p class="hint dock-note">Perizia scritta da un'AI sui dati dell'annuncio e sulle auto simili vendute e in vendita${pe.data ? " (" + esc(pe.data) + ")" : ""}: va sempre confermata guardando l'auto.</p></section>`;
}

/* ---------- 7/11: scheda trattativa e rivendita ---------- */
function meter(v, label){
  const col = v >= 7 ? "var(--good)" : v >= 4 ? "var(--tag)" : "var(--warn)";
  return `<div class="tr-meter" role="img" aria-label="${label}: ${v} su 10"><div class="tr-bar"><i style="width:${v * 10}%;background:${col}"></i></div><b style="color:${col}">${v}/10</b></div>`;
}
function boxTop(t){
  if (!t || !t.parere) return "";
  const f = t.flash || [];
  const val = x => x.tipo === "eur" ? eur(x.v) : esc(x.v);
  return `<section class="tr-top" aria-label="In breve">
    <div class="tr-flash">${f.map(x => `<div class="tr-f ${esc(x.tono || "")}"><span>${esc(x.k)}</span><b>${val(x)}</b></div>`).join("")}</div>
    <div class="tr-parere ${esc(t.parere.tono)}"><h2>${esc(t.parere.giudizio)}</h2><p>${esc(t.parere.testo)}</p></div>
  </section>`;
}
function grassetto(x){ return esc(x).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>"); }
/* 10/11 notte (cliente: "troppo a bocconi, deve sembrare un design da 100k"): niente riquadri dentro riquadri.
   Una superficie sola per sezione, gerarchia fatta coi caratteri, righe sottili, e UN elemento forte: la scala dei
   prezzi (offri, chiudi, chiesta, non oltre, mercato) dove si vede a colpo d'occhio lo spazio per guadagnare. */
const e2 = v => String(Math.round(v)).replace(/\B(?=(\d{3})+(?!\d))/g, ".") + " €";
/* 10/11 notte (cliente: "fallo come li fa Apple"): linguaggio di iOS. Una scheda riassunto con UN numero grande
   (come Salute/Borsa), la barra a capsula col punto (come Meteo), poi elenchi raggruppati con etichetta a sinistra e
   valore a destra, intestazione piccola sopra e nota grigia sotto (come Impostazioni). Carattere di sistema. */
function apRiga(k, v, tono, sub){ return `<div class="ap-row"><div class="ap-k"><span>${k}</span>${sub ? `<small>${sub}</small>` : ""}</div><b class="${tono || ""}">${v}</b></div>`; }
function apGruppo(titolo, righe, nota){ return righe ? `<h3 class="ap-head">${titolo}</h3><div class="ap-list">${righe}</div>${nota ? `<p class="ap-foot">${nota}</p>` : ""}` : ""; }
function boxParere(t, extra){
  const pa = t.parere, bl = {}; (pa.blocchi || []).forEach(b => { bl[b.tipo] = b; });
  const n = (b, k) => { const x = b && (b.numeri || []).find(y => y.k === k); return x ? x.v : null; };
  const chiesta = n(bl.prezzo, "Chiesta"), merc = n(bl.prezzo, "Mercato"), sotto = n(bl.prezzo, "Sotto di"), sopra = n(bl.prezzo, "Sopra di");
  const offri = n(bl.trattativa, "Offri"), chiudi = n(bl.trattativa, "Chiudi a"), oltre = n(bl.trattativa, "Non oltre");
  const ann = n(bl.rivendita, "Annuncio a"), vend = n(bl.rivendita, "Si chiude a"), netto = n(bl.rivendita, "Netto"), tempo = n(bl.rivendita, "Tempo");
  const tono = pa.tono === "good" ? "good" : pa.tono === "warn" ? "warn" : "info";
  const eroe = netto != null ? {v: netto, segno: netto > 0 ? "+" : "", cap: "Guadagno netto stimato dopo la trattativa, tolti i costi", tono: netto > 0 ? "good" : "warn"}
    : sotto ? {v: sotto, segno: "", cap: "Sotto il valore di mercato", tono: "good"} : null;
  let barra = "";
  if (merc && offri && chiesta && merc > offri && chiesta >= offri && chiesta <= merc) {
    const x = (chiesta - offri) / (merc - offri) * 100;
    barra = `<div class="ap-g" role="img" aria-label="Offri ${e2(offri)}, prezzo chiesto ${e2(chiesta)}, mercato ${e2(merc)}">
      <div class="ap-g-top"><span style="left:${Math.max(14, Math.min(86, x))}%">Chiesta ${e2(chiesta)}</span></div>
      <div class="ap-g-t"><i style="left:${x}%"></i></div>
      <div class="ap-g-l"><span>Offri <b>${e2(offri)}</b></span><span>Mercato <b>${e2(merc)}</b></span></div></div>`;
  }
  const acquisto = (chiesta ? apRiga("Prezzo chiesto", e2(chiesta)) : "") + (merc ? apRiga("Valore di mercato", e2(merc)) : "")
    + (offri ? apRiga("Offri", e2(offri), "info") : "") + (chiudi ? apRiga("Chiudi a", e2(chiudi)) : "") + (oltre ? apRiga("Non oltre", e2(oltre), "warn") : "");
  const rivendita = (ann ? apRiga("Metti l'annuncio a", e2(ann)) : "") + (vend ? apRiga("Si vende a", e2(vend)) : "")
    + (tempo ? apRiga("Tempo di vendita", esc(String(tempo)).replace("~", "circa ").replace(" gg", " giorni")) : "")
    + (netto != null ? apRiga("Guadagno dopo la trattativa", (netto > 0 ? "+" : "") + e2(netto), netto > 0 ? "good" : "warn") : "") + (extra || "");
  const att = bl.attenzione ? (bl.attenzione.punti || []).map(x => `<div class="ap-row"><div class="ap-k"><span>${esc(x)}</span></div><i class="ap-warn" aria-hidden="true">!</i></div>`).join("") : "";
  return `<div class="ap">
    <div class="ap-card ap-hero">
      <div class="ap-cat ${tono}"><i aria-hidden="true"></i>Il nostro parere</div>
      <h2>${esc(pa.giudizio)}</h2>
      ${eroe ? `<p class="ap-cap ap-cap-top">${eroe.cap}</p><div class="ap-num ${eroe.tono}">${eroe.segno}${e2(eroe.v).replace(" €", "")}<span>€</span></div>` : ""}
      ${barra}
    </div>
    ${apGruppo("Acquisto", acquisto, bl.trattativa && esc(bl.trattativa.testo || ""))}
    ${apGruppo("Rivendita", rivendita, bl.rivendita && esc(bl.rivendita.testo || ""))}
    ${apGruppo("Da controllare", att, "")}
  </div>`;
}
function boxVenditore(c){
  if (!c || !(c.righe || []).length) return "";
  const tono = c.tono === "good" ? "good" : c.tono === "warn" ? "warn" : "info";
  const seg = Array.from({length: 10}, (_, i) => `<i class="${i < c.voto ? "on" : ""}"></i>`).join("");
  return `<section class="d-sec tr"><div class="ap">
    <h3 class="ap-title">Il venditore</h3>
    <div class="ap-card ap-vd ${tono}">
      <div class="ap-vd-top"><div><span class="ap-sub">Disponibilità a trattare</span><b>${esc(c.sintesi || "")}</b></div><div class="ap-voto" role="img" aria-label="${c.voto} su 10">${c.voto}<span>/10</span></div></div>
      <div class="ap-seg" aria-hidden="true">${seg}</div>
    </div>
    <div class="ap-list">${c.righe.map(r => /^abbassato /.test(r.v) ? apRiga("Ha abbassato", esc(r.v.replace(/^abbassato /, "").replace(" · ", ", ")), r.tono) : apRiga(esc(r.k), esc(r.v.replace(" · ", ", ")), r.tono)).join("")}</div>
    ${c.attesa ? `<h3 class="ap-head">Cosa aspettarsi</h3><div class="ap-card ap-text">${esc(c.attesa)}</div>` : ""}
  </div></section>`;
}
function boxVendute(mk){
  if (!mk) return "";
  const casi = mk.casi || [];
  if (!casi.length && !mk.giorni_vendita) return "";
  const gg = n => n <= 7 ? "good" : n <= 21 ? "" : "warn";
  const nota = [mk.giorni_vendita ? `In media un'auto uguale si vende in ${mk.giorni_vendita} giorni` : "",
    mk.trend != null && Math.abs(mk.trend) >= 2 ? `prezzi ${mk.trend > 0 ? "in salita" : "in calo"} del ${Math.abs(mk.trend)}% nell'ultimo mese` : ""].filter(Boolean).join("; ");
  return `<section class="d-sec tr"><div class="ap"><h3 class="ap-title">Vendute di recente</h3>
    ${casi.length ? `<div class="ap-list">${casi.map(c => apRiga(e2(c.prezzo), `${c.giorni} ${c.giorni === 1 ? "giorno" : "giorni"}`, gg(c.giorni) + " det",
        [c.anno, c.km != null ? num(c.km) + " km" : "", c.dove ? esc(c.dove) : ""].filter(Boolean).join(", "))).join("")}</div>` : ""}
    ${nota ? `<p class="ap-foot">${nota}.</p>` : ""}</div></section>`;
}
function rigaChiesto(c){
  return (c.rip_hi ? apRiga("Riparazioni", ripTxt(c), "warn", "solo pezzi") : "") + apRiga("Guadagno al prezzo chiesto", gainTxt(c), "good");
}
function boxTrattativa(t, extra){
  if (!t || !t.parere) return "";
  const pa = t.parere, mk = t.mercato, ds = t.da_sapere;
  let h = `<section class="d-sec tr">${(pa.blocchi || []).length ? boxParere(t, extra)
      : `<div class="tr-parere ${esc(pa.tono)}"><span class="tr-lab">Il nostro parere</span><h2>${esc(pa.giudizio)}</h2>${(pa.paragrafi || []).map(x => `<p>${grassetto(x)}</p>`).join("")}</div>`}
    ${t.messaggio ? `<button class="ap-btn" data-act="copy-msg">Copia il messaggio per il venditore</button>` : ""}</section>`;
  h += boxVenditore(t.comportamento);
  if (mk) h += boxVendute(mk);
  const STIME = "Stime dai nostri dati: un annuncio sparito è quasi sempre un'auto venduta, ma vediamo l'ultimo prezzo dell'annuncio, non quello finale.";
  const tec = ds ? (ds.kw ? apRiga("Potenza", `${ds.kw} kW (${ds.cv} CV)`) : "") + (ds.classe_euro ? apRiga("Classe", esc(ds.classe_euro) + " probabile") : "")
    + (ds.bollo_anno ? apRiga("Bollo", "~" + eur(ds.bollo_anno) + "/anno") : "") + (ds.passaggio ? apRiga("Passaggio", eur(ds.passaggio[0]) + "–" + eur(ds.passaggio[1])) : "") : "";
  h += tec ? `<div class="ap">${apGruppo("Dati tecnici", tec, STIME)}</div>` : `<p class="hint dock-note">${STIME}</p>`;
  return h;
}
function c_prezzo(t){ const d = S.detail[S.sel]; return d && d.prezzo; }

/* ---------- 18/11 variante 5: scheda auto in sezioni (Prezzo e guadagno, Auto, Stato, Mercato e riparazioni, Avvisi) ---------- */
function dSez(titolo, corpo){ return `<section class="k5-sec" aria-label="${titolo}"><h2 class="k5-h">${titolo}</h2>${corpo}</section>`; }
function dPrezzo(c, d){
  // in alto: prezzo e guadagno grandi (gli stessi numeri della card), poi i conti completi già esistenti
  const tag = c.pv ? (c.pv.sconto_pct != null && c.pv.margine == null ? "Sotto la media degli annunci" : c.pv.etichetta || "") : "";
  const sum = `<div class="k5-sum">
      <div class="k5-sum-r"><div class="k5-p"><span>Prezzo</span><b>${eur(c.prezzo)}</b></div>
        ${c.gain > -1e5 || c.pv || c.economica ? `<div class="k5-g"><span>${gainLbl(c)}</span><b>${gainTxt(c)}</b>${nettoTag(c)}</div>` : ""}</div>
      ${tag ? `<p class="k5-tag">${ICON.spark}<span>${esc(tag)}</span></p>` : ""}
      ${c.avviso_verifica ? `<p class="k5-warn">⚠︎ Verificare prima di pagare · leggi gli avvisi in fondo</p>` : ""}
    </div>`;
  return dSez("Prezzo e guadagno", `${sum}
    ${c.trattare ? `<div class="note-box" role="note"><b>Da trattare.</b> Al prezzo chiesto (${eur(c.prezzo)}) il margine è sotto il minimo. Chiedi uno sconto di ${eur(c.trattare.sconto)} e offri ${eur(c.trattare.prezzo_obiettivo)}: a quel prezzo il guadagno stimato è di ${eur(c.trattare.margine)}.</div>` : ""}
    ${vizCosti(c)}
    ${dConto(c.pv ? boxPolicy(c, d && !d.err ? d.valutazione : null) : d && !d.err && d.trattativa && d.trattativa.parere && (d.trattativa.parere.blocchi || []).length ? "" : vizCosti(c) ? "" : boxV1(c))}`);
}
function dConto(h){
  // il conto voce per voce resta tutto, ma chiuso: si apre con un tocco (lo stato aperto/chiuso si ricorda per la sessione)
  if (!h) return "";
  return `<details class="k5-conto"${S.contoAperto ? " open" : ""}><summary><span>Il conto voce per voce</span><small>costi e margine</small></summary>${h}</details>`;
}
function dMercato(c){
  // le stesse tre cifre che prima stavano in fondo alla card (Riparazioni, Rivendita, Mercato)
  const r = c.economica ? apRiga("Mercato", c.mercato ? "~" + eur(c.mercato) : "da stimare") + apRiga("Rivendita", c.mercato ? eur(c.riv) : "—")
    : (c.mercato ? apRiga("Mercato", eur(c.mercato)) : "") + apRiga("Rivendita", c.riv ? eur(c.riv) : "—") + apRiga("Riparazioni", ripTxt(c), c.rip_hi ? "warn" : "", c.rip_hi ? "solo pezzi" : "");
  return `<div class="ap-list">${r}</div>`;
}

/* ---------- viste: scheda auto ---------- */
const ESITI = [["contattato","Contattato"],["trattativa","In trattativa"],["comprata","Comprata"],["venduta","Rivenduta a … €"],["scartata","Non mi interessa"]];
function viewDetail(){
  const base = (S.cars || []).find(c => c.id === S.sel) || S.detail[S.sel];
  const d = S.detail[S.sel];
  if (!base || base.err) {
    return `<div class="detail"><header class="top"><div class="top-row"><button class="link" data-act="back">${ICON.back} Indietro</button></div></header><main class="list">${
      d && d.err ? `<div class="empty"><strong style="font:700 19px var(--disp)">${esc(d.err)}</strong><button class="btn" data-act="back">Torna alle auto</button></div>`
      : `<div class="skel"><div class="photo"></div><div class="bar"></div><div class="bar s"></div></div>`}</main></div>`;
  }
  const c = Object.assign({}, base, d && !d.err ? d : {}, base.pv ? {pv: base.pv} : {}, numeri(base));
  const photos = (d && d.foto_tutte && d.foto_tutte.length) ? d.foto_tutte : (c.foto ? [c.foto] : []);
  const pezzi = (d && d.pezzi) || [];
  const desc = d ? (d.descrizione || "") : "";
  const longDesc = desc.length > 260 && !S.descOpen;
  const contact = d && d.tel ? {icon: ICON.phone, label: "Chiama il venditore", note: "Il venditore ha scritto il numero nell'annuncio"}
                             : c.chat_subito ? {icon: ICON.chat, label: "Contatta con la chat di Subito", note: "Il venditore non mostra il numero: si apre l'annuncio su Subito per scrivergli in chat"}
                             : {icon: ICON.chat, label: "Parla col venditore", note: `Si apre l'annuncio su ${esc(c.fonte || "Subito")} per scrivergli`};
  return `
  <div class="detail">
    <div class="gallery">
      <div class="slides" id="slides" aria-label="Foto">${photos.length ? photos.map((p, i) => `<div class="slide" data-act="foto-full" data-v="${i}" role="button" tabindex="0" aria-label="Apri la foto ${i + 1} di ${photos.length} a schermo intero">${CAR_SVG}${img(p, "Foto " + (i + 1) + " di " + photos.length, i === 0)}</div>`).join("") : `<div class="slide">${CAR_SVG}<span>Nessuna foto</span></div>`}</div>
      <button class="round left" data-act="back" aria-label="Torna all'elenco">${ICON.back}</button>
      ${photos.length > 1 ? `<span class="g-count" id="gcount" aria-live="polite">1/${photos.length}</span>${photos.length <= 12 ? `<div class="dots" id="dots" aria-hidden="true">${photos.map((_, i) => `<i class="${i ? "" : "on"}"></i>`).join("")}</div>` : ""}` : ""}
    </div>
    ${S.full != null && photos.length ? `<div class="lightbox" role="dialog" aria-modal="true" aria-label="Foto a schermo intero">
      <div class="lb-top"><span class="lb-count" id="lbcount">${S.full + 1}/${photos.length}</span><button class="lb-x" data-act="foto-chiudi" aria-label="Chiudi le foto">${ICON.x}</button></div>
      <div class="lb-slides" id="lbs">${photos.map((p, i) => `<div class="lb-s"><img src="${esc(p)}" alt="Foto ${i + 1} di ${photos.length}" decoding="async"></div>`).join("")}</div>
      ${photos.length > 1 && photos.length <= 12 ? `<div class="lb-dots" id="lbdots" aria-hidden="true">${photos.map((_, i) => `<i class="${i === S.full ? "on" : ""}"></i>`).join("")}</div>` : ""}
      ${photos.length > 1 ? `<div class="lb-thumbs" id="lbth">${photos.map((p, i) => `<button class="lb-t" data-act="foto-vai" data-v="${i}" aria-label="Foto ${i + 1}" aria-current="${i === S.full}"><img src="${esc(p)}" alt="" loading="lazy" decoding="async"></button>`).join("")}</div>` : ""}</div>` : ""}
    <div class="d-body k5-d">
      <div class="d-head k5-dh"><h1 class="d-name">${nomeDue(c)}</h1><div class="d-loc">${ICON.pin}<span>${esc([c.anno, c.km ? num(c.km) + " km" : "", c.carb, c.zona].filter(Boolean).join(" · "))}</span></div></div>
      ${dPrezzo(c, d)}
      ${dSez("Auto", `<div class="d-stats"><div><b>${c.km ? num(c.km) : "—"}</b><span>Chilometri</span></div><div><b>${esc(String(c.anno || "—"))}</b><span>Anno</span></div><div><b>${esc(c.carb || "—")}</b><span>Carburante</span></div></div>
        ${schedaTecnica(c, d)}
        ${d ? (desc ? `<p class="desc" style="white-space:pre-line">${esc(longDesc ? desc.slice(0, 240).replace(/\s+\S*$/, "") + "…" : desc)}</p>${longDesc ? `<button class="more-desc" data-act="desc">Leggi tutto</button>` : ""}` : "") : `<div class="skel"><div class="bar"></div><div class="bar s"></div></div>`}`)}
      ${dSez("Stato", `<div class="ap-list">${apRiga("Condizioni", statoTxt(c), c.incidentata || c.rip_hi > 0 ? "warn" : "")}${apRiga("Venditore", c.commerciante ? "Commerciante" : d && d.privato === false ? "Venditore" : "Privato")}${c.aperta ? apRiga("Contatto", "Già contattata", "info") : c.chat_subito && !(d && d.tel) ? apRiga("Contatto", "Solo chat di Subito", "info") : ""}${c.fuori_zona_km != null ? apRiga("Distanza", "Fuori zona · " + c.fuori_zona_km + " km") : ""}${apRiga("Annuncio", esc(c.fonte || "—"))}</div>
        ${pezzi.length ? `<button class="parts-btn" data-act="parts"><span>Cosa comprare per sistemarla · ${pezzi.length} ${pezzi.length === 1 ? "pezzo" : "pezzi"}</span>${ICON.next}</button>`
          : c.rip_hi ? "" : `<div class="ok-box">Nessuna riparazione dichiarata nell'annuncio</div>`}`)}
      ${dSez("Mercato e riparazioni", `${dMercato(c)}
        ${d && !d.err ? vizStorico(c, d.trattativa) : ""}
        ${d && !d.err && d.trattativa ? boxTrattativa(d.trattativa, c.pv || vizCosti(c) ? "" : rigaChiesto(c)) : `<div class="tip"><span class="eur" aria-hidden="true">€</span><span><b>Tratta sempre:</b> più sconto, più guadagno.</span></div>`}
        ${d && !d.err && d.perizia ? boxPerito(d.perizia, c) : ""}`)}
      ${dSez("Avvisi", `${c.avviso_verifica ? `<div class="note-box bad" role="note"><b>Verificare prima di pagare.</b> Alcuni segnali dell'annuncio vanno controllati: guarda l'auto e i documenti dal vivo e non dare soldi prima di averla vista.</div>` : ""}
        ${d && d.controlli && d.controlli.length ? `<ul class="checks">${d.controlli.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
        ${!c.avviso_verifica && !(d && d.controlli && d.controlli.length) ? `<p class="k5-none">Nessun avviso particolare. Guarda comunque l'auto e i documenti dal vivo prima di pagare.</p>` : ""}`)}
      ${perm("auto") && d && !d.err ? boxComprata(c) : ""}
      ${c.aperta || perm("auto") ? `<section class="box fb" style="padding:14px 16px"><h2>Com'è andata?</h2><div class="wrap">${ESITI.map(([v,l]) => `<button class="pill" data-act="esito" data-v="${v}" aria-pressed="${S.esito && S.esito[c.id] === v}">${l}</button>`).join("")}</div><span class="hint">Ci aiuta a trovarti auto migliori.</span></section>` : ""}
      <p class="hint dock-note">Annuncio di un ${c.commerciante ? "commerciante" : d && d.privato === false ? "venditore" : "privato"} su ${esc(c.fonte || "")} · ${esc(c.zona)}</p>${c.chat_subito && !(d && d.tel) ? `<p class="hint dock-note chat-note">${esc(contact.note)}</p>` : ""}
    </div>
    <div class="dock"><div class="dock-in"><div class="dock-row">
      ${d && !d.err && !d.tel ? `<a class="talk" id="talk" data-act="talk-link" href="/api/affari/${c.id}/vai"${MOBILE ? "" : ' target="_blank" rel="noopener"'}>${contact.icon}<span>${contact.label}</span></a>`
          : `<button class="talk" id="talk" data-act="talk" ${d ? "" : 'aria-disabled="true"'}>${contact.icon}<span>${contact.label}</span></button>`}
      ${d && !d.err ? `<button class="talk app-row" data-act="app-open">${ICON.cal}<span>Fissa appuntamento</span></button>` : ""}
    </div>
    </div></div>
  </div>`;
}

/* ---------- 12/11 scheda tecnica (dati dall'API: d.scheda; vedi dealfinder/web/scheda_tecnica.py) ---------- */
function stData(iso){ const t = iso ? new Date(iso) : null; return t && !isNaN(t) ? t.toLocaleDateString("it-IT", {day: "numeric", month: "long"}) : ""; }
function stCella(x){ return `<div class="st-c${x.largo ? " st-wide" : ""}"><dt>${esc(x.label)}</dt><dd>${esc(x.v)}</dd></div>`; }
function schedaTecnica(c, d){
  // 12/11 sera (cliente): un blocchetto compatto. Subito al massimo 6 dati; il resto e gli optional dietro un link.
  const s = d && !d.err ? d.scheda : null;
  const princ = s ? s.principali || [] : [["allestimento","Allestimento",c.allestimento_testo], ["cambio","Cambio",c.cambio ? cap(String(c.cambio)) : null]]
    .filter(x => x[2]).map(([k, label, v]) => ({k, label, v: String(v)}));
  const altri = s ? s.altri || [] : [];
  const voci = s && s.optional ? s.optional.voci || [] : [];
  if (!princ.length && !altri.length && !voci.length) return "";
  S.stAperti = S.stAperti || {};
  const aperto = !!S.stAperti[c.id];
  const n = altri.length + voci.length;
  const resto = aperto ? `<div class="st-resto" id="st-resto-${c.id}">${altri.length ? `<dl class="st-dl">${altri.map(stCella).join("")}</dl>` : ""}
      ${voci.length ? `<div class="st-optl">Optional <span>${voci.length}</span></div><ul class="st-tags">${voci.map(v => `<li>${esc(v)}</li>`).join("")}</ul>` : ""}
      ${s && s.letto_il ? `<p class="st-nota">Dati dall'annuncio, letti il ${esc(stData(s.letto_il))}</p>` : ""}</div>` : "";
  return `<section class="st" aria-label="Scheda tecnica">${princ.length ? `<dl class="st-dl">${princ.map(stCella).join("")}</dl>` : ""}
    ${n ? `<button class="st-link" data-st="opt" data-v="${c.id}" aria-expanded="${aperto}" aria-controls="st-resto-${c.id}">${aperto ? "Meno dati ▴" : "Altri dati e optional ▾"}</button>` : ""}${resto}</section>`;
}
function stRigaElenco(c){
  // allestimento nella riga dei dati dell'elenco solo se non è già nel nome
  const t = c.allestimento_testo;          // chiave della scheda tecnica (c.allestimento è del calcolo dei margini)
  const a = t && !String(c.nome || "").toLowerCase().includes(String(t).toLowerCase()) ? t : null;
  return [c.cambio ? cap(String(c.cambio)) : null, a];
}
$app.addEventListener("toggle", e => { const t = e.target; if (t && t.classList && t.classList.contains("k5-conto")) S.contoAperto = t.open; }, true);
$app.addEventListener("click", e => {
  const t = e.target.closest("[data-st]"); if (!t) return;
  if (t.dataset.st === "opt") { S.stAperti = S.stAperti || {}; const id = Number(t.dataset.v); S.stAperti[id] = !S.stAperti[id]; render({keep:true}); }
});

/* ---------- fogli dal basso ---------- */
function opts(list, cur, vuoto){ return `<option value="">${vuoto}</option>` + list.map(([v,l]) => `<option value="${esc(v)}" ${String(cur) === String(v) ? "selected" : ""}>${esc(l)}</option>`).join(""); }
const P_STEPS = [500,1000,1500,2000,2500,3000,4000,5000,6000,7000,8000,10000,12500,15000,20000,25000,30000,40000];
const KM_STEPS = [10000,20000,30000,50000,75000,100000,125000,150000,180000];
function sheetFilters(){
  const n = filtered().length;
  const base = filtered({brands: [], modello: ""});
  const bc = {}; base.forEach(c => bc[c.marca] = (bc[c.marca] || 0) + 1);
  const marche = Object.keys(bc).sort((a,b) => (a === "Altro") - (b === "Altro") || a.localeCompare(b, "it"));
  const mc = {}; if (S.brands.length) filtered({modello: ""}).forEach(c => { if (c.modello) mc[c.modello] = (mc[c.modello] || 0) + 1; });
  const modelli = Object.keys(mc).sort((a,b) => a.localeCompare(b, "it"));
  const cc = {}; filtered({carb: []}).forEach(c => { const k = carbKey(c.carb); cc[k] = (cc[k] || 0) + 1; });
  const anni = []; for (let y = new Date().getFullYear(); y >= 2007; y--) anni.push([y, String(y)]);
  const seg = (items, cur, act, cols) => `<div class="seg" style="grid-template-columns:repeat(${cols},minmax(0,1fr))">${items.map(([v,l]) => `<button data-act="${act}" data-v="${v}" aria-pressed="${String(cur) === String(v)}">${l}</button>`).join("")}</div>`;
  const sel = (id, label, inner) => `<label class="frow"><span class="frow-k">${label}</span><span class="frow-v" aria-hidden="true">${(inner.match(/<option[^>]*\sselected[^>]*>([^<]*)/) || inner.match(/<option[^>]*>([^<]*)/) || ["", ""])[1].replace("Scegli prima la marca", 'Scegli <span class="only-wide">prima la </span>marca')}</span>${ICON.next}<select id="${id}">${inner}</select></label>`;
  return `
  <div class="sheet-wrap fpanel-wrap" data-act="close-bg"><div class="sheet fpanel" role="dialog" aria-modal="true" aria-labelledby="fh">
    <div class="sheet-head"><h2 id="fh">Filtri</h2><button class="link" data-act="close" aria-label="Chiudi i filtri">Chiudi</button></div>
    <div class="sheet-body">
      <section class="fgrp"><h3>Distanza</h3>
        <div class="pos-centro"><span>Da <b>${esc(centroNome())}</b>${daTe() ? " · tua posizione" : ""}</span><button class="link" data-act="pos-cambia">Cambia posizione</button></div>
        ${seg(RAGGI, S.raggio, "raggio-f", 3)}
      </section>
      <section class="fgrp"><h3>Zona</h3>${seg([["tutte", "Tutte"], ["milano", "Milano"], ["torino", "Torino"], ["novara", "Novara"], ["roma", "Roma"]], ["milano","torino","novara","roma"].includes(S.zona) ? S.zona : "tutte", "zona-f", 5)}</section>
      <section class="fgrp"><h3>Marca e modello</h3><div class="fgrid">
        ${sel("f-marca", "Marca", opts(marche.map(m => [m, m + " (" + bc[m] + ")"]), S.brands[0] || "", "Tutte le marche"))}
        ${sel("f-modello", "Modello", S.brands.length ? opts(modelli.map(m => [m, m + " (" + mc[m] + ")"]), S.modello, "Tutti i modelli") : `<option value="">Scegli prima la marca</option>`)}
      </div></section>
      <section class="fgrp"><h3>Prezzo</h3><div class="fgrid">
        ${sel("f-pmin", "Da", opts(P_STEPS.map(v => [v, num(v) + " €"]), S.min, "Qualsiasi"))}
        ${sel("f-pmax", "A", opts(P_STEPS.map(v => [v, num(v) + " €"]), S.max, "Qualsiasi"))}
      </div></section>
      <section class="fgrp"><h3>Chilometri</h3><div class="fgrid">
        ${sel("f-kmin", "Da", opts(KM_STEPS.map(v => [v, num(v) + " km"]), S.kmMin, "Qualsiasi"))}
        ${sel("f-kmax", "A", opts(KM_STEPS.map(v => [v, num(v) + " km"]), S.kmMax, "Qualsiasi"))}
      </div></section>
      <section class="fgrp"><h3>Anno</h3><div class="fgrid">
        ${sel("f-amin", "Dal", opts(anni.slice().reverse(), S.annoMin, "Qualsiasi"))}
        ${sel("f-amax", "Al", opts(anni, S.annoMax, "Qualsiasi"))}
      </div></section>
      <section class="fgrp"><h3>Alimentazione</h3><div class="fcheck">${CARB.map(([k,l]) =>
        `<button class="fck" data-act="carb" data-v="${k}" aria-pressed="${S.carb.includes(k)}" ${!cc[k] && !S.carb.includes(k) ? "disabled" : ""}><i aria-hidden="true"></i>${l}<span class="n">${cc[k] || 0}</span></button>`).join("")}</div></section>
      <section class="fgrp"><h3>Stato</h3>${seg([["tutte","Tutte"],["sane","Senza danni"],["danni","Con danni"]], S.stato, "stato", 3)}</section>
      ${S.policy ? `<section class="fgrp"><h3>Rivendita</h3><span class="hint">Rivendita prudente calcolata per ogni auto: il più basso tra la mediana ridotta per fascia e il 25° percentile dei confronti equivalenti, meno tutti i costi.</span></section>`
        : `<section class="fgrp"><h3>Rivendita sotto il mercato</h3>${seg([[0,"Pieno"],[5,"−5%"],[10,"−10%"]], S.sconto, "sconto", 3)}
        <span class="hint">I guadagni si ricalcolano subito.</span></section>`}
    </div>
    ${sezioneDi(S.route) !== "supercar" ? `<div class="rs-in-filtri">${rsBarra()}</div>` : ""}
    <div class="sheet-foot fpanel-foot"><button class="btn" data-act="reset">Azzera</button><button class="btn btn-dark" data-act="close" id="show">${n ? `Mostra ${n} auto` : "Nessuna auto: cambia i filtri"}</button></div>
  </div></div>`;
}
function sheetParts(){
  const d = S.detail[S.sel] || {}, base = (S.cars || []).find(c => c.id === S.sel) || d;
  return `
  <div class="sheet-wrap" data-act="close-bg"><div class="sheet" role="dialog" aria-modal="true" aria-labelledby="ph">
    <div class="sheet-head"><h2 id="ph">Cosa comprare</h2><button class="link" data-act="close">Chiudi</button></div>
    <div class="sheet-body" style="gap:0">
      <span class="hint" style="padding-bottom:6px">${esc(base.nome || "")}</span>
      ${(d.pezzi || []).map(it => `<div class="part"><span>${esc(it.pezzo)}${it.link ? `<br><a href="${esc(it.link)}" target="_blank" rel="noopener noreferrer" style="font-size:13px;font-weight:600">Vedi l'offerta più bassa</a>` : ""}</span><b>${it.da === it.a ? eur(it.a) : num(it.da) + "–" + eur(it.a)}</b></div>`).join("")}
      <div class="part-total"><strong>Totale pezzi</strong><b>${ripTxt(base)}</b></div>
      <span class="hint" style="padding:10px 0 4px">Prezzi trovati online per questo modello (pezzi compatibili o usati), manodopera esclusa. Dove c'è scritto "prezzo stimato" non abbiamo trovato un'offerta: chiedi conferma al venditore.</span>

    </div>
  </div></div>`;
}
/* ---------- 3/11: abbonati Max (200 €), dati azienda e appuntamenti col calendario ---------- */
const AP = {az: null, campi: [], ore: [], max: 8, sel: [], giorno: "", nota: "", busy: false, err: "", ok: false, dopo: null, completa: false};
const GG_AP = ["dom","lun","mar","mer","gio","ven","sab"], MESI_AP = ["gen","feb","mar","apr","mag","giu","lug","ago","set","ott","nov","dic"];
const isoAP = d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
const dataAP = iso => { const d = new Date(iso + "T12:00:00"); return GG_AP[d.getDay()] + " " + d.getDate() + " " + MESI_AP[d.getMonth()]; };
async function apCarica(){
  try { const r = await api("/api/me/azienda"); AP.az = r.dati || {}; AP.campi = r.campi || []; AP.completa = !!r.completa;
        AP.ore = r.ore || []; AP.max = r.max || 8; }
  catch (e) { AP.az = {}; AP.campi = []; AP.completa = false; }
  if (!AP.ore.length) for (let h = 9; h <= 19; h++) { AP.ore.push(h + ":00"); if (h < 19) AP.ore.push(h + ":30"); }
}
/* calendario: da lunedì di questa settimana, 3 settimane; si sceglie da oggi a 14 giorni */
function apCalendario(){
  const oggi = new Date(); oggi.setHours(12, 0, 0, 0);
  const fine = new Date(oggi); fine.setDate(fine.getDate() + 14);
  const inizio = new Date(oggi); inizio.setDate(inizio.getDate() - ((oggi.getDay() + 6) % 7));
  let celle = "";
  for (let i = 0; i < 21; i++) {
    const d = new Date(inizio); d.setDate(inizio.getDate() + i);
    const iso = isoAP(d), ok = d >= new Date(isoAP(oggi) + "T00:00:00") && d <= fine;
    const n = AP.sel.filter(x => x.giorno === iso).length;
    celle += ok ? `<button class="cal-d${AP.giorno === iso ? " on" : ""}${n ? " has" : ""}" data-act="ap-giorno" data-v="${iso}" aria-pressed="${AP.giorno === iso}" aria-label="${dataAP(iso)}${n ? ", " + n + " orari scelti" : ""}">${d.getDate()}${n ? `<i>${n}</i>` : ""}</button>`
                : `<span class="cal-d off">${d.getDate()}</span>`;
  }
  const m1 = MESI_AP[inizio.getMonth()], m2 = MESI_AP[fine.getMonth()];
  return `<div class="cal"><div class="cal-mese">${m1 === m2 ? m1 : m1 + " – " + m2}</div>
    <div class="cal-g">${["L","M","M","G","V","S","D"].map(x => `<span>${x}</span>`).join("")}</div>
    <div class="cal-grid">${celle}</div></div>`;
}
function sheetAppuntamento(){
  const base = (S.cars || []).find(c => c.id === S.sel) || S.detail[S.sel] || {};
  if (AP.ok) return `<div class="sheet-wrap" data-act="close-bg"><div class="sheet ap-sheet" role="dialog" aria-modal="true" aria-labelledby="aph">
    <div class="sheet-head"><h2 id="aph">Richiesta inviata</h2><button class="link" data-act="close">Chiudi</button></div>
    <div class="sheet-body"><div class="ap-ok"><b>Ci pensiamo noi.</b> Sentiamo il privato e ti diciamo se siamo riusciti a fissare l'appuntamento in una delle tue date.</div>
    <span class="hint">${esc(base.nome || "")}</span></div>
    <div class="sheet-foot"><button class="btn btn-dark" style="width:100%" data-act="close">Ok</button></div></div></div>`;
  const ore = AP.giorno ? AP.ore.map(o => { const on = AP.sel.some(x => x.giorno === AP.giorno && x.ora === o);
      return `<button class="ap-ora${on ? " on" : ""}" data-act="ap-ora" data-v="${o}" aria-pressed="${on}">${o}</button>`; }).join("") : "";
  const scelte = [...AP.sel].sort((a, b) => (a.giorno + a.ora.padStart(5, "0")).localeCompare(b.giorno + b.ora.padStart(5, "0")));
  return `<div class="sheet-wrap" data-act="close-bg"><div class="sheet ap-sheet" role="dialog" aria-modal="true" aria-labelledby="aph">
    <div class="sheet-head"><div><h2 id="aph">Fissa l'appuntamento</h2><span class="hint">${esc(base.nome || "")}</span></div><button class="link" data-act="close">Chiudi</button></div>
    <div class="sheet-body">
      <div class="ap-tip">Scegli <b>più giorni e orari</b> in cui puoi andare: così troviamo più facilmente un momento che va bene anche al privato.</div>
      <div><div class="lbl">1 · Giorno</div>${apCalendario()}</div>
      <div><div class="lbl">2 · Orari ${AP.giorno ? "di " + dataAP(AP.giorno) : ""}</div>
        ${AP.giorno ? `<div class="ap-ore">${ore}</div>` : `<div class="ap-vuoto">Tocca un giorno nel calendario</div>`}</div>
      <div><div class="lbl">Le tue disponibilità · ${AP.sel.length}/${AP.max}</div>
        ${scelte.length ? `<div class="ap-scelte">${scelte.map(x => `<span class="ap-chip">${dataAP(x.giorno)} · ${x.ora}<button data-act="ap-togli" data-v="${x.giorno}|${x.ora}" aria-label="Togli">×</button></span>`).join("")}</div>`
          : `<div class="ap-vuoto">Ancora nessun orario scelto</div>`}</div>
      <label class="field">Nota per noi (facoltativa)<input id="ap-nota" type="text" maxlength="300" value="${esc(AP.nota)}" placeholder="es. porto il meccanico, chiedo il libretto"></label>
      ${AP.err ? `<span class="err" role="alert">${esc(AP.err)}</span>` : ""}
    </div>
    <div class="sheet-foot"><button class="btn btn-dark" style="width:100%" data-act="ap-send" ${AP.busy || !AP.sel.length ? "disabled" : ""}>${AP.busy ? "Invio…" : AP.sel.length ? "Invia " + AP.sel.length + (AP.sel.length === 1 ? " disponibilità" : " disponibilità") : "Scegli almeno un orario"}</button></div>
  </div></div>`;
}
function sheetAzienda(){
  const d = AP.az || {}, f = k => (AP.campi || []).find(c => c.k === k);
  const campo = (k, extra = "") => { const c = f(k); if (!c) return "";
    return `<label class="field">${esc(c.l)}${c.obbligatorio ? "" : " (facoltativo)"}<input id="az-${k}" type="${k === "email" ? "email" : k === "cellulare" ? "tel" : "text"}" value="${esc(d[k] || "")}" ${extra}></label>`; };
  return `<div class="sheet-wrap" data-act="close-bg"><div class="sheet ap-sheet" role="dialog" aria-modal="true" aria-labelledby="azh">
    <div class="sheet-head"><div><h2 id="azh">La tua azienda</h2><span class="hint">Lo chiediamo una volta sola. Lo usiamo per presentarti al privato.</span></div><button class="link" data-act="close">Chiudi</button></div>
    <div class="sheet-body az-form">
      ${campo("nome_azienda", 'autocomplete="organization"')}
      ${campo("indirizzo", 'autocomplete="street-address" placeholder="Via e numero"')}
      <div class="az-riga">${campo("comune", 'autocomplete="address-level2"')}${campo("provincia", 'maxlength="2" placeholder="BG" autocapitalize="characters"')}</div>
      ${campo("referente", 'autocomplete="name"')}
      ${campo("cellulare", 'autocomplete="tel" inputmode="tel"')}
      ${campo("email", 'autocomplete="email"')}
      ${AP.err ? `<span class="err" role="alert">${esc(AP.err)}</span>` : ""}
    </div>
    <div class="sheet-foot"><button class="btn btn-dark" style="width:100%" data-act="az-save" ${AP.busy ? "disabled" : ""}>${AP.busy ? "Salvo…" : AP.dopo ? "Salva e scegli le date" : "Salva"}</button></div>
  </div></div>`;
}
function apNota(){ const n = document.getElementById("ap-nota"); if (n) AP.nota = n.value; }
function apOra(o){
  apNota();
  const i = AP.sel.findIndex(x => x.giorno === AP.giorno && x.ora === o);
  if (i >= 0) AP.sel.splice(i, 1);
  else if (AP.sel.length >= AP.max) { toast("Bastano " + AP.max + " disponibilità"); return; }
  else AP.sel.push({giorno: AP.giorno, ora: o});
  AP.err = ""; render({keep:true});
}
async function apApri(){
  if (!S.token) { toast("Entra per fissare un appuntamento"); go("entra"); return; }
  if (AP.selPer !== S.sel) { AP.sel = []; AP.nota = ""; AP.giorno = ""; AP.selPer = S.sel; }
  AP.ok = false; AP.err = "";
  if (AP.az === null) await apCarica();
  S.sheet = AP.completa ? "appuntamento" : "azienda"; AP.dopo = AP.completa ? null : "appuntamento";
  render({keep:true});
}
async function apInvia(){
  apNota();
  if (!AP.sel.length) { AP.err = "Scegli almeno un giorno e un orario"; render({keep:true}); return; }
  AP.busy = true; AP.err = ""; render({keep:true});
  try {
    await api("/api/affari/" + S.sel + "/appuntamento", {method: "POST", body: {proposte: AP.sel, nota: AP.nota}});
    AP.ok = true; AP.sel = []; AP.nota = ""; AP.giorno = ""; segnaAperta();
  } catch (e) {
    if (/dati della tua azienda/i.test(e.message || "")) { AP.dopo = "appuntamento"; S.sheet = "azienda"; }
    AP.err = e.message || "Non riuscito, riprova";
  }
  AP.busy = false; render({keep:true});
}
async function azSalva(){
  const body = {}; (AP.campi || []).forEach(c => body[c.k] = ((document.getElementById("az-" + c.k) || {}).value || "").trim());
  AP.az = Object.assign({}, AP.az, body);
  const manca = (AP.campi || []).find(c => c.obbligatorio && !body[c.k]);
  if (manca) { AP.err = "Manca: " + manca.l; render({keep:true}); return; }
  AP.busy = true; AP.err = ""; render({keep:true});
  try { const r = await api("/api/me/azienda", {method: "PUT", body}); AP.az = r.dati; AP.completa = true;
        S.sheet = AP.dopo || null; AP.dopo = null; if (!S.sheet) toast("Dati salvati"); }
  catch (e) { AP.err = e.message || "Controlla i campi"; }
  AP.busy = false; render({keep:true});
}

/* 29/11 (cliente): "L'ho comprata" = l'auto entra nel TUO stock del gestionale come bozza già compilata */
const inGest = () => store.get("ingest", {}) || {};
function boxComprata(c){
  const gia = inGest()[c.id];
  return `<section class="box fb k5-compra" style="padding:14px 16px"><h2>L'hai comprata?</h2>
    <p class="hint" style="margin:2px 0 10px">La mettiamo nel tuo gestionale già compilata: dati, foto, prezzo di rivendita consigliato e testo dell'annuncio. Tu controlli e pubblichi.</p>
    ${gia ? `<a class="btn btn-dark" style="width:100%" href="/gestionale#auto=${Number(gia)}">Apri nel gestionale</a>`
          : `<button class="btn btn-dark" style="width:100%" data-act="comprata-apri">L'ho comprata</button>`}</section>`;
}
function sheetComprata(){
  const c = (S.cars || []).find(x => x.id === S.sel) || S.detail[S.sel] || {};
  const p = c.prezzo_annuncio || c.prezzo || "";
  return `
  <div class="sheet-wrap" data-act="close-bg"><div class="sheet" role="dialog" aria-modal="true" aria-labelledby="ch">
    <div class="sheet-head"><h2 id="ch">Comprata!</h2><button class="link" data-act="close">Chiudi</button></div>
    <div class="sheet-body">
      <label class="field">Comprata a (€)<input id="paid" type="number" inputmode="numeric" placeholder="es. 3200" value="${esc(String(p))}"></label>
      <span class="hint">Di base è il prezzo dell'annuncio: cambialo se l'hai pagata meno. Lo vedi solo tu, nel gestionale, per il guadagno stimato.</span>
    </div>
    <div class="sheet-foot" style="display:grid;gap:8px"><button class="btn btn-dark" style="width:100%" data-act="comprata-gest">Mettila nel mio gestionale</button>
      <button class="btn" style="width:100%" data-act="comprata-ok">Salva solo il prezzo</button></div>
  </div></div>`;
}
async function compraNelGestionale(){
  const id = S.sel, v = Number((document.getElementById("paid") || {}).value || 0);
  if (v && v < 100) { toast("Scrivi il prezzo a cui l'hai comprata"); return; }
  try {
    const r = await api("/api/gestionale/da_sito/" + id, {method: "POST", body: v ? {comprata_a: v} : {}});
    const m = inGest(); m[id] = r.auto_id; store.set("ingest", m);
    S.esito = S.esito || {}; S.esito[id] = "comprata"; S.sheet = null;
    toast(r.gia ? "È già nel tuo gestionale: la apro" : "Messa nel tuo gestionale");
    location.href = r.link;
  } catch (e) { toast(e.message); render({keep:true}); }
}

/* ---------- Vendi ---------- */
function svcHead(title, sub){ return header(title, esc(sub)) + `</header>`; }
function viewVendi(){
  if (V.stato === "loading") return svcHead("Vendi", "Sto preparando il tuo annuncio…") + `<main class="list"><div class="empty"><div class="spin" aria-hidden="true"></div><strong>Cerco la targa e calcolo il prezzo</strong><span class="meta">Guardo le auto simili in vendita e scrivo titolo e descrizione. Ci vuole meno di un minuto.</span></div></main>`;
  if (V.stato === "result" && V.res) {
    const a = V.res.auto || {}, pr = V.res.prezzi || {}, t = V.res.testo || {};
    const nomeAuto = [cap(String(a.marca || "").toLowerCase()), a.modello, a.versione].filter(Boolean).join(" ");
    return svcHead("Vendi", nomeAuto + (a.anno ? " · " + a.anno : "")) + `<main class="list">
      <section class="box" style="padding:14px 16px"><div class="lbl">Auto trovata dalla targa ${esc(V.targa)}</div>
        <div class="name" style="margin-top:4px">${esc(nomeAuto)}</div><div class="meta">${esc([a.anno, a.km ? num(a.km) + " km" : null, a.carburante, a.potenza_kw ? a.potenza_kw + " kW" : null, a.cambio].filter(Boolean).join(" · "))}</div></section>
      ${pr.ok ? `<section class="prices">
        <div class="pc"><span class="lbl">Vendi in fretta</span><b>${eur(pr.veloce)}</b><span class="meta">per vendere subito</span></div>
        <div class="pc best"><span class="lbl">Prezzo giusto</span><b>${eur(pr.giusto)}</b><span class="meta">consigliato</span></div>
        <div class="pc"><span class="lbl">Prezzo alto</span><b>${eur(pr.alto)}</b><span class="meta">più tempo e trattative</span></div>
      </section>
      <span class="hint" style="padding:0 4px">Calcolato su ${esc(pr.fonte || "auto simili")}${pr.giorni_vendita ? `. Di solito si vende in circa ${pr.giorni_vendita} giorni` : ""}.</span>`
      : `<div class="banner">${esc(pr.motivo || "Non riesco a stimare il prezzo per questa auto")}</div>`}
      <section class="box copybox"><div class="copyhead"><span class="lbl">Titolo</span><button class="link" data-act="copy" data-v="t">Copia</button></div><p class="ctext" id="ct-t">${esc(t.titolo || "")}</p></section>
      <section class="box copybox"><div class="copyhead"><span class="lbl">Descrizione</span><button class="link" data-act="copy" data-v="d">Copia</button></div><p class="ctext" id="ct-d" style="white-space:pre-line">${esc(t.descrizione || "")}</p></section>
      ${(t.da_dichiarare || []).length ? `<section class="box copybox"><span class="lbl">Da scrivere per correttezza</span><ul class="checks" style="margin-top:6px">${t.da_dichiarare.map(x => `<li>${esc(x)}</li>`).join("")}</ul></section>` : ""}
      <button class="btn" data-act="vendi-new" style="margin-top:4px">Nuova auto</button>
    </main>`;
  }
  return svcHead("Vendi", "Targa e foto: al resto pensiamo noi") + `<main class="list">
    <section class="box form">
      <label class="field">Targa<input id="v-targa" class="plate" autocomplete="off" autocapitalize="characters" autocorrect="off" spellcheck="false" placeholder="AB123CD" value="${esc(V.targa)}" maxlength="9"></label>
      <label class="field">Chilometri<input id="v-km" type="text" inputmode="numeric" placeholder="es. 98000" value="${esc(V.km)}"></label>
      <div class="field">Cambio
        <div class="seg" style="grid-template-columns:repeat(2,minmax(0,1fr))">${[["manuale","Manuale"],["automatico","Automatico"]].map(([v,l]) => `<button data-act="cambio" data-v="${v}" aria-pressed="${V.cambio === v}">${l}</button>`).join("")}</div></div>
      <div class="field">Foto (fino a 6)
        <label class="photo-add" for="v-foto">${ICON.camera}Aggiungi foto</label>
        <input id="v-foto" type="file" accept="image/*" multiple hidden>
        ${V.foto.length ? `<div class="thumbs">${V.foto.map((f,i) => `<div class="th"><img src="${f}" alt="Foto ${i+1}"><button data-act="foto-x" data-v="${i}" aria-label="Togli foto ${i+1}">×</button></div>`).join("")}</div>` : ""}
      </div>
      <label class="field">Note (facoltative)<input id="v-note" placeholder="es. tagliandi ufficiali, gomme nuove" value="${esc(V.note)}" maxlength="400"></label>
      ${V.err ? `<span class="err" role="alert">${esc(V.err)}</span>` : ""}
      <button class="btn btn-dark" data-act="vendi-go">Prepara l'annuncio</button>
    </section>
    <span class="hint" style="padding:0 4px">Ti diamo l'auto esatta, il prezzo giusto per venderla e titolo e descrizione pronti da copiare su Subito o Facebook.</span>
  </main>`;
}

/* ---------- Ricambi ---------- */
function viewRicambi(){
  if (R.stato === "loading") return svcHead("Ricambi", "Cerco i prezzi migliori…") + `<main class="list"><div class="empty"><div class="spin" aria-hidden="true"></div><strong>Confronto negozi, eBay e usato</strong><span class="meta">Solo offerte compatibili con la tua auto. Può volerci un minuto per pezzo.</span></div></main>`;
  if (R.stato === "result" && R.res) {
    const res = R.res;
    return svcHead("Ricambi", res.auto || "") + `<main class="list">
      <section class="box sum"><div><span class="lbl">Spendi</span><b>${eur(res.totale_migliori || 0)}</b></div><div><span class="lbl">Risparmi</span><b class="good">${eur(res.risparmio_totale || 0)}</b></div></section>
      ${(res.pezzi || []).map((p, i) => {
        const o = p.offerte || [], best = p.migliore;
        return `<section class="box part-card">
        <div class="pname">${esc(cap(p.pezzo))}</div>
        ${best ? `<div class="offer best"><div><span class="otype">${esc(best.tipo)} · più economico</span><span class="meta">${esc(best.venditore || "")} · ${best.spedizione ? "spedizione " + eur(best.spedizione) : "spedizione gratis o da verificare"}</span></div><b>${eur(best.totale)}</b></div>
        <a class="btn btn-dark go" href="${esc(best.link)}" target="_blank" rel="noopener noreferrer">Vai all'offerta</a>
        ${o.length > 1 ? `<button class="link" data-act="altre" data-v="${i}">${R.aperti[i] ? "Nascondi" : "Altre " + (o.length - 1) + " offerte"}</button>` : ""}
        ${R.aperti[i] ? o.filter(x => x.link !== best.link).map(x => `<a class="offer" href="${esc(x.link)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none;color:inherit"><div><span class="otype">${esc(x.tipo)}</span><span class="meta">${esc(x.venditore || "")}</span></div><b>${eur(x.totale)}</b></a>`).join("") : ""}`
        : `<span class="meta">Nessuna offerta sicura trovata per questo pezzo. Prova a scriverlo in modo diverso.</span>`}
      </section>`; }).join("")}
      <span class="hint" style="padding:0 4px">Prezzi trovati ora sui siti dei venditori: controlla sempre la compatibilità con il telaio prima di comprare.</span>
      <button class="btn" data-act="ricambi-new">Nuova ricerca</button>
    </main>`;
  }
  return svcHead("Ricambi", "Targa e pezzi: troviamo il prezzo più basso") + `<main class="list">
    <section class="box form">
      <label class="field">Targa<input id="r-targa" class="plate" autocomplete="off" autocapitalize="characters" autocorrect="off" spellcheck="false" placeholder="AB123CD" value="${esc(R.targa)}" maxlength="9"></label>
      <label class="field">Che pezzo ti serve?
        <div class="addrow"><input id="r-pezzo" placeholder="es. faro anteriore sinistro" value="${esc(R.pezzo)}" maxlength="80" enterkeyhint="done"><button class="btn btn-dark" data-act="pezzo-add" aria-label="Aggiungi il pezzo">+</button></div></label>
      <div class="wrap">${["Faro anteriore","Paraurti anteriore","Kit frizione","Kit distribuzione","Specchietto"].map(p => `<button class="pill" data-act="pezzo-quick" data-v="${p}">+ ${p}</button>`).join("")}</div>
      ${R.pezzi.length ? `<div class="wrap">${R.pezzi.map((p,i) => `<span class="pill on">${esc(p)}<button data-act="pezzo-x" data-v="${i}" aria-label="Togli ${esc(p)}">×</button></span>`).join("")}</div>` : ""}
      ${R.err ? `<span class="err" role="alert">${esc(R.err)}</span>` : ""}
      <button class="btn btn-dark" data-act="ricambi-go">Trova i prezzi più bassi</button>
    </section>
    <span class="hint" style="padding:0 4px">Cerchiamo nei negozi online, su eBay e tra l'usato, solo pezzi compatibili con la tua auto. Massimo 8 pezzi per ricerca.</span>
  </main>`;
}

/* ---------- 28/11 (cliente): ricerche salvate con avviso via email (#/ricerche, API /api/ricerche) ----------
   I filtri del sito si salvano come sono; l'abbinamento lo fa il server con la stessa regola di filtered()
   (web/ricerche_salvate.py). La prima volta si chiede l'email degli avvisi con il consenso (doppio opt-in). */
const RS = {list: null, avvisi: null, limite: 20, err: "", busy: false, prev: null, form: null, mod: null, edit: null,
  em: {email: "", consenso: false, err: "", busy: false, dopo: null}};
const BELL = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/></svg>';
const GUAD_STEPS = [500, 1000, 1500, 2000, 2500, 3000, 4000, 5000];
function filtriCorrenti(){
  return {sezione: sezioneDi(S.route), marche: S.brands.slice(), modello: S.modello, min: S.min, max: S.max, kmMin: S.kmMin, kmMax: S.kmMax,
    annoMin: S.annoMin, annoMax: S.annoMax, carb: S.carb.slice(), raggio: S.raggio, stato: S.stato, zona: S.zona || "tutte"};
}
async function rsCarica(){
  try { const r = await api("/api/ricerche"); RS.list = r.ricerche || []; RS.avvisi = r.avvisi || null; RS.limite = r.limite || 20; RS.err = ""; }
  catch (e) { RS.err = e.message; if (!RS.list) RS.list = []; }
  if (S.route === "ricerche" || S.sheet) render({keep:true});
}
function rsBarra(){
  if (RS.edit) return `<div class="rs-bar rs-edit"><span>${BELL}<span>Stai cambiando i filtri di <b>«${esc(RS.edit.nome)}»</b></span></span>
    <span class="rs-bar-b"><button class="btn btn-dark" data-act="rs-apri">Aggiorna la ricerca</button><button class="link" data-act="rs-edit-x">Annulla</button></span></div>`;
  return `<button class="rs-save" data-act="rs-apri">${BELL}<span><b>Avvisami quando esce l'auto che cerco</b><small>Salva questi filtri: ti mandiamo un'email appena entra un'auto così</small></span></button>`;
}
async function rsApri(){
  if (!S.token) { toast("Entra per salvare le ricerche"); go("entra"); return; }
  const base = RS.edit ? (RS.edit.filtri || {}) : {};
  RS.form = {nome: RS.edit ? RS.edit.nome : "", nomeMio: false, frequenza: RS.edit ? RS.edit.frequenza : "subito",
    versione: base.versione || "", cambio: base.cambio || "", guadagno_min: base.guadagno_min || "", err: "", busy: false};
  RS.prev = null; S.sheet = "rs-salva"; render({keep:true});
  if (!RS.list) rsCarica();
  rsAnteprima();
}
function rsFiltriForm(){ const f = RS.form || {}; return Object.assign(filtriCorrenti(), {versione: f.versione, cambio: f.cambio, guadagno_min: f.guadagno_min}); }
let rsPrevT = null;
async function rsAnteprima(){
  try { const r = await api("/api/ricerche", {method: "POST", body: {anteprima: true, filtri: rsFiltriForm()}}); RS.prev = r; }
  catch (e) { RS.prev = {nome: "", n_ora: -1}; if (e.status === 402) { S.sheet = null; } }
  if (S.sheet === "rs-salva") { const sb = document.querySelector(".sheet-body"), sy = sb ? sb.scrollTop : 0; render({keep:true}); const sb2 = document.querySelector(".sheet-body"); if (sb2) sb2.scrollTop = sy; }
}
function rsLeggiForm(){
  const v = id => { const el = document.getElementById(id); return el ? el.value : null; };
  if (!RS.form) return;
  const n = v("rs-nome"); if (n != null && n !== (RS.prev && RS.prev.nome)) { RS.form.nome = n; RS.form.nomeMio = !!n.trim(); }
  const ve = v("rs-versione"); if (ve != null) RS.form.versione = ve.trim();
  const g = v("rs-guad"); if (g != null) RS.form.guadagno_min = g;
}
function riassuntoFiltri(f){
  f = f || {};
  const rng = (a, b, fmt, u) => a && b ? fmt(a) + "–" + fmt(b) + u : a ? "da " + fmt(a) + u : b ? "fino a " + fmt(b) + u : "";
  return [(f.marche || []).join(", ") + (f.modello ? " " + f.modello : ""), f.versione, rng(f.annoMin, f.annoMax, String, ""), rng(f.min, f.max, num, " €"),
    f.kmMax ? "max " + num(f.kmMax) + " km" : "", (f.carb || []).join(", "), f.cambio ? "cambio " + f.cambio : "",
    f.raggio ? "entro " + f.raggio + " km" : "tutte le distanze", f.guadagno_min ? "guadagno da " + num(f.guadagno_min) + " €" : ""]
    .map(x => String(x || "").trim()).filter(Boolean).join(" · ");
}
function rsCentroTxt(){ return posOk() ? (S.pos.comune || "la tua posizione") : "Milano"; }
function sheetRsSalva(){
  const f = RS.form || {}, p = RS.prev, ff = rsFiltriForm();
  const nome = f.nomeMio ? f.nome : (p && p.nome) || "";
  const pieno = !RS.edit && RS.list && RS.list.length >= RS.limite;
  const seg = (items, cur, act) => `<div class="seg" style="grid-template-columns:repeat(${items.length},minmax(0,1fr))">${items.map(([v,l]) => `<button data-act="${act}" data-v="${v}" aria-pressed="${String(cur) === String(v)}">${l}</button>`).join("")}</div>`;
  return `<div class="sheet-wrap" data-act="close-bg"><div class="sheet rs-sheet" role="dialog" aria-modal="true" aria-labelledby="rsh">
    <div class="sheet-head"><div><h2 id="rsh">${RS.edit ? "Aggiorna la ricerca" : "Salva questa ricerca"}</h2><span class="hint">Ti scriviamo appena entra sul sito un'auto così</span></div><button class="link" data-act="close">Chiudi</button></div>
    <div class="sheet-body">
      <label class="field">Nome<input id="rs-nome" type="text" maxlength="120" value="${esc(nome)}" placeholder="Nome automatico"></label>
      <div class="rs-filtri"><span class="lbl">Filtri</span><span>${esc(riassuntoFiltri(ff))}</span>
        ${ff.raggio ? `<small class="hint">Distanza da ${esc(rsCentroTxt())}, la posizione salvata nel tuo account</small>` : ""}
        ${p && p.n_ora >= 0 ? `<small class="rs-ora">${p.n_ora === 0 ? "Nessuna auto così sul sito in questo momento" : p.n_ora === 1 ? "1 auto così sul sito adesso (ti avvisiamo per le nuove)" : p.n_ora + " auto così sul sito adesso (ti avvisiamo per le nuove)"}</small>` : ""}</div>
      <section class="fgrp"><h3>Quando avvisarti</h3>${seg([["subito","Subito"],["giorno","Riepilogo alle 8:00"]], f.frequenza, "rs-freq")}
        <span class="hint">${f.frequenza === "giorno" ? "Un'email al giorno alle 8 con tutte le auto nuove." : "Un'email appena entra un'auto (mai tra le 22 e le 8: quelle della notte arrivano alle 8)."}</span></section>
      <section class="fgrp"><h3>In più (facoltativo)</h3>
        <label class="field">Versione o allestimento<input id="rs-versione" type="text" maxlength="40" value="${esc(f.versione || "")}" placeholder="es. GTD, Highline, 1.6 TDI"></label>
        <span class="lbl" style="margin-top:6px">Cambio</span>${seg([["","Tutti"],["manuale","Manuale"],["automatico","Automatico"]], f.cambio || "", "rs-cambio")}
        <label class="frow" style="margin-top:6px"><span class="frow-k">Guadagno minimo</span><span class="frow-v" aria-hidden="true">${f.guadagno_min ? "Almeno " + num(f.guadagno_min) + " €" : "Come sul sito"}</span>${ICON.next}<select id="rs-guad">${opts(GUAD_STEPS.map(v => [v, "Almeno " + num(v) + " €"]), f.guadagno_min, "Come sul sito")}</select></label>
      </section>
      ${RS.avvisi && RS.avvisi.email && RS.avvisi.consenso ? `<span class="hint">Avvisi a <b>${esc(RS.avvisi.email)}</b>${RS.avvisi.confermata ? "" : " · da confermare"}</span>` : ""}
      ${pieno ? `<span class="err" role="alert">Hai già ${RS.limite} ricerche salvate: eliminane una da «Le mie ricerche».</span>` : ""}
      ${f.err ? `<span class="err" role="alert">${esc(f.err)}</span>` : ""}
    </div>
    <div class="sheet-foot"><button class="btn btn-dark" style="width:100%" data-act="rs-salva-go" ${f.busy || pieno ? "disabled" : ""}>${f.busy ? "Salvo…" : RS.edit ? "Aggiorna la ricerca" : "Salva e avvisami via email"}</button></div>
  </div></div>`;
}
function rsServeEmail(){ const a = RS.avvisi; return !a || !a.email || !a.consenso; }
function rsApriEmail(dopo){
  const a = RS.avvisi || {};
  RS.em = {email: a.email || a.email_account || (S.user && S.user.email) || "", consenso: false, err: "", busy: false, dopo: dopo || null};
  S.sheet = "rs-email"; render({keep:true});
}
function sheetRsEmail(){
  const m = RS.em, rev = RS.avvisi && RS.avvisi.email && !RS.avvisi.consenso;
  return `<div class="sheet-wrap" data-act="close-bg"><div class="sheet rs-sheet" role="dialog" aria-modal="true" aria-labelledby="rseh">
    <div class="sheet-head"><h2 id="rseh">A quale email ti mandiamo gli avvisi?</h2><button class="link" data-act="close">Chiudi</button></div>
    <div class="sheet-body">
      <span class="hint">${rev ? "Avevi disattivato gli avvisi. Riattivali con il tuo consenso: anche le ricerche tornano attive." : "Te lo chiediamo solo la prima volta: vale per tutte le tue ricerche."}</span>
      <label class="field">Email<input id="rs-email" type="email" inputmode="email" autocomplete="email" maxlength="200" value="${esc(m.email)}" placeholder="nome@azienda.it"></label>
      <button class="rs-ck" data-act="rs-consenso" role="checkbox" aria-checked="${m.consenso}"><i aria-hidden="true"></i><span>Voglio ricevere le email con le auto nuove per le mie ricerche</span></button>
      <span class="hint rs-priv">Usiamo questo indirizzo solo per gli avvisi delle tue ricerche, non lo diamo a nessuno. Puoi disattivarli da ogni email con un clic. <a href="/privacy" target="_blank" rel="noopener">Privacy</a></span>
      ${m.err ? `<span class="err" role="alert">${esc(m.err)}</span>` : ""}
    </div>
    <div class="sheet-foot"><button class="btn btn-dark" style="width:100%" data-act="rs-email-go" ${m.busy || !m.consenso ? "disabled" : ""}>${m.busy ? "Salvo…" : m.consenso ? "Continua" : "Spunta il consenso per continuare"}</button></div>
  </div></div>`;
}
async function rsEmailGo(){
  const el = document.getElementById("rs-email"); if (el) RS.em.email = el.value.trim();
  if (!/^[^@\s]+@[^@\s]+\.[a-z]{2,}$/i.test(RS.em.email)) { RS.em.err = "Scrivi un indirizzo email valido"; render({keep:true}); return; }
  if (!RS.em.consenso) { RS.em.err = "Serve il tuo consenso per mandarti gli avvisi"; render({keep:true}); return; }
  RS.em.busy = true; RS.em.err = ""; render({keep:true});
  try {
    const r = await api("/api/ricerche/email", {method: "PUT", body: {email: RS.em.email, consenso: true, riattiva: RS.em.dopo === "riattiva"}});
    RS.avvisi = r; RS.em.busy = false;
    const msg = r.confermata ? "Avvisi a " + r.email : "Ti abbiamo scritto a " + r.email + ": conferma l'indirizzo per ricevere gli avvisi";
    if (RS.em.dopo === "salva") { S.sheet = "rs-salva"; await rsSalva(msg); return; }
    S.sheet = null; toast(msg); rsCarica();
  } catch (e) { RS.em.busy = false; RS.em.err = e.message; render({keep:true}); }
}
async function rsSalva(msgEmail){
  rsLeggiForm();
  const f = RS.form; if (!f) return;
  if (!RS.edit && rsServeEmail()) { rsApriEmail("salva"); return; }
  f.busy = true; f.err = ""; render({keep:true});
  const body = {filtri: rsFiltriForm(), frequenza: f.frequenza, nome: f.nomeMio ? f.nome : ""};
  try {
    if (RS.edit) { await api("/api/ricerche/" + RS.edit.id, {method: "PUT", body}); }
    else await api("/api/ricerche", {method: "POST", body});
    const ed = RS.edit; RS.edit = null; S.sheet = null; f.busy = false;
    toast(msgEmail || (ed ? "Ricerca aggiornata" : (RS.avvisi && !RS.avvisi.confermata ? "Ricerca salvata: conferma la tua email per ricevere gli avvisi" : "Ricerca salvata: ti avvisiamo via email")));
    await rsCarica();
    if (ed) go("ricerche");
  } catch (e) { f.busy = false; f.err = e.message; render({keep:true}); }
}
async function rsAzione(id, dati){
  try { const r = await api("/api/ricerche/" + id, {method: "PUT", body: dati}); RS.list = r.ricerche || RS.list; RS.avvisi = r.avvisi || RS.avvisi; }
  catch (e) { toast(e.message); }
  render({keep:true});
}
async function rsElimina(id){
  const r = (RS.list || []).find(x => x.id === id); if (!r) return;
  if (!confirm("Eliminare la ricerca «" + r.nome + "»?")) return;
  try { await api("/api/ricerche/" + id, {method: "DELETE"}); RS.list = RS.list.filter(x => x.id !== id); toast("Ricerca eliminata"); }
  catch (e) { toast(e.message); }
  render({keep:true});
}
async function rsRimanda(){
  try { await api("/api/ricerche/email/rimanda", {method: "POST"}); toast("Email di conferma mandata a " + (RS.avvisi && RS.avvisi.email || "te")); }
  catch (e) { toast(e.message); }
}
function rsModifica(id){
  const r = (RS.list || []).find(x => x.id === id); if (!r) return;
  RS.edit = r; const f = r.filtri || {};
  /* i filtri della ricerca diventano quelli del sito: si cambiano lì e si tocca "Aggiorna la ricerca" */
  Object.assign(S, {brands: (f.marche || []).slice(), modello: f.modello || "", min: f.min != null ? String(f.min) : "", max: f.max != null ? String(f.max) : "",
    kmMin: f.kmMin != null ? String(f.kmMin) : "", kmMax: f.kmMax != null ? String(f.kmMax) : "", annoMin: f.annoMin != null ? String(f.annoMin) : "",
    annoMax: f.annoMax != null ? String(f.annoMax) : "", carb: (f.carb || []).slice(), raggio: f.raggio || 0, stato: f.stato || "tutte", zona: f.zona || "tutte", bot: null});
  saveFilters(); go(f.sezione && f.sezione !== "affari" ? f.sezione : "affari");
}
function viewRicerche(){
  const a = RS.avvisi, l = RS.list;
  const freq = r => r.frequenza === "giorno" ? "Riepilogo alle 8:00" : "Subito";
  let stato = "";
  if (a && a.email && !a.consenso) stato = `<div class="rs-avv off"><b>Avvisi disattivati</b><span>Le ricerche sono in pausa e non ti mandiamo email.</span><button class="btn btn-dark" data-act="rs-riattiva">Riattiva gli avvisi</button></div>`;
  else if (a && a.email && !a.confermata) stato = `<div class="rs-avv wait"><b>Conferma la tua email</b><span>Ti abbiamo scritto a <b>${esc(a.email)}</b>: tocca il link nell'email. Fino ad allora le ricerche sono salvate ma gli avvisi restano in attesa.</span>
    <span class="rs-avv-b"><button class="btn" data-act="rs-rimanda">Rimanda email di conferma</button><button class="link" data-act="rs-cambia-email">Cambia email</button></span></div>`;
  else if (a && a.email) stato = `<div class="rs-avv ok"><span>Gli avvisi arrivano a <b>${esc(a.email)}</b></span><button class="link" data-act="rs-cambia-email">Cambia email</button></div>`;
  const righe = (l || []).map(r => `<article class="rs-item${r.attiva ? "" : " paused"}">
      <div class="rs-top"><h3>${esc(r.nome)}</h3><span class="rs-pill ${r.attiva ? "on" : ""}">${r.attiva ? "Attiva" : "In pausa"}</span></div>
      <p class="rs-sub">${esc(riassuntoFiltri(r.filtri))}</p>
      <p class="rs-meta">${freq(r)} · ${r.inviate ? r.inviate + (r.inviate === 1 ? " auto segnalata" : " auto segnalate") : "nessuna auto segnalata finora"}</p>
      <div class="rs-act"><button class="btn" data-act="rs-toggle" data-v="${r.id}">${r.attiva ? "Metti in pausa" : "Riattiva"}</button>
        <button class="btn" data-act="rs-mod" data-v="${r.id}">Modifica</button>
        <button class="btn" data-act="rs-freq-l" data-v="${r.id}">${r.frequenza === "giorno" ? "Passa a subito" : "Passa al riepilogo"}</button>
        <button class="link danger" data-act="rs-del" data-v="${r.id}">Elimina</button></div></article>`).join("");
  const vuoto = `<div class="empty"><span class="empty-ic">${BELL}</span><strong style="font:700 19px var(--disp)">Nessuna ricerca salvata</strong>
    <span class="meta">Imposta i filtri (marca, prezzo, km, distanza…) e tocca «Salva questa ricerca»: ti scriviamo appena entra un'auto così.</span>
    <button class="btn btn-dark" data-act="tab" data-v="affari">Vai alle auto</button></div>`;
  return svcHead("Le mie ricerche", l ? `${l.length} di ${RS.limite} · ti avvisiamo via email per le auto nuove` : "Carico…").replace('class="top"', 'class="top top-plain"')
    + `<main class="list rs-list">${RS.err ? `<div class="banner">${esc(RS.err)}</div>` : ""}${stato}${l == null ? `<div class="empty"><div class="spin" aria-hidden="true"></div></div>` : l.length ? righe : vuoto}</main>`;
}

/* ---------- Profilo ---------- */
const P = {open:false, err:"", ok:false, busy:false};
function viewProfilo(){
  const u = S.user || {};
  const ri = (ic, t) => `<span class="pl-ic"><i>${ICON[ic]}</i>${t}</span>`;
  return svcHead("Profilo", "").replace('class="top"', 'class="top top-plain"') + `<main class="list">
    <section class="me-card"><span class="avatar big" aria-hidden="true">${iniziali()}</span><div><b>${esc(u.name || "")}</b><span>${esc(u.email || "")}</span></div></section>
    <div class="sec-title">Account</div>
    <div class="plist">
      <button data-act="pwd">${ri("lock", "Cambia password")}${ICON.next}</button>
      ${"" /* 21/12 (titolare): la voce che apriva la pagina di Stripe (carta, fatture, disdetta) è tolta: chi vuole disdire o cambiare carta scrive a Skovo */}
      <button data-act="az-open">${ri("build", "Dati della tua azienda")}${ICON.next}</button>
      <button data-act="tab" data-v="ricerche"><span class="pl-ic"><i>${BELL}</i>Le mie ricerche</span>${ICON.next}</button></div>
    ${P.open ? `<section class="box form" style="padding:16px">
      <label class="field">Password attuale<input id="p-old" type="password" autocomplete="current-password"></label>
      <label class="field">Nuova password (almeno 8 caratteri)<input id="p-new" type="password" autocomplete="new-password" minlength="8"></label>
      ${P.err ? `<span class="err" role="alert">${esc(P.err)}</span>` : ""}${P.ok ? `<div class="ok-msg">Password cambiata</div>` : ""}
      <button class="btn btn-dark" data-act="pwd-go" ${P.busy ? "disabled" : ""}>Salva la nuova password</button></section>` : ""}
    <div class="sec-title">Come calcoliamo</div>
    <div class="plist"><div><span>Rivendita</span><span class="v">${S.sconto}% sotto mercato</span></div><div><span>Tagliando e pulizia</span><span class="v">max ${eur(S.costs)}</span></div><div><span>Riparazioni</span><span class="v">solo pezzi</span></div></div>
    <span class="hint" style="padding:0 4px">Lo sconto di rivendita si cambia dai Filtri. Ogni auto sparisce dopo che 7 commercianti l'hanno contattata.</span>
    <div class="sec-title">Scovo</div>
    <div class="plist"><a href="/gestionale">${ri("build", "Il tuo stock (gestionale)")}${ICON.next}</a>${installRiga(ri)}${u.role === "admin" ? `<a href="/gestione">${ri("gear", "Gestione (amministratore)")}${ICON.next}</a>` : ""}<a href="/chi-siamo">${ri("info", "Chi siamo")}${ICON.next}</a><a href="/privacy">${ri("shield", "Privacy")}${ICON.next}</a><a href="/condizioni">${ri("doc", "Condizioni d'uso")}${ICON.next}</a></div>
    <div class="plist plist-solo"><button data-act="logout"><span class="danger">${ICON.out}Esci</span></button></div>
  </main>`;
}
let installEvt = null;
window.addEventListener("beforeinstallprompt", e => { e.preventDefault(); installEvt = e; if (S.route === "profilo") render({keep:true}); });
function standalone(){ return window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true; }
function installRiga(ri){
  if (standalone()) return "";
  if (installEvt) return `<button data-act="install">${ri("spark", "Metti Scovo sulla schermata Home")}${ICON.next}</button>`;
  const ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
  return `<div class="pl-inst">${ri("spark", `<span class="pl-2"><span>Scovo come un'app</span><small>${ios ? "Tocca Condividi e poi “Aggiungi alla schermata Home”." : "Dal menu del browser scegli “Installa app” o “Aggiungi a schermata Home”."}</small></span>`)}</div>`;
}
function installHint(){
  if (standalone()) return "";
  if (installEvt) return `<button class="btn btn-blue" data-act="install">Metti Scovo sulla schermata Home</button>`;
  const ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
  return `<div class="tip" style="font:500 15px/1.4 var(--body)"><span class="eur" aria-hidden="true">+</span><span><b>Scovo come un'app:</b> ${ios ? "tocca Condividi e poi “Aggiungi alla schermata Home”." : "dal menu del browser scegli “Installa app” o “Aggiungi a schermata Home”."}</span></div>`;
}

/* ---------- entra e chiedi di provare (la vetrina è nella pagina, già pronta) ---------- */
const ESITI_ACCESSO = {
  "attesa": ["info", "Richiesta ricevuta. Attiviamo il tuo account entro un giorno lavorativo e ti scriviamo per email."],
  "in-attesa": ["info", "Il tuo account è in attesa di attivazione: ti scriviamo appena è pronto."],
  "disattivato": ["bad", "Questo account non è attivo. Scrivici se pensi sia un errore."],
  "annullato": ["info", "Accesso annullato. Puoi riprovare quando vuoi."],
  "scaduto": ["bad", "La pagina di accesso è rimasta aperta troppo a lungo. Riprova."],
  "errore": ["bad", "Non siamo riusciti a farti entrare. Riprova o usa email e password."],
  "non-attivo": ["bad", "Questo modo di entrare non è ancora attivo. Usa email e password."]
};
const GOOGLE_SVG = '<svg width="20" height="20" viewBox="0 0 48 48" aria-hidden="true"><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z"/><path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z"/><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"/></svg>';
const APPLE_SVG = '<svg width="18" height="20" viewBox="0 0 17 20" aria-hidden="true"><path fill="currentColor" d="M14.1 10.6c0-2.6 2.1-3.8 2.2-3.9-1.2-1.8-3.1-2-3.7-2-1.6-.2-3.1.9-3.9.9-.8 0-2-.9-3.4-.9-1.7 0-3.3 1-4.2 2.6-1.8 3.1-.5 7.7 1.3 10.2.9 1.2 1.9 2.6 3.2 2.6 1.3-.1 1.8-.8 3.3-.8 1.6 0 2 .8 3.4.8 1.4 0 2.3-1.3 3.1-2.5 1-1.4 1.4-2.8 1.4-2.9-.1 0-2.7-1-2.7-4.1zM11.6 3c.7-.9 1.2-2 1-3.2-1 .1-2.3.7-3 1.6-.7.8-1.3 2-1.1 3.1 1.2.1 2.3-.6 3.1-1.5z"/></svg>';
function socialButtons(){
  const m = S.metodi || {};
  if (!m.google && !m.apple) return "";
  return `<div class="auth-social">
      ${m.google ? `<a class="l-btn l-btn-google" href="/auth/google">${GOOGLE_SVG}Continua con Google</a>` : ""}
      ${m.apple ? `<a class="l-btn l-btn-apple" href="/auth/apple">${APPLE_SVG}Continua con Apple</a>` : ""}
    </div><div class="auth-or">oppure con email</div>`;
}
function viewLogin(){
  const req = S.route === "prova";
  const esito = ESITI_ACCESSO[S.esitoAccesso || ""];
  const top = `<div class="auth-top"><a class="l-brand" href="#/">${LOGO(34)}<span>scovo</span></a><a class="l-link auth-back" href="#/" aria-label="Indietro, torna alla pagina iniziale">${ICON.back}Indietro</a></div>`;
  if (req) return `<div class="auth">${top}
    <div><h1>Prova Scovo</h1><p class="l-sub">Lasciaci i tuoi dati: ti attiviamo l'accesso e ti spieghiamo come funziona.</p></div>
    ${L.sent ? `<div class="note-box info">Richiesta inviata. Ti contattiamo entro un giorno lavorativo.</div><a class="l-btn l-btn-blue" href="#/">Torna alla pagina iniziale</a>` : `
    ${socialButtons().replace("oppure con email", "oppure lasciaci i tuoi dati")}
    <form id="req-form" novalidate>
      <label class="field">Nome e cognome<input name="nome" autocomplete="name" required value="${esc(L.req.nome || "")}"></label>
      <label class="field">Autosalone<input name="azienda" autocomplete="organization" value="${esc(L.req.azienda || "")}"></label>
      <label class="field">Email<input name="email" type="email" autocomplete="email" required value="${esc(L.req.email || L.email)}"></label>
      <label class="field">Telefono<input name="telefono" type="tel" autocomplete="tel" value="${esc(L.req.telefono || "")}"></label>
      <label class="hp" aria-hidden="true">Sito<input name="sito" tabindex="-1" autocomplete="off"></label>
      ${L.err ? `<span class="err" role="alert">${esc(L.err)}</span>` : ""}
      <button class="l-btn l-btn-blue" type="submit" ${L.busy ? "disabled" : ""}>${L.busy ? "Invio…" : "Chiedi di provare"}</button>
      <span class="hint">Inviando accetti la <a href="/privacy">privacy</a>.</span>
    </form>`}
    <a class="l-link" href="#/entra">Hai già un account? Entra</a>
  </div>`;
  return `<div class="auth">${top}
    <div><h1>Entra in Scovo</h1><p class="l-sub">Le auto dei privati sotto prezzo, con il guadagno già calcolato.</p></div>
    ${esito ? `<div class="note-box ${esito[0]}" role="status">${esc(esito[1])}</div>` : ""}
    ${socialButtons()}
    <form id="login-form" novalidate>
      <label class="field">Email<input name="email" type="email" autocomplete="username" inputmode="email" autocapitalize="off" autocorrect="off" spellcheck="false" required value="${esc(L.email)}"></label>
      <label class="field">Password<span class="pw-wrap"><input name="password" id="l-pwd" type="password" autocomplete="current-password" autocapitalize="off" autocorrect="off" spellcheck="false" required><button type="button" class="pw-eye" aria-label="Mostra password" aria-pressed="false" onclick="var i=document.getElementById('l-pwd'),s=i.type==='password';i.type=s?'text':'password';this.setAttribute('aria-pressed',s)">${ICON.eye}</button></span></label>
      ${L.err ? `<span class="err" role="alert">${esc(L.err)}</span>` : ""}
      <button class="l-btn l-btn-blue" type="submit" ${L.busy ? "disabled" : ""}>${L.busy ? "Entro…" : "Entra"}</button>
    </form>
    <a class="l-link" href="#/prova">Non hai un account? Chiedi di provare Scovo</a>
    <nav class="foot" aria-label="Informazioni"><a href="/chi-siamo">Chi siamo</a><a href="/privacy">Privacy</a><a href="/condizioni">Condizioni d'uso</a></nav>
  </div>`;
}
async function onSubmit(e){
  const f = e.target; if (!f.id) return;
  e.preventDefault();
  if (f.id === "bot-form") { unlockVoice(); const i = document.getElementById("bot-text"); botAsk(i ? i.value : A.text); return; }
  const data = Object.fromEntries(new FormData(f).entries());
  if (data.email) L.email = data.email;
  if (f.id === "req-form") L.req = data;
  if (f.id === "login-form") {
    if (!data.email || !data.password) { L.err = "Scrivi email e password."; return render(); }
    L.busy = true; L.err = ""; render();
    try {
      const r = await api("/api/auth/login", {method: "POST", body: {email: data.email, password: data.password}});
      L.busy = false; loggedIn(r);
    } catch (err) { L.busy = false; L.err = err.message; render(); }
  } else if (f.id === "req-form") {
    if (!data.email || !data.nome) { L.err = "Scrivi almeno nome ed email."; return render(); }
    L.busy = true; L.err = ""; render();
    try { await api("/api/richiesta-accesso", {method: "POST", body: data}); L.sent = true; }
    catch (err) { L.err = err.message; }
    L.busy = false; render();
  }
}
function loggedIn(r){
  S.token = r.token; S.user = r.user; store.set("token", r.token); store.set("user", r.user); syncCookie();
  /* ondata4-telefoni: chi arrivava da Studio (accesso scaduto) torna lì da solo, entro un'ora; solo /studio */
  try { const t = JSON.parse(localStorage.getItem("scovo.torna") || "null"); localStorage.removeItem("scovo.torna");
    if (t && t.u === "/studio" && Date.now() - Number(t.t) < 3600000) { location.replace("/studio"); return; } } catch (e) {}
  S.scroll = {}; go("affari", true); loadCars(true); window.scrollTo(0, 0);
  const dopo = pagaDopoLeggi();          // 12/11: si cancella sempre, vale un'ora, mai a chi è già abbonato
  if (dopo) pagaSeServe(dopo);

}
async function redeemCode(code){
  try { loggedIn(await api("/api/auth/scambio", {method: "POST", body: {code}})); }
  catch (e) { S.esitoAccesso = "errore"; go("entra", true); }
}
function logout(silent){
  if (!silent && S.token) { fetch("/api/auth/esci", {method: "POST", headers: {Authorization: "Bearer " + S.token}}).catch(() => {}); }
  S.token = null; S.user = null; S.cars = null; S.detail = {}; store.del("token"); store.del("user"); syncCookie();
  try { if (window.caches) caches.delete("scovo-dati"); } catch (e) {}
  L.err = typeof silent === "string" ? silent : silent ? "Accesso scaduto: entra di nuovo." : "";
  go(silent ? "entra" : "", true);
}

/* ---------- navigazione (il tasto indietro del telefono funziona) ---------- */
const isList = r => r === "affari" || r === "trattare" || r === "incidentate" || r === "economiche" || r === "supercar";
/* 23/11: vetrina a parte "Sportive e supercar in Lombardia" (#/supercar-lombardia): annunci al prezzo del venditore, non affari */
const SCL = "supercar-lombardia";
const conAbbonamento = r => isList(r) || r === "auto" || r === SCL || r === "ricerche";
function parseHash(){
  const h = location.hash.replace(/^#\/?/, "");
  const m = h.match(/^auto\/(\d+)$/);
  if (m) return {route: "auto", sel: Number(m[1])};
  const a = h.match(/^accesso\/([\w-]+)$/);
  if (a) return {route: "accesso", code: a[1]};
  const e = h.match(/^entra(?:\/([\w-]+))?$/);
  if (e) return {route: "entra", esito: e[1] || ""};
  if (h === "prova") return {route: "prova"};
  const pg = h.match(/^paga(?:\/(base|max|pro))?$/);   // 11/11: link diretto al pagamento (dopo l'accesso)
  if (pg) return {route: "paga", piano: pg[1] || "base"};
  const ab = h.match(/^abbonamento\/(ok|annullato)$/);
  if (ab) return {route: "abbonamento", esito: ab[1]};
  if (!canBrowse()) return {route: "vetrina"};
  if (h === "ricambi") { location.replace("/incentivi/"); }
  return {route: ["vendi","profilo","trattare","incidentate","economiche","supercar","vendute",SCL,"ricerche"].includes(h) ? h : "affari", sel: null};
}
function go(route, replace){
  const h = "#/" + route;
  if (replace) history.replaceState(null, "", h); else if (location.hash !== h) history.pushState(null, "", h);
  applyRoute();
}
function applyRoute(){
  const prev = S.route;
  S.scroll[prev === "auto" ? "auto" : prev] = window.scrollY;
  const r = parseHash();
  if (r.route === "paga") {
    const piano = r.piano === "max" ? "pro" : r.piano;
    if (S.token) {
      // 12/11: niente "paga_dopo" in memoria; la voce #/paga si sostituisce (il tasto indietro da Stripe non riapre
      // il pagamento) e la pagina si disegna prima di andare su Stripe
      history.replaceState(null, "", "#/affari"); S.route = "affari"; render({top:true}); loadCars();
      pagaSeServe(piano); return;
    }
    store.set("paga_dopo", {piano, t: Date.now()});
    toast("Entra (con Google, Apple o email): poi si apre subito il pagamento");
    go("entra", true); return;
  }
  if (r.route === "abbonamento") {
    // 12/11: al ritorno da Stripe si verifica il pagamento sul server (session_id) invece di aspettare solo il webhook
    const sid = new URLSearchParams(location.search).get("session_id");
    history.replaceState(null, "", location.pathname + "#/affari");
    S.route = "affari";
    if (r.esito === "ok" && S.token) { verificaPagamento(sid); return; }
    toast(r.esito === "ok" ? "Pagamento ricevuto: entra per vedere le auto" : "Pagamento annullato");
    render({top:true}); loadCars(true); return;
  }
  if (r.route === "accesso") { history.replaceState(null, "", "#/entra"); S.route = "entra"; render({top:true}); redeemCode(r.code); return; }
  if (S.token && ["entra","prova","vetrina"].includes(r.route)) { go("affari", true); return; }
  if (r.route === "entra") { S.esitoAccesso = r.esito; if (r.esito) history.replaceState(null, "", "#/entra"); }
  S.route = r.route; S.sel = r.sel; S.sheet = null; S.descOpen = false;
  if (S.route === "auto") { if (!canBrowse()) { go("entra", true); return; } loadDetail(S.sel); render({top:true}); }
  else if (S.route === "entra" || S.route === "prova") render({top:true});
  else render({y: S.scroll[S.route] || 0});
  if (isList(S.route) && canBrowse()) loadCars();
  if (S.route === "vendute" && canBrowse()) { loadVendute(); if (!S.cars) loadCars(); }
  if (S.route === SCL && S.token) loadScl();
  if (S.route === "ricerche" && S.token) rsCarica();
}
window.addEventListener("popstate", () => { if (S.sheet === "cerca") cmSpegni(); if (S.sheet) { S.sheet = null; } applyRoute(); });

/* ---------- disegno ---------- */
/* ---------- Assistente a voce ---------- */
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const TTS = "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
const A = {msgs: [], listening: false, busy: false, voice: store.get("voce", true), rec: null, text: "", speaking: false, unlocked: false, voiceObj: null};
const BOT_IDEE = ["Che affari ci sono oggi sopra i 3.000 € di guadagno?", "Fammi vedere tutte le Audi", "Auto sotto i 5.000 € senza danni",
                  "Quanto vale una Audi TT del 2014?", "Controlla la targa AB123CD e dimmi il prezzo di faro e paraurti"];
const MIC = '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>';
/* dentro le app (Instagram, Facebook, WhatsApp...) il microfono spesso non c'è */
const IN_APP = /FBAN|FBAV|Instagram|Line\/|WhatsApp|Telegram|GSA\/|; wv\)/i.test(navigator.userAgent || "");
function botFab(){ return `<button class="bot-fab" data-act="bot" data-voce="1" aria-label="Chiedi a Scovo a voce">${MIC}<span>Chiedi</span></button>`; }

/* ---- voce in uscita ----
   Con la voce naturale attiva (chiave sul server) l'audio arriva da /api/voce e suona come una persona.
   Senza, si usa la voce del telefono. */
const VOX = () => !!(S.metodi && S.metodi.voce && S.metodi.voce.tts);
const EARS = () => !!(S.metodi && S.metodi.voce && S.metodi.voce.stt && navigator.mediaDevices && window.MediaRecorder);
let player = null, speakToken = 0, speakEnd = null;
function pickVoice(){
  if (!TTS) return null;
  const vs = speechSynthesis.getVoices().filter(v => /^it/i.test(v.lang));
  const pref = [/premium|enhanced|natural|neural/i, /google/i, /alice|federica|paola|luca|elsa|diego|isabella/i];
  for (const re of pref) { const v = vs.find(v => re.test(v.name)); if (v) return v; }
  return vs[0] || null;
}
if (TTS) { A.voiceObj = pickVoice(); try { speechSynthesis.addEventListener("voiceschanged", () => { A.voiceObj = pickVoice(); }); } catch (e) {} }
function silentWav(){
  const n = 800, buf = new ArrayBuffer(44 + n), d = new DataView(buf);
  const w = (o, t) => { for (let i = 0; i < t.length; i++) d.setUint8(o + i, t.charCodeAt(i)); };
  w(0, "RIFF"); d.setUint32(4, 36 + n, true); w(8, "WAVE"); w(12, "fmt "); d.setUint32(16, 16, true); d.setUint16(20, 1, true);
  d.setUint16(22, 1, true); d.setUint32(24, 8000, true); d.setUint32(28, 8000, true); d.setUint16(32, 1, true); d.setUint16(34, 8, true);
  w(36, "data"); d.setUint32(40, n, true); for (let i = 0; i < n; i++) d.setUint8(44 + i, 128);
  return URL.createObjectURL(new Blob([buf], {type: "audio/wav"}));
}
/* iPhone: l'audio parte solo se il primo "play" avviene dentro un tocco. Lo facciamo subito, in silenzio. */
function unlockVoice(){
  if (!player) { player = new Audio(); player.preload = "auto"; player.setAttribute("playsinline", ""); }
  if (A.unlocked) return;
  A.unlocked = true;
  try { player.src = silentWav(); const pr = player.play(); if (pr && pr.catch) pr.catch(() => {}); } catch (e) {}
  if (TTS) { try { const u = new SpeechSynthesisUtterance(" "); u.volume = 0; u.lang = "it-IT"; speechSynthesis.speak(u); } catch (e) {} }
}
function speakable(t){
  return String(t || "").replace(/€/g, " euro").replace(/(\d)\.(\d{3})/g, "$1$2").replace(/\+(\d)/g, "più $1")
    .replace(/(\d)\s*[–-]\s*(\d)/g, "$1 a $2").replace(/\bkm\b/g, "chilometri").replace(/[*_#•]/g, " ");
}
function chunks(text, max){
  const parts = String(text).split(/(?<=[.!?;:])\s+/), out = [];
  parts.forEach(p => { p = p.trim(); if (!p) return; if (out.length && (out[out.length - 1] + " " + p).length < max) out[out.length - 1] += " " + p; else out.push(p); });
  return out;
}
async function fetchVoice(t){
  const headers = {"Content-Type": "application/json"}; if (S.token) headers.Authorization = "Bearer " + S.token;
  const r = await fetch("/api/voce", {method: "POST", headers, body: JSON.stringify({testo: t})});
  if (!r.ok) throw new Error("voce " + r.status);
  return URL.createObjectURL(await r.blob());
}
function playUrl(url, tok){
  return new Promise(res => {
    if (tok !== speakToken) return res(false);
    const done = ok => { player.onended = player.onerror = null; res(ok); };
    player.onended = () => done(true); player.onerror = () => done(false);
    player.src = url;
    const pr = player.play(); if (pr && pr.catch) pr.catch(() => done(false));
  });
}
function speakDevice(text, tok){
  return new Promise(res => {
    if (!TTS) return res();
    try {
      if (speechSynthesis.speaking || speechSynthesis.pending) speechSynthesis.cancel();
      const cs = chunks(speakable(text), 160); if (!cs.length) return res();
      cs.forEach((c, i) => {
        const u = new SpeechSynthesisUtterance(c); u.lang = "it-IT"; u.rate = 1.04;
        if (A.voiceObj) u.voice = A.voiceObj;
        if (i === cs.length - 1) u.onend = u.onerror = () => res();
        speechSynthesis.speak(u);
      });
      try { speechSynthesis.resume(); } catch (e) {}
      setTimeout(res, 60000);
    } catch (e) { res(); }
  });
}
/* parla e restituisce una promessa che finisce quando ha finito di parlare */
async function speak(text, force){
  if ((!A.voice && !force) || !text) return;
  stopVoice();
  const tok = ++speakToken;
  A.speaking = true; refreshSpeaking();
  try {
    if (VOX()) {
      // la prima frase parte subito, le altre si preparano mentre parla
      const cs = chunks(text, 220), urls = cs.map(c => fetchVoice(c).catch(() => null));
      let ok = true;
      for (let i = 0; i < cs.length && tok === speakToken; i++) {
        const u = await urls[i];
        if (!u) { ok = false; await speakDevice(cs.slice(i).join(" "), tok); break; }
        ok = await playUrl(u, tok); URL.revokeObjectURL(u);
        if (!ok && tok === speakToken) { await speakDevice(cs.slice(i).join(" "), tok); break; }
      }
    } else await speakDevice(text, tok);
  } finally {
    if (tok === speakToken) { A.speaking = false; refreshSpeaking(); }
  }
}
function stopVoice(){
  speakToken++;
  try { if (player) { player.pause(); player.onended && player.onended(); } } catch (e) {}
  try { if (TTS && (speechSynthesis.speaking || speechSynthesis.pending)) speechSynthesis.cancel(); } catch (e) {}
  if (A.speaking) { A.speaking = false; refreshSpeaking(); }
}
function refreshSpeaking(){
  const b = document.querySelector(".bb-stop");
  if (b) { b.dataset.act = A.speaking ? "bot-zitto" : "bot-ripeti"; b.textContent = A.speaking ? "Basta voce" : "Riascolta"; }
  if (VC.on) vcPaint();
}

function sheetBot(){
  const msgs = A.msgs.map((m, k) => m.role === "user" ? `<div class="b-msg me">${esc(m.content)}</div>` : `
    <div class="b-msg bot${m.err ? " b-err" : ""}">${esc(m.content)}${(m.auto || []).length ? `<div class="b-cars">${m.auto.slice(0, 3).map(c => `
      <button class="b-car" data-act="bot-open" data-v="${c.id}">${c.foto ? `<img src="${esc(c.foto)}" alt="" loading="lazy">` : `<span class="b-noimg">${CAR_SVG}</span>`}
        <span class="b-car-t"><b>${esc(c.nome)}</b><span>${esc([c.anno, c.zona].filter(Boolean).join(" · "))}</span>
        <span>${eur(c.prezzo)} · <em>${c.guadagno_da === c.guadagno_a ? "+" + eur(c.guadagno_a) : "+" + num(Math.max(c.guadagno_da, 0)) + "–" + num(c.guadagno_a) + " €"}</em></span></span></button>`).join("")}</div>` : ""}
      ${m.filtri && m.filtri.totale ? `<button class="btn btn-blue b-all" data-act="bot-catalogo" data-v="${k}">Vedi ${m.filtri.totale === 1 ? "l'auto" : "tutte le " + m.filtri.totale + " auto"} sullo schermo</button>` : ""}</div>`).join("");
  const micNote = !SR ? `<p class="hint b-note">${IN_APP ? "Qui dentro l'app il microfono non funziona: apri scovo.onrender.com in Safari o Chrome per parlare. Intanto puoi scrivere." : "Questo browser non ascolta la voce: scrivi la domanda, ti rispondo lo stesso" + (TTS ? " a voce." : ".")}</p>` : "";
  const ideas = A.msgs.length ? "" : `<div class="b-ideas"><p class="hint">${SR ? "Tocca il microfono e parla, oppure scrivi." : ""} Per esempio:</p>${BOT_IDEE.map(t => `<button class="pill" data-act="bot-idea" data-v="${esc(t)}">${esc(t)}</button>`).join("")}</div>`;
  return `
  <div class="sheet-wrap" data-act="close-bg"><div class="sheet bot-sheet" role="dialog" aria-modal="true" aria-labelledby="bh">
    <div class="sheet-head"><h2 id="bh">Chiedi a Scovo</h2><div style="display:flex;gap:4px;align-items:center">
      ${TTS ? `<button class="link" data-act="bot-voice" aria-pressed="${A.voice}">${A.voice ? "Voce sì" : "Voce no"}</button>` : ""}<button class="link" data-act="close">Chiudi</button></div></div>
    <div class="sheet-body bot-body" id="bot-body" aria-live="polite">${micNote}${ideas}${msgs}
      ${A.busy ? `<div class="b-msg bot b-wait"><span class="spin" aria-hidden="true"></span>Ci penso…</div>` : ""}
      <div class="b-live" id="bot-live" ${A.listening ? "" : "hidden"}>Ti ascolto…</div>
    </div>
    <form class="bot-foot" id="bot-form">
      <input id="bot-text" placeholder="${SR ? "Parla o scrivi qui" : "Scrivi la tua domanda"}" autocomplete="off" value="${esc(A.text)}" enterkeyhint="send">
      <button type="button" class="bot-mic${A.listening ? " on" : ""}${SR ? "" : " off"}" data-act="bot-mic" aria-label="${A.listening ? "Smetti di ascoltare" : "Parla"}">${MIC}</button>
      <button type="submit" class="bot-send" aria-label="Invia"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg></button>
    </form>
  </div></div>`;
}
function botScroll(){ const b = document.getElementById("bot-body"); if (b) b.scrollTop = b.scrollHeight; }
function botRender(){ if (S.sheet === "bot") { render({keep:true}); botScroll(); } }

/* mette tutte le auto trovate nell'elenco principale, come un catalogo */
function showCatalog(f, testo){
  if (!f) return;
  S.brands = f.marca ? [f.marca] : [];
  S.min = f.prezzo_min ? String(f.prezzo_min) : ""; S.max = f.prezzo_max ? String(f.prezzo_max) : "";
  S.stato = f.stato || "tutte";
  if (f.sconto != null) S.sconto = Math.min(10, Number(f.sconto));
  if (f.ordina) S.sort = f.ordina;
  S.bot = {testo: testo || "", modello: f.modello || "", guadagno_min: f.guadagno_min || 0, anno_min: f.anno_min || 0, km_max: f.km_max || 0, fonte: f.fonte || ""};
  saveFilters();
  S.sheet = null;
  if (S.route !== "affari") { S.scroll.affari = 0; go("affari"); }
  else render({top:true});
  if (!S.cars) loadCars(true);
}

async function botAsk(text){
  text = (text || "").trim(); if (!text || A.busy) return null;
  const i = document.getElementById("bot-text"); if (i) i.blur();      // chiude la tastiera: si vede la risposta
  A.msgs.push({role: "user", content: text}); A.text = ""; A.busy = true;
  botRender();
  let r;
  try {
    r = await api("/api/assistente", {method: "POST", body: {messages: A.msgs.filter(m => !m.err).slice(-12).map(m => ({role: m.role, content: m.content}))}});
  } catch (e) {
    A.busy = false;
    const msg = e.status === 429 ? (e.message || "Hai fatto tante domande oggi: riprova domani o entra col tuo account.") : e.message || "Non riesco a rispondere adesso, riprova.";
    A.msgs.push({role: "assistant", content: msg, err: true}); botRender(); VC.last = msg; return {talking: speak(msg, VC.on)};
  }
  A.busy = false;
  const risposta = r.risposta || "Non ho trovato una risposta.";
  A.msgs.push({role: "assistant", content: risposta, auto: r.auto || [], filtri: r.filtri || null});
  VC.last = risposta;
  const talking = speak(risposta, VC.on);
  if (r.filtri && r.filtri.totale > 0) showCatalog(r.filtri, risposta);     // le auto trovate vanno tutte sullo schermo
  else if (VC.on && S.sheet !== "bot") vcPaint();
  else botRender();
  return {talking};
}

const SR_ERR = {
  "not-allowed": "Il microfono è bloccato: permettilo nelle impostazioni del browser, oppure scrivi la domanda.",
  "service-not-allowed": IN_APP ? "Qui dentro l'app il microfono non va: apri il sito in Safari o Chrome. Intanto scrivi." : "Il riconoscimento vocale non è attivo su questo telefono: scrivi la domanda.",
  "audio-capture": "Non trovo il microfono: scrivi la domanda.",
  "network": "Per capire la voce serve internet: riprova o scrivi.",
  "no-speech": "Non ti ho sentito: tocca il microfono e parla subito."
};
function botListen(){
  if (!SR) {
    toast(IN_APP ? "Apri il sito in Safari o Chrome per parlare. Qui puoi scrivere." : "Questo browser non ascolta la voce: scrivi la domanda.");
    const i = document.getElementById("bot-text"); if (i) i.focus();
    return;
  }
  if (A.listening && A.rec) { try { A.rec.stop(); } catch (e) {} return; }
  stopVoice();
  let rec;
  try { rec = new SR(); } catch (e) { toast(SR_ERR["service-not-allowed"]); return; }
  A.rec = rec;
  rec.lang = "it-IT"; rec.interimResults = true; rec.continuous = false; rec.maxAlternatives = 1;
  let finalText = "", interimText = "", failed = false;
  const guard = setTimeout(() => { try { rec.stop(); } catch (e) {} }, 15000);
  rec.onresult = ev => {
    interimText = "";
    for (let i = ev.resultIndex; i < ev.results.length; i++) {
      if (ev.results[i].isFinal) finalText += ev.results[i][0].transcript; else interimText += ev.results[i][0].transcript;
    }
    const live = document.getElementById("bot-live"); if (live) { live.hidden = false; live.textContent = (finalText + " " + interimText).trim() || "Ti ascolto…"; }
  };
  rec.onerror = ev => { if (ev.error === "aborted") return; failed = true; toast(SR_ERR[ev.error] || "Non ho capito: riprova o scrivi la domanda."); };
  rec.onend = () => {
    clearTimeout(guard);
    A.listening = false; A.rec = null;
    const said = (finalText || interimText).trim();      // iPhone a volte chiude senza risultato "finale"
    if (said) botAsk(said); else { if (!failed && S.sheet === "bot") toast(SR_ERR["no-speech"]); botRender(); }
  };
  A.listening = true; botRender();
  try { rec.start(); } catch (e) { clearTimeout(guard); A.listening = false; A.rec = null; toast(SR_ERR["service-not-allowed"]); botRender(); }
}

/* ---------- Conversazione a mani libere ----------
   Tocchi "Chiedi" una volta: ascolta, capisce quando hai finito di parlare, risponde a voce
   e si rimette ad ascoltare. Le auto trovate restano sullo schermo. Tocchi la bolla per interromperlo. */
const VC = {on: false, state: "", heard: "", last: "", stream: null, ctx: null, mr: null, raf: 0, lv: 0, sr: null};
const VC_TXT = {ascolto: "Ti ascolto…", capisco: "Ho capito, un attimo…", penso: "Ci penso…", parlo: "", pausa: "In pausa: tocca per parlare"};
function vcDock(){
  if (!VC.on) return "";
  const cap = VC.state === "parlo" ? VC.last : VC.state === "ascolto" && VC.heard ? VC.heard : VC_TXT[VC.state] || "";
  return `<div class="vc-dock" role="region" aria-label="Conversazione con Scovo">
    <button class="vc-orb vc-${VC.state}" data-act="vc-orb" aria-label="${VC.state === "parlo" ? "Interrompi e parla" : VC.state === "ascolto" ? "Ho finito di parlare" : "Parla"}"><span class="vc-core"></span><span class="vc-ring"></span></button>
    <div class="vc-txt"><b>${VC.state === "parlo" ? "Scovo" : VC.state === "ascolto" ? "Tu" : "Scovo"}</b><span id="vc-cap">${esc(cap)}</span></div>
    <button class="vc-btn" data-act="vc-chat" aria-label="Scrivi o vedi la conversazione"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="6" width="20" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/></svg></button>
    <button class="vc-btn vc-x" data-act="vc-end" aria-label="Chiudi la conversazione"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button>
  </div>`;
}
function vcPaint(){
  if (S.sheet === "bot") return;
  const old = document.querySelector(".vc-dock");
  const html = vcDock();
  if (!old) { if (html) render({keep:true}); return; }
  if (!html) { old.remove(); return; }
  const t = document.createElement("div"); t.innerHTML = html; old.replaceWith(t.firstElementChild);
}
function vcSet(st, heard){ VC.state = st; if (heard != null) VC.heard = heard; vcPaint(); }

async function vcStart(){
  stopVoice(); unlockVoice();
  if (!SR && !EARS()) {          // niente microfono utilizzabile: si scrive
    toast(IN_APP ? "Apri il sito in Safari o Chrome per parlare. Qui puoi scrivere." : "Questo browser non ascolta la voce: scrivi la domanda.");
    S.sheet = "bot"; render({keep:true}); return;
  }
  // l'audio va "acceso" dentro il tocco (iPhone)
  if (EARS() && !VC.ctx) { try { VC.ctx = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) {} }
  try { VC.ctx && VC.ctx.resume(); } catch (e) {}
  VC.on = true; VC.heard = ""; if (S.sheet === "bot") S.sheet = null;
  render({keep:true});
  vcListen();
}
function vcEnd(){
  VC.on = false; VC.state = ""; stopVoice(); vcStopMic(true);
  if (VC.sr) { try { VC.sr.abort(); } catch (e) {} VC.sr = null; }
  vcPaint(); render({keep:true});
}
function vcStopMic(release){
  cancelAnimationFrame(VC.raf);
  if (VC.mr && VC.mr.state !== "inactive") { try { VC.mr.stop(); } catch (e) {} }
  if (release && VC.stream) { VC.stream.getTracks().forEach(t => t.stop()); VC.stream = null; }
}
async function vcListen(){
  if (!VC.on) return;
  stopVoice();
  vcSet("ascolto", "");
  if (EARS()) return vcRecord();
  return vcSpeechApi();
}
/* ascolto col riconoscimento del telefono (se non c'è la trascrizione sul server) */
function vcSpeechApi(){
  let rec; try { rec = new SR(); } catch (e) { toast(SR_ERR["service-not-allowed"]); return vcEnd(); }
  VC.sr = rec; rec.lang = "it-IT"; rec.interimResults = true; rec.continuous = false;
  let fin = "", inter = "", errored = "";
  rec.onresult = ev => { inter = ""; for (let i = ev.resultIndex; i < ev.results.length; i++) { if (ev.results[i].isFinal) fin += ev.results[i][0].transcript; else inter += ev.results[i][0].transcript; }
    VC.heard = (fin + " " + inter).trim(); const c = document.getElementById("vc-cap"); if (c) c.textContent = VC.heard; };
  rec.onerror = ev => { errored = ev.error; };
  rec.onend = () => {
    VC.sr = null; if (!VC.on) return;
    const said = (fin || inter).trim();
    if (said) return vcSend(said);
    if (errored && errored !== "no-speech" && errored !== "aborted") { toast(SR_ERR[errored] || "Il microfono non funziona: scrivi la domanda."); return vcEnd(); }
    vcSet("pausa");
  };
  try { rec.start(); } catch (e) { toast(SR_ERR["service-not-allowed"]); vcEnd(); }
}
/* ascolto registrando: capisce da solo quando hai smesso di parlare, poi trascrive sul server */
async function vcRecord(){
  try {
    if (!VC.stream || !VC.stream.active) VC.stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}});
  } catch (e) {
    toast(e && e.name === "NotAllowedError" ? SR_ERR["not-allowed"] : "Non riesco ad aprire il microfono: scrivi la domanda.");
    if (SR) return vcSpeechApi();
    return vcEnd();
  }
  if (!VC.on) return vcStopMic(true);
  const types = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];
  const mime = types.find(t => { try { return MediaRecorder.isTypeSupported(t); } catch (e) { return false; } }) || "";
  let mr; try { mr = new MediaRecorder(VC.stream, mime ? {mimeType: mime} : undefined); } catch (e) { if (SR) return vcSpeechApi(); return vcEnd(); }
  VC.mr = mr; const parts = [];
  mr.ondataavailable = e => { if (e.data && e.data.size) parts.push(e.data); };
  let spoke = false, aborted = false;
  mr.onstop = async () => {
    cancelAnimationFrame(VC.raf);
    if (!VC.on || aborted || VC.mr !== mr) return;
    VC.mr = null;
    if (!spoke) return vcSet("pausa");
    vcSet("capisco");
    const blob = new Blob(parts, {type: mr.mimeType || mime || "audio/webm"});
    const headers = {"Content-Type": blob.type || "audio/webm"}; if (S.token) headers.Authorization = "Bearer " + S.token;
    try {
      const r = await fetch("/api/trascrivi", {method: "POST", headers, body: blob});
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.error || d.errore || "Non ho capito");
      if (!VC.on) return;
      if (!(d.testo || "").trim()) { toast("Non ho capito bene: ripeti?"); return vcListen(); }
      vcSend(d.testo);
    } catch (e) { toast(e.message || "Non ho capito: riprova"); if (VC.on) vcSet("pausa"); }
  };
  mr.start(250);
  // misura del volume: si vede sulla bolla e serve a capire quando hai finito
  let an = null, data = null;
  try { const src = VC.ctx.createMediaStreamSource(VC.stream); an = VC.ctx.createAnalyser(); an.fftSize = 1024; src.connect(an); data = new Uint8Array(an.fftSize); } catch (e) {}
  const t0 = performance.now(); let lastVoice = t0, noise = 0.012;
  const tick = () => {
    if (VC.mr !== mr) return;
    const now = performance.now();
    let rms = 0;
    if (an) { an.getByteTimeDomainData(data); for (let i = 0; i < data.length; i++) { const v = (data[i] - 128) / 128; rms += v * v; } rms = Math.sqrt(rms / data.length); }
    if (!spoke && now - t0 < 400) noise = Math.max(noise, rms * 1.2);          // rumore di fondo dei primi istanti
    const thr = Math.max(0.025, noise * 2.2);
    if (rms > thr) { spoke = true; lastVoice = now; }
    VC.lv = Math.min(1, rms * 9); const o = document.querySelector(".vc-orb"); if (o) o.style.setProperty("--lv", VC.lv.toFixed(2));
    const silence = now - lastVoice;
    if ((spoke && silence > 1100) || (!spoke && now - t0 > 7000) || now - t0 > 20000 || (!an && now - t0 > 6000 && (spoke = true))) { try { mr.stop(); } catch (e) {} return; }
    VC.raf = requestAnimationFrame(tick);
  };
  VC.abortRec = () => { aborted = true; try { mr.stop(); } catch (e) {} };
  VC.raf = requestAnimationFrame(tick);
}
async function vcSend(text){
  if (!VC.on) return;
  VC.heard = text; vcSet("penso");
  vcStopMic(true);                         // iPhone: col microfono aperto la voce esce bassa dall'auricolare
  const res = await botAsk(text);          // risposta arrivata, la voce sta partendo
  if (!VC.on) return;
  if (!res) return vcListen();
  vcSet("parlo");
  await res.talking;
  if (VC.on && VC.state === "parlo") vcListen();
}
function vcOrb(){
  unlockVoice();
  if (VC.state === "parlo" || VC.state === "penso") { stopVoice(); return vcListen(); }      // lo interrompi e parli tu
  if (VC.state === "ascolto") { if (VC.mr) { try { VC.mr.stop(); } catch (e) {} } else if (VC.sr) { try { VC.sr.stop(); } catch (e) {} } return; }
  vcListen();
}


/* ---------- "Cercamela" (9/11, piano Max) ----------
   Il commerciante dice a voce l'auto che vuole (marca, modello, anno, km, budget). La richiesta arriva a noi e
   entro 30 minuti gli troviamo la migliore dei privati in zona. Tocchi il microfono, parli, tocchi di nuovo:
   il testo si può correggere prima di mandarlo. */
const CM = {testo: "", rec: false, busy: false, trascrivo: false, err: "", sent: null, lista: null, max: null, intanto: [], mr: null, sr: null, stream: null, timer: 0, t0: 0};
const CM_IDEE = ["Golf 7 diesel dal 2017, sotto i 120.000 km, massimo 11.000 €",
                 "Una 500 o una Panda a benzina sotto i 5.000 €, anche con qualche graffio",
                 "SUV ibrido, Toyota C-HR o Kia Niro, dal 2019, budget 17.000 €"];
function cmNovita(){
  if (!canBrowse() || S.paywall) return "";
  if (store.get("cmTipVisto", false) && !window.NOV_ORA) return "";
  window.NOV_ORA = true; store.set("cmTipVisto", true);   // si vede in questa visita, poi non più
  return `<div class="tip cm-nov" role="note"><span class="eur" aria-hidden="true">${MIC}</span><span><b>Novità:</b> cercala a voce</span><button class="tip-x" data-act="cm-tip-x" aria-label="Chiudi">×</button></div>`;
}
function cmFab(){
  return `<button class="bot-fab cm-fab" data-act="cm-open" aria-label="Chiedi l'auto che cerchi"><span class="cm-fab-ic">${MIC}</span><span class="cm-fab-t"><b>Chiedi</b><small>la troviamo noi</small></span></button>`;
}
async function cmCarica(){
  try { const d = await api("/api/richieste-auto"); CM.max = !!d.max; CM.lista = d.richieste || []; }
  catch (e) { CM.max = perm("appuntamenti"); CM.lista = CM.lista || []; }
  if (S.sheet === "cerca" && !(document.activeElement && document.activeElement.id === "cm-text")) render({keep:true});
}
function cmQuando(iso){
  const d = new Date(iso), m = Math.round((Date.now() - d) / 60000);
  return m < 1 ? "adesso" : m < 60 ? m + " min fa" : d.toLocaleString("it-IT", {day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"});
}
const CM_STATO = {in_cerca: ["Stiamo cercando", "cm-st-on"], trovata: ["Trovata", "cm-st-ok"], non_trovata: ["Non trovata", "cm-st-no"]};
function cmLista(){
  const l = (CM.lista || []).filter(r => !CM.sent || r.id !== CM.sent.id);
  if (!l.length) return "";
  return `<div class="cm-sec">Le tue richieste</div><div class="cm-list">${l.slice(0, 5).map(r => { const st = CM_STATO[r.stato] || CM_STATO.in_cerca;
    return `<div class="cm-req"><div class="cm-req-top"><span class="cm-st ${st[1]}">${st[0]}</span><small>${esc(cmQuando(r.quando))}</small></div>
      <p>${esc(r.testo)}</p>${r.risposta ? `<p class="cm-risp">${esc(r.risposta)}</p>` : ""}</div>`; }).join("")}</div>`;
}
function cmIntanto(){
  if (!(CM.intanto || []).length) return "";
  return `<div class="cm-sec">Intanto, già su Scovo</div><div class="b-cars">${CM.intanto.map(c => `
    <button class="b-car" data-act="bot-open" data-v="${c.id}">${c.foto ? `<img src="${esc(c.foto)}" alt="" loading="lazy">` : `<span class="b-noimg">${CAR_SVG}</span>`}
      <span class="b-car-t"><b>${esc(c.nome)}</b><span>${esc([c.anno, c.zona].filter(Boolean).join(" · "))}</span>
      <span>${eur(c.prezzo)} · <em>+${eur(Math.max(c.guadagno_da, 0))}</em></span></span></button>`).join("")}</div>`;
}
function sheetCerca(){
  const head = `<div class="sheet-head"><h2 id="cmh" class="sr">Cercamela tu</h2><button class="link" data-act="close">Chiudi</button></div>`;
  const wrap = (b, foot) => `<div class="sheet-wrap" data-act="close-bg"><div class="sheet cm-sheet" role="dialog" aria-modal="true" aria-labelledby="cmh">${head}<div class="sheet-body cm-body">${b}</div>${foot ? `<div class="sheet-foot">${foot}</div>` : ""}</div></div>`;
  if (CM.max === null) return wrap(`<div class="cm-wait"><span class="spin" aria-hidden="true"></span>Un attimo…</div>`);
  if (!S.token) return wrap(`<div class="cm-hero"><div class="cm-badge">Piano Max</div><h3>Dicci che auto cerchi, la troviamo noi</h3>
      <p>Entra con il tuo account per chiederci un'auto su misura.</p></div><a class="l-btn l-btn-blue" href="#/entra" style="width:100%">Entra</a>`);
  if (!CM.max) return wrap(`<div class="cm-hero"><div class="cm-badge">Solo piano Max</div><h3>Dicci che auto cerchi, la troviamo noi</h3>
      <p>Ci dici a voce l'auto che vuoi e <b>entro 30 minuti</b> ti troviamo la migliore dei privati in zona. Poi l'appuntamento col privato lo fissiamo noi.</p></div>
      <ul class="checks cm-checks"><li>Basta parlare: niente filtri</li><li>La migliore occasione in zona entro 30 minuti</li><li>Appuntamento col privato fissato da noi</li><li>Garanzia di due auto al mese</li></ul>
      <button class="l-btn l-btn-blue" data-act="abbonati" data-v="pro" style="width:100%" ${S.payBusy ? "disabled" : ""}>${S.payBusy ? "Apro il pagamento…" : "Passa al piano Max"}</button>${cmLista()}`);
  if (CM.sent) return wrap(`<div class="cm-done"><div class="cm-ok" aria-hidden="true"><svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg></div>
      <h3>Richiesta ricevuta!</h3><p>Ci mettiamo subito a cercare: <b>entro 30 minuti</b> ti mandiamo la migliore auto che troviamo dai privati in zona.</p>
      <blockquote class="cm-quote">${esc(CM.sent.testo)}</blockquote>${CM.sent.avviso_ok ? "" : `<p class="hint">La richiesta è salvata. Se entro 30 minuti non ti abbiamo scritto, chiamaci al 348 242 5633.</p>`}
      <button class="btn btn-blue" data-act="cm-nuova" style="width:100%">Cerca un'altra auto</button></div>${cmIntanto()}${cmLista()}`);
  const parla = SR || EARS();
  const stato = CM.rec ? `<span class="cm-live"><i></i>Ti ascolto… tocca quando hai finito</span>` : CM.trascrivo ? `<span class="cm-live">Scrivo quello che hai detto…</span>`
    : parla ? `<span>${CM.testo ? "Tocca per aggiungere altro" : "Tocca e parla"}</span>` : `<span>${IN_APP ? "Per parlare apri il sito in Safari o Chrome. Intanto scrivi qui sotto." : "Scrivi qui sotto l'auto che cerchi."}</span>`;
  return wrap(`<div class="cm-hero"><div class="cm-badge">Piano Max · entro 30 minuti</div><h3>Che auto cerchi?</h3>
      <p>Dillo come lo diresti a un collega: marca, modello, anno, km, alimentazione e quanto vuoi spendere. La migliore dei privati in zona la troviamo noi.</p></div>
    ${parla ? `<div class="cm-mic-wrap"><button class="cm-mic${CM.rec ? " on" : ""}" data-act="cm-mic" aria-label="${CM.rec ? "Ho finito di parlare" : "Parla"}" ${CM.trascrivo || CM.busy ? "disabled" : ""}>${CM.rec ? '<svg width="34" height="34" viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2.5" fill="currentColor"/></svg>' : MIC.replace(/width="26" height="26"/, 'width="38" height="38"')}<span class="cm-ring"></span></button>${stato}</div>` : `<div class="cm-mic-wrap">${stato}</div>`}
    <label class="cm-field"><span>La tua richiesta</span><textarea id="cm-text" rows="4" maxlength="1500" placeholder="Es. Golf 7 diesel dal 2017, sotto i 120.000 km, massimo 11.000 €">${esc(CM.testo)}</textarea></label>
    ${!CM.testo ? `<div class="cm-sec">Esempi</div><div class="cm-ideas">${CM_IDEE.map(t => `<button class="pill" data-act="cm-idea" data-v="${esc(t)}"><span class="ic-dot">${ICON.quote}</span><span>${esc(t)}</span></button>`).join("")}</div>` : ""}
    ${cmLista()}`, `${CM.err ? `<span class="err" role="alert">${esc(CM.err)}</span>` : ""}<button class="btn btn-blue cm-send" data-act="cm-send" ${CM.busy || CM.rec || CM.trascrivo || CM.testo.trim().length < 6 ? "disabled" : ""}>${CM.busy ? "Invio…" : "Trovamela"}</button>`);
}
function cmPaint(){ if (S.sheet === "cerca") render({keep:true}); }
function cmAggiungi(t){ t = String(t || "").trim(); if (!t) return; CM.testo = (CM.testo ? CM.testo.replace(/\s+$/, "") + " " : "") + t; }
function cmStop(){
  clearTimeout(CM.timer);
  if (CM.mr && CM.mr.state !== "inactive") { try { CM.mr.stop(); } catch (e) {} }
  if (CM.sr) { try { CM.sr.stop(); } catch (e) {} }
}
function cmChiudiMic(){ if (CM.stream) { CM.stream.getTracks().forEach(t => t.stop()); CM.stream = null; } }
/* 9/11 revisione: microfono spento davvero (niente trascrizione) se il foglio si chiude o la pagina va in secondo piano */
function cmSpegni(){
  clearTimeout(CM.timer);
  if (CM.mr) { const mr = CM.mr; CM.mr = null; mr.onstop = null; try { mr.stop(); } catch (e) {} }
  if (CM.sr) { try { CM.sr.abort(); } catch (e) {} CM.sr = null; }
  cmChiudiMic(); CM.rec = false;
}
document.addEventListener("visibilitychange", () => { if (document.hidden && CM.rec) { cmSpegni(); cmPaint(); } });
window.addEventListener("pagehide", () => { if (CM.rec) cmSpegni(); });
async function cmMic(){
  if (CM.rec) { cmStop(); return; }
  CM.err = ""; stopVoice();
  if (EARS()) {
    try { CM.stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}}); }
    catch (e) { toast(e && e.name === "NotAllowedError" ? SR_ERR["not-allowed"] : "Non riesco ad aprire il microfono: scrivi la richiesta."); if (!SR) return; return cmSpeech(); }
    const types = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];
    const mime = types.find(t => { try { return MediaRecorder.isTypeSupported(t); } catch (e) { return false; } }) || "";
    let mr; try { mr = new MediaRecorder(CM.stream, mime ? {mimeType: mime} : undefined); } catch (e) { cmChiudiMic(); return SR ? cmSpeech() : toast("Scrivi la richiesta qui sotto."); }
    const parts = []; CM.mr = mr;
    mr.ondataavailable = e => { if (e.data && e.data.size) parts.push(e.data); };
    mr.onstop = async () => {
      CM.rec = false; CM.mr = null; cmChiudiMic();
      if (performance.now() - CM.t0 < 700 || !parts.length) { cmPaint(); return; }
      CM.trascrivo = true; cmPaint();
      const blob = new Blob(parts, {type: mr.mimeType || mime || "audio/webm"});
      const headers = {"Content-Type": blob.type || "audio/webm"}; if (S.token) headers.Authorization = "Bearer " + S.token;
      try {
        const r = await fetch("/api/trascrivi", {method: "POST", headers, body: blob});
        const d = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(d.error || d.errore || "Non ho capito: riprova o scrivi");
        if ((d.testo || "").trim()) cmAggiungi(d.testo); else toast("Non ho sentito niente: riprova");
      } catch (e) { toast(e.message || "Non ho capito: riprova o scrivi"); }
      CM.trascrivo = false; cmPaint();
    };
    CM.t0 = performance.now(); mr.start(250); CM.rec = true; cmPaint();
    CM.timer = setTimeout(cmStop, 60000);           // al massimo un minuto per volta
    return;
  }
  if (SR) return cmSpeech();
  toast("Questo browser non ascolta la voce: scrivi la richiesta.");
}
function cmSpeech(){
  let rec; try { rec = new SR(); } catch (e) { toast(SR_ERR["service-not-allowed"]); return; }
  CM.sr = rec; rec.lang = "it-IT"; rec.interimResults = true; rec.continuous = true;
  let fin = "", inter = "";
  rec.onresult = ev => { inter = ""; for (let i = ev.resultIndex; i < ev.results.length; i++) { if (ev.results[i].isFinal) fin += ev.results[i][0].transcript + " "; else inter += ev.results[i][0].transcript; }
    const live = document.querySelector(".cm-live"); if (live) live.textContent = (fin + inter).trim() || "Ti ascolto…"; };
  rec.onerror = ev => { if (ev.error !== "aborted" && ev.error !== "no-speech") toast(SR_ERR[ev.error] || "Non ho capito: riprova o scrivi."); };
  rec.onend = () => { clearTimeout(CM.timer); CM.sr = null; CM.rec = false; cmAggiungi(fin || inter); cmPaint(); };
  CM.rec = true; cmPaint(); CM.timer = setTimeout(cmStop, 60000);
  try { rec.start(); } catch (e) { CM.rec = false; CM.sr = null; toast(SR_ERR["service-not-allowed"]); cmPaint(); }
}
async function cmInvia(){
  const t = document.getElementById("cm-text"); if (t) CM.testo = t.value;
  if (CM.busy || CM.testo.trim().length < 6) return;
  CM.busy = true; CM.err = ""; cmPaint();
  try {
    const d = await api("/api/richieste-auto", {method: "POST", body: {testo: CM.testo.trim(), zona: S.zona || "tutte"}});
    CM.sent = {id: d.id, testo: CM.testo.trim(), avviso_ok: d.avviso_ok !== false}; CM.lista = d.richieste || CM.lista; CM.intanto = d.intanto || []; CM.testo = "";
  } catch (e) { CM.err = e.message || "Invio non riuscito: riprova"; }
  CM.busy = false; cmPaint();
}
const ALTRE = ["incidentate","economiche","supercar","supercar-lombardia"];
function tabBar(){
  const cur = S.route === "auto" ? (S.fromInc || "affari") : S.route;
  const ok = TABS.filter(([id]) => tabOk(id)), altre = ok.filter(([id]) => ALTRE.includes(id));
  const ic = p => `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
  const voce = ([id,l,p]) => `<button data-act="tab" data-v="${id}" aria-current="${cur === id ? "page" : "false"}">${ic(p)}<span>${l}</span></button>`;
  const altro = altre.length ? `<button data-act="altro" aria-haspopup="dialog" aria-current="${ALTRE.includes(cur) ? "page" : "false"}">${ic('<circle cx="12" cy="12" r="9"/><path d="M8 12h.01M12 12h.01M16 12h.01"/>')}<span>Altro</span></button>` : "";
  /* 30/11 (cliente): lo stock (gestionale) sempre in vista nella barra, non più solo dentro Profilo */
  const stock = `<button data-act="tab" data-v="stock" aria-current="false">${ic('<path d="M3 21V9l9-6 9 6v12"/><path d="M7 21v-7h10v7"/><path d="M7 17h10"/>')}<span>Stock</span></button>`;
  return `<nav class="tabs" aria-label="Sezioni"><span class="tab-ind" aria-hidden="true"></span>${ok.filter(([id]) => !ALTRE.includes(id) && id !== "profilo").map(voce).join("")}${altro}${stock}${ok.filter(([id]) => id === "profilo").map(voce).join("")}</nav>`;
}
function sheetAltro(){
  const cur = S.route === "auto" ? (S.fromInc || "affari") : S.route;
  return `<div class="sheet-wrap" data-act="close-bg"><div class="sheet al-sheet" role="dialog" aria-modal="true" aria-labelledby="alh">
    <div class="sheet-head"><h2 id="alh">Altro</h2><button class="link" data-act="close">Chiudi</button></div>
    <div class="sheet-body"><div class="sec-title">Altre sezioni</div><div class="plist">${TABS.filter(([id]) => ALTRE.includes(id) && tabOk(id)).map(([id,l,p]) =>
      `<button data-act="altro-vai" data-v="${id}" aria-current="${cur === id ? "page" : "false"}"><span class="pl-ic"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>${l}</span>${ICON.next}</button>`).join("")}</div></div>
  </div></div>`;
}

function render(opts){
  opts = opts || {};
  const y = window.scrollY;
  const active = document.activeElement && document.activeElement.id;
  const chipsX = [...document.querySelectorAll(".chips")].map(c => c.scrollLeft);
  const land = document.getElementById("landing-root");
  if (!canBrowse() && S.route === "vetrina") {
    if (land) land.hidden = false; $app.hidden = true; $app.innerHTML = "";
    document.title = "Scovo · le auto da girare, prima degli altri";
    if (opts.y != null) window.scrollTo(0, opts.y);
    return;
  }
  if (land) land.hidden = true; $app.hidden = false;
  if (posServe()) apriPos("chiedi");      // 27/11 sera: la prima volta, pannello della posizione (una volta sola)
  let html;
  if (!S.token && (!guest() || S.route === "entra" || S.route === "prova")) { html = viewLogin(); document.title = (S.route === "prova" ? "Prova Scovo" : "Entra") + " · Scovo"; }
  else if (guest() && ["vendi","ricambi","profilo",SCL].includes(S.route)) { html = viewGuestLock() + tabBar(); }
  else if (S.token && S.pagaStato && conAbbonamento(S.route)) { html = viewPagamento(); }
  else if (S.paywall && S.token && conAbbonamento(S.route)) { html = viewPaywall(); }
  else if (S.route === "auto") { html = viewDetail(); }
  else html = (S.route === "vendi" ? viewVendi() : S.route === "ricambi" ? viewRicambi() : S.route === "profilo" ? viewProfilo() : S.route === "vendute" ? viewVendute() : S.route === SCL ? viewScl() : S.route === "ricerche" ? viewRicerche() : viewList()) + tabBar();
  if (canBrowse()) {
    if ((isList(S.route) || S.route === "vendute") && !S.sheet && !VC.on && !S.paywall) html += cmFab();     // 9/11: "Chiedi" = Cercamela (piano Max)
    if (VC.on && S.sheet !== "bot" && S.route !== "auto") html += vcDock();
    html += S.sheet === "filters" ? sheetFilters() : S.sheet === "parts" ? sheetParts() : S.sheet === "comprata" ? sheetComprata() : S.sheet === "venduta" ? sheetVenduta() : S.sheet === "appuntamento" ? sheetAppuntamento() : S.sheet === "azienda" ? sheetAzienda() : S.sheet === "bot" ? sheetBot() : S.sheet === "cerca" ? sheetCerca() : S.sheet === "altro" ? sheetAltro() : S.sheet === "pos" ? sheetPos() : S.sheet === "rs-salva" ? sheetRsSalva() : S.sheet === "rs-email" ? sheetRsEmail() : "";
    const t = S.route === "auto" ? ((S.cars || []).find(c => c.id === S.sel) || {}).nome : ({affari:"Affari", trattare:"Da trattare", incidentate:"Incidentate", economiche:"Sotto 3.000 €", supercar:"Supercar Europa", "supercar-lombardia":"Sportive e supercar in Lombardia", vendute:"Già vendute", vendi:"Vendi", ricambi:"Ricambi", profilo:"Profilo", ricerche:"Le mie ricerche"})[S.route];
    document.title = (t ? t + " · " : "") + "Scovo";
  }
  if (S.sheet && S.sheet === FX.sheet) html = html.replace('class="sheet-wrap', 'class="sheet-wrap still');
  FX.sheet = S.sheet;
  $app.innerHTML = html;
  $app.classList.toggle("vc-on", VC.on);
  document.body.style.overflow = S.sheet || S.full != null ? "hidden" : "";
  if (active) { const el = document.getElementById(active); if (el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA")) { el.focus({preventScroll:true}); try { el.setSelectionRange(el.value.length, el.value.length); } catch (e) {} } }
  document.querySelectorAll(".chips").forEach((c, i) => { if (chipsX[i]) c.scrollLeft = chipsX[i]; });
  const slides = document.getElementById("slides");
  if (slides) slides.addEventListener("scroll", () => {
    const i = Math.round(slides.scrollLeft / slides.clientWidth);
    document.querySelectorAll("#dots i").forEach((d, k) => d.classList.toggle("on", k === i));
    const gc = document.getElementById("gcount"); if (gc) gc.textContent = (i + 1) + "/" + slides.children.length;
  }, {passive:true});
  const lbs = document.getElementById("lbs");
  if (lbs) {
    const k = lbs.children[S.full || 0]; if (k) lbs.scrollLeft = k.offsetLeft - (lbs.clientWidth - k.clientWidth) / 2;
    const segna = i => { S.full = i; const n = document.getElementById("lbcount"); if (n) n.textContent = (i + 1) + "/" + lbs.children.length;
      document.querySelectorAll("#lbdots i").forEach((d, j) => d.classList.toggle("on", j === i));
      document.querySelectorAll("#lbth .lb-t").forEach((t, j) => { t.setAttribute("aria-current", String(j === i)); if (j === i) t.scrollIntoView({block: "nearest", inline: "center"}); }); };
    lbs.addEventListener("scroll", () => { const c = lbs.scrollLeft + lbs.clientWidth / 2; let b = 0, d = 1e9;
      [...lbs.children].forEach((el, j) => { const x = Math.abs(el.offsetLeft + el.clientWidth / 2 - c); if (x < d) { d = x; b = j; } }); if (b !== S.full) segna(b); }, {passive:true}); }
  fx();
  if (opts.top) window.scrollTo(0, 0);
  else if (opts.y != null) window.scrollTo(0, opts.y);
  else if (opts.keep) window.scrollTo(0, y);
  else window.scrollTo(0, y);
  if (S.sheet && S.sheet !== "bot") { const sh = document.querySelector(".sheet"); if (sh && !sh.contains(document.activeElement)) { const f = sh.querySelector("h2"); if (f) { f.tabIndex = -1; f.focus({preventScroll:true}); } } }
}

/* ---------- grafici (SVG in linea, solo dati veri; si disegnano una volta, spenti con "riduci movimento") ---------- */
const R1 = n => Math.round(n * 10) / 10;
function curva(P){
  // curva morbida che non va oltre i punti veri (cubica monotona)
  const n = P.length; if (n < 2) return "";
  const dx = [], s = [], m = [];
  for (let i = 0; i < n - 1; i++) { dx[i] = Math.max(P[i + 1][0] - P[i][0], 0.01); s[i] = (P[i + 1][1] - P[i][1]) / dx[i]; }
  m[0] = s[0]; m[n - 1] = s[n - 2];
  for (let i = 1; i < n - 1; i++) m[i] = s[i - 1] * s[i] <= 0 ? 0 : 3 * (dx[i - 1] + dx[i]) / ((2 * dx[i] + dx[i - 1]) / s[i - 1] + (dx[i] + 2 * dx[i - 1]) / s[i]);
  let d = `M${R1(P[0][0])},${R1(P[0][1])}`;
  for (let i = 0; i < n - 1; i++) d += ` C${R1(P[i][0] + dx[i] / 3)},${R1(P[i][1] + m[i] * dx[i] / 3)} ${R1(P[i + 1][0] - dx[i] / 3)},${R1(P[i + 1][1] - m[i + 1] * dx[i] / 3)} ${R1(P[i + 1][0])},${R1(P[i + 1][1])}`;
  return d;
}
const dataBreve = t => new Date(t).toLocaleDateString("it-IT", {day: "numeric", month: "short"});
function anelli(archi, size){
  // archi: [{p: 0..1, tono}] dall'esterno all'interno
  const sw = archi.length > 1 ? 9 : 12, gap = 3;
  return `<svg class="viz-ring" viewBox="0 0 120 120" width="${size}" height="${size}" aria-hidden="true">${archi.map((a, i) => { const r = 54 - sw / 2 - i * (sw + gap);
    return `<circle cx="60" cy="60" r="${r}" class="ring-tr" stroke-width="${sw}"/><circle cx="60" cy="60" r="${r}" class="ring-arc t-${a.tono}" stroke-width="${sw}" pathLength="100" stroke-dasharray="${R1(Math.max(0, Math.min(1, a.p)) * 100)} 100" style="animation-delay:${i * 120}ms" transform="rotate(-90 60 60)"/>`; }).join("")}</svg>`;
}
function barre(righe){
  return `<div class="viz-bars">${righe.map((r, i) => `<div class="vb"><div class="vb-top"><span>${r.k}</span><b class="${r.tonoTesto || ""}">${r.v}</b></div><span class="vb-tr"><i class="t-${r.tono}" style="width:${R1(Math.max(0, Math.min(1, r.p)) * 100)}%;animation-delay:${i * 90}ms"></i></span></div>`).join("")}</div>`;
}
function vizTesta(ic, titolo, destra){ return `<div class="viz-h"><span class="viz-ic">${ic}</span><h3>${titolo}</h3>${destra ? `<span class="viz-r">${destra}</span>` : ""}</div>`; }
function vizOggi(list){
  // riassunto dell'elenco in una riga: valori calcolati dalle auto caricate
  const N = list.length; if (N < 2) return "";
  const g = list.map(c => c.gain).filter(x => x > -1e5 && isFinite(x));
  const media = g.length ? g.reduce((a, b) => a + b, 0) / g.length : null;
  const daCont = list.filter(c => !c.aperta).length;
  const conData = list.filter(c => c.nuova && !isNaN(Date.parse(c.nuova)));
  const nuove = conData.filter(c => Date.now() - Date.parse(c.nuova) < 864e5).length;
  const cella = (ring, num, k) => `<div class="vo-c">${ring}<div><b>${num}</b><span>${k}</span></div></div>`;
  return `<section class="viz-card viz-oggi" data-viz="oggi-${S.route}" aria-label="Oggi su Scovo">
    ${cella(anelli([{p: daCont / N, tono: "info"}], 30), `${daCont}<small>/${N}</small>`, "da contattare")}
    ${conData.length ? cella(anelli([{p: nuove / N, tono: "acc"}], 30), `${nuove}<small>/${N}</small>`, "nuove da ieri") : ""}
    ${media != null ? `<div class="vo-c vo-m"><div><b class="good">${eur(media)}</b><span>margine medio</span></div></div>` : ""}</section>`;
}
function vizCosti(c){
  // prezzo rispetto al mercato (anello) e come si divide la rivendita (barre); torna esatto: prezzo + pezzi + costi + guadagno = rivendita
  if (c.pv || !c.mercato || !c.riv || !(c.gain > -1e5)) return "";
  const riv = c.riv, rip = c.rip_hi || 0, cf = S.costs || 0, f = c.prezzo / c.mercato, sotto = Math.round((1 - f) * 100);
  const righe = [{k: "Prezzo chiesto", v: eur(c.prezzo), p: c.prezzo / riv, tono: "info"},
    {k: "Guadagno al prezzo chiesto", v: gainTxt(c), p: Math.max(0, c.gain) / riv, tono: "good", tonoTesto: "good"}];
  const piccole = `<div class="vb-plain"><div><span>Riparazioni</span><b class="${rip ? "warn" : ""}">${ripTxt(c)}</b></div><div><span>Tagliando e pulizia</span><b>${eur(cf)}</b></div></div>`;
  return `<section class="viz-card" data-viz="costi-${c.id}">${vizTesta(ICON.cardp, "Prezzo e costi", `<span class="viz-soft">su ${eur(riv)} di rivendita</span>`)}
    <div class="viz-row"><div class="ring-wrap">${anelli([{p: Math.min(1, f), tono: sotto >= 0 ? "info" : "warn"}], 112)}<div class="ring-c"><b class="${sotto >= 0 ? "good" : "warn"}">${sotto >= 0 ? "−" : "+"}${Math.abs(sotto)}%</b><span>${sotto >= 0 ? "sotto" : "sopra"} il mercato</span></div></div><div class="vc-right">${barre(righe)}${piccole}</div></div>
    <p class="viz-foot">Mercato ${eur(c.mercato)}, rivendita veloce ${eur(riv)}. Già tolti i costi: al massimo ${eur(cf)} fissi più i pezzi.</p></section>`;
}
function vizStorico(c, t){
  // prezzo dell'annuncio nel tempo; senza storico: le vendute di recente come punti; senza nemmeno quelle: niente grafico
  const W = 320, H = 132, top = 14, bot = 104, L = 8, Rr = W - 10;
  const st = ((t && t.storico) || []).filter(x => x && x.prezzo && !isNaN(Date.parse(x.data)));
  const byDay = new Map(); st.forEach(x => byDay.set(x.data, x.prezzo));
  let pts = [...byDay].map(([d, p]) => [Date.parse(d), p]).sort((a, b) => a[0] - b[0]);
  if (pts.length && c.prezzo && Date.now() - pts[pts.length - 1][0] > 864e5) pts.push([Date.now(), c.prezzo]);   // oggi: il prezzo attuale dell'annuncio
  else if (pts.length && c.prezzo) pts[pts.length - 1][1] = c.prezzo;
  if (pts.length >= 2 && st.length >= 2) {
    const t0 = pts[0][0], t1 = pts[pts.length - 1][0], lo = Math.min(...pts.map(p => p[1])), hi = Math.max(...pts.map(p => p[1]));
    const span = Math.max(hi - lo, hi * .2), y0 = lo - (span - (hi - lo)) / 2 - span * .12, y1 = hi + (span - (hi - lo)) / 2 + span * .12;
    const LL = 8, RR = W - 8, X = x => LL + (x - t0) / Math.max(t1 - t0, 1) * (RR - LL), Y = y => bot - (y - y0) / (y1 - y0) * (bot - top);
    const P = pts.map(p => [X(p[0]), Y(p[1])]), d = curva(P), last = P[P.length - 1];
    const diff = pts[pts.length - 1][1] - pts[0][1];
    const gg = t && Number.isFinite(t.giorni_in_vendita) ? t.giorni_in_vendita : Math.round((t1 - t0) / 864e5);
    const griglia = [hi, lo].filter((v, i, a) => a.indexOf(v) === i).map(v => `<line class="grid" x1="${LL}" x2="${RR}" y1="${R1(Y(v))}" y2="${R1(Y(v))}"/><text x="${LL}" y="${R1(Y(v)) + (v === lo && lo !== hi ? 15 : -7)}" class="ax">${eur(v)}</text>`).join("");
    return `<section class="viz-card" data-viz="storico-${c.id}">${vizTesta(ICON.spark, "Prezzo annuncio", `<b>${eur(c.prezzo)}</b>`)}
      <svg class="viz-line" viewBox="0 0 ${W} ${H}" role="img" aria-label="Prezzo dell'annuncio da ${eur(pts[0][1])} a ${eur(c.prezzo)} in ${gg} giorni">
        <defs><linearGradient id="gl${c.id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" class="gs1"/><stop offset="1" class="gs2"/></linearGradient></defs>
        ${griglia}
        <path class="area" d="${d} L${R1(last[0])},${bot} L${R1(P[0][0])},${bot} Z" fill="url(#gl${c.id})"/>
        <path class="line" d="${d}" pathLength="1"/>
        ${P.slice(1, -1).map(p => `<circle class="pt" cx="${R1(p[0])}" cy="${R1(p[1])}" r="3"/>`).join("")}
        <circle class="pt" cx="${R1(P[0][0])}" cy="${R1(P[0][1])}" r="3.5"/>
        ${pts[0][1] !== hi && pts[0][1] !== lo ? `<text x="${R1(P[0][0])}" y="${R1(P[0][1]) - 9}" class="ax">${eur(pts[0][1])}</text>` : ""}
        <circle class="end" cx="${R1(last[0])}" cy="${R1(last[1])}" r="5"/>
        <text x="${LL}" y="${H - 4}" class="ax">${dataBreve(t0)}</text><text x="${RR}" y="${H - 4}" class="ax" text-anchor="end">oggi</text>
      </svg>
      <p class="viz-foot">${diff < 0 ? `Sceso di ${eur(-diff)}: in vendita da ${gg} giorni` : diff > 0 ? `Salito di ${eur(diff)}: in vendita da ${gg} giorni` : `Fermo a questo prezzo: in vendita da ${gg} giorni`}</p></section>`;
  }
  const casi = ((t && t.mercato && t.mercato.casi) || []).filter(x => x && x.prezzo);
  if (casi.length >= 2 && c.prezzo) {
    const v = casi.map(x => x.prezzo).concat([c.prezzo]), lo = Math.min(...v), hi = Math.max(...v), pad = Math.max((hi - lo) * .2, hi * .03);
    const Y = y => bot - (y - (lo - pad)) / ((hi + pad) - (lo - pad)) * (bot - top), step = (Rr - L - 40) / Math.max(casi.length - 1, 1);
    const ord = casi.slice().sort((a, b) => String(a.quando || "").localeCompare(String(b.quando || "")));
    return `<section class="viz-card" data-viz="vendute-${c.id}">${vizTesta(ICON.spark, "Rispetto alle vendute", `<b>${eur(c.prezzo)}</b>`)}
      <svg class="viz-line viz-dots" viewBox="0 0 ${W} ${H}" role="img" aria-label="Prezzo chiesto ${eur(c.prezzo)}; auto uguali vendute a ${ord.map(x => eur(x.prezzo)).join(", ")}">
        <line class="ref" x1="${L}" x2="${Rr}" y1="${R1(Y(c.prezzo))}" y2="${R1(Y(c.prezzo))}"/>
        <text x="${Rr}" y="${R1(Y(c.prezzo)) - 7}" class="ax" text-anchor="end">chiesta ${eur(c.prezzo)}</text>
        ${ord.map((x, i) => `<circle class="pt-good" cx="${R1(L + 20 + i * step)}" cy="${R1(Y(x.prezzo))}" r="6"/><text x="${R1(L + 20 + i * step)}" y="${R1(Y(x.prezzo)) - 11}" class="ax" text-anchor="middle">${eur(x.prezzo)}</text>`).join("")}
      </svg>
      <p class="viz-foot">Auto uguali vendute di recente: i punti sono i loro ultimi prezzi.</p></section>`;
  }
  return "";
}
/* ---------- movimento: discreto, una volta sola, spento con "riduci movimento" ---------- */
const FX = {sheet: null, tab: null, seen: new Set(), counted: new Set(), drawn: new Set(), io: null};
const calmo = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
function fx(){
  // capsula della barra in fondo: scorre dalla voce di prima a quella attiva
  const nav = document.querySelector(".tabs"), ind = nav && nav.querySelector(".tab-ind"), on = nav && nav.querySelector('[aria-current="page"]');
  if (ind) {
    if (!on) { ind.style.opacity = "0"; }
    else {
      const nr = nav.getBoundingClientRect(), r = on.getBoundingClientRect(), to = {x: r.left - nr.left, w: r.width};
      if (FX.tab && !calmo()) { ind.style.transition = "none"; ind.style.transform = `translateX(${FX.tab.x}px)`; ind.style.width = FX.tab.w + "px"; ind.getBoundingClientRect(); ind.style.transition = ""; }
      ind.style.transform = `translateX(${to.x}px)`; ind.style.width = to.w + "px"; FX.tab = to;
    }
  }
  // card che salgono piano quando entrano nello schermo (una volta per auto)
  if (FX.io) { FX.io.disconnect(); FX.io = null; }
  if (!calmo() && "IntersectionObserver" in window) {
    FX.io = new IntersectionObserver(es => { let k = 0; es.forEach(e => { if (!e.isIntersecting) return; const el = e.target, d = Math.min(k++, 6) * 40;
      el.style.transitionDelay = d + "ms"; el.classList.remove("pre"); FX.seen.add(el.dataset.v); FX.io.unobserve(el); setTimeout(() => { el.style.transitionDelay = ""; }, d + 400); }); }, {rootMargin: "0px 0px -4% 0px"});
    document.querySelectorAll(".card[data-v]").forEach(el => { if (FX.seen.has(el.dataset.v)) return; el.classList.add("pre"); FX.io.observe(el); });
  }
  // il numero grande della scheda conta fino al valore (una volta per auto)
  const big = S.route === "auto" && document.querySelector(".ap-num");
  if (big && !FX.counted.has(S.sel)) {
    FX.counted.add(S.sel);
    const t = big.firstChild, m = t && t.nodeType === 3 && t.nodeValue.match(/^([+\u2212-]?)([\d.]+)$/);
    if (m && !calmo()) { const to = Number(m[2].replace(/\./g, "")), t0 = performance.now(), dur = 720;
      const step = now => { const p = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - p, 3); t.nodeValue = m[1] + num(to * e); if (p < 1) requestAnimationFrame(step); };
      t.nodeValue = m[1] + "0"; requestAnimationFrame(step); }
  }
  // grafici: si disegnano una volta per grafico
  document.querySelectorAll("[data-viz]").forEach(el => { const k = el.dataset.viz; if (FX.drawn.has(k)) return; FX.drawn.add(k); if (!calmo()) el.classList.add("anim"); });
  document.querySelectorAll(".photo img,.slide img").forEach(im => { if (im.complete && im.naturalWidth) im.classList.add("ok"); });
  const sl = S.route === "auto" && document.getElementById("slides");
  if (sl && sl.children.length > 1 && !calmo() && !store.get("galHint", false)) { store.set("galHint", true); sl.classList.add("hint"); }
  barraMini();
  parallasse();
}
function barraMini(){ document.body.classList.toggle("scrolled", isList(S.route) && window.scrollY > 150 && !S.sheet); }
function parallasse(){
  const g = S.route === "auto" && document.querySelector(".gallery .slides");
  if (!g) return;
  if (calmo()) { g.style.transform = ""; return; }
  const y = window.scrollY;
  g.style.transform = y >= 0 ? `translate3d(0,${Math.min(y, 420) * 0.3}px,0)` : `scale(${1 + Math.min(-y, 160) / 420})`;
}
let fxRaf = 0, fxY = 0;
window.addEventListener("scroll", barraMini, {passive: true});
// trascina giù in cima all'elenco per aggiornare (usa lo stesso aggiornamento del tasto)
(() => {
  let y0 = null, dy = 0; const ptr = document.createElement("div"); ptr.className = "ptr"; ptr.setAttribute("aria-hidden", "true"); ptr.innerHTML = ICON.refresh; document.body.appendChild(ptr);
  const pronto = () => isList(S.route) && !S.sheet && window.scrollY <= 0 && !S.loading;
  window.addEventListener("touchstart", e => { y0 = pronto() ? e.touches[0].clientY : null; dy = 0; }, {passive: true});
  window.addEventListener("touchmove", e => { if (y0 == null) return; dy = Math.max(0, e.touches[0].clientY - y0); const k = Math.min(dy / 80, 1);
    ptr.style.opacity = String(k); ptr.style.transform = `translate(-50%,${Math.min(dy * .5, 56)}px) rotate(${dy * 3}deg)`; ptr.classList.toggle("pronto", dy > 80); }, {passive: true});
  window.addEventListener("touchend", () => { if (y0 == null) return; const go = dy > 80; y0 = null; dy = 0;
    if (go) { ptr.classList.add("gira"); loadCars(true); const t = setInterval(() => { if (!S.loading) { clearInterval(t); ptr.classList.remove("gira", "pronto"); ptr.style.opacity = "0"; ptr.style.transform = ""; } }, 200); }
    else { ptr.style.opacity = "0"; ptr.style.transform = ""; ptr.classList.remove("pronto"); } }, {passive: true});
})();
// il tasto "Chiedi" si fa da parte quando si scorre in giù e torna quando si risale
window.addEventListener("scroll", () => { const y = window.scrollY, f = document.querySelector(".cm-fab"); if (f && Math.abs(y - fxY) > 6) { f.classList.toggle("away", y > fxY && y > 80); fxY = y; } }, {passive: true});
window.addEventListener("scroll", () => { if (fxRaf || S.route !== "auto") return; fxRaf = requestAnimationFrame(() => { fxRaf = 0; parallasse(); }); }, {passive: true});
window.addEventListener("resize", () => { FX.tab = null; const nav = document.querySelector(".tabs"); if (nav) fx(); }, {passive: true});
/* foto che non si caricano: resta il disegno dell'auto (niente codice nell'HTML: CSP) */
document.addEventListener("load", e => { const t = e.target; if (t && t.tagName === "IMG") t.classList.add("ok"); }, true);
document.addEventListener("error", e => { const t = e.target; if (t && t.tagName === "IMG") t.classList.add("ko"); }, true);

/* ---------- azioni ---------- */
function setBand(id){
  const b = BANDS.find(b => b.id === id);
  if (bandId() === id && id !== "tutti") { S.min = ""; S.max = ""; return; }
  S.min = b.min == null ? "" : String(b.min); S.max = b.max == null ? "" : String(b.max);
}
function addPezzo(p){ p = (p || "").trim(); if (p && !R.pezzi.some(x => x.toLowerCase() === p.toLowerCase()) && R.pezzi.length < 8) R.pezzi.push(p); R.pezzo = ""; R.err = ""; }
function selectText(el){ if (!el) return; const r = document.createRange(); r.selectNodeContents(el); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }
function shrinkPhoto(file){
  // foto ridotte sul telefono (lato lungo 1280 px): invio veloce anche con poco segnale
  return new Promise(resolve => {
    const url = URL.createObjectURL(file), im = new Image();
    im.onload = () => {
      const k = Math.min(1, 1280 / Math.max(im.width, im.height));
      const cv = document.createElement("canvas"); cv.width = Math.round(im.width * k); cv.height = Math.round(im.height * k);
      cv.getContext("2d").drawImage(im, 0, 0, cv.width, cv.height);
      URL.revokeObjectURL(url); resolve(cv.toDataURL("image/jpeg", 0.8));
    };
    im.onerror = () => { URL.revokeObjectURL(url); resolve(null); };
    im.src = url;
  });
}
function viewPaywall(){
  const ab = (S.metodi && S.metodi.abbonamento) || {};
  const prova = ab.prova_giorni ? `<span class="meta">I primi ${ab.prova_giorni} giorni sono gratis: puoi disdire quando vuoi.</span>` : `<span class="meta">Puoi disdire quando vuoi dal tuo profilo.</span>`;
  return header("Abbonamento", "", `<button class="pw-x" data-act="tab" data-v="profilo" aria-label="Chiudi">${ICON.x}</button>`).replace('class="top"', 'class="top top-plain pw-top"') + `</header><main class="list pw-main"><div class="empty paywall">
    <strong style="font:800 24px var(--disp)">Le auto sotto prezzo, ogni giorno</strong>
    <ul class="checks" style="text-align:left;margin:4px 0 6px">
      <li>Auto di privati sotto il prezzo di mercato entro 100 km da Milano</li>
      <li>Guadagno già calcolato, con i pezzi da cambiare</li>
      <li>Controllo foto e prezzi realistici, aggiornati più volte al giorno</li></ul>
    ${ab.attivo && (ab.piani || []).length ? `<div class="piani">${ab.piani.map(p => `<div class="piano${p.id === "pro" ? " piano-pro" : ""}">
        <div class="piano-top"><b>${esc(p.nome)}</b>${p.id === "pro" ? `<span class="piano-tag">Con appuntamenti</span>` : ""}</div>
        ${ab.sconto_primo_mese ? `<div class="piano-prezzo"><s>${p.eur} €</s> <b>${p.primo_mese} €</b> <span>il primo mese</span></div>
          <span class="meta" style="font-size:13px">poi ${p.eur} € al mese · −${ab.sconto_primo_mese}% sul primo mese</span>`
          : `<div class="piano-prezzo"><b>${p.eur} €</b> <span>al mese</span></div>`}
        <ul class="checks" style="text-align:left;margin:6px 0">${(p.cosa || []).map(x => `<li>${esc(x)}</li>`).join("")}</ul>
        <button class="l-btn ${p.id === "pro" ? "l-btn-blue" : "l-btn-ghost"}" data-act="abbonati" data-v="${p.id}" style="width:100%" ${S.payBusy ? "disabled" : ""}>${S.payBusy === p.id ? "Apro il pagamento…" : "Scegli " + esc(p.nome)}</button>
      </div>`).join("")}</div>${prova}
      <span class="meta" style="font-size:13px">Il pagamento è gestito da Stripe: Scovo non vede né salva i dati della tua carta.</span>`
    : ab.attivo ? `<button class="l-btn l-btn-blue" data-act="abbonati" style="width:100%" ${S.payBusy ? "disabled" : ""}>${S.payBusy ? "Apro il pagamento…" : "Abbonati con carta"}</button>${prova}`
      : `<span class="meta">I pagamenti online stanno per arrivare. Per attivare l'account scrivici dalla pagina di contatto.</span>`}
    <button class="link" data-act="logout">Esci</button></div></main>`;
}
async function abbonati(piano){
  if (S.payBusy || (S.pagaStato && S.pagaStato.fase === "verifica")) return;
  S.payBusy = piano || true; render({keep:true});
  try {
    const d = await api("/api/abbonamento/checkout", {method: "POST", body: {piano: piano || "base"}});
    if (d.in_conferma) {
      // 12/11: primo pagamento ancora da confermare: niente secondo checkout; se c'è, si va alla fattura su Stripe
      S.payBusy = false;
      if (d.url) { toast("Completa il pagamento su Stripe"); location.href = d.url; return; }
      S.pagaStato = {fase: "conferma", piano, msg: "Il tuo pagamento è in conferma: controlla tra qualche minuto. Non pagare di nuovo."};
      render({top:true}); return;
    }
    if (d.portale) toast("Hai già un abbonamento: ti porto alla gestione su Stripe");
    location.href = d.url;
  } catch (e) {
    // 12/11: messaggio chiaro che resta sulla pagina (prima: pagina vuota e un avviso che spariva)
    S.payBusy = false;
    S.pagaStato = e.status === 409 ? {fase: "info", msg: e.message || "Hai già un abbonamento attivo."}
      : e.status === 503 ? {fase: "errore", piano, msg: "I pagamenti online non sono ancora attivi. Scrivici dalla pagina di contatto e attiviamo l'account."}
      : {fase: "errore", piano, msg: "Non siamo riusciti ad aprire la pagina di pagamento (" + (e.message || "errore") + "). Non ti è stato addebitato nulla: riprova tra poco."};
    render({top:true});
  }
}

/* ---------- 12/11: pagamento: verifica al ritorno da Stripe, link #/paga, errori chiari ---------- */
const ABB_IN_CORSO = ["active", "trialing", "past_due"];      // "incomplete": ci pensa il server (pagamento in conferma)
function pagaDopoLeggi(){
  const v = store.get("paga_dopo", null); store.del("paga_dopo");
  return v && typeof v === "object" && v.piano && Date.now() - (v.t || 0) < 3600 * 1000 ? v.piano : null;
}
async function pagaSeServe(piano){
  // mai il pagamento a chi è già abbonato (prima finiva sul portale Stripe a ogni accesso)
  let u = null; try { u = await api("/api/me"); } catch (e) {}
  if (u && (!u.richiede_abbonamento || ABB_IN_CORSO.includes(u.abbonamento_stato))) { toast("Hai già un abbonamento attivo"); return; }
  abbonati(piano);
}
async function verificaPagamento(sid){
  S.pagaSid = sid || ""; S.pagaStato = {fase: "verifica"}; S.paywall = false; render({top:true});
  const fine = Date.now() + 60000; let r = null;
  while (Date.now() < fine && S.token) {
    try { r = await api("/api/abbonamento/verifica", {method: "POST", body: {session_id: S.pagaSid}}); if (r && r.accesso) break; }
    catch (e) { if (e.status === 404 || e.status === 503) break; }
    await new Promise(ok => setTimeout(ok, 3000));
  }
  if (r && r.accesso) {
    S.pagaStato = null; S.paywall = false; toast("Abbonamento attivo: benvenuto in Scovo!");
    api("/api/me").then(u => { S.user = Object.assign({}, S.user, {permessi: u.permessi, ha_pagamento: u.ha_pagamento}); store.set("user", S.user); }).catch(() => {});
    render({top:true}); loadCars(true); return;
  }
  S.pagaStato = {fase: "attesa", msg: "Stripe non ci ha ancora confermato il pagamento. Non pagare di nuovo: controlla tra qualche minuto. Se non si sblocca, scrivici e lo attiviamo noi."};
  render({top:true});
}
function viewPagamento(){
  const p = S.pagaStato;
  const tit = p.fase === "verifica" ? "Sto confermando il pagamento…" : (p.fase === "attesa" || p.fase === "conferma") ? "Pagamento in conferma" : p.fase === "info" ? "Abbonamento" : "Pagamento non aperto";
  const msg = p.fase === "verifica" ? "Un attimo: aspettiamo la conferma di Stripe. Non chiudere e non pagare di nuovo." : p.msg;
  const tasti = p.fase === "verifica" ? "" : (p.fase === "attesa" ? `<button class="l-btn l-btn-blue" data-act="pagaverifica" style="width:100%">Controlla di nuovo</button>`
    : p.fase === "errore" ? `<button class="l-btn l-btn-blue" data-act="pagariprova" data-v="${esc(p.piano || "base")}" style="width:100%">Riprova</button>`
    : p.fase === "conferma" ? `<button class="l-btn l-btn-blue" data-act="pagariprova" data-v="${esc(p.piano || "base")}" style="width:100%">Controlla di nuovo</button>` : "")
    + `<button class="link" data-act="pagachiudi">Torna alle auto</button>`;
  return header("Abbonamento", "", "").replace('class="top"', 'class="top top-plain pw-top"') + `</header><main class="list pw-main"><div class="empty paywall" role="status">
    <strong style="font:800 22px var(--disp)">${esc(tit)}</strong><span class="meta">${esc(msg)}</span>${tasti}</div></main>`;
}
async function portaleAbbonamento(){
  try { const d = await api("/api/abbonamento/portale", {method: "POST", body: {}}); location.href = d.url; }
  catch (e) { toast(e.message); }
}
function viewGuestLock(){
  const t = ({vendi:"Vendi", ricambi:"Ricambi", profilo:"Profilo", "supercar-lombardia":"Sportive e supercar"})[S.route];
  return svcHead(t, "Serve un account") + `<main class="list"><div class="empty">
    <strong style="font:700 21px var(--disp)">${S.route === "supercar-lombardia" ? "Entra per vedere sportive e supercar" : "Entra per usare " + (t === "Profilo" ? "il tuo profilo" : t)}</strong>
    <span class="meta">${t === "Vendi" ? "Dalla targa: auto esatta, prezzo giusto e annuncio pronto." : t === "Ricambi" ? "Dalla targa: i pezzi compatibili al prezzo più basso." : S.route === "supercar-lombardia" ? "Tutte le sportive e supercar in vendita in Lombardia, a prezzo d'annuncio." : "Il tuo account, le auto che hai contattato e le impostazioni."}</span>
    <a class="l-btn l-btn-blue" href="#/entra" style="width:100%">Entra</a><a class="l-link" href="#/prova">Non hai un account? Chiedi di provare Scovo</a></div></main>`;
}
async function talk(){
  // solo per gli annunci con il numero: chiama senza lasciare la pagina
  if (!S.token && !guest()) { toast("Entra per contattare il venditore"); go("entra"); return; }
  const d = S.detail[S.sel]; if (!d || d.err) return;
  try {
    const r = await api("/api/affari/" + S.sel + "/contatto", {method: "POST"});
    segnaAperta();
    if (r.tel) location.href = "tel:" + r.tel;
    else if (MOBILE) location.href = r.url;
    else window.open(r.url, "_blank", "noopener");
  } catch (e) { toast(e.message); }
  render({keep:true});
}
// Sul telefono l'annuncio si apre nella stessa scheda: Subito, AutoScout24 e Facebook aprono la loro app e
// una scheda nuova resterebbe vuota (about:blank). Tornando indietro Scovo riapre la stessa auto.
const MOBILE = /iPhone|iPad|iPod|Android/i.test(navigator.userAgent || "") || (navigator.maxTouchPoints > 1 && /Mac/.test(navigator.platform || ""));
function sheetVenduta(){
  return `
  <div class="sheet-wrap" data-act="close-bg"><div class="sheet" role="dialog" aria-modal="true" aria-labelledby="vh">
    <div class="sheet-head"><h2 id="vh">Rivenduta</h2><button class="link" data-act="close">Chiudi</button></div>
    <div class="sheet-body">
      <label class="field">A quanto l'hai rivenduta?<input id="sold" type="number" inputmode="numeric" min="100" placeholder="es. 6500"></label>
      <span class="hint">Il prezzo di rivendita vero ci serve a controllare le stime. Non lo vede nessun altro.</span>
    </div>
    <div class="sheet-foot"><button class="btn btn-dark" style="width:100%" data-act="venduta-ok">Salva</button></div>
  </div></div>`;
}
function segnaAperta(){
  const car = (S.cars || []).find(c => c.id === S.sel); if (car) car.aperta = true;
  if (S.detail[S.sel]) S.detail[S.sel].aperta = true;
}
async function sendEsito(status, extra){
  const id = S.sel;
  try {
    await api("/api/affari/" + id + "/esito", {method: "POST", body: Object.assign({status}, extra || {})});
    S.esito = S.esito || {}; S.esito[id] = status;
    toast(status === "scartata" ? "Ok, non te la mostriamo più come nuova" : "Salvato, grazie");
  } catch (e) { toast(e.message); }
  render({keep:true});
}
async function vendiGo(){
  const t = plateFix(V.targa);
  if (!plateOk(t)) { V.err = "Scrivi la targa giusta, come AB123CD."; return render(); }
  if (!V.km) { V.err = "Scrivi i chilometri."; return render(); }
  V.targa = t; V.err = ""; V.stato = "loading"; render({top:true});
  try {
    V.res = await api("/api/servizi/vendi", {method: "POST", body: {targa: t, km: Number(V.km), note: V.note, cambio: V.cambio || null, foto: V.foto}});
    V.stato = "result";
  } catch (e) { V.stato = "form"; V.err = e.message; }
  if (S.route === "vendi") render({top:true});
}
async function ricambiGo(){
  const t = plateFix(R.targa);
  if (R.pezzo.trim()) addPezzo(R.pezzo);
  if (!plateOk(t)) { R.err = "Scrivi la targa giusta, come AB123CD."; return render(); }
  if (!R.pezzi.length) { R.err = "Aggiungi almeno un pezzo."; return render(); }
  R.targa = t; R.err = ""; R.stato = "loading"; R.aperti = {}; render({top:true});
  try { R.res = await api("/api/servizi/ricambi", {method: "POST", body: {targa: t, pezzi: R.pezzi}}); R.stato = "result"; }
  catch (e) { R.stato = "form"; R.err = e.message; }
  if (S.route === "ricambi") render({top:true});
}
async function pwdGo(){
  const o = document.getElementById("p-old").value, n = document.getElementById("p-new").value;
  if (n.length < 8) { P.err = "La nuova password deve avere almeno 8 caratteri."; P.ok = false; return render(); }
  P.busy = true; P.err = ""; render();
  try { await api("/api/me/password", {method: "PUT", body: {vecchia: o, nuova: n}}); P.ok = true; P.open = true; }
  catch (e) { P.err = e.message; P.ok = false; }
  P.busy = false; render();
}

$app.addEventListener("submit", onSubmit);
$app.addEventListener("click", e => {
  const t = e.target.closest("[data-act]"); if (!t) return;
  const act = t.dataset.act, v = t.dataset.v;
  if (act === "close-bg" && e.target !== t) return;
  switch (act) {
    case "tab": if (v === "incentivi") { location.href = "/incentivi/"; return; } if (v === "stock") { location.href = "/gestionale"; return; } if (v === S.route) { window.scrollTo({top: 0, behavior: "smooth"}); return; } go(v); return;
    case "open": S.full = null; if (VC.on) vcEnd(); S.fromList = true; S.fromInc = S.route === "affari" ? null : S.route; go("auto/" + v); return;
    case "back": S.full = null; if (S.fromList && S.route === "auto") { S.fromList = false; history.back(); } else go(S.fromInc || "affari", true); return;
    case "reload": loadCars(true); return;
    case "scl-reload": loadScl(true); return;
    case "scl-piu": S.sclN = (S.sclN || SCL_PASSO) + SCL_PASSO; break;
    case "scl-gruppo": S.sclF.gruppo = S.sclF.gruppo === v ? "" : v; S.sclN = SCL_PASSO; break;
    case "scl-vend": S.sclF.vend = S.sclF.vend === v ? "" : v; S.sclN = SCL_PASSO; break;
    case "scl-sotto": S.sclF.sotto = !S.sclF.sotto; S.sclN = SCL_PASSO; break;
    case "scl-cong": S.sclF.cong = !S.sclF.cong; S.sclN = SCL_PASSO; break;
    case "scl-reset": S.sclF = Object.assign(SCL_F0(), {ord: S.sclF.ord}); S.sclN = SCL_PASSO; break;
    case "foto-full": S.full = Number(v) || 0; document.body.style.overflow = "hidden"; break;
    case "foto-chiudi": S.full = null; break;
    case "foto-vai": { const lb = document.getElementById("lbs"), k = lb && lb.children[Number(v)]; if (k) lb.scrollTo({left: k.offsetLeft - (lb.clientWidth - k.clientWidth) / 2, behavior: calmo() ? "auto" : "smooth"}); return; }
    case "talk": talk(); return;
    case "talk-link":  // link vero in una nuova scheda: Scovo resta qui com'era
      if (!S.token && !guest()) { e.preventDefault(); toast("Entra per contattare il venditore"); go("entra"); return; }
      syncCookie(); segnaAperta(); setTimeout(() => render({keep:true}), 300); return;
    case "desc": S.descOpen = true; break;
    case "copy-msg": { const d = S.detail[S.sel]; const m = d && d.trattativa && d.trattativa.messaggio;
      if (m) { try { navigator.clipboard.writeText(m).then(() => toast("Messaggio copiato"), () => toast("Copia non riuscita")); } catch (_) { toast("Copia non riuscita"); } }
      return; }
    case "brand": S.brands = S.brands.includes(v) ? S.brands.filter(x => x !== v) : S.brands.concat([v]); saveFilters(); break;
    case "band": setBand(v); saveFilters(); break;
    case "filters": S.sheet = "filters"; break;
    case "rs-apri": rsApri(); return;
    case "rs-edit-x": RS.edit = null; break;
    case "rs-freq": rsLeggiForm(); RS.form.frequenza = v; break;
    case "rs-cambio": rsLeggiForm(); RS.form.cambio = v; clearTimeout(rsPrevT); rsPrevT = setTimeout(rsAnteprima, 50); break;
    case "rs-salva-go": rsSalva(); return;
    case "rs-consenso": { const el = document.getElementById("rs-email"); if (el) RS.em.email = el.value; RS.em.consenso = !RS.em.consenso; RS.em.err = ""; break; }
    case "rs-email-go": rsEmailGo(); return;
    case "rs-riattiva": rsApriEmail("riattiva"); return;
    case "rs-cambia-email": rsApriEmail(null); return;
    case "rs-rimanda": rsRimanda(); return;
    case "rs-toggle": { const r = (RS.list || []).find(x => x.id === Number(v)); if (!r) return;
      if (!r.attiva && rsServeEmail()) { rsApriEmail("riattiva"); return; } rsAzione(r.id, {attiva: !r.attiva}); return; }
    case "rs-freq-l": { const r = (RS.list || []).find(x => x.id === Number(v)); if (r) rsAzione(r.id, {frequenza: r.frequenza === "giorno" ? "subito" : "giorno"}); return; }
    case "rs-mod": rsModifica(Number(v)); return;
    case "rs-del": rsElimina(Number(v)); return;
    case "altro": S.sheet = "altro"; break;
    case "altro-vai": S.sheet = null; if (v === S.route) break; go(v); return;
    case "parts": S.sheet = "parts"; break;
    case "app-open": apApri(); return;
    case "ap-giorno": apNota(); AP.giorno = v; AP.err = ""; break;
    case "ap-ora": apOra(v); return;
    case "ap-togli": { apNota(); const [g, o] = String(v).split("|"); AP.sel = AP.sel.filter(x => !(x.giorno === g && x.ora === o)); break; }
    case "ap-send": apInvia(); return;
    case "az-open": (async () => { if (AP.az === null) await apCarica(); AP.err = ""; AP.dopo = null; S.sheet = "azienda"; render({keep:true}); })(); return;
    case "az-save": azSalva(); return;
    case "cm-tip-x": store.set("cmTipVisto", true); window.NOV_ORA = false; break;
    case "cm-open": store.set("cmTipVisto", true); S.sheet = "cerca"; CM.err = ""; if (CM.sent) { CM.sent = null; CM.intanto = []; } cmCarica(); break;
    case "cm-mic": cmMic(); return;
    case "cm-idea": CM.testo = v; break;
    case "cm-send": cmInvia(); return;
    case "cm-nuova": CM.sent = null; CM.intanto = []; CM.testo = ""; break;
    case "close": case "close-bg": if (S.sheet === "pos" && !posDecisa()) { posMilano(); return; } if (A.rec) { try { A.rec.abort(); } catch (err) {} } if (S.sheet === "bot") stopVoice(); if (S.sheet === "cerca" && CM.rec) cmSpegni(); S.sheet = null; break;
    case "bot": {
      // dal bottone "Chiedi": conversazione a voce, un tocco solo
      if ((t.dataset.voce || t.classList.contains("bb-ask")) && (SR || EARS())) { vcStart(); return; }
      stopVoice(); unlockVoice(); S.sheet = "bot"; render({keep:true}); botScroll();
      setTimeout(() => { const i = document.getElementById("bot-text"); if (i) i.focus(); }, 50);
      return;
    }
    case "vc-orb": vcOrb(); return;
    case "vc-end": vcEnd(); return;
    case "vc-chat": if (VC.abortRec) VC.abortRec(); if (VC.sr) { try { VC.sr.abort(); } catch (err) {} } VC.on = false; vcStopMic(true); stopVoice(); S.sheet = "bot"; render({keep:true}); botScroll(); return;
    case "bot-idea": unlockVoice(); botAsk(v); return;
    case "bot-mic": unlockVoice(); botListen(); return;
    case "bot-voice": A.voice = !A.voice; store.set("voce", A.voice); if (!A.voice) stopVoice(); else unlockVoice(); break;
    case "bot-zitto": stopVoice(); return;
    case "bb-more": if (S.bot) S.bot.open = true; break;
    case "bot-ripeti": unlockVoice(); if (S.bot && S.bot.testo) speak(S.bot.testo, true); return;
    case "bot-catalogo": { const m = A.msgs[Number(v)]; if (m && m.filtri) showCatalog(m.filtri, m.content); return; }
    case "bot-open": S.sheet = null; S.fromList = true; go("auto/" + v); return;
    case "tip": S.tip = false; store.set("tip", false); break;
    case "reset": resetFilters(); stopVoice(); saveFilters(); break;
    case "carb": S.carb = S.carb.includes(v) ? S.carb.filter(x => x !== v) : S.carb.concat([v]); saveFilters(); break;
    case "pos-gps": chiediPosizione(); return;
    case "pos-scegli": POSP.modo = "manuale"; POSP.err = ""; caricaComuni(); break;
    case "pos-man": { const i = document.getElementById("pos-q"); if (i) POSP.q = i.value; posManuale(); return; }
    case "pos-mi": posMilano(); return;
    case "pos-cambia": apriPos("manuale"); break;
    case "raggio-f": S.raggio = Number(v) || 0; saveFilters(); break;
    case "unf": {
      if (v === "marca") { S.brands = []; S.modello = ""; } else if (v === "prezzo") { S.min = ""; S.max = ""; } else if (v === "km") { S.kmMin = ""; S.kmMax = ""; }
      else if (v === "anno") { S.annoMin = ""; S.annoMax = ""; } else if (v === "carb") S.carb = []; else if (v === "raggio") S.raggio = 0; else if (v === "stato") S.stato = "tutte";
      saveFilters(); break;
    }
    case "stato": S.stato = v; saveFilters(); break;
    case "zona": S.zona = S.zona === v ? "tutte" : v; saveFilters(); window.scrollTo(0, 0); break;
    case "zona-f": S.zona = v; saveFilters(); break;
    case "raggio": S.raggio = Number(v); saveFilters(); window.scrollTo(0, 0); break;
    case "posizione": apriPos("manuale"); break;
    case "sconto": S.sconto = Number(v); saveFilters(); break;
    case "sort": S.sort = v; saveFilters(); break;
    case "esito": if (v === "comprata" || v === "venduta") { S.sheet = v; break; } sendEsito(v); return;
    case "venduta-ok": { const p = Number((document.getElementById("sold") || {}).value || 0);
      if (!(p >= 100)) { toast("Scrivi il prezzo a cui l'hai rivenduta"); return; }
      S.sheet = null; sendEsito("venduta", {sold_eur: p}); return; }
    case "comprata-apri": S.sheet = "comprata"; break;
    case "comprata-gest": compraNelGestionale(); return;
    case "comprata-ok": { const p = (document.getElementById("paid") || {}).value; S.sheet = null; sendEsito("comprata", p ? {bought_eur: Number(p)} : {}); return; }
    case "cerca-pezzi": { const d = S.detail[S.sel] || {}; R.pezzi = (d.pezzi || []).map(p => p.pezzo).slice(0, 8); R.stato = "form"; R.err = ""; S.sheet = null; go("ricambi"); return; }
    case "logout": logout(); return;
    case "abbonati": abbonati(v); return;
    case "pagariprova": S.pagaStato = null; abbonati(v); return;
    case "pagaverifica": verificaPagamento(S.pagaSid); return;
    case "pagachiudi": S.pagaStato = null; render({top:true}); loadCars(true); return;
    case "portale": portaleAbbonamento(); return;
    case "install": if (installEvt) { installEvt.prompt(); installEvt = null; } break;
    case "pwd": P.open = !P.open; P.err = ""; P.ok = false; break;
    case "pwd-go": pwdGo(); return;
    case "vendi-go": vendiGo(); return;
    case "vendi-new": V.stato = "form"; V.targa = ""; V.km = ""; V.note = ""; V.cambio = ""; V.foto = []; V.res = null; render({top:true}); return;
    case "cambio": V.cambio = V.cambio === v ? "" : v; break;
    case "foto-x": V.foto.splice(Number(v), 1); break;
    case "copy": {
      const el = document.getElementById("ct-" + v), txt = el ? el.textContent : "";
      const done = () => { t.textContent = "Copiato"; setTimeout(() => { t.textContent = "Copia"; }, 1500); };
      try { navigator.clipboard.writeText(txt).then(done, () => selectText(el)); } catch (err) { selectText(el); }
      return;
    }
    case "pezzo-add": addPezzo(R.pezzo); break;
    case "pezzo-quick": addPezzo(v); break;
    case "pezzo-x": R.pezzi.splice(Number(v), 1); break;
    case "ricambi-go": ricambiGo(); return;
    case "altre": R.aperti[v] = !R.aperti[v]; break;
    case "ricambi-new": R.stato = "form"; R.pezzi = []; R.pezzo = ""; R.res = null; render({top:true}); return;
    default: return;
  }
  const sb = document.querySelector(".sheet-body"), sy = sb ? sb.scrollTop : 0;
  render({keep: !["filters","reset"].includes(act) || !!S.sheet});
  const sb2 = document.querySelector(".sheet-body"); if (sb2) sb2.scrollTop = sy;
});
$app.addEventListener("change", e => {
  const id = e.target.id, v = e.target.value;
  const map = {"f-pmin": "min", "f-pmax": "max", "f-kmin": "kmMin", "f-kmax": "kmMax", "f-amin": "annoMin", "f-amax": "annoMax"};
  if (id === "f-marca") { S.brands = v ? [v] : []; S.modello = ""; }
  else if (id === "f-modello") S.modello = v;
  else if (id === "f-raggio" || id === "q-raggio") S.raggio = v ? Number(v) : 0;
  else if (id === "f-sort") S.sort = v;
  else if (id === "q-pmax") S.max = v;
  else if (id === "q-kmax") S.kmMax = v;
  else if (id === "q-carb") { if (v === "__multi") return; S.carb = v ? [v] : []; }
  else if (map[id]) S[map[id]] = v;
  else return;
  saveFilters();
  const sb = document.querySelector(".sheet-body"), sy = sb ? sb.scrollTop : 0;
  render({keep: true});
  const sb2 = document.querySelector(".sheet-body"); if (sb2) sb2.scrollTop = sy;
});
/* 28/11: foglio "Salva ricerca": guadagno minimo e versione cambiano il conteggio delle auto di adesso */
$app.addEventListener("change", e => {
  if (e.target.id !== "rs-guad" || !RS.form) return;
  rsLeggiForm(); rsAnteprima();
});
$app.addEventListener("input", e => {
  if (!RS.form || (e.target.id !== "rs-versione" && e.target.id !== "rs-nome")) return;
  rsLeggiForm();
  if (e.target.id === "rs-versione") { clearTimeout(rsPrevT); rsPrevT = setTimeout(rsAnteprima, 500); }
});
$app.addEventListener("change", e => {
  const k = {"scl-marca": "marca", "scl-pmin": "pmin", "scl-pmax": "pmax", "scl-ord": "ord"}[e.target.id];
  if (!k) return;
  S.sclF[k] = e.target.value; S.sclN = SCL_PASSO;
  render({keep: true});
});
$app.addEventListener("change", async e => {
  if (e.target.id !== "v-foto") return;
  const files = [...e.target.files].slice(0, 6 - V.foto.length);
  for (const f of files) { const d = await shrinkPhoto(f); if (d) V.foto.push(d); }
  render();
});
$app.addEventListener("keydown", e => {
  if ((e.key === "Enter" || e.key === " ") && e.target.dataset && e.target.dataset.act === "foto-full") { e.preventDefault(); e.target.click(); return; }
  if (e.key === "Enter" && e.target.id === "pos-q") { e.preventDefault(); POSP.q = e.target.value; posManuale(); return; }
  if (e.key === "Enter" && e.target.id === "r-pezzo") { e.preventDefault(); addPezzo(R.pezzo); render(); }
  if (e.key === "Enter" && (e.target.id === "v-targa" || e.target.id === "v-km" || e.target.id === "v-note")) { e.preventDefault(); e.target.blur(); }
});
$app.addEventListener("input", e => {
  const id = e.target.id, val = e.target.value;
  if (id === "bot-text") { A.text = val; return; }
  if (id === "pos-q") { POSP.q = val; return; }
  if (id === "cm-text") { const prima = CM.testo.trim().length >= 6; CM.testo = val; const b = document.querySelector(".cm-send"); if (b) b.disabled = CM.busy || val.trim().length < 6; if (!prima && val && document.querySelector(".cm-ideas")) document.querySelector(".cm-ideas").remove(); return; }
  if (id === "v-targa") V.targa = val; else if (id === "v-km") { V.km = val.replace(/\D/g, ""); if (val !== V.km) e.target.value = V.km; }
  else if (id === "v-note") V.note = val; else if (id === "r-targa") R.targa = val; else if (id === "r-pezzo") R.pezzo = val;
  else if (id === "fmin" || id === "fmax") {
    const clean = val.replace(/[^\d]/g, "");
    if (id === "fmin") S.min = clean; else S.max = clean;
    saveFilters();
    const n = filtered().length, btn = document.getElementById("show");
    if (btn) btn.textContent = n ? `Mostra ${n} auto` : "Nessuna auto: cambia i filtri";
    const re = document.getElementById("range-err"); if (re) re.hidden = !(S.min !== "" && S.max !== "" && Number(S.min) > Number(S.max));
    document.querySelectorAll('.pill[data-act="band"]').forEach(p => p.setAttribute("aria-pressed", String(p.dataset.v === bandId())));
  }
});
document.addEventListener("keydown", e => { if (e.key === "Escape" && S.full != null) { S.full = null; render({keep:true}); return; } if (e.key === "Escape" && S.sheet) { S.sheet = null; render({keep:true}); } });
window.addEventListener("online", () => { S.offline = false; if (canBrowse() && isList(S.route)) loadCars(true); });
window.addEventListener("offline", () => { S.offline = true; if (isList(S.route)) render({keep:true}); });
document.addEventListener("visibilitychange", () => { if (!document.hidden && canBrowse() && isList(S.route)) loadCars(); });

/* ---------- avvio ---------- */
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => { navigator.serviceWorker.register("/sw.js").catch(() => {}); });
}
S.metodi = {};
api("/api/auth/metodi").then(m => {
  S.metodi = m || {};
  document.querySelectorAll("[data-social]").forEach(a => { a.hidden = !S.metodi[a.dataset.social]; });
  document.querySelectorAll("[data-solo-senza-google]").forEach(a => { a.hidden = !!S.metodi.google; });
  if (!S.token && (S.route === "entra" || S.route === "prova")) render({keep:true});
  if (guest() && S.route === "vetrina") { const h = location.hash.replace(/^#\/?/, ""); go(/^(auto\/\d+|vendi|ricambi|profilo|trattare|incidentate|economiche|supercar|supercar-lombardia|vendute)$/.test(h) ? h : "affari", true); }
}).catch(() => {});
(function demo(){
  const card = document.getElementById("demo"), r = document.getElementById("sconto-demo");
  if (!card || !r) return;
  const p = Number(card.dataset.prezzo), m = Number(card.dataset.mercato), lo = Number(card.dataset.lo), hi = Number(card.dataset.hi);
  const upd = () => {
    const sc = Number(r.value), riv = Math.round(m * (1 - sc / 100)), base = riv - p - 200;
    document.getElementById("sconto-val").textContent = sc + "%";
    card.querySelector("[data-riv]").textContent = eur(riv);
    const g = card.querySelector("[data-gain]");
    g.textContent = base - lo <= 0 ? "Nessun guadagno" : base - hi <= 0 ? "fino a +" + eur(base - lo) : "+" + num(base - hi) + "–" + num(base - lo) + " €";
  };
  r.addEventListener("input", upd); upd();
})();
(function home(){
  // pagina d'ingresso: link interni senza toccare l'indirizzo (l'indirizzo #/… è delle pagine del sito),
  // bordo della barra quando scorri, schede 3D che seguono il puntatore
  document.querySelectorAll('.hm a[href^="#"]:not([href^="#/"])').forEach(a => a.addEventListener("click", e => {
    const t = document.getElementById(a.getAttribute("href").slice(1));
    if (!t) return;
    e.preventDefault();
    t.scrollIntoView({behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"});
  }));
  const nav = document.getElementById("hm-nav"), stage = document.getElementById("hm-stage");
  if (nav) {
    const onScroll = () => nav.classList.toggle("is-scrolled", window.scrollY > 8);
    window.addEventListener("scroll", onScroll, {passive: true}); onScroll();
  }
  // spessore della targa 3D: fette una dietro l'altra
  const plate = document.getElementById("hm-p3");
  if (plate) for (let i = 1; i <= 12; i++) { const d = document.createElement("i"); d.className = "sl"; d.style.setProperty("--i", i); plate.prepend(d); }
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  // profondità che cambia scorrendo: il mazzo ruota, gli strati si separano
  const layers = document.querySelector(".hm-layers");
  let sraf = 0;
  const onDepth = () => {
    cancelAnimationFrame(sraf);
    sraf = requestAnimationFrame(() => {
      const vh = innerHeight;
      if (stage) stage.style.setProperty("--sp", Math.min(1, Math.max(0, scrollY / (vh * .9))).toFixed(3));
      if (layers) { const b = layers.getBoundingClientRect(); layers.style.setProperty("--p", Math.min(1, Math.max(0, (vh - b.top) / (vh * .9))).toFixed(3)); }
    });
  };
  if (stage || layers) { addEventListener("scroll", onDepth, {passive: true}); onDepth(); }
  if (!matchMedia("(hover: hover)").matches) return;
  const tilt = (el, target, kx, ky, onMove) => {
    let raf = 0;
    el.addEventListener("pointermove", e => {
      const b = el.getBoundingClientRect(), x = (e.clientX - b.left) / b.width - .5, y = (e.clientY - b.top) / b.height - .5;
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => { if (onMove) onMove(); target.style.setProperty("--ry", (x * kx).toFixed(2) + "deg"); target.style.setProperty("--rx", (-y * ky).toFixed(2) + "deg"); });
    });
    el.addEventListener("pointerleave", () => { target.style.setProperty("--ry", "0deg"); target.style.setProperty("--rx", "0deg"); });
  };
  if (stage) tilt(stage, stage, 14, 10);
  const pst = document.getElementById("hm-p3-stage");
  if (pst && plate) tilt(pst, pst, 50, 26, () => plate.classList.add("is-live"));
})();
applyRoute();
syncCookie();

if (S.token) api("/api/me").then(u => { S.user = Object.assign({}, S.user, {name: u.name, email: u.email, role: u.role, permessi: u.permessi, ha_pagamento: u.ha_pagamento}); syncCookie();
  S.meOk = true;
  if (!S.pos && (u.pos_fonte || (u.lat != null && u.lon != null))) { S.pos = posCarica({lat: u.lat, lon: u.lon, comune: u.pos_comune, fonte: u.pos_fonte || "gps"}); store.set("pos", S.pos); store.set("posChiesta", true); }
  else if (S.pos && !u.pos_fonte) api("/api/me", {method: "PUT", body: {posizione: S.pos}}).catch(() => {});
  if (!perm("auto") && perm("incentivi")) { location.href = "/incentivi/"; return; }
  render({keep:true}); store.set("user", S.user); if (S.route === "profilo") render({keep:true}); }).catch(() => { S.meOk = true; render({keep:true}); });
