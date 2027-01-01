/* Skovo Studio, aspetto nuovo: colori e sezioni dei moduli. Si carica dopo studio_nuovo.js.
   Le viste restano quelle dei moduli: dopo ogni disegno qui si spostano solo i pezzi già fatti (tasti principali accanto al titolo,
   riquadri su due colonne, filtri come segmenti) e si danno agli stati i colori giusti. Stessi id, stessi data-*, stessi moduli. */
(() => {
"use strict";
const St = window.Studio, N = window.StudioNuovo, doc = document.documentElement;
if (!St || !N || !doc.classList.contains("nx")) return;
const pan = document.getElementById("st-pannello"), dlg = document.getElementById("st-dlg"), testa = document.querySelector(".nx-testa"), S = St.S;
if (!pan || !testa) return;
const tel = matchMedia("(max-width: 979px)");
const fai = (tag, cl) => { const e = document.createElement(tag); e.className = cl; return e; };

/* ---------- il segno del gruppo accanto al titolo ---------- */
const GRUPPI = {oggi: ["oggi", "chat", "agenda", "notifiche"], officina: ["officina", "consegne", "magazzino"], auto: ["stock", "auto", "permuta", "prezzi", "commercianti", "portali", "germania"],
  clienti: ["inbox", "assistente", "crm", "posta", "fatture", "conti"], marketing: ["planner", "social", "video", "sito"]};
const segno = fai("i", "nxs-ic"); segno.setAttribute("aria-hidden", "true"); testa.prepend(segno);
function gruppo() {
  const t = pan.dataset.tab || S.tab; if (segno.dataset.di === t) return; segno.dataset.di = t;
  document.body.dataset.nxsG = Object.keys(GRUPPI).find(g => GRUPPI[g].includes(t)) || "altro"; segno.innerHTML = N.ic(t);
}

/* ---------- emoji rimaste in mezzo ai testi e simboli che l'iPhone disegna come emoji ---------- */
const TR = {nuvola: "M7 18a4.5 4.500 0 0 1-.5-8.900A6 6 0 0 1 18 10.500a3.800 3.800 0 0 1-.5 7.500z", chiave: "M8 11a4 4 0 1 0 0 8 4 4 0 0 0 0-8M11 12l8-8M16 7l3 3", scudo: "M12 3l8 3v6c0 5-3.500 8-8 9-4.500-1-8-4-8-9V6z",
  luna: "M20 14.500A8.500 8.500 0 1 1 9.500 4a7 7 0 0 0 10.500 10.500z", fermo: "M8 3h8l5 5v8l-5 5H8l-5-5V8z", schermo: "M4 5h16v11H4zM2 20h20", dito: "M9 6l6 6-6 6"};
const EMO = {"☁": "nuvola", "💻": "schermo", "✋": "fermo", "🔑": "chiave", "🛡": "scudo", "🌙": "luna", "■": "fermo", "👉": "dito", "🛒": 0, "🏦": 0, "✏": 0, "📅": 0};
const NOTE = {"🛒": "magazzino", "🏦": "banca", "✏": "matita", "📅": "agenda"};
const disegno = k => TR[EMO[k]] ? `<svg class="nx-ic" viewBox="0 0 24 24" aria-hidden="true"><path d="${TR[EMO[k]]}"/></svg>` : NOTE[k] ? N.ic(NOTE[k]) : "";
const E1 = /((?:[\u{1F000}-\u{1FAFF}]|[☁✋✏☀⚙⏰⏱⏳])\uFE0F?(?:\u200D[\u{1F000}-\u{1FAFF}]\uFE0F?)*)\s?/u, SIMB = /^\s*[▶■⬇✓€↶]\uFE0F?\s+(?=\S)/;
function testi(da) {
  if (da.closest(".ib-msgs, .ib-lista, textarea, #st-chat, #ch")) return;                 /* quello che scrivono i clienti non si tocca */
  const w = document.createTreeWalker(da, NodeFilter.SHOW_TEXT), nn = []; while (w.nextNode()) nn.push(w.currentNode);
  for (const t of nn) {
    const p = t.parentElement; if (!p || p.closest("svg,textarea,script,style,.ib-msgs,.ib-lista,option")) continue;
    if (SIMB.test(t.data)) { if (p.matches("button,a")) { t.data = t.data.replace(SIMB, ""); continue; } }
    if (/^\s*■\s/.test(t.data) && p.matches("li")) { t.data = t.data.replace("■", ""); p.insertAdjacentHTML("afterbegin", disegno("■")); continue; }
    const m = E1.exec(t.data); if (!m) continue;
    const d = disegno([...m[1]][0]), dopo = t.splitText(m.index); dopo.data = dopo.data.slice(m[0].length);
    if (d) { const s = document.createElement("template"); s.innerHTML = d; dopo.before(s.content, " "); }
  }
}

/* ---------- stati: grigio da iniziare, blu in corso, arancio attesa, verde pronto o pagato, rosso scaduto o urgente ---------- */
const COL = [["grigio", /^(non |ness[uo]|bozza|nuov|apert|da iniziare|annullat|spent)/i], ["rosso", /scadut|urgent|rischio|riuscit|errore|ricollegare|ritardo|important|^pers|rifiutat/i],
  ["arancio", /attesa|da (pagare|incassare|ordinare|approvare|sistemare|fare|versare)|scorta|occhio|sta uscendo|parzial|preventivo|differenz/i],
  ["blu", /lavorazione|in corso|^ore|programmat|inviat|valutat/i], ["verde", /pagat|incassat|pront|collegat|pubblicat|conferm|attiv|vint|arrivat|consegnat|ricevut/i]];
function stati(da) {
  const tt = [...da.querySelectorAll(".st-tag")]; if (da.matches(".st-tag")) tt.push(da);
  for (const t of tt) {
    const x = t.textContent.trim(); if (!x || t.dataset.nxs === x) continue; t.dataset.nxs = x;
    t.classList.remove("nxs-rosso", "nxs-arancio", "nxs-blu", "nxs-verde", "nxs-grigio", "nxs-num", "nxs-conta");
    if (/^\d{1,3}$/.test(x)) { t.classList.add("nxs-conta"); continue; }
    if (/^[−+–-]?\s?[\d.,]+\s*[%€]?$/.test(x)) { t.classList.add("nxs-num"); continue; }
    const c = COL.find(([, r]) => r.test(x)); if (c) t.classList.add("nxs-" + c[0]);
    const n = [...t.childNodes].find(k => k.nodeType === 3 && k.data.trim()); if (n && x.length < 28) { const m = n.data.trimStart(); if (/^[a-zà-ù]/.test(m)) n.data = m[0].toUpperCase() + m.slice(1); }
  }
}

/* ---------- filtri: una fila di scelte diventa un segmento unico ---------- */
const PIENO = '[data-posta-filtro]';
function segmenti(da) {
  da.querySelectorAll(".st-azioni,.st-sugg,.sm-chips").forEach(s => {
    const k = [...s.children]; if (k.length < 2 || s.closest("#sa-filtri") || s.classList.contains("nxs-seg") || !k.every(b => b.matches(`.st-chip[aria-pressed],${PIENO}`))) return;
    s.classList.add("nxs-seg"); k.forEach(b => { if (b.matches(PIENO)) b.setAttribute("aria-pressed", String(!b.classList.contains("leggero"))); });
    s.classList.toggle("nxs-oltre", s.scrollWidth > s.clientWidth + 2); s.addEventListener("scroll", () => s.classList.toggle("nxs-oltre", s.scrollLeft + s.clientWidth < s.scrollWidth - 4), {passive: true});
    const a = s.querySelector('[aria-pressed="true"]'); if (a && s.scrollWidth > s.clientWidth) s.scrollLeft = a.offsetLeft - 40;
  });
}

/* ---------- sezioni ---------- */
const carte = () => [...pan.children].filter(c => c.matches(".st-card"));
const tit = c => { const h = c.querySelector(":scope > h2, :scope > summary"); return h ? h.textContent.trim().replace(/\s+/g, " ") : ""; };
const trova = t => carte().find(c => tit(c).startsWith(t));
const vuota = c => { if (c && ![...c.children].some(x => !x.matches(".nx-doppio"))) c.remove(); };
/* accanto al titolo, a destra: quanti tasti ci stanno (gli altri restano dove sono). Sul telefono: una fila sola che scorre */
function su(el, max = 9) {
  if (!el) return null; const casa = el.closest(".st-card"), b = fai("div", "nxs-su");
  if (el.matches("form,.nxs-seg,.co-periodi,.pm-grande")) b.append(el);
  else {
    if (tel.matches) b.append(...[...el.children].slice(0, max));       /* 26/12: sul telefono stanno tutti in fila: niente misure (con 200 auto in Occasioni un secondo di blocco) */
    else { const h = testa.querySelector("h1"), r = document.createRange(); r.selectNodeContents(h); let posto = pan.clientWidth - r.getBoundingClientRect().width - 90;
      for (const [k, w] of [...el.children].slice(0, max).map(k => [k, k.offsetWidth + 8])) { if (w > posto && b.children.length) break; posto -= w; b.append(k); } }
    if (!el.children.length) el.remove(); }
  pan.prepend(b); vuota(casa); return b;
}
/* la riga che spiega la sezione sta fuori dal riquadro */
function nota(p) { if (!p) return; const casa = p.closest(".st-card"), dopo = pan.querySelector(":scope > .nxs-su"); p.classList.add("nxs-nota"); if (dopo) dopo.after(p); else pan.prepend(p); vuota(casa); }
/* due colonne sul PC: a destra i riquadri nominati, gli altri a sinistra. Sul telefono l'ordine non cambia */
function due(destra, cl = "") {
  if (tel.matches) return; const cc = carte(), dx = destra.map(t => trova(t)).filter(Boolean), sx = cc.filter(c => !dx.includes(c)); if (!dx.length || !sx.length) return;
  const g = fai("div", "nxs-due " + cl), a = fai("div", ""), b = fai("div", ""); g.append(a, b); cc[0].before(g); a.append(...sx); b.append(...dx);
}
const q = s => pan.querySelector(s);
const SEZ = {
  consegne() { const f = q("#st-of-scheda"); if (f) { const i = f.querySelector("input"); if (i) i.placeholder = "Scheda n."; su(f); } due(["Ricambi", "Preventivi", "Scadenze", "Movimenti"]); },
  magazzino() { const b = q('.st-card > .st-azioni > [data-az]'); if (!b) return; su(b.parentElement); nota(q(".st-card > p.st-vuoto")); due(["Ordini"], "largo"); },
  auto() {
    const d = q(".sa-det"); if (d) return scheda(d);
    su(q(".sa-testa > .st-azioni")); const a = q(".sa-agg"); if (a) { a.innerHTML = '<svg class="nx-ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.300 6.300M20 5v6h-6"/></svg>'; }
  },
  permuta() { if (!q(".st-card > .pm-grande")) return; su(q(".pm-grande")); nota(q(".st-card > p.st-vuoto")); due(["Regole"], "largo"); },
  prezzi() {                                             /* il piano pronto col suo «Sì» resta in cima, largo e intero */
    const b = q(".st-card > .st-azioni > [data-prz]"), c = b && b.closest(".st-card"); if (!c) return; const p = c.querySelector(":scope > p.st-vuoto"); su(b.parentElement, 3); nota(p);
    const s = trova("Stock"), y = [c, trova("Regole"), trova("Registro")].filter(k => k && k.isConnected);
    carte().filter(k => k !== s && !y.includes(k)).forEach(k => y[0].before(k)); if (tel.matches || !s || !y.length) return;
    const g = fai("div", "nxs-due"), u = fai("div", ""), v = fai("div", ""); y[0].before(g); g.append(u, v); u.append(s); v.append(...y); },
  commercianti() { due(["Regole"]); },
  portali() { pan.querySelectorAll(".stp-ico").forEach(i => { const z = ((i.nextElementSibling || {}).textContent || "").trim().slice(0, 1).toUpperCase(); if (z && i.textContent !== z) i.textContent = z; });   /* l'iniziale per tutti: tolte le emoji restavano quadratini vuoti */ pan.querySelectorAll(".stp-come").forEach(x => { if (/^[·\s]*$/.test(x.textContent)) x.hidden = true; }); due(["Estensione", "Link dei feed"]); },
  assistente() { due(["Assistente clienti", "Ultimi"]); },
  posta() { due(["Collegamenti"]); const c = q("[data-posta-cancella-tutto]"); if (c) c.classList.add("nxs-via"); },
  fatture() {
    const c = trova("Fatture") || carte().find(x => x.querySelector("#crm-fcerca")); if (!c) return; const a = c.querySelector(":scope > .st-azioni:not(.nxs-seg)"); if (a) su(a, tel.matches ? 9 : 2);
    const f = c.querySelector("#crm-fcerca"), s = c.querySelector(":scope > .nxs-seg"); if (f) { const i = f.querySelector("input"); if (i) i.placeholder = "Fornitore o cliente"; const r = fai("div", "nxs-riga"); f.before(r); r.append(f); if (a && a.isConnected) r.append(a); if (s) c.querySelector("h2").after(s); }
  },
  conti() { su(q(".co-periodi")); due(["Dove vanno", "Banca", "IVA", "Altri numeri"]); },
  notifiche() { pan.querySelectorAll(".st-riga .t > small").forEach(x => { const m = /^(\d{4}-\d\d-\d\d)T(\d\d:\d\d)$/.exec(x.textContent.trim()); if (m) { const d = new Date(m[1] + "T12:00"), o = new Date().toDateString() === d.toDateString(); x.textContent = (o ? "Oggi" : d.toLocaleDateString("it-IT", {weekday: "long", day: "numeric", month: "long"}).replace(/^./, k => k.toUpperCase())) + " alle " + m[2]; } }); due(["Notifiche su", "Telefoni", "Installa"]); },
  social() { due(["I tuoi profili", "Video con"]); },
  video() { due(["I tuoi video", "Logo"]); },
  su_misura() { su(q(".sm-testa > .st-azioni")); nota(q(".sm-testa > p")); due(["Cosa hai cambiato", "Le mie richieste"]); },
  memoria() { due(["Cosa ho fatto"]); },
  browser() { due(["I due browser", "Le regole"]); }
};
/* scheda di un'auto trovata: foto a sinistra, prezzo e tasti a destra; sotto, il resto su due colonne */
function scheda(d) {
  if (tel.matches) return; const g = d.querySelector(".sa-gal-w"), b = d.querySelector(".d-body"), h = b && b.querySelector(".d-head"), s = b && b.querySelector(".k5-sec"), k = d.querySelector(".sa-dock"); if (!g || !h || !s || !k) return;
  const c = fai("div", "nxs-capo"), sx = fai("div", ""), x = fai("div", ""), poi = s.nextElementSibling; g.before(c); x.append(h, s, k); sx.append(g); if (poi && poi.matches(".k5-sec")) sx.append(poi); c.append(sx, x);
}

/* ---------- finestre: la descrizione in testa alla scheda di lavoro, al cliente e alla fattura ---------- */
function finestra() {
  const p = dlg.querySelector(".body > p:first-child"); if (p && p.querySelector("b") && !p.querySelector("button")) p.classList.add("nxs-capo-d");
  /* i campi che vanno insieme stanno vicini: durata accanto all'ora, km accanto all'anno */
  for (const [f, a, b] of [["#st-app-form", "quando", "durata_min"], ["#st-acc-form", "anno", "km"]]) { const m = dlg.querySelector(f), x = m && m.elements[a], y = m && m.elements[b]; if (x && y && x.closest(".st-campo").nextElementSibling !== y.closest(".st-campo")) x.closest(".st-campo").after(y.closest(".st-campo")); }
}

/* ---------- dopo ogni disegno ---------- */
function sistema() {
  gruppo(); const primo = pan.firstElementChild; if (!primo || pan.querySelector(".st-wait") || primo.classList.contains("nxs-ok")) return;
  const f = document.activeElement, dentro = f && pan.contains(f);
  segmenti(pan); try { if (SEZ[S.tab] && !pan.querySelector(".st-errore")) SEZ[S.tab](); } catch (e) { console.warn("sezioni:", e.message); }
  pan.firstElementChild.classList.add("nxs-ok"); stati(pan); testi(pan);
  if (dentro && f.isConnected && document.activeElement !== f) f.focus({preventScroll: true});
}
const oss = new MutationObserver(rs => {
  if (rs.some(r => r.target === pan)) sistema();
  for (const r of rs) for (const n of r.addedNodes) if (n.nodeType === 1 && r.target !== pan && n.isConnected && !n.closest("svg")) { stati(n); testi(n); segmenti(n.parentElement || n); }
  if (dlg && rs.some(r => dlg.contains(r.target))) finestra();
  oss.takeRecords();
});
oss.observe(pan, {childList: true, subtree: true}); if (dlg) oss.observe(dlg, {childList: true, subtree: true});
new MutationObserver(gruppo).observe(pan, {attributes: true, attributeFilter: ["data-tab"]});
sistema(); oss.takeRecords();
})();
