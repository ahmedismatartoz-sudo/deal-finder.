/* Simulatore di Jarvis: la schermata Oggi da cui si parte nei video. È la pagina vera del gestionale dentro un riquadro (jarvis2_simulatore.oggi),
   ma questo file, che parte prima di tutti, le toglie il mondo: le risposte sono quelle finte di jarvis2_sim_dati.js, la memoria del browser è una
   copia vuota, microfono e notifiche sono spenti. Dal server vero arriva solo il nome di chi è entrato, per il saluto. */
(() => {
"use strict";
let gettone = null; try { gettone = JSON.parse(localStorage.getItem("scovo.token")); } catch (e) {}
const vera = window.fetch.bind(window), giorno = new Date().toLocaleDateString("sv-SE");
const memoria = inizio => { const m = new Map(Object.entries(inizio).map(([k, v]) => ["scovo." + k, JSON.stringify(v)])); return {getItem: k => m.has(String(k)) ? m.get(String(k)) : null, setItem: (k, v) => { m.set(String(k), String(v)); }, removeItem: k => { m.delete(String(k)); }, clear: () => m.clear(), key: i => [...m.keys()][i] ?? null, get length() { return m.size; }}; };
Object.defineProperty(window, "localStorage", {configurable: true, value: memoria({token: "simulatore", "studio.ascolto": "tocco", "studio.benvenuto": 1, "studio.jarvis.chiuso": true, "studio.briefing": giorno, "studio.giornata": giorno})});
Object.defineProperty(window, "sessionStorage", {configurable: true, value: memoria({})});
let chi = null; const nome = () => chi = chi || vera("/api/studio/info", {headers: gettone ? {Authorization: "Bearer " + gettone} : {}}).then(r => r.ok ? r.json() : null).then(x => x && typeof x.nome === "string" ? x.nome : "").catch(() => "");
window.fetch = async (dove, o = {}) => {
  const u = new URL(typeof dove === "string" ? dove : dove.url || String(dove), location.href); if (u.origin !== location.origin) return new Response(null, {status: 204}); if (!u.pathname.startsWith("/api/")) return vera(dove, o);
  let x = null; try { x = window.DatiDemo((o.method || "GET").toUpperCase(), u.pathname, u.searchParams, typeof o.body === "string" ? o.body : ""); } catch (e) {} if (/\/studio\/info$/.test(u.pathname) && x) x = {...x, nome: await nome()};
  return new Response(JSON.stringify(x == null ? {error: "non disponibile"} : x), {status: x == null ? 404 : 200, headers: {"Content-Type": "application/json"}});
};
/* si usa come il gestionale vero: sezioni, menu, schede. Solo la faccia (e «Chiedi a Jarvis») chiama chi sta fuori, e nessun collegamento porta via */
const fuori = () => { try { return window.parent !== window && window.parent.Simu && window.parent.Simu.inizio; } catch (e) { return null; } }, VOLTI = ".nxj-volto, .nxj-campo, #st-fab, #st-orb, #nx-jarvis";
const suVolto = e => e.target && e.target.closest && e.target.closest(VOLTI);
for (const t of ["pointerdown", "pointerup", "mousedown", "mouseup", "touchstart", "touchend"]) window.addEventListener(t, e => { if (suVolto(e)) e.stopImmediatePropagation(); }, {capture: true, passive: true});
window.addEventListener("click", e => { if (suVolto(e)) { e.preventDefault(); e.stopImmediatePropagation(); const f = fuori(); if (f) f.tocca(); return; } const a = e.target.closest && e.target.closest("a[href]"); if (a && !/^#/.test(a.getAttribute("href"))) e.preventDefault(); }, true);
window.addEventListener("focusin", e => { if (suVolto(e) && /^INPUT$/.test(e.target.tagName)) e.target.blur(); }, true);
window.addEventListener("keydown", e => { const f = fuori(); if (f && f.tasto(e.key)) { e.preventDefault(); e.stopImmediatePropagation(); } }, true); window.open = () => null;
XMLHttpRequest.prototype.send = function () {}; navigator.sendBeacon = () => true;
const mai = () => new Promise(() => {}); try { if (navigator.serviceWorker) navigator.serviceWorker.register = mai; } catch (e) {} try { if (navigator.mediaDevices) navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException("simulatore", "NotAllowedError")); } catch (e) {}
})();
