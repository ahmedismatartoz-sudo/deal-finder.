/* Pannello in pagina (Shadow DOM, non tocca lo stile del portale): campi compilati, campi da completare a mano con
   il pulsante "Impara", promemoria "Controlla e premi Pubblica". */
"use strict";
(function () {
  if (window.SkovoPannello) return;
  const CSS_PANNELLO = `
    :host{all:initial}
    .p{position:fixed;right:16px;bottom:16px;z-index:2147483646;width:340px;max-width:calc(100vw - 32px);max-height:calc(100vh - 32px);
       display:flex;flex-direction:column;background:#fff;color:#1c1c1e;border-radius:16px;box-shadow:0 12px 40px rgba(0,0,0,.28);
       font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;overflow:hidden}
    @media (prefers-color-scheme:dark){.p{background:#1c1c1e;color:#f2f2f7}.r{border-color:#38383a}.n{color:#aeaeb2}.b{background:#2c2c2e;color:#f2f2f7}}
    header{display:flex;align-items:center;gap:8px;padding:12px 14px;background:#0b6b4f;color:#fff}
    header b{flex:1;font-size:15px}
    header button{all:unset;cursor:pointer;padding:2px 8px;border-radius:8px;font-size:13px}
    header button:hover{background:rgba(255,255,255,.18)}
    .c{overflow:auto;padding:10px 14px}
    .s{font-weight:600;margin:2px 0 8px}
    ul{list-style:none;margin:0;padding:0}
    li.r{display:flex;align-items:center;gap:8px;padding:6px 0;border-top:1px solid #e5e5ea}
    li.r span.t{flex:1}
    .ok{color:#1a7f37;font-weight:700;width:16px}.no{color:#c62828;font-weight:700;width:16px}.vu{color:#8e8e93;width:16px}
    .n{color:#6e6e73;font-size:12px}
    .b{all:unset;cursor:pointer;background:#f2f2f7;color:#0b6b4f;border-radius:8px;padding:3px 9px;font-size:12px;font-weight:600}
    .avviso{margin:10px 14px 12px;padding:10px 12px;border-radius:12px;background:#fff4d6;color:#5c4400;font-weight:600}
    .fatto{background:#dff3e6;color:#0f5132}
    .err{background:#fde2e1;color:#7a1712}
    .p.ridotto .c,.p.ridotto .avviso{display:none}
  `;
  let host, root, stato = {titolo: "", righe: [], avviso: "", classe: "", ridotto: false};
  const azioni = {};

  function monta() {
    if (host && host.isConnected) return;
    host = document.createElement("skovo-pannello");
    host.setAttribute("data-skovo", "pannello");
    root = host.attachShadow({mode: "open"});
    (document.body || document.documentElement).appendChild(host);
    root.addEventListener("click", e => {
      const b = e.target.closest("[data-a]");
      if (b && azioni[b.dataset.a]) { e.preventDefault(); e.stopPropagation(); azioni[b.dataset.a](b.dataset.k); }
    });
  }
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));

  function disegna() {
    monta();
    const r = stato.righe;
    const ok = r.filter(x => x.esito === "ok").length, no = r.filter(x => x.esito === "no");
    const righe = r.map(x => `<li class="r"><span class="${x.esito === "ok" ? "ok" : x.esito === "no" ? "no" : "vu"}">${x.esito === "ok" ? "✓" : x.esito === "no" ? "✗" : "–"}</span>
        <span class="t">${esc(x.nome)}${x.nota ? `<br><span class="n">${esc(x.nota)}</span>` : ""}</span>
        ${x.esito === "no" ? `<button class="b" data-a="impara" data-k="${esc(x.chiave)}" title="Clicca poi sul campo giusto nella pagina: me lo ricordo per la prossima volta">Impara</button>` : ""}</li>`).join("");
    root.innerHTML = `<style>${CSS_PANNELLO}</style>
      <div class="p${stato.ridotto ? " ridotto" : ""}" role="dialog" aria-label="Skovo: compilazione dell'annuncio">
        <header><b>Skovo · ${esc(stato.titolo)}</b>
          <button data-a="ricompila" title="Compila di nuovo i campi">Ricompila</button>
          <button data-a="riduci" aria-label="Riduci">${stato.ridotto ? "▴" : "▾"}</button>
          <button data-a="chiudi" aria-label="Chiudi">✕</button></header>
        <div class="c"><p class="s" data-skovo="riepilogo">${ok} campi compilati ✓${no.length ? ` · ${no.length} da completare a mano ✗` : ""}</p>
          <ul>${righe}</ul>
          ${no.length ? `<p class="n">✗ = campo non trovato: compilalo tu, oppure premi “Impara” e clicca sul campo giusto.</p>` : ""}</div>
        <div class="avviso ${esc(stato.classe)}" data-skovo="avviso">${esc(stato.avviso || "Controlla tutti i campi e premi tu «Pubblica» sul sito. Skovo non pubblica niente da solo.")}</div>
      </div>`;
  }

  window.SkovoPannello = {
    aggiorna(nuovo) { Object.assign(stato, nuovo); disegna(); },
    su(nome, fn) { azioni[nome] = fn; },
    riduci() { stato.ridotto = !stato.ridotto; disegna(); },
    togli() { if (host) host.remove(); host = null; },
    host: () => host
  };
  azioni.riduci = () => window.SkovoPannello.riduci();
})();
