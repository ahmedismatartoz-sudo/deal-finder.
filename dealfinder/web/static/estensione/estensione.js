/* Pagina /estensione (area "semplice", 13/12): si accorge da sola se l'estensione Skovo è installata in QUESTO browser.
   Il ponte dell'estensione (ponte.js, solo sui domini di Skovo) risponde a {skovo: "skovo-gestionale", tipo: "ciao"}
   con {skovo: "skovo-estensione", tipo: "pronta", versione}. Poi chiede "browser_via": se Jarvis nel browser è spento
   l'estensione risponde con un errore. Nessun dato esce dalla pagina.
   zero-passi (1.4.0): «pronta» dice anche collegata (e a quale salone), permessi e jarvis. Se Chrome ha tolto l'accesso
   ai siti il ponte non c'è: la pagina chiama l'estensione per ID (data-ids, externally_connectable) e mostra il tasto
   «Apri l'estensione e tocca Consenti». */
"use strict";
(function () {
  const main = document.querySelector("main.es");
  const stato = document.getElementById("es-stato");
  if (!main || !stato) return;
  const minima = main.dataset.versione || "";
  let vista = null, tentativi = 0, info = {};
  const ids = String(main.dataset.ids || "").split(",").filter(x => /^[a-p]{32}$/.test(x));
  const rt = window.chrome && window.chrome.runtime;
  function esterno(msg, fatto) {
    if (!rt || typeof rt.sendMessage !== "function") return;
    for (const id of ids) { try { rt.sendMessage(id, msg, r => { const errore = rt.lastError; if (!errore && r && fatto) fatto(r); }); } catch (e) {} }
  }
  function ricevi(d) {
    const prima = vista;
    vista = String(d.versione || "?");
    info = {collegata: !!d.collegata, salone: String(d.salone || ""), permessi: d.permessi !== false, jarvis: d.jarvis !== false};
    mostra();
    if (!prima && info.permessi) manda("browser_via");
  }
  const num = v => String(v || "").split(".").map(x => parseInt(x, 10) || 0);
  const vecchia = v => { const a = num(v), b = num(minima); for (let i = 0; i < 3; i++) { if ((a[i] || 0) !== (b[i] || 0)) return (a[i] || 0) < (b[i] || 0); } return false; };
  const manda = (tipo) => { try { window.postMessage({skovo: "skovo-gestionale", tipo}, location.origin); } catch (e) {} };

  function mostra() {
    if (vista) {
      const old = vecchia(vista);
      stato.className = "es-stato " + (old ? "es-giallo" : "es-ok");
      const esc = t => String(t).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
      const p = document.getElementById("permesso");
      if (p) p.hidden = info.permessi !== false;
      stato.innerHTML = old ? `Estensione installata, ma è la versione ${esc(vista)}: scarica la nuova e premi ↻ in chrome://extensions.`
        : info.permessi === false ? `<b>Estensione installata</b> (versione ${esc(vista)}): manca il permesso di Chrome, tocca il tasto rosso qui sotto.`
        : info.collegata ? `<b>Estensione collegata ✓</b>${info.salone ? " a " + esc(info.salone) : ""} (versione ${esc(vista)}). Non devi fare altro: puoi chiudere questa pagina.`
        : `<b>Estensione installata ✓</b> (versione ${esc(vista)}). Per collegarla <a href="/studio">entra in Skovo</a> una volta in questo Chrome: poi fa tutto da sola.`;
      stato.className = "es-stato " + (old || info.permessi === false ? "es-giallo" : "es-ok");
      document.body.classList.add("es-installata");
      return;
    }
    stato.className = "es-stato es-no";
    stato.textContent = main.dataset.store ? "Non ancora installata in questo browser: premi «Aggiungi a Chrome»."
      : "Non ancora installata in questo browser: segui i 4 passi qui sotto.";
  }
  window.addEventListener("message", e => {
    if (e.source !== window || e.origin !== location.origin || !e.data || e.data.skovo !== "skovo-estensione") return;
    if (e.data.tipo === "pronta") ricevi(e.data);
    if (e.data.tipo === "browser") {
      const j = document.getElementById("es-jarvis");
      if (!j) return;
      const spento = !e.data.ok && /non è acceso/i.test(String(e.data.errore || ""));
      j.className = "es-jarvis " + (spento ? "es-giallo" : e.data.ok ? "es-ok" : "");
      j.textContent = spento ? "Jarvis nel browser l'hai spento: lo riaccendi da icona Skovo → Impostazioni." : e.data.ok ? "Jarvis nel browser è acceso ✓" : "";
    }
  });
  const cons = document.getElementById("es-consenti");
  if (cons) cons.addEventListener("click", () => { manda("apri_consenti"); esterno({tipo: "apri_consenti"}); cons.textContent = "Guarda la pagina di Skovo che si è aperta ✓"; });
  function controlla() {
    tentativi++;
    manda("ciao");
    esterno({tipo: "ciao"}, ricevi);          // zero-passi: risponde anche se Chrome le ha tolto l'accesso ai siti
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
