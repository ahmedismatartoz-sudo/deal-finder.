/* Skovo Studio, modulo "direzione" (studio_direzione.py, 25/12): l'obiettivo del mese in Oggi; nella pagina Assistente cosa può fare
   Jarvis da solo (livelli e soglie), il punto della mattina e il tasto che ferma tutto. I limiti li fa rispettare il server. */
"use strict";
(function () {
  const ST = () => window.Studio;
  const esc = s => ST().esc(s);
  const L = x => Array.isArray(x) ? x : [];
  const num = n => n == null || isNaN(n) ? "–" : String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const G = {dati: null, prende: null};
  const maiu = s => String(s || "").charAt(0).toUpperCase() + String(s || "").slice(1);

  function meta() {
    const m = (G.dati || {}).mese;
    if (G.dati && !m) return "";
    if (!m) return `<section class="st-card nx-blocco" data-sd="meta"><h2>Obiettivo del mese</h2><i class="nx-osso l"></i></section>`;
    const pct = m.obiettivo ? Math.min(100, Math.round(m.vendute * 100 / m.obiettivo)) : 0;
    return `<section class="st-card nx-blocco" data-sd="meta"><div class="nx-bt"><h2>Obiettivo del mese</h2></div>
      ${m.obiettivo ? `<p class="sd-n"><b>${num(m.vendute)}</b> su ${num(m.obiettivo)} vendute</p><div class="sd-bar" role="img" aria-label="${pct}%"><i style="width:${pct}%"></i></div>
        <p class="sd-t">${m.mancano ? `Servono circa <b>${num(m.visite_da_fare)}</b> visite, in agenda ${m.visite_in_agenda === 1 ? "ce n'è" : "ne hai"} <b>${num(m.visite_in_agenda)}</b>.${m.da_storico ? "" : " È una stima: dopo 8 visite uso i tuoi numeri veri."}` : "Obiettivo raggiunto."}</p>`
        : `<p class="sd-t">Quante auto vuoi vendere a ${esc(m.mese.split(" ")[0])}? Ti dico quante visite servono e cosa fare ogni giorno.</p>`}
      ${m.problema ? `<p class="sd-t">${esc(maiu(m.problema))}.</p>` : ""}
      ${L(G.dati.da_fare).length ? `<ol class="sd-fai">${L(G.dati.da_fare).map(x => `<li>${esc(maiu(x))}</li>`).join("")}</ol>` : ""}
      <form class="sd-f" data-sd-form="obiettivo"><label for="sd-ob">Auto da vendere</label><input id="sd-ob" name="obiettivo" type="number" inputmode="numeric" min="0" max="500" value="${m.obiettivo || ""}"><button class="st-btn pic leggero">Salva</button></form></section>`;
  }
  function deleghe() {
    const d = G.dati;
    if (!d) return `<div class="st-card" data-sd="deleghe"><h2>Cosa può fare da solo</h2><p class="st-vuoto">Un attimo…</p></div>`;
    if (!L(d.aree).length) return "";
    const s = d.soglie || {};
    const campo = (k, t, aiuto) => `<div class="sd-f"><label for="sd-${k}">${t}<small>${aiuto}</small></label><input id="sd-${k}" name="${k}" type="number" inputmode="numeric" min="0" step="50" value="${s[k] || ""}" placeholder="0"></div>`;
    return `<div class="st-card" data-sd="deleghe"><div class="nx-bt"><h2>Cosa può fare da solo</h2><button type="button" class="st-btn pic ${d.sospeso ? "ok" : "leggero"}" data-sd-ferma="${d.sospeso ? 0 : 1}">${d.sospeso ? "Riprendi" : "Ferma tutto"}</button></div>
      ${d.sospeso ? '<p class="sd-fermo" role="status">Jarvis è fermo: non risponde, non scrive e non pubblica niente da solo.</p>' : ""}
      <div class="sd-aree">${L(d.aree).map(a => { const x = L(a.livelli).find(l => l.n === a.livello) || {}; return `<div class="sd-area"><div><b>${esc(a.nome)}</b><small>${esc(x.cosa || "")}</small></div>
        <div class="nx-seg" role="group" aria-label="${esc(a.nome)}">${L(a.livelli).map(l => `<button type="button" data-sd-area="${esc(a.id)}" data-sd-liv="${l.n}" aria-pressed="${l.n === a.livello}">${esc(maiu(l.nome))}</button>`).join("")}</div></div>`; }).join("")}</div>
      <form data-sd-form="soglie" class="sd-soglie">${campo("sconto_max", "Sconto per auto, fino a €", "Oltre questa cifra chiede a te")}
        ${campo("margine_min", "Margine netto da tenere, €", `Sotto non scende mai. Vuoto = ${num(d.margine_predefinito)} €`)}
        ${campo("ricambi_ordine", "Ordine di ricambi, fino a €", "Per ogni ordine")}${campo("ricambi_mese", "Ricambi al mese, fino a €", "Vuoto = nessun tetto")}
        <button class="st-btn">Salva le soglie</button></form>
      <div class="sd-area"><div><b>Quando disturbarti</b><small>${d.interrompi === "urgenti" ? "Sul telefono solo appuntamenti, clienti e cose urgenti" : "Ti avvisa di tutto, mai tra le 22 e le 8"}</small></div>
        <div class="nx-seg" role="group" aria-label="Quando disturbarti">${[["tutto", "Sempre"], ["urgenti", "Solo urgenze"]].map(([k, t]) => `<button type="button" data-sd-int="${k}" aria-pressed="${k === d.interrompi}">${t}</button>`).join("")}</div></div>
      <form class="sd-f" data-sd-form="punto"><label for="sd-ora">Il punto della mattina<small>${d.punto ? `Ogni giorno alle ${esc(d.punto)}` : "Appuntamenti, obiettivo e la prima cosa da fare"}</small></label><input id="sd-ora" name="ora" type="time" value="${esc(d.punto || "")}"><button class="st-btn pic leggero">${d.punto ? "Cambia" : "Attiva"}</button>${d.punto ? '<button type="button" class="st-btn pic leggero" data-sd-punto="no">Togli</button>' : ""}</form></div>`;
  }
  function ridai() {
    for (const [k, f] of [["meta", meta], ["deleghe", deleghe]]) { const e = document.querySelector(`[data-sd="${k}"]`); if (e) e.outerHTML = f(); }
  }
  function prendi() {
    if (G.prende || !ST() || ST().S.fuori) return G.prende;
    G.prende = ST().api("/api/studio/direzione").then(d => { G.dati = d || {}; ridai(); }).catch(() => { G.dati = G.dati || {}; ridai(); }).finally(() => { G.prende = null; });
    return G.prende;
  }
  async function salva(corpo, tasto) {
    if (tasto) tasto.disabled = true;
    try { const r = (await ST().api("/api/studio/direzione/salva", {body: corpo})) || {}; if (r.aree) G.dati = r; ST().toast(r.frase || "Salvato"); }
    catch (e) { ST().toast(e.message); }
    if (tasto) tasto.disabled = false;
    ridai();
  }
  document.addEventListener("click", e => {
    const b = e.target.closest && e.target.closest("[data-sd-ferma],[data-sd-area],[data-sd-int],[data-sd-punto]");
    if (!b || !ST()) return;
    const d = b.dataset;
    if (d.sdFerma) return salva({sospendi: d.sdFerma === "1"}, b);
    if (d.sdInt) return salva({interrompi: d.sdInt}, b);
    if (d.sdPunto) return salva({riepilogo_ora: "no"}, b);
    const soglia = {sconti: "sconto_max", ricambi: "ricambi_ordine"}[d.sdArea], n = Number(d.sdLiv);
    if (soglia && n > 2 && !((G.dati || {}).soglie || {})[soglia]) { const c = document.getElementById("sd-" + soglia); if (c) c.focus(); return ST().toast("Prima scrivi fino a quanti euro"); }
    salva({area: d.sdArea, livello: n}, b);
  });
  document.addEventListener("submit", e => {
    const f = e.target.closest && e.target.closest("[data-sd-form]");
    if (!f || !ST()) return;
    e.preventDefault();
    const v = Object.fromEntries(new FormData(f)), t = f.querySelector("button:not([type=button])");
    if (f.dataset.sdForm === "obiettivo") return salva({obiettivo: Number(v.obiettivo) || 0}, t);
    if (f.dataset.sdForm === "punto") return v.ora ? salva({riepilogo_ora: v.ora}, t) : ST().toast("A che ora?");
    salva(Object.fromEntries(Object.entries(v).map(([k, x]) => [k, Number(x) || 0])), t);
  });
  const con = f => () => { prendi(); return f(); };
  window.StudioDirezione = {meta: con(meta), deleghe: con(deleghe), prendi};
})();
