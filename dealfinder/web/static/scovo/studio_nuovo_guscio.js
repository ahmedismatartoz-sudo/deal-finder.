/* Skovo Studio, aspetto nuovo: il guscio (21/12 sera). Barra nera sottile con i sei gruppi, foglio grigio con i riquadri bianchi,
   dettagli neri, un solo colore (Jarvis). Le pagine si costruiscono: prima le sagome, poi scritte e numeri.
   Le sezioni restano i tasti di #st-tabs (Su misura li toglie, rinomina e riordina): qui si toccano quelli. */
(() => {
"use strict";
const St = window.Studio, Nx = window.StudioNuovo, $ = id => document.getElementById(id), nav = $("st-tabs"), pan = $("st-pannello");
if (!St || !Nx || !nav || !document.documentElement.classList.contains("nx")) return;
const {S, mem, esc, num, eur} = St, {ic} = Nx, L = x => Array.isArray(x) ? x.filter(y => y != null) : [], N = x => Number(x) || 0;
const fermo = matchMedia("(prefers-reduced-motion: reduce)"), tel = matchMedia("(max-width: 979px)"), MOLLA = "cubic-bezier(.3,1.35,.45,1)", ESCE = "cubic-bezier(.2,.8,.2,1)";
document.documentElement.classList.add("nxg"); document.documentElement.classList.remove("nxc-stretta");
const muovi = (e, k, ms, o = {}) => { if (!e || fermo.matches || !e.animate) return; e.animate(k, {duration: ms, delay: o.d || 0, easing: o.c || ESCE, fill: "backwards"}); };

/* ---------- barra nera ---------- */
const GR = [["oggi", "Oggi", "oggi"], ["officina", "Officina", "officina"], ["auto", "Auto", "stock"], ["clienti", "Clienti", "crm"], ["marketing", "Marketing", "social"], ["altro", "Altro", "su_misura"]];
const barra = document.createElement("nav"); barra.className = "nxg-barra"; barra.setAttribute("aria-label", "Gruppi di sezioni");
barra.innerHTML = `<button type="button" class="nxg-logo" data-g="oggi" aria-label="Skovo, torna a Oggi"><svg viewBox="0 0 26 26" aria-hidden="true"><path d="M10 7h11l-2 3H8zM8.500 11.500h11l-2 3h-11zM7 16h11l-2 3H5z"/></svg></button><div class="nxg-voci"><i class="nxg-palla"></i>${GR.map(([k, t, i]) => `<button type="button" data-g="${k}" aria-label="${t}">${ic(i)}</button>`).join("")}</div><button type="button" class="nxg-fondo" data-nxg="modifica" aria-label="Modifica la pagina">${ic("matita")}</button>`;
const targhetta = document.createElement("span"); targhetta.className = "nxg-nome"; targhetta.setAttribute("aria-hidden", "true"); const cornice = document.createElement("i"); cornice.className = "nxg-cornice"; cornice.setAttribute("aria-hidden", "true");
document.body.append(cornice, barra, targhetta);
const gruppo = k => St.gruppoDi ? St.gruppoDi(k) : "oggi", tastiDi = g => [...nav.querySelectorAll("button[data-tab]:not(.sm-via)")].filter(b => gruppo(b.dataset.tab) === g).sort((a, b) => N(a.style.getPropertyValue("--st-o")) - N(b.style.getPropertyValue("--st-o")));
let yPalla = null;
function segna() {
  const g = gruppo(S.tab), palla = barra.querySelector(".nxg-palla");
  barra.querySelectorAll(".nxg-voci button").forEach(b => { b.hidden = !tastiDi(b.dataset.g).length; b.setAttribute("aria-current", String(b.dataset.g === g)); if (b.dataset.g === g && b.offsetHeight) { const y = b.offsetTop; palla.style.transform = `translateY(${y}px)`; if (yPalla != null && yPalla !== y) muovi(palla, [{transform: `translateY(${yPalla}px)`}, {transform: `translateY(${(y * 3 + yPalla) / 4}px) scale(.8,1.25)`, offset: .45}, {transform: `translateY(${y}px)`}], 520, {c: MOLLA}); yPalla = y; } });
}
barra.addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return; if (b.dataset.nxg) { const m = $("sm-modifica-btn"); if (m) m.click(); return; }
  const g = b.dataset.g, tt = tastiDi(g), ultimo = mem.get("nxg.ultimo") || {}, t = g === "oggi" ? tt.find(x => x.dataset.tab === "oggi") : tt.find(x => x.dataset.tab === ultimo[g]) || tt[0]; if (t && t.dataset.tab !== S.tab) t.click(); else scrollTo({top: 0, behavior: "smooth"});
});
const mostraNome = b => { if (!b || tel.matches || !b.dataset.g || b.classList.contains("nxg-logo")) { targhetta.classList.remove("su"); return; } const r = b.getBoundingClientRect(); targhetta.textContent = b.getAttribute("aria-label"); targhetta.style.top = r.top + r.height / 2 + "px"; targhetta.style.left = r.right + 16 + "px"; targhetta.classList.add("su"); };
barra.addEventListener("pointerover", e => mostraNome(e.target.closest("button"))); barra.addEventListener("pointerleave", () => mostraNome()); barra.addEventListener("focusin", e => { if (e.target.matches(":focus-visible")) mostraNome(e.target); }); barra.addEventListener("focusout", () => mostraNome());
new MutationObserver(() => requestAnimationFrame(segna)).observe(nav, {childList: true}); addEventListener("resize", () => { yPalla = null; segna(); }); segna();

/* ---------- la pagina si costruisce: sagome vuote una dopo l'altra, poi il contenuto prende forma ---------- */
let costruita = "";
const sfoca = !tel.matches;
function parole(h, d = 0) { if (!h || fermo.matches) return; const t = h.textContent; if (!t || t.length > 60 || h.children.length) return; h.innerHTML = t.split(/(\s+)/).map(x => x.trim() ? `<span>${esc(x)}</span>` : " ").join(""); [...h.children].forEach((x, i) => { x.style.display = "inline-block"; muovi(x, [{opacity: 0, filter: sfoca ? "blur(12px)" : "none", transform: "translateX(-8px)"}, {opacity: 1, filter: "none", transform: "none"}], 380, {d: d + i * 45}); }); setTimeout(() => { if (h.isConnected && h.textContent === t) h.textContent = t; }, d + 1100); }
function costruisci() {
  if (fermo.matches || costruita === S.tab) return; costruita = S.tab;
  const u = mem.get("nxg.ultimo") || {}; u[gruppo(S.tab)] = S.tab; mem.set("nxg.ultimo", u);
  const vista = r => r.width > 40 && r.top < innerHeight && r.bottom > 0;
  const casse = [...document.querySelectorAll("#nxj-eroe:not([hidden]) :is(.nx-metrica,.nxj-centro), #st-pannello :is(.st-card:not(.nx-vista):not(.pg-subito),.nx-strip>*,.nx-colonna,.nx-sett,.nxs-col>*,.sa-card)")].filter(e => !e.classList.contains("nxj-dopo") && vista(e.getBoundingClientRect()) && !e.parentElement.closest(".st-card:not(.nx-vista),.nx-colonna")).slice(0, 14);
  casse.map(e => [e, e.getBoundingClientRect()]).sort((a, b) => (a[1].top - b[1].top) * 1.2 + (a[1].left - b[1].left) * .5).forEach(([e], i) => {
    const d = 20 + i * 34; e.getAnimations().forEach(a => { if (!(a instanceof CSSTransition)) a.cancel(); });
    muovi(e, [{opacity: 0, transform: "scale(.94,.88)"}, {opacity: 1, transform: "none"}], 340, {d, c: ESCE});
    [...e.children].slice(0, 9).forEach((x, j) => muovi(x, [{opacity: 0, filter: sfoca && x.offsetHeight < 80 ? "blur(7px)" : "none", transform: "translateY(7px)"}, {opacity: 1, filter: "none", transform: "none"}], 340, {d: d + 110 + j * 26})); });
  parole(document.querySelector(".nx-testa h1"), 40);
  document.querySelectorAll(".st-fratelli button").forEach((b, i) => muovi(b, [{opacity: 0, transform: "translateY(-8px)"}, {opacity: 1, transform: "none"}], 320, {d: 40 + i * 34}));
}
new MutationObserver(() => { if (!pan.querySelector(".st-wait") && !pan.hasAttribute("aria-busy")) requestAnimationFrame(() => requestAnimationFrame(costruisci)); }).observe(pan, {childList: true, attributes: true, attributeFilter: ["aria-busy"]});
new MutationObserver(() => { if (pan.dataset.tab !== costruita) costruita = ""; segna(); }).observe(pan, {attributes: true, attributeFilter: ["data-tab"]});
/* apertura: la barra scende, le icone si accendono una a una */
if (!fermo.matches) { muovi(barra, [{clipPath: "inset(0 0 100% 0 round 34px)"}, {clipPath: "inset(0 0 0% 0 round 34px)"}], 520, {d: 0, c: "cubic-bezier(.6,0,.2,1)"}); barra.querySelectorAll("button,.nxg-palla").forEach((b, i) => muovi(b, [{opacity: 0, transform: "scale(.4)"}, {opacity: 1, transform: b.className === "nxg-palla" ? b.style.transform || "none" : "none"}], 380, {d: 180 + i * 34, c: MOLLA})); }

/* ---------- i quattro riquadri di Oggi: un piccolo disegno coi dati veri sotto il numero ---------- */
const giorno = d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
const metti = (id, html) => { const m = $(id); if (!m || m.hidden) return; let v = m.querySelector(".nxg-viz"); if (!v) { v = document.createElement("div"); v.className = "nxg-viz"; v.setAttribute("aria-hidden", "true"); m.append(v); } if (v._h !== html) { v._h = html; v.innerHTML = html; } };
let giroD = 0;
async function disegni() {
  if (S.tab !== "oggi" || !$("nx-m-app")) return; const mio = ++giroD;
  const [ag, la, st, sc] = await Promise.all([typeof prendi === "function" ? prendi("agenda", "/api/studio/agenda?giorno=oggi&giorni=7").catch(() => null) : null, typeof prendi === "function" ? prendi("officina", "/api/studio/lavori").catch(() => null) : null, typeof prendi === "function" ? prendi("stock", "/api/studio/stock").catch(() => null) : null, S.nxgSc && Date.now() - S.nxgSc.t < 60000 ? S.nxgSc.d : St.api("/api/studio/crm/scadenze?periodo=settimana").then(d => { S.nxgSc = {t: Date.now(), d}; return d; }).catch(() => null)]);
  if (mio !== giroD || S.tab !== "oggi") return;
  if (ag) { const o = new Date(); metti("nx-m-app", `<div class="nxg-sett">${[...Array(6)].map((_, i) => { const d = new Date(o); d.setDate(d.getDate() + i); const n = L(ag.appuntamenti).filter(a => String(a.inizio || "").slice(0, 10) === giorno(d)).length; return `<span class="${i ? "" : "oggi"}" style="--i:${i}"><small>${esc(d.toLocaleDateString("it-IT", {weekday: "short"}).slice(0, 1).toUpperCase())}</small><b>${d.getDate()}</b><i>${"<u></u>".repeat(Math.min(3, n))}</i></span>`; }).join("")}</div>`); }
  if (la) { const c = ["aperto", "in_lavorazione", "attesa_ricambi", "pronto"].map(k => L(la.lavori).filter(l => l.stato === k).length), mx = Math.max(1, ...c); metti("nx-m-off", `<div class="nxg-col">${c.map((n, i) => `<span style="--h:${n / mx};--i:${i}"><i></i><small>${["Nuove", "In corso", "Attesa", "Pronte"][i]}</small></span>`).join("")}</div>`); }
  if (st && L(st.auto).length) { const v = L(st.auto).map(a => N(a.giorni)).sort((a, b) => a - b), mx = Math.max(90, ...v); metti("nx-m-stk", `<div class="nxg-spighe">${v.slice(-24).map((g, i) => `<i class="${g > 60 ? "f" : ""}" style="--h:${Math.max(.08, g / mx)};--i:${i}"></i>`).join("")}</div><small class="nxg-leg">giorni in vendita, auto per auto</small>`); }
  const inc = (sc || {}).da_incassare; if (inc && N(inc.totale) > 0) { const q = Math.min(1, N(inc.scaduto) / N(inc.totale)); metti("nx-m-inc", `<div class="nxg-barra-s"><i style="--w:${q}"></i><b style="--w:${1 - q}"></b></div><div class="nxg-due"><small>Scaduti</small><small>In arrivo</small></div>`); }
}
new MutationObserver(() => { clearTimeout(disegni.t); disegni.t = setTimeout(disegni, 60); }).observe(document.querySelector("#nxj-eroe") || pan, {childList: true, subtree: true}); disegni();
})();
