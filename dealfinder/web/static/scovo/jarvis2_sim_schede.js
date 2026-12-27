/* Simulatore di Jarvis: le schede. Auto, lista e numeri le disegna il Jarvis vero (mostra() in jarvis2.js); qui ci sono solo quelle che lui non ha:
   tabella, grafico, conversazione, documento, foto grandi, testo. Ogni dato è scritto a mano nel copione, e finisce sullo schermo solo come testo. */
(() => {
"use strict";
const J = window.Jarvis2, {el, forma, CALMO} = J, Simu = window.Simu, foto = id => window.J2SIM.foto(id);
const T = x => x == null ? "" : String(x).trim(), attesa = ms => new Promise(ok => setTimeout(ok, CALMO.matches ? Math.min(ms, 60) : ms));
const riga = x => ({testo: T(x.testo), sotto: T(x.sotto), valore: T(x.valore), foto: x.foto || ""}), piena = r => r.testo || r.sotto || r.valore || r.foto;
const immagine = (id, classe) => { const u = foto(id); if (!u) return null; const i = el("img", classe); i.alt = ""; i.src = u; return i; };
/* «Bergamo; 12.900 €; 84.000 km» -> pezzi. Vanno bene anche il tabulatore (incolla da un foglio) e la barra */
const pezzi = r => r.split(r.includes("\t") ? "\t" : r.includes(";") ? ";" : "|").map(T), righeDi = t => String(t || "").split("\n").filter(r => r.trim());
const numero = t => { const m = /-?\d{1,3}(?:\.\d{3})+(?:,\d+)?|-?\d+(?:[.,]\d+)?/.exec(String(t)); if (!m) return NaN; return Number(/\.\d{3}(?!\d)/.test(m[0]) ? m[0].replace(/\./g, "").replace(",", ".") : m[0].replace(",", ".")); };

/* il nome di ogni tipo, i suoi campi nella regia e come si disegna. crea(s) -> la scheda come la manderebbe il server, più `corpo` */
const TIPI = {
  auto: {nome: "Un'auto", crea(s) {
    const prezzo = T(s.prezzo), margine = T(s.margine), g = s.grande === "margine" && margine ? "margine" : s.grande === "niente" || !prezzo ? "" : "prezzo", righe = (s.righe || []).map(riga).filter(piena);
    if (margine && g !== "margine") righe.unshift({testo: "Margine stimato", sotto: "", valore: margine});
    const u = el("ul", "j2-righe sim-auto"); u.append(J.riga({testo: T(s.nome), sotto: T(s.dettagli), valore: g === "prezzo" ? "" : J.euro(prezzo), foto: s.foto || ""}));
    return {tipo: "auto", titolo: T(s.titolo) || T(s.nome) || "Auto", righe, corpo: u, grande: g ? {tipo: "numero", valore: g === "prezzo" ? prezzo : margine, sotto: g === "prezzo" ? "Prezzo" : "Margine stimato"} : null, intera: true}; }},
  lista: {nome: "Lista di auto", crea: s => ({tipo: "lista", titolo: T(s.titolo) || "Auto trovate", righe: (s.righe || []).map(riga).filter(piena).map(r => ({...r, link: "https://esempio.invalid/"})), intera: !!s.intera, solita: true})},
  numeri: {nome: "Numeri grandi", crea: s => ({tipo: "numeri", titolo: T(s.titolo) || "I numeri", righe: (s.righe || []).map(riga).filter(piena), intera: true, solita: true})},
  tabella: {nome: "Tabella", crea(s) {
    const r = righeDi(s.tabella).map(pezzi), n = Math.max(1, ...r.map(x => x.length)), t = el("table", "sim-tab"), su = el("thead"), giu = el("tbody"), evid = Math.round(Number(s.evidenzia) || 0);
    r.forEach((x, i) => { const tr = el("tr", i && i === evid ? "sim-si" : ""); for (let k = 0; k < n; k++) tr.append(el(i ? "td" : "th", "", J.euro(x[k] || "").replace(/(\d) (?=€|%|km\b)/g, "$1\u00a0"))); tr.style.setProperty("--n", i); (i ? giu : su).append(tr); });
    t.dataset.colonne = Math.min(6, n); t.append(su, giu); const casa = el("div", "sim-pad"); casa.append(t); return {tipo: "tabella", titolo: T(s.titolo) || "Confronto", righe: [], corpo: casa, grande: null, assesta: () => { for (let n = 15; n >= 11 && t.offsetWidth > casa.clientWidth - 35; n--) t.style.fontSize = n + "px"; if (t.offsetWidth > casa.clientWidth - 35) t.classList.add("stretta"); }}; }},
  grafico: {nome: "Grafico", crea(s) {
    const p = righeDi(s.punti).map(pezzi).map(x => ({nome: x[0] || "", scritto: x[1] || "", v: numero(x[1])})).filter(x => isFinite(x.v)).slice(0, 14);
    return {tipo: "grafico", titolo: T(s.titolo) || "Andamento", righe: [], corpo: grafico(p, s.stile === "linea"), grande: T(s.numero) ? {tipo: "numero", valore: T(s.numero), sotto: T(s.sotto)} : null}; }},
  whatsapp: {nome: "Conversazione WhatsApp", crea(s) { const casa = el("div", "sim-chat"); return {tipo: "whatsapp", titolo: T(s.titolo) || "Conversazione", righe: [], corpo: casa, grande: null, anima: () => conversa(casa, s.messaggi || [])}; }},
  documento: {nome: "Documento o contratto", crea(s) {
    const f = el("div", "sim-foglio"), testa = el("div", "sim-f-testa"); testa.append(el("b", "", T(s.intestazione) || J.S.nome), el("span", "", T(s.numero))); f.append(testa); if (T(s.oggetto)) f.append(el("h2", "", T(s.oggetto)));
    const d = el("dl"); for (const r of (s.righe || []).map(riga).filter(piena)) { const q = el("div"); q.append(el("dt", "", r.testo), el("dd", "", J.euro(r.valore))); d.append(q); } if (d.childElementCount) f.append(d);
    if (T(s.testo)) f.append(el("p", "", T(s.testo)));
    if (T(s.firma)) { const q = el("div", "sim-firma"), v = forma("svg", {viewBox: "0 0 160 46", "aria-hidden": "true"}); v.append(forma("path", {pathLength: 1, d: "M6 34C16 8 26 4 24 20S14 42 26 32 40 14 44 18 36 36 46 32 56 16 60 20 54 36 64 31 72 8 80 6 70 38 80 34 92 18 98 20 92 36 104 31 118 20 124 22 116 34 130 31 146 26 154 24"})); q.append(v, el("span", "", T(s.firma))); f.append(q); }
    const casa = el("div", "sim-pad"); casa.append(f); return {tipo: "foglio", titolo: T(s.titolo) || "Documento", righe: [], corpo: casa, grande: null}; }},
  foto: {nome: "Foto", crea(s) {
    const g = el("div", "sim-galleria"), v = (s.foto || []).map(id => immagine(id, "")).filter(Boolean).slice(0, 4); g.dataset.n = v.length; g.append(...v); const casa = el("div", "sim-pad"); casa.append(g); if (T(s.didascalia)) casa.append(el("p", "sim-dida", T(s.didascalia)));
    return {tipo: "foto", titolo: T(s.titolo) || "Foto", righe: [], corpo: casa, grande: null}; }},
  testo: {nome: "Testo", crea(s) { const casa = el("div", "sim-pad"); casa.append(el("p", "sim-testo", T(s.testo))); return {tipo: "testo", titolo: T(s.titolo) || "Nota", righe: [], corpo: casa, grande: null}; }}
};

/* una serie sola, un colore solo: il nome sotto, il valore sopra (con tanti punti solo il più alto e l'ultimo) */
function grafico(p, linea) {
  const casa = el("div", "sim-graf" + (linea ? " linea" : "") + (p.length > 7 ? " tanti" : "")), v = p.map(x => x.v), max = Math.max(...v, ...(linea ? [] : [0])), giu = Math.min(...v), min = !linea ? Math.min(giu, 0) : giu >= 0 ? Math.max(0, giu - (max - giu) * .35) : giu, alto = max - min || 1, y = n => (n - min) / alto * 100, cima = p.findIndex(x => x.v === max), pochi = p.length <= 7;
  casa.style.setProperty("--n", p.length || 1); casa.setAttribute("role", "img"); casa.setAttribute("aria-label", p.map(x => x.nome + " " + x.scritto).join(", "));
  const area = el("div", "sim-g-area"), nomi = el("div", "sim-g-nomi"), scrivi = i => pochi || i === cima || i === p.length - 1; area.style.setProperty("--zero", Math.max(0, y(0)) + "%");
  if (linea && p.length > 1) { const X = i => (i + .5) / p.length * 100, d = p.map((q, i) => (i ? "L" : "M") + X(i).toFixed(2) + " " + (100 - y(q.v)).toFixed(2)).join(""), s = forma("svg", {viewBox: "0 0 100 100", preserveAspectRatio: "none", "aria-hidden": "true"});
    s.append(forma("path", {d, class: "filo"})); area.append(s); }
  p.forEach((q, i) => { const c = el("div", "sim-g-c"), b = el("i"); c.style.setProperty("--i", i); b.style.height = linea ? "0" : Math.max(.8, Math.abs(q.v) / alto * 100) + "%"; b.style.bottom = (linea ? y(q.v) : Math.min(y(0), y(q.v))) + "%"; c.append(b);
    if (scrivi(i)) { const t = el("span", "", J.euro(q.scritto)); const vicini = [p[i - 1], p[i + 1]].filter(Boolean).map(x => x.v); if (linea && y(q.v) > 18 && Math.max(...vicini) > q.v) t.className = "giu"; t.style.bottom = (linea ? y(q.v) : Math.max(y(q.v), y(0))) + "%"; c.append(t); } area.append(c); nomi.append(el("span", "", p.length > 7 && (p.length - 1 - i) % 2 ? "" : q.nome)); });
  casa.append(area, nomi); return casa;
}

/* la conversazione si scrive da sola: tre puntini per lui, i nostri messaggi battuti lettera per lettera */
async function conversa(casa, messaggi) {
  const giu = () => { const c = casa.closest(".j2-carta"); if (c) c.scrollTop = c.scrollHeight; }, viva = () => casa.isConnected;
  for (const m of messaggi) {
    const suo = m.chi !== "noi", testo = T(m.testo), pausa = Math.max(0, Number(m.attesa) || 0) * 1000; if (!testo && !m.foto) continue;
    const b = el("div", "sim-b " + (suo ? "loro" : "noi"));
    if (suo && pausa) { await attesa(pausa * .35); if (!viva()) return; const d = el("span", "sim-punti"); d.append(el("i"), el("i"), el("i")); b.append(d); casa.append(b); giu(); await attesa(pausa * .65); if (!viva()) return; d.remove(); }
    else { await attesa(pausa); if (!viva()) return; casa.append(b); }
    const i = m.foto && immagine(m.foto, ""); if (i) { b.append(i); if (i.decode) await i.decode().catch(() => {}); } const t = el("span", "sim-b-t"); b.append(t);
    if (suo || CALMO.matches) t.textContent = testo; else { const passo = Math.min(34, 2600 / Math.max(1, testo.length)), t0 = performance.now(); for (let n = 0; n < testo.length;) { n = Math.min(testo.length, Math.floor((performance.now() - t0) / passo) + 1); t.textContent = testo.slice(0, n); giu(); await attesa(passo); if (!viva()) return; } }
    const o = el("span", "sim-b-ora", T(m.ora)); if (!suo) { const v = forma("svg", {viewBox: "0 0 22 12", "aria-hidden": "true"}); v.append(forma("path", {d: "M1.500 6.500l4 4L14 1.500M9 9.200l1.300 1.300L19.500 1.500"})); o.append(v); setTimeout(() => b.classList.add("letto"), 700); } if (o.childNodes.length) b.append(o); giu();
  }
}

/* la scheda sullo schermo, con lo stesso passaggio del Jarvis vero */
let conta = 0, scorre = 0;
function mostra(s, daSola = true) {
  const tipo = TIPI[s.tipo]; if (!tipo) return; const {corpo = null, anima = null, intera = false, solita = false, assesta = null, ...carta} = tipo.crea(s);
  J.mostra({giro: "sim-" + ++conta, carta: {...carta, tasti: righeDi(s.tasti).map(x => ({testo: T(x), nome: "sim"})), sim: {corpo, intera, ...(solita ? {} : {grande: carta.grande ? {...carta.grande, valore: J.euro(carta.grande.valore), da: 0, togli: -1} : null})}}});
  if (Number(s.passo) > 0 && !CALMO.matches) unaPerVolta(Number(s.passo));
  Simu.motore.adatta(); if (assesta) assesta(); if (anima) return anima(); if (daSola) scorri();
}
/* le righe della scheda compaiono una dopo l'altra (s.passo = secondi fra una e l'altra): il posto c'è già, quindi niente salta */
function unaPerVolta(passo) {
  const v = [...document.querySelectorAll("#j2-carta .j2-righe > li, #j2-carta .sim-tab tbody tr")]; v.forEach((e, i) => { e.style.opacity = "0"; e.style.animation = "none"; setTimeout(() => { e.style.transition = "opacity .28s ease, transform .28s ease"; e.style.transform = "none"; e.style.opacity = "1"; }, 180 + i * passo * 1000); e.style.transform = "translateY(8px)"; });
}
/* più lunga dello spazio: scorre piano da sola fino in fondo, così nel video si vede tutta; se in cima c'è il numero grande poi ci torna. Un tocco la ferma */
function scorri(su = false) {
  const mio = ++scorre, c = document.getElementById("j2-carta"); if (CALMO.matches) return;
  setTimeout(() => { const quanto = c.scrollHeight - c.clientHeight; if (mio !== scorre || quanto < 6 || c.hidden) return; const da = c.scrollTop, a = su ? 0 : quanto, dura = Math.max(1200, quanto / 70 * 1000), t0 = performance.now();
    const f = t => { if (mio !== scorre || c.hidden) return; const k = Math.min(1, (t - t0) / dura), q = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2; c.scrollTop = da + (a - da) * q; if (k < 1) requestAnimationFrame(f); else if (!su && J.S.carta && J.S.carta.grande) scorri(true); }; requestAnimationFrame(f); }, 1600);
}
for (const e of ["pointerdown", "wheel"]) document.getElementById("j2-carta").addEventListener(e, () => { scorre++; }, {passive: true});
function togli() { scorre++; J.S.carta = J.S.conferma = null; J.disegna(); Simu.motore.adatta(); }
Simu.schede = {TIPI, mostra, togli};
})();
