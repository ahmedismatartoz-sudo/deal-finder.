/* Pagina iniziale della finestra di Jarvis: spiega cosa succede e ha il tasto STOP. */
"use strict";
document.getElementById("ferma").addEventListener("click", async () => {
  try { await chrome.runtime.sendMessage({tipo: "jarvis_stop", da: "popup"}); } catch (e) {}
  document.getElementById("ok").textContent = "Fermato.";
});
