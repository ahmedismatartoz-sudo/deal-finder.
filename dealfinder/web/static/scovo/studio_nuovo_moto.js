/* Skovo Studio, aspetto nuovo: animazioni e movimento. Si carica dopo studio_nuovo.js e gli altri moduli dell'aspetto.
   Una regola sola: la cosa cambia SUBITO, il movimento la accompagna e spiega da dove viene e dove va. Qui:
     - righe e riquadri: si fotografano le posizioni prima del ridisegno e scorrono da lì (filtri, ordine, ricerca, «fatto»);
     - finestra: si apre dalla riga toccata e ci torna dentro (solo PC; sul telefono resta il foglio dal basso);
     - cambio sezione con la direzione giusta, grafici disegnati quando si vedono, sagoma che sfuma nel contenuto;
     - tasti: «fatto» con la spunta, «no» con una scossa; campanella; gruppi della colonna.
   Solo transform e opacity, mai oltre 600 ms, mai un'attesa prima di toccare. Convive con le animazioni «st3» di studio.js. */
(() => {
"use strict";
const St = window.Studio, $ = id => document.getElementById(id), pan = $("st-pannello"), nav = $("st-tabs"), dlg = $("st-dlg");
if (!St || !pan || !nav || !document.documentElement.classList.contains("nx") || !pan.animate) return;
const fermo = matchMedia("(prefers-reduced-motion: reduce)"), tel = matchMedia("(max-width: 979px)");
const MOLLA = "cubic-bezier(.32,1.28,.45,1)", ESCE = "cubic-bezier(.22,.8,.2,1)", CORSA = 400;
const prova = f => { try { return f(); } catch (e) { return null; } };          /* un movimento che non riesce non deve mai fermare il lavoro */
const anima = (el, fr, o) => fermo.matches || !el ? null : prova(() => el.animate(fr, {duration: CORSA, easing: ESCE, fill: "backwards", ...o}));
const css = a => a instanceof CSSAnimation || a instanceof CSSTransition;

/* ---------- posizioni delle righe e dei riquadri ---------- */
const RIGHE = ".st-riga,.nx-sch,.nx-ev,.co-mov", BLOCCHI = ".st-card:not(.nx-vista),.nx-strip,.nx-barra,.nx-colonna,.nx-sett", MAX = 26;
function chiave(r) {
  const d = r.dataset, b = d.pgAuto || d.lavoro || d.crmCliente ? null : r.querySelector("[data-letto],[data-app-fatto],[data-co-cat],[data-lavoro]"), e = b ? b.dataset : d;
  const k = ["pgAuto", "lavoro", "crmCliente", "letto", "appFatto", "coCat"].find(x => e[x]); if (k) return k + e[k];
  const t = r.querySelector("b"); return t ? "t" + t.textContent.trim() : "";
}
function blocchi() {
  const visti = {}, fuori = new Map();
  for (const b of pan.querySelectorAll(BLOCCHI)) { if (b.parentElement.closest(BLOCCHI)) continue;
    const h = b.querySelector("h2,h3"), k = b.id || (h ? h.textContent.replace(/[\d.,€]+/g, "").trim() : b.className); visti[k] = (visti[k] || 0) + 1; fuori.set(k + "|" + visti[k], b); }
  return fuori;
}
const NUMERI = ".co-grande,.co-kpi b,.nx-ferma .nx-cifra,.nx-seg button i,.nx-colonna h3 span";
let scatto = null;
function foto(fresca) {
  if (fermo.matches || pan.querySelector(".st-wait")) return null;
  const righe = new Map(), bl = new Map(), barre = new Map();
  for (const r of pan.querySelectorAll(RIGHE)) { const q = r.getBoundingClientRect(); if (!q.height) continue; const k = chiave(r); if (k && !righe.has(k)) righe.set(k, {el: r, q}); if (righe.size > 400) break; }
  for (const [k, b] of blocchi()) bl.set(k, b.getBoundingClientRect());
  for (const b of pan.querySelectorAll(".co-barra")) barre.set((b.querySelector(".et") || b).textContent, (b.querySelector(".tr i") || b).offsetWidth);
  return {tab: pan.dataset.tab, t: performance.now(), sy: scrollY, fresca, righe, bl, barre, num: [...pan.querySelectorAll(NUMERI)].map(x => x.textContent)};
}
let mosse = [];
const muovi = (el, fr, o) => { const a = anima(el, fr, o); if (a) mosse.push(a); return a; };

/* ciò che se ne va: la riga vera (o una copia) resta un attimo dov'era, intoccabile, e svanisce */
let strato = null;
function saluta(el, q, attesa, copia) {
  if (!strato || !strato.isConnected) { strato = document.createElement("div"); strato.className = "nxm-strato"; strato.setAttribute("aria-hidden", "true"); strato.inert = true; document.body.append(strato); }
  const g = copia ? el.cloneNode(true) : el;
  for (const x of [g, ...g.querySelectorAll("*")]) for (const a of [...x.attributes]) if (/^(id|tabindex|name|for|role)$|^(data|aria)-/.test(a.name)) x.removeAttribute(a.name);
  g.hidden = false;
  g.style.cssText += `;position:absolute;margin:0;box-sizing:border-box;left:${q.left + scrollX}px;top:${q.top + scrollY}px;width:${q.width}px;height:${q.height}px`;
  strato.append(g);
  const via = () => g.remove(), a = anima(g, [{opacity: 1, transform: "none"}, {opacity: 0, transform: "scale(.97)"}], {duration: 200, delay: attesa, fill: "both"});
  if (a) a.onfinish = a.oncancel = via; setTimeout(via, attesa + 700);
}

function scorri(f, attesa) {
  mosse.forEach(a => a.cancel()); mosse = [];
  if (!f || fermo.matches) return;
  const H = innerHeight, su = f.fresca ? 0 : f.sy - scrollY, dentro = (y, h) => y < H + 40 && y + h > -40;
  /* prima si legge tutto, poi si scrive: un solo calcolo della pagina */
  const bl = [...blocchi()].map(([k, b]) => ({b, da: f.bl.get(k), q: b.getBoundingClientRect()})), spostati = new Map(), righe = [], ci = new Set();
  for (const x of bl) x.dy = x.da ? x.da.top + su - x.q.top : 0;
  bl.forEach(x => spostati.set(x.b, x.dy));
  for (const r of pan.querySelectorAll(RIGHE)) { const k = chiave(r); if (!k || ci.has(k)) continue; const q = r.getBoundingClientRect(); if (!q.height) continue; ci.add(k); if (righe.length < 400) righe.push({r, q, da: f.righe.get(k)}); }
  const barre = [...pan.querySelectorAll(".co-barra")].map(b => { const i = b.querySelector(".tr i"), l = f.barre.get((b.querySelector(".et") || b).textContent); return i && l && i.offsetWidth ? [i, l / i.offsetWidth] : null; });
  const o = {delay: attesa};
  for (const x of bl) { if (!x.da) continue;
    if (Math.abs(x.dy) > 1 && (dentro(x.q.top, x.q.height) || dentro(x.da.top + su, x.da.height))) muovi(x.b, [{transform: `translateY(${x.dy}px)`}, {transform: "none"}], o);
    const cala = x.da.height - x.q.height;                             /* il riquadro si accorcia: una coda dello stesso colore rientra */
    if (cala > 6 && x.b.matches(".st-card,.nx-colonna") && dentro(x.q.top, x.q.height)) { const c = x.b; c.style.setProperty("--nxm-d", Math.min(cala, H) + "px"); c.style.setProperty("--nxm-a", attesa + "ms"); c.classList.remove("nxm-accorcia"); c.classList.add("nxm-accorcia"); clearTimeout(c.nxmT); c.nxmT = setTimeout(() => c.classList.remove("nxm-accorcia"), attesa + CORSA + 40); } }
  let n = 0, nuove = 0;
  for (const x of righe) { if (n >= MAX) break; const casa = x.r.closest(BLOCCHI), sp = spostati.get(casa) || 0, simile = x.da && Math.abs(x.da.q.width - x.q.width) < x.q.width * .3;
    if (x.da && simile) { const dx = x.da.q.left - x.q.left, dy = x.da.q.top + su - x.q.top - sp;
      if (Math.abs(dx) < 1 && Math.abs(dy) < 1 || !dentro(x.q.top, x.q.height) && !dentro(x.da.q.top + su, x.da.q.height)) continue;
      n++; const lim = Math.max(-H, Math.min(H, dy)); x.r.classList.add("nxm-mossa"); const a = muovi(x.r, [{transform: `translate(${dx}px,${lim}px)`}, {transform: "none"}], o), fine = () => { if (x.r.nxmA === a) x.r.classList.remove("nxm-mossa"); }; x.r.nxmA = a; if (a) a.onfinish = a.oncancel = fine; else fine();
    } else if (dentro(x.q.top, x.q.height)) { n++; muovi(x.r, [{opacity: 0, transform: "translateY(10px)"}, {opacity: 1, transform: "none"}], {delay: attesa + Math.min(nuove++, 8) * 18, duration: 320}); } }
  let via = 0; for (const [k, x] of f.righe) { if (via >= 8) break; const y = x.q.top + su; if (ci.has(k) || !dentro(y, x.q.height)) continue; via++;
    saluta(x.el, {left: x.q.left, top: y, width: x.q.width, height: x.q.height}, attesa ? Math.max(0, attesa - 60) : 0, x.el.isConnected); }
  barre.forEach(b => b && Math.abs(b[1] - 1) > .01 && muovi(b[0], [{transform: `scaleX(${b[1]})`}, {transform: "none"}], o));
  const cifre = pan.querySelectorAll(NUMERI); if (cifre.length === f.num.length) cifre.forEach((c, i) => { if (c.textContent === f.num[i]) return; const v = s => Number(s.replace(/[^\d,-]/g, "").replace(",", ".")) || 0, g = v(c.textContent) >= v(f.num[i]) ? 1 : -1;
    c.classList.add("nxm-cifra"); muovi(c, [{opacity: 0, transform: `translateY(${.5 * g}em)`}, {opacity: 1, transform: "none"}], {duration: 360, easing: MOLLA, delay: attesa}); });
}

/* prima che studio.js ridisegni: foto al tocco (pagina già calcolata: non costa) e, se i dati si fanno aspettare, un'altra all'ultimo istante */
const avvolte = new WeakMap();
St.viste = new Proxy(St.viste || {}, {get(o, k) { const v = o[k]; if (typeof v !== "function") return v;
  if (!avvolte.has(v)) avvolte.set(v, async function () { const h = await v.apply(this, arguments); if (!scatto || scatto.tab !== pan.dataset.tab || performance.now() - scatto.t > 120) prova(() => { scatto = foto(true); }); return h; }); return avvolte.get(v); }});

/* ---------- la sezione nuova ---------- */
let sezione = "", daFatto = 0, giro = 0;
const posto = k => { const v = [...nav.querySelectorAll("button[data-tab]")], b = v.find(x => x.dataset.tab === k); return b ? v.indexOf(b) : -1; };
/* la cascata di studio_nuovo.js resta: qui prende la direzione (PC: su e giù come nella colonna; telefono: di lato) e un tempo più corto */
function ritma(verso) {
  const x = tel.matches ? `translateX(${22 * verso}px)` : `translateY(${20 * verso}px)`, p = tel.matches ? `translateX(${10 * verso}px)` : `translateY(${8 * verso}px)`; let b = 0, r = 0;
  for (const a of [...$("st") ? document.querySelectorAll(".nx-testa") : []].flatMap(t => t.getAnimations()).concat(pan.getAnimations({subtree: true}))) {
    if (css(a) || !a.effect || !a.effect.target) continue; const fr = a.effect.getKeyframes(); if (fr[0].opacity !== "0" || !/^translateY/.test(fr[0].transform || "")) continue;
    const riga = a.effect.target.matches(".st-riga,tr"); a.effect.setKeyframes([{opacity: 0, transform: riga ? p : x}, {opacity: 1, transform: "none"}]);
    a.effect.updateTiming(riga ? {delay: 60 + Math.min(r++, 10) * 16, duration: 320} : {delay: Math.min(b++, 6) * 26, duration: 400});
  }
}
/* i grafici sotto il bordo aspettano di essere visti, poi si disegnano */
const occhio = "IntersectionObserver" in window ? new IntersectionObserver(v => v.forEach(x => { if (x.isIntersecting) { x.target.classList.remove("nxm-attesa"); occhio.unobserve(x.target); } }), {rootMargin: "0px 0px -30px"}) : null;
const attendi = casa => { if (!occhio || fermo.matches) return; const v = [...casa.querySelectorAll(".co-barre,.co-liq,.nx-barre,.nx-stati")].filter(g => g.getBoundingClientRect().top > innerHeight - 30); v.forEach(g => { g.classList.add("nxm-attesa"); occhio.observe(g); }); };
/* «Questo mese» arriva dopo: la prima volta si disegna, se Oggi si aggiorna soltanto resta fermo */
const mese = new MutationObserver(() => { const q = $("nx-mese"); mese.disconnect(); if (!q) return; if ("nxmStesso" in pan.dataset) q.querySelectorAll(".nx-cifra").forEach(b => b.replaceWith(b.cloneNode(true))); else attendi(q); });
/* la sagoma sfuma mentre il contenuto sale: nessun lampo di pagina vuota */
function sfuma(nodi) {
  if (fermo.matches || !nodi.length) return; const q = pan.getBoundingClientRect(), v = document.createElement("div");
  v.className = "nxm-sagoma"; v.setAttribute("aria-hidden", "true"); v.inert = true; v.style.cssText = `left:${q.left + scrollX}px;top:${q.top + scrollY}px;width:${q.width}px`; v.append(...nodi); document.body.append(v);
  const a = anima(v, [{opacity: 1}, {opacity: 0}], {duration: 220, fill: "both"}); if (a) a.onfinish = () => v.remove(); setTimeout(() => v.remove(), 700);
}
/* rete lenta: con la sagoma il titolo è già quello della sezione scelta, non di quella di prima */
function titoloSubito() {
  const k = St.S.tab, b = nav.querySelector(`[data-tab="${CSS.escape(k)}"]`), h = document.querySelector(".nx-testa h1"), s = document.querySelector(".nx-testa p"); if (!b || !h || k === "oggi" || h.textContent === b.textContent.trim()) return;
  h.textContent = b.textContent.trim(); if (s) s.hidden = true; anima(h, [{opacity: 0}, {opacity: 1}], {duration: 220});
}
new MutationObserver(rs => {
  const via = rs.filter(r => r.addedNodes.length).flatMap(r => [...r.removedNodes]).filter(n => n.nodeType === 1);   /* solo i ridisegni interi, non i pezzi che i moduli aggiungono o tolgono */
  if (!via.length) return; if (pan.querySelector(":scope>.st-wait")) return prova(titoloSubito);
  const tab = pan.dataset.tab, f = scatto; scatto = null; const io = ++giro;
  if (tab !== sezione) {
    const da = posto(sezione), a = posto(tab), verso = sezione && a < da ? -1 : 1; sezione = tab; delete pan.dataset.nxmStesso;
    const sagome = via.filter(n => n.classList.contains("st-scheletro"));
    requestAnimationFrame(() => { if (io !== giro) return; prova(() => ritma(verso)); prova(() => sfuma(sagome)); prova(() => attendi(pan)); });   /* prima del primo disegno, con la pagina già calcolata una volta sola */
  } else {
    pan.dataset.nxmStesso = "";
    /* «Fai subito» è lo stesso di prima: si rimette subito (altrimenti sparisce un attimo e la pagina salta) */
    const subito = tab === "oggi" && !document.querySelector(".sm-modifica") && !(ultimo && performance.now() - ultimo.t < 5000 && Object.keys(ultimo.b.dataset).some(k => /^sm/.test(k))) && via.find(n => n.matches(".pg-subito")); if (subito && !pan.querySelector(".pg-subito")) pan.prepend(subito);
    const vecchio = via.map(n => n.querySelector("#nx-m-inc")).find(Boolean), m = $("nx-m-inc"); if (vecchio && m && !vecchio.querySelector(".nx-osso")) m.replaceChildren(...vecchio.childNodes);
    const vm = via.map(n => n.querySelector("#nx-mese")).find(Boolean), q = $("nx-mese"); if (vm && q && !vm.querySelector(".nx-osso")) q.replaceChildren(...vm.childNodes);
    if (f && f.tab === tab && performance.now() - f.t < 5000) requestAnimationFrame(t => { if (io !== giro) return; const attesa = daFatto ? Math.max(0, Math.min(300, 340 - (performance.now() - daFatto))) : 0; daFatto = 0; prova(() => scorri(f, attesa));
      const h = pan.offsetHeight; setTimeout(() => { if (io === giro && Math.abs(pan.offsetHeight - h) > 1) prova(() => scorri(f, attesa)); }, 0); });   /* studio_passaggi aggiunge i suoi tasti un attimo dopo: si riparte dalla stessa foto */
  }
  if ($("nx-mese")) { mese.disconnect(); mese.observe($("nx-mese"), {childList: true}); }
}).observe(pan, {childList: true});
/* ricerca dentro la sezione: le righe che restano si avvicinano (dopo che chi filtra ha nascosto le altre) */
let batte = 0;
document.addEventListener("input", e => { if (batte || fermo.matches || !pan.contains(e.target) || !/^(search|text)$/.test(e.target.type)) return;
  const f = prova(() => foto(true)); if (!f || !f.righe.size) return; const g = giro; batte = requestAnimationFrame(() => { batte = 0; if (g === giro) prova(() => { const p = [...f.righe.values()].some(x => x.el.isConnected && !x.el.getClientRects().length) || pan.querySelectorAll(RIGHE).length !== f.righe.size; if (p) scorri(f, 0); }); }); }, true);

/* ---------- tocchi: da dove parte la finestra, spunta sul «fatto» ---------- */
const ORIGINE = ".nx-sch,.nx-ev,.nx-foto,.st-btn,.pg-g,.st-chip,.sa-card,.st-riga.st-click,[data-lavoro],[data-crm-cliente]";
let tocco = null, attesaT = 0, ultimo = null;
const torna = b => { b.classList.remove("nxm-fatto"); const r = b.closest(".nxm-spenta"); if (r) r.classList.remove("nxm-spenta"); };
const lascia = () => { clearTimeout(attesaT); document.querySelectorAll(".nxm-attende").forEach(x => x.classList.remove("nxm-attende")); };
const spunta = (b, i) => { b.style.setProperty("--nxm-i", i * 45 + "ms"); b.classList.add("nxm-fatto"); const r = b.closest(".st-riga"); if (r) r.classList.add("nxm-spenta"); setTimeout(() => b.isConnected && torna(b), 4000); };   /* se il server non la toglie, torna com'era */
document.addEventListener("click", e => {
  const t = e.target.closest ? e.target : null; if (!t) return;
  const el = t.closest(ORIGINE), b = t.closest("button"); lascia(); tocco = el && !dlg.contains(el) ? {el, k: chiave(el), t: performance.now()} : null;
  if (b) ultimo = {b, t: performance.now()};
  if (el && !b && tocco) attesaT = setTimeout(() => { el.classList.add("nxm-attende"); attesaT = setTimeout(lascia, 6000); }, 160);   /* rete lenta: la riga toccata si vede */
  if (pan.contains(t) || dlg.contains(t)) prova(() => { scatto = foto(false); });
  if (b && b.matches("[data-letto],[data-app-fatto]") && pan.contains(b)) { daFatto = performance.now(); spunta(b, 0); }
  if (b && "pgTutti" in b.dataset) { daFatto = performance.now(); [...pan.querySelectorAll(".nx-fatto[data-letto]")].slice(0, 8).forEach(spunta); }
  if (b && b.dataset.gr && !tel.matches) gruppo();
}, true);

/* ---------- la finestra si apre dalla cosa toccata e ci torna ---------- */
let origine = null;
const inVista = q => q && q.width > 8 && q.height > 8 && q.bottom > 0 && q.top < innerHeight && q.right > 0 && q.left < innerWidth;
const molla = (t, w) => { const z = .86, d = w * Math.sqrt(1 - z * z); return 1 - Math.exp(-z * w * t) * (Math.cos(d * t) + z * w / d * Math.sin(d * t)); };
/* il guscio va dalla misura A alla misura B; il contenuto corregge la scala, così cresce intero e le scritte non si schiacciano mai */
function passi(A, B, casa, ms, w, apre) {
  const fuori = [], dentro = [], N = 24, fine = molla(ms / 1000, w);
  for (let i = 0; i <= N; i++) { const t = i / N, p = i === N ? 1 : molla(t * ms / 1000, w) / fine, m = (a, b) => a + (b - a) * p;
    const l = Math.max(8, m(A.width, B.width)), h = Math.max(8, m(A.height, B.height)), sx = l / casa.width, sy = h / casa.height, k = Math.min(1, Math.max(.45, sx));
    fuori.push({offset: t, opacity: apre ? Math.min(1, .2 + t * 8) : Math.min(1, (1 - t) * 2.6), transform: `translate(${m(A.left, B.left) - casa.left}px,${m(A.top, B.top) - casa.top}px) scale(${sx},${sy})`});
    dentro.push({offset: t, opacity: apre ? Math.max(0, Math.min(1, (t - .1) * 3)) : Math.max(0, 1 - t * 3), transform: `translateX(${(l - casa.width * k) / 2 / sx}px) scale(${k / sx},${k / sy})`}); }
  return {fuori, dentro};
}
if (dlg && dlg.showModal) {
  dlg.showModal = function () {
    const o = tocco && performance.now() - tocco.t < 6000 && !tel.matches && !fermo.matches && tocco.el.isConnected ? tocco : null, A = o && o.el.getBoundingClientRect(), si = !!o && inVista(A);
    lascia(); origine = si ? o : null; this.classList.toggle("nxm-apre", si); HTMLDialogElement.prototype.showModal.call(this); if (!si) return;
    prova(() => { const B = this.getBoundingClientRect(), {fuori, dentro} = passi(A, B, B, 440, 15, true), i = this.querySelector(".in"); this.classList.add("nxm-morfo");
      const a = anima(this, fuori, {duration: 440, easing: "linear"}); anima(i, dentro, {duration: 440, easing: "linear"}); const via = () => this.classList.remove("nxm-morfo"); if (a) a.onfinish = a.oncancel = via; else via(); setTimeout(via, 700); });
  };
}
/* studio.js, quando si chiude, lascia una copia muta che esce (st3Fantasma): le si cambia solo la strada */
new MutationObserver(rs => { for (const r of rs) for (const g of r.addedNodes) { if (g.nodeType !== 1 || !g.classList.contains("st3-fantasma")) continue;
  if (g.classList.contains("st-dlg")) { const veri = dlg.querySelectorAll("*"), copie = g.querySelectorAll("*"); if (veri.length === copie.length) veri.forEach((v, i) => { if (v.hidden) copie[i].style.display = "none"; }); }   /* la copia toglie «hidden»: ciò che era nascosto resta nascosto */
  if (fermo.matches) continue;
  const a = g.getAnimations().find(x => !css(x)); if (!a) continue;
  if (g.classList.contains("st-altro")) { const veri = document.querySelectorAll("#st-altro button"); g.querySelectorAll("button").forEach((b, i) => veri[i] && b.style.setProperty("--ic", getComputedStyle(veri[i]).getPropertyValue("--ic")));   /* la copia perde data-tab: l'icona si ridà a mano */
    a.effect.setKeyframes([{opacity: 1}, {opacity: 1}]); a.effect.updateTiming({duration: 240}); anima(g.querySelector(".st-altro-in"), [{transform: "none"}, {transform: "translateY(100%)"}], {duration: 240, easing: "cubic-bezier(.4,0,.8,.6)", fill: "both"}); }
  if (g.classList.contains("st-dlg") && origine && !tel.matches) prova(() => {
    const el = origine.el.isConnected ? origine.el : origine.k && [...pan.querySelectorAll(RIGHE)].find(x => chiave(x) === origine.k), B = el && el.getBoundingClientRect(); origine = null; if (!inVista(B)) return;
    const A = {left: parseFloat(g.style.left), top: parseFloat(g.style.top), width: parseFloat(g.style.width), height: parseFloat(g.style.height)}, {fuori, dentro} = passi(A, B, A, 300, 21, false);
    g.classList.add("nxm-morfo"); a.effect.setKeyframes(fuori); a.effect.updateTiming({duration: 300, easing: "linear"}); anima(g.querySelector(".in"), dentro, {duration: 300, easing: "linear", fill: "both"});
    anima(el, [{scale: ".975"}, {scale: "1"}], {delay: 190, duration: 320, easing: MOLLA, fill: "none"}); });
} }).observe(document.body, {childList: true});

/* ---------- tasti: fatto o no, quando lo dice l'avviso ---------- */
const avv = $("st-toast"); let okT = 0;
if (avv) new MutationObserver(() => { const tipo = avv.dataset.tipo, u = ultimo; if (avv.hidden || !tipo || !u || performance.now() - u.t > 15000) return; ultimo = null; lascia();
  setTimeout(() => { const b = u.b; if (!b.isConnected || !b.offsetWidth) return; torna(b);
    if (tipo === "errore") anima(b, [0, -5, 4, -3, 2, 0].map(x => ({translate: x + "px 0"})), {duration: 340, easing: "ease-out", fill: "none"});
    else if (b.matches(".st-btn")) { b.classList.add("nxm-ok"); clearTimeout(okT); okT = setTimeout(() => b.classList.remove("nxm-ok"), 1100); } }, 30);
}).observe(avv, {childList: true, attributes: true, attributeFilter: ["hidden", "data-tipo"]});

/* ---------- campanella: suona solo quando gli avvisi aumentano (non all'avvio) ---------- */
const conto = $("st-avvisi-n"), camp = $("st-avvisi-btn"); let quanti = -1;
if (conto && camp) new MutationObserver(() => { const v = conto.hidden ? 0 : Number(conto.textContent) || 0, su = quanti >= 0 && v > quanti; quanti = v; if (!su) return;
  anima(camp.querySelector("svg") || camp.firstElementChild, [0, 16, -13, 10, -7, 4, 0].map(x => ({rotate: x + "deg"})), {duration: 580, easing: "ease-in-out", fill: "none"});
}).observe(conto, {childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ["hidden"]});

/* ---------- gruppi della colonna: si aprono e si chiudono scorrendo ---------- */
function gruppo() {
  if (fermo.matches) return; const v = [...nav.querySelectorAll("button")], p = new Map(v.map(b => [b, b.offsetParent ? b.offsetTop : null]));
  requestAnimationFrame(() => { let n = 0; const q = v.map(b => [b, p.get(b), b.offsetParent ? b.offsetTop : null]);
    for (const [b, da, a] of q) { if (a == null) continue; if (da == null) anima(b, [{opacity: 0, transform: "translateY(-8px)"}, {opacity: 1, transform: "none"}], {delay: n++ * 22, duration: 300}); else if (da !== a) anima(b, [{transform: `translateY(${da - a}px)`}, {transform: "none"}], {duration: 340}); } });
}
})();
