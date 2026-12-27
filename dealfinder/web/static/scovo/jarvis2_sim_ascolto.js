/* Simulatore di Jarvis: capire quale battuta è stata detta. Nessun modello: si confrontano le parole con quelle scritte nel copione.
   Tollera accenti, maiuscole, numeri scritti o detti («quindicimila» = 15.000 = 15 mila), parole mancanti o in più, ordine diverso, «cercami» per «cerca». */
(() => {
"use strict";
const nudo = t => String(t == null ? "" : t).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
/* tutti i numeri a parole da 0 a 999, anche quelli attaccati */
const N = new Map(); {
  const u = "zero uno due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici quindici sedici diciassette diciotto diciannove".split(" "), d = ["", "", "venti", "trenta", "quaranta", "cinquanta", "sessanta", "settanta", "ottanta", "novanta"], cento = [];
  for (let n = 0; n < 100; n++) { const v = n < 20 ? [u[n]] : n % 10 ? [(n % 10 === 1 || n % 10 === 8 ? d[n / 10 | 0].slice(0, -1) : d[n / 10 | 0]) + u[n % 10]] : [d[n / 10]]; if (n > 20 && n % 10 === 1) v.push(v[0].slice(0, -1)); cento.push(v); for (const x of v) N.set(x, n); }
  for (let c = 1; c < 10; c++) { const p = (c > 1 ? u[c] : "") + "cento"; N.set(p, c * 100); for (let n = 1; n < 100; n++) for (const x of cento[n]) { N.set(p + x, c * 100 + n); if (/^o/.test(x)) N.set(p.slice(0, -1) + x, c * 100 + n); } }
}
function numero(p) {      /* una parola -> il numero, o null */
  if (/^\d+$/.test(p)) return Number(p); if (N.has(p)) return N.get(p); let m = /^(\d+)(?:k|mila)$/.exec(p); if (m) return m[1] * 1000;
  if (p.startsWith("mille")) { const r = p.slice(5); return !r ? 1000 : N.has(r) ? 1000 + N.get(r) : null; }
  m = /^(.+?)mila(.*)$/.exec(p); return m && N.has(m[1]) && (!m[2] || N.has(m[2])) ? N.get(m[1]) * 1000 + (m[2] ? N.get(m[2]) : 0) : null;
}
const VUOTE = new Set("il lo la i gli le l un uno una di a da in con su per tra fra e ed o che mi ti ci si ne del dello della dei degli delle al allo alla ai agli alle nel nella nei sul sulla dal dalla dall dell all d c s un po jarvis hey ehi ok okay senti allora dai poi per favore grazie ecco beh ehm eh".split(" "));
/* la frase -> parole confrontabili: {p: parola o numero, w: quanto conta} */
function parole(t) {
  const v = nudo(t).replace(/(\d)[.\u00a0 ](?=\d{3}(?!\d))/g, "$1").replace(/€/g, " euro ").replace(/(\d)([a-z])/g, (m, a, b) => b === "k" ? m : a + " " + b).split(/[^a-z0-9]+/).filter(Boolean), out = []; let dopo = false;
  for (const x of v) { if (x === "mila" && out.length && out[out.length - 1].n != null) { const u = out[out.length - 1]; u.n *= 1000; u.p = String(u.n); u.w = 1.4; dopo = true; continue; }
    const n = VUOTE.has(x) ? null : numero(x), u = out[out.length - 1]; if (n != null && u && u.n >= 1000 && u.n % 1000 === 0 && n > 0 && n < 1000 && (dopo || u.n >= 1000)) { u.n += n; u.p = String(u.n); continue; }
    out.push(n != null ? {p: String(n), n, w: n > 12 ? 1.4 : .8} : {p: x, w: VUOTE.has(x) ? .15 : 1}); dopo = false; }
  return out;
}
function distanza(a, b) { if (Math.abs(a.length - b.length) > 2) return 9; let r = Array.from({length: b.length + 1}, (_, i) => i); for (let i = 1; i <= a.length; i++) { const q = [i]; for (let k = 1; k <= b.length; k++) q[k] = Math.min(r[k] + 1, q[k - 1] + 1, r[k - 1] + (a[i - 1] === b[k - 1] ? 0 : 1)); r = q; } return r[b.length]; }
function uguali(a, b) {
  if (a.p === b.p) return 1; if (a.n != null || b.n != null) return 0; const x = a.p, y = b.p, corta = Math.min(x.length, y.length), lunga = Math.max(x.length, y.length); if (corta < 4) return 0;
  const d = distanza(x, y); if (d <= (corta >= 8 ? 2 : 1)) return .92; let k = 0; while (k < corta && x[k] === y[k]) k++; return k >= 4 && k / lunga >= .55 ? .85 : 0;
}
/* da 0 a 1: quanto la frase detta somiglia a quella scritta. Pesa soprattutto che ci siano le parole scritte; quelle in più contano poco */
function somiglia(detta, scritta) {
  const a = parole(detta), b = parole(scritta); if (!a.length || !b.length) return 0; const libere = a.slice(); let presi = 0, tot = 0, usati = 0; const totA = a.reduce((s, x) => s + x.w, 0);
  for (const x of b.slice().sort((p, q) => q.w - p.w)) { tot += x.w; let m = 0, dove = -1; libere.forEach((y, i) => { const q = uguali(x, y); if (q > m) { m = q; dove = i; } }); if (dove >= 0) { presi += x.w * m; usati += libere[dove].w; libere.splice(dove, 1); } }
  let r = .78 * presi / tot + .22 * Math.min(1, usati / totA); const grossi = v => v.filter(x => x.n > 12).map(x => x.p), na = grossi(a), nb = grossi(b); if (na.length && nb.length && !nb.some(x => na.includes(x))) r *= .8; return r;
}
const SOGLIE = {poca: .78, media: .6, tanta: .45};
/* la battuta giusta fra tutte, o null. detti = le trascrizioni possibili; prossima = a parità vince quella che viene dopo nel copione */
function trova(detti, battute, {tolleranza = "media", prossima = 0, ordine = false} = {}) {
  let meglio = null; battute.forEach((b, i) => { if (ordine && i !== prossima) return; for (const f of b.frasi || []) for (const d of detti) { let v = somiglia(d, f); if (v && i === prossima) v += .04; if (!meglio || v > meglio.v) meglio = {i, v, frase: f}; } });
  return meglio && meglio.v >= SOGLIE[tolleranza || "media"] ? meglio : null;
}
window.Simu.ascolto = {parole, somiglia, trova, numero};
})();
