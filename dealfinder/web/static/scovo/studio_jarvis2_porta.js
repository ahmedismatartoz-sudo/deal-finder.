/* 26/12: nel gestionale la faccia di Jarvis e «Chiedi a Jarvis» aprono il Jarvis nuovo (/studio/jarvis).
   Solo a chi ha il permesso della voce dal vivo e finché il server dice jarvis2: true (JARVIS2_PORTA=no torna a quello di prima). */
(() => {
"use strict";
const VOLTI = "#st-fab, #st-orb, #nx-jarvis, .nxj-volto", CAMPO = ".nxj-campo", RICORDO = "studio.jarvis2";
let aperta = false; try { aperta = localStorage.getItem(RICORDO) === "si"; } catch (e) {}
let token = null; try { token = JSON.parse(localStorage.getItem("scovo.token")); } catch (e) {}
fetch("/api/studio/voce-live/stato", {headers: token ? {Authorization: "Bearer " + token} : {}}).then(r => r.ok ? r.json() : null).then(d => {
  if (!d) return; aperta = d.permesso === true && d.jarvis2 === true;
  try { aperta ? localStorage.setItem(RICORDO, "si") : localStorage.removeItem(RICORDO); } catch (e) {}
}).catch(() => {});
/* prima degli altri (capture): il Jarvis di prima non deve partire né accendere il microfono */
const quale = e => { const t = e.target; if (!aperta || !t || !t.closest) return ""; return t.closest(VOLTI) ? "voce" : t.closest(CAMPO) ? "scrivi" : ""; };
const ferma = e => { const q = quale(e); if (!q) return; e.stopImmediatePropagation(); if (q === "voce" && e.cancelable && e.type !== "touchstart") e.preventDefault(); };
for (const t of ["pointerdown", "pointerup", "mousedown", "mouseup", "touchstart", "touchend"]) window.addEventListener(t, t.startsWith("touch") ? e => { if (quale(e)) e.stopImmediatePropagation(); } : ferma, {capture: true, passive: t.startsWith("touch")});
window.addEventListener("click", e => { const q = quale(e); if (!q) return; e.preventDefault(); e.stopImmediatePropagation(); location.assign("/studio/jarvis" + (q === "scrivi" ? "#scrivi" : "")); }, true);
})();
