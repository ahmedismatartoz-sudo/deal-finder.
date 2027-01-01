/* Skovo Studio, aspetto nuovo: comodità su PC e telefono. Si carica dopo studio_nuovo.js.
   - Indietro (browser, gesto, freccia accanto al titolo): torna alla sezione di prima con scorrimento e ricerca com'erano; se c'è
     una finestra o un foglio aperto chiude quello;
   - «Nuovo»: un solo tasto con tutto quello che si può creare, da ogni sezione (tasti e finestre già esistenti);
   - menu della riga: «…», tasto destro, tocco lungo; sul telefono anche scorrendo la riga di lato;
   - colonna a sole icone, frecce e Invio sulle righe, foglio delle scorciatoie «?»;
   - ricerca: prima voce già scelta, anche sezioni e azioni; appuntamento con orari pronti, o toccando l'ora in agenda;
   - quello che si scrive nelle finestre resta finché non è salvato.
   Nessuna chiamata nuova al server; quello che arriva dal server passa da esc(). */
(() => {
"use strict";
const St = window.Studio, Nu = window.StudioNuovo, html = document.documentElement;
if (!St || !Nu || !html.classList.contains("nx") || !document.getElementById("st-pannello")) return;
const {api, esc, toast, mem, S} = St, $ = id => document.getElementById(id), L = x => Array.isArray(x) ? x.filter(y => y != null) : [];
const pan = $("st-pannello"), nav = $("st-tabs"), top = document.querySelector(".st-top"), dlg = $("st-dlg"), jar = $("st-jarvis"), testa = document.querySelector(".nx-testa");
const tel = matchMedia("(max-width: 979px)"), fermo = matchMedia("(prefers-reduced-motion: reduce)"), dita = matchMedia("(hover: none)");
const MIE = {copia: "M9 9h10a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V10a1 1 0 0 1 1-1M4 15V5a1 1 0 0 1 1-1h10", colonna: "M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2M9.500 4v16",
  tasti: "M4 6h16a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2M6 10h.01M10 10h.01M14 10h.01M18 10h.01M8 14h8", indietro: "M15 5l-7 7 7 7", inizia: "M8 5l11 7-11 7z"};
const ic = k => MIE[k] ? `<svg class="nx-ic" viewBox="0 0 24 24" aria-hidden="true"><path d="${MIE[k]}"/></svg>` : Nu.ic(k);
const haTab = k => !!nav.querySelector(`[data-tab="${k}"]:not(.sm-via)`);
const nomeTab = k => { const b = nav.querySelector(`[data-tab="${CSS.escape(k)}"]`); return b ? b.textContent.trim() : ""; };
const scrive = el => !!el && el.nodeType === 1 && (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable);
const linkOk = u => /^(https?:\/\/|tel:)/i.test(String(u ?? "").trim());
const chatSu = () => document.body.classList.contains("ch-su");
const premi = attr => { const b = document.createElement("button"); b.type = "button"; b.hidden = true; Object.entries(attr).forEach(([k, v]) => b.setAttribute(k, v)); document.body.append(b); b.click(); setTimeout(() => b.remove(), 0); };

/* ---------- dov'ero: scorrimento e ricerca di ogni sezione ---------- */
const posti = new Map(), posto = t => { if (!posti.has(t)) posti.set(t, {y: 0, campi: {}}); return posti.get(t); };
let qui = pan.dataset.tab || S.tab, tornando = null, giroScorri = 0, cerca_auto = null;
addEventListener("scroll", () => { if (!pan.hasAttribute("aria-busy") && pan.dataset.tab === qui && !tornando) posto(qui).y = scrollY; }, {passive: true});
pan.addEventListener("input", e => { if (e.isTrusted && e.target.type === "search" && e.target.id) posto(qui).campi[e.target.id] = e.target.value; });
["wheel", "touchstart", "keydown"].forEach(t => addEventListener(t, () => { giroScorri++; tornando = null; }, {passive: true, capture: true}));
function rimetti(t, conScorri) {
  const p = posto(t);
  for (const [id, v] of Object.entries(p.campi)) { const c = $(id); if (c && v && !c.value && pan.contains(c)) { c.value = v; c.dispatchEvent(new Event("input", {bubbles: true})); } }
  if (!conScorri || !p.y) return;
  const y = p.y, mio = ++giroScorri; tornando = t;                     /* le sezioni crescono mentre arrivano i dati: si riprova un poco */
  const va = () => { if (mio === giroScorri && S.tab === t) scrollTo({top: y, behavior: "instant"}); };
  va(); [60, 250, 700].forEach(ms => setTimeout(va, ms)); setTimeout(() => { if (mio === giroScorri) tornando = null; }, 760);
}
/* 23/12: le auto che mostra Jarvis partono dall'alto: si dimentica dov'era rimasta la sezione (e le riprove in corso) */
function dallAlto(t) { posti.delete(t); giroScorri++; tornando = null; if (S.tab === t) scrollTo({top: 0, behavior: "instant"}); }
St.dallAlto = dallAlto;
/* sezione già aperta toccata di nuovo: si torna in cima e la ricerca si svuota (come nelle app del telefono) */
addEventListener("click", e => {
  const b = e.target.closest && e.target.closest("#st-tabs [data-tab], #st-fratelli [data-tab]"); if (!b || b.dataset.tab !== S.tab || pan.hasAttribute("aria-busy")) return;
  posti.delete(S.tab); scrollTo({top: 0, behavior: fermo.matches ? "instant" : "smooth"});
}, true);

/* ---------- Indietro: una voce di cronologia per sezione, una per la finestra o il foglio aperto ---------- */
const stato = () => history.state || {};
const scriviSt = (nuova, st) => { try { history[nuova ? "pushState" : "replaceState"](st, ""); } catch (e) {} };
let mioIndietro = false, eraChat = false, tSync = 0, tMio = 0;
try { history.scrollRestoration = "manual"; } catch (e) {}
let voce = S.tab;                                                       /* la sezione dell'ultima voce scritta */
/* 26/12: ricaricando la pagina la voce c'è già: si tiene (prima ripartiva da zero: spariva la freccia e «indietro» usciva da Studio) */
if (!stato().chat && !(stato().nxc && stato().tab)) scriviSt(false, {nxc: 1, tab: S.tab, n: 0});
else if (stato().nxc) { voce = stato().tab; if (stato().su) setTimeout(() => poiSincro(), 0); }   /* ricaricata con una finestra aperta: la sua voce si toglie */
let autoDopo = stato().auto || null;                                    /* ricaricata su una scheda di Occasioni: si riapre quella */
function registra(t, disegnata) {                                                  /* una voce per sezione, scritta appena si sceglie */
  if (!t || t === voce) { if (torna === t) torna = null; return; }
  if (torna && torna !== t) return;                                     /* passaggio di mezzo (la Chat che si chiude) mentre si torna indietro */
  const st = stato();
  if (!disegnata && (mioIndietro || (st.chat && t !== "chat"))) return; /* un «indietro» nostro è in viaggio: si scrive a sezione disegnata */
  if (t !== "chat" && torna !== t && !(st.nxc && st.tab === t && !st.su)) scriviSt(!st.su, {nxc: 1, tab: t, n: (st.n || 0) + 1, da: voce});   /* la Chat ha già la sua voce */
  torna = null; voce = t;
}
let torna = null;
addEventListener("studio:sezione", e => { registra(e.detail); freccia(); });
const aperti = () => [                                                  /* dal più in alto al più in basso */
  dlg && dlg.open && (() => St.chiudi()), document.querySelector(".ch-lb") && (() => document.querySelectorAll(".ch-lb").forEach(x => x.remove())),
  document.querySelector("#ch.storia:not([hidden])") && (() => $("ch").classList.remove("storia")), menu && (() => chiudiMenu()), document.body.classList.contains("st-gio-su") && (() => chiudiPalco()),
  document.body.classList.contains("st-altro-su") && (() => chiudiAltro()), tel.matches && $("pg-esiti") && !$("pg-esiti").hidden && (() => chiudiRicerca()),
  tel.matches && jar && jar.classList.contains("aperto") && (() => St.chiudiFoglio("indietro"))].filter(Boolean);
function sincro() {
  if (S.fuori) return; const st = stato(), su = aperti().length > 0;
  if (su && !st.su) scriviSt(true, {...(st.nxc || st.chat ? st : {nxc: 1, tab: S.tab, n: 0}), su: 1});
  else if (!su && st.su && !mioIndietro) { mioIndietro = true; clearTimeout(tMio); tMio = setTimeout(() => { if (mioIndietro) { mioIndietro = false; poiSincro(); } }, 600); try { history.back(); } catch (e) { mioIndietro = false; } }
}
const poiSincro = () => { clearTimeout(tSync); tSync = setTimeout(sincro, 60); };
addEventListener("studio:sopra", () => poiSincro());                     /* la Chat ha aperto o chiuso la foto grande o l'elenco */
addEventListener("popstate", e => {
  if (mioIndietro) { mioIndietro = false; return; }
  const su = aperti(); if (su.length) { su[0](); poiSincro(); return; }
  if (location.hash === "#chat") return;
  const st = e.state || {}, t = st.tab || "oggi", daChat = eraChat; eraChat = false;
  if (daChat && !chatSu() && S.tab !== "oggi" && S.tab !== "chat") { voce = t; registra(S.tab, true); return freccia(); }    /* dalla Chat si è andati in un'altra sezione: resta quella */
  const SA = window.StudioAuto;      /* 23/12: la scheda di un'auto ha la sua voce: Indietro torna all'elenco, non a Jarvis */
  if (t === S.tab) { if (t === "auto" && SA && SA.daStoria) SA.daStoria(st.auto || null); return freccia(); }
  if (SA && SA.elenco) SA.elenco();
  torna = t; if (!St.vaiA(t)) torna = null; else if (t === "auto" && st.auto && SA) SA.daStoria(st.auto);
});
const indietro = document.createElement("button"); indietro.type = "button"; indietro.className = "nxc-indietro"; indietro.hidden = true; indietro.innerHTML = ic("indietro");
indietro.addEventListener("click", () => history.back()); if (testa) testa.prepend(indietro);
function freccia() { const st = stato(), da = st.n > 0 && voce !== "oggi" && nomeTab(st.da || "oggi"); indietro.hidden = !da; if (da) { indietro.setAttribute("aria-label", "Torna a " + da); indietro.title = "Torna a " + da; } }

/* ---------- dopo ogni disegno della sezione ---------- */
let ultima = null, tastiera = false;
function dopo() {
  const t = pan.dataset.tab; if (!t || pan.querySelector(":scope>.st-wait")) return;
  const nuova = t !== qui; chiudiScorsa(true);
  if (nuova) {
    registra(t, true); qui = t; if (t === "chat") return freccia();
    ultima = null;
  }
  if (t === "auto" && window.StudioAuto) {      /* 23/12: scheda aperta = una voce in più nella cronologia; chiusa in altro modo = la voce torna l'elenco */
    const id = window.StudioAuto.stato.aperta || null, s = stato();
    if (id && s.auto !== id) scriviSt(!s.su, {nxc: 1, tab: "auto", n: (s.n || 0) + 1, da: "auto", auto: id});
    else if (!id && s.auto && autoDopo === s.auto) { autoDopo = null; window.StudioAuto.daStoria(s.auto); }
    else if (!id && s.auto && !s.su) scriviSt(false, {nxc: 1, tab: "auto", n: s.n, da: s.da});
  }
  vesti(); freccia(); scansaPoi(); setTimeout(scansa, 750);   /* e a righe ferme */
  if (cerca_auto) mostraAuto(); else rimetti(t, nuova);
  if (tastiera && ultima && (!document.activeElement || document.activeElement === document.body)) { const r = righe().find(x => chiave(x) === ultima); if (r) scegli(r, true); }
  if (tel.matches && /^(officina|crm|stock)$/.test(t) && !mem.get("nxc.detto")) { mem.set("nxc.detto", 1); setTimeout(() => toast("Tieni premuta una riga per le altre azioni"), 900); }
}
new MutationObserver(dopo).observe(pan, {childList: true, attributes: true, attributeFilter: ["data-tab"]});

/* ---------- menu: uno solo, per «Nuovo» e per le righe (accanto al tasto sul PC, dal basso sul telefono) ---------- */
let menu = null, velo = null, daChi = null;
/* voce = {t: testo, s: sotto, ic, a: {attributi di un tasto già esistente}, href, fai, k: lettera} */
const fatti = new WeakMap();
function voceHtml(v) {
  const dentro = `${ic(v.ic || "altro")}<span><b>${esc(v.t)}</b>${v.s ? `<small>${esc(v.s)}</small>` : ""}</span>${v.k ? `<kbd>${esc(v.k)}</kbd>` : ""}`;
  return v.href ? `<a role="menuitem" tabindex="-1" class="nxc-voce" href="${esc(v.href)}"${/^https/i.test(v.href) ? ' target="_blank" rel="noopener"' : ""}>${dentro}</a>`
    : `<button type="button" role="menuitem" tabindex="-1" class="nxc-voce${v.rosso ? " rosso" : ""}" ${Object.entries(v.a || {}).map(([k, x]) => `${k}="${esc(x)}"`).join(" ")}>${dentro}</button>`;
}
function apriMenu(voci, {titolo, sotto, da, x, y, griglia} = {}) {
  chiudiMenu(true); if (!voci.length) return null;
  daChi = da || document.activeElement;
  velo = document.createElement("div"); velo.className = "nxc-velo"; velo.addEventListener("pointerdown", e => { e.preventDefault(); });
  velo.addEventListener("click", () => chiudiMenu()); velo.addEventListener("contextmenu", e => { e.preventDefault(); chiudiMenu(); });
  menu = document.createElement("div"); menu.className = "nxc-menu" + (griglia ? " griglia" : ""); menu.id = "nxc-menu"; menu.setAttribute("role", "menu"); menu.setAttribute("aria-label", titolo || "Azioni");
  menu.innerHTML = (titolo ? `<header><b>${esc(titolo)}</b>${sotto ? `<small>${esc(sotto)}</small>` : ""}</header>` : "") + `<div class="nxc-voci">${voci.map(voceHtml).join("")}</div>`;
  [...menu.querySelectorAll(".nxc-voce")].forEach((b, i) => fatti.set(b, voci[i]));
  document.body.append(velo, menu); if (daChi && daChi.setAttribute && daChi.id && /^nxc-nuovo/.test(daChi.id)) daChi.setAttribute("aria-expanded", "true");
  if (!tel.matches) {                                                   /* sempre tutto dentro lo schermo */
    const w = menu.offsetWidth, h = menu.offsetHeight, r = da && x == null ? da.getBoundingClientRect() : null;
    const px = r ? (r.left + w > innerWidth - 12 ? r.right - w : r.left) : x, py = r ? (r.bottom + 6 + h > innerHeight - 12 ? r.top - h - 6 : r.bottom + 6) : y;
    menu.style.left = Math.max(12, Math.min(px, innerWidth - w - 12)) + "px"; menu.style.top = Math.max(12, Math.min(py, innerHeight - h - 12)) + "px";
  }
  const p = menu.querySelector(".nxc-voce:not(:disabled)"); if (p) p.focus({preventScroll: true});
  poiSincro(); return menu;
}
function chiudiMenu(zitto) {
  if (!menu) return; menu.remove(); velo.remove(); menu = velo = null;
  document.querySelectorAll('[id^="nxc-nuovo"][aria-expanded="true"]').forEach(b => b.setAttribute("aria-expanded", "false"));
  if (!zitto && daChi && daChi.isConnected && !(dlg && dlg.open)) try { daChi.focus({preventScroll: true}); } catch (e) {}
  daChi = null; poiSincro();
}
/* in cattura: i moduli ricevono lo stesso tocco sui loro attributi; il menu si chiude subito dopo */
addEventListener("click", e => {
  const b = e.target.closest && e.target.closest(".nxc-voce"); if (!b || !menu || !menu.contains(b)) return;
  const v = fatti.get(b); if (b.getAttribute("aria-disabled") === "true") { e.preventDefault(); return e.stopPropagation(); }
  if (v && v.fai) { e.stopPropagation(); chiudiMenu(true); return v.fai(); }
  setTimeout(() => chiudiMenu(true), 0);
}, true);

/* ---------- «Nuovo» ---------- */
const nuove = () => [
  {t: "Auto in officina", s: "Foto al libretto o a mano", ic: "camera", a: {"data-az": "accetta"}, k: "N", p: "scheda accettazione lavoro libretto officina nuova"},
  {t: "Appuntamento", ic: "agenda", a: {"data-az": "nuovo-app"}, k: "A", p: "nuovo fissa agenda prova visita"},
  haTab("crm") && {t: "Cliente in salone", ic: "utente_piu", a: {"data-crm-az": "nuovo"}, k: "C", p: "nuovo contatto trattativa arrivato"},
  haTab("notifiche") && {t: "Promemoria", ic: "orologio", a: {"data-pg-prom": ""}, k: "P", p: "nuovo ricordami avviso"},
  haTab("permuta") && {t: "Valuta permuta", ic: "permuta", a: {"data-pm-nuova": ""}, p: "nuova permute ritiro usato"},
  {t: "Auto da vendere", ic: "stock", href: "/gestionale#aggiungi", p: "nuova stock aggiungi carica auto"},
  {t: "Ricambio", ic: "magazzino", a: {"data-az": "carica"}, p: "nuovo carica magazzino ricambi"},
  haTab("fatture") && {t: "Fattura a mano", ic: "fatture", a: {"data-crm-az": "manuale"}, p: "nuova fatture"},
  haTab("social") && {t: "Post sui social", ic: "social", a: {"data-tab": "social"}, p: "nuovo pubblica instagram facebook"}].filter(Boolean);
const apriNuovo = b => menu ? chiudiMenu() : apriMenu(nuove().map(v => tel.matches ? {...v, s: "", k: ""} : v), {titolo: tel.matches ? "Nuovo" : "", da: b, griglia: tel.matches});
const tastoNuovo = (id, testo) => { const b = document.createElement("button"); b.type = "button"; b.id = id; b.innerHTML = ic("piu") + testo; b.setAttribute("aria-haspopup", "menu"); b.setAttribute("aria-expanded", "false"); b.setAttribute("aria-label", "Nuovo: scheda, appuntamento, cliente e altro");
  b.addEventListener("click", e => { e.stopPropagation(); apriNuovo(b); }); return b; };
const nuovoPc = tastoNuovo("nxc-nuovo", "<b>Nuovo</b>"), nuovoTel = tastoNuovo("nxc-nuovo-tel", "");
top.insertBefore(nuovoPc, top.querySelector(".st-top-r")); document.body.append(nuovoTel);
/* sul telefono si scansa scendendo (non copre le righe che si leggono) e torna appena si risale */
let yUlt = 0; addEventListener("scroll", () => { const y = scrollY; if (Math.abs(y - yUlt) < 10) return; nuovoTel.classList.toggle("giu", y > yUlt && y > 60); yUlt = y; scansaPoi(); }, {passive: true});
/* e a pagina ferma non sta mai sopra un tasto: sale fin dove è libero */
let tScansa = 0; const scansaPoi = () => { clearTimeout(tScansa); tScansa = setTimeout(scansa, 160); };
function scansa() {
  if (!tel.matches) return; nuovoTel.classList.remove("via"); nuovoTel.style.bottom = ""; const r = nuovoTel.getBoundingClientRect(); if (!r.width) return;
  const sotto = parseFloat(getComputedStyle(nuovoTel).bottom), base = innerHeight - sotto, su = base - 56, giu = base + 3, sx = innerWidth - 70;
  /* 26/12: si guarda solo quello che si vede in quella striscia (prima si misuravano tutti i tasti della sezione: con 200 auto più di un secondo
     di blocco) e contano anche scritte e prezzi, non solo i tasti */
  const visti = new Set(), tt = [];
  for (let y = giu; y > su - 160 && y > 0; y -= 13) for (const x of [sx + 3, sx + 28, innerWidth - 18]) for (const e of document.elementsFromPoint(x, y)) { if (e === pan) break; if (pan.contains(e)) visti.add(e); }
  for (const e of visti) {
    if (e.matches("button,a[href],input,select,textarea,label,summary,.sa-dock")) { const b = e.getBoundingClientRect(); if (b.height < 90) tt.push(b); }
    for (const n of e.childNodes) if (n.nodeType === 3 && n.data.trim()) { const z = document.createRange(); z.selectNodeContents(n); tt.push(...z.getClientRects()); }
  }
  const occupa = tt.filter(b => b.width && b.right > sx), libero = d => !occupa.some(b => b.top < giu - d && b.bottom > su - d);
  for (let d = 0; d <= 144; d += 4) if (libero(d)) { if (d) nuovoTel.style.bottom = sotto + d + "px"; return; }
  /* tutto pieno: accanto al titolo, dove è sempre libero; se il titolo non si vede, si fa da parte finché si scorre */
  const h = testa && testa.querySelector("h1"), c = h && h.getBoundingClientRect(), z = document.createRange(); if (h) z.selectNodeContents(h);
  if (c && c.height && c.top > 58 && z.getBoundingClientRect().right < innerWidth - 74) nuovoTel.style.bottom = Math.round(innerHeight - (c.top + c.height / 2) - 26) + "px"; else nuovoTel.classList.add("via");
}

/* ---------- le righe: chi sono e cosa ci si può fare ---------- */
const RIGHE = "[data-lavoro],.nx-auto,[data-crm-cliente],tr[data-crm-fattura],.nx-ev,.nx-app";
const visibile = r => r.offsetParent !== null && !r.hidden;
const righe = () => [...pan.querySelectorAll(RIGHE)].filter(visibile);
const chiave = r => { const d = r.dataset; return d.lavoro ? "l" + d.lavoro : d.pgAuto ? "a" + d.pgAuto : d.crmCliente ? "c" + d.crmCliente : d.crmFattura ? "f" + d.crmFattura : "x" + r.textContent.slice(0, 40); };
const testoDi = (r, s) => { const e = r.querySelector(s); return e ? e.textContent.trim() : ""; };
const dett = new Map();
function dettaglio(tipo, id) {                                          /* telefono e WhatsApp: dalla scheda che si apre già toccando la riga */
  const k = tipo + id, c = dett.get(k); if (c && performance.now() - c.t < 15000) return c.p;
  const p = api(tipo === "l" ? "/api/studio/lavori/" + encodeURIComponent(id) : "/api/studio/crm/clienti/" + encodeURIComponent(id)).then(d => { const x = (d || {}).cliente || {}; return {nome: x.nome || "", telefono: String(x.telefono || "").trim(), whatsapp: (d || {}).whatsapp || "", targa: ((d || {}).veicolo || {}).targa || ""}; });
  dett.set(k, {t: performance.now(), p}); p.catch(() => dett.delete(k)); return p;
}
addEventListener("submit", () => dett.clear(), true);                    /* un cliente appena corretto: mai «Chiama» col numero di prima */
const copia = async t => { try { await navigator.clipboard.writeText(t); toast("Copiato: " + t); } catch (e) { toast(t); } };
const conTel = (tipo, id) => ({t: "Chiama", ic: "telefono", num: () => dettaglio(tipo, id).then(d => d.telefono ? {href: "tel:" + d.telefono.replace(/[^\d+]/g, ""), s: d.telefono} : null)});
const conWa = (tipo, id) => ({t: "WhatsApp", ic: "chat", num: () => dettaglio(tipo, id).then(d => linkOk(d.whatsapp) ? {href: d.whatsapp} : null)});
async function sposta(id, st, nome) {                                   /* stesso cambio di stato del trascinamento in bacheca */
  try { const o = (await api(`/api/studio/lavori/${encodeURIComponent(id)}/stato`, {body: {stato: st}})) || {}; if (o.ok === false) throw new Error(o.motivo || "Non si può fare");
    delete S.dati.officina; await St.rendiTab(); toast(`${nome}: ${st === "consegnato" ? "consegnata" : NOMI[st].toLowerCase()}`, "ok"); }
  catch (e) { toast(e.message, "errore"); }
}
const NOMI = {aperto: "Da iniziare", in_lavorazione: "In lavorazione", attesa_ricambi: "Attesa ricambi", pronto: "Pronta"};
function azioni(r) {
  const d = r.dataset, b = s => r.querySelector(s); let nome = testoDi(r, ".t b") || testoDi(r, "b");
  if (d.lavoro) {
    const l = L((S.dati.officina || {}).lavori).find(x => String(x.id) === d.lavoro) || {}, st = l.stato || [...((b(".n .st-tag") || {}).classList || [])].find(c => c !== "st-tag") || "", targa = l.targa || ""; nome = [l.marca, l.modello].filter(Boolean).join(" ") || nome;
    const tasto = (s, t, i) => b(s) && {t, ic: i, fai: () => b(s).click()};
    return {nome, sotto: [targa, l.cliente].filter(Boolean).join(" · ") || testoDi(r, ".t small"), scorri: l.ha_telefono === false ? [] : [conTel("l", d.lavoro)], voci: [
      {t: "Apri la scheda", ic: "fatture", fai: () => r.click()}, tasto("[data-pg-pronta]", "Segna pronta", "spunta"), tasto("[data-pg-avvisa]", "Avvisa il cliente", "chat"), tasto("[data-pg-fattura]", "Fattura", "euro"),
      l.ha_telefono === false ? null : conTel("l", d.lavoro),
      ...(["aperto", "in_lavorazione", "attesa_ricambi", "pronto"].includes(st) ? ["in_lavorazione", "attesa_ricambi"].filter(x => x !== st).map(x => ({t: x === "in_lavorazione" ? "Metti in lavorazione" : "Metti in attesa ricambi", ic: x === "attesa_ricambi" ? "magazzino" : "officina", fai: () => sposta(d.lavoro, x, nome)})) : []),
      st === "pronto" && {t: "Consegnata", ic: "consegne", fai: () => sposta(d.lavoro, "consegnato", nome)}, targa && {t: "Copia la targa", s: targa, ic: "copia", fai: () => copia(targa)}].filter(Boolean)};
  }
  if (d.pgAuto) {
    const targa = d.pgTarga || "", prova = {t: "Fissa una prova", ic: "agenda", fai: () => appuntamento({titolo: "Prova su strada " + d.pgNome, tipo: "vendita", targa})}, foto = b("[data-stock-foto]");
    return {nome: d.pgNome || nome, sotto: [targa, d.pgPrezzo ? St.eur(d.pgPrezzo) : ""].filter(Boolean).join(" · "), scorri: [prova], voci: [
      r.classList.contains("nx-auto") && {t: "Apri la scheda", ic: "stock", fai: () => r.click()}, b('[data-pg-apri="prezzo"]') && {t: "Cambia il prezzo", ic: "prezzi", fai: () => b('[data-pg-apri="prezzo"]').click()}, b('[data-pg-apri="venduta"]') && {t: "Segna venduta", ic: "spunta", fai: () => b('[data-pg-apri="venduta"]').click()},
      prova, foto && {t: "Vedi le foto", ic: "camera", fai: () => foto.click()}, targa && {t: "Copia la targa", s: targa, ic: "copia", fai: () => copia(targa)}].filter(Boolean)};
  }
  if (d.crmCliente) { const id = d.crmCliente, coi = f => dettaglio("c", id).then(x => x, () => ({})).then(x => f({cliente: x.nome || nome, telefono: x.telefono || ""}));
    return {nome, sotto: testoDi(r, ".t p") || testoDi(r, ".t small"), scorri: [conTel("c", id), conWa("c", id)], voci: [{t: "Apri il cliente", ic: "crm", fai: () => r.click()}, conTel("c", id), conWa("c", id),
      {t: "Fissa un appuntamento", ic: "agenda", fai: () => coi(x => appuntamento(x))}, {t: "Auto in officina", ic: "camera", fai: () => coi(x => { St.finestraAccetta(); riempi("st-acc-form", {intestatario: x.cliente, telefono: x.telefono}); })}]}; }
  if (d.crmFattura) { const primo = k => (((r.cells || [])[k] || {}).firstChild || {textContent: ""}).textContent.trim(), c = primo(0), aperta = /^↗/.test(c) && !r.querySelector(".st-tag.verde");
    return {nome: c.replace(/^[↗↙]\s*/, ""), sotto: primo(1), scorri: [], voci: [{t: "Apri la fattura", ic: "fatture", fai: () => r.click()}, aperta && {t: "Prepara il sollecito", ic: "posta", a: {"data-crm-sollecito": d.crmFattura}}].filter(Boolean)}; }
  const f = b("[data-app-fatto]"), a = f && L((S.dati.agenda || {}).appuntamenti).find(x => String(x.id) === f.dataset.appFatto); if (!a) return null;
  return {nome: a.titolo || nome, sotto: [String(a.inizio || "").slice(11, 16), a.cliente, a.targa].filter(Boolean).join(" · "), scorri: [], voci: [{t: "Segna fatto", ic: "spunta", fai: () => f.click()}, a.cliente_id != null && conTel("c", a.cliente_id), a.cliente_id != null && haTab("crm") && {t: "Apri il cliente", ic: "crm", a: {"data-crm-cliente": a.cliente_id}},
    a.lavoro_id != null && {t: "Apri la scheda", ic: "officina", a: {"data-lavoro": a.lavoro_id}}, a.targa && {t: "Copia la targa", s: a.targa, ic: "copia", fai: () => copia(a.targa)}].filter(Boolean)};
}
/* il numero arriva un attimo dopo: la voce c'è già e si accende; senza numero lo dice */
function accendi(el, v, vivo) {
  el.setAttribute("aria-disabled", "true");
  v.num().catch(() => null).then(x => { if (!el.isConnected) return; if (!x) { const s = el.querySelector("small") || el.querySelector("span").appendChild(document.createElement("small")); s.textContent = "Numero non salvato"; return; }
    const t = document.createElement("template"); t.innerHTML = vivo({...v, ...x}); const n = t.content.firstElementChild, f = document.activeElement === el; el.replaceWith(n); if (f) n.focus({preventScroll: true}); });
}
function menuRiga(r, opz = {}) {
  const a = azioni(r); if (!a || !a.voci.length) return false;
  chiudiScorsa(true); const m = apriMenu(a.voci, {titolo: a.nome, sotto: a.sotto, da: opz.da || (opz.x == null || r.hasAttribute("tabindex") ? r : null), ...opz}); if (!m) return false;
  [...m.querySelectorAll(".nxc-voce")].forEach((el, i) => a.voci[i].num && accendi(el, a.voci[i], voceHtml)); return true;
}
/* il tasto «…» sulle righe (PC) */
function vesti() {
  if (!/^(officina|stock|crm|consegne)$/.test(qui)) return;
  pan.querySelectorAll(".nx-sch,.nx-auto,.st-riga[data-lavoro],.st-riga[data-crm-cliente]").forEach(r => {
    if (r.querySelector(".nxc-piu")) return; const b = document.createElement("button"); b.type = "button"; b.className = "nxc-piu"; b.innerHTML = Nu.ic("altro"); b.setAttribute("aria-label", "Altre azioni: " + (testoDi(r, ".t b") || "riga")); b.setAttribute("aria-haspopup", "menu"); b.tabIndex = -1;
    (r.classList.contains("nx-sch") ? r : r.querySelector(".nx-az") || r.querySelector(".n") || r).append(b); });
}
addEventListener("click", e => {
  const t = e.target; if (!t.closest) return;
  const b = t.closest(".nxc-piu"); if (b) { e.stopPropagation(); e.preventDefault(); menuRiga(b.closest(RIGHE), {da: b}); return; }
  /* un appuntamento toccato: prima non succedeva niente */
  const ev = t.closest(".nx-ev,.nx-app"); if (ev && !t.closest("button,a") && qui === "agenda" && pan.contains(ev)) { menuRiga(ev, tel.matches ? {} : {x: e.clientX, y: e.clientY}); return; }
  const g = t.closest(".nx-g"); if (g && !ev && !tel.matches) appuntamento({quando: oraDi(g, e.clientY)});
}, true);
document.addEventListener("contextmenu", e => {
  if (e.defaultPrevented || !e.target.closest || e.target.closest("a,input,textarea,select") || !pan.contains(e.target)) return;
  const r = e.target.closest(RIGHE); if (!r || (!dita.matches && String(getSelection()))) return;
  if (menu || (dita.matches && tel.matches)) { e.preventDefault(); return; }
  const k = !e.clientX && !e.clientY || e.button !== 2, q = r.getBoundingClientRect(); if (menuRiga(r, k ? {x: q.left + 40, y: q.top + 30} : {x: e.clientX, y: e.clientY})) e.preventDefault();
});

/* ---------- telefono: tocco lungo = menu; riga scorsa di lato = Chiama, Altro ---------- */
let dito = null, scorsa = null, salta = 0;
function chiudiScorsa(subito) {
  if (!scorsa) return; const {r, box} = scorsa; scorsa = null; r.style.transition = subito || fermo.matches ? "none" : "transform .24s cubic-bezier(.22,.8,.2,1)"; r.style.transform = "";
  setTimeout(() => { box.remove(); r.style.transition = ""; r.classList.remove("nxc-apre"); }, subito ? 0 : 250);
}
function preparaScorsa(r) {
  const a = azioni(r); if (!a) return null; const box = document.createElement("div"); box.className = "nxc-lato";
  const v = [...a.scorri, {t: "Altro", ic: "altro", fai: () => menuRiga(r)}], una = x => { const c = ic(x.ic) + `<span>${esc(x.t)}</span>`; return x.href ? `<a href="${esc(x.href)}"${/^https/i.test(x.href) ? ' target="_blank" rel="noopener"' : ""}>${c}</a>` : `<button type="button">${c}</button>`; };
  box.innerHTML = v.map(una).join(""); [...box.children].forEach((el, i) => { if (v[i].num) accendi(el, v[i], una); else el.addEventListener("click", e => { e.stopPropagation(); chiudiScorsa(true); v[i].fai(); }); });
  box.addEventListener("click", e => { e.stopPropagation(); if (e.target.closest("a")) chiudiScorsa(); });
  r.classList.add("nxc-apre"); r.append(box); return {r, box, w: v.length * 78};
}
pan.addEventListener("touchstart", e => {
  dito = null; const t = e.touches[0]; if (!tel.matches || e.touches.length !== 1) return;
  if (scorsa && !scorsa.box.contains(e.target)) { chiudiScorsa(); salta = performance.now(); return; }
  const r = e.target.closest(RIGHE); if (!r || e.target.closest("input,textarea,select,.nxc-lato") || t.clientX < 28 || document.body.classList.contains("sm-modifica")) return;
  dito = {r, x: t.clientX, y: t.clientY, ux: t.clientX, ut: performance.now(), v: 0, blocco: "", lungo: setTimeout(() => { if (!dito || dito.blocco) return; dito.blocco = "lungo"; if (menuRiga(r)) { salta = performance.now() + 1e4; try { navigator.vibrate && navigator.vibrate(12); } catch (x) {} } }, 460)};
}, {passive: true});
pan.addEventListener("touchmove", e => {
  if (!dito) return; const t = e.touches[0], dx = t.clientX - dito.x, dy = t.clientY - dito.y;
  if (!dito.blocco) {
    if (Math.abs(dx) < 9 && Math.abs(dy) < 9) return; clearTimeout(dito.lungo);
    if (dx > -16 && Math.abs(dy) < 9 && dx < 0) return;                 /* soglia chiara: 16 px a sinistra e quasi in orizzontale */
    if (dx > 0 || Math.abs(dx) < Math.abs(dy) * 1.8 || dito.r.matches("tr,.nx-app")) { dito = null; return; }
    dito.s = preparaScorsa(dito.r); if (!dito.s) { dito = null; return; } dito.blocco = "lato"; dito.x -= 16; }
  if (dito.blocco !== "lato") return;
  const ora = performance.now(), w = dito.s.w; let x = Math.min(0, t.clientX - dito.x); if (x < -w) x = -w + (x + w) * .25;
  dito.v = (t.clientX - dito.ux) / Math.max(8, ora - dito.ut); dito.ux = t.clientX; dito.ut = ora; dito.dx = x; dito.r.style.transition = "none"; dito.r.style.transform = `translate3d(${Math.round(x)}px,0,0)`;
}, {passive: true});
const alza = e => {
  const d = dito; dito = null; if (!d) return; clearTimeout(d.lungo); if (!d.blocco) return;
  if (e.cancelable) e.preventDefault();                                 /* niente tocco sulla riga dopo il menu o lo scorrimento */
  if (d.blocco === "lungo") { salta = performance.now(); return; }
  salta = performance.now(); scorsa = d.s; if (-d.dx > d.s.w * .45 || d.v < -.45) { d.r.style.transition = fermo.matches ? "none" : "transform .24s cubic-bezier(.22,.8,.2,1)"; d.r.style.transform = `translate3d(${-d.s.w}px,0,0)`; } else chiudiScorsa();
};
pan.addEventListener("touchend", alza, {passive: false}); pan.addEventListener("touchcancel", alza, {passive: false});
addEventListener("click", e => { if (salta && performance.now() - salta < 380 && pan.contains(e.target) && !e.target.closest(".nxc-lato")) { e.stopImmediatePropagation(); e.preventDefault(); } salta = 0; }, true);
addEventListener("scroll", () => { if (scorsa) chiudiScorsa(); }, {passive: true});

/* ---------- appuntamento: orari pronti, o il punto toccato in agenda ---------- */
const due = n => String(n).padStart(2, "0"), locale = d => `${d.getFullYear()}-${due(d.getMonth() + 1)}-${due(d.getDate())}T${due(d.getHours())}:${due(d.getMinutes())}`;
const tra = (g, h, m = 0) => { const d = new Date(); d.setDate(d.getDate() + g); d.setHours(h, m, 0, 0); return d; };
function riempi(id, dati) {
  const f = $(id); if (!f) return null; if (dati.cliente || dati.titolo || dati.intestatario) try { St4.bozzaVia(f); } catch (e) {}   /* dati di un altro cliente rimasti in bozza: via, se no si mescolano */
  for (const [k, v] of Object.entries(dati)) if (f.elements[k] && v) f.elements[k].value = v;
  if (Object.values(dati).some(Boolean)) setTimeout(() => f.elements[0] && f.querySelector("input").dispatchEvent(new Event("change", {bubbles: true})), 0); return f;   /* dopo che la bozza di prima è tornata */
}
function appuntamento(dati = {}) { finestraAppuntamento(); return riempi("st-app-form", dati); }
function oraDi(g, y) {
  const c = g.closest(".nx-ore-g"), h = parseFloat(getComputedStyle(c).getPropertyValue("--h")) || 58, ore = [...c.querySelectorAll(".nx-ore-c span")], i = ore.findIndex(s => s.textContent.trim()), da = i < 0 ? 8 : parseInt(ore[i].textContent, 10) - i;
  const m = Math.max(0, Math.floor((y - g.getBoundingClientRect().top) / h * 2)) * 30, d = tra([...c.querySelectorAll(".nx-g")].indexOf(g), da, 0); d.setMinutes(m); return locale(d);
}
let ombra = null;
pan.addEventListener("pointermove", e => {
  if (e.pointerType !== "mouse") return; const g = e.target.closest(".nx-g"), v = g && !e.target.closest(".nx-ev") ? oraDi(g, e.clientY).slice(11) : "";
  if (!v) { if (ombra) { ombra.remove(); ombra = null; } return; } if (ombra && ombra.parentNode === g && ombra.textContent === v) return;
  if (!ombra) { ombra = document.createElement("i"); ombra.className = "nxc-ombra"; ombra.setAttribute("aria-hidden", "true"); }
  const h = parseFloat(getComputedStyle(g.closest(".nx-ore-g")).getPropertyValue("--h")) || 58; ombra.textContent = v; ombra.style.top = Math.floor((e.clientY - g.getBoundingClientRect().top) / h * 2) * h / 2 + "px"; ombra.style.height = h - 3 + "px"; g.append(ombra);
}, {passive: true});
pan.addEventListener("pointerleave", () => { if (ombra) { ombra.remove(); ombra = null; } });
const COSE = [["Tagliando", "officina"], ["Prova su strada", "vendita"], ["Consegna", "vendita"], ["Visita auto", "acquisto"], ["Cambio gomme", "officina"]];
function quandi() {
  const d = new Date(), v = []; const g = n => { const x = tra(n, 9); return n === 1 ? "Domani" : x.toLocaleDateString("it-IT", {weekday: "long"}).replace(/^./, c => c.toUpperCase()); };
  if (d.getHours() < 18) { const x = new Date(d); x.setMinutes(d.getMinutes() < 30 ? 60 : 90, 0, 0); v.push(["Oggi " + due(x.getHours()) + ":" + due(x.getMinutes()), x]); }
  if (d.getHours() < 16) v.push(["Oggi 17:00", tra(0, 17)]);
  const n = d.getDay() === 6 ? 2 : 1; v.push([g(n) + " 9:00", tra(n, 9)], [g(n) + " 15:00", tra(n, 15)]);     /* di sabato: lunedì */
  let l = n + 1; if (tra(l, 9).getDay() === 0) l++; v.push([g(l) + " 9:00", tra(l, 9)]); return v;
}
const fila = (et, v) => `<div class="st-campo largo nxc-fila" role="group" aria-label="${et}">${v.join("")}</div>`;
addEventListener("click", e => {
  const b = e.target.closest && e.target.closest("[data-nxc-quando],[data-nxc-cosa]"); if (!b) return; e.stopPropagation(); const f = b.form || b.closest("form"), d = b.dataset;
  if (d.nxcQuando) f.elements.quando.value = d.nxcQuando; else { const x = COSE.find(c => c[0] === d.nxcCosa); f.elements.titolo.value = x[0]; f.elements.tipo.value = x[1]; }
  b.parentElement.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); (f.querySelector("input")||f).dispatchEvent(new Event("change", {bubbles: true}));
}, true);

/* ---------- finestre: primo campo pronto, telefono e targa da toccare, niente si perde ---------- */
const BOZZE = /^(crm-contatto|crm-fattura|crm-nota|crm-messaggio|pg-prom)$/, chiaveB = f => f && BOZZE.test(f.id || "") ? f.id + (f.dataset.crmC ? ":" + f.dataset.crmC : "") : "";
const bozze = () => { const b = mem.get("nxc.bozze"); return b && typeof b === "object" ? b : {}; };
const viaB = k => { const b = bozze(); if (b[k]) { delete b[k]; mem.set("nxc.bozze", b); } };
const campiB = f => [...f.querySelectorAll("input[name],textarea[name],select[name]")].filter(i => !/^(file|checkbox|radio|hidden)$/.test(i.type));
["input", "change"].forEach(t => document.addEventListener(t, e => { const f = e.target.form, k = chiaveB(f); if (!k || !f.isConnected) return; delete f.dataset.nxcMandato; const v = {}, base = {}; let n = 0;
  campiB(f).forEach(i => { v[i.name] = i.value.slice(0, 2000); if (i.tagName !== "SELECT" && i.defaultValue) base[i.name] = i.defaultValue; if (i.tagName !== "SELECT" && i.value.trim() && i.value !== i.defaultValue) n++; }); const b = bozze(); if (n) b[k] = {v, base, t: Date.now()}; else delete b[k]; mem.set("nxc.bozze", b); }));
addEventListener("submit", e => { if (chiaveB(e.target)) e.target.dataset.nxcMandato = "1"; }, true);
document.addEventListener("reset", e => { const k = chiaveB(e.target); if (k) setTimeout(() => viaB(k), 0); });
const formVivi = new Map();                                             /* mandato e poi sparito (o finestra chiusa) = salvato: la bozza va via */
function guardaForm() { for (const [f, k] of formVivi) if (!f.isConnected || !dlg.open) { if (f.dataset.nxcMandato) viaB(k); if (!f.isConnected) formVivi.delete(f); } }
/* dopo un invio non riuscito la finestra resta aperta: la bozza torna a valere */
new MutationObserver(ms => ms.forEach(m => { const f = m.target; if (m.type === "attributes" && f.id !== "pg-prom" && !("crmInvio" in f.dataset) && f.isConnected && dlg.open) setTimeout(() => { if (f.isConnected && dlg.open) delete f.dataset.nxcMandato; }, 0); else if (f.id === "pg-prom-out" && f.textContent && $("pg-prom")) delete $("pg-prom").dataset.nxcMandato; })).observe(dlg, {subtree: true, childList: true, attributes: true, attributeFilter: ["data-crm-invio"]});
function vestiFinestra() {
  guardaForm(); if (!dlg.open) return;
  dlg.querySelectorAll("form[id]").forEach(f => { const k = chiaveB(f); if (!k || formVivi.has(f)) return; formVivi.set(f, k); const d = bozze()[k]; if (!d || Date.now() - d.t > 864e5) return; let n = 0;
    campiB(f).forEach(i => { if (d.v[i.name] && d.v[i.name] !== i.value && (i.tagName === "SELECT" || !i.value.trim() || (d.base && i.value === i.defaultValue && d.base[i.name] && d.v[i.name] !== d.base[i.name]))) { i.value = d.v[i.name]; if (i.tagName !== "SELECT") n++; } }); if (n) toast("Ho rimesso quello che avevi scritto", "ok"); });
  const app = $("st-app-form");
  if (app && !app.dataset.nxc) {
    app.dataset.nxc = "1"; const chip = (a, v, t) => `<button type="button" class="st-chip" data-nxc-${a}="${esc(v)}" aria-pressed="false">${esc(t)}</button>`;
    app.insertAdjacentHTML("afterbegin", fila("Cosa, già pronto", COSE.map(([t]) => chip("cosa", t, t))) + fila("Quando, già pronto", quandi().map(([t, d]) => chip("quando", locale(d), t))));
    if (!tel.matches) { const c = ["quando", "titolo", "cliente"].map(k => app.elements[k]).find(x => !x.value); if (c) c.focus(); }
    let inviato = false;                                                /* fissato: se c'è il messaggio per il cliente resta solo quello, se no la finestra si chiude */
    new MutationObserver(() => { if (app.dataset.invio) { inviato = true; return; } if (!inviato) return; inviato = false; const t = $("st-toast"); if (t && !t.hidden && t.dataset.tipo === "errore") return;
      const out = $("st-app-out"); if (out && out.textContent.trim()) { app.hidden = true; out.insertAdjacentHTML("afterbegin", '<p class="nxc-ok">Appuntamento fissato.</p>'); } else St.chiudi(); }).observe(app, {attributes: true, attributeFilter: ["data-invio"]});
  }
  /* scheda di officina: il numero del cliente si tocca e si chiama, la targa si copia */
  const p = dlg.classList.contains("st-dlg-lav") && dlg.querySelector(".body>p"), id = (dlg.querySelector("[data-msg]") || {dataset: {}}).dataset.msg;
  if (p && id && !p.dataset.nxc && /✆/.test(p.textContent)) { p.dataset.nxc = "1"; dettaglio("l", id).then(d => {
    const w = document.createTreeWalker(p, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) { const i = n.data.indexOf("✆"); if (i < 0 || !d.telefono) continue; const r = n.splitText(i); r.data = r.data.slice(1); const a = document.createElement("a"); a.className = "nxc-tel"; a.href = "tel:" + d.telefono.replace(/[^\d+]/g, ""); a.innerHTML = ic("telefono") + esc(d.telefono); r.before(a); break; }
    const b = p.querySelector("b"); if (d.targa && b && b.textContent.endsWith(d.targa)) { b.textContent = b.textContent.slice(0, -d.targa.length); const t = document.createElement("button"); t.type = "button"; t.className = "nxc-targa"; t.textContent = d.targa; t.title = "Copia la targa"; t.addEventListener("click", e => { e.stopPropagation(); copia(d.targa); }); b.append(t); }
  }, () => {}); }
  /* telefono: «Avanti» passa al campo dopo invece di mandare un modulo a metà */
  if (tel.matches) dlg.querySelectorAll("form").forEach(f => { const c = campiB(f).filter(i => i.tagName === "INPUT"); if (c.length > 2) c.forEach((i, k) => { if (!i.hasAttribute("enterkeyhint")) i.setAttribute("enterkeyhint", k < c.length - 1 ? "next" : "send"); }); });
}
new MutationObserver(() => { vestiFinestra(); poiSincro(); }).observe(dlg, {childList: true, attributes: true, attributeFilter: ["open", "class"]});
dlg.addEventListener("close", guardaForm);
new MutationObserver(() => { if (chatSu()) eraChat = true; poiSincro(); }).observe(document.body, {attributes: true, attributeFilter: ["class"]});
if (jar) new MutationObserver(poiSincro).observe(jar, {attributes: true, attributeFilter: ["class"]});

/* ---------- ricerca: prima voce già scelta, sezioni e azioni insieme al resto ---------- */
let q = null, esiti = null; const liscio = s => String(s || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
const PAROLE = {oggi: "home inizio giornata", agenda: "appuntamenti calendario settimana", officina: "lavori schede riparazioni", consegne: "pronte ritiro", magazzino: "ricambi scorte ordini", stock: "auto vendita piazzale", auto: "affari mercato comprare", permuta: "ritiro usato", prezzi: "listino ribassi", crm: "trattative contatti", fatture: "scadenze pagamenti", conti: "soldi utile bilancio spese guadagno", posta: "email mail", inbox: "messaggi whatsapp", planner: "calendario post", notifiche: "promemoria avvisi", su_misura: "impostazioni personalizza", sito: "richieste visite", chat: "jarvis conversazioni"};
let sel = null, fresco = true, tInput = -1e4, attesaInvio = false, mioCambio = false, eraChiuso = true;
const chiudiRicerca = () => { if (esiti) { esiti.hidden = true; esiti.innerHTML = ""; } if (q) { q.value = ""; q.blur(); } sel = null; };
const extra = () => [haTab("fatture") && {t: "Chi mi deve pagare", ic: "euro", a: {"data-tab": "fatture", "data-pg-ffiltro": "da_incassare"}, p: "da incassare crediti pagare deve soldi"}, haTab("fatture") && {t: "Solleciti ai clienti", ic: "posta", a: {"data-crm-az": "solleciti"}, p: "sollecito scadute"}].filter(Boolean);
function locali(testo) {
  const pp = liscio(testo).split(/\s+/).filter(Boolean); if (!pp.length || pp.join("").length < 2) return [];
  const punti = (nome, altre) => { const n = liscio(nome).split(/\s+/), a = liscio(altre).split(/\s+/); let k = 0; for (const p of pp) { if (n.some(x => x.startsWith(p))) k += 2; else if (p.length > 2 && a.some(x => x.startsWith(p))) k += 1; else return 0; } return k / pp.length; };
  const sez = [...nav.querySelectorAll("[data-tab]:not(.sm-via)")].map(b => ({t: b.textContent.trim(), ic: b.dataset.tab, a: {"data-tab": b.dataset.tab}, s: "Sezione", v: punti(b.textContent, PAROLE[b.dataset.tab] || "")}));
  const az = [...extra(), ...nuove().map(x => ({...x, s: "Nuovo"}))].map(x => ({...x, v: punti(x.t, x.p) - .1}));
  return [...sez, ...az].filter(x => x.v > .5).sort((a, b) => b.v - a.v).slice(0, 5);
}
const esito = v => { const c = `${ic(v.ic)}<span><b>${esc(v.t)}</b></span><small>${esc(v.s || "")}</small>`; return v.href ? `<a class="pg-es nxc-es" href="${esc(v.href)}">${c}</a>` : `<button type="button" class="pg-es nxc-es" data-pg-chiudi ${Object.entries(v.a).map(([k, x]) => `${k}="${esc(x)}"`).join(" ")}>${c}</button>`; };
const vociE = () => [...esiti.querySelectorAll(".pg-es")].filter(x => x.offsetParent !== null);
function scegliE(x) { if (sel) { sel.classList.remove("nxc-sel"); sel.setAttribute("aria-selected", "false"); } sel = x || null; if (!sel) return q.removeAttribute("aria-activedescendant"); sel.classList.add("nxc-sel"); sel.id = sel.id || "nxc-e" + Math.random().toString(36).slice(2, 8); sel.setAttribute("role", "option"); sel.setAttribute("aria-selected", "true"); q.setAttribute("aria-activedescendant", sel.id); sel.scrollIntoView({block: "nearest"}); }
function vestiEsiti() {
  if (esiti.hidden) return; mioCambio = true; esiti.querySelectorAll(".nxc-loc").forEach(x => x.remove()); const t = q.value.trim(), v = t ? locali(t) : [];
  if (v.length) esiti.insertAdjacentHTML("afterbegin", `<div class="nxc-loc"><h3>Vai a</h3>${v.map(esito).join("")}</div>`);
  if (!t) esiti.insertAdjacentHTML("beforeend", `<div class="nxc-loc"><h3>Fai subito</h3>${[...nuove().slice(0, 3), ...extra().slice(0, 1)].map(esito).join("")}</div>`);
  if (v.length && fresco) esiti.querySelectorAll(":scope>p.st-vuoto").forEach(x => x.remove());
  const ns = esiti.querySelector("[data-pg-nuova]"); if (ns && esiti.querySelector("[data-lavoro],[data-crm-cliente],.pg-auto-r")) esiti.append(ns);     /* la targa c'è già: prima quello che esiste */
  esiti.querySelectorAll(".pg-es").forEach(x => { if (x.tagName === "BUTTON") x.tabIndex = -1; }); scegliE(vociE()[0]);
  setTimeout(() => { mioCambio = false; }, 0);
}
/* la casella la mette studio_passaggi.js, che si carica dopo */
function montaRicerca() {
  q = $("pg-q"); esiti = $("pg-esiti"); if (!q || !esiti) return;
  q.setAttribute("role", "combobox"); q.setAttribute("aria-controls", "pg-esiti"); q.setAttribute("aria-autocomplete", "list");
  new MutationObserver(ms => { q.setAttribute("aria-expanded", String(!esiti.hidden)); poiSincro();
    /* risultati arrivati tardi, dopo che si è già scelto o chiuso: restano chiusi */
    if (eraChiuso && !esiti.hidden && document.activeElement !== q) { esiti.hidden = true; esiti.innerHTML = ""; return; } eraChiuso = esiti.hidden; if (mioCambio || esiti.hidden || !ms.some(m => m.target === esiti && m.type === "childList")) return;
    if (!q.value.trim() || performance.now() - tInput > 215) fresco = true; vestiEsiti(); if (fresco && attesaInvio) { attesaInvio = false; if (sel) vaiE(sel); } }).observe(esiti, {childList: true, attributes: true, attributeFilter: ["hidden"]});
  q.addEventListener("input", () => { tInput = performance.now(); fresco = q.value.trim().length < 2; attesaInvio = false; if (locali(q.value).length) { if (esiti.hidden) { esiti.hidden = false; esiti.innerHTML = ""; dispatchEvent(new Event("resize")); } vestiEsiti(); } });
  esiti.addEventListener("pointermove", e => { if (e.pointerType !== "mouse") return; const x = e.target.closest(".pg-es"); if (x && x !== sel) scegliE(x); });
  esiti.addEventListener("click", e => { const x = e.target.closest(".pg-es"); if (!x) return; if (x.matches(".pg-auto-r") && !e.target.closest("button,.pg-form-box")) vaiE(x); else if (!e.target.closest(".pg-tasti,[data-pg-auto-q]")) setTimeout(() => { if (esiti.hidden) q.value = ""; }, 30); });
}
function vaiE(x) { if (!x.matches(".pg-auto-r")) return x.click(); cerca_auto = x.dataset.pgAuto; chiudiRicerca(); posti.delete("stock"); mem.set("nx.stock", "tutte"); if (S.tab === "stock") St.rendiTab(); else St.vaiA("stock"); }
function mostraAuto() { if (qui !== "stock") return; const r = pan.querySelector(`[data-pg-auto="${CSS.escape(cerca_auto)}"]`); cerca_auto = null; if (!r) return toast("Non è tra le auto in vendita"); r.scrollIntoView({block: "center"}); scegli(r, true); r.classList.add("nxc-lampo"); setTimeout(() => r.classList.remove("nxc-lampo"), 1600); }

/* ---------- tastiera ---------- */
function scegli(r, zitto) { if (!r.hasAttribute("tabindex")) r.tabIndex = -1; r.focus({preventScroll: true}); if (!zitto) r.scrollIntoView({block: "nearest"}); ultima = chiave(r); }
function muovi(k) {
  const v = righe(); if (!v.length) return false; const ora = document.activeElement && document.activeElement.closest ? document.activeElement.closest(RIGHE) : null, i = v.indexOf(ora);
  if (i < 0) { if (k === "ArrowLeft" || k === "ArrowRight" || k === "ArrowUp") return false; scegli(v.find(r => r.getBoundingClientRect().top >= 60) || v[0]); return true; }
  const col = ora.closest(".nx-colonna"); let r = null;
  if (col) { const cc = [...pan.querySelectorAll(".nx-colonna")], in_ = c => v.filter(x => c.contains(x)), mie = in_(col), j = mie.indexOf(ora);
    if (k === "ArrowDown" || k === "ArrowUp") r = mie[j + (k === "ArrowDown" ? 1 : -1)]; else for (let c = cc.indexOf(col) + (k === "ArrowRight" ? 1 : -1); cc[c] && !r; c += k === "ArrowRight" ? 1 : -1) { const x = in_(cc[c]); r = x[Math.min(j, x.length - 1)]; }
    if (!r) return true; }
  else if (k === "ArrowDown" || k === "ArrowUp") r = v[i + (k === "ArrowDown" ? 1 : -1)]; else return false;
  if (r) { scegli(r); return true; } return false;
}
function foglioTasti() {
  const k = t => t.split(" ").map(x => `<kbd>${esc(x)}</kbd>`).join(" "), riga = (t, d) => `<div><span>${k(t)}</span><p>${esc(d)}</p></div>`, sez = [...nav.querySelectorAll("[data-tab]")].slice(0, 9).map((b, i) => [String(i + 1), b.textContent.trim()]);
  const cmd = /Mac|iP(hone|ad)/.test(navigator.platform || "") ? "⌘" : "Ctrl";
  St.finestra("Scorciatoie da tastiera", `<div class="nxc-tasti"><section><h3>Creare</h3>${riga("N", "Auto in officina")}${riga("A", "Appuntamento")}${haTab("crm") ? riga("C", "Cliente in salone") : ""}${haTab("notifiche") ? riga("P", "Promemoria") : ""}${riga("+", "Tutto quello che si può creare")}
    <h3>Righe</h3>${riga("↑ ↓", "Scorri le righe")}${riga("Invio", "Apri")}${riga("M", "Menu della riga (o tasto destro)")}</section>
    <section><h3>Muoversi</h3>${riga("/", `Cerca (o ${cmd}+K)`)}${riga("Alt ←", "Torna dov'eri")}${riga(cmd + " J", "Jarvis")}${riga("Esc", "Chiudi")}<h3>Sezioni</h3><div class="nxc-sez">${sez.map(([n, t]) => `<p>${k(n)} ${esc(t)}</p>`).join("")}</div></section></div>`);
}
let ultLettera = -1e9, tLettera = 0, spazioVia = false;
/* …e lo spazio in mezzo a una frase non è «parla con Jarvis» (apriva la sua pagina) */
addEventListener("keyup", e => { if (e.code === "Space" && spazioVia) { spazioVia = false; e.preventDefault(); e.stopImmediatePropagation(); } }, true);
const FRECCE = /^Arrow(Up|Down|Left|Right)$/;
addEventListener("pointerdown", () => { tastiera = false; }, true);
addEventListener("keydown", e => {
  if (e.isComposing) return; tastiera = true; const k = e.key, t = e.target, mod = e.ctrlKey || e.metaKey || e.altKey, ferma = () => { e.preventDefault(); e.stopImmediatePropagation(); };
  if (menu && !(dlg && dlg.open)) {
    const v = [...menu.querySelectorAll(".nxc-voce")], i = v.indexOf(document.activeElement), va = j => { ferma(); v[(j + v.length) % v.length].focus(); };
    if (k === "Escape") { ferma(); return chiudiMenu(); } if (k === "ArrowDown" || k === "ArrowRight") return va(i + 1); if (k === "ArrowUp" || k === "ArrowLeft") return va(i < 0 ? -1 : i - 1); if (k === "Home") return va(0); if (k === "End") return va(-1);
    if (k === "Tab") { e.preventDefault(); return chiudiMenu(); }
    if (!mod && k.length === 1 && k !== " ") { ferma(); const x = v.find(b => { const y = fatti.get(b); return y && y.k && y.k.toLowerCase() === k.toLowerCase(); }) || v.find(b => liscio(b.textContent).startsWith(k.toLowerCase())); if (x) x.click(); }
    return;
  }
  if (t === q && esiti) {
    if (k === "ArrowDown" || k === "ArrowUp") { const v = vociE(); if (!v.length) return; ferma(); const i = v.indexOf(sel) + (k === "ArrowDown" ? 1 : -1); return scegliE(v[(i + v.length) % v.length]); }
    if (k === "Enter") { ferma(); if (!q.value.trim() && !sel) return; if (!fresco && !(sel && sel.closest(".nxc-loc"))) { attesaInvio = true; return; } if (sel && !esiti.hidden) vaiE(sel); }
    return;
  }
  if (dlg && dlg.open) {
    if (k === "Enter" && (e.ctrlKey || e.metaKey) && t.form) { ferma(); return t.form.requestSubmit(); }
    /* telefono: Invio = campo dopo (quello ancora vuoto), sull'ultimo manda */
    if (k === "Enter" && tel.matches && t.tagName === "INPUT" && t.getAttribute("enterkeyhint") === "next" && t.form && dlg.contains(t.form)) { const c = campiB(t.form).filter(i => i.tagName === "INPUT"), n = c.slice(c.indexOf(t) + 1).find(i => !i.value.trim()); if (n) { ferma(); n.focus(); } }
    return;
  }
  if (mod || scrive(t) || S.fuori) return;
  if (chatSu() || document.body.classList.contains("st-gio-su")) { if (/^[a-z0-9?+/]$/i.test(k)) e.stopImmediatePropagation(); return; }
  if (FRECCE.test(k) && !t.closest('#st-tabs,.st-jarvis,[role="menu"],[role="tablist"]')) { if (muovi(k)) ferma(); return; }
  const r = t.closest && t.closest(RIGHE);
  if (k === "Enter" && r && t === r) { ferma(); if (r.matches(".nx-auto,.nx-ev,.nx-app")) menuRiga(r); else r.click(); return; }
  if (k === "Escape" && r && t === r && (!esiti || esiti.hidden)) { r.blur(); ultima = null; return; }
  if (e.repeat) return;
  if (k === "?") { ferma(); return foglioTasti(); }
  if (k === "+") { ferma(); return apriNuovo(tel.matches ? nuovoTel : nuovoPc); }
  /* 26/12: una lettera da sola è una scorciatoia, una parola no: chi scriveva senza aver toccato il campo («aspetta») si trovava «Nuovo appuntamento» aperto */
  if (k === " " && t === document.body && performance.now() - ultLettera < 1200) { ultLettera = performance.now(); clearTimeout(tLettera); spazioVia = true; return ferma(); }
  if (/^[a-z]$/i.test(k)) {
    const ora = performance.now(), parola = ora - ultLettera < 450; ultLettera = ora; clearTimeout(tLettera); ferma();
    const fai = {m: r && (() => menuRiga(r)), a: () => appuntamento(), n: () => St.finestraAccetta && St.finestraAccetta(), c: haTab("crm") && (() => premi({"data-crm-az": "nuovo"})), p: haTab("notifiche") && (() => premi({"data-pg-prom": ""}))}[k];
    if (!parola && fai) tLettera = setTimeout(() => { if (!menu && !(dlg && dlg.open) && !chatSu()) fai(); }, 190);
  }
}, true);

/* ---------- colonna a sole icone (scelta ricordata; di suo stretta sotto i 1180 px) ---------- */
const largo = matchMedia("(min-width: 1080px)"), stretta = () => false;   /* 21/12 sera: la colonna è diventata la barra nera di studio_nuovo_guscio.js */
const tastoCol = document.createElement("button"); tastoCol.type = "button"; tastoCol.className = "st-ico nxc-col"; tastoCol.innerHTML = ic("colonna"); tastoCol.addEventListener("click", e => { e.stopPropagation(); stringi(!stretta()); }); top.prepend(tastoCol);
function applicaCol() { const s = stretta(); html.classList.toggle("nxc-stretta", s); const t = s ? "Allarga la colonna (B)" : "Stringi la colonna (B)"; tastoCol.title = t; tastoCol.setAttribute("aria-label", t); tastoCol.setAttribute("aria-pressed", String(s)); via(); dispatchEvent(new Event("resize")); }
function stringi(s) { mem.set("nxc.colonna", s ? "stretta" : "larga"); applicaCol(); }
const targhetta = document.createElement("div"); targhetta.className = "nxc-tip"; targhetta.setAttribute("aria-hidden", "true"); targhetta.hidden = true; document.body.append(targhetta);
function via() { targhetta.hidden = true; }
["pointerover", "focusin"].forEach(t => nav.addEventListener(t, e => { const b = e.target.closest("[data-tab]"); if (!b || tel.matches || !html.classList.contains("nxc-stretta") || b.dataset.tab === S.tab || (t === "focusin" && !tastiera)) return via(); const r = b.getBoundingClientRect(); targhetta.textContent = b.textContent.trim(); targhetta.style.top = r.top + r.height / 2 + "px"; targhetta.style.left = r.right + 8 + "px"; targhetta.hidden = false; }));
["pointerleave", "focusout", "click", "scroll"].forEach(t => nav.addEventListener(t, via)); largo.addEventListener("change", applicaCol); applicaCol();

if ($("pg-q")) montaRicerca(); else document.addEventListener("DOMContentLoaded", montaRicerca, {once: true});
dopo(); vestiFinestra();
window.StudioComodo = {apriMenu, chiudiMenu, apriNuovo: () => apriNuovo(tel.matches ? nuovoTel : nuovoPc), appuntamento, scorciatoie: foglioTasti};
})();
