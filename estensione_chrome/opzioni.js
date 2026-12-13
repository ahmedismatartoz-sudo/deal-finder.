/* Opzioni: indirizzo della pagina di inserimento per portale e campi imparati (cancellabili). */
"use strict";
(async function () {
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const d = await chrome.storage.local.get(["url_inserimento", "imparati"]);
  const url = d.url_inserimento || {}, imp = d.imparati || {};
  const f = document.getElementById("f");
  f.innerHTML = Object.entries(SKOVO.portali).map(([id, p]) => `<label for="u-${id}">${esc(p.nome)}</label>
    <input type="url" id="u-${id}" data-p="${id}" placeholder="${esc(p.url)}" value="${esc(url[id] || "")}">`).join("") +
    `<div class="links"><button class="btn" type="submit">Salva</button><span class="n" id="ok"></span></div>`;
  f.addEventListener("submit", async e => {
    e.preventDefault();
    const nuovi = {};
    for (const el of f.querySelectorAll("input[data-p]")) {
      const v = el.value.trim();
      if (!v) continue;
      // solo indirizzi del portale giusto (o le pagine di prova in localhost)
      if (SKOVO.portaleDi(v) !== el.dataset.p && !SKOVO.origini_prova.includes((() => { try { return new URL(v).hostname; } catch (x) { return ""; } })())) {
        document.getElementById("ok").textContent = `Indirizzo non di ${SKOVO.portali[el.dataset.p].nome}: ${v}`;
        return;
      }
      nuovi[el.dataset.p] = v;
    }
    await chrome.storage.local.set({url_inserimento: nuovi});
    document.getElementById("ok").textContent = "Salvato";
  });
  /* aggiorna prezzo sui portali (12/12): acceso di default */
  const pa = document.getElementById("prezzi-auto");
  pa.checked = (await chrome.storage.local.get("prezzi_auto")).prezzi_auto !== false;
  pa.addEventListener("change", async () => {
    await chrome.storage.local.set({prezzi_auto: pa.checked});
    document.getElementById("prezzi-ok").textContent = pa.checked ? "Acceso: i prezzi si aggiornano da soli" : "Spento: i prezzi li aggiorni tu (link nel gestionale)";
  });
  /* 1.4.0: Jarvis nel browser ACCESO DI DEFAULT (si spegne solo da qui). Il permesso <all_urls> Chrome lo dà
     all'installazione; se è stato tolto da «Accesso ai siti», riaccendendo qui si richiede (questo clic è il gesto). */
  const ja = document.getElementById("jarvis-acceso"), jok = document.getElementById("jarvis-ok");
  let permesso = false;
  try { permesso = await chrome.permissions.contains({origins: ["<all_urls>"]}); } catch (e) {}
  ja.checked = (await chrome.storage.local.get("jarvis_acceso")).jarvis_acceso !== false && permesso;
  if (!permesso) jok.textContent = "Chrome non dà il permesso di vedere i siti: spunta qui e premi Consenti.";
  ja.addEventListener("change", async () => {
    if (ja.checked) {
      let ok = permesso;
      if (!ok) { try { ok = await chrome.permissions.request({origins: ["<all_urls>"]}); } catch (e) {} }
      permesso = ok;
      ja.checked = ok;
      if (ok) await chrome.storage.local.set({jarvis_acceso: true});
      try { await chrome.runtime.sendMessage({tipo: "ricontrolla"}); } catch (e) {}
      jok.textContent = ok ? "Acceso: Jarvis prende i compiti da Studio" : "Serve il permesso di Chrome per accenderlo";
    } else {
      await chrome.storage.local.set({jarvis_acceso: false});
      try { await chrome.runtime.sendMessage({tipo: "jarvis_stop", da: "popup"}); } catch (e) {}
      jok.textContent = "Spento: Jarvis non usa il browser finché non lo riaccendi qui";
    }
  });
  const lista = document.getElementById("imparati");
  const disegna = () => {
    const righe = Object.entries(imp).flatMap(([p, campi]) => Object.entries(campi).map(([k, sel]) => ({p, k, sel})));
    lista.innerHTML = righe.length ? righe.map(r => `<li>${esc((SKOVO.portali[r.p] || {}).nome || r.p)} · <b>${esc(r.k)}</b>
      <small><code>${esc(r.sel)}</code></small><button class="btn sec" data-p="${esc(r.p)}" data-k="${esc(r.k)}">Dimentica</button></li>`).join("")
      : "<li><small>Nessun campo imparato.</small></li>";
  };
  lista.addEventListener("click", async e => {
    const b = e.target.closest("button[data-k]");
    if (!b) return;
    delete imp[b.dataset.p][b.dataset.k];
    await chrome.storage.local.set({imparati: imp});
    disegna();
  });
  disegna();
})();
