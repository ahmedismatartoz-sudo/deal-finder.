/* ondata4-collegamenti: /gestione → «Collegamenti» (solo amministratori di Skovo).
   Per ogni servizio esterno di Studio: stato (attivo / manca / da verificare), a cosa serve, passi per prendere la chiave,
   variabili da mettere e su quale servizio Render, costo, e il tasto «Prova» (una chiamata minima e innocua sul server).
   Le variabili si vedono SOLO come «c'è / manca»: il server non manda mai i valori.
   Caricato PRIMA di app.js: usa api(), esc(), toast() e $view di app.js solo quando viene chiamato. */
"use strict";

const COLL_STATI = { attivo: ["Attivo", "coll-ok"], manca: ["Manca", "coll-manca"], da_verificare: ["Da verificare", "coll-verifica"] };
const collLink = (u) => /^(https:\/\/|\/)/.test(String(u || "")) ? String(u) : "#";

function collScheda(c) {
  const [et, cl] = COLL_STATI[c.stato] || [c.stato, ""];
  const vars = (c.variabili || []).map((v) => `<li><code>${esc(v.nome)}</code>
      <span class="coll-pill ${v.presente ? "coll-ok" : (v.obbligatoria ? "coll-manca" : "coll-facolt")}">${v.presente ? "c'è" : (v.obbligatoria ? "manca" : "facoltativa")}</span>
      <small>${esc(v.cosa)} · <b>${esc(v.dove)}</b></small></li>`).join("");
  const up = c.ultima_prova;
  return `<article class="coll-card" id="coll-${esc(c.id)}" data-stato="${esc(c.stato)}">
    <header><span class="coll-ic" aria-hidden="true">${esc(c.icona)}</span>
      <div class="coll-tit"><h3>${esc(c.nome)}</h3><p>${esc(c.serve)}</p></div>
      <span class="coll-stato ${cl}" title="${esc(c.motivo)}">${esc(et)}</span></header>
    <p class="coll-meta"><span>⏱ ${esc(c.tempo)}</span><span>€ ${esc(c.costo)}</span></p>
    ${vars ? `<ul class="coll-vars">${vars}</ul>` : `<p class="note">Nessuna variabile: è un passo a mano, si conferma con «Prova».</p>`}
    <details class="coll-passi"><summary>Come si fa (${(c.passi || []).length} passi)</summary>
      <ol>${(c.passi || []).map((p) => `<li>${esc(p)}</li>`).join("")}</ol>
      ${c.render ? `<p class="note"><b>Su Render:</b> ${esc(c.render)}</p>` : ""}
      ${(c.link || []).length ? `<p class="coll-link">${c.link.map((l) => `<a href="${esc(collLink(l.url))}" target="_blank" rel="noopener noreferrer">${esc(l.testo)} ↗</a>`).join("")}</p>` : ""}
    </details>
    <div class="coll-prova">
      ${c.prova ? `<button class="btn primary" data-coll-prova="${esc(c.id)}">Prova</button>` : ""}
      <p class="coll-esito ${up ? (up.ok ? "ok" : "ko") : ""}" role="status">${up ? `${up.ok ? "✓" : "✗"} ${esc(up.frase)} <small>(${esc(up.quando)})</small>` : ""}</p>
    </div></article>`;
}

async function viewCollegamenti() {
  $view.innerHTML = `<h1>Collegamenti Studio</h1>
    <p class="sub">Tutto quello che va collegato perché Studio funzioni. Qui si vede solo se una chiave c'è o manca: il valore non si mostra mai.
      «Prova» fa una chiamata piccola e gratuita (niente messaggi ai clienti).</p><div id="coll"><p class="note">Carico…</p></div>`;
  const box = document.getElementById("coll");
  let d;
  try { d = await api("/api/studio/admin/collegamenti"); }
  catch (err) { box.innerHTML = `<div class="empty error">${esc(err.message)}</div>`; return; }
  const k = d.conta || {};
  box.innerHTML = `<div class="coll-riass" role="group" aria-label="Riepilogo">
      <span class="coll-stato coll-ok">${esc(k.attivo || 0)} attivi</span><span class="coll-stato coll-verifica">${esc(k.da_verificare || 0)} da verificare</span>
      <span class="coll-stato coll-manca">${esc(k.manca || 0)} mancano</span>
      <button class="btn" data-coll-tutti>Prova tutti</button></div>
    <p class="note">Ordine consigliato per domani: prima il gruppo 1 (subito), poi AVVIA le approvazioni del gruppo 2 (sono lunghe).
      La lista completa è in docs/studio_collegamenti_domani.md. Indirizzo del sito usato nei passi: <b>${esc(d.base)}</b></p>
    ${(d.gruppi || []).map((g) => {
      const qui = (d.collegamenti || []).filter((c) => c.gruppo === g.id);
      return qui.length ? `<h2>${esc(g.titolo)}</h2><div class="coll-griglia">${qui.map(collScheda).join("")}</div>` : "";
    }).join("")}`;
}

async function collProva(id, btn) {
  const card = document.getElementById("coll-" + id);
  if (btn) { btn.disabled = true; btn.textContent = "Provo…"; }
  try {
    const r = await api("/api/studio/admin/collegamenti/prova", { method: "POST", body: { id } });
    if (card && r.collegamento) card.outerHTML = collScheda(r.collegamento);
    return r;
  } catch (err) {
    toast(err.message);
    if (btn) { btn.disabled = false; btn.textContent = "Prova"; }
    return null;
  }
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-coll-prova],[data-coll-tutti]");
  if (!b) return;
  if (b.dataset.collProva) return collProva(b.dataset.collProva, b);
  b.disabled = true;
  const ids = [...document.querySelectorAll("[data-coll-prova]")].map((x) => x.dataset.collProva);
  let ok = 0;
  for (const id of ids) { const r = await collProva(id, document.querySelector(`[data-coll-prova="${id}"]`)); if (r && r.ok) ok++; }
  b.disabled = false;
  toast(`Prove finite: ${ok} su ${ids.length} vanno.`);
});
window.viewCollegamenti = viewCollegamenti;
