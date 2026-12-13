/* Ponte tra la pagina del gestionale Skovo e l'estensione (content script, solo sui domini di Skovo).
   La pagina scrive con window.postMessage({skovo: "skovo-gestionale", tipo: ...}, stessa origine); il ponte inoltra
   al service worker e risponde con {skovo: "skovo-estensione", ...}. Si accettano solo messaggi della stessa finestra
   e della stessa origine: un iframe o un altro sito non possono chiedere compilazioni.

   1.4.0 «zero passi»: il ponte si collega DA SOLO all'account del salone. Se in questo Chrome si è già entrati in Skovo
   (il sito tiene l'accesso nella memoria della pagina, localStorage "scovo.token"), il ponte chiede al sito stesso, con
   una richiesta alla stessa origine, la chiave dell'estensione (GET /api/studio/browser/collega) e la passa al service
   worker. L'accesso del salone NON esce dalla pagina e non va nell'estensione: all'estensione arriva solo la chiave, che
   serve unicamente a leggere le code del salone (prezzi, togli, compiti di Jarvis). Se non si è ancora entrati, il ponte
   riguarda ogni 3 secondi (per 30 minuti): appena il salone fa l'accesso, si collega. */
"use strict";
(function () {
  if (window.__skovoPonte) return;                  // 1.4.0: iniettato anche nelle schede già aperte (background.js)
  window.__skovoPonte = true;
  const DA_PAGINA = "skovo-gestionale", A_PAGINA = "skovo-estensione";
  const manda = msg => window.postMessage({skovo: A_PAGINA, ...msg}, location.origin);
  const chiedi = msg => new Promise(ok => {
    try { chrome.runtime.sendMessage({...msg, da: "ponte"}, r => ok(chrome.runtime.lastError ? {ok: false, errore: "Estensione non raggiungibile: ricarica la pagina"} : r)); }
    catch (e) { ok({ok: false, errore: "Estensione aggiornata: ricarica la pagina"}); }
  });
  const pronto = r => manda({tipo: "pronta", versione: r.versione, portali: r.portali, accessi: r.accessi,
                             collegata: !!r.collegata, salone: r.salone || "", permessi: r.permessi !== false, jarvis: r.jarvis !== false});
  /* "ciao" della pagina: può portare la chiave per la coda "togli" e gli annunci pubblicati (vedi background.js) */
  async function pronta(m) {
    const r = await chiedi(m && m.chiave ? {tipo: "ciao", chiave: m.chiave, annunci: m.annunci} : {tipo: "ciao"});
    if (r && r.ok) pronto(r);
  }

  /* ---------- 1.4.0: collegamento automatico ---------- */
  const A = {collegata: false, quando: 0, giri: 0, inCorso: false};
  function accesso() {
    try { const v = localStorage.getItem("scovo.token"); const t = v ? JSON.parse(v) : null; return typeof t === "string" && t.length > 10 ? t : null; }
    catch (e) { return null; }
  }
  async function collegaDaSola() {
    if (A.inCorso || (A.collegata && Date.now() - A.quando < 10 * 60e3)) return;
    const t = accesso();
    if (!t) return;
    A.inCorso = true;
    try {
      const res = await fetch(location.origin + "/api/studio/browser/collega", {headers: {Authorization: "Bearer " + t}, credentials: "omit", cache: "no-store"});
      if (!res.ok) return;
      const d = await res.json();
      if (!d || typeof d.chiave !== "string") return;
      const r = await chiedi({tipo: "ciao", chiave: d.chiave, salone: String(d.salone || "").slice(0, 80)});
      if (r && r.ok) { A.collegata = true; A.quando = Date.now(); pronto(r); }
    } catch (e) { /* sito irraggiungibile: si riprova al prossimo giro */ }
    finally { A.inCorso = false; }
  }
  const giro = setInterval(() => {
    if (A.collegata || ++A.giri > 600) return clearInterval(giro);
    collegaDaSola();
  }, 3000);

  window.addEventListener("message", async e => {
    if (e.source !== window || e.origin !== location.origin || !e.data || e.data.skovo !== DA_PAGINA) return;
    const m = e.data;
    if (m.tipo === "ciao") return pronta(m);
    if (m.tipo === "browser_via" || m.tipo === "browser_stop") {     // 1.2.0: Studio -> Jarvis nel browser (compito nuovo / STOP)
      const r = await chiedi({tipo: m.tipo});
      return manda({tipo: "browser", richiesta: String(m.richiesta || ""), ok: !!(r && r.ok), errore: r && r.errore, preso: !!(r && r.preso),
                    permesso: !(r && r.permesso === false)});
    }
    if (m.tipo === "apri_consenti") { await chiedi({tipo: "apri_consenti"}); return; }   // 1.4.0: un tasto in Studio
    if (m.tipo === "compila" || m.tipo === "togli") {
      const r = await chiedi(m.tipo === "compila" ? {tipo: "compila", portali: m.portali, scheda: m.scheda} : {tipo: "togli", annunci: m.annunci});
      manda({tipo: "esito", richiesta: String(m.richiesta || ""), ok: !!(r && r.ok), errore: r && r.errore, portali: r && r.portali});
    }
  });
  // la pagina può essere già pronta prima del ponte (o dopo): si annuncia in tutti e due i momenti
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => { pronta(); collegaDaSola(); });
  else { pronta(); collegaDaSola(); }
  // aggiorna lo stato dei portali (entrato sì/no) quando il commerciante torna sulla scheda del gestionale
  document.addEventListener("visibilitychange", () => { if (!document.hidden) { pronta(); collegaDaSola(); } });
})();
