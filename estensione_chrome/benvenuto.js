/* 1.4.0 «zero passi»: la pagina che l'estensione apre DA SOLA, una volta, se manca qualcosa dopo l'installazione:
   - il permesso di Chrome (se «Accesso ai siti» è stato spento): UN tasto «Consenti» -> chrome.permissions.request
     (Chrome lo accetta solo dentro un clic di una persona: per questo serve questo tasto, e uno solo);
   - il collegamento al salone: se in questo Chrome non si è mai entrati in Skovo, UN tasto «Entra in Skovo» (poi si
     collega da sola: ponte.js). La pagina si aggiorna da sola appena le cose sono a posto. */
"use strict";
(function () {
  const $ = id => document.getElementById(id);
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const TUTTI = {origins: SKOVO.permessi_tutti};
  async function stato() {
    let perm = false;
    try { perm = await chrome.permissions.contains(TUTTI); } catch (e) {}
    const d = await chrome.storage.local.get(["chiave"]);
    const ch = d.chiave && SKOVO.origineAmmessa(d.chiave.origine) ? d.chiave : null;
    return {perm, ch};
  }
  function riga(id, ok, testo) {
    const r = $("r-" + id);
    r.className = "card bv-riga " + (ok ? "si" : "no");
    r.querySelector(".ic").textContent = ok ? "✓" : "!";
    $("t-" + id).textContent = testo;
  }
  async function disegna() {
    const {perm, ch} = await stato();
    riga("permesso", perm, perm ? "Dato: Skovo e Jarvis possono vedere i siti." : "Chrome non lo ha ancora dato: tocca «Consenti».");
    riga("skovo", !!ch, ch ? "Collegata" + (ch.salone ? " a " + ch.salone : "") + " ✓" : "Entra in Skovo una volta in questo Chrome: si collega da sola.");
    const az = $("azione");
    if (!perm) {
      az.innerHTML = `<button class="btn grande" id="consenti" type="button">Consenti</button>`;
      $("consenti").addEventListener("click", consenti);
    } else if (!ch) {
      az.innerHTML = `<a class="btn grande" id="entra" href="${esc(SKOVO.casa + "/studio")}" target="_blank" rel="noopener">Entra in Skovo</a>`;
    } else {
      az.innerHTML = `<p class="bv-fine">Tutto pronto ✓ Non devi fare altro: puoi chiudere questa pagina.</p>`;
      $("aiuto").hidden = true;
    }
    $("sub").textContent = perm && ch ? "Fatto." : "Manca poco: un tocco e hai finito.";
  }
  async function consenti() {
    let ok = false;
    try { ok = await chrome.permissions.request(TUTTI); } catch (e) { ok = false; }
    if (!ok) $("aiuto").hidden = false;
    try { await chrome.runtime.sendMessage({tipo: "ricontrolla"}); } catch (e) {}
    disegna();
  }
  $("apri-ext").addEventListener("click", () => { try { chrome.tabs.create({url: "chrome://extensions/?id=" + chrome.runtime.id}); } catch (e) {} });
  chrome.storage.onChanged.addListener(disegna);
  try { chrome.permissions.onAdded.addListener(disegna); chrome.permissions.onRemoved.addListener(disegna); } catch (e) {}
  disegna();
})();
