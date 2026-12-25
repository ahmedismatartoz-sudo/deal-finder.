/* Skovo Studio, il palco: scene di officina, agenda, magazzino (vedi studio_nuovo_palco.js).
   Sugli oggetti si scrive solo ciò che c'è nei dati o nella risposta di Jarvis: se un dato manca restano righe grigie.
   x = lettura della risposta: x.ok (è riuscito davvero), x.voci (pezzi della frase), x.cosa (senza «Ho aggiunto»), x.targa, x.euro, x.data, x.ora, x.ore */
(() => {
"use strict";
const P = window.StudioPalco; if (!P) return;
const tel = matchMedia("(max-width: 979px)"), FINE = {};
const MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"], GG = ["lun", "mar", "mer", "gio", "ven", "sab"];

/* ---------- leggere la risposta ---------- */
const maiu = t => t ? t[0].toUpperCase() + t.slice(1) : "";
function spezza(t) {
  const r = String(t || "").replace(/\*\*|__/g, "").replace(/([^\s.]{3}|€)[.!]\s+(?=[A-ZÀ-Ú0-9])/g, "$1\n").split(/\n+|;\s+|\s•\s/).flatMap(k => {
    k = k.trim().replace(/^[-•*]\s*|^\d+[.)]\s+/, ""); const m = /^(.{0,70}?):\s+(.+)$/.exec(k), l = (m ? m[2] : "").split(/,\s+/); return l.length > 1 ? l : [k]; });
  return r.map(k => k.trim().replace(/[.,:]$/, "")).filter(k => k.length > 1 && !/\?$/.test(k) && !/^(fatto|ok|ecco|certo|perfetto|va bene)$/i.test(k)).map(maiu);
}
const NO = /\bnon (?:ho |sono |riesco|posso|trovo|è |risulta|c['’]è|ci sono|si può|esiste|vedo)|\b(?:mi serve|servono altri|dimmi|quale scheda|quale di|confermi|devo sapere|errore|purtroppo|impossibile)\b/i;
const CODA = /^(.*?)[\s,:–-]*\(?((?:€\s?\d[\d.]*(?:,\d+)?)|(?:\d[\d.]*(?:,\d+)?\s?(?:€|euro|ore|ora|pezzi|pz|km|giorni))|(?:\b\d{1,2}[:]\d{2}))\)?$/i;
function leggi(c) {
  const o = c.out || {}, t = String(o.risposta || ""), righe = c.dati && Array.isArray(c.dati.righe) ? c.dati.righe : null, ok = o.ok !== false && !o.errore && !!t && !NO.test(t);
  const voci = spezza(t).map(k => { const m = CODA.exec(k); return m && m[1].length > 2 ? {t: m[1].trim(), v: m[2]} : {t: k, v: ""}; });
  const cosa = voci.map(k => ({...k, t: maiu(k.t.replace(/^(?:fatto|ok|perfetto)[,.:]?\s+/i, "").replace(/^(?:ho|è stat[oa]|sono stat[ie])\s+(?!segnat|chiest)\p{L}+(?:t[oaie]|s[oaie]|rso)\s+(?:(?:il|lo|la|i|gli|le|un|uno|una)\s+|l['’])?/iu, ""))}));
  const targa = (/\b([A-Z]{2})\s?(\d{3})\s?([A-Z]{2})\b/.exec(t) || []).slice(1).join(" "), scheda = (/\bsched[ae]\s+(?:n\.?\s*|numero\s+|#)?(\d{1,6})\b/i.exec(t) || [])[1] || "";
  const euro = [...t.matchAll(/€\s?(\d[\d.]*(?:,\d{1,2})?)|(\d[\d.]*(?:,\d{1,2})?)\s?(?:€|euro\b)/gi)].map(m => (m[1] || m[2]) + " €"), tot = /total[ei]\D{0,28}?(\d[\d.]*(?:,\d{1,2})?)\s?(?:€|euro\b)|total[ei][^\d€]{0,24}€\s?(\d[\d.]*(?:,\d{1,2})?)/i.exec(t);
  let m = /\b(\d{4})-(\d{2})-(\d{2})/.exec(t), data = null; const qui = new Date();
  if (m) data = new Date(+m[1], +m[2] - 1, +m[3]);
  else if ((m = new RegExp(`\\b(\\d{1,2})[°º]?\\s+(${MESI.join("|")})(?:\\s+(\\d{4}))?`, "i").exec(t))) data = new Date(m[3] ? +m[3] : qui.getFullYear(), MESI.indexOf(m[2].toLowerCase()), +m[1]);
  else if ((m = /\b(\d{1,2})\/(\d{1,2})(?:\/(\d{4}))?\b/.exec(t)) && +m[1] < 32 && +m[1] > 0 && +m[2] < 13 && +m[2] > 0) data = new Date(m[3] ? +m[3] : qui.getFullYear(), +m[2] - 1, +m[1]);
  if (data && !/\d{4}/.test(m[0]) && data < new Date(qui.getFullYear(), qui.getMonth() - 2, qui.getDate())) data.setFullYear(qui.getFullYear() + 1);
  const ora = [...t.matchAll(/\b([01]?\d|2[0-3]):([0-5]\d)\b/g)].map(k => k[1].padStart(2, "0") + ":" + k[2]); if (!ora.length && (m = /\balle (?:ore )?([01]?\d|2[0-3])\b(?![.,]?\d|\s?(?:€|euro))/i.exec(t))) ora.push(m[1].padStart(2, "0") + ":00");
  const ore = (/\b(\d{1,3}(?:[.,]\d{1,2})?)\s?(?:ore|ora|h)\b/i.exec(t) || [])[1] || "", su = /\b(\d{1,4})\s+(?:\p{L}+\s+su|su|di)\s+(\d{1,4})\b/u.exec(t);
  return {t, ok, voci: !ok && voci.length < 2 ? [] : voci, cosa: ok ? cosa : [], righe, targa, scheda, euro, totale: tot ? (tot[1] || tot[2]) + " €" : euro.length === 1 ? euro[0] : "", eTotale: !!tot, data, ora: [...new Set(ora)], ore, su: su && +su[1] <= +su[2] ? [+su[1], +su[2]] : null, max: tel.matches ? 4 : 6};
}
const R = (nomi, f) => P.registra(nomi, async c => {
  const x = leggi(c); x.w = async ms => { await c.aspetta(ms); if (!c.vivo()) throw FINE; }; x.p = async q => { const r = await q; if (!c.vivo()) throw FINE; return r; };
  try { return await f(c, x); } catch (e) { if (e !== FINE) throw e; } });

/* ---------- pezzi comuni ---------- */
const E = s => String(s ?? "").replace(/[&<>"']/g, k => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[k]));
const banco = (c, cl, html) => c.el(`<div class="nxo-b ${cl}">${html}</div>`, c.scena), q = (e, s) => e.querySelector(s), qq = (e, s) => [...e.querySelectorAll(s)];
const svg = (w, h, dentro, cl = "") => `<svg class="nxo-svg ${cl}" viewBox="0 0 ${w} ${h}" aria-hidden="true">${dentro}</svg>`;
const g = (x, y, cl, dentro) => `<g transform="translate(${x} ${y})"><g class="m ${cl}">${dentro}</g></g>`;
const ruota = (x, y, r = 17) => `<g transform="translate(${x} ${y})"><g class="m nxo-ruota"><circle r="${r}" fill="#1d1d1f"/><circle r="${r * .56}" fill="#d9dce2"/><path d="M0 ${-r * .5}V${r * .5}M${-r * .5} 0H${r * .5}" stroke="#8d95a3" stroke-width="2.500"/></g></g>`;
const AUTO = (col = "#c9ced6") => `<path d="M10 64q-5-20 17-24l33-6q27-24 60-24h28q28 0 51 25l24 5q15 4 15 18v8q0 7-7 7H18q-7 0-8-9z" fill="${col}"/><path d="M71 34q21-15 45-15h5v15zM129 19h18q21 0 37 15h-55z" fill="#eef3f8"/><path d="M125 38v28M138 44h10" stroke="#8d95a3" stroke-width="2" fill="none" stroke-linecap="round"/><path d="M228 47h9M11 48h8" stroke="#fff" stroke-width="4" stroke-linecap="round"/>${ruota(58, 72)}${ruota(186, 72)}`;
const AUTO_TRATTO = '<path class="tr" pathLength="1" d="M10 64q-5-20 17-24l33-6q27-24 60-24h28q28 0 51 25l24 5q15 4 15 18v8q0 7-7 7h-24M168 73H76M40 73H18q-7 0-8-9M71 34q21-15 45-15h31q21 0 37 15zM125 19v47"/><circle class="tr" pathLength="1" cx="58" cy="72" r="17"/><circle class="tr" pathLength="1" cx="186" cy="72" r="17"/>';
const SCAT = (w = 70, h = 56) => `<rect width="${w}" height="${h}" rx="6" fill="#dcdfe5"/><path d="M${w * .38} 0h${w * .24}v${h * .34}l-${w * .12}-6-${w * .12} 6z" fill="#b4bac5"/><path d="M8 ${h - 10}h${w * .3}" stroke="#8d95a3" stroke-width="3" stroke-linecap="round"/>`;
const PEZZI = [
  '<circle cx="32" cy="32" r="27" fill="#c9ced6"/><circle cx="32" cy="32" r="18" fill="none" stroke="#8d95a3" stroke-width="2"/><circle cx="32" cy="32" r="10" fill="#6e6e73"/><path d="M32 9v6M32 49v6M9 32h6M49 32h6M16 16l4 4M44 44l4 4M48 16l-4 4M20 44l-4 4" stroke="#6e6e73" stroke-width="3.500" stroke-linecap="round"/>',
  '<rect x="13" y="8" width="38" height="48" rx="7" fill="#c9ced6"/><path d="M22 16v32M29 16v32M36 16v32M43 16v32" stroke="#6e6e73" stroke-width="3"/><path d="M11 12h42M11 52h42" stroke="#424245" stroke-width="5" stroke-linecap="round"/>',
  '<path d="M27 4h10v10H27z" fill="#8d95a3"/><path d="M25 14h14l2 16H23z" fill="#eef0f4" stroke="#aeb4bf" stroke-width="1.500"/><path d="M18 30h28v9H18z" fill="#6e6e73"/><path d="M25 39h14v13H25z" fill="#c9ced6"/><path d="M25 44h14M25 48h14M32 52v5h8" stroke="#6e6e73" stroke-width="2.500" fill="none"/>',
  '<path d="M20 18h17l12 12v23a5 5 0 0 1-5 5H20a5 5 0 0 1-5-5V23a5 5 0 0 1 5-5z" fill="#c9ced6"/><rect x="22" y="7" width="12" height="9" rx="2" fill="#424245"/><path d="M32 34q8 9 0 14-8-5 0-14z" fill="#6e6e73"/>',
  '<circle cx="19" cy="22" r="13" fill="none" stroke="#6e6e73" stroke-width="5" stroke-dasharray="5 3"/><circle cx="45" cy="43" r="13" fill="none" stroke="#8d95a3" stroke-width="5" stroke-dasharray="5 3"/><circle cx="19" cy="22" r="4" fill="#424245"/><circle cx="45" cy="43" r="4" fill="#424245"/>'];
const pezzo = (i, cl = "") => `<svg class="nxo-pz ${cl}" viewBox="0 0 64 64" aria-hidden="true">${PEZZI[i % PEZZI.length]}</svg>`;
const riga = (v, cl = "") => `<div class="nxo-r ${cl}"><span>${E(v.t)}${v.s ? `<small>${E(v.s)}</small>` : ""}</span>${v.v ? `<b>${E(v.v)}</b>` : ""}</div>`, vuota = (w = 70) => `<div class="nxo-r vuota"><i style="width:${w}%"></i></div>`;
/* il timbro solo se la risposta dice che è andata */
async function bollo(c, x, casa, testo, cl = "") { if (!x.ok || !testo) return; if (!c.vivo()) throw FINE; await x.p(c.timbro(casa, testo, cl)); }
const altri = (c, casa, mostrate) => { const n = Number(c.dati && c.dati.totale) - mostrate; if (n <= 0) return;
  /* 25/12: coi nomi lunghi «e altri 8» finiva sotto la frase di Jarvis: se non ci sta, la bacheca si rimpicciolisce quanto basta */
  const p = c.el(`<p class="nxo-altri">e altri ${n}</p>`, casa), q = casa.getBoundingClientRect(), k = (c.scena.getBoundingClientRect().bottom - q.top) / (p.getBoundingClientRect().bottom - q.top);
  if (k > .5 && k < 1) { casa.style.transformOrigin = "50% 0"; casa.style.scale = String(k); }
  c.entra(p, 400); };
const nulla = (c, x, casa) => { if (x.righe && !x.righe.length && Number(c.dati.totale) === 0) c.entra(c.el('<p class="nxo-altri">Niente in elenco</p>', casa), 500); };
const traccia = (c, l, ms = 700, rit = 0, passo = 70) => Promise.all(l.map((e, i) => c.muovi(e, [{strokeDashoffset: 1, opacity: 0}, {opacity: 1, offset: .05}, {strokeDashoffset: 0, opacity: 1}], ms, {ritardo: rit + i * passo})));
const resiste = (c, e) => c.muovi(e, [0, -9, 8, -6, 4, 0].map(k => ({transform: `translateX(${k}px)`})), 520);
const targa = t => `<div class="nxp-targa"><i>I</i><b>${E(t)}</b><i></i></div>`;
const cadeTarga = (c, casa, t) => t ? c.muovi(c.el(targa(t), casa), [{opacity: 0, transform: "translateY(-130px) rotate(-12deg)"}, {opacity: 1, transform: "rotate(2deg)", offset: .6}, {transform: "translateY(-9px) rotate(-1deg)", offset: .8}, {transform: "none"}], 600, {curva: "ease-in"}) : Promise.resolve();
const giorno = (d, o) => d.toLocaleDateString("it-IT", o), iso = t => { const m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}:\d{2}))?/.exec(String(t || "")); return m ? {d: new Date(+m[1], +m[2] - 1, +m[3]), o: m[4] || ""} : null; };
const quando = t => { const k = iso(t); return k ? giorno(k.d, {weekday: "short", day: "numeric", month: "short"}) + (k.o && k.o !== "00:00" ? " " + k.o : "") : String(t || ""); };
/* cartellina da officina: tavoletta scura, molla che stringe, foglio */
function tavoletta(c, x, cl = "", righe = "") {
  return c.el(`<article class="nxo-tav ${cl}"><div class="nxo-carta"><header><b>${x.scheda ? "Scheda " + E(x.scheda) : "Scheda"}</b></header><div class="nxo-rr">${righe}</div></div><i class="nxo-molla"></i></article>`, c.scena);
}
const suTav = (c, t) => c.muovi(t, [{opacity: 0, transform: "translateY(110%) rotate(-7deg)"}, {opacity: 1, transform: "none"}], 620, {curva: c.MOLLA});

/* ========== OFFICINA: la scheda ========== */
/* nuova scheda: il foglio scivola sotto la molla che scatta, l'auto si disegna, cade la targa */
R("apri_lavoro", async (c, x) => {
  const t = tavoletta(c, x, "nxo-nuova"), carta = q(t, ".nxo-carta"), molla = q(t, ".nxo-molla"), rr = q(t, ".nxo-rr"); c.el(svg(248, 92, AUTO_TRATTO, "nxo-dis"), q(t, "header"));
  suTav(c, t); c.muovi(molla, [{transform: "translateY(-16px) rotateX(58deg)"}, {transform: "translateY(-16px) rotateX(58deg)", offset: .86}, {transform: "none"}], 1080, {curva: "ease-in"});
  await x.p(c.muovi(carta, [{opacity: 0, transform: "translateY(-120%) rotate(5deg)"}, {opacity: 0, transform: "translateY(-120%) rotate(5deg)", offset: .35}, {opacity: 1, transform: "none"}], 1000)); c.spinta(.7);
  await x.p(traccia(c, qq(t, ".tr"), 620)); await x.p(cadeTarga(c, rr, x.targa));
  for (const v of x.cosa.slice(0, 3)) await x.p(c.entra(c.el(riga(v), rr), 300, {da: "translateX(50px)"})); if (!x.cosa.length) rr.insertAdjacentHTML("beforeend", vuota(64) + vuota(46));
  await bollo(c, x, t, "Aperta");
});
/* tutte le schede: appese al filo una per una, dondolano */
const TONO = s => /pront|consegnat/i.test(s) ? "ok" : /attesa|ritardo/i.test(s) ? "att" : /lavorazione/i.test(s) ? "blu" : /annull/i.test(s) ? "no" : "";
R("lavori", async (c, x) => {
  const v = x.righe ? x.righe.map(k => ({t: [k.marca, k.modello].filter(Boolean).join(" ") || "Scheda", n: k.numero, s: k.cliente, st: k.stato_testo, v: Number(k.totale) > 0 ? c.eur(k.totale) : ""})) : x.voci, l = v.slice(0, tel.matches ? 4 : 6);
  const b = banco(c, "nxo-appese", `<i class="nxo-filo"></i><div class="nxo-gri">${l.map(k => `<article><i class="nxo-pinza"></i>${k.n != null ? `<small>N. ${E(k.n)}</small>` : ""}<b>${E(k.t)}</b>${k.s ? `<span>${E(k.s)}</span>` : ""}<footer>${k.st ? `<em class="${TONO(k.st)}">${E(maiu(k.st))}</em>` : ""}${k.v ? `<strong>${E(k.v)}</strong>` : ""}</footer></article>`).join("")}</div>`);
  c.muovi(q(b, ".nxo-filo"), [{transform: "scaleX(0)"}, {transform: "none"}], 420); const a = qq(b, "article");
  await x.p(Promise.all(a.map((e, i) => c.muovi(e, [{opacity: 0, transform: "translateY(-90px) rotate(-16deg)"}, {opacity: 1, transform: "rotate(11deg)", offset: .35}, {transform: "rotate(-7deg)", offset: .58}, {transform: "rotate(3deg)", offset: .8}, {transform: "none"}], 1150, {ritardo: 240 + i * 190, curva: "ease-in-out"})))); altri(c, b, l.length); nulla(c, x, b);
});
/* una scheda: la cartella si apre e il contenuto viene fuori */
R("lavoro", async (c, x) => {
  const l = x.voci.slice(0, x.max - 1), b = banco(c, "", `<article class="nxo-cartella"><i class="nxo-ling"></i><div class="nxo-dentro"><header><b>${x.scheda ? "Scheda " + E(x.scheda) : "Scheda"}</b></header><div class="nxo-rr">${l.map(v => riga(v)).join("") || vuota(70) + vuota(50) + vuota(60)}</div></div></article>`), k = q(b, "article"), rr = q(k, ".nxo-rr");
  const cop = c.el(`<div class="nxo-cop"><b>${x.scheda ? "Scheda " + E(x.scheda) : ""}</b></div>`, k);
  await x.p(c.muovi(k, [{opacity: 0, transform: "translateX(60%) rotate(8deg)"}, {opacity: 1, transform: "none"}], 560, {curva: c.MOLLA})); c.spinta(.6);
  qq(rr, ".nxo-r").forEach((r, i) => c.entra(r, 420, {ritardo: 380 + i * 130, da: "translateY(30px) scale(.96)"}));
  await x.p(c.muovi(cop, [{transform: "perspective(1300px)", opacity: 1}, {transform: "perspective(1300px) rotateY(-100deg)", opacity: 1, offset: .8}, {transform: "perspective(1300px) rotateY(-128deg)", opacity: 0}], 900, {curva: "cubic-bezier(.5,0,.3,1)", resta: true})); cop.remove();
  if (x.targa) await x.p(cadeTarga(c, q(k, "header"), x.targa)); await x.w(l.length * 90);
});
/* riga in più: il ricambio cade nella sua casella e la riga si apre */
R("aggiungi_riga", async (c, x) => {
  const t = tavoletta(c, x, "", vuota(62) + vuota(44)), rr = q(t, ".nxo-rr"); await x.p(suTav(c, t)); const l = x.cosa.slice(0, 3);
  for (let i = 0; i < l.length; i++) {
    const r = c.el(`<div class="nxo-r con"><i class="nxo-cas">${pezzo(i)}</i><span></span>${l[i].v ? `<b>${E(l[i].v)}</b>` : ""}</div>`, rr);
    c.muovi(r, [{opacity: 0, transform: "scaleY(.1)"}, {opacity: 1, transform: "none"}], 300); await x.p(c.muovi(q(r, ".nxo-pz"), [{opacity: 0, transform: "translate(150px,-300px) rotate(260deg) scale(2.6)"}, {opacity: 1, transform: "translate(0,0) rotate(0) scale(1.15,.8)", offset: .82}, {transform: "none"}], 640, {curva: "cubic-bezier(.5,.1,.6,1)"}));
    c.spinta(.5); c.muovi(t, [{transform: "translateY(5px)"}, {transform: "none"}], 300, {curva: c.MOLLA}); await x.p(c.scrivi(q(r, "span"), l[i].t, l.length > 1 ? 7 : 13));
  }
  if (!l.length) return resiste(c, t); await bollo(c, x, t, l.length > 1 ? "Aggiunte" : "Aggiunta");
});
/* riga in meno: si strappa via e le altre si richiudono */
R("togli_riga", async (c, x) => {
  const v = x.cosa[0], t = tavoletta(c, x, "", vuota(58) + (v ? riga(v, "strappo") : '<div class="nxo-r vuota strappo"><i style="width:74%"></i></div>') + vuota(66) + vuota(40)), s = q(t, ".strappo"); await x.p(suTav(c, t)); await x.w(320);
  await x.p(resiste(c, s)); if (!x.ok) return; const h = s.offsetHeight + 10, sotto = qq(t, ".strappo ~ .nxo-r"); c.spinta(.8);
  await x.p(c.muovi(s, [{transform: "none", opacity: 1}, {transform: "translate(26px,-12px) rotate(5deg) scale(1.05)", opacity: 1, offset: .24}, {transform: "translate(64%,150px) rotate(27deg)", opacity: 1, offset: .75}, {transform: "translate(80%,330px) rotate(46deg)", opacity: 0}], 1050, {curva: "cubic-bezier(.4,.1,.7,1)", resta: true})); s.remove();
  await x.p(Promise.all(sotto.map((r, i) => c.muovi(r, [{transform: `translateY(${h}px)`}, {transform: "none"}], 420, {ritardo: i * 60, curva: c.MOLLA})))); await bollo(c, x, t, "Tolta");
});
const MATITA = '<svg class="nxo-matita" viewBox="0 0 120 120" aria-hidden="true"><path d="M8 112l8-28L92 8q6-6 12 0l8 8q6 6 0 12L36 104z" fill="#424245"/><path d="M8 112l8-28 20 20z" fill="#e9dcc8"/><path d="M8 112l3-10 7 7z" fill="#1d1d1f"/><path d="M84 16l20 20" stroke="#c9ced6" stroke-width="7"/></svg>';
/* riga corretta: la matita barra il vecchio e scrive il nuovo */
R("correggi_riga", async (c, x) => {
  const t = tavoletta(c, x, "", vuota(52) + '<div class="nxo-r vuota vecchia"><i style="width:80%"></i><u></u></div><div class="nxo-r nuova"><span></span></div>' + vuota(60)), n = q(t, ".nuova"), u = q(t, ".vecchia u"), m = c.el(MATITA, q(t, ".nxo-rr")), v = x.cosa[0]; if (!v) n.remove(); await x.p(suTav(c, t));
  const y = q(t, ".vecchia").offsetTop - 74, w = n.offsetWidth || 300; if (!x.ok) { m.remove(); return resiste(c, q(t, ".vecchia")); }
  m.style.transform = `translate(${w * .8}px,${y + 46}px)`; c.muovi(m, [{opacity: 0, transform: `translate(${w}px,${y - 120}px) rotate(30deg)`}, {opacity: 1, transform: `translate(6px,${y}px)`}], 460); await x.w(440);
  c.muovi(u, [{transform: "scaleX(0)"}, {transform: "none"}], 420); await x.p(c.muovi(m, [{transform: `translate(6px,${y}px)`}, {transform: `translate(${w * .8}px,${y}px)`}], 420)); c.spinta(.4);
  if (v) { c.muovi(m, [...Array(9)].map((_, i) => ({transform: `translate(${10 + i / 8 * w * .74}px,${y + 46 + (i % 2) * 9}px) rotate(${i % 2 ? 4 : -4}deg)`})), Math.min(1500, 300 + v.t.length * 16)); await x.p(c.scrivi(q(n, "span"), v.t + (v.v ? " " + v.v : ""), 15)); }
  c.muovi(m, [{opacity: 1}, {opacity: 0, transform: `translate(${w}px,-160px) rotate(24deg)`}], 380, {resta: true}).then(() => m.remove()); await bollo(c, x, t, "Corretta");
});
/* cambio di stato: l'auto percorre le fermate e si ferma a quella detta */
const FERMATE = [["aperto", "Aperto"], ["in lavorazione", "In lavorazione"], ["attesa", "In attesa ricambi"], ["pront", "Pronto"], ["consegnat", "Consegnato"]];
R("cambia_stato_lavoro", async (c, x) => {
  const t = x.t.toLowerCase(), i = x.ok ? [4, 3, 2, 1, 0].find(k => new RegExp(FERMATE[k][0] + "|" + (k === 1 ? "in corso" : k === 0 ? "\\baperta" : FERMATE[k][0])).test(t)) : undefined;
  const b = banco(c, "nxo-linea", `<div class="nxo-bin"><i></i><u></u></div>${FERMATE.map(k => `<div class="nxo-fer"><i></i><b>${k[1]}</b></div>`).join("")}<div class="nxo-nav">${svg(248, 92, AUTO("#0071e3"))}</div>`), f = qq(b, ".nxo-fer"), nav = q(b, ".nxo-nav"), u = q(b, ".nxo-bin u");
  c.muovi(q(b, ".nxo-bin i"), [{transform: "scaleY(0)"}, {transform: "none"}], 620); f.forEach((e, k) => c.entra(e, 420, {ritardo: 160 + k * 90, da: "translateX(40px)"})); const cy = k => f[k].offsetTop + f[k].offsetHeight / 2 - nav.offsetHeight / 2;
  if (i === undefined) { nav.style.transform = `translateY(${cy(0)}px)`; await x.w(900); return x.ok ? null : resiste(c, q(b, ".nxo-nav svg")); }
  nav.style.transform = `translateY(${cy(i)}px)`; u.style.transform = `scaleY(${i / 4})`; c.entra(q(nav, "svg"), 420, {da: "translateX(-90px)"}); const via = [...Array(i + 1)].map((_, k) => ({transform: `translateY(${cy(k)}px)`}));
  if (i) { c.muovi(u, [{transform: "scaleY(0)"}, {transform: `scaleY(${i / 4})`}], 480 * i, {ritardo: 700, curva: "ease-in-out"}); [...Array(i)].forEach((_, k) => setTimeout(() => f[k].classList.add("fatta"), 700 + k * 480)); await x.p(c.muovi(nav, via, 480 * i, {ritardo: 700, curva: "ease-in-out"})); } else await x.w(700);
  f.slice(0, i).forEach(e => e.classList.add("fatta")); f[i].classList.add("qui", ["", "blu", "att", "ok", "ok"][i] || "g"); c.spinta(.9); await x.p(c.muovi(f[i], [{transform: "none"}, {transform: "scale(1.12)"}, {transform: "none"}], 520, {curva: c.MOLLA}));
});
/* scheda annullata: il foglio entra nella trita-carta ed esce a strisce */
R("annulla_scheda", async (c, x) => {
  const b = banco(c, "nxo-trita", `<div class="nxo-sopra"><div class="nxo-carta"><header><b>${x.scheda ? "Scheda " + E(x.scheda) : "Scheda"}</b></header><div class="nxo-rr">${x.cosa[0] ? riga(x.cosa[0]) : ""}${vuota(70)}${vuota(48)}</div></div></div><div class="nxo-bocca"><i></i><em></em></div><div class="nxo-strisce">${"<i></i>".repeat(16)}</div>`), k = q(b, ".nxo-carta"), s = qq(b, ".nxo-strisce i"), bo = q(b, ".nxo-bocca");
  c.entra(bo, 460); await x.p(c.muovi(k, [{opacity: 0, transform: "translateY(-90%) rotate(6deg)"}, {opacity: 1, transform: "translateY(-6%)"}], 620, {curva: c.MOLLA})); if (!x.ok) { s.forEach(e => e.remove()); return resiste(c, k); }
  await x.w(180); c.spinta(.8); c.muovi(bo, [...Array(17)].map((_, i) => ({transform: `translate(${i % 2 ? 2 : -2}px,${i % 3 ? 1 : -1}px)`})), 1500, {curva: "linear"});
  s.forEach((e, i) => c.muovi(e, [{transform: "scaleY(0)"}, {transform: "scaleY(1)", offset: .8}, {transform: `scaleY(1) rotate(${i % 2 ? 3 : -3}deg)`, offset: .9}, {transform: "none"}], 1700 + (i * 53) % 260, {ritardo: 120, curva: "linear"}));
  await x.p(c.muovi(k, [{transform: "translateY(-6%)"}, {transform: "translateY(112%)"}], 1560, {curva: "linear", resta: true})); k.style.visibility = "hidden"; await bollo(c, x, b, "Annullata", "rosso");
});
/* ore in agenda: i blocchi cadono nella settimana e s'incastrano */
R("pianifica_scheda", async (c, x) => {
  const wd = x.data ? (x.data.getDay() + 6) % 7 : -1, col = wd >= 0 && wd < 6 ? wd : 2, n = Math.max(1, Math.min(5, Math.round(parseFloat(String(x.ore).replace(",", "."))) || 2));
  const b = banco(c, "nxo-sett", `<div class="nxo-tab"><header>${GG.map((d, i) => `<small class="${i === wd ? "qui" : ""}">${wd >= 0 && wd < 6 ? d : ""}</small>`).join("")}</header><div class="nxo-gr">${"<i></i>".repeat(36)}</div></div><div class="nxo-l">${x.cosa.slice(0, 2).map(v => riga(v)).join("")}</div>`), gr = q(b, ".nxo-gr"); const cel = qq(gr, "i"); cel.forEach((e, i) => c.muovi(e, [{opacity: 0, transform: "scale(.4)"}, {opacity: 1, transform: "none"}], 280, {ritardo: (i % 6) * 45 + Math.floor(i / 6) * 35}));
  c.entra(q(b, ".nxo-tab"), 480); await x.w(560); if (!x.ok) { q(b, ".nxo-l").remove(); return; }
  for (let k = 0; k < n; k++) { const z = c.el(`<u style="grid-area:${6 - k}/${col + 1}"></u>`, gr); c.muovi(z, [{opacity: 0, transform: "translate(-120px,-420px) rotate(-90deg)"}, {opacity: 1, transform: "translate(0,-190px) rotate(0)", offset: .45}, {transform: "none", offset: .9}, {transform: "scale(1.08,.86)", offset: .95}, {transform: "none"}], 620, {curva: "ease-in"}); await x.w(230); }
  await x.w(420); c.spinta(.8); c.muovi(q(b, ".nxo-tab"), [{transform: "translateY(6px)"}, {transform: "none"}], 380, {curva: c.MOLLA}); await x.p(Promise.all(qq(b, ".nxo-l .nxo-r").map((r, i) => c.entra(r, 420, {ritardo: i * 110})))); await bollo(c, x, q(b, ".nxo-tab"), "In agenda");
});

/* ========== OFFICINA: il tempo ========== */
const CRONO = g(150, 176, "nxo-cas-c", `<circle r="128" fill="#fff" stroke="#c9ced6" stroke-width="12"/><circle class="arco" r="104" pathLength="1" fill="none" stroke="#0071e3" stroke-width="9" transform="rotate(-90)"/>${[...Array(60)].map((_, i) => `<path d="M0 -${i % 5 ? 92 : 86}V-96" transform="rotate(${i * 6})" stroke="${i % 5 ? "#c7c7cc" : "#424245"}" stroke-width="${i % 5 ? 2 : 4}"/>`).join("")}`)
  + g(150, 30, "nxo-pul", '<rect x="-14" y="-6" width="28" height="26" rx="5" fill="#424245"/><rect x="-22" y="-20" width="44" height="18" rx="7" fill="#6e6e73"/>') + `<g transform="translate(150 176)"><g class="nxo-lan"><path d="M0 26V-80" stroke="#0071e3" stroke-width="6" stroke-linecap="round"/><circle r="10" fill="#1d1d1f"/></g></g>`;
/* ore che partono: pollice sul pulsante, la lancetta scatta e continua a girare */
R("ore_inizia", async (c, x) => {
  const b = banco(c, "nxo-crono", `${svg(300, 316, CRONO)}<div class="nxo-l">${x.cosa.slice(0, 2).map(v => riga(v)).join("")}</div>`), l = q(b, ".nxo-lan"); q(b, ".arco").style.opacity = 0;
  await x.p(c.muovi(q(b, "svg"), [{opacity: 0, transform: "scale(.4) rotate(-60deg)"}, {opacity: 1, transform: "none"}], 700, {curva: c.MOLLA})); if (!x.ok) { q(b, ".nxo-l").remove(); return resiste(c, l); }
  c.muovi(q(b, ".nxo-pul"), [{transform: "none"}, {transform: "translateY(12px)"}, {transform: "none"}], 320); await x.w(150); c.spinta(1); c.scintille(q(b, "svg").offsetLeft + q(b, "svg").clientWidth / 2, 60, 10);
  q(b, ".arco").style.opacity = 1; b.classList.add("va"); c.muovi(q(b, ".arco"), [{strokeDashoffset: 1}, {strokeDashoffset: 0}], 2600, {curva: "linear"}); qq(b, ".nxo-r").forEach((r, i) => c.entra(r, 460, {ritardo: 200 + i * 160, da: "translateY(40px)"}));
  c.entra(c.el('<div class="nxo-spia"><i></i>In corso</div>', b), 420, {ritardo: 700}); await x.w(2700);
});
/* ore che si fermano: la lancetta frena, rimbalza e restano scritte le ore */
R("ore_ferma", async (c, x) => {
  const b = banco(c, "nxo-crono stop", `${svg(300, 316, CRONO)}<strong class="nxo-grande"></strong><div class="nxo-l">${x.cosa.slice(0, 1).map(v => riga(v)).join("")}</div>`), l = q(b, ".nxo-lan"), r = q(b, ".nxo-r"); c.entra(q(b, "svg"), 420, {da: "translateX(-70%)"}); if (r) c.entra(r, 420, {ritardo: 1500});
  await x.p(c.muovi(l, [{transform: "rotate(-1200deg)"}, {transform: "rotate(-250deg)", offset: .55}, {transform: "rotate(9deg)", offset: .86}, {transform: "rotate(-4deg)", offset: .93}, {transform: "none"}], 1500, {curva: "linear"})); if (!x.ok) return;
  c.muovi(q(b, ".nxo-pul"), [{transform: "none"}, {transform: "translateY(12px)"}, {transform: "none"}], 300); c.muovi(q(b, "svg"), [{transform: "none"}, {transform: "rotate(-5deg)"}, {transform: "rotate(4deg)"}, {transform: "none"}], 420); c.spinta(1);
  if (x.ore) await x.p(c.tabellone(q(b, ".nxo-grande"), x.ore + (/^1$/.test(x.ore) ? " ora" : " ore"))); else q(b, ".nxo-grande").remove(); await bollo(c, x, b, "Fermate");
});

/* ========== OFFICINA: le carte ========== */
/* fattura: esce a scatti dalla stampante */
R("fattura_lavoro", async (c, x) => {
  const b = banco(c, "nxo-stampa", `<div class="nxo-stp"><i></i><em></em></div><div class="nxo-esce"><article class="nxo-fat"><header><b>Fattura</b>${x.scheda ? `<span>Scheda ${E(x.scheda)}</span>` : ""}</header><div class="nxo-rr">${x.cosa.filter(v => !/^total/i.test(v.t)).slice(0, 3).map(v => riga(v)).join("") || vuota(72) + vuota(54) + vuota(63)}</div><footer>${x.eTotale ? "<small>Totale</small>" : ""}<strong></strong></footer></article></div>`), f = q(b, ".nxo-fat"), k = [0, .24, .5, .74, 1];
  c.entra(q(b, ".nxo-stp"), 440, {da: "translateY(-60px)"}); const pr = [];
  k.forEach((o, i) => { pr.push({transform: `translateY(${-104 + o * 104}%)`, offset: Math.min(1, i * .25)}); if (i < 4) pr.push({transform: `translateY(${-104 + o * 104}%)`, offset: i * .25 + .07}); }); if (!x.ok) { f.style.transform = "translateY(-78%)"; return x.p(c.muovi(f, [{transform: "translateY(-104%)"}, {transform: "translateY(-70%)"}, {transform: "translateY(-78%)"}], 700, {ritardo: 300})); }
  await x.p(c.muovi(f, pr, 1700, {ritardo: 320, curva: "linear"})); c.spinta(.7); if (x.totale) await x.p(c.tabellone(q(f, "strong"), x.totale)); await bollo(c, x, f, "Emessa");
});
/* preventivo: la calcolatrice batte da sola e il rotolino esce */
R("preventivo", async (c, x) => {
  const l = x.voci.slice(0, 4), b = banco(c, "nxo-calc", `<div class="nxo-rot"><div class="nxo-scon">${l.map(v => riga(v)).join("") || vuota(70) + vuota(50)}</div></div><div class="nxo-mac"><div class="nxo-disp"><strong></strong></div><div class="nxo-tas">${[7, 8, 9, "÷", 4, 5, 6, "×", 1, 2, 3, "+"].map(k => `<i>${k}</i>`).join("")}</div></div>`), t = qq(b, ".nxo-tas i"), s = q(b, ".nxo-scon"), d = q(b, ".nxo-disp strong");
  await x.p(c.entra(q(b, ".nxo-mac"), 520, {da: "translateY(120px)"})); [4, 9, 1, 11, 6, 2, 8, 11].forEach((k, i) => { c.muovi(t[k], [{transform: "none", background: "#fff"}, {transform: "scale(.84)", background: "#cfe4fb"}, {transform: "none", background: "#fff"}], 210, {ritardo: i * 125}); });
  const h = s.offsetHeight; const n = Math.max(2, l.length), pr = [...Array(n + 1)].map((_, i) => ({transform: `translateY(${h * (1 - i / n)}px)`, easing: "cubic-bezier(.2,.9,.3,1)"}));
  c.muovi(s, pr, 1500, {ritardo: 200, curva: "linear"}); await x.w(1050); if (x.totale) await x.p(c.tabellone(d, x.totale)); else await x.w(700); c.spinta(.7);
  if (x.ok) { const m = /\b(approvato|accettato)\b/i.test(x.t) && !/\bnon\b[^.]{0,30}(?:approvat|accettat)|attesa|quando|appena/i.test(x.t); if (m) await bollo(c, x, q(b, ".nxo-mac"), "Approvato"); else if (/\brifiutato\b/i.test(x.t) && !/\bnon\b/i.test(x.t)) await bollo(c, x, q(b, ".nxo-mac"), "Rifiutato", "rosso"); else if (/\b(?:pronto|preparato|creato)\b/i.test(x.t)) await bollo(c, x, q(b, ".nxo-mac"), "Pronto"); }
});
/* nota di credito: il foglio rosso arriva dall'altra parte e copre la fattura, la freccia torna indietro */
R("nota_di_credito", async (c, x) => {
  const b = banco(c, "nxo-storno", `<article class="nxo-fat a"><header><b>Fattura</b></header>${vuota(70)}${vuota(52)}${vuota(60)}</article><article class="nxo-fat b"><header><b>Nota di credito</b></header><div class="nxo-rr">${x.cosa.filter(v => !/^total/i.test(v.t)).slice(0, 2).map(v => riga(v)).join("") || vuota(66)}</div><footer><strong></strong></footer></article>${svg(200, 120, '<path class="tr" pathLength="1" d="M182 98V66q0-42-42-42H34"/><path class="tr" pathLength="1" d="M58 4L30 24l28 22"/>', "nxo-fre")}`), a = q(b, ".a"), n = q(b, ".b"); if (!x.ok) { n.remove(); q(b, ".nxo-fre").remove(); return x.p(c.entra(a, 520)); }
  c.muovi(n, [{opacity: 0}, {opacity: 0}], 760); c.muovi(q(b, ".nxo-fre"), [{opacity: 0}, {opacity: 0}], 1500); await x.p(c.muovi(a, [{opacity: 0, transform: "translate(-120%,-20px) rotate(-14deg)"}, {opacity: 1, transform: "rotate(-5deg)"}], 640, {curva: c.MOLLA}));
  c.muovi(a, [{opacity: 1}, {opacity: .55}], 500, {ritardo: 200}); await x.p(c.muovi(n, [{opacity: 0, transform: "translate(130%,60px) rotate(18deg)"}, {opacity: 1, transform: "none"}], 760, {curva: c.MOLLA})); c.spinta(.8);
  await x.p(traccia(c, qq(b, ".tr"), 460, 0, 260)); if (x.totale) await x.p(c.tabellone(q(n, "strong"), x.totale)); await bollo(c, x, n, "Stornata", "rosso");
});
/* verbale di consegna: l'auto si disegna sul foglio, le caselle spuntano vuote, la riga aspetta la firma */
R("lettera_consegna", async (c, x) => {
  const b = banco(c, "", `<article class="nxo-verb"><header><b>Verbale di consegna</b></header>${svg(248, 92, AUTO_TRATTO, "nxo-dis")}<div class="nxo-chk">${["Chiavi", "Km", "Carburante", "Documenti", "Accessori", "Danni"].map(k => `<span><i></i>${k}</span>`).join("")}</div><div class="nxo-l">${x.cosa.slice(0, 1).map(v => riga(v)).join("")}</div><div class="nxo-firma"><i></i><small>firma al ritiro</small></div></article>`), f = q(b, "article");
  await x.p(c.muovi(f, [{opacity: 0, transform: "perspective(1200px) rotateX(70deg) translateY(200px)"}, {opacity: 1, transform: "perspective(1200px)"}], 640)); if (!x.ok) return; await x.p(traccia(c, qq(f, ".tr"), 700, 0, 110)); await x.p(cadeTarga(c, q(f, "header"), x.targa));
  qq(f, ".nxo-chk span").forEach((e, i) => c.entra(e, 380, {ritardo: i * 80, da: "scale(.4)"})); await x.w(620); await x.p(c.muovi(q(f, ".nxo-firma i"), [{transform: "scaleX(0)"}, {transform: "none"}], 460)); await bollo(c, x, f, "Pronto");
});

/* ========== AGENDA ========== */
/* la giornata: una linea che scende e accende gli appuntamenti */
R("agenda", async (c, x) => {
  let l = x.righe ? x.righe.map(k => { const w = iso(k.inizio); return {t: k.titolo || "Appuntamento", s: k.cliente, o: w ? w.o : "", g: w ? giorno(w.d, {weekday: "long", day: "numeric", month: "long"}) : ""}; }) : x.voci.map(k => ({t: k.t, o: /^\d{1,2}:\d{2}$/.test(k.v) ? k.v : "", s: /^\d{1,2}:\d{2}$/.test(k.v) ? "" : k.v, g: ""})); const tutti = l.length; l = l.slice(0, tel.matches ? 5 : 7); let ug = "";
  const b = banco(c, "nxo-gior", `<div class="nxo-tl"><i class="nxo-asse"></i><i class="nxo-sole"></i>${l.map(k => { const nuovo = k.g && k.g !== ug; ug = k.g || ug; return `${nuovo ? `<h4>${E(maiu(k.g))}</h4>` : ""}<div class="nxo-ev"><time>${E(k.o)}</time><u></u><p><b>${E(k.t)}</b>${k.s ? `<span>${E(k.s)}</span>` : ""}</p></div>`; }).join("")}</div>`), tl = q(b, ".nxo-tl"), ev = qq(tl, ".nxo-ev,h4"), h = tl.offsetHeight || 1, ms = Math.max(900, ev.length * 330);
  c.muovi(q(b, ".nxo-asse"), [{transform: "scaleY(0)"}, {transform: "none"}], ms, {curva: "linear"}); const sole = q(b, ".nxo-sole"); c.muovi(sole, [{transform: "none", opacity: 1}, {transform: `translateY(${h}px)`, opacity: 1, offset: .96}, {transform: `translateY(${h}px) scale(2.4)`, opacity: 0}], ms + 160, {curva: "linear"}).then(() => sole.remove());
  await x.p(Promise.all(ev.map((e, i) => { const r = e.offsetTop / h * ms, u = q(e, "u"), p = q(e, "p") || e; if (u) c.muovi(u, [{transform: "scale(0)"}, {transform: "scale(1.9)"}, {transform: "none"}], 420, {ritardo: r}); if (e !== p) c.entra(q(e, "time"), 360, {ritardo: r, da: "translateX(-26px)"}); return c.muovi(p, [{opacity: 0, transform: "translateX(50px) scaleX(.7)"}, {opacity: 1, transform: "none"}], 460, {ritardo: r + 60, curva: c.MOLLA}); })));
  if (tutti > l.length || Number(c.dati.totale) > l.length) altri({...c, dati: {totale: Number(c.dati.totale) || tutti}}, b, l.length); nulla(c, x, b);
});
/* i promemoria: foglietti attaccati al muro uno a uno */
const POST = (k, i) => `<article class="nxo-post p${i % 4}"><b>${E(k.t)}</b>${k.s ? `<small>${E(k.s)}</small>` : ""}${k.r ? `<em>${E(k.r)}</em>` : ""}</article>`;
R("promemoria_elenco", async (c, x) => {
  const v = x.righe ? x.righe.map(k => ({t: k.testo || k.titolo || "Promemoria", s: k.quando_iso ? quando(k.quando_iso) : quando(k.quando), r: k.ripeti})) : x.voci.map(k => ({t: k.t, s: k.v})), l = v.slice(0, tel.matches ? 4 : 6), b = banco(c, "nxo-muro", `<div class="nxo-gri">${l.map(POST).join("")}</div>`);
  await x.p(Promise.all(qq(b, "article").map((e, i) => c.muovi(e, [{opacity: 0, transform: `translate(${i % 2 ? 160 : -160}px,220px) rotate(${i % 2 ? 40 : -40}deg) scale(1.5)`}, {opacity: 1, transform: "scale(1.09) rotate(3deg)", offset: .72}, {transform: "none"}], 620, {ritardo: i * 230, curva: "cubic-bezier(.3,.6,.3,1)"}).then(() => c.vivo() && c.spinta(.35))))); altri(c, b, l.length); nulla(c, x, b);
});
/* promemoria tolti: il foglietto si scolla dal basso e plana via */
R("promemoria_togli @promemoria_togli", async (c, x) => {
  const n = Math.max(1, Math.min(4, Number(c.dati.numero) || 1)), v = n === 1 && x.cosa[0], b = banco(c, "nxo-muro solo", `<div class="nxo-gri n${n}">${[...Array(n)].map((_, i) => `<div class="nxo-orma">${v ? POST(v, i) : `<article class="nxo-post p${i}">${vuota(80)}${vuota(54)}</article>`}</div>`).join("")}</div>`), a = qq(b, ".nxo-post"); await x.p(Promise.all(a.map((e, i) => c.entra(e, 460, {ritardo: i * 70}))));
  await x.w(350); await x.p(Promise.all(a.map((e, i) => c.muovi(e, [{transform: "none"}, {transform: "rotateX(38deg)", offset: .5}, {transform: "rotateX(24deg)", offset: .7}, {transform: "rotateX(48deg)"}], 640, {ritardo: i * 90})))); if (!x.ok || (c.dati.numero !== undefined && !Number(c.dati.numero))) return;
  c.spinta(.7); await x.p(Promise.all(a.map((e, i) => c.muovi(e, [{opacity: 1, transform: "rotateX(48deg)"}, {opacity: 1, transform: "translate(70px,90px) rotate(18deg)", offset: .35}, {opacity: 1, transform: "translate(-50px,220px) rotate(-16deg)", offset: .68}, {opacity: 0, transform: "translate(80px,420px) rotate(24deg)"}], 1250, {ritardo: i * 140, curva: "ease-in-out", resta: true}).then(() => { e.style.visibility = "hidden"; })))); await bollo(c, x, b, n > 1 ? "Tolti" : "Tolto");
});
/* notifiche: il telefono vibra, la campana suona, l'interruttore va dove sta davvero */
R("notifiche_stato", async (c, x) => {
  const spente = /\b(?:spente|disattiv\p{L}*|non (?:sono )?attiv\p{L}*|nessun telefono)/iu.test(x.t), accese = !spente && /\b(?:attive|attivate|accese|attivo)\b/i.test(x.t), l = x.voci.slice(0, 3);
  const b = banco(c, "nxo-noti", `<div class="nxo-tele"><i class="nxo-tacca"></i>${svg(120, 120, `<g class="m nxo-camp"><path d="M60 14a30 30 0 0 1 30 30c0 32 12 38 12 38H18s12-6 12-38a30 30 0 0 1 30-30z" fill="${spente ? "#c7c7cc" : "#1d1d1f"}"/><path d="M60 6v10" stroke="${spente ? "#c7c7cc" : "#1d1d1f"}" stroke-width="8" stroke-linecap="round"/></g>` + g(60, 94, "nxo-batt", `<circle r="11" fill="${spente ? "#aeaeb2" : "#424245"}"/>`))}<div class="nxo-int ${accese ? "su" : ""}"><i></i></div></div><div class="nxo-l">${l.map(v => riga(v)).join("")}</div>`), t = q(b, ".nxo-tele");
  await x.p(c.muovi(t, [{opacity: 0, transform: "translateY(110%)"}, {opacity: 1, transform: "none"}], 620, {curva: c.MOLLA})); if (accese) { c.muovi(q(b, ".nxo-int i"), [{transform: "translateX(0)"}, {transform: "translateX(26px)"}], 420, {ritardo: 150, curva: c.MOLLA}); await x.w(480); c.spinta(.8);
    c.muovi(q(b, ".nxo-camp"), [0, 22, -20, 15, -11, 6, 0].map(k => ({transform: `rotate(${k}deg)`})), 1150); c.muovi(q(b, ".nxo-batt"), [0, -14, 14, -10, 8, -4, 0].map(k => ({transform: `translateX(${k}px)`})), 1150); c.muovi(t, [0, 3, -3, 3, -3, 2, 0].map(k => ({transform: `translateX(${k}px)`})), 460, {volte: 2}); }
  await x.p(Promise.all(qq(b, ".nxo-r").map((r, i) => c.entra(r, 460, {ritardo: 200 + i * 200, da: "translateY(-60px) scale(.8)"}))));
});
const quadrante = (cl = "") => svg(300, 300, `<circle cx="150" cy="150" r="138" fill="#fff" stroke="#e3e5ea" stroke-width="6"/>${[...Array(12)].map((_, i) => `<path d="M150 ${i % 3 ? 30 : 26}V${i % 3 ? 40 : 46}" transform="rotate(${i * 30} 150 150)" stroke="#424245" stroke-width="${i % 3 ? 4 : 7}" stroke-linecap="round"/>`).join("")}<g transform="translate(150 150)"><g class="nxo-lan h"><path d="M0 0V-62" stroke="#1d1d1f" stroke-width="12" stroke-linecap="round"/></g><g class="nxo-lan min"><path d="M0 0V-98" stroke="#1d1d1f" stroke-width="7" stroke-linecap="round"/></g><circle r="9" fill="#0071e3"/></g>`, cl);
async function lancette(c, b, ora, ms = 1300) { const [h, m] = ora.split(":").map(Number), ah = (h % 12) * 30 + m / 2, am = m * 6, a = q(b, ".nxo-lan.h"), z = q(b, ".nxo-lan.min"); a.style.transform = `rotate(${ah}deg)`; z.style.transform = `rotate(${am}deg)`; c.muovi(a, [{transform: "rotate(0deg)"}, {transform: `rotate(${ah + 360}deg)`}], ms); return c.muovi(z, [{transform: "rotate(0deg)"}, {transform: `rotate(${am + 1800}deg)`}], ms); }
/* primo orario libero: le lancette corrono e si fermano lì; gli orari escono come biglietti */
R("primi_orari_liberi", async (c, x) => {
  const l = x.voci.slice(0, tel.matches ? 3 : 4), b = banco(c, "nxo-orol", `${quadrante()}<div class="nxo-l">${l.map(v => `<div class="nxo-big">${riga(v)}</div>`).join("")}</div>`); c.entra(q(b, "svg"), 520, {da: "scale(.3)"});
  await x.w(280); if (x.ora[0]) { await x.p(lancette(c, b, x.ora[0])); c.spinta(.9); c.muovi(q(b, "svg"), [{transform: "none"}, {transform: "scale(1.06)"}, {transform: "none"}], 420, {curva: c.MOLLA}); }
  await x.p(Promise.all(qq(b, ".nxo-big").map((e, i) => c.muovi(e, [{opacity: 0, transform: "translateY(-46px) scaleY(.2)"}, {opacity: 1, transform: "none"}], 460, {ritardo: i * 170, curva: c.MOLLA}))));
});
/* carico: ogni ora è un mattone sulla colonna del suo meccanico */
R("carico_officina", async (c, x) => {
  const v = x.voci.map(k => { const m = /(\d{1,3}(?:[.,]\d+)?)\s?(?:ore|ora|h)\b/i.exec(k.v ? k.t + " " + k.v : k.t); return {t: k.t, v: k.v || (m ? m[0] : ""), n: m ? parseFloat(m[1].replace(",", ".")) : 0}; }).filter(k => k.n).slice(0, tel.matches ? 3 : 5), max = Math.max(1, ...v.map(k => k.n)), u = Math.max(1, Math.ceil(max / 10));
  if (!v.length) { const b = banco(c, "", `<div class="nxo-l">${x.voci.slice(0, x.max).map(k => riga(k)).join("")}</div>`); return x.p(Promise.all(qq(b, ".nxo-r").map((r, i) => c.muovi(r, [{opacity: 0, transform: "translateY(-200px)"}, {opacity: 1, transform: "none"}], 520, {ritardo: (5 - i) * 110, curva: "ease-in"})))); }
  const b = banco(c, "nxo-carico", `<div class="nxo-colo">${v.map(k => `<div><strong>${E(k.v)}</strong><p>${"<i></i>".repeat(Math.max(1, Math.round(k.n / u)))}</p><span>${E(k.t.replace(k.v, "").replace(/[\s,:(–-]+$/, ""))}</span></div>`).join("")}</div>`);
  await x.p(Promise.all(qq(b, ".nxo-colo>div").flatMap((d, k) => { const m = qq(d, "i"); c.entra(q(d, "span"), 380, {ritardo: k * 90}); c.entra(q(d, "strong"), 420, {ritardo: 420 + k * 90 + m.length * 120, da: "scale(.3)"}); return m.reverse().map((e, i) => c.muovi(e, [{opacity: 0, transform: "translateY(-340px) rotate(8deg)"}, {opacity: 1, transform: "none", offset: .8}, {transform: "scaleY(.7)", offset: .88}, {transform: "none"}], 480, {ritardo: 120 + k * 90 + i * 120, curva: "ease-in"})); }))); c.spinta(.8);
});
/* agenda dei meccanici: i cartellini col nome calano dal loro nastro */
R("agenda_meccanici", async (c, x) => {
  const l = x.voci.slice(0, tel.matches ? 4 : 6), b = banco(c, "nxo-mecc", `<div class="nxo-gri">${l.map(v => `<article><i class="nxo-nastro"></i><i class="nxo-foro"></i>${svg(64, 64, '<path d="M43 8a14 14 0 0 0-15 19L8 47a6 6 0 0 0 9 9l20-20a14 14 0 0 0 19-15l-9 8-9-3-3-9z" fill="#424245"/>', "nxo-chi")}<b>${E(v.t)}</b>${v.v ? `<strong>${E(v.v)}</strong>` : ""}</article>`).join("")}</div>`);
  await x.p(Promise.all(qq(b, "article").map((e, i) => { c.muovi(q(e, ".nxo-chi"), [{transform: "rotate(-150deg)"}, {transform: "rotate(16deg)", offset: .7}, {transform: "none"}], 700, {ritardo: 500 + i * 150}); return c.muovi(e, [{opacity: 0, transform: "translateY(-130%)"}, {opacity: 1, transform: "translateY(16px)", offset: .6}, {transform: "translateY(-6px)", offset: .8}, {transform: "none"}], 820, {ritardo: i * 150, curva: "ease-out"}); })));
});
/* orari di visita: le porte del salone si aprono e gli orari sono lì */
R("orari_visita", async (c, x) => {
  const l = x.voci.slice(0, 4), b = banco(c, "", `<div class="nxo-salone"><div class="nxo-inseg"></div><div class="nxo-vano"><div class="nxo-l">${l.map(v => riga(v)).join("")}</div><i class="nxo-porta s"></i><i class="nxo-porta d"></i></div></div>`), [s, d] = qq(b, ".nxo-porta"); await x.p(c.entra(q(b, ".nxo-salone"), 520, {da: "translateY(80px) scale(.9)"})); await x.w(160); c.spinta(.8);
  c.muovi(s, [{transform: "translateX(0)"}, {transform: "translateX(-91%)"}], 1000, {curva: "cubic-bezier(.6,0,.2,1)"}); c.muovi(d, [{transform: "translateX(0)"}, {transform: "translateX(91%)"}], 1000, {curva: "cubic-bezier(.6,0,.2,1)"});
  await x.p(Promise.all(qq(b, ".nxo-r").map((r, i) => c.muovi(r, [{opacity: 0, transform: "scale(.7)"}, {opacity: 1, transform: "none"}], 520, {ritardo: 480 + i * 160, curva: c.MOLLA}))));
});
const CHIAVE = '<svg class="nxo-key" viewBox="0 0 60 110" aria-hidden="true"><circle cx="30" cy="12" r="9" fill="none" stroke="#8d95a3" stroke-width="4"/><rect x="14" y="20" width="32" height="42" rx="11" fill="#1d1d1f"/><path d="M22 33h16M22 42h16" stroke="#6e6e73" stroke-width="4" stroke-linecap="round"/><path d="M25 62h10v36l-5 7-5-7z" fill="#b4bac5"/><path d="M35 72h5M35 82h4" stroke="#b4bac5" stroke-width="4"/></svg>';
/* consegne: la bacheca delle chiavi, ognuna col suo cartellino; quelle a rischio tremano */
R("consegne", async (c, x) => {
  const v = x.righe ? x.righe.map(k => ({t: k.veicolo || "Veicolo", s: quando(k.consegna_il), st: k.stato_testo, r: k.rischio})) : x.voci.map(k => ({t: k.t, s: k.v})), l = v.slice(0, tel.matches ? 4 : 6), b = banco(c, "nxo-bach", `<div class="nxo-gri">${l.map(k => `<div class="nxo-gan ${k.r === "alto" ? "no" : k.r === "medio" ? "att" : ""}"><i></i><div class="nxo-pend">${CHIAVE}<p><b>${E(k.t)}</b>${k.s ? `<span>${E(k.s)}</span>` : ""}${k.r === "alto" ? "<em>A rischio</em>" : k.st ? `<em>${E(maiu(k.st))}</em>` : ""}</p></div></div>`).join("")}</div>`); c.entra(q(b, ".nxo-gri"), 460);
  await x.p(Promise.all(qq(b, ".nxo-pend").map((e, i) => c.muovi(e, [{opacity: 0, transform: "translate(120px,-150px) rotate(-60deg)"}, {opacity: 1, transform: "rotate(20deg)", offset: .4}, {transform: "rotate(-12deg)", offset: .62}, {transform: "rotate(5deg)", offset: .82}, {transform: "none"}], 1050, {ritardo: 320 + i * 180, curva: "ease-in-out"}))));
  qq(b, ".nxo-gan.no .nxo-pend").forEach(e => c.muovi(e, [0, -4, 4, -3, 3, 0].map(k => ({transform: `rotate(${k}deg)`})), 420, {volte: 2})); altri(c, b, l.length); nulla(c, x, b);
});
/* consegna promessa: i fogli del calendario a strappo volano via fino al giorno, l'auto si ferma lì sotto */
const blocco = d => `<small>${E(giorno(d, {month: "long"}))}</small><strong>${d.getDate()}</strong><span>${E(giorno(d, {weekday: "long"}))}</span>`;
R("imposta_consegna", async (c, x) => {
  const b = banco(c, "nxo-prom", `<div class="nxo-bloc"><i class="nxo-dorso"></i><div class="nxo-fo ult">${x.data ? blocco(x.data) : vuota(60) + vuota(40)}</div></div>${x.ora[0] ? `<strong class="nxo-grande"></strong>` : ""}<div class="nxo-pist">${svg(248, 92, AUTO())}<i></i></div>`), bl = q(b, ".nxo-bloc"), car = q(b, ".nxo-pist svg");
  await x.p(c.entra(bl, 480, {da: "translateY(-80px)"})); if (!x.ok) return resiste(c, bl);
  if (x.data) for (let k = 4; k > 0; k--) { const f = c.el(`<div class="nxo-fo via"></div>`, bl); f.style.zIndex = 5 + k; c.muovi(f, [{opacity: 1, transform: "none"}, {opacity: 1, transform: "rotateX(-40deg) translateY(-20px)", offset: .3}, {opacity: 0, transform: `translate(${k % 2 ? 190 : -190}px,-210px) rotate(${k % 2 ? 50 : -50}deg)`}], 620, {ritardo: (4 - k) * 190, resta: true}).then(() => f.remove()); }
  await x.w(x.data ? 1100 : 200); c.spinta(.8); if (x.ora[0]) c.tabellone(q(b, ".nxo-grande"), x.ora[0]); await x.p(c.muovi(car, [{transform: "translateX(-150%)", opacity: 0}, {opacity: 1, offset: .2}, {transform: "translateX(5%) skewX(-3deg)", offset: .8}, {transform: "none"}], 1000)); await bollo(c, x, bl, "Promessa");
});

/* ========== MAGAZZINO ========== */
const FURGONE = `<g class="m nxo-cass"><path d="M8 20q0-10 10-10h134v98H8z" fill="#fff" stroke="#c9ced6" stroke-width="3"/><path d="M24 84h112" stroke="#e3e5ea" stroke-width="5" stroke-linecap="round"/></g><path d="M152 34h38q12 0 18 12l14 26 12 6q6 3 6 10v20h-88z" fill="#424245"/><path d="M166 44h22q8 0 12 8l9 20h-43z" fill="#eef3f8"/><path d="M232 90h8" stroke="#fff" stroke-width="5" stroke-linecap="round"/>${ruota(48, 110, 19)}${ruota(200, 110, 19)}`;
const terra = (w, y) => `<path d="M0 ${y}H${w}" stroke="#d2d5db" stroke-width="3" stroke-linecap="round"/>`;
/* scaffale: le scatole si posano al loro posto, poi passa il lettore */
R("magazzino", async (c, x) => {
  const v = x.righe ? x.righe.map(k => ({t: k.descrizione || k.codice || "Ricambio", s: k.descrizione ? k.codice : "", v: k.quantita != null ? String(k.quantita).replace(".", ",") + " pz" : "", z: Number(k.quantita) <= 0 && k.quantita != null})) : x.voci, l = v.slice(0, tel.matches ? 4 : 6);
  const b = banco(c, "nxo-scaff", `<div class="nxo-gri">${l.map(k => `<div class="nxo-ripi"><article class="${k.z ? "zero" : ""}"><i class="nxo-nas"></i><b>${E(k.t)}</b>${k.s ? `<small>${E(k.s)}</small>` : ""}${k.v ? `<strong>${E(k.v)}</strong>` : ""}</article></div>`).join("") || '<div class="nxo-ripi"></div><div class="nxo-ripi"></div>'}<i class="nxo-laser"></i></div>`); c.entra(q(b, ".nxo-gri"), 460, {da: "scale(.94)"});
  const h = q(b, ".nxo-gri").offsetHeight, z = q(b, ".nxo-laser"), a = qq(b, "article"); await x.p(Promise.all(a.map((e, i) => c.muovi(e, [{opacity: 0, transform: `translateX(${i % 2 ? 130 : -130}%)`}, {opacity: 1, transform: `translateX(${i % 2 ? -4 : 4}%)`, offset: .75}, {transform: "none"}], 560, {ritardo: 240 + i * 110}))));
  if (a.length) { a.forEach(e => { const k = q(e, "strong"); if (k) c.muovi(k, [{transform: "none"}, {transform: "scale(1.35)"}, {transform: "none"}], 420, {ritardo: (e.parentNode.offsetTop + e.offsetHeight / 2) / h * 900, curva: c.MOLLA}); }); await x.p(c.muovi(z, [{opacity: 1, transform: "none"}, {opacity: 1, transform: `translateY(${h}px)`}], 950, {curva: "linear"})); } altri(c, b, l.length); nulla(c, x, b);
});
/* carico: il muletto porta la cassa e la alza sul ripiano */
R("carica_ricambio", async (c, x) => {
  const b = banco(c, "", svg(600, 330, `${terra(600, 306)}<path d="M430 306V40M584 306V40" stroke="#8d95a3" stroke-width="9" stroke-linecap="round"/><path d="M424 146H590M424 240H590" stroke="#6e6e73" stroke-width="9" stroke-linecap="round"/>${g(442, 188, "", SCAT(60, 48))}${g(512, 188, "", SCAT(60, 48))}${g(0, 0, "nxo-mul", `<path d="M52 208h54l24 44h34v34H38v-44q0-34 14-34z" fill="#424245"/><path d="M62 212V146h76l22 104" fill="none" stroke="#1d1d1f" stroke-width="7" stroke-linejoin="round"/><path d="M184 288V70M196 288V70" stroke="#8d95a3" stroke-width="6"/>${ruota(66, 288, 19)}${ruota(154, 288, 19)}`)}${g(0, 0, "nxo-for", '<path d="M196 282h92" stroke="#1d1d1f" stroke-width="7" stroke-linecap="round"/>')}${g(466, 68, "nxo-car", SCAT(92, 74))}`) + `<div class="nxo-l">${x.cosa.slice(0, 2).map(v => riga(v)).join("")}</div>`);
  const m = q(b, ".nxo-mul"), f = q(b, ".nxo-for"), k = q(b, ".nxo-car"), rr = qq(b, ".nxo-r"); rr.forEach(r => c.muovi(r, [{opacity: 0}, {opacity: 0}], 2100));
  if (!x.ok) { f.style.transform = "none"; k.style.transform = "translate(-266px,136px)"; return resiste(c, m); }
  const M = [[-330, 0], [180, .4], [180, .72], [180, .82], [-60, 1]]; c.muovi(m, M.map(([a, o]) => ({transform: `translateX(${a}px)`, offset: o})), 2400, {curva: "linear"}); c.muovi(f, [[-330, 0, 0], [180, 0, .4], [180, -138, .72], [180, -132, .82], [-60, 0, 1]].map(([a, y, o]) => ({transform: `translate(${a}px,${y}px)`, offset: o})), 2400, {curva: "linear"});
  c.muovi(k, [{transform: "translate(-596px,138px)", offset: 0}, {transform: "translate(-86px,138px)", offset: .4}, {transform: "translate(-86px,-4px)", offset: .68}, {transform: "translate(0,-4px)", offset: .7}, {transform: "none", offset: .8}, {transform: "none"}], 2400, {curva: "linear"}); await x.w(1950); c.spinta(.8);
  rr.forEach((r, i) => c.entra(r, 440, {ritardo: i * 120})); await x.w(560); m.style.transform = "translateX(-60px)"; f.style.transform = "translateX(-60px)"; await bollo(c, x, b, /inventario|rettific/i.test(x.t) ? "Aggiornato" : "Caricato");
});
/* bozza d'ordine: la lista si srotola e i pezzi saltano nella cassa ancora aperta */
R("prepara_ordine", async (c, x) => {
  const l = x.cosa.slice(0, 4), n = Math.max(3, Math.min(5, l.length)), b = banco(c, "nxo-boz", `<article class="nxo-lista"><header><b>Ordine</b></header>${l.map(v => riga(v)).join("") || vuota(70) + vuota(52) + vuota(61)}</article><div class="nxo-cassa"><i class="nxo-lem s"></i><i class="nxo-lem d"></i><div class="nxo-mucchio">${[...Array(n)].map((_, i) => pezzo(i)).join("")}</div><u></u></div>`), li = q(b, ".nxo-lista"), rr = qq(li, ".nxo-r"), z = qq(b, ".nxo-pz"); if (!x.ok) z.forEach(e => e.remove());
  c.muovi(li, [{opacity: 0, transform: "perspective(900px) rotateX(-90deg)"}, {opacity: 1, transform: "perspective(900px) rotateX(12deg)", offset: .7}, {transform: "perspective(900px)"}], 640); await x.p(c.entra(q(b, ".nxo-cassa"), 520, {ritardo: 160, da: "translateY(90px)"})); if (!x.ok) return;
  await x.p(Promise.all(z.map((e, i) => { const r = rr[i % rr.length]; c.muovi(r, [{transform: "none"}, {transform: "translateX(10px)"}, {transform: "none"}], 320, {ritardo: i * 240}); return c.muovi(e, [{opacity: 0, transform: "translate(-20px,-210px) rotate(-200deg) scale(.4)"}, {opacity: 1, transform: "translate(-6px,-160px) rotate(-90deg) scale(1.25)", offset: .45}, {opacity: 1, transform: "translateY(0) scale(1.1,.86)", offset: .86}, {opacity: 1, transform: "none"}], 660, {ritardo: i * 240, curva: "ease-in"}); }))); c.spinta(.7); await bollo(c, x, li, "Bozza", "grigio");
});
/* ordine inviato: il foglio si piega in aeroplano e parte */
R("invia_ordine", async (c, x) => {
  const b = banco(c, "nxo-volo", `<article class="nxo-lista"><header><b>Ordine</b></header>${x.cosa.slice(0, 2).map(v => riga(v)).join("") || vuota(72) + vuota(55)}</article>${svg(600, 330, '<path class="scia" d="M40 300C190 306 250 210 200 160S90 150 130 90 330 60 560 34" fill="none" stroke="#c7c7cc" stroke-width="4" stroke-dasharray="3 14" stroke-linecap="round"/>')}`), f = q(b, ".nxo-lista"), s = q(b, "svg"); await x.p(c.entra(f, 520, {da: "translateY(120px) rotate(6deg)"})); if (!x.ok) { s.remove(); return resiste(c, f); }
  await x.w(420); const a = c.el('<svg class="nxo-aereo" viewBox="0 0 110 90" aria-hidden="true"><path d="M4 44L106 6 74 84 50 56z" fill="#0071e3"/><path d="M106 6L50 56l-6 28 14-20z" fill="#0058b0"/><path d="M4 44L106 6 42 52z" fill="#5fa8f0"/></svg>', b);
  c.muovi(a, [{opacity: 0}, {opacity: 0}], 420); c.muovi(f, [{transform: "none", clipPath: "polygon(0 0,50% 0,100% 0,100% 100%,0 100%)"}, {transform: "scale(.7)", clipPath: "polygon(0 34%,50% 0,100% 34%,100% 100%,0 100%)", offset: .5}, {transform: "scale(.16) rotate(20deg)", clipPath: "polygon(48% 0,50% 0,52% 0,100% 100%,0 100%)", opacity: 0}], 560, {curva: "ease-in"});
  await x.p(c.muovi(a, [{transform: "translate(0,0) scale(.6)", opacity: 0}, {transform: "translate(0,0) scale(1.1) rotate(-6deg)", opacity: 1}], 520, {ritardo: 330, curva: c.MOLLA})); c.spinta(1); c.muovi(s, [{clipPath: "inset(-20% 100% -20% 0)"}, {clipPath: "inset(-20% 0 -20% 0)"}], 1000, {ritardo: 160});
  const w = b.clientWidth, k = w / 600; await x.p(c.muovi(a, [[0, 0, 0], [-40 * k, 40, 14], [-190 * k, 10, 150], [-150 * k, -70, 30], [70 * k, -130, -6], [w * .9, -250, -10]].map(([X, Y, r], i) => ({transform: `translate(${X}px,${Y}px) rotate(${r}deg) scale(${1.1 - i * .12})`, opacity: i === 5 ? 0 : 1})), 1350, {curva: "cubic-bezier(.5,0,.7,.7)", resta: true})); a.remove();
  c.muovi(f, [{opacity: 0, transform: "scale(.9)"}, {opacity: 1, transform: "none"}], 420, {curva: c.MOLLA}); await x.w(260); await bollo(c, x, f, "Ordinato");
});
/* ordine arrivato: il furgone entra in retromarcia, si apre e scarica */
R("ordine_arrivato", async (c, x) => {
  const b = banco(c, "", svg(600, 300, `${terra(600, 272)}${g(300, 143, "nxo-fur", FURGONE)}<g class="nxo-ant">${g(302, 153, "nxo-anta", '<path d="M6 0h8v98H6z" fill="#8d95a3"/>')}</g>${[0, 1, 2].map(i => g([196, 116, 154][i], [218, 218, 164][i], "nxo-sc" + i, SCAT(72, 54))).join("")}`) + `<div class="nxo-l">${x.cosa.slice(0, 3).map(v => riga(v)).join("")}</div>`), f = q(b, ".nxo-fur"), an = q(b, ".nxo-anta"), sc = [0, 1, 2].map(i => q(b, ".nxo-sc" + i)), rr = qq(b, ".nxo-r"); [...(x.ok ? sc : []), ...rr].forEach(e => c.muovi(e, [{opacity: 0}, {opacity: 0}], 1300)); if (!x.ok) sc.forEach(e => e.remove());
  const k = [{transform: "translateX(340px)"}, {transform: "translateX(-8px)", offset: .85}, {transform: "none"}]; c.muovi(an, k, 1050); qq(f, ".nxo-ruota").forEach(r => c.muovi(r, [{transform: "rotate(900deg)"}, {transform: "none"}], 1050)); await x.p(c.muovi(f, k, 1050)); if (!x.ok) return;
  an.style.transform = "translateY(-100px) scaleY(.06)"; await x.p(c.muovi(an, [{transform: "none"}, {transform: "translateY(-46px) scaleY(.06)"}], 260)); an.style.opacity = 0;
  sc.forEach((e, i) => c.muovi(e, [{opacity: 0, transform: `translate(${[130, 210, 172][i]}px,-20px) scale(.7)`}, {opacity: 1, transform: `translate(${[60, 100, 80][i]}px,-70px) rotate(-14deg)`, offset: .45}, {opacity: 1, transform: "none", offset: .85}, {transform: "scale(1.08,.88)", offset: .92}, {transform: "none"}], 620, {ritardo: i * 260, curva: "ease-in"}).then(() => c.vivo() && c.spinta(.5)));
  rr.forEach((r, i) => c.entra(r, 440, {ritardo: 420 + i * 200, da: "translateX(-60px)"})); await x.w(1300); await bollo(c, x, b, "Arrivato");
});
/* ordini ai fornitori: scatole sul nastro, ognuna con la sua etichetta */
R("ordini", async (c, x) => {
  const l = x.voci.slice(0, tel.matches ? 3 : 4), b = banco(c, "nxo-nast", `${l.map(v => `<div class="nxo-tratto"><article><i class="nxo-nas"></i><b>${E(v.t)}</b>${v.v ? `<strong>${E(v.v)}</strong>` : ""}</article><div class="nxo-rulli">${"<i></i>".repeat(14)}</div></div>`).join("")}`);
  qq(b, ".nxo-rulli").forEach((r, i) => c.entra(r, 360, {ritardo: i * 70, da: "scaleX(.2)"})); qq(b, ".nxo-rulli i").forEach(r => c.muovi(r, [{transform: "none"}, {transform: "rotate(720deg)"}], 1900, {curva: "ease-out"}));
  await x.p(Promise.all(qq(b, "article").map((e, i) => c.muovi(e, [{opacity: 0, transform: `translateX(${i % 2 ? 150 : -150}%)`}, {opacity: 1, transform: "none"}], 1300, {ritardo: 180 + i * 200, curva: "cubic-bezier(.15,.6,.3,1)"}))));
});
/* ricambi arrivati: la scatola si apre e i pezzi salgono fuori, ognuno verso la sua riga */
R("ricambi_arrivati", async (c, x) => {
  const l = x.voci.slice(0, 4), b = banco(c, "nxo-apre", `<div class="nxo-l">${l.map((v, i) => `<div class="nxo-r con"><i class="nxo-cas">${pezzo(i)}</i><span>${E(v.t)}</span>${v.v ? `<b>${E(v.v)}</b>` : ""}</div>`).join("")}</div><div class="nxo-cassa"><i class="nxo-lem s"></i><i class="nxo-lem d"></i><u></u></div>`), k = q(b, ".nxo-cassa"), [s, d] = qq(k, ".nxo-lem"), rr = qq(b, ".nxo-r");
  rr.forEach(r => c.muovi(r, [{opacity: 0}, {opacity: 0}], 900)); await x.p(c.entra(k, 460, {da: "translateY(-220px)"})); c.spinta(.5); c.muovi(s, [{transform: "rotate(0deg)"}, {transform: "rotate(-118deg)"}], 420, {curva: c.MOLLA}); await x.p(c.muovi(d, [{transform: "rotate(0deg)"}, {transform: "rotate(118deg)"}], 420, {curva: c.MOLLA}));
  const y = k.offsetTop; await x.p(Promise.all(rr.map((r, i) => { const z = q(r, ".nxo-pz"), giu = y - r.offsetTop, me = b.clientWidth / 2 - 40; c.muovi(r, [{opacity: 0, transform: "scaleX(.6)"}, {opacity: 1, transform: "none"}], 360, {ritardo: 360 + i * 210}); return c.muovi(z, [{opacity: 0, transform: `translate(${me}px,${giu}px) scale(.3)`}, {opacity: 1, transform: `translate(${me}px,${giu - 110}px) rotate(120deg) scale(2)`, offset: .5}, {opacity: 1, transform: "rotate(360deg)"}], 860, {ritardo: i * 210}); })));
});
/* ricambi in arrivo: la strada verso l'officina, i pacchi in cammino */
R("ricambi_in_arrivo", async (c, x) => {
  const l = x.voci.slice(0, tel.matches ? 4 : 5), b = banco(c, "nxo-via", `${svg(600, 150, `<path class="tr" pathLength="1" d="M20 128C130 128 120 40 230 46s110 78 210 66 60-62 74-70" style="stroke:#c9ced6;stroke-width:16"/><path d="M20 128C130 128 120 40 230 46s110 78 210 66 60-62 74-70" fill="none" stroke="#fff" stroke-width="2.500" stroke-dasharray="12 12"/>${g(500, -6, "nxo-cas", '<path d="M4 26L42 4l38 22v34H4z" fill="#424245"/><path d="M20 34h44v26H20z" fill="#eef0f4"/><path d="M20 43h44M20 52h44" stroke="#c9ced6" stroke-width="3"/>')}<g class="nxo-corre"><g transform="translate(-34 -44) scale(.36)">${FURGONE}</g></g>`)}<div class="nxo-l">${l.map(v => { const s = /ritardo/i.test(v.t + v.v) ? "no" : /\boggi\b/i.test(v.t + v.v) ? "blu" : ""; return `<div class="nxo-r con"><i class="nxo-pto ${s}"></i><span>${E(v.t)}</span>${v.v ? `<b>${E(v.v)}</b>` : ""}</div>`; }).join("")}</div>`), t = q(b, ".tr"), f = q(b, ".nxo-corre");
  const p = o => { try { const z = t.getPointAtLength(t.getTotalLength() * o); return `translate(${z.x}px,${z.y}px)`; } catch (e) { return "none"; } }; f.style.transform = p(.7); c.muovi(t, [{strokeDashoffset: 1}, {strokeDashoffset: 0}], 700); c.entra(q(b, ".nxo-cas"), 420, {ritardo: 420, da: "scale(0)"});
  c.muovi(f, [...Array(15)].map((_, i) => ({transform: p(i / 14 * .7)})), 2100, {ritardo: 450, curva: "cubic-bezier(.4,0,.2,1)"}); await x.p(Promise.all(qq(b, ".nxo-r").map((r, i) => { c.muovi(q(r, ".nxo-pto"), [{transform: "scale(0)"}, {transform: "scale(1.8)"}, {transform: "none"}], 460, {ritardo: 700 + i * 200}); return c.entra(r, 440, {ritardo: 560 + i * 200, da: "translateX(-70px)"}); })));
});
/* data di arrivo: il tabellone delle partenze gira e si ferma sulla data */
R("data_arrivo_ricambi", async (c, x) => {
  const d = x.data ? giorno(x.data, {day: "2-digit", month: "2-digit"}).replace(/\D/, "/") : "", b = banco(c, "", `<div class="nxo-tabl"><header>${c.ic("magazzino")}<span>Arrivo previsto</span></header><div class="nxo-pal">${(d || "     ").split("").map(() => "<i></i>").join("")}</div><p></p></div>`), k = q(b, ".nxo-tabl"), pal = qq(k, ".nxo-pal i"); if (!x.ok) { await x.p(c.entra(k, 520)); return resiste(c, k); }
  await x.p(c.muovi(k, [{opacity: 0, transform: "perspective(1000px) rotateX(80deg)"}, {opacity: 1, transform: "perspective(1000px)"}], 620, {curva: c.MOLLA})); const muto = !c.vivo() || matchMedia("(prefers-reduced-motion: reduce)").matches;
  await x.p(Promise.all(pal.map(async (e, i) => { const v = d[i] || ""; if (muto) { e.textContent = v; return; } for (let n = 0; n < 6 + i * 3 && c.vivo(); n++) { e.textContent = /\d/.test(v) ? String((+v + 40 - (5 + i * 3 - n)) % 10) : v; c.muovi(e, [{transform: "perspective(300px) rotateX(-85deg)"}, {transform: "perspective(300px)"}], 80); await c.aspetta(74); } e.textContent = v; }))); c.spinta(.7);
  if (x.data) { q(k, "p").textContent = maiu(giorno(x.data, {weekday: "long", day: "numeric", month: "long"})); c.entra(q(k, "p"), 400); } else if (x.cosa[0]) await x.p(c.scrivi(q(k, "p"), x.cosa[0].t, 12)); await bollo(c, x, k, "Segnato");
});
/* arrivo parziale: sul bancale alcune scatole ci sono, le altre restano sagome */
R("arrivo_parziale", async (c, x) => {
  const n = x.su ? Math.max(1, Math.min(9, x.su[1])) : 0, a = x.su ? Math.round(x.su[0] / x.su[1] * n) : 0, b = banco(c, "nxo-banc", `<div class="nxo-pila">${[...Array(n || 6)].map((_, i) => `<div class="${i < a ? "si" : ""}"><i class="nxo-nas"></i></div>`).join("")}</div><div class="nxo-pallet"></div>${x.su ? '<strong class="nxo-grande"></strong>' : ""}<div class="nxo-l">${x.cosa.slice(0, 3).map(v => riga(v)).join("")}</div>`), s = qq(b, ".nxo-pila>div");
  c.entra(q(b, ".nxo-pallet"), 420); s.forEach((e, i) => c.muovi(e, [{opacity: 0}, {opacity: 1}], 300, {ritardo: i * 60})); await x.w(420); if (!x.ok) { q(b, ".nxo-l").remove(); return; }
  await x.p(Promise.all(s.filter(e => e.classList.contains("si")).map((e, i) => c.muovi(q(e, "i"), [{opacity: 0, transform: "translateY(-300px) rotate(-12deg)"}, {opacity: 1, transform: "none", offset: .8}, {transform: "scale(1.1,.84)", offset: .9}, {transform: "none"}], 560, {ritardo: i * 170, curva: "ease-in"})))); c.spinta(.7);
  if (x.su) await x.p(c.tabellone(q(b, ".nxo-grande"), x.su[0] + " su " + x.su[1])); await x.p(Promise.all(qq(b, ".nxo-r").map((r, i) => c.entra(r, 400, {ritardo: i * 110})))); await bollo(c, x, b, "Registrato");
});
/* movimenti: ciò che entra passa la porta verso destra, ciò che esce verso sinistra */
R("movimenti_magazzino", async (c, x) => {
  const l = x.voci.slice(0, x.max).map(v => ({...v, d: /\b(?:caric|rientr|arriv|entrat)/i.test(v.t) ? 1 : /\b(?:scaric|res[oi]|uscit|usat|prelev)/i.test(v.t) ? -1 : 0})), b = banco(c, "nxo-mov", `<div class="nxo-l">${l.map(v => `<div class="nxo-r con ${v.d > 0 ? "en" : v.d < 0 ? "us" : ""}"><i class="nxo-fr">${v.d ? c.ic("freccia") : ""}</i><span>${E(v.t)}</span>${v.v ? `<b>${E(v.v)}</b>` : ""}</div>`).join("")}</div><i class="nxo-soglia"></i>`);
  c.muovi(q(b, ".nxo-soglia"), [{transform: "scaleY(0)", opacity: 1}, {transform: "scaleY(1)", opacity: 1, offset: .2}, {opacity: 1, offset: .8}, {opacity: 0}], 2600);
  await x.p(Promise.all(qq(b, ".nxo-r").map((r, i) => { const s = l[i].d < 0 ? 1 : -1; c.muovi(q(r, ".nxo-fr"), [{transform: `translateX(${s * 30}px)`, opacity: 0}, {transform: `translateX(${-s * 6}px)`, opacity: 1}, {transform: "none"}], 460, {ritardo: 700 + i * 190}); return c.muovi(r, [{opacity: 0, transform: `translateX(${s * 115}%) skewX(${s * 9}deg)`}, {opacity: 1, transform: `translateX(${-s * 2}%)`, offset: .75}, {transform: "none"}], 760, {ritardo: 260 + i * 190}); })));
});

/* ========== CLIENTI, LISTINO, GIORNATA ========== */
/* scadenze: la clessidra si gira, la sabbia scende e i clienti compaiono */
R("scadenze_clienti", async (c, x) => {
  const l = x.voci.slice(0, tel.matches ? 4 : 5), b = banco(c, "nxo-cles", `${svg(160, 200, '<g class="m nxo-cl"><path d="M34 22h92c0 46-34 54-34 78s34 32 34 78H34c0-46 34-54 34-78S34 68 34 22z" fill="#fff" stroke="#c9ced6" stroke-width="5"/><path class="su" d="M46 48h68c-6 26-28 34-32 48h-4c-4-14-26-22-32-48z" fill="#ff9500"/><path class="giu" d="M42 172c2-22 24-30 38-30s36 8 38 30z" fill="#ff9500"/><path class="filo" d="M80 98v70" stroke="#ff9500" stroke-width="4"/><path d="M24 18h112M24 182h112" stroke="#424245" stroke-width="12" stroke-linecap="round"/></g>')}<div class="nxo-l">${l.map(v => riga(v)).join("")}</div>`);
  await x.p(c.muovi(q(b, ".nxo-cl"), [{opacity: 0, transform: "rotate(-180deg) scale(.7)"}, {opacity: 1, transform: "rotate(8deg)", offset: .8}, {transform: "none"}], 760)); c.spinta(.5); const ms = 900 + l.length * 230; c.muovi(q(b, ".su"), [{transform: "scaleY(1.2)"}, {transform: "none"}], ms, {curva: "linear"}); c.muovi(q(b, ".giu"), [{transform: "scaleY(0)"}, {transform: "none"}], ms, {curva: "linear"});
  await x.p(Promise.all(qq(b, ".nxo-r").map((r, i) => c.muovi(r, [{opacity: 0, transform: "translateY(-40px) rotate(-3deg)"}, {opacity: 1, transform: "none"}], 480, {ritardo: 160 + i * 230, curva: c.MOLLA}))));
});
/* listino: la lavagna si gira e i prezzi si scrivono uno a uno */
R("prezzi_officina", async (c, x) => {
  const l = x.voci.map(v => { const m = v.v ? null : /^(.*?)[\s:–-]+(\d[\d.]*(?:,\d+)?)$/.exec(v.t); return m && x.euro.length ? {t: m[1], v: m[2]} : v; }).slice(0, tel.matches ? 5 : 7), b = banco(c, "", `<div class="nxo-lav"><header>Listino officina</header>${l.map(v => `<div><span>${E(v.t)}</span>${v.v ? `<i></i><b data-v="${E(v.v)}">${E(v.v)}</b>` : ""}</div>`).join("") || '<div class="z"><i></i></div><div class="z"><i></i></div><div class="z"><i></i></div>'}</div>`), k = q(b, ".nxo-lav");
  await x.p(c.muovi(k, [{opacity: 0, transform: "perspective(1200px) rotateY(-150deg)"}, {opacity: 1, transform: "perspective(1200px) rotateY(16deg)", offset: .7}, {transform: "perspective(1200px)"}], 860)); c.spinta(.6);
  await x.p(Promise.all(qq(k, ":scope>div").map((r, i) => { const z = q(r, "b"), u = q(r, "i"); c.muovi(q(r, "span"), [{opacity: 0, clipPath: "inset(0 100% 0 0)"}, {opacity: 1, clipPath: "inset(0 0 0 0)"}], 380, {ritardo: i * 180}); if (u) c.muovi(u, [{transform: "scaleX(0)"}, {transform: "none"}], 300, {ritardo: 200 + i * 180}); return z ? c.muovi(z, [{opacity: 0, transform: "rotateX(-90deg) scale(1.4)"}, {opacity: 1, transform: "none"}], 420, {ritardo: 360 + i * 180, curva: c.MOLLA}) : c.aspetta(380 + i * 180); })));
});
/* riepilogo: il sole attraversa la giornata e le carte si aprono a ventaglio */
R("riepilogo", async (c, x) => {
  const l = x.voci.slice(0, tel.matches ? 4 : 6), b = banco(c, "nxo-riep", `${svg(600, 130, `<path class="tr" pathLength="1" d="M20 126Q300 -70 580 126" style="stroke:#d2d5db;stroke-width:4"/><g class="nxo-corre"><circle r="22" fill="#ff9500"/><circle r="32" fill="none" stroke="#ff9500" stroke-width="3" stroke-dasharray="4 12.700" stroke-linecap="round"/></g>`)}<div class="nxo-gri">${l.map(v => `<article>${v.v ? `<strong>${E(v.v)}</strong>` : ""}<b>${E(v.t)}</b></article>`).join("")}</div>`), s = q(b, ".nxo-corre"), a = qq(b, "article"), W = b.clientWidth, h = new Date(), o = Math.max(0, Math.min(1, (h.getHours() + h.getMinutes() / 60 - 7) / 13));
  const p = k => `translate(${20 + 560 * k}px,${126 * (1 - k) * (1 - k) - 140 * k * (1 - k) + 126 * k * k}px)`; s.style.transform = p(o); c.muovi(q(b, ".tr"), [{strokeDashoffset: 1}, {strokeDashoffset: 0}], 800); c.muovi(s, [...Array(13)].map((_, i) => ({transform: p(o * i / 12) + ` rotate(${i * 20 - 240}deg)`})), 1700, {ritardo: 200});
  await x.p(Promise.all(a.map((e, i) => { const dx = W / 2 - e.offsetLeft - e.offsetWidth / 2, dy = 190 - (e.offsetTop - q(b, ".nxo-gri").offsetTop); return c.muovi(e, [{opacity: 0, transform: `translate(${dx}px,${dy + 160}px)`}, {opacity: 1, transform: `translate(${dx * .8}px,${dy}px) rotate(${(i - (a.length - 1) / 2) * 13}deg)`, offset: .45}, {opacity: 1, transform: "none"}], 1150, {ritardo: 260 + i * 100, curva: "cubic-bezier(.3,.7,.3,1)"}); }))); c.spinta(.7);
});
/* cosa mi sono perso: l'orologio torna indietro e gli avvisi risalgono dal passato */
R("cosa_mi_sono_perso", async (c, x) => {
  const l = x.voci.slice(0, tel.matches ? 4 : 5), b = banco(c, "nxo-perso", `${quadrante()}<div class="nxo-l">${l.map(v => riga(v)).join("")}</div>`), h = new Date(), ah = (h.getHours() % 12) * 30 + h.getMinutes() / 2, am = h.getMinutes() * 6, a = q(b, ".nxo-lan.h"), z = q(b, ".nxo-lan.min"); a.style.transform = `rotate(${ah}deg)`; z.style.transform = `rotate(${am}deg)`; c.entra(q(b, "svg"), 420, {da: "scale(.5)"});
  const w = [0, -220, -220, 0]; c.muovi(a, w.map((k, i) => ({transform: `rotate(${ah + k}deg)`, offset: [0, .4, .5, 1][i]})), 2300, {ritardo: 200, curva: "ease-in-out"}); c.muovi(z, w.map((k, i) => ({transform: `rotate(${am + k * 9}deg)`, offset: [0, .4, .5, 1][i]})), 2300, {ritardo: 200, curva: "ease-in-out"});
  await x.p(Promise.all(qq(b, ".nxo-r").map((r, i) => c.muovi(r, [{opacity: 0, transform: "translateY(-150px) scale(.15) rotate(-50deg)"}, {opacity: 1, transform: "translateY(8px) scale(1.03)", offset: .75}, {transform: "none"}], 620, {ritardo: 1150 + i * 200}))));
});
/* cosa è arrivato: le buste cadono dalla fessura della posta */
R("cosa_e_arrivato", async (c, x) => {
  const l = x.voci.slice(0, tel.matches ? 4 : 5), b = banco(c, "nxo-posta", `<div class="nxo-fess"><i></i></div><div class="nxo-buste">${l.map(v => `<article><svg viewBox="0 0 48 34" aria-hidden="true"><rect x="1.500" y="1.500" width="45" height="31" rx="5"/><path d="M3 5l21 15L45 5"/></svg><b>${E(v.t)}</b>${v.v ? `<strong>${E(v.v)}</strong>` : ""}</article>`).join("")}</div>`), s = q(b, ".nxo-fess i"); await x.p(c.entra(q(b, ".nxo-fess"), 440, {da: "translateY(-50px)"}));
  await x.p(Promise.all(qq(b, "article").map((e, i) => { const n = l.length - 1 - i; c.muovi(s, [{transform: "none"}, {transform: "rotateX(-60deg)"}, {transform: "none"}], 280, {ritardo: n * 260}); return c.muovi(e, [{opacity: 0, transform: `translateY(${-e.offsetTop - 40}px) scale(.8,.2)`}, {opacity: 1, transform: `translateY(${-e.offsetTop * .7}px) rotate(${n % 2 ? 9 : -9}deg)`, offset: .3}, {opacity: 1, transform: `translateY(6px) rotate(${n % 2 ? -2 : 2}deg)`, offset: .82}, {transform: "none"}], 760, {ritardo: n * 260, curva: "ease-in-out"}); })));
});
/* messaggi in serie: i fumetti partono in fila; se è ferma restano in pausa */
R("serie_whatsapp", async (c, x) => {
  const ferma = /\b(?:fermat[aoi]|ferma|in pausa|sospes[aoi]|interrott[aoi]|bloccat[aoi])\b/i.test(x.t), nessuna = /\b(?:nessuna serie|non (?:c['’]è|ci sono|ho))/i.test(x.t), k = x.su ? x.su[0] / x.su[1] : 0;
  const b = banco(c, "nxo-serie", `<div class="nxo-tele largo"><i class="nxo-tacca"></i><div class="nxo-fum">${nessuna ? "" : [72, 58, 80, 64].map(w => `<p><i style="width:${w}%"></i></p>`).join("")}</div></div><div class="nxo-lato">${x.su ? `<strong class="nxo-grande"></strong><div class="nxo-prog"><i style="transform:scaleX(${k})"></i></div>` : ""}<div class="nxo-l">${x.voci.slice(0, 2).map(v => riga(v)).join("")}</div></div>`), f = qq(b, ".nxo-fum p");
  await x.p(c.entra(q(b, ".nxo-tele"), 520, {da: "translateY(140px) rotate(-5deg)"})); const mov = (e, i) => c.muovi(e, [{opacity: 0, transform: "translate(30px,120px) scale(.5)"}, {opacity: 1, transform: "none"}], 420, {ritardo: i * 240, curva: c.MOLLA}); const pr = f.map(mov);
  if (x.su) { c.muovi(q(b, ".nxo-prog i"), [{transform: "scaleX(0)"}, {transform: `scaleX(${k})`}], 1100); c.tabellone(q(b, ".nxo-grande"), x.su[0] + " di " + x.su[1]); } qq(b, ".nxo-r").forEach((r, i) => c.entra(r, 420, {ritardo: 500 + i * 160})); await x.p(Promise.all(pr));
  if (ferma && x.ok) { f.forEach(e => e.classList.add("fermo")); await x.p(c.muovi(c.el('<div class="nxo-pausa"><i></i><i></i></div>', q(b, ".nxo-tele")), [{opacity: 0, transform: "scale(2.4)"}, {opacity: 1, transform: "none"}], 420, {curva: c.MOLLA})); c.spinta(.9); }
});
/* appuntamento dal privato: la mappa, la strada fino a casa sua, il segnaposto */
R("appuntamento_privato", async (c, x) => {
  const b = banco(c, "nxo-mappa", `<div class="nxo-map">${svg(600, 330, `<rect width="600" height="330" fill="#eef0f3"/><path d="M-10 90H610M-10 238H610M120-10V340M330-10V340M500-10V340" stroke="#fff" stroke-width="20"/><path d="M-10 330L240-10" stroke="#fff" stroke-width="14"/><path d="M352 112h126v104H352z" fill="#dfe6df"/><path class="tr" pathLength="1" d="M60 238H330V90H452" style="stroke:#0071e3;stroke-width:9"/>${g(424, 46, "nxo-casa", '<path d="M0 24L28 2l28 22v30H0z" fill="#1d1d1f"/><path d="M22 34h12v20H22z" fill="#fff"/>')}${g(436, 4, "nxo-pin", '<path d="M16 50C2 32 0 26 0 17a16 16 0 0 1 32 0c0 9-2 15-16 33z" fill="#0071e3"/><circle cx="16" cy="17" r="6" fill="#fff"/>')}<g class="nxo-corre"><g transform="translate(-44 -34) scale(.36)">${AUTO("#424245")}</g></g>`)}</div><div class="nxo-l">${x.cosa.slice(0, 3).map(v => riga(v)).join("")}</div>`), t = q(b, ".tr"), a = q(b, ".nxo-corre"), pin = q(b, ".nxo-pin"); a.style.transform = "translate(60px,238px)";
  await x.p(c.muovi(q(b, ".nxo-map"), [{opacity: 0, transform: "perspective(1000px) rotateX(60deg) scale(.8)"}, {opacity: 1, transform: "perspective(1000px)"}], 620)); if (!x.ok) { t.remove(); pin.remove(); return; }
  c.muovi(pin, [{opacity: 0}, {opacity: 0}], 1500); c.muovi(t, [{strokeDashoffset: 1}, {strokeDashoffset: 0}], 1300, {curva: "linear"}); a.style.transform = "translate(420px,90px)"; await x.p(c.muovi(a, [[60, 238, 0], [330, 238, .5], [330, 90, .78], [420, 90, 1]].map(([X, Y, o]) => ({transform: `translate(${X}px,${Y}px)`, offset: o})), 1500, {curva: "linear"}));
  c.spinta(.8); c.muovi(pin, [{opacity: 0, transform: "translateY(-130px)"}, {opacity: 1, transform: "none", offset: .6}, {transform: "translateY(-14px)", offset: .8}, {transform: "none"}], 560, {curva: "ease-in"}); await x.p(Promise.all(qq(b, ".nxo-r").map((r, i) => c.entra(r, 420, {ritardo: i * 130})))); await bollo(c, x, q(b, ".nxo-map"), "Richiesto");
});
})();
