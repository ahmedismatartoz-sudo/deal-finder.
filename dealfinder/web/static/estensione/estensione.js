/* Pagina /estensione (area "semplice", 13/12): si accorge da sola se l'estensione Skovo è installata in QUESTO browser.
   Il ponte dell'estensione (ponte.js, solo sui domini di Skovo) risponde a {skovo: "skovo-gestionale", tipo: "ciao"}
   con {skovo: "skovo-estensione", tipo: "pronta", versione}. Poi chiede "browser_via": se Jarvis nel browser è spento
   l'estensione risponde con un errore e la pagina mostra i 2 passi per accenderlo. Nessun dato esce dalla pagina. */
"use strict";
(function () {
  const main = document.querySelector("main.es");
  const stato = document.getElementById("es-stato");
  if (!main || !stato) return;
  const minima = main.dataset.versione || "";
  let vista = null, tentativi = 0;
  const num = v => String(v || "").split(".").map(x => parseInt(x, 10) || 0);
  const vecchia = v => { const a = num(v), b = num(minima); for (let i = 0; i < 3; i++) { if ((a[i] || 0) !== (b[i] || 0)) return (a[i] || 0) < (b[i] || 0); } return false; };
  const manda = (tipo) => { try { window.postMessage({skovo: "skovo-gestionale", tipo}, location.origin); } catch (e) {} };

  function mostra() {
    if (vista) {
      const old = vecchia(vista);
      stato.className = "es-stato " + (old ? "es-giallo" : "es-ok");
      stato.innerHTML = old ? `Estensione installata, ma è la versione ${vista}: scarica la nuova e premi ↻ in chrome://extensions.`
        : `<b>Estensione installata ✓</b> (versione ${vista}). Puoi chiudere questa pagina.`;
      document.body.classList.add("es-installata");
      return;
    }
    stato.className = "es-stato es-no";
    stato.textContent = main.dataset.store ? "Non ancora installata in questo browser: premi «Aggiungi a Chrome»."
      : "Non ancora installata in questo browser: segui i 4 passi qui sotto.";
  }
  window.addEventListener("message", e => {
    if (e.source !== window || e.origin !== location.origin || !e.data || e.data.skovo !== "skovo-estensione") return;
    if (e.data.tipo === "pronta") {
      const prima = vista;
      vista = String(e.data.versione || "?");
      mostra();
      if (!prima) manda("browser_via");
    }
    if (e.data.tipo === "browser") {
      const j = document.getElementById("es-jarvis");
      if (!j) return;
      const spento = !e.data.ok && /non è acceso/i.test(String(e.data.errore || ""));
      j.className = "es-jarvis " + (spento ? "es-giallo" : e.data.ok ? "es-ok" : "");
      j.textContent = spento ? "Jarvis nel browser è spento: fai i 2 passi qui sopra." : e.data.ok ? "Jarvis nel browser è acceso ✓" : "";
    }
  });
  function controlla() {
    tentativi++;
    manda("ciao");
    setTimeout(() => { if (!vista) { mostra(); if (tentativi < 3) controlla(); } }, 600);
  }
  const r = document.getElementById("es-ricontrolla");
  if (r) r.addEventListener("click", () => location.reload());
  document.addEventListener("visibilitychange", () => { if (!document.hidden && !vista) manda("ciao"); });
  document.addEventListener("click", async e => {
    const b = e.target.closest("[data-copia]");
    if (!b) return;
    try { await navigator.clipboard.writeText(b.dataset.copia); b.textContent = "Copiato ✓"; }
    catch (err) { const c = document.getElementById("es-indirizzo"); if (c) { const s = getSelection(), rg = document.createRange(); rg.selectNodeContents(c); s.removeAllRanges(); s.addRange(rg); } b.textContent = "Selezionato: premi Ctrl+C"; }
    setTimeout(() => { b.textContent = "Copia"; }, 2500);
  });
  controlla();
})();
