/* Ritmi e conti dell'aggiornamento dei prezzi (12/12), senza DOM: lo usano il service worker (importScripts), la
   pagina dei portali (lib/prezzo.js) e le prove in Node.
   - si lavora solo dalle 8 alle 22, ora di Roma (anche se il computer ha un altro fuso);
   - un annuncio alla volta, con una pausa "umana" tra uno e l'altro (45-120 secondi) e pause brevi nella pagina;
   - tetto al giorno per portale (SKOVO.portali[p].prezzo.tetto), contato qui E sul server;
   - lettura dei prezzi scritti come li scrivono i portali ("€ 12.500", "12.500,00 €", "12 500 EUR", "12,500"). */
"use strict";
var SkovoRitmo = (function () {
  const ORA_INIZIO = 8, ORA_FINE = 22;
  const PAUSA_MIN_MS = 45000, PAUSA_MAX_MS = 120000;

  function parti(d) {
    const f = new Intl.DateTimeFormat("en-GB", {timeZone: "Europe/Rome", year: "numeric", month: "2-digit", day: "2-digit",
                                                hour: "2-digit", hourCycle: "h23"});
    const o = {};
    for (const p of f.formatToParts(d || new Date())) o[p.type] = p.value;
    return {giorno: `${o.year}-${o.month}-${o.day}`, ora: Number(o.hour) % 24};
  }
  const oraAmmessa = d => { const h = parti(d).ora; return h >= ORA_INIZIO && h < ORA_FINE; };
  const giorno = d => parti(d).giorno;

  /* conteggi: {giorno: "2026-12-12", n: {subito: 3, ...}} (in chrome.storage.local) */
  function fattiOggi(conteggi, portale, d) {
    return conteggi && conteggi.giorno === giorno(d) && conteggi.n ? Number(conteggi.n[portale]) || 0 : 0;
  }
  function tettoRaggiunto(conteggi, portale, d, tetto) {
    return fattiOggi(conteggi, portale, d) >= (Number(tetto) > 0 ? Number(tetto) : 0);
  }
  function conta(conteggi, portale, d) {
    const g = giorno(d);
    const base = conteggi && conteggi.giorno === g ? {giorno: g, n: {...conteggi.n}} : {giorno: g, n: {}};
    base.n[portale] = (Number(base.n[portale]) || 0) + 1;
    return base;
  }
  const caso = r => { const x = typeof r === "function" ? r() : Math.random(); return Math.min(1, Math.max(0, Number(x) || 0)); };
  const pausaUmana = r => Math.round(PAUSA_MIN_MS + caso(r) * (PAUSA_MAX_MS - PAUSA_MIN_MS));
  const pausaBreve = r => Math.round(500 + caso(r) * 1100);

  /* indirizzo della pagina di modifica dall'indirizzo dell'annuncio (solo dove la forma è nota: [regex, sostituzione]) */
  function urlModifica(conf, url) {
    for (const [re, sost] of (conf && conf.modifica) || []) {
      try { if (re.test(url)) return url.replace(re, sost); } catch (e) {}
    }
    return null;
  }

  /* un prezzo scritto in un testo: il primo numero (con separatori delle migliaia, senza decimali) */
  function numeroDa(testo) {
    if (testo === null || testo === undefined) return null;
    if (typeof testo === "number") return Number.isFinite(testo) ? Math.round(testo) : null;
    const m = String(testo).match(/\d[\d.,'’\s\u00a0\u202f]*/);
    if (!m) return null;
    let t = m[0].replace(/[.,'’\s\u00a0\u202f]+$/, "");
    t = t.replace(/[,.]\d{1,2}$/, "");                       // decimali: "12.500,00" "12500.5"
    t = t.replace(/[^\d]/g, "");
    if (!t || t.length > 9) return null;
    return Number(t);
  }
  /* tutti i prezzi in euro di un testo ("Prezzo precedente 14.000 € ora 12.500 €" -> [14000, 12500]) */
  function prezziIn(testo) {
    const out = [];
    const re = /(?:€|\beur\b|\beuro\b)\s*(\d[\d.,'’\s\u00a0\u202f]*\d|\d)|(\d[\d.,'’\s\u00a0\u202f]*\d|\d)\s*(?:,-\s*)?(?:€|\beur\b|\beuro\b)/gi;
    let m;
    const s = String(testo || "");
    while ((m = re.exec(s))) {
      const n = numeroDa(m[1] || m[2]);
      if (n !== null && n >= 100) out.push(n);
    }
    return out;
  }

  return {ORA_INIZIO, ORA_FINE, PAUSA_MIN_MS, PAUSA_MAX_MS, oraAmmessa, giorno, fattiOggi, tettoRaggiunto, conta,
          pausaUmana, pausaBreve, urlModifica, numeroDa, prezziIn};
})();
if (typeof self !== "undefined") self.SkovoRitmo = SkovoRitmo;
if (typeof module !== "undefined" && module.exports) module.exports = SkovoRitmo;
