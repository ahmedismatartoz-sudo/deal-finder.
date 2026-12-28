/* studio_telefono.js · mentre scorri, sul telefono si disegna solo la pagina: la sfera di Jarvis aspetta e riparte appena ti fermi.
   Il suo disegno (WebGL ricopiato su una tela) toglieva a iPhone il tempo per le foto e la barra in basso. 28/12 */
(() => {
"use strict";
const tel = matchMedia("(max-width: 979px)"); let t = 0;
addEventListener("scroll", () => {
  if (!tel.matches || !window.StudioSfera || !window.StudioSfera.pausa) return;
  window.StudioSfera.pausa(true); clearTimeout(t); t = setTimeout(() => window.StudioSfera.pausa(false), 180);
}, {passive: true});
})();
