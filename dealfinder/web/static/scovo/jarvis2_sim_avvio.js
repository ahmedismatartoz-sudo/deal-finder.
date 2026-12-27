/* Simulatore di Jarvis per i video (docs/jarvis2.md, in fondo). La pagina è quella vera: jarvis2.html, jarvis2.css, jarvis2.js e la sfera.
   Questo file parte PRIMA di jarvis2.js: accende window.J2SIM, che gli vieta ogni richiesta al server, e mette la schermata dentro una «scena» di
   misura fissa (telefono, 16:9, quadrato), così il video viene uguale su qualunque computer. */
(() => {
"use strict";
const foto = new Map();      /* id -> indirizzo da mostrare: li riempie il motore, solo immagini caricate a mano o disegnate */
window.J2SIM = {foto: id => foto.get(String(id)) || "", immagini: foto, solo: document.documentElement.dataset.simSolo === "si", sfera: {punti: 720}};
window.Simu = {};
const scena = document.createElement("div"), j2 = document.getElementById("j2"); scena.id = "sim-scena"; scena.className = "sim-scena"; j2.before(scena); scena.append(j2);
document.body.classList.add("sim", "sim-chiuso");
})();
