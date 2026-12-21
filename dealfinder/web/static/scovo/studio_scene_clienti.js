/* Skovo Studio, il palco: scene di clienti, messaggi, fatture, conti (vedi studio_nuovo_palco.js).
   Ogni comando ha il suo oggetto e il suo gesto. A schermo solo ciò che arriva in c.dati, in out.schermo.riquadri o scritto nella
   risposta: dove il dato manca restano righe grigie senza parole. I timbri escono solo se la risposta dice che la cosa è fatta. */
(() => {
"use strict";
const P = window.StudioPalco; if (!P) return;
const tel = matchMedia("(max-width: 979px)"), L = x => Array.isArray(x) ? x : [], GIU = "cubic-bezier(.5,0,.75,.3)", PIANA = "cubic-bezier(.4,0,.2,1)";
const {esc} = window.Studio;

/* ---------- leggere la risposta ---------- */
const R = c => String(c.out.risposta || "").replace(/\*\*|__|`/g, "");
const NEG = /\b(non|nessun[oa]?|manca|mancano|serve|servono|errore|purtroppo|impossibile|confermi|conferma|dimmi|quale|riprova|fallit[oa]|da confermare|prima (?:devi|mi))\b/i;
const FATTO = /^\s*(?:ok[,:]?\s*)?(?:fatto|ecco fatto)\b/i;
const buono = c => c.out.ok !== false && !c.out.errore && !c.out.azione;
const fatto = (c, si) => buono(c) && !NEG.test(R(c)) && (si.test(R(c)) || FATTO.test(R(c)));
const vuoto = c => /\b(?:nessun[oa]?|niente|vuot[oa])\b|\bnon (?:ci sono|c'è|hai|ho trovato|trovo|risulta)/i.test(R(c));
const vai = async (c, ms) => { await c.aspetta(ms); return c.vivo(); };
const max = (n, t) => tel.matches ? t : n;
function voci(c) {
  const t = R(c), v = /^(?:[-•*–]|\d{1,2}[.)])\s+/; let r = t.split(/\n+/).map(x => x.trim()).filter(x => v.test(x)).map(x => x.replace(v, ""));
  if (!r.length) { const i = t.indexOf(":"), s = i > 0 ? t.slice(i + 1).replace(/\.\s+[^.]*\?\s*$/, "").split(/;\s+/) : []; if (s.length > 1) r = s; }
  return r.map(x => x.trim().replace(/[.;]$/, "")).filter(Boolean);
}
const due = x => { const m = /^(.{2,46}?)(?::\s+|\s+[–—-]\s+|,\s+)(.+)$/s.exec(x); return m ? {a: m[1], b: m[2]} : {a: x, b: ""}; };
const cita = t => { const m = /[«“"]([^»”"]{3,600})[»”"]/.exec(t); return m ? m[1].trim() : ""; };
const MESI = "gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre", GG = "luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica";
const quando = t => { const m = new RegExp(`(?:(?:${GG})\\s+)?(?:\\b\\d{1,2}\\/\\d{1,2}(?:\\/\\d{2,4})?|\\b\\d{1,2}\\s+(?:${MESI})|\\b(?:dopodomani|domani|oggi)\\b|\\b(?:${GG}))(?:\\s+alle\\s+\\d{1,2}(?:[:.]\\d{2})?)?`, "i").exec(t); return m ? m[0] : ""; };
const NOPERS = new RegExp(`^(?:Fiat|Alfa|Audi|Bmw|Mercedes|Volkswagen|Golf|Polo|Panda|Punto|Ford|Fiesta|Focus|Puma|Kuga|Renault|Clio|Captur|Megane|Peugeot|Citro[eë]n|Opel|Corsa|Astra|Mokka|Toyota|Yaris|Nissan|Qashqai|Juke|Micra|Hyundai|Tucson|Kia|Sportage|Jeep|Renegade|Compass|Avenger|Lancia|Ypsilon|Dacia|Duster|Sandero|Skoda|Octavia|Fabia|Seat|Leon|Ibiza|Arona|Cupra|Volvo|Mini|Smart|Suzuki|Swift|Honda|Civic|Mazda|Land|Range|Tesla|Porsche|Macan|Cayenne|Classe|Serie|Tiguan|Passat|Giulia|Giulietta|Stelvio|Grande|Banca|Intesa|Unicredit|Google|Gmail|Outlook|Posta|Libero|Aruba|Whats\\w*|Instagram|Messenger|Facebook|Tik\\w*|Subito|Auto\\w*|Marketplace|Studio|Jarvis|Connect|Inbox|Chrome|Fattur\\w*|${MESI}|${GG})$`, "i");
function nome(c, largo) {
  if (typeof c.dati.cliente === "string" && c.dati.cliente) return c.dati.cliente;
  const t = R(c), una = largo ? "{0,2}" : "{1,2}", prova = re => { for (const m of t.matchAll(re)) if (!m[1].split(/\s+/).some(w => NOPERS.test(w))) return m[1]; return ""; };
  return prova(/\b(?:cliente|contatto|signora?|di nome)\s+(\p{Lu}[\p{Ll}'’]+(?:\s+\p{Lu}[\p{Ll}'’]+){0,2})/gu)
    || prova(new RegExp(`(?<![\\p{L}])(?:di|a|ad|per|con|salvat[oa]|aggiunt[oa]|segnat[oa]|aggiornat[oa]|registrat[oa])\\s+(\\p{Lu}[\\p{Ll}'’]+(?:\\s+\\p{Lu}[\\p{Ll}'’]+)${una})`, "gu"));
}
const cell = t => { const m = /(?:\+39\s?)?\b3\d{2}[\s.]?\d{3}[\s.]?\d{3,4}\b/.exec(t); return m ? m[0] : ""; };
const mail = t => { const m = /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/.exec(t); return m ? m[0] : ""; };
const targa = t => { const m = /\b([A-Z]{2})\s?(\d{3})\s?([A-Z]{2})\b/.exec(t); return m ? m.slice(1).join(" ") : ""; };
const nFatt = t => { const m = /\bfattur\w*\s+(?:n\.?\s*|numero\s+)?((?:[A-Z]{1,3}[\/-]?)?\d[\w/-]*)/i.exec(t); return m ? m[1] : ""; };
/* gli importi scritti nella frase, con le parole che li precedono */
function importi(t) {
  const re = /(?:([−-])\s?)?(?:€\s?(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?|(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?\s?(?:€|euro\b))/g, r = []; let da = 0, m;
  while ((m = re.exec(t))) {
    const v = Number((m[2] || m[4]).replace(/\./g, "") + "." + (m[3] || m[5] || "0")) * (m[1] ? -1 : 1);
    let et = t.slice(da, m.index).split(/[,;:\n(]|\.\s/).pop().replace(/^\s*(?:e|ed|con|hai|sono|più|meno|ma)\s+/i, "").replace(/[\s:]*(?:\b(?:di|a|è|e|sono|per|da|hai|circa)|:)?\s*$/i, "").trim();
    if (!et || et.length > 34 || !/\p{L}{2}/u.test(et)) et = ""; r.push({txt: m[0].trim(), v, et, i: m.index}); da = m.index + m[0].length;
  }
  return r;
}
const riq = c => { const q = L((c.out.schermo || {}).riquadri).filter(x => x && typeof x === "object"); return q[q.length - 1] || {}; };
const n0 = v => v != null && v !== "" && isFinite(Number(v));
const segno = (c, v) => (v < 0 ? "−" : v > 0 ? "+" : "") + c.eur(Math.abs(v));
const maiusc = s => s ? s[0].toUpperCase() + s.slice(1) : "";

/* ---------- pezzi ---------- */
const casa = (c, cl, html) => c.el(`<div class="nxk nxk-${cl}">${html}</div>`, c.scena);
/* l'ultimo fotogramma resta anche col movimento ridotto */
function posa(c, e, k, ms, o) { if (!e) return Promise.resolve(); const u = k[k.length - 1]; if (u.transform != null) e.style.transform = u.transform; if (u.opacity != null) e.style.opacity = u.opacity; return c.muovi(e, k, ms, o); }
const linea = (c, e, ms, o) => c.muovi(e, [{strokeDashoffset: 1}, {strokeDashoffset: 0}], ms, o);
const grigie = (...w) => w.map(x => `<i class="nxk-g" style="width:${x}%"></i>`).join("");
const sigla = n => String(n || "").split(/\s+/).filter(w => /^\p{L}/u.test(w)).slice(0, 2).map(w => w[0].toUpperCase()).join("");
const volto = (c, n, cl = "") => `<span class="nxk-av ${cl}">${sigla(n) ? esc(sigla(n)) : c.ic("crm")}</span>`;
const omino = '<svg class="nxk-omino" viewBox="0 0 120 200" aria-hidden="true"><circle cx="60" cy="36" r="26"/><path d="M14 200v-74q0-52 46-52t46 52v74z"/></svg>';
const contaSoldi = (c, e, v, txt, ms = 900) => c.conta(e, 0, v, ms, x => x === v && txt ? txt : txt ? c.eur(x) : segno(c, x));
function riga(c, dove, o) {
  return c.el(`<div class="nxk-riga ${o.cl || ""}">${o.icona ? `<span class="nxk-av ico">${c.ic(o.icona)}</span>` : o.volto === false ? "" : volto(c, o.a)}<div>${o.a ? `<b>${esc(o.a)}</b>` : grigie(56)}${o.b ? `<small>${esc(o.b)}</small>` : o.a ? "" : grigie(82)}</div>${o.v != null && o.v !== "" ? `<em>${esc(o.v)}</em>` : ""}</div>`, dove);
}
const altre = (c, dove, n) => { if (n > 0) c.entra(c.el(`<p class="nxk-altre">e altre ${n}</p>`, dove), 380); };
/* i link che il server ha preparato (WhatsApp, email, scarica): il titolare li tocca da qui */
function tasti(c) {
  const h = typeof window.linkHtml === "function" ? window.linkHtml(c.out.link) : ""; if (!h) return undefined;
  const t = c.el(h); [...t.children].slice(0, 3).forEach((b, i) => { b.classList.remove("pic"); if (i) b.classList.add("leggero"); c.tasti.append(b); c.entra(b, 520, {ritardo: i * 90}); }); return "ferma";
}
const dondola = (c, e) => c.muovi(e, [{transform: "none"}, {transform: "translateX(-9px)"}, {transform: "translateX(7px)"}, {transform: "translateX(-3px)"}, {transform: "none"}], 460);
const reg = (n, f) => P.registra(n, f);
const busta = (dentro = "", davanti = "") => `<div class="nxk-busta"><svg class="dietro" viewBox="0 0 340 220" aria-hidden="true"><rect x="1" y="1" width="338" height="218" rx="16"/></svg><div class="lettera">${dentro}</div><svg class="tasca" viewBox="0 0 340 220" aria-hidden="true"><path d="M1 14L170 128 339 14V203a16 16 0 0 1-16 16H17A16 16 0 0 1 1 203z"/><path class="pieghe" d="M6 214L132 104M334 214L208 104"/></svg><svg class="lembo" viewBox="0 0 340 130" aria-hidden="true"><path d="M15 1H325Q340 3 333 13L184 122Q170 131 156 122L7 13Q0 3 15 1z"/></svg><div class="fronte">${davanti}</div></div>`;

/* ================= CLIENTI ================= */
/* schedario: le schede si sfogliano, la lente passa, quelle giuste salgono */
reg("cerca_clienti", async c => {
  const r = L(c.dati.righe).map(x => ({a: x.nome})).filter(x => x.a), v = r.length ? r : voci(c).map(due), tot = c.dati.totale || v.length;
  const s = casa(c, "cerca", `<div class="nxk-trovati"></div><div class="nxk-cassetto">${"<i></i>".repeat(9)}<b></b></div><svg class="nxk-lente" viewBox="0 0 90 90" aria-hidden="true"><path d="M58 58l24 24"/><circle cx="36" cy="36" r="29"/></svg>`);
  const cass = s.querySelector(".nxk-cassetto"), lente = s.querySelector(".nxk-lente"), dove = s.querySelector(".nxk-trovati");
  await c.entra(cass, 480, {da: "translateY(120px)"}); if (!c.vivo()) return;
  const x = cass.offsetWidth * .4; posa(c, lente, [{opacity: 0, transform: `translate(${-x}px,40px) scale(.4)`}, {opacity: 1, transform: `translate(${-x}px,0)`, offset: .2}, {opacity: 1, transform: `translate(${x}px,-8px) rotate(8deg)`, offset: .62}, {opacity: 1, transform: "translate(0,0)"}], 1250, {curva: PIANA});
  cass.querySelectorAll("i").forEach((k, i) => c.muovi(k, [{transform: "none"}, {transform: "translateY(-34px) rotateX(-24deg)"}, {transform: "none"}], 420, {ritardo: 200 + i * 74}));
  if (!(await vai(c, 1280))) return;
  if (!v.length) { await dondola(c, lente); return; }
  c.spinta(.7); posa(c, lente, [{opacity: 1, transform: "none"}, {opacity: 0, transform: "scale(1.7)"}], 380);
  const n = max(4, 4); for (const [i, k] of v.slice(0, n).entries()) { const e = riga(c, dove, k); c.muovi(e, [{opacity: 0, transform: `translateY(${240 - i * 30}px) scale(.7) rotate(${i % 2 ? 7 : -7}deg)`}, {opacity: 1, transform: "none"}], 620, {curva: c.MOLLA}); if (!(await vai(c, 210))) return; }
  altre(c, dove, tot - Math.min(n, v.length)); await c.aspetta(420);
});
/* la scheda si compila e scende nella scatola della rubrica */
reg("salva_cliente", async c => {
  const t = R(c), n = nome(c), dati = [["telefono", cell(t)], ["posta", mail(t)], ["stock", targa(t)]].filter(x => x[1]);
  const s = casa(c, "salva", `<div class="nxk-scatola dietro"></div><article class="nxk-scheda"><header>${volto(c, n, "g")}<p>${n ? "" : grigie(70, 44)}</p></header><div class="campi"></div></article><div class="nxk-scatola"><u></u></div>`), k = s.querySelector(".nxk-scheda"), box = s.querySelectorAll(".nxk-scatola");
  box.forEach(b => c.entra(b, 520, {da: "translateY(160px)"})); await c.entra(k, 560, {da: "translateY(-70px) rotate(-7deg) scale(.9)", ritardo: 120}); if (!c.vivo()) return;
  if (n) await c.scrivi(k.querySelector("p"), n, 30);
  for (const [i, x] of (dati.length ? dati : [["telefono", ""], ["posta", ""]])) { if (!c.vivo()) return; const e = c.el(`<div>${c.ic(i)}${x ? `<span>${esc(x)}</span>` : grigie(48)}</div>`, k.querySelector(".campi")); await c.entra(e, 300, {da: "translateX(60px)"}); }
  if (!fatto(c, /\b(?:salvat|aggiornat|aggiunt|registrat|segnat|creat|mess)[oaie]/i)) return;
  if (!(await vai(c, 200))) return; const giu = k.offsetHeight * .34;
  await posa(c, k, [{transform: "none"}, {transform: "translateY(-36px) scale(1.02)", offset: .3}, {transform: `translateY(${giu}px) scale(.97)`}], 620, {curva: PIANA}); if (!c.vivo()) return;
  c.muovi(box[1], [{transform: "none"}, {transform: "translateY(7px) scaleY(.97)"}, {transform: "none"}], 360, {curva: c.MOLLA}); await c.timbro(box[1], "Salvato");
});
/* la porta si apre, entra una persona, le si appende il cartellino */
reg("nuovo_contatto", async c => {
  const t = R(c), n = nome(c), come = /chiamat|telefon/i.test(t) ? "telefono" : /whatsapp|scritto|messagg/i.test(t) ? "chat" : /email|mail/i.test(t) ? "posta" : "";
  const s = casa(c, "porta", `<div class="nxk-stipite"><div class="luce"></div>${omino}<div class="anta"><i></i></div></div><div class="nxk-cartellino"><i class="laccio"></i><div>${volto(c, n, "g")}<p>${n ? "" : grigie(80)}</p><small>${cell(t) ? esc(cell(t)) : come ? c.ic(come) : ""}</small></div></div>`), k = s.querySelector(".nxk-cartellino"), om = s.querySelector(".nxk-omino");
  c.entra(s.querySelector(".nxk-stipite"), 460); k.style.opacity = 0; if (!(await vai(c, 420))) return;
  posa(c, s.querySelector(".anta"), [{transform: "none"}, {transform: "rotateY(-78deg)"}], 900, {curva: PIANA}); c.muovi(s.querySelector(".luce"), [{opacity: 0}, {opacity: 1}], 700);
  await c.muovi(om, [{opacity: 0, transform: "scale(.5) translateY(10%)"}, {opacity: 1, transform: "scale(.72) translateY(2%) rotate(-2deg)", offset: .4}, {opacity: 1, transform: "scale(.88) rotate(2deg)", offset: .7}, {opacity: 1, transform: "none"}], 1150, {ritardo: 240, curva: "linear"}); if (!c.vivo()) return;
  c.spinta(.8); await posa(c, k, [{opacity: 0, transform: "translateY(-240px) rotate(16deg)"}, {opacity: 1, transform: "translateY(0) rotate(-9deg)", offset: .55}, {transform: "rotate(5deg)", offset: .78}, {opacity: 1, transform: "none"}], 820); if (!c.vivo()) return;
  if (n) await c.scrivi(k.querySelector("p"), n, 28); if (c.vivo() && fatto(c, /\b(?:segnat|salvat|aggiunt|aggiornat|registrat|creat|mess)[oa]/i)) await c.timbro(k.lastElementChild, "In rubrica");
});
/* il fascicolo si apre e ne escono i fogli di cui la risposta parla */
reg("scheda_cliente", async c => {
  const t = R(c), n = nome(c, true), TEMI = [["Trattative", "permuta", /trattativ/i], ["Lavori", "officina", /lavor|officina|tagliand/i], ["Agenda", "agenda", /appuntament|visita/i], ["Fatture", "fatture", /fattur/i], ["Messaggi", "chat", /messagg|scritto/i], ["Auto", "stock", /\bauto\b|comprat|vendut/i]].filter(x => x[2].test(t)).slice(0, max(6, 4));
  const s = casa(c, "fascicolo", `<div class="fogli"></div><div class="nxk-cartella"><div class="dorso"></div><div class="copertina"><span></span>${volto(c, n, "g")}<p>${n ? "" : grigie(74, 48)}</p></div></div>`), cart = s.querySelector(".nxk-cartella"), cop = s.querySelector(".copertina"), fogli = s.querySelector(".fogli");
  await c.entra(cart, 620, {da: "translateY(140px) rotateX(40deg)"}); if (!c.vivo()) return; if (n) await c.scrivi(cop.querySelector("p"), n, 30);
  if (!(await vai(c, 120))) return; posa(c, cop, [{transform: "none"}, {transform: "rotateX(-26deg)"}], 560, {curva: c.MOLLA}); c.spinta(.6);
  const f = TEMI.length ? TEMI : [["", "", 0], ["", "", 0], ["", "", 0]];
  for (const [i, x] of f.entries()) { const m = i - (f.length - 1) / 2, e = c.el(`<div class="foglio">${x[0] ? `${c.ic(x[1])}<b>${x[0]}</b>` : ""}${grigie(80, 60)}</div>`, fogli), p = `translate(${m * Math.min(tel.matches ? 78 : 100, (tel.matches ? 232 : 360) / Math.max(1, f.length - 1))}px,${Math.abs(m) * 12}px) rotate(${m * 5}deg)`;
    posa(c, e, [{opacity: 0, transform: "translateY(200px) scale(.8)"}, {opacity: 1, transform: `translate(${m * 30}px,-34px)`, offset: .6}, {opacity: 1, transform: p}], 720, {curva: PIANA}); if (!(await vai(c, 150))) return; }
  await c.aspetta(720);
});

/* ================= TRATTATIVE ================= */
/* binari per stato: ogni trattativa scivola sul suo */
reg("trattative", async c => {
  let r = L(c.dati.righe).map(x => ({a: x.cliente || x.nome || "", b: x.auto || "", s: x.stato_nome || ""})); if (!r.length) r = voci(c).map(x => ({...due(x), s: ""}));
  const tot = c.dati.totale || r.length; r = r.slice(0, max(6, 4)); const g = new Map(); r.forEach(x => { g.has(x.s) || g.set(x.s, []); g.get(x.s).push(x); });
  const s = casa(c, "binari", ""); if (!r.length && vuoto(c)) { c.entra(c.el('<div class="nxk-corsia"><i></i></div>', s), 500); return; } if (!r.length) g.set("", [{}, {}, {}]);
  let k = 0; for (const [st, righe] of g) { const b = c.el(`<section class="nxk-corsia">${st ? `<h4>${esc(st)}<span>${righe.length}</span></h4>` : ""}<i></i></section>`, s);
    c.muovi(b.querySelector("i"), [{transform: "scaleX(0)"}, {transform: "none"}], 480); if (st) c.entra(b.querySelector("h4"), 380, {da: "translateX(-24px)"}); if (!(await vai(c, 130))) return;
    for (const x of righe) { const e = riga(c, b, x); c.muovi(e, [{opacity: 0, transform: `translateX(${k % 2 ? 420 : 520}px) skewX(-10deg)`}, {opacity: 1, transform: "translateX(-14px) skewX(3deg)", offset: .72}, {opacity: 1, transform: "none"}], 680); k++; if (!(await vai(c, 170))) return; } }
  altre(c, s, tot - r.length); await c.aspetta(420);
});
/* la pedina avanza di una casella e pianta la bandierina col prossimo passo */
reg("aggiorna_trattativa", async c => {
  const t = R(c), n = nome(c, true), q = quando(t), v = importi(t)[0], si = fatto(c, /\b(?:aggiornat|segnat|spostat|salvat|mess|chius|registrat)[oae]/i);
  const s = casa(c, "passo", `<svg class="via" viewBox="0 0 520 220" aria-hidden="true"><path class="sotto" d="M40 170C140 170 130 60 250 60S390 150 480 120"/><path class="sopra" pathLength="1" d="M40 170C140 170 130 60 250 60"/><path class="poi" pathLength="1" d="M250 60C370 60 390 150 480 120"/><circle cx="40" cy="170" r="9"/><circle cx="250" cy="60" r="9"/><circle cx="480" cy="120" r="9"/></svg><div class="pedina">${volto(c, n, "g")}</div><div class="bandiera"><i></i><b>${q ? esc(maiusc(q)) : grigie(100)}</b></div><article class="nxk-nota"><p>${n ? "" : grigie(60)}</p>${v ? "<strong></strong>" : ""}${grigie(88, 64)}</article>`);
  const via = s.querySelector(".via"), ped = s.querySelector(".pedina"), w = via.clientWidth / 520, h = via.clientHeight / 220, px = (x, y) => `translate(${x * w}px,${y * h}px)`, nota = s.querySelector(".nxk-nota"), ban = s.querySelector(".bandiera"); ban.style.opacity = 0;
  c.entra(via, 480); linea(c, via.querySelector(".sopra"), 700, {ritardo: 120}); await c.muovi(ped, [{opacity: 0, transform: px(40, 170) + " scale(.2)"}, {opacity: 1, transform: px(40, 170), offset: .25}, {transform: px(135, 118), offset: .55}, {transform: px(180, 76), offset: .75}, {transform: px(250, 60)}], 900, {resta: true}); ped.style.transform = px(250, 60); if (!c.vivo()) return;
  c.entra(nota, 480, {da: "translateY(80px)"}); if (n) await c.scrivi(nota.querySelector("p"), n, 24); if (v) contaSoldi(c, nota.querySelector("strong"), v.v, v.txt, 700);
  if (!si) return void dondola(c, nota); if (!(await vai(c, 220))) return; via.classList.add("oltre"); linea(c, via.querySelector(".poi"), 620);
  await posa(c, ped, [{transform: px(250, 60)}, {transform: px(312, 40) + " scale(1.14)", offset: .3}, {transform: px(390, 84) + " scale(1.1)", offset: .65}, {transform: px(480, 120)}], 700); if (!c.vivo()) return;
  c.spinta(.7); posa(c, ban, [{opacity: 0, transform: "translateY(-90px) rotate(12deg)"}, {opacity: 1, transform: "none"}], 420, {curva: GIU}); c.muovi(ban.querySelector("b"), [{transform: "scaleX(0)"}, {transform: "none"}], 420, {ritardo: 300, curva: c.MOLLA}); if (!(await vai(c, 420))) return; await c.timbro(nota, "Aggiornata");
});

/* ================= CHAT ================= */
const telefono = (dentro, sotto = "") => `<div class="nxk-tel"><u></u><div class="nxk-dentro">${dentro}</div>${sotto}</div>`;
/* il messaggio si scrive nel telefono; il tasto manda aspetta il tocco del titolare */
reg("messaggio_cliente", async c => {
  const n = nome(c), testo = String(c.dati.testo || "") || cita(R(c)), manca = c.dati.manca;
  const s = casa(c, "scrive", telefono(`<header>${volto(c, n)}<b>${esc(n)}</b></header><div class="nxk-bolle"></div>`, `<footer><i></i><span class="manda">${c.ic("invia")}</span></footer>`)), t = s.firstElementChild, b = s.querySelector(".nxk-bolle");
  await c.entra(t, 680, {da: "translateY(70%) rotate(8deg)"}); if (!c.vivo()) return;
  const barra = s.querySelector("footer i"); barra.innerHTML = "<u></u>"; c.muovi(barra.firstChild, [{opacity: 1}, {opacity: 0}, {opacity: 1}], 420, {volte: 2}); if (!(await vai(c, 560))) return;
  const m = c.el(`<div class="nxk-b mia bozza">${testo ? "" : grigie(100, 82, 54)}</div>`, b); c.muovi(m, [{opacity: 0, transform: "translateY(150px) scale(.5)"}, {opacity: 1, transform: "none"}], 520, {curva: c.MOLLA});
  if (testo) await c.scrivi(m, testo.length > 300 ? testo.slice(0, 297) + "…" : testo, testo.length > 80 ? 10 : 20); if (!c.vivo()) return;
  if (manca) c.entra(c.el(`<p class="nxk-manca">${c.ic("attenzione")}<span>${esc(String(manca))}</span></p>`, b), 420);
  const x = s.querySelector(".manda"); x.classList.add("su"); c.spinta(.5); await c.muovi(x, [{transform: "scale(.5)"}, {transform: "scale(1.3)"}, {transform: "none"}, {transform: "scale(1.14)"}, {transform: "none"}], 900); return tasti(c);
});
/* un messaggio solo che raggiunge tanti telefoni, uno alla volta, col tempo che gira in mezzo */
reg("scrivi_su_whatsapp", async c => {
  const t = R(c), m = /(\d{1,3})\s+(?:contatti|clienti|persone|numeri|messaggi|destinatari)/i.exec(t), n = m ? Math.min(+m[1], 10) : 6, testo = cita(t), futuro = /\b(?:verr[àa]|verranno|sar[àa]|saranno|pront[oi]|prima|vuoi|posso|aspetto|attesa|da (?:mandare|inviare))\b/i.test(t), corre = !futuro && fatto(c, /\b(?:sto (?:mandando|inviando)|in coda|avviat|partit|partono|parto|programmat)/i), inviato = !futuro && !corre && !/\ball[ae] volta\b/i.test(t) && buono(c) && !NEG.test(t) && /\b(?:inviat|mandat)[oaie]\b/i.test(t), si = corre || inviato, rotto = c.out.ok === false || c.out.errore || /\b(?:errore|fallit\w|riuscit\w|riesco|impossibile)\b/i.test(t);
  const dice = (x, cl = "") => c.entra(c.el(`<p class="nxk-detto stato ${cl}">${x}</p>`, s), 420);
  const s = casa(c, "tanti", `<div class="giro">${Array.from({length: n}, (_, i) => `<span class="mini" style="--a:${i / n}turn"><i></i></span>`).join("")}</div><div class="nxk-b mia centro">${testo ? esc(testo.length > 90 ? testo.slice(0, 88) + "…" : testo) : grigie(100, 70)}</div><svg class="lancia" viewBox="0 0 200 200" aria-hidden="true"><circle cx="100" cy="100" r="92"/><path pathLength="1" d="M100 8a92 92 0 1 1-.1 0"/></svg>${m ? `<p class="quanti"><b></b> ${esc(m[0].replace(/^\d+\s+/, ""))}</p>` : ""}`), mini = [...s.querySelectorAll(".mini")];
  mini.forEach((x, i) => c.muovi(x.firstChild, [{opacity: 0, transform: "scale(.2)"}, {opacity: 1, transform: "none"}], 420, {ritardo: 180 + i * 40, curva: c.MOLLA})); await c.entra(s.querySelector(".centro"), 560, {da: "scale(.4)"}); if (!c.vivo()) return;
  if (m) c.conta(s.querySelector(".quanti b"), 0, +m[1], 900); if (!si) { if (!rotto) { s.querySelector(".lancia path").style.opacity = 0; await dice("In attesa del tuo sì"); } return tasti(c); } linea(c, s.querySelector(".lancia path"), n * 190, {curva: "linear"});
  const r = tel.matches ? 140 : 205;
  for (const [i, x] of mini.entries()) { const a = i / n * 6.283 - 1.571, v = c.el('<i class="nxk-volo"></i>', s); c.muovi(v, [{opacity: 1, transform: "scale(.7)"}, {opacity: 1, transform: `translate(${Math.cos(a) * r}px,${Math.sin(a) * r}px)`}], 260).then(() => v.remove()); if (!(await vai(c, 180))) return; if (inviato) x.classList.add("preso"); c.muovi(x.firstChild, [{transform: "scale(1.24)"}, {transform: "none"}], 340, {curva: c.MOLLA}); }
  await dice(inviato ? "Inviato" : "In partenza", inviato ? "verde" : ""); return tasti(c);
});
/* le notifiche piovono sullo schermo bloccato, il telefono vibra */
reg("messaggi_clienti", async c => {
  const v = voci(c).map(due), s = casa(c, "avvisi", telefono('<div class="nxk-pila"></div>')), t = s.firstElementChild, p = s.querySelector(".nxk-pila"), q = max(5, 4);
  await c.entra(t, 620, {da: "translateY(60%) scale(.9)"}); if (!c.vivo()) return; if (!v.length && vuoto(c)) return void c.muovi(t, [{opacity: 1}, {opacity: .55}, {opacity: 1}], 900);
  for (const x of v.length ? v.slice(0, q) : [{}, {}, {}]) { const e = riga(c, p, x); p.prepend(e); c.muovi(e, [{opacity: 0, transform: "translateY(-90px) scale(.8)"}, {opacity: 1, transform: "none"}], 520, {curva: c.MOLLA}); [...p.children].slice(1).forEach(y => c.muovi(y, [{transform: `translateY(${-e.offsetHeight - 8}px)`}, {transform: "none"}], 420)); c.muovi(t, [{transform: "rotate(-.8deg)"}, {transform: "rotate(.8deg)"}, {transform: "none"}], 110, {volte: 2}); if (!(await vai(c, 380))) return; }
  altre(c, p, v.length - q); await c.aspetta(300);
});
/* botta e risposta: la bolla del cliente, i puntini, la nostra che parte */
reg("rispondi_cliente", async c => {
  const t = R(c), n = nome(c, true), testo = cita(t), si = fatto(c, /\b(?:rispost|mandat|inviat|scritt|partit)[oa]?/i);
  const s = casa(c, "botta", `<div class="sua">${volto(c, n, "g")}<div class="nxk-b">${grigie(100, 66)}</div></div><div class="nxk-b mia punti"><i></i><i></i><i></i></div>`), sua = s.querySelector(".sua"), pt = s.querySelector(".punti");
  if (n) c.el(`<small>${esc(n)}</small>`, sua); await c.entra(sua, 560, {da: "translateX(-140px) rotate(-6deg)"}); if (!c.vivo()) return;
  c.entra(pt, 380, {da: "scale(.3)"}); pt.querySelectorAll("i").forEach((x, i) => c.muovi(x, [{transform: "none"}, {transform: "translateY(-9px)"}, {transform: "none"}], 420, {ritardo: i * 120, volte: 2})); if (!(await vai(c, 960))) return;
  pt.className = "nxk-b mia grande"; pt.innerHTML = testo ? "" : grigie(100, 88, 58); c.muovi(pt, [{transform: "scale(.72)"}, {transform: "scale(1.04)", offset: .6}, {transform: "none"}], 420); if (testo) await c.scrivi(pt, testo, testo.length > 70 ? 11 : 20); if (!si || !c.vivo()) return tasti(c);
  c.spinta(1); await c.muovi(pt, [{transform: "none"}, {transform: "translate(-14px,16px) scale(.96)", offset: .3}, {transform: "translate(26px,-34px) rotate(1.6deg)", offset: .62}, {transform: "none"}], 620); if (!c.vivo()) return;
  const k = c.el('<svg class="nxk-spunte" viewBox="0 0 40 24" aria-hidden="true"><path pathLength="1" d="M3 13l6 6L21 6"/><path pathLength="1" d="M16 17l2 2L31 6"/></svg>', s); k.querySelectorAll("path").forEach((x, i) => linea(c, x, 300, {ritardo: i * 180})); await c.aspetta(600); return tasti(c);
});
/* il filo tra cliente e assistente: si ferma e si siede il titolare, o riparte e torna Jarvis */
reg("chat_cliente", async c => {
  const t = R(c), n = nome(c, true), si = buono(c) && !/\b(?:quale|errore|non (?:trovo|ho trovato|riesco|sono riuscit\w))\b/i.test(t), via = /\b(?:riprend|ricominci|riparto|torn[oa] a rispond|di nuovo)/i.test(t), stop = !via && /\b(?:ferm|non (?:gli |le )?rispond|ci pensi tu|paus|smett|zitt)/i.test(t);
  const s = casa(c, "filo", `<div class="capo">${volto(c, n, "xg")}<b>${esc(n)}</b></div><svg class="corda" viewBox="0 0 300 40" preserveAspectRatio="none" aria-hidden="true"><path d="M0 20H300"/></svg><div class="posto"><span class="jv"></span><span class="tu">${omino}</span></div><div class="leva"><i></i><i></i></div>`), corda = s.querySelector(".corda path"), jv = s.querySelector(".jv"), tu = s.querySelector(".tu"), leva = s.querySelector(".leva"), giu = {opacity: 0, transform: "translateY(110%) scale(.6)"}, su = {opacity: 1, transform: "none"};
  if (via) { jv.style.opacity = 0; leva.classList.add("play"); } else tu.style.opacity = 0;
  c.entra(s.querySelector(".capo"), 520, {da: "translateX(-120px)"}); c.entra(s.querySelector(".posto"), 520, {da: "translateX(120px)"}); if (!via) c.muovi(corda, [{strokeDashoffset: 0}, {strokeDashoffset: -96}], 1100, {curva: "linear"}); leva.style.opacity = 0; if (!(await vai(c, 1000))) return; if (!si || !(via || stop)) return;
  await posa(c, leva, [{opacity: 0, transform: "translateY(-160px) scale(1.5)"}, {opacity: 1, transform: "scale(.9)", offset: .7}, {opacity: 1, transform: "none"}], 440, {curva: GIU}); if (!c.vivo()) return; c.spinta(1); c.muovi(s, [{transform: "translateY(6px)"}, {transform: "none"}], 300, {curva: c.MOLLA}); s.classList.add(stop ? "ferma" : "corre");
  if (via) c.muovi(corda, [{strokeDashoffset: 0}, {strokeDashoffset: -192}], 1700, {curva: "linear"}); await Promise.all([posa(c, stop ? jv : tu, [su, giu], 460), posa(c, stop ? tu : jv, [{opacity: 0, transform: "translateY(-110%) scale(.6)"}, su], 620, {ritardo: 180, curva: c.MOLLA})]); if (!c.vivo()) return;
  c.entra(c.el(`<p class="esito">${stop ? "Rispondi tu" : "Risponde Jarvis"}</p>`, s), 420); await c.aspetta(400);
});
/* tubi trasparenti, uno per canale: le palline cadono fino al conto */
reg("riepilogo_connect", async c => {
  const t = R(c), v = []; for (const m of t.matchAll(/(\p{Lu}[\p{L} .]{1,22}?)\s*(?::|–|-|\()\s*(\d{1,4})\b|\b(\d{1,4})(?:\s+(?:conversazion\w+|chat|messagg\w+))?\s+(?:su|da|in)\s+(\p{Lu}\p{L}+)/gu)) v.push({e: (m[1] || m[4]).trim(), n: +(m[2] || m[3])});
  const d = v.slice(0, max(5, 4)), top = Math.max(1, ...d.map(x => x.n)), s = casa(c, "tubi", (d.length ? d : [{}, {}, {}]).map(x => `<div class="tubo"><b>${x.n != null ? "0" : ""}</b><div></div>${x.e ? `<small>${esc(x.e)}</small>` : grigie(60)}</div>`).join("")), tt = [...s.children];
  tt.forEach((x, i) => c.muovi(x, [{opacity: 0, transform: "scaleY(.1)"}, {opacity: 1, transform: "none"}], 520, {ritardo: i * 80, curva: c.MOLLA})); if (!(await vai(c, 560 + tt.length * 60))) return;
  d.forEach((x, i) => { const k = x.n ? Math.max(1, Math.round(x.n / top * Math.min(8, Math.max(top, 1)))) : 0, u = tt[i].querySelector("div"); for (let j = 0; j < k; j++) { const p = c.el("<i></i>", u); c.muovi(p, [{opacity: 0, transform: "translateY(-340px)"}, {opacity: 1, transform: "translateY(0)", offset: .7}, {transform: "translateY(-14px)", offset: .85}, {opacity: 1, transform: "none"}], 620, {ritardo: j * 130 + i * 70, curva: GIU}); } c.conta(tt[i].querySelector("b"), 0, x.n, 500 + k * 130); });
  await c.aspetta(d.length ? 1700 : 300);
});

/* ================= POSTA ================= */
/* la fessura della cassetta: le buste cadono e si aprono in righe */
reg("posta", async c => {
  const v = voci(c).map(due), q = max(4, 4), s = casa(c, "cassetta", '<div class="fessura"><i></i></div><div class="caduta"></div>'), f = s.querySelector(".fessura"), d = s.querySelector(".caduta"); await c.entra(f, 480, {da: "translateY(-60px)"}); if (!c.vivo()) return;
  if (!v.length && vuoto(c)) return void c.muovi(f.firstChild, [{transform: "none"}, {transform: "rotateX(60deg)"}, {transform: "none"}], 700);
  for (const [i, x] of (v.length ? v.slice(0, q) : [{}, {}, {}]).entries()) { const e = riga(c, d, {...x, icona: "posta", cl: "lett"}); c.muovi(f.firstChild, [{transform: "none"}, {transform: "rotateX(62deg)"}, {transform: "none"}], 420); c.muovi(e, [{opacity: 0, transform: `translateY(${-90 - i * 74}px) scale(.5,.2)`}, {opacity: 1, transform: `translateY(12px) rotate(${i % 2 ? 4 : -4}deg)`, offset: .66}, {opacity: 1, transform: "none"}], 620, {curva: PIANA}); if (!(await vai(c, 330))) return; }
  altre(c, d, v.length - q); await c.aspetta(420);
});
/* la penna scrive la risposta e il foglio resta mezzo fuori dalla busta: la manda il titolare */
reg("rispondi", async c => {
  const testo = cita(R(c)), n = nome(c, true), s = casa(c, "penna", busta(`<p>${testo ? "" : grigie(96, 88, 92, 60)}</p>`, n ? `<b>${esc(n)}</b>` : "")), b = s.firstElementChild, l = b.querySelector(".lettera"), pn = c.el('<svg class="nxk-stilo" viewBox="0 0 80 80" aria-hidden="true"><path d="M8 72l6-22L58 6l16 16-44 44z"/><path d="M8 72l12-12"/></svg>', l);
  b.classList.add("aperta"); await c.entra(b, 560, {da: "translateY(120px)"}); if (!c.vivo()) return; await posa(c, l, [{transform: "none"}, {transform: "translateY(-66%)"}], 520, {curva: c.MOLLA}); if (!c.vivo()) return;
  const w = l.clientWidth - 70, pv = c.muovi(pn, [{transform: "translate(0,0)"}, {transform: `translate(${w}px,4px) rotate(6deg)`, offset: .3}, {transform: "translate(0,30px)", offset: .36}, {transform: `translate(${w}px,34px) rotate(6deg)`, offset: .64}, {transform: "translate(0,60px)", offset: .7}, {transform: `translate(${w * .6}px,64px)`}], 1500, {curva: "linear"});
  if (testo) await Promise.all([pv, c.scrivi(l.querySelector("p"), testo.length > 150 ? testo.slice(0, 137) + "…" : testo, Math.min(22, 1400 / testo.length))]); else { l.querySelectorAll(".nxk-g").forEach((g, i) => c.muovi(g, [{transform: "scaleX(0)"}, {transform: "none"}], 360, {ritardo: i * 370})); await pv; } if (!c.vivo()) return;
  await posa(c, pn, [{opacity: 1, transform: `translate(${w * .6}px,64px)`}, {opacity: 0, transform: `translate(${w + 80}px,-60px) rotate(40deg)`}], 360); if (!c.vivo()) return; await posa(c, l, [{transform: "translateY(-66%)"}, {transform: "translateY(-54%)"}], 480, {curva: PIANA}); return tasti(c);
});
/* la busta si chiude, l'annullo postale batte, parte lasciando la scia */
reg("invia_email", async c => {
  const t = R(c), a = mail(t) || nome(c, true), si = fatto(c, /\b(?:inviat|mandat|partit|spedit)[oa]/i), s = casa(c, "vola", `<svg class="scia" viewBox="0 0 400 200" aria-hidden="true"><path pathLength="1" d="M4 190C120 190 210 160 290 60"/><path pathLength="1" d="M40 198C150 196 230 170 300 90"/></svg>` + busta(grigie(90, 80, 86), a ? `<b>${esc(a)}</b>` : grigie(40, 28))), b = s.querySelector(".nxk-busta"), l = b.querySelector(".lettera"), k = b.querySelector(".lembo"); b.classList.add("aperta"); l.style.transform = "translateY(-50%)";
  s.querySelector(".scia").style.opacity = 0; await c.entra(b, 520, {da: "translateY(100px)"}); if (!c.vivo()) return; if (!si) return tasti(c); await posa(c, l, [{transform: "translateY(-50%)"}, {transform: "none"}], 520, {curva: PIANA}); if (!c.vivo()) return;
  b.classList.remove("aperta"); b.classList.add("chiusa"); await c.muovi(k, [{transform: "rotateX(180deg)"}, {transform: "none"}], 460, {curva: PIANA}); if (!c.vivo()) return;
  const an = c.el('<svg class="nxk-annullo" viewBox="0 0 190 90" aria-hidden="true"><circle cx="45" cy="45" r="38"/><circle cx="45" cy="45" r="28"/><path d="M92 26q12-9 24 0t24 0 24 0 24 0M92 45q12-9 24 0t24 0 24 0 24 0M92 64q12-9 24 0t24 0 24 0 24 0"/><path class="ok" d="M34 46l8 8 15-17"/></svg>', b); await c.muovi(an, [{opacity: 0, transform: "scale(2) rotate(14deg)"}, {opacity: 1, transform: "none"}], 300, {curva: GIU}); c.spinta(1); c.muovi(b, [{transform: "translateY(6px)"}, {transform: "none"}], 260); if (!(await vai(c, 320))) return;
  s.querySelector(".scia").style.opacity = 1; s.querySelectorAll(".scia path").forEach((x, i) => linea(c, x, 620, {ritardo: 160 + i * 90})); await posa(c, b, [{transform: "none"}, {transform: "translate(-7%,12%) rotate(4deg) scale(.95)", offset: .28}, {transform: "translate(9%,-24%) rotate(-10deg) scale(.86)"}], 820, {curva: PIANA}); if (!c.vivo()) return;
  c.entra(c.el('<p class="nxk-detto verde">Inviata</p>', s), 420); await c.aspetta(380);
});
const COLL = /\b(?:già collegat|è collegat|risulta collegat|collegat[ao] (?:e|ed) )/i, gia = c => buono(c) && COLL.test(R(c)) && !/\bnon (?:è|risulta|hai)\b[^.]*collegat/i.test(R(c));
/* spina e presa: entra solo se la casella è già collegata, se no aspetta */
reg("collega_email", async c => {
  const g = gia(c), a = mail(R(c)), s = casa(c, "spina", `<div class="lato">${c.ic("posta")}</div><svg class="cavo" viewBox="0 0 420 160" aria-hidden="true"><path pathLength="1" d="M20 80C70 150 110 20 160 80"/><g class="maschio"><rect x="160" y="58" width="52" height="44" rx="12"/><path d="M212 70h18M212 90h18"/></g><g class="femmina"><rect x="262" y="54" width="48" height="52" rx="14"/><path d="M262 70h12M262 90h12"/></g><path pathLength="1" d="M310 80C350 10 370 140 404 80"/></svg><div class="lato jv"></div>${a ? `<p class="nxk-detto">${esc(a)}</p>` : ""}`), sv = s.querySelector(".cavo"), m = sv.querySelector(".maschio");
  s.querySelectorAll(".lato").forEach((x, i) => c.entra(x, 520, {da: `translateX(${i ? 90 : -90}px) scale(.6)`})); sv.querySelectorAll(":scope>path").forEach(x => linea(c, x, 700, {ritardo: 200})); c.muovi(sv.querySelector(".femmina"), [{opacity: 0}, {opacity: 1}], 400, {ritardo: 300}); await c.muovi(m, [{opacity: 0, transform: "translateX(-70px)"}, {opacity: 1, transform: "none"}], 620, {ritardo: 420}); if (!c.vivo()) return;
  if (g) { s.classList.add("dentro"); await posa(c, m, [{transform: "none"}, {transform: "translateX(-16px)", offset: .4}, {transform: "translateX(32px)"}], 520, {curva: GIU}); if (!c.vivo()) return; c.spinta(1); s.classList.add("viva"); const r = sv.getBoundingClientRect(), q = c.scena.getBoundingClientRect(); const z = window.StudioPalco.misura(); c.scintille((r.left - q.left + r.width * .62) / z, (r.top - q.top + r.height / 2) / z, 12); await c.aspetta(500); }
  else await c.muovi(m, [{transform: "none"}, {transform: "translateX(16px)"}, {transform: "none"}], 760, {volte: 2, curva: "ease-in-out"}); return tasti(c);
});
/* solo lettura: il vetro con l'occhio che si apre, la chiave che gira solo se è già collegata */
reg("collega_gmail", async c => {
  const g = gia(c), a = mail(R(c)), s = casa(c, "vetro", `<div class="teca"><div class="righe">${grigie(88, 70, 80, 52)}</div><svg class="occhio" viewBox="0 0 120 80" aria-hidden="true"><path class="palp" d="M6 40Q60-14 114 40Q60 94 6 40z"/><circle cx="60" cy="40" r="17"/><path class="chiuso" d="M6 40Q60 78 114 40"/></svg></div><div class="serr"><div class="toppa"><i></i></div><svg class="chiave" viewBox="0 0 150 60" aria-hidden="true"><circle cx="30" cy="30" r="20"/><circle cx="30" cy="30" r="7"/><path d="M50 30h88M112 30v16M130 30v20"/></svg></div>${a ? `<p class="nxk-detto">${esc(a)}</p>` : ""}`), k = s.querySelector(".chiave");
  c.entra(s.querySelector(".teca"), 560, {da: "scale(.8) rotateX(30deg)"}); c.entra(s.querySelector(".toppa"), 420, {ritardo: 300, da: "scale(0)"}); await c.muovi(k, [{opacity: 0, transform: "translate(-220px,30px) rotate(-30deg)"}, {opacity: 1, transform: "none"}], 760, {ritardo: 360}); if (!c.vivo()) return;
  if (g) { await posa(c, k, [{transform: "none"}, {transform: "translateX(34px)", offset: .45}, {transform: "translateX(34px) rotateX(180deg)"}], 720, {curva: PIANA}); if (!c.vivo()) return; s.classList.add("vede"); c.spinta(.9); await c.muovi(s.querySelector(".palp"), [{transform: "scaleY(.05)"}, {transform: "scaleY(1.12)", offset: .7}, {transform: "none"}], 520); await c.aspetta(200); }
  else await c.muovi(k, [{transform: "none"}, {transform: "translateX(12px) rotate(-3deg)"}, {transform: "none"}], 760, {volte: 2, curva: "ease-in-out"}); return tasti(c);
});

/* ================= ASSISTENTE ================= */
/* l'interruttore grande: acceso, le bolle ricevono risposta; spento, sbiadiscono */
reg("assistente_clienti", async c => {
  const t = R(c), off = /\b(?:spent[oa]|disattivat[oa]|spengo|in pausa)\b/i.test(t), on = !off && /\b(?:acces[oa]|attiv[oa]|attivat[oa]|accendo)\b/i.test(t) && !/\bnon (?:è|risulta)\b/i.test(t), sa = buono(c) && (on || off);
  const s = casa(c, "leva", `<div class="intorno">${[0, 1, 2, 3].map(i => `<span class="nxk-b q${i}">${grigie(100, 60)}</span>`).join("")}</div><div class="nxk-interr"><i></i></div><p class="nxk-detto"></p>`), k = s.querySelector(".nxk-interr"), p = k.firstChild, q = [...s.querySelectorAll(".nxk-b")], d = tel.matches ? 76 : 104;
  if (off) k.classList.add("su"); c.entra(k, 560, {da: "scale(.5)"}); q.forEach((x, i) => c.entra(x, 480, {ritardo: 160 + i * 110, da: `translate(${i % 2 ? 90 : -90}px,${i < 2 ? -40 : 40}px) scale(.6)`})); if (!(await vai(c, 900)) || !sa) return;
  k.classList.toggle("su", on); posa(c, p, on ? [{transform: "none"}, {transform: `translateX(${d * .5}px) scaleX(1.25)`, offset: .5}, {transform: `translateX(${d}px)`}] : [{transform: `translateX(${d}px)`}, {transform: `translateX(${d * .5}px) scaleX(1.25)`, offset: .5}, {transform: "translateX(0)"}], 460, {curva: PIANA}); c.spinta(on ? 1 : .4); if (!(await vai(c, 420))) return;
  for (const x of q) { x.classList.add(on ? "risposta" : "spenta"); if (on) c.muovi(x, [{transform: "none"}, {transform: "scale(1.12)"}, {transform: "none"}], 380); else c.muovi(x, [{opacity: 1}, {opacity: .35}], 380); if (!(await vai(c, 150))) return; } const e = s.querySelector(".nxk-detto"); e.textContent = on ? "Acceso" : "Spento"; if (on) e.classList.add("verde"); c.entra(e, 420); await c.aspetta(360);
});
/* mazzo di domande: si voltano una a una */
reg("richieste_clienti", async c => {
  const v = voci(c).map(due), q = 4, s = casa(c, "mazzo", ""); if (!v.length && vuoto(c)) return void c.entra(c.el('<div class="nxk-dom coperta"><svg viewBox="0 0 24 24"><path pathLength="1" d="M5 12.500l4.500 4.500L19 7.500"/></svg></div>', s), 560);
  const k = (v.length ? v.slice(0, q) : [{}, {}, {}]).map((x, i) => { const e = c.el(`<div class="nxk-dom"><span>?</span><div>${x.a ? `<b>${esc(x.a)}</b>${x.b ? `<small>${esc(x.b)}</small>` : ""}` : grigie(54, 84)}</div></div>`, s); c.muovi(e, [{opacity: 0, transform: `translateY(${180 - i * 70}px) rotate(${(i - 1.5) * 7}deg) scale(.86)`}, {opacity: 1, transform: `translateY(${120 - i * 70}px) rotate(${(i - 1.5) * 5}deg) scale(.9)`, offset: .45}, {opacity: 1, transform: "none"}], 1000, {ritardo: i * 80, curva: PIANA}); return e; }); if (!(await vai(c, 1050))) return;
  for (const e of k) { c.muovi(e, [{transform: "rotateX(0)"}, {transform: "rotateX(88deg)"}, {transform: "none"}], 420); if (!(await vai(c, 200))) return; e.classList.add("letta"); } altre(c, s, v.length - q); await c.aspetta(420);
});
/* la domanda si volta e dietro c'è la risposta, che va al cliente */
reg("rispondi_richiesta", async c => {
  const t = R(c), n = nome(c, true), x = cita(t), v = /preventiv/i.test(t), eu = x ? null : importi(t)[0], si = fatto(c, /\b(?:mandat|inviat|rispost|partit|girat)[oa]/i), s = casa(c, "volta", `<div class="gira"><div class="lato a"><span>?</span></div><div class="lato b">${v ? c.ic("fatture") : c.ic("chat")}<p>${x ? "" : v ? "Preventivo" : grigie(100, 88, 60)}</p>${eu ? "<strong></strong>" : ""}</div></div><svg class="arco" viewBox="0 0 300 80" aria-hidden="true"><path pathLength="1" d="M10 6Q150 96 290 40"/></svg><div class="arrivo">${volto(c, n, "g")}<b>${esc(n)}</b></div>`), g = s.querySelector(".gira"), a = s.querySelector(".arrivo"), ar = s.querySelector(".arco");
  ar.style.opacity = 0; c.entra(a, 480, {ritardo: 200, da: "translateY(60px)"}); await c.entra(g, 560, {da: "translateY(-70px) scale(.8)"}); if (!c.vivo()) return; await posa(c, g, [{transform: "rotateY(0)"}, {transform: "rotateY(90deg) scale(1.06)", offset: .5}, {transform: "rotateY(180deg)"}], 760, {curva: PIANA}); if (!c.vivo()) return;
  if (eu) contaSoldi(c, s.querySelector("strong"), eu.v, eu.txt, 700); if (x) await c.scrivi(s.querySelector(".b p"), x.length > 160 ? x.slice(0, 137) + "…" : x, x.length > 60 ? 11 : 20); if (!si || !(await vai(c, 200))) return tasti(c);
  ar.style.opacity = 1; linea(c, ar.querySelector("path"), 520); const f = c.el(`<i class="nxk-foglietto">${c.ic(v ? "fatture" : "chat")}</i>`, s); await posa(c, f, [{opacity: 0, transform: "translateY(-120px) scale(1.5)"}, {opacity: 1, transform: "translateY(-10px) rotate(-10deg)", offset: .5}, {opacity: 0, transform: "translateY(96px) scale(.3)"}], 760); if (!c.vivo()) return; await c.timbro(a, "Mandata"); return tasti(c);
});
/* la domanda si accartoccia e finisce nel cestino */
reg("chiudi_richiesta", async c => {
  const n = nome(c, true), si = fatto(c, /\b(?:chius|tolt|archiviat|rimoss|segnat)[oa]/i), s = casa(c, "cestino", `<div class="nxk-dom letta"><span>?</span><div>${n ? `<b>${esc(n)}</b>` : grigie(54)}${grigie(84)}</div></div><svg class="palla" viewBox="0 0 80 80" aria-hidden="true"><path d="M40 6l20 8 14 20-4 24-20 16-24-2L8 54 8 28 22 12z"/><path class="p" d="M22 12l16 18 22-16M38 30L8 40M38 30l12 24 24-20M50 54l0 20M50 54L26 72"/></svg><svg class="cesto" viewBox="0 0 160 150" aria-hidden="true"><path d="M14 14h132l-14 128a8 8 0 0 1-8 6H36a8 8 0 0 1-8-6z"/><path class="p" d="M22 50h116M26 86h108M50 16l8 130M110 16l-8 130M80 16v130"/></svg>`), d = s.querySelector(".nxk-dom"), p = s.querySelector(".palla"), k = s.querySelector(".cesto"); p.style.opacity = 0;
  c.entra(k, 520, {ritardo: 160, da: "translateY(120px)"}); await c.entra(d, 520); if (!si || !(await vai(c, 420))) return;
  posa(c, d, [{opacity: 1, transform: "none"}, {opacity: 1, transform: "scale(.7,.8) rotate(-6deg) skewX(8deg)", offset: .5}, {opacity: 0, transform: "scale(.16,.5) rotate(20deg)"}], 420, {curva: GIU}); if (!(await vai(c, 300))) return;
  const y = (k.getBoundingClientRect().top - p.getBoundingClientRect().top) / window.StudioPalco.misura(); posa(c, p, [{opacity: 1, transform: "scale(1.5)"}, {opacity: 1, transform: `translate(30px,-90px) rotate(160deg)`, offset: .4}, {opacity: 1, transform: `translate(4px,${y - 10}px) rotate(330deg) scale(.9)`, offset: .82}, {opacity: 1, transform: `translate(0,${y + 52}px) rotate(380deg) scale(.8)`}], 820, {curva: "linear"}); if (!(await vai(c, 720))) return;
  c.spinta(.8); await c.muovi(k, [{transform: "none"}, {transform: "rotate(4deg) translateY(4px)"}, {transform: "rotate(-3deg)"}, {transform: "none"}], 440); if (c.vivo()) { c.entra(c.el('<p class="nxk-detto">Tolta dall’elenco</p>', s), 420); await c.aspetta(360); }
});
/* il libro si apre, si sfoglia, i segnalibri restano fuori */
reg("sapere_assistente", async c => {
  const t = R(c), TEMI = [["Garanzia", /garanzi/i], ["Officina", /officin/i], ["Consegna", /consegn|trasport/i], ["Documenti", /document|passaggi/i], ["Pagamenti", /pagament|finanziament|acconto|caparra/i], ["Permute", /permut/i], ["Orari", /orari/i]].filter(x => x[1].test(t)).slice(0, 5), x = cita(t);
  const s = casa(c, "libro", `<div class="segni"></div><div class="pag sx">${grigie(84, 92, 70, 88, 50)}</div><div class="pag dx"><p>${x ? "" : grigie(90, 76, 88, 62)}</p></div><i class="sfoglia"></i><i class="sfoglia"></i><i class="sfoglia"></i>`), dx = s.querySelector(".dx");
  c.muovi(s.querySelector(".sx"), [{opacity: 0, transform: "rotateY(170deg)"}, {opacity: 1, transform: "none"}], 760, {curva: PIANA}); c.entra(dx, 480); if (!(await vai(c, 620))) return;
  s.querySelectorAll(".sfoglia").forEach((e, i) => { posa(c, e, [{opacity: 1, transform: "none"}, {opacity: 1, transform: "rotateY(-172deg)", offset: .96}, {opacity: 0, transform: "rotateY(-180deg)"}], 620, {ritardo: i * 190, curva: PIANA}); }); if (!(await vai(c, 1000))) return;
  if (x) await c.scrivi(dx.querySelector("p"), x.length > 170 ? x.slice(0, 137) + "…" : x, x.length > 60 ? 10 : 18); for (const [i, k] of TEMI.entries()) { if (!c.vivo()) return; const e = c.el(`<b class="t${i % 5}">${k[0]}</b>`, s.querySelector(".segni")); c.muovi(e, [{opacity: 0, transform: "translateY(70px)"}, {opacity: 1, transform: "none"}], 420, {curva: c.MOLLA}); await c.aspetta(130); }
  if (c.vivo() && fatto(c, /\b(?:segnat|salvat|aggiornat|imparat|aggiunt|ricorder|sa che|scritt)/i)) await c.timbro(dx, "Imparato");
});
/* quadranti: gli anelli si riempiono mentre i numeri salgono */
reg("numeri_assistente", async c => {
  const v = []; for (const m of R(c).matchAll(/(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?\s?(%|\p{L}+(?:\s+(?:fissat\w|arrivat\w|dat\w|mandat\w|gestit\w|nuov\w))?)?/gu)) { const e = (m[3] || "").trim(), n = Number(m[1].replace(/\./g, "") + "." + (m[2] || 0)); if (/^(?:€|euro|gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre|giorni|e|a|su|di)$/i.test(e) || (!e)) continue; v.push({n, e, dec: m[2] || ""}); }
  const d = v.slice(0, 4), s = casa(c, "quadri" + (d.length === 1 ? " uno" : ""), (d.length ? d : [{}, {}, {}, {}]).map(x => `<div class="quadro"><svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="50"/><path pathLength="1" d="M60 10a50 50 0 1 1-.1 0"/></svg><b></b><small>${x.e && x.e !== "%" ? esc(x.e) : ""}</small></div>`).join(""));
  [...s.children].forEach((e, i) => { const x = d[i] || {}; c.muovi(e, [{opacity: 0, transform: "rotate(-90deg) scale(.4)"}, {opacity: 1, transform: "none"}], 620, {ritardo: i * 130, curva: c.MOLLA}); const a = e.querySelector("path"), q = x.n == null ? 0 : x.e === "%" ? Math.min(1, x.n / 100) : 1; a.style.strokeDashoffset = 1 - q; c.muovi(a, [{strokeDashoffset: 1}, {strokeDashoffset: 1 - q}], 1300, {ritardo: 260 + i * 130});
    if (x.n != null) { const b = e.querySelector("b"), f = z => c.num(z) + (x.e === "%" ? "%" : ""); setTimeout(() => c.vivo() && c.conta(b, 0, x.n, 1100, z => z === x.n && x.dec ? String(Math.floor(z)) + "," + x.dec + (x.e === "%" ? "%" : "") : f(z)), 260 + i * 130); } }); await c.aspetta(2000);
});

/* ================= FATTURE ================= */
const fattura = (c, t, dentro = "") => { const n = nFatt(t), q = nome({dati: {}, out: {risposta: t}}); return `<article class="nxk-fatt"><header><span>Fattura</span><b>${n ? esc(n) : ""}</b></header>${q ? `<p>${esc(q)}</p>` : grigie(52)}<div class="corpo">${grigie(92, 78, 86)}</div><footer><strong></strong></footer>${dentro}</article>`; };
/* la campanella suona sulla fattura scaduta e il promemoria le si aggancia */
reg("sollecito", async c => {
  const t = R(c), v = importi(t)[0], n = nome(c), x = cita(t), s = casa(c, "sollecito", fattura(c, t) + `<div class="campana"><svg viewBox="0 0 100 100" aria-hidden="true"><path d="M50 12a28 28 0 0 1 28 28c0 26 11 32 11 32H11s11-6 11-32a28 28 0 0 1 28-28z"/><circle cx="50" cy="82" r="8"/></svg></div><div class="striscia">${volto(c, n)}<p>${x ? "" : grigie(96, 70)}</p></div>`), f = s.querySelector(".nxk-fatt"), k = s.querySelector(".campana"), m = s.querySelector(".striscia"); m.style.opacity = 0;
  await c.entra(f, 580, {da: "translateY(-120px) rotate(-10deg)"}); if (!c.vivo()) return; const st = f.querySelector("strong"); if (v) contaSoldi(c, st, v.v, v.txt, 700); if (/scadut/i.test(t)) c.entra(c.el('<i class="linguetta">Scaduta</i>', f), 420, {da: "translateX(50px)"});
  c.entra(k, 380, {da: "scale(.2)"}); c.muovi(k.firstChild, [{transform: "rotate(0)"}, {transform: "rotate(18deg)"}, {transform: "rotate(-16deg)"}, {transform: "rotate(10deg)"}, {transform: "rotate(0)"}], 420, {ritardo: 260, volte: 3}); if (!(await vai(c, 1100))) return;
  await posa(c, m, [{opacity: 0, transform: "translateX(-70%) rotate(-8deg)"}, {opacity: 1, transform: "none"}], 560, {curva: c.MOLLA}); if (!c.vivo()) return; if (x) await c.scrivi(m.querySelector("p"), x.length > 130 ? x.slice(0, 127) + "…" : x, 11); if (!c.vivo()) return; c.muovi(m, [{transform: "none"}, {transform: "translateY(5px)"}, {transform: "none"}], 300); return tasti(c);
});
const righeConti = (c, q) => { const r = L((q.tabella || {}).righe).filter(Array.isArray).map(x => ({a: String(x[0] ?? ""), b: x.length > 2 ? (typeof x[1] === "number" ? c.eur(x[1]) : String(x[1] ?? "")) : "", v: typeof x[x.length - 1] === "number" ? x[x.length - 1] : null})); return r.length ? r : voci(c).map(x => { const i = importi(x)[0]; return i ? {a: due(x).a.length < x.length ? due(x).a : x.slice(0, i.i).replace(/[\s:,–-]+$/, "") || x, b: "", v: i.v, txt: i.txt} : {...due(x), v: null}; }); };
const kpi = (c, q) => L(q.kpi).filter(x => x && n0(x.valore));
/* ventaglio di fatture che si chiude in un foglio con le righe */
reg("fatture", async c => {
  const q = riq(c), r = righeConti(c, q), k = kpi(c, q), imp = k.length ? [] : importi(R(c)).filter(x => x.et).slice(0, 2), m = max(5, 4), s = casa(c, "ventaglio", `<div class="mano">${"<i></i>".repeat(5)}</div><article class="nxk-reg"><div class="testa"></div><div class="righe"></div></article>`), f = s.querySelector(".nxk-reg"), mano = [...s.querySelectorAll(".mano i")];
  mano.forEach((x, i) => { const a = (i - 2) * 9; posa(c, x, [{opacity: 0, transform: "translateY(120px) rotate(0)"}, {opacity: 1, transform: `rotate(${a * 1.9}deg)`, offset: .6}, {opacity: 1, transform: `rotate(${a * .55}deg)`}], 1050, {ritardo: i * 50, curva: PIANA}); }); f.style.opacity = 0; if (!(await vai(c, 820))) return; posa(c, f, [{opacity: 0, transform: "translateY(60px) scale(.8)"}, {opacity: 1, transform: "none"}], 520, {curva: c.MOLLA});
  for (const x of k.length ? k.slice(0, 2).map(x => ({et: x.etichetta, v: Number(x.valore)})) : imp) { const e = c.el(`<div><small>${esc(maiusc(x.et))}</small><b></b></div>`, f.querySelector(".testa")); contaSoldi(c, e.querySelector("b"), Math.abs(x.v), c.eur(Math.abs(x.v)), 900); }
  if (!f.querySelector(".testa").children.length) f.querySelector(".testa").remove(); if (!(await vai(c, 300))) return; const d = f.querySelector(".righe");
  if (!r.length && vuoto(c)) { d.innerHTML = ""; return; } for (const x of r.length ? r.slice(0, m) : [{}, {}, {}]) { const sc = /\s·\sscaduta$/.test(x.a || ""), e = riga(c, d, {a: (x.a || "").replace(/\s·\sscaduta$/, ""), b: [sc ? "Scaduta" : "", x.b].filter(Boolean).join(" · "), icona: "fatture", v: x.v != null ? x.txt || segno(c, x.v) : "", cl: sc ? "tardi" : ""}); c.muovi(e, [{opacity: 0, transform: "translateY(-26px) rotateX(60deg)"}, {opacity: 1, transform: "none"}], 420); if (!(await vai(c, 150))) return; } altre(c, d, r.length - m); await c.aspetta(400);
});
/* la bilancia: di qua quello che entra, di là quello che esce */
reg("scadenze", async c => {
  const t = R(c), q = riq(c), k = kpi(c, q), im = importi(t), pr = re => im.find(x => re.test(x.et)), ent = k.find(x => /incass/i.test(x.etichetta)) || pr(/incass/i), usc = k.find(x => /pagar/i.test(x.etichetta)) || pr(/pag/i), val = x => x ? Math.abs(Number(x.valore ?? x.v)) : null, a = val(ent), b = val(usc), r = righeConti(c, q).slice(0, max(4, 3));
  const s = casa(c, "bilancia", `<div class="bil"><i class="asta"></i><div class="piatto sx"><b></b><small>Da incassare</small></div><div class="piatto dx"><b></b><small>Da pagare</small></div><i class="perno"></i></div><div class="righe"></div>`), as = s.querySelector(".asta"), [sx, dx] = s.querySelectorAll(".piatto"), m = Math.max(a || 0, b || 0), inc = a != null && b != null && m ? (b - a) / m : 0, g = inc * 7, w = as.offsetWidth / 2, y = Math.sin(g * Math.PI / 180) * w;
  c.entra(s.querySelector(".perno"), 420, {da: "translateY(80px)"}); c.muovi(as, [{opacity: 0, transform: "scaleX(0)"}, {opacity: 1, transform: "none"}], 420, {ritardo: 160}); c.entra(sx, 420, {ritardo: 320, da: "translateY(-80px)"}); c.entra(dx, 420, {ritardo: 400, da: "translateY(-80px)"}); if (!(await vai(c, 820))) return;
  if (a != null) contaSoldi(c, sx.querySelector("b"), a, ent.txt || c.eur(a)); if (b != null) contaSoldi(c, dx.querySelector("b"), b, usc.txt || c.eur(b)); const osc = (e, f) => posa(c, e, [{transform: f(0)}, {transform: f(-.5), offset: .2}, {transform: f(1.5), offset: .5}, {transform: f(.8), offset: .76}, {transform: f(1)}], 1300, {curva: "ease-in-out"});
  if (inc) { osc(as, z => `rotate(${g * z}deg)`); osc(sx, z => `translateY(${-y * z}px)`); osc(dx, z => `translateY(${y * z}px)`); } if (!(await vai(c, 600))) return; const d = s.querySelector(".righe");
  for (const x of r) { const e = c.el(`<div class="nxk-scad ${x.v < 0 ? "fuori" : ""}"><time>${esc(x.b)}</time><span>${esc(x.a)}</span><em>${x.v != null ? esc(x.txt || c.eur(Math.abs(x.v))) : ""}</em></div>`, d); c.muovi(e.querySelector("time"), [{transform: "rotateX(-90deg)"}, {transform: "none"}], 420, {curva: c.MOLLA}); c.entra(e, 420, {da: `translateX(${x.v < 0 ? 80 : -80}px)`}); if (!(await vai(c, 200))) return; } await c.aspetta(450);
});
/* la moneta cade, gira, entra: la fattura è a posto */
reg("segna_pagata", async c => {
  const t = R(c), v = importi(t)[0], inc = /incassat/i.test(t), si = fatto(c, /\b(?:pagat|incassat|saldat)[oa]/i), s = casa(c, "moneta", fattura(c, t) + '<svg class="gettone" viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="46"/><circle class="d" cx="50" cy="50" r="37"/><path d="M66 34a20 20 0 1 0 0 32M36 45h22M36 55h20"/></svg><div class="fess"></div>'), f = s.querySelector(".nxk-fatt"), g = s.querySelector(".gettone"), k = s.querySelector(".fess"); g.style.opacity = 0;
  c.entra(k, 460, {da: "translateY(60px)"}); await c.entra(f, 560, {da: "translateX(-140px) rotate(-7deg)"}); if (!c.vivo()) return; if (v) await contaSoldi(c, f.querySelector("strong"), v.v, v.txt, 560); if (!si || !c.vivo()) return;
  await posa(c, g, [{opacity: 0, transform: "translateY(-340px) rotateY(0)"}, {opacity: 1, transform: "translateY(-150px) rotateY(540deg)", offset: .35}, {opacity: 1, transform: "translateY(-34px) rotateY(1080deg)", offset: .75}, {opacity: 0, transform: "translateY(46px) rotateY(1080deg)"}], 1050, {curva: "linear"}); if (!c.vivo()) return;
  c.spinta(1); c.muovi(k, [{transform: "translateY(6px)"}, {transform: "none"}], 300, {curva: c.MOLLA}); await c.timbro(f, inc ? "Incassata" : "Pagata");
});
/* il lettore passa sul foglio, i dati saltano fuori, il foglio va nel raccoglitore */
reg("registra_fattura_file", async c => {
  const t = R(c), v = importi(t)[0], q = quando(t), n = nFatt(t), si = fatto(c, /\b(?:registrat|salvat|aggiunt|caricat|mess)[oa]/i), cam = [n && ["fatture", "Numero", n], q && ["agenda", "Data", q], v && ["euro", "Importo", v.txt]].filter(Boolean);
  const s = casa(c, "lettore", `<div class="racc"><i></i><i></i></div>${fattura(c, "", '<u class="laser"></u>')}<div class="campi"></div>`), f = s.querySelector(".nxk-fatt"), l = s.querySelector(".laser"), h = () => f.clientHeight; await c.entra(f, 540, {da: "translateY(-150px) scale(.9)"}); if (!c.vivo()) return;
  c.muovi(l, [{opacity: 0, transform: "translateY(0)"}, {opacity: 1, transform: "translateY(0)", offset: .06}, {opacity: 1, transform: `translateY(${h()}px)`, offset: .5}, {opacity: 1, transform: "translateY(0)", offset: .94}, {opacity: 0, transform: "translateY(0)"}], 1700, {curva: "linear"}); if (!(await vai(c, 460))) return;
  for (const x of cam.length ? cam : [["fatture"], ["agenda"], ["euro"]]) { const e = c.el(`<div>${c.ic(x[0])}<span>${x[1] ? `<small>${x[1]}</small><b>${esc(x[2])}</b>` : grigie(80, 50)}</span></div>`, s.querySelector(".campi")); c.muovi(e, [{opacity: 0, transform: "translateX(-150px) scale(.5)"}, {opacity: 1, transform: "none"}], 480, {curva: c.MOLLA}); if (!(await vai(c, 330))) return; } if (!si || !(await vai(c, 320))) return;
  await posa(c, f, [{transform: "none"}, {transform: "translateY(-30px) rotate(2deg)", offset: .3}, {transform: "translateY(24px) scale(.94) rotate(-1deg)"}], 560, {curva: PIANA}); if (c.vivo()) await c.timbro(f, "Registrata");
});

/* ================= CONTI ================= */
/* le colonne crescono dal registro */
reg("conti", async c => {
  const q = riq(c), k = kpi(c, q).map(x => ({et: x.etichetta, v: Number(x.valore), txt: segno(c, Number(x.valore))})), v = (k.length ? k : importi(R(c))).slice(0, max(4, 3)), m = Math.max(1, ...v.map(x => Math.abs(x.v))), s = casa(c, "colonne", `<div class="istogr">${(v.length ? v : [{}, {}, {}, {}]).map((x, i) => `<div class="col ${x.v < 0 ? "giu" : ""}"><b></b><i style="--h:${x.v == null ? .2 + i % 3 * .16 : Math.max(.04, Math.abs(x.v) / m)}" class="${x.v == null ? "muta" : ""}"></i><small>${esc(maiusc(x.et || ""))}</small></div>`).join("")}</div><u></u>`);
  c.muovi(s.querySelector("u"), [{transform: "scaleX(0)"}, {transform: "none"}], 480); [...s.querySelectorAll(".col")].forEach((e, i) => { c.muovi(e.querySelector("i"), [{transform: "scaleY(0)"}, {transform: "scaleY(1.06)", offset: .7}, {transform: "none"}], 950, {ritardo: 320 + i * 190}); c.muovi(e.querySelector("small"), [{opacity: 0}, {opacity: 1}], 400, {ritardo: 320 + i * 190}); const x = v[i]; if (x) setTimeout(() => c.vivo() && contaSoldi(c, e.querySelector("b"), x.v, x.txt, 900), 320 + i * 190); }); if (!(await vai(c, 1200 + v.length * 190))) return; c.spinta(.5); await c.aspetta(300);
});
/* il numero grande che gira e le voci che tirano di qua e di là dallo zero */
reg("conto_economico", async c => {
  const q = riq(c), t = R(c), im = importi(t), g = n0(q.grande) ? Number(q.grande) : im[0] ? (/perdit|in rosso|sotto/i.test(im[0].et) ? -Math.abs(im[0].v) : im[0].v) : null, sotto = q.sotto || (im[0] || {}).et || "", b = (L(q.barre).filter(x => x && n0(x.valore) && Number(x.valore)).map(x => ({et: x.etichetta, v: Number(x.valore)}))).slice(0, max(6, 4)), ba = b.length ? b : im.slice(1, 5).filter(x => x.et).map(x => ({et: x.et, v: x.v, txt: x.txt})), m = Math.max(1, ...ba.map(x => Math.abs(x.v)));
  const s = casa(c, "tiro", `<div class="cima"><b class="${g < 0 ? "rosso" : g > 0 ? "verde" : ""}"></b>${sotto ? `<small>${esc(maiusc(sotto))}</small>` : ""}</div><div class="asse"><u></u>${(ba.length ? ba : [{}, {}, {}]).map((x, i) => `<div class="${x.v < 0 ? "meno" : "piu"}"><span>${x.et ? esc(x.et) : ""}</span><p><i class="${x.v == null ? "muta" : ""}" style="--w:${x.v == null ? .3 + i * .2 : Math.max(.03, Math.abs(x.v) / m)}"></i></p><em>${x.v != null ? esc(x.txt || segno(c, x.v)) : ""}</em></div>`).join("")}</div>`), as = s.querySelector(".asse");
  c.entra(s.querySelector(".cima"), 480, {da: "scale(.6)"}); if (g != null) c.tabellone(s.querySelector(".cima b"), segno(c, g)); c.muovi(as.querySelector("u"), [{transform: "scaleY(0)"}, {transform: "none"}], 620, {ritardo: 200}); if (!(await vai(c, 700))) return;
  [...as.querySelectorAll(":scope>div")].forEach((e, i) => { c.muovi(e.querySelector("i"), [{transform: "scaleX(0)"}, {transform: "scaleX(1.05)", offset: .75}, {transform: "none"}], 720, {ritardo: i * 150}); ["span", "em"].forEach(z => c.muovi(e.querySelector(z), [{opacity: 0}, {opacity: 1}], 380, {ritardo: i * 150 + 120})); }); await c.aspetta(900 + ba.length * 150);
});
/* la ruota gira, la porta del caveau si apre sul saldo; sotto scorrono i movimenti */
reg("banca", async c => {
  const q = riq(c), im = importi(R(c)), g = n0(q.grande) ? {v: Number(q.grande), txt: c.eur(Number(q.grande))} : im[0], k = kpi(c, q).slice(0, 2), r = righeConti(c, q).slice(0, 3), s = casa(c, "caveau", `<div class="foro"><div class="dentro"><b></b>${q.sotto || g && g.et ? `<small>${esc(maiusc(q.sotto || g.et))}</small>` : ""}</div><div class="porta"><svg viewBox="0 0 240 240" aria-hidden="true"><circle cx="120" cy="120" r="116"/><circle class="b" cx="120" cy="120" r="96"/><g class="ruota"><circle cx="120" cy="120" r="40"/><path d="M120 62v116M62 120h116M79 79l82 82M161 79l-82 82"/><circle class="m" cx="120" cy="120" r="13"/></g></svg></div></div><div class="due"></div><div class="righe"></div>`);
  await c.entra(s.querySelector(".foro"), 520, {da: "scale(.6)"}); if (!c.vivo()) return; await posa(c, s.querySelector(".ruota"), [{transform: "rotate(0)"}, {transform: "rotate(-40deg)", offset: .2}, {transform: "rotate(300deg)"}], 800, {curva: PIANA}); if (!c.vivo()) return; if (!g && !r.length) return;
  posa(c, s.querySelector(".porta"), [{transform: "none"}, {transform: "rotateY(-104deg)"}], 720, {curva: PIANA}); if (!(await vai(c, 220))) return; c.spinta(.8); if (g) contaSoldi(c, s.querySelector(".dentro b"), g.v, g.txt, 1000);
  k.forEach((x, i) => { const v = Number(x.valore), e = c.el(`<div class="${v < 0 ? "esce" : "entra"}">${c.ic("invia")}<span><small>${esc(x.etichetta)}</small><b></b></span></div>`, s.querySelector(".due")); c.entra(e, 480, {ritardo: 300 + i * 120, da: `translateY(${v < 0 ? -50 : 50}px)`}); contaSoldi(c, e.querySelector("b"), Math.abs(v), c.eur(Math.abs(v)), 1100); }); if (!(await vai(c, 620))) return;
  for (const x of r) { const e = c.el(`<div class="nxk-scad ${x.v < 0 ? "fuori" : ""}"><time>${esc(x.a)}</time><span>${esc(x.b)}</span><em>${x.v != null ? esc(x.txt || segno(c, x.v)) : ""}</em></div>`, s.querySelector(".righe")); c.entra(e, 380, {da: "translateY(-30px)"}); if (!(await vai(c, 200))) return; } await c.aspetta(400);
});
const SAGOMA = '<svg class="nxk-auto" viewBox="0 0 420 130" aria-hidden="true"><path pathLength="1" d="M16 98V76q0-14 22-18l62-12q36-34 88-34h54q48 0 84 36l50 10q30 6 30 26v14H16z"/><circle cx="104" cy="98" r="24"/><circle cx="318" cy="98" r="24"/></svg>';
/* dall'incasso si staccano acquisto, lavori e IVA: resta il margine */
reg("margine_auto", async c => {
  const t = R(c), q = riq(c), im = importi(t), tr = re => im.find(x => re.test(x.et)), ven = tr(/vendut|incass/i), costi = [["Acquisto", tr(/comprat|acquist|pagat/i)], ["Lavori", tr(/lavor|spes|ripristin/i)], ["IVA sul margine", tr(/\biva\b/i)]].filter(x => x[1]), g = n0(q.grande) ? Number(q.grande) : (tr(/guadagn|margin/i) || {}).v, r = righeConti(c, q).filter(x => x.v != null), tanti = r.length > 1;
  const s = casa(c, "fette", `${SAGOMA}<div class="resta"><b class="${g < 0 ? "rosso" : "verde"}"></b>${g != null ? "<small>Margine</small>" : ""}</div><div class="barra"></div><div class="righe"></div>`), au = s.querySelector(".nxk-auto"); linea(c, au.querySelector("path"), 760); au.querySelectorAll("circle").forEach((x, i) => c.muovi(x, [{opacity: 0, transform: "scale(0)"}, {opacity: 1, transform: "none"}], 420, {ritardo: 420 + i * 120, curva: c.MOLLA})); if (!(await vai(c, 800))) return;
  if (tanti) { const m = Math.max(...r.map(x => Math.abs(x.v)), 1); if (g != null) contaSoldi(c, s.querySelector(".resta b"), g, segno(c, g)); for (const x of r.slice(0, 4)) { const e = c.el(`<div class="nxk-marg ${x.v < 0 ? "fuori" : ""}"><span>${esc(x.a)}</span><em>${esc(segno(c, x.v))}</em><i style="--w:${Math.max(.03, Math.abs(x.v) / m)}"></i></div>`, s.querySelector(".righe")); c.muovi(e.querySelector("i"), [{transform: "scaleX(0)"}, {transform: "none"}], 620); c.entra(e, 380, {da: "translateX(-60px)"}); if (!(await vai(c, 220))) return; } altre(c, s.querySelector(".righe"), r.length - 4); return void await c.aspetta(500); }
  const bar = s.querySelector(".barra"), tot = ven ? Math.max(ven.v, costi.reduce((a, x) => a + x[1].v, 0)) : 0;
  if (ven) { c.el(`<p><small>Venduta a</small><b>${esc(ven.txt)}</b></p>`, bar); const p = c.el(`<div class="pezzi">${costi.map(x => `<i style="flex:${Math.max(.03, x[1].v / tot)}"></i>`).join("")}<i class="utile" style="flex:${Math.max(.03, Math.abs(g || 0) / tot)}"></i></div>`, bar); await c.muovi(p, [{transform: "scaleX(0)"}, {transform: "none"}], 620); if (!c.vivo()) return;
    const pz = [...p.children]; for (const [i, x] of costi.entries()) { posa(c, pz[i], [{opacity: 1, transform: "none"}, {opacity: 1, transform: "translateY(9px) rotate(-1.5deg)", offset: .4}, {opacity: .42, transform: "translateY(20px)"}], 460, {curva: GIU}); c.entra(c.el(`<div class="nxk-scad fuori"><time>${x[0]}</time><span></span><em>−${esc(x[1].txt.replace(/^[−-]\s?/, ""))}</em></div>`, s.querySelector(".righe")), 380, {da: "translateY(-46px)"}); if (!(await vai(c, 300))) return; } }
  if (g != null) { c.spinta(.9); await contaSoldi(c, s.querySelector(".resta b"), g, segno(c, g)); }
});
/* il file resta sospeso sopra lo spazio tratteggiato finché il titolare non lo sceglie */
reg("importa_estratto_conto", async c => {
  const az = L(riq(c).azioni), s = casa(c, "carica", `<div class="zona"><svg viewBox="0 0 360 200" preserveAspectRatio="none" aria-hidden="true"><rect x="2" y="2" width="356" height="196" rx="24"/></svg>${c.ic("banca")}</div><div class="file">${grigie(60, 86, 74, 86, 40)}</div>`), f = s.querySelector(".file"); c.muovi(s.querySelector("rect"), [{opacity: 0, strokeDashoffset: 120}, {opacity: 1, strokeDashoffset: 0}], 1400); await c.entra(f, 700, {da: "translateY(-180px) rotate(-14deg)"}); if (!c.vivo()) return;
  if (/^\s*(?:fatto|ho (?:caricat|importat))|\b(?:caricati|importati)\b/i.test(R(c)) && buono(c) && !NEG.test(R(c))) { await posa(c, f, [{transform: "none"}, {transform: "translateY(120px) scale(.7)"}], 560, {curva: PIANA}); return; }
  if (az.includes("carica")) { const b = c.el('<label class="st-btn co-carica">Scegli il file<input type="file" class="co-file" accept=".csv,.txt,.xlsx,.xml,.ofx,.qif,.cbi,.rh,.sta" hidden></label>', c.tasti); b.addEventListener("change", () => P.chiudi("file scelto")); c.entra(b, 520); } if (az.includes("collega")) c.entra(c.el('<button type="button" class="st-btn leggero" data-co="collega">Collega la banca</button>', c.tasti), 520, {ritardo: 90});
  await c.muovi(f, [{transform: "none"}, {transform: "translateY(22px)"}, {transform: "none"}], 1000, {volte: 2, curva: "ease-in-out"}); return c.tasti.children.length ? "ferma" : undefined;
});
/* cassettiera: il movimento prende l'etichetta ed entra nel cassetto giusto */
reg("categoria_movimento", async c => {
  const t = R(c), v = importi(t)[0], CAT = /\b(vendit\w+ auto|acquist\w+ auto|officina|ricambi|affitto|stipendi\w*|carburante|benzina|pubblicit[àa]|assicurazion\w+|bollo|tasse|f24|utenze|bollette|banca|commissioni|consulen\w+|commercialista|leasing|finanziament\w+|pulizie|telefon\w+|software|trasport\w+|altro)\b/i.exec(cita(t) || t), cat = CAT ? maiusc(CAT[1].toLowerCase()) : cita(t).slice(0, 26), si = fatto(c, /\b(?:segnat|categoria|spostat|mess|corrett|sistemat|imparat|cambiat|ricorder)/i);
  const s = casa(c, "cassetti", `<div class="mobile">${[0, 1, 2].map(i => `<div class="cass ${i === 1 ? "qui" : ""}"><b>${i === 1 && cat ? esc(cat) : ""}</b><i></i></div>`).join("")}</div><div class="scontr">${c.ic("banca")}<strong></strong>${v ? "" : grigie(60)}<em>${cat ? esc(cat) : ""}</em></div>`), k = s.querySelector(".qui"), m = s.querySelector(".scontr"), e = m.querySelector("em"); if (!cat) e.remove();
  c.entra(s.querySelector(".mobile"), 560, {da: "translateY(150px)"}); await c.entra(m, 560, {da: "translateX(-180px) rotate(-10deg)", ritardo: 120}); if (!c.vivo()) return; if (v) contaSoldi(c, m.querySelector("strong"), v.v, v.txt, 560); await c.muovi(e, [{opacity: 0, transform: "scale(2) rotate(-16deg)"}, {opacity: 1, transform: "none"}], 360, {ritardo: 200, curva: GIU}); if (!si || !(await vai(c, 260))) return;
  posa(c, k, [{transform: "none"}, {transform: "translateY(10px) scale(1.07)"}], 380, {curva: c.MOLLA}); k.classList.add("aperto"); const y = (k.getBoundingClientRect().top - m.getBoundingClientRect().top) / window.StudioPalco.misura(); if (!(await vai(c, 260))) return; await posa(c, m, [{opacity: 1, transform: "none"}, {opacity: 1, transform: "translateY(-26px) rotate(3deg)", offset: .3}, {opacity: 1, transform: `translateY(${y * .8}px) scale(.6)`, offset: .8}, {opacity: 0, transform: `translateY(${y}px) scale(.45,.2)`}], 680, {curva: PIANA}); if (!c.vivo()) return;
  posa(c, k, [{transform: "translateY(10px) scale(1.07)"}, {transform: "none"}], 320, {curva: c.MOLLA}); k.classList.remove("aperto"); await c.aspetta(140); if (c.vivo()) await c.timbro(s.querySelector(".mobile"), "Sistemato");
});
/* due anelli di catena: il movimento e la fattura (o l'auto) si agganciano */
reg("collega_movimento", async c => {
  const t = R(c), v = importi(t)[0], n = nFatt(t), auto = !n && /\b(?:auto|incasso della|vendita)\b/i.test(t) && !/fattur/i.test(t), pq = nome(c), si = fatto(c, /\b(?:collegat|abbinat|agganciat|pagat|incassat)[oa]/i), s = casa(c, "catena", `<div class="capo a">${c.ic("banca")}<small>Movimento</small><strong></strong>${v ? "" : grigie(70)}</div><svg class="anelli" viewBox="0 0 220 90" aria-hidden="true"><rect class="x" x="14" y="22" width="112" height="46" rx="23"/><rect class="y" x="94" y="22" width="112" height="46" rx="23"/><path class="x" d="M94 22h9a23 23 0 0 1 23 23"/></svg><div class="capo b">${c.ic(auto ? "stock" : "fatture")}<small>${auto ? "Auto" : "Fattura"}</small><strong>${n ? esc(n) : ""}</strong>${n ? "" : grigie(70)}${pq ? `<span>${esc(pq)}</span>` : ""}</div>`), a = s.querySelector(".a"), b = s.querySelector(".b"), X = s.querySelectorAll(".anelli .x"), Y = s.querySelector(".anelli .y");
  if (!si) { X.forEach(x => { x.style.transform = "translateX(-26px)"; }); Y.style.transform = "translateX(26px)"; } c.entra(a, 540, {da: "translateX(-150px) rotate(-6deg)"}); c.entra(b, 540, {da: "translateX(150px) rotate(6deg)", ritardo: 100}); X.forEach(x => c.muovi(x, [{opacity: 0, transform: "translateX(-90px)"}, {opacity: 1, transform: "translateX(-26px)"}], 620, {ritardo: 300, resta: si})); await c.muovi(Y, [{opacity: 0, transform: "translateX(90px)"}, {opacity: 1, transform: "translateX(26px)"}], 620, {ritardo: 300, resta: si}); if (!c.vivo()) return;
  if (v) await contaSoldi(c, a.querySelector("strong"), v.v, v.txt, 560); if (!si || !c.vivo()) return; X.forEach(x => c.muovi(x, [{transform: "translateX(-26px)"}, {transform: "translateX(-44px)", offset: .4}, {transform: "none"}], 460, {curva: GIU, resta: true})); await c.muovi(Y, [{transform: "translateX(26px)"}, {transform: "translateX(44px)", offset: .4}, {transform: "none"}], 460, {curva: GIU, resta: true}); if (!c.vivo()) return;
  s.classList.add("uniti"); c.spinta(1); c.muovi(a, [{transform: "translateX(7px)"}, {transform: "none"}], 380, {curva: c.MOLLA}); c.muovi(b, [{transform: "translateX(-7px)"}, {transform: "none"}], 380, {curva: c.MOLLA}); await c.timbro(b, /incassat/i.test(t) ? "Incassata" : /pagat/i.test(t) ? "Pagata" : "Collegato");
});

/* ================= DOCUMENTI ================= */
/* la stampante: il foglio esce a scatti, riga dopo riga */
reg("documento_pdf", async c => {
  const t = R(c), fl = [].concat((c.out.schermo || {}).file || [])[0] || {}, v = importi(t)[0], n = nome(c), ti = /preventiv/i.test(t) ? "Preventivo" : /dichiarazion/i.test(t) ? "Dichiarazione" : /letter/i.test(t) ? "Lettera" : "", si = !!fl.nome || fatto(c, /\b(?:pront|creat|preparat|fatt)[oa]/i);
  const s = casa(c, "stampa", `<div class="finestra"><article class="pagina"><header>${ti ? `<b>${ti}</b>` : grigie(50)}${n ? `<span>${esc(n)}</span>` : ""}</header>${grigie(94, 86, 90, 72)}${v ? "<strong></strong>" : grigie(40)}</article></div><div class="stamp"><i></i><u></u></div>${fl.nome ? `<p class="nxk-detto">${esc(fl.nome)}</p>` : ""}`), p = s.querySelector(".pagina"), m = s.querySelector(".stamp"); await c.entra(m, 520, {da: "translateY(90px)"}); if (!c.vivo()) return; if (v) p.querySelector("strong").textContent = v.txt;
  if (!si) { p.style.opacity = 0; return tasti(c); } c.muovi(m, [{transform: "translateX(-1.500px)"}, {transform: "translateX(1.500px)"}, {transform: "none"}], 130, {volte: 11}); await c.muovi(p, [0, .16, .2, .4, .44, .66, .7, 1].map((x, i) => ({transform: `translateY(${(1 - x) * 100}%)`, offset: [0, .14, .24, .4, .5, .68, .76, 1][i]})), 1600, {curva: "linear"}); if (!c.vivo()) return; c.spinta(.7); if (v) contaSoldi(c, p.querySelector("strong"), v.v, v.txt, 520); await c.muovi(p, [{transform: "none"}, {transform: "translateY(-12px) rotate(.8deg)"}, {transform: "none"}], 420, {curva: c.MOLLA}); if (!c.vivo()) return; await c.timbro(p, "Pronto"); return tasti(c);
});
/* cartellina con la molla: le cose che servono si appuntano, con la casella ancora vuota */
reg("documenti_vendita", async c => {
  const t = R(c); let v = voci(c); if (!v.length) { const m = /(?:serv\w+|servono|occorr\w+|bisogno di|ci vogliono)[^:]*:\s*([^.]+)/i.exec(t); if (m) v = m[1].split(/,\s+|\s+e\s+(?=(?:il|la|i|le|l'|un))/).map(x => x.trim()).filter(Boolean); } const q = max(7, 5), im = v.length ? null : importi(t)[0];
  const s = casa(c, "molla", `<article class="tavola"><svg class="pinza" viewBox="0 0 160 56" aria-hidden="true"><path d="M10 54V36q0-10 12-10h30q2-22 28-22t28 22h30q12 0 12 10v18z"/><circle cx="80" cy="20" r="6"/></svg><div class="elenco"></div></article>`), a = s.firstElementChild, d = s.querySelector(".elenco"); await c.entra(a, 620, {da: "translateY(120px) rotate(-6deg)"}); if (!c.vivo()) return; c.muovi(s.querySelector(".pinza"), [{transform: "none"}, {transform: "scaleY(1.24)"}, {transform: "none"}], 420, {curva: c.MOLLA});
  if (im) { const e = c.el(`<div class="nxk-limite">${c.ic("euro")}<span>${im.et ? `<small>${esc(maiusc(im.et))}</small>` : ""}<b></b></span></div>`, d); c.entra(e, 480); await contaSoldi(c, e.querySelector("b"), im.v, im.txt); return; }
  for (const [i, x] of (v.length ? v.slice(0, q) : ["", "", "", ""]).entries()) { const e = c.el(`<div class="nxk-serve"><svg viewBox="0 0 24 24" aria-hidden="true"><rect pathLength="1" x="3" y="3" width="18" height="18" rx="6"/></svg><span>${x ? esc(maiusc(x)) : grigie(76 - i * 8)}</span></div>`, d); linea(c, e.querySelector("rect"), 420, {ritardo: 120}); c.muovi(e, [{opacity: 0, transform: "translateY(-46px) rotate(-3deg)"}, {opacity: 1, transform: "none"}], 440, {curva: c.MOLLA}); if (!(await vai(c, 240))) return; } altre(c, d, v.length - q); await c.aspetta(350); return tasti(c);
});
})();
