/* Ponte tra la pagina del gestionale Skovo e l'estensione (content script, solo sui domini di Skovo).
   La pagina scrive con window.postMessage({skovo: "skovo-gestionale", tipo: ...}, stessa origine); il ponte inoltra
   al service worker e risponde con {skovo: "skovo-estensione", ...}. Si accettano solo messaggi della stessa finestra
   e della stessa origine: un iframe o un altro sito non possono chiedere compilazioni. */
"use strict";
(function () {
  const DA_PAGINA = "skovo-gestionale", A_PAGINA = "skovo-estensione";
  const manda = msg => window.postMessage({skovo: A_PAGINA, ...msg}, location.origin);
  const chiedi = msg => new Promise(ok => {
    try { chrome.runtime.sendMessage({...msg, da: "ponte"}, r => ok(chrome.runtime.lastError ? {ok: false, errore: "Estensione non raggiungibile: ricarica la pagina"} : r)); }
    catch (e) { ok({ok: false, errore: "Estensione aggiornata: ricarica la pagina"}); }
  });
  /* "ciao" della pagina: può portare la chiave per la coda "togli" e gli annunci pubblicati (vedi background.js) */
  async function pronta(m) {
    const r = await chiedi(m && m.chiave ? {tipo: "ciao", chiave: m.chiave, annunci: m.annunci} : {tipo: "ciao"});
    if (r && r.ok) manda({tipo: "pronta", versione: r.versione, portali: r.portali, accessi: r.accessi});
  }
  window.addEventListener("message", async e => {
    if (e.source !== window || e.origin !== location.origin || !e.data || e.data.skovo !== DA_PAGINA) return;
    const m = e.data;
    if (m.tipo === "ciao") return pronta(m);
    if (m.tipo === "browser_via" || m.tipo === "browser_stop") {     // 1.2.0: Studio -> Jarvis nel browser (compito nuovo / STOP)
      const r = await chiedi({tipo: m.tipo});
      return manda({tipo: "browser", richiesta: String(m.richiesta || ""), ok: !!(r && r.ok), errore: r && r.errore, preso: !!(r && r.preso)});
    }
    if (m.tipo === "compila" || m.tipo === "togli") {
      const r = await chiedi(m.tipo === "compila" ? {tipo: "compila", portali: m.portali, scheda: m.scheda} : {tipo: "togli", annunci: m.annunci});
      manda({tipo: "esito", richiesta: String(m.richiesta || ""), ok: !!(r && r.ok), errore: r && r.errore, portali: r && r.portali});
    }
  });
  // la pagina può essere già pronta prima del ponte (o dopo): si annuncia in tutti e due i momenti
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => pronta()); else pronta();
  // aggiorna lo stato dei portali (entrato sì/no) quando il commerciante torna sulla scheda del gestionale
  document.addEventListener("visibilitychange", () => { if (!document.hidden) pronta(); });
})();
