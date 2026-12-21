/* Skovo Studio, aspetto nuovo: il PALCO. Quando Jarvis fa una cosa lo schermo la mostra mentre succede.
   Ogni strumento di Jarvis (out.passi) ha la sua scena: StudioPalco.registra("nome altro_nome", async c => {...}).
   Regole: si disegna solo ciò che il server ha risposto (mai «fatto» prima che lo sia); una scena che si rompe non ferma
   niente (si legge la risposta e basta); si chiude con ✕, Esc, un cambio di sezione o da sola; movimento ridotto = tutto fermo.
   c = {scena, dati, out, domanda, vivo(), el, muovi, aspetta, scrivi, conta, spinta, timbro, graffetta, ic, esc} */
(() => {
"use strict";
const St = window.Studio, Jv = window.Jarvis, Nx = window.StudioNuovo;
if (!St || !Jv || !Nx || !document.documentElement.classList.contains("nx")) return;
const {esc, num, eur, S} = St, {ic} = Nx, L = x => Array.isArray(x) ? x : [], $ = id => document.getElementById(id);
const fermo = matchMedia("(prefers-reduced-motion: reduce)"), tel = matchMedia("(max-width: 979px)");
const MOLLA = "cubic-bezier(.3,1.35,.45,1)", ESCE = "cubic-bezier(.2,.8,.2,1)", ENTRA = "cubic-bezier(.5,0,.75,.3)";
const SCENE = new Map();
const palco = document.createElement("section"); palco.id = "palco"; palco.className = "nxp"; palco.hidden = true; palco.setAttribute("aria-label", "Jarvis al lavoro");
palco.innerHTML = `<div class="nxp-lui"><div class="nxp-volto"><canvas aria-hidden="true"></canvas></div><p class="nxp-dom"></p><h2 class="nxp-dice" aria-live="polite"></h2><div class="nxp-tasti"></div></div><div class="nxp-scena"></div><button type="button" class="nxp-x" aria-label="Chiudi">${ic("chiudi")}</button>`;
document.body.append(palco);
const lui = palco.querySelector(".nxp-lui"), scena = palco.querySelector(".nxp-scena"), dice = palco.querySelector(".nxp-dice"), dom = palco.querySelector(".nxp-dom"), tasti = palco.querySelector(".nxp-tasti");
if (window.StudioVolto) window.StudioVolto.aggiungi(palco.querySelector("canvas"), () => !palco.hidden);
let giro = 0, timer = 0;

/* ---------- attrezzi delle scene ---------- */
const spinta = n => window.StudioVolto && window.StudioVolto.spinta(n);
const aspetta = ms => new Promise(r => setTimeout(r, fermo.matches ? 0 : ms));
function el(html, casa) { const t = document.createElement("template"); t.innerHTML = html.trim(); const n = t.content.firstElementChild; if (casa) casa.append(n); return n; }
/* muovi(elemento, fotogrammi, durata, {ritardo, curva, resta}) -> promessa */
function muovi(e, k, ms = 500, o = {}) {
  if (!e) return Promise.resolve(); if (fermo.matches || !e.animate) return Promise.resolve();
  const a = e.animate(k, {duration: ms, delay: o.ritardo || 0, easing: o.curva || ESCE, fill: o.resta ? "both" : "backwards", iterations: o.volte || 1, direction: o.verso || "normal"});
  return a.finished.catch(() => {});
}
const entra = (e, ms = 520, o = {}) => muovi(e, [{opacity: 0, transform: o.da || "translateY(26px) scale(.94)"}, {opacity: 1, transform: "none"}], ms, {curva: MOLLA, ...o});
/* lettere una dopo l'altra, come scritte in quel momento */
function scrivi(e, testo, passo = 26, ritardo = 0) {
  testo = String(testo ?? ""); e.setAttribute("aria-label", testo); if (fermo.matches || testo.length > 140) { e.textContent = testo; return Promise.resolve(); }
  e.innerHTML = testo.split(/(\s+)/).map(p => p.trim() ? `<span class="nxp-p">${[...p].map(x => `<i>${esc(x)}</i>`).join("")}</span>` : " ").join("");
  const l = e.querySelectorAll("i"); l.forEach((x, i) => muovi(x, [{opacity: 0, transform: "translateY(.35em) rotate(6deg)"}, {opacity: 1, transform: "none"}], 260, {ritardo: ritardo + i * passo}));
  return aspetta(ritardo + l.length * passo + 120);
}
function conta(e, da, a, ms = 900, fmt = num) {
  if (fermo.matches || !isFinite(a)) { e.textContent = fmt(a); return Promise.resolve(); } const t0 = performance.now();
  return new Promise(r => { const f = t => { const k = Math.min(1, (t - t0) / ms), q = 1 - Math.pow(1 - k, 4); e.textContent = fmt(Math.round(da + (a - da) * q)); k < 1 && e.isConnected ? requestAnimationFrame(f) : (e.textContent = fmt(a), r()); }; requestAnimationFrame(f); });
}
/* cifra che gira come i tabelloni di una volta */
function tabellone(e, testo) {
  e.innerHTML = [...String(testo)].map(x => `<span class="nxp-cif">${esc(x)}</span>`).join(""); if (fermo.matches) return Promise.resolve();
  [...e.children].forEach((x, i) => { const v = x.textContent; if (!/\d/.test(v)) return entra(x, 300, {ritardo: i * 60}); const giri = 4 + i * 2; let n = 0;
    const f = () => { n++; x.textContent = n >= giri ? v : String((+v + giri - n) % 10); muovi(x, [{transform: "rotateX(80deg)", opacity: .2}, {transform: "none", opacity: 1}], 90); if (n < giri) setTimeout(f, 62); }; f(); });
  return aspetta(4 * 62 + e.children.length * 124 + 120);
}
/* timbro: cala, batte, il foglio sobbalza, onda e scintille */
async function timbro(casa, testo, cl = "") {
  const t = el(`<div class="nxp-timbro ${cl}"><svg viewBox="0 0 24 24" aria-hidden="true"><path pathLength="1" d="M4.500 12.800l4.800 4.700L19.500 6.800"/></svg><b>${esc(testo)}</b></div>`, casa);
  await muovi(t, [{opacity: 0, transform: "scale(2.6) rotate(8deg)"}, {opacity: 1, transform: "scale(.93) rotate(-4deg)", offset: .8}, {transform: "scale(1) rotate(-4deg)"}], 420, {curva: "cubic-bezier(.6,0,.4,1)"});
  spinta(1); muovi(casa, [{transform: "translateY(5px) scale(.992)"}, {transform: "none"}], 420, {curva: MOLLA});
  const r = t.getBoundingClientRect(), q = scena.getBoundingClientRect(); scintille(r.left - q.left + r.width / 2, r.top - q.top + r.height / 2);
}
function scintille(x, y, n = 18) {
  if (fermo.matches) return; const o = el(`<i class="nxp-onda" style="left:${x}px;top:${y}px"></i>`, scena); muovi(o, [{opacity: .55, transform: "scale(.3)"}, {opacity: 0, transform: "scale(3.4)"}], 720).then(() => o.remove());
  for (let i = 0; i < n; i++) { const a = i / n * 6.28 + (i % 3) * .2, d = 70 + (i * 47) % 80, p = el(`<i class="nxp-sc c${i % 4}" style="left:${x}px;top:${y}px"></i>`, scena);
    muovi(p, [{opacity: 1, transform: "translate(0,0) scale(1)"}, {opacity: 1, transform: `translate(${Math.cos(a) * d}px,${Math.sin(a) * d}px) scale(1)`, offset: .55}, {opacity: 0, transform: `translate(${Math.cos(a) * d * 1.15}px,${Math.sin(a) * d + 46}px) scale(.3)`}], 820 + (i % 5) * 60).then(() => p.remove()); }
}
/* la graffetta: un pezzo passa dietro il foglio, uno davanti; scivola giù, stringe, e il foglio risponde */
const CLIP = "M17 9v27a7 7 0 0 1-14 0V11a10 10 0 0 1 20 0v29a13 13 0 0 1-26 0V16";
function graffetta(foglio, lato = 34) {
  const mk = cl => `<svg class="nxp-clip ${cl}" viewBox="-5 -1 30 56" style="left:${lato}px" aria-hidden="true"><path d="${CLIP}"/></svg>`;
  const d = el(mk("dietro"), foglio), v = el(mk("davanti"), foglio); foglio.classList.add("con-clip");
  const k = [{opacity: 0, transform: "translate(60px,-190px) rotate(46deg)"}, {opacity: 1, transform: "translate(14px,-84px) rotate(-14deg)", offset: .5}, {opacity: 1, transform: "translate(0,-44px) rotate(-7deg)", offset: .68}, {opacity: 1, transform: "rotate(-7deg)"}];
  muovi(d, k, 760, {curva: "cubic-bezier(.4,0,.3,1)"}); return muovi(v, k, 760, {curva: "cubic-bezier(.4,0,.3,1)"}).then(() => { spinta(.6); return muovi(foglio, [{transform: "none"}, {transform: "rotate(-1.6deg) translateY(4px)"}, {transform: "none"}], 420, {curva: MOLLA}); });
}

/* ---------- apertura, risposta, chiusura ---------- */
const vivo = n => n === giro && !palco.hidden;
function parole(e, t) {
  e.textContent = t; if (fermo.matches || !t || t.length > 220) return; e.innerHTML = t.split(/(\s+)/).map(x => x.trim() ? `<span>${esc(x)}</span>` : " ").join("");
  [...e.children].forEach((x, i) => muovi(x, [{opacity: 0, transform: "translateY(14px)"}, {opacity: 1, transform: "none"}], 420, {ritardo: i * 42, curva: MOLLA}));
}
function apri(domanda) {
  if (S.fuori || document.querySelector("dialog[open]") || document.body.classList.contains("ch-su") || document.body.classList.contains("sm-modifica")) return false;
  giro++; clearTimeout(timer); const nuovo = palco.hidden; palco.hidden = false; document.body.classList.add("nxp-su"); palco.classList.remove("mostra", "esce", "finito", "lungo"); scena.innerHTML = ""; tasti.innerHTML = "";
  dom.textContent = domanda ? "«" + domanda.slice(0, 140) + "»" : ""; dice.textContent = "";
  if (nuovo) { muovi(palco, [{opacity: 0}, {opacity: 1}], 260); muovi(lui, [{opacity: 0, transform: "scale(.7)"}, {opacity: 1, transform: "none"}], 620, {curva: MOLLA}); }
  if (domanda) entra(dom, 480, {ritardo: 120}); spinta(1);
  return true;
}
function chiudi(perche) {
  if (palco.hidden || palco.classList.contains("esce")) return; giro++; clearTimeout(timer); palco.classList.add("esce"); document.body.classList.remove("nxp-su");
  const via = () => { palco.hidden = true; palco.classList.remove("esce", "mostra"); scena.innerHTML = ""; };
  if (S.azione && perche !== "deciso") Jv.vai("conferma", {perche: "palco chiuso: il sì resta in attesa"}); else if (Jv.foglio && !S.azione) Jv.vai("home", {foglio: false, perche: "palco chiuso"});
  if (fermo.matches) return via(); muovi(palco, [{opacity: 1, transform: "none"}, {opacity: 0, transform: "scale(1.02)"}], 260, {resta: false}).then(via);
}
const daSola = ms => { clearTimeout(timer); if (!ms) return; palco.style.setProperty("--fra", ms + "ms"); palco.classList.add("finito"); timer = setTimeout(() => chiudi("finito"), ms); };
palco.addEventListener("pointermove", () => { if (palco.classList.contains("finito")) { palco.classList.remove("finito"); clearTimeout(timer); timer = setTimeout(() => chiudi("finito"), 9000); } }, {passive: true});
palco.querySelector(".nxp-x").addEventListener("click", () => chiudi("x"));
addEventListener("keydown", e => { if (e.key === "Escape" && !palco.hidden && !document.querySelector("dialog[open]")) { e.stopPropagation(); chiudi("esc"); } }, true);
document.addEventListener("click", e => { if (!palco.hidden && !palco.contains(e.target) && e.target.closest && e.target.closest("[data-tab]")) chiudi("sezione"); }, true);
/* il sì e il no toccati qui: li raccoglie studio.js come sempre (data-conferma / data-annulla) */
palco.addEventListener("click", e => { const b = e.target.closest("[data-conferma],[data-annulla]"); if (!b) return; tasti.querySelectorAll("button").forEach(x => { x.disabled = true; });
  if (b.dataset.annulla) return setTimeout(() => chiudi("deciso"), 200);
  const f = scena.querySelector(".nxp-foglio"); if (f) muovi(f, [{transform: "none"}, {transform: "translateY(-10px) scale(1.02)"}, {transform: "none"}], 460, {curva: MOLLA}); parole(dice, "Lo faccio…"); });

function pensa(domanda) { if (!S.occupato || !apri(domanda)) return; dice.textContent = ""; }
async function mostra(out, opz) {
  out = out || {}; const n0 = palco.hidden; if (n0 && !apri(opz && opz.domanda)) return; const n = ++giro; clearTimeout(timer);
  const nomi = L(out.passi).filter(x => typeof x === "string"), esiti = L(out.scene).filter(x => x && x.tipo), auto = L(out.auto), testo = String(out.risposta || "").trim();
  const sch = out.schermo || {}; if (sch.tab) return chiudi("va alla sezione");                              /* «apri lo stock»: ci si va e basta */
  const coda = [];
  if (auto.length) coda.push([SCENE.get("@auto"), {auto}]);
  for (const s of esiti) { const f = SCENE.get(s.nome || s.tipo) || SCENE.get("@" + s.tipo); if (f) coda.push([f, s]); }
  if (!coda.length && !out.azione) for (const k of [...new Set(nomi)].reverse()) { const f = SCENE.get(k); if (f) { coda.push([f, {nome: k}]); break; } }
  if (out.azione) coda.push([SCENE.get("@conferma"), out.azione]);
  if (!coda.length) { if (testo.length > 260 || L(sch.riquadri).length) { chiudi("testo lungo"); Jv.vai("chat", {foglio: true, perche: "risposta lunga"}); return; } coda.push([SCENE.get("@parola"), {testo}]); }
  const intera = coda.some(x => x[0] !== SCENE.get("@parola")); palco.classList.toggle("mostra", intera); await aspetta(intera ? 260 : 60); if (!vivo(n)) return;
  palco.classList.toggle("lungo", testo.length > 170); parole(dice, testo); let ferma = !!out.azione || !!auto.length;
  for (const [f, dati] of coda.slice(0, 4)) {
    if (!f) continue; if (scena.children.length) { await aspetta(700); if (!vivo(n)) return; await Promise.all([...scena.children].map(x => muovi(x, [{opacity: 1, transform: "none"}, {opacity: 0, transform: "translateX(-60px) scale(.9)"}], 300, {curva: ENTRA, resta: true}))); scena.innerHTML = ""; }
    try { const r = await f({scena, dati, out, domanda: opz && opz.domanda, vivo: () => vivo(n), el, muovi, entra, aspetta, scrivi, conta, tabellone, spinta, timbro, scintille, graffetta, ic, esc, num, eur, tasti, L, MOLLA, ESCE}); if (r === "ferma") ferma = true; }
    catch (e) { if (window.console) console.warn("palco", e); }
    if (!vivo(n)) return;
  }
  if (!ferma) daSola(Math.min(9000, 3200 + testo.length * 38));
}

/* ---------- aggancio: domanda che parte, risposta che arriva (scritta, detta, o dopo un «sì») ---------- */
const mrPrima = window.mostraRisposta;
if (typeof mrPrima === "function") window.mostraRisposta = function (out, opz) { const r = mrPrima.apply(this, arguments); try { mostra(out, opz && typeof opz === "object" ? opz : {}); } catch (e) {} return r; };
let ultimaVoce = "";
Jv.quando((ora, prima) => { if (ora.voce === "pensa" && prima.voce !== "pensa" && S.occupato) { const m = [...document.querySelectorAll("#st-chat .st-msg.io")].pop(); setTimeout(() => { const u = [...document.querySelectorAll("#st-chat .st-msg.io")].pop() || m; ultimaVoce = u ? u.textContent.trim() : ""; pensa(ultimaVoce); }, 0); } });
window.StudioPalco = {registra: (nomi, f) => nomi.trim().split(/\s+/).forEach(k => SCENE.set(k, f)), mostra, apri, chiudi, scene: SCENE, el, muovi, entra, aspetta, scrivi, conta, tabellone, timbro, graffetta, scintille, spinta};

/* ========== SCENE ========== */
/* risposta semplice: le parole di Jarvis bastano */
SCENE.set("@parola", async () => {});

/* da confermare: il foglio arriva, le righe si scrivono, i due tasti aspettano */
SCENE.set("@conferma", async c => {
  const az = c.dati, passi = c.L(az.passi).length > 1 ? c.L(az.passi) : [az.riassunto];
  const f = c.el(`<article class="nxp-foglio nxp-da"><header>${c.ic("regola")}<span>Da confermare</span></header><ol></ol><div class="nxp-riga-firma"><i></i><small>il tuo sì</small></div></article>`, c.scena);
  await c.muovi(f, [{opacity: 0, transform: "translateY(120%) rotate(9deg)"}, {opacity: 1, transform: "none"}], 760, {curva: c.MOLLA}); if (!c.vivo()) return;
  c.graffetta(f); await c.aspetta(420);
  for (const p of passi.slice(0, 6)) { if (!c.vivo()) return; const li = c.el("<li></li>", f.querySelector("ol")); await c.scrivi(li, p, passi.length > 2 ? 9 : 15); }
  c.muovi(f.querySelector(".nxp-riga-firma i"), [{transform: "scaleX(0)"}, {transform: "none"}], 500);
  tasti.innerHTML = `<button type="button" class="st-btn" data-conferma="${esc(az.id)}">${ic("spunta")}Sì, ${passi.length > 1 ? "fai tutto" : "fallo"}</button><button type="button" class="st-btn leggero" data-annulla="${esc(az.id)}">No, lascia stare</button>`;
  [...tasti.children].forEach((b, i) => c.entra(b, 520, {ritardo: i * 90})); return "ferma";
});

/* appuntamento: calendario che si apre, il giorno si illumina, il foglietto esce da lì, si compila, graffetta e timbro */
const GIORNI = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"], MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"];
function leggiQuando(t) {
  t = String(t || ""); let m = /(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}:\d{2}))?/.exec(t), d, ora = "";
  if (m) { d = new Date(+m[1], +m[2] - 1, +m[3]); ora = m[4] || ""; }
  else if ((m = /(\d{1,2})\/(\d{1,2})(?:\/(\d{4}))?(?:\D+(\d{1,2}[:.]\d{2}))?/.exec(t))) { const o = new Date(); d = new Date(m[3] ? +m[3] : o.getFullYear(), +m[2] - 1, +m[1]); if (!m[3] && d < new Date(o.getFullYear(), o.getMonth(), o.getDate() - 60)) d.setFullYear(o.getFullYear() + 1); ora = (m[4] || "").replace(".", ":").padStart(m[4] ? 5 : 0, "0"); }
  return d && !isNaN(d) ? {d, ora} : null;
}
async function calendario(c, q) {
  const primo = new Date(q.d.getFullYear(), q.d.getMonth(), 1), vuoti = (primo.getDay() + 6) % 7, gg = new Date(q.d.getFullYear(), q.d.getMonth() + 1, 0).getDate(), oggi = new Date(), stesso = oggi.getMonth() === q.d.getMonth() && oggi.getFullYear() === q.d.getFullYear();
  const cal = c.el(`<div class="nxp-cal"><div class="nxp-anelli">${"<i></i>".repeat(8)}</div><header><b>${MESI[q.d.getMonth()]}</b><span>${q.d.getFullYear()}</span></header><div class="nxp-sett">${GIORNI.map(g => `<small>${g}</small>`).join("")}</div>
    <div class="nxp-gg">${"<span></span>".repeat(vuoti)}${[...Array(gg)].map((_, i) => `<span data-g="${i + 1}" class="${stesso && i + 1 === oggi.getDate() ? "oggi" : ""} ${stesso && i + 1 < oggi.getDate() ? "ieri" : ""}">${i + 1}</span>`).join("")}</div></div>`, c.scena);
  const cas = [...cal.querySelectorAll("[data-g]")];
  c.muovi(cal, [{opacity: 0, transform: "perspective(1200px) rotateX(-88deg)"}, {opacity: 1, transform: "perspective(1200px) rotateX(14deg)", offset: .7}, {transform: "none"}], 820, {curva: "cubic-bezier(.3,.7,.3,1)"});
  cal.querySelectorAll(".nxp-anelli i").forEach((a, i) => c.muovi(a, [{transform: "translateY(-30px)", opacity: 0}, {transform: "none", opacity: 1}], 380, {ritardo: 260 + i * 34, curva: c.MOLLA}));
  cas.forEach((x, i) => c.muovi(x, [{opacity: 0, transform: "scale(.3)"}, {opacity: x.classList.contains("ieri") ? .35 : 1, transform: "none"}], 340, {ritardo: 380 + i * 16, curva: c.MOLLA}));
  await c.aspetta(1050); if (!c.vivo()) return null;
  /* la luce salta di giorno in giorno fino a quello giusto */
  const fine = q.d.getDate(), da = stesso && oggi.getDate() < fine ? oggi.getDate() : 1, via = [...new Set([da, ...[...Array(5)].map((_, i) => Math.round(da + (fine - da) * (i + 1) / 6)), fine])], luce = c.el('<i class="nxp-luce"></i>', cal.querySelector(".nxp-gg"));
  let px = null; for (const g of via) { const x = cas[g - 1]; if (!x || !c.vivo()) return null; const n = `translate(${x.offsetLeft}px,${x.offsetTop}px)`; luce.style.width = x.offsetWidth + "px"; luce.style.height = x.offsetHeight + "px"; luce.style.transform = n; if (px) await c.muovi(luce, [{transform: px}, {transform: n}], g === fine ? 260 : 96, {curva: g === fine ? c.MOLLA : "linear"}); px = n; }
  const scelto = cas[fine - 1]; scelto.classList.add("scelto"); c.spinta(.7); cas.forEach(x => { if (x !== scelto) x.classList.add("via"); });
  await c.muovi(luce, [{transform: px + " scale(1)"}, {transform: px + " scale(1.5)"}, {transform: px + " scale(1.12)"}], 460, {curva: c.MOLLA}); return {cal, scelto};
}
function targaDi(t) { const m = /\b([A-Z]{2})\s?(\d{3})\s?([A-Z]{2})\b/.exec(String(t || "").toUpperCase()); return m ? m.slice(1).join(" ") : ""; }
async function appuntamento(c) {
  const d = c.dati, q = leggiQuando(d.nuovo_orario || d.quando || d.quando_frase), tolto = !!d.annullato, titolo = d.titolo || d.annullato || d.fatto || d.testo || d.frase || "Appuntamento";
  let r = null; if (q) { r = await calendario(c, q); if (!c.vivo()) return; }
  const veicolo = String(d.veicolo || ""), targa = targaDi(veicolo), auto = veicolo.replace(/\b[A-Z]{2}\s?\d{3}\s?[A-Z]{2}\b/i, "").trim();
  const f = c.el(`<article class="nxp-foglio nxp-app"><div class="nxp-quando"><b class="nxp-ora"></b><span></span></div><h3></h3><div class="nxp-righe"></div></article>`, c.scena);
  if (r) { /* il foglietto nasce dal giorno scelto; il calendario si fa da parte */
    r.cal.classList.add("dietro"); c.muovi(r.cal, [{transform: "none", opacity: 1}, {transform: "translate(-9%,-7%) scale(.8) rotate(-5deg)", opacity: .5}], 720, {resta: true});
    const a = r.scelto.getBoundingClientRect(), b = f.getBoundingClientRect(); await c.muovi(f, [{opacity: .2, transform: `translate(${a.left + a.width / 2 - b.left - b.width / 2}px,${a.top + a.height / 2 - b.top - b.height / 2}px) scale(.08) rotate(-24deg)`}, {opacity: 1, transform: "translateY(-34px) scale(1.04) rotate(3deg)", offset: .62}, {opacity: 1, transform: "none"}], 860, {curva: "cubic-bezier(.35,.1,.25,1)"}); }
  else await c.entra(f, 620, {da: "translateY(90px) rotate(6deg) scale(.9)"});
  if (!c.vivo()) return; const g = f.querySelector(".nxp-quando span"), o = f.querySelector(".nxp-ora");
  if (q) { g.textContent = q.d.toLocaleDateString("it-IT", {weekday: "long", day: "numeric", month: "long"}); c.entra(g, 420, {da: "translateX(-20px)"}); if (q.ora) await c.tabellone(o, q.ora); else o.remove(); }
  else { o.remove(); g.textContent = d.quando || d.quando_frase || ""; }
  if (!c.vivo()) return; await c.scrivi(f.querySelector("h3"), titolo, 22);
  const righe = f.querySelector(".nxp-righe"), agg = async (icona, html) => { if (!c.vivo()) return; const x = c.el(`<div>${c.ic(icona)}<span>${html}</span></div>`, righe); c.muovi(x.firstElementChild, [{transform: "scale(0) rotate(-90deg)"}, {transform: "none"}], 420, {curva: c.MOLLA}); await c.entra(x, 400, {da: "translateX(46px)"}); };
  if (d.cliente) await agg("crm", esc(d.cliente)); if (auto) await agg("stock", esc(auto));
  if (targa && c.vivo()) { const t = c.el(`<div class="nxp-targa"><i>I</i><b>${esc(targa)}</b><i></i></div>`, righe); await c.muovi(t, [{opacity: 0, transform: "translateY(-120px) rotate(-10deg)"}, {opacity: 1, transform: "translateY(0) rotate(2deg)", offset: .6}, {transform: "translateY(-9px) rotate(-1deg)", offset: .8}, {transform: "none"}], 640, {curva: "ease-in"}); }
  if (d.ripeti) await agg("orologio", esc(d.ripeti)); if (d.notifica) await agg("notifiche", esc(String(d.notifica))); if (d.attenzione) await agg("attenzione", esc(d.attenzione));
  if (!c.vivo()) return; await c.graffetta(f); if (!c.vivo()) return;
  await c.timbro(f, tolto ? "Annullato" : d.fatto ? "Completato" : /^promemoria/.test(d.tipo || "") ? "Te lo ricordo" : d.nuovo_orario ? "Spostato" : "Fissato", tolto ? "rosso" : "");
}
for (const k of ["crea_appuntamento", "sposta_appuntamento", "fissa_visita", "promemoria"]) SCENE.set("@" + k, appuntamento);

/* auto: Jarvis si sposta e le macchine gli scorrono accanto, una alla volta, con i numeri che si riempiono */
SCENE.set("@auto", async c => {
  const a = c.L(c.dati.auto).slice(0, 10), box = c.el(`<div class="nxp-auto"><div class="nxp-strada"><i></i></div><div class="nxp-pista"></div><div class="nxp-giu"><button type="button" aria-label="Precedente">${c.ic("freccia")}</button><div class="nxp-min"></div><button type="button" aria-label="Successiva">${c.ic("freccia")}</button></div></div>`, c.scena), pista = box.querySelector(".nxp-pista"), min = box.querySelector(".nxp-min");
  const okFoto = u => /^(https:\/\/|data:image\/|\/(?![\\/]))/i.test(String(u || "")), maxKm = 200000;
  const carte = a.map((x, i) => { const g = x.guadagno_da ?? x.gain, n = c.el(`<article class="nxp-carta" data-i="${i}" tabindex="0"><div class="nxp-foto">${okFoto(x.foto) ? `<img src="${esc(x.foto)}" alt="" referrerpolicy="no-referrer">` : c.ic("stock")}<u></u>${x.nuova ? "<em>Nuova</em>" : ""}</div>
      <div class="nxp-dati"><h3>${esc(x.nome || "Auto")}</h3><p>${esc([x.anno, x.zona].filter(Boolean).join(" · "))}</p><div class="nxp-num"><div><small>Prezzo</small><b data-v="${esc(x.prezzo ?? "")}">${eur(x.prezzo)}</b></div>${g != null && isFinite(g) ? `<div class="g"><small>Margine stimato</small><b data-v="${esc(g)}" data-piu>+${eur(g)}</b></div>` : ""}</div>
      ${x.km != null ? `<div class="nxp-km"><span>${num(x.km)} km</span><i><u style="--w:${Math.min(1, x.km / maxKm)}"></u></i></div>` : ""}</div></article>`, pista);
    const m = c.el(`<button type="button" data-i="${i}" aria-label="${esc(x.nome || "Auto")}"></button>`, min); return {n, m, x}; });
  let ora = -1, mano = false;
  const posa = (i, primo) => { if (i === ora || !carte[i]) return; const avanti = i > ora; ora = i;
    carte.forEach((k, j) => { const d = j - i, s = Math.sign(d), q = Math.abs(d); k.n.style.transform = d ? `translateX(${s < 0 ? -24 - (q - 1) * 8 : 58 + (q - 1) * 16}%) translateZ(${(s < 0 ? -300 : -180) * q}px) rotateY(${-s * 34}deg)` : "none"; k.n.style.opacity = q > 2 || d < -1 ? 0 : d < 0 ? .3 : d ? .5 : 1; k.n.style.zIndex = 20 - q; k.n.classList.toggle("qui", !d); k.m.classList.toggle("qui", !d); });
    const k = carte[i].n; c.muovi(box.querySelector(".nxp-strada i"), [{transform: "none"}, {transform: `translateX(${avanti ? -120 : 120}px)`}], 700); c.spinta(.55);
    const im = k.querySelector("img"); if (im) c.muovi(im, [{transform: `translateX(${avanti ? 16 : -16}%) scale(1.16)`}, {transform: "scale(1.02)"}], 1000); c.muovi(k.querySelector(".nxp-foto>u"), [{transform: "translateX(-130%) skewX(-18deg)"}, {transform: "translateX(330%) skewX(-18deg)"}], 900, {ritardo: 260});
    k.querySelectorAll("[data-v]").forEach((b, z) => { const v = Number(b.dataset.v); if (!b.dataset.v || !isFinite(v)) return; setTimeout(() => c.conta(b, 0, v, 800, y => ("piu" in b.dataset && y >= 0 ? "+" : "") + eur(y)), (primo ? 340 : 140) + z * 120); });
    c.muovi(k.querySelector(".nxp-km u"), [{transform: "scaleX(0)"}, {transform: "none"}], 900, {ritardo: 420}); const h = k.querySelector("h3"); c.muovi(h, [{opacity: 0, transform: "translateX(30px)"}, {opacity: 1, transform: "none"}], 420, {ritardo: 120}); };
  /* arrivano sfrecciando dalla strada */
  carte.forEach((k, i) => { k.n.style.opacity = 0; }); posa(0, true);
  carte.forEach((k, i) => c.muovi(k.n, [{opacity: 0, transform: `translateX(${170 + i * 40}%) translateZ(-60px) rotateY(-46deg) skewX(-7deg)`}, {opacity: +k.n.style.opacity, transform: k.n.style.transform === "none" ? "translateX(-5%) skewX(3deg)" : k.n.style.transform, offset: .78}, {opacity: +k.n.style.opacity, transform: k.n.style.transform}], 900 + i * 110, {ritardo: i * 90, curva: "cubic-bezier(.16,.8,.3,1)"}));
  const vai = (d, m) => { if (m) mano = true; posa((ora + d + carte.length) % carte.length); }, [p, s] = box.querySelectorAll(".nxp-giu>button"); p.onclick = () => vai(-1, true); s.onclick = () => vai(1, true); if (carte.length < 2) box.querySelector(".nxp-giu").hidden = true;
  min.addEventListener("click", e => { const b = e.target.closest("[data-i]"); if (b) { mano = true; posa(+b.dataset.i); } });
  const apriA = id => { chiudi("auto"); if (typeof mostraSchermo === "function") mostraSchermo({auto_aperta: id}); };
  pista.addEventListener("click", e => { const k = e.target.closest(".nxp-carta"); if (!k) return; if (+k.dataset.i !== ora) { mano = true; posa(+k.dataset.i); } else if (carte[ora].x.id != null) apriA(carte[ora].x.id); });
  let x0 = null; pista.addEventListener("pointerdown", e => { x0 = e.clientX; }); pista.addEventListener("pointerup", e => { if (x0 != null && Math.abs(e.clientX - x0) > 44) { vai(e.clientX < x0 ? 1 : -1, true); } x0 = null; });
  const chiave = e => { if (!c.vivo()) return removeEventListener("keydown", chiave); if (e.key === "ArrowRight") vai(1, true); if (e.key === "ArrowLeft") vai(-1, true); }; addEventListener("keydown", chiave);
  tasti.innerHTML = `<button type="button" class="st-btn">Apri questa</button>`; tasti.firstChild.onclick = () => apriA(carte[ora].x.id); c.entra(tasti.firstChild, 520, {ritardo: 900});
  (async () => { await c.aspetta(3400); while (c.vivo() && !mano && carte.length > 1 && !fermo.matches) { if (ora === carte.length - 1) { posa(0); break; } posa(ora + 1); await c.aspetta(3000); } })();
  return "ferma";
});
})();
