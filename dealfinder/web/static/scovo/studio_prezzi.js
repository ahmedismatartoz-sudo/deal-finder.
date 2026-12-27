/* Skovo Studio, scheda "Prezzi" (modulo studio_prezzi.py): piano dei prezzi con UNA conferma, annullamento entro
   10 minuti, controllo dello stock e registro. Tutto quello che arriva dal server passa da esc(); i link solo https. */
"use strict";
(function () {
  const P = {piano: null, azione: null, esito: null};
  const ST = () => window.Studio;
  const esc = s => ST().esc(s);
  const eur = n => ST().eur(n);
  const num = n => ST().num(n);
  const L = x => Array.isArray(x) ? x : [];
  const breve = v => v.slice(0, 10).join(" · ") + (v.length > 10 ? ` · e altre ${v.length - 10}` : "");     /* 26/12: con 200 auto era un muro di righe */
  const linkOk = u => /^https:\/\//i.test(String(u ?? "").trim());
  const diff = d => `<span class="st-tag ${d < 0 ? "urg" : "verde"}">${d < 0 ? "−" : "+"}${eur(Math.abs(d || 0))}</span>`;

  function righePiano(righe) {
    righe = L(righe);
    if (!righe.length) return '<p class="st-vuoto">Nessun prezzo da cambiare: lo stock è già a posto.</p>';
    return `<table class="st-tab"><tr><th>Auto</th><th class="n">Prima</th><th class="n">Dopo</th></tr>
      ${righe.map(r => `<tr><td>${esc(r.titolo)}<br><small>${esc(r.motivo)}${r.giorni != null ? ` · ${num(r.giorni)} giorni` : ""}${r.minimo ? ` · minimo ${eur(r.minimo)}` : ""}</small></td>
        <td class="n">${eur(r.prima)}</td><td class="n"><b>${eur(r.dopo)}</b><br>${diff(r.differenza)}</td></tr>`).join("")}</table>`;
  }
  function portali(lista) {
    lista = L(lista);
    if (!lista.length) return "";
    return `<h3>Da aggiornare sui portali (a mano, dall'annuncio)</h3>${lista.map(x => `<div class="st-riga"><div class="t"><b>${esc(x.titolo)}</b>
      <small>${esc(x.nome)}: sul portale ${eur(x.prezzo_portale)}, nel gestionale ${eur(x.prezzo)}</small></div>
      <div class="n">${linkOk(x.url) ? `<a class="st-btn pic leggero" href="${esc(x.url)}" target="_blank" rel="noopener">Apri annuncio</a>` : ""}</div></div>`).join("")}
      <p class="st-vuoto">Quando l'hai cambiato, nel <a href="/gestionale">gestionale</a> premi «Fatto: aggiornato». Mini-sito e Google si aggiornano da soli.</p>`;
  }

  async function tab() {
    const d = (await ST().api("/api/studio/prezzi")) || {};
    const r = d.regole || {}, c = d.controllo || {}, a = d.anteprima || {};
    const piano = P.piano;
    let corpo = "";
    if (P.esito) {
      corpo = `<div class="st-card"><h2>Fatto</h2><p>${esc(P.esito.risposta)}</p>${portali((P.esito.esito || {}).portali_da_aggiornare)}
        <div class="st-azioni"><button class="st-btn leggero" data-prz-annulla="1">Annulla (entro 10 minuti)</button>
        <button class="st-btn leggero" data-prz-chiudi="1">Chiudi</button></div></div>`;
    } else if (piano) {
      corpo = `<div class="st-card"><h2>Piano: ${esc(piano.da_cambiare)} auto</h2>
        <div class="st-num"><div><b>${eur(piano.totale_prima)}</b><small>prima</small></div><div><b>${eur(piano.totale_dopo)}</b><small>dopo</small></div>
        <div><b>${diff(piano.differenza)}</b><small>totale</small></div></div>${righePiano(piano.righe)}
        ${P.azione ? `<div class="st-azione"><p>Confermi? ${esc(P.azione.riassunto)}</p><div>
            <button class="st-btn ok" data-prz-si="${esc(P.azione.azione_id)}">Sì, cambia i prezzi</button>
            <button class="st-btn leggero" data-prz-no="${esc(P.azione.azione_id)}">No</button></div></div>`
          : piano.piano_id ? `<div class="st-azioni"><button class="st-btn ok" data-prz-prepara="${esc(piano.piano_id)}">Applica (ti chiedo il sì)</button>
            <button class="st-btn leggero" data-prz-chiudi="1">Lascia stare</button></div>` : ""}</div>`;
    }
    const reg = L(d.registro);
    return `<div class="st-card"><h2>Prezzi</h2>
        <p class="st-vuoto">Prezzo giusto della zona, giorni in stock (30/60/90), mai sotto costo + ${eur(r.margine_min)} di margine. Nessun prezzo cambia senza il tuo sì.</p>
        <div class="st-azioni"><button class="st-btn" data-prz="sistema">Sistema i prezzi</button>
          <button class="st-btn leggero" data-prz="ferme">Abbassa le ferme</button>
          <button class="st-btn leggero" data-prz="mercato">Porta al mercato</button></div>
        <form class="st-form" id="prz-pct"><label class="st-campo">Abbassa del (%)<input name="percentuale" type="number" inputmode="decimal" step="any" min="-30" max="30" value="3"></label>
          <label class="st-campo">Solo (marca/modello)<input name="testo" type="text"></label>
          <div class="st-campo st-tasti"><button class="st-btn leggero" type="submit">Prepara</button></div></form>
        ${!piano && !P.esito ? `<p>${a.da_cambiare ? `Oggi ci sono <b>${esc(a.da_cambiare)}</b> auto da sistemare (${diff(a.differenza)}).` : "I prezzi sono a posto."}</p>` : ""}</div>
      ${corpo}
      <div class="st-card"><h2>Stock</h2><div class="st-num">
        <div><b>${num(c.auto_in_vendita)}</b><small>in vendita</small></div>
        <div><b>${num(L(c.fuori_mercato).length)}</b><small>fuori mercato</small></div>
        <div><b>${num(L(c.portali_da_aggiornare).length)}</b><small>annunci col prezzo vecchio</small></div>
        <div><b>${num(L(c.senza_foto).length)}</b><small>con poche foto</small></div>
        <div><b>${num(L(c.senza_descrizione).length)}</b><small>senza descrizione</small></div>
        <div><b>${num(L(c.sotto_minimo).length)}</b><small>sotto il minimo</small></div></div>
        ${L(c.fuori_mercato).map(x => `<div class="st-riga"><div class="t"><b>${esc(x.titolo)}</b><small>${eur(x.prezzo)} · mercato ${eur(x.mercato)} · ${num(x.giorni)} giorni</small></div>
          <div class="n"><span class="st-tag ${x.come === "alto" ? "urg" : "verde"}">${x.pct > 0 ? "+" : ""}${esc(String(x.pct).replace(".", ","))}%</span></div></div>`).join("")}
        ${portali(c.portali_da_aggiornare)}
        ${L(c.senza_foto).length || L(c.senza_descrizione).length ? `<p class="st-vuoto">${esc(breve([...L(c.senza_foto).map(x => `${x.titolo}: ${x.foto} foto`), ...L(c.senza_descrizione).map(x => `${x.titolo}: senza descrizione`)]))}</p>` : ""}
        <p class="st-vuoto">${esc(c.nota_portali || "")}</p></div>
      <div class="st-card"><h2>Regole</h2><form class="st-form" id="prz-regole">
        <label class="st-campo">Margine minimo sopra il costo (€)<input name="margine_min" type="number" inputmode="numeric" min="0" max="20000" value="${esc(r.margine_min ?? 500)}"></label>
        <label class="st-campo">Ribasso massimo senza prezzo d'acquisto (%)<input name="max_ribasso_pct" type="number" inputmode="numeric" min="1" max="30" value="${esc(r.max_ribasso_pct ?? 10)}"></label>
        <label class="st-campo"><span><input name="mattina" type="checkbox" ${r.mattina !== false ? "checked" : ""}> Proponimi il piano la mattina</span></label>
        <div class="st-campo st-tasti"><button class="st-btn leggero" type="submit">Salva</button></div></form></div>
      <div class="st-card"><h2>Registro delle modifiche</h2>${reg.length ? reg.map(x => `<div class="st-riga"><div class="t">
          <b>${esc(x.quando)} · ${esc(x.comando)} · ${num(L(x.auto).length)} auto ${diff(x.differenza)}</b>
          <small>${esc(L(x.auto).map(y => `${y.titolo} ${eur(y.prima)} → ${eur(y.dopo)}`).join(" · "))}</small></div>
          <div class="n">${x.stato === "annullato" ? '<span class="st-tag">annullato</span>' : ""}
          ${x.annullabile ? `<button class="st-btn pic leggero" data-prz-annulla="1">Annulla (${esc(x.minuti_per_annullare)} min)</button>` : ""}</div></div>`).join("")
        : '<p class="st-vuoto">Nessuna modifica dei prezzi ancora.</p>'}</div>`;
  }

  async function prepara(corpo) {
    P.esito = null; P.azione = null;
    P.piano = (await ST().api("/api/studio/prezzi/piano", {body: corpo})) || null;
    if (P.piano && !P.piano.da_cambiare) ST().toast("Nessun prezzo da cambiare");
    /* comodo-passaggi: il piano arriva già con il "Sì" (una conferma sola, senza il passo "Applica" prima) */
    else if (P.piano && P.piano.piano_id) {
      try { P.azione = (await ST().api("/api/studio/prezzi/prepara", {body: {piano_id: Number(P.piano.piano_id)}})) || null; } catch (e) { P.azione = null; }
    }
    return ST().rendiTab();
  }
  async function clic(e) {
    const t = e.target.closest("[data-prz], [data-prz-prepara], [data-prz-si], [data-prz-no], [data-prz-annulla], [data-prz-chiudi]");
    if (!t || !ST()) return;
    const ds = t.dataset;
    try {
      if (ds.prz) return await prepara({modo: ds.prz});
      if (ds.przChiudi) { P.piano = P.azione = P.esito = null; return ST().rendiTab(); }
      if (ds.przPrepara) { P.azione = (await ST().api("/api/studio/prezzi/prepara", {body: {piano_id: Number(ds.przPrepara)}})) || null; return ST().rendiTab(); }
      if (ds.przNo) { await ST().api(`/api/studio/azioni/${encodeURIComponent(ds.przNo)}/annulla`, {method: "POST"}); P.azione = null; return ST().rendiTab(); }
      if (ds.przSi) {
        const out = (await ST().api(`/api/studio/azioni/${encodeURIComponent(ds.przSi)}/conferma`, {method: "POST"})) || {};
        P.esito = out; P.azione = null; P.piano = null; delete ST().S.dati.stock;
        ST().toast(out.risposta || "Fatto"); return ST().rendiTab();
      }
      if (ds.przAnnulla) {
        const out = (await ST().api("/api/studio/prezzi/annulla", {method: "POST", body: {}})) || {};
        ST().toast(out.risposta || out.motivo || "Fatto"); P.esito = null; delete ST().S.dati.stock; return ST().rendiTab();
      }
    } catch (err) { ST().toast(err.message); }
  }
  async function invia(e) {
    const f = e.target;
    if (!f || !["prz-pct", "prz-regole"].includes(f.id) || !ST()) return;
    e.preventDefault();
    const d = Object.fromEntries(new FormData(f).entries());
    try {
      if (f.id === "prz-pct") {
        const p = Number(String(d.percentuale || "").replace(",", "."));
        if (!p) return ST().toast("Scrivi una percentuale");
        return await prepara({modo: "percentuale", percentuale: p, ...(d.testo ? {testo: d.testo} : {})});
      }
      await ST().api("/api/studio/prezzi/regole", {body: {margine_min: Number(d.margine_min), max_ribasso_pct: Number(d.max_ribasso_pct), mattina: !!d.mattina}});
      ST().toast("Regole salvate"); return ST().rendiTab();
    } catch (err) { ST().toast(err.message); }
  }
  document.addEventListener("click", clic);
  document.addEventListener("submit", invia);
  if (window.Studio && window.Studio.registraTab) window.Studio.registraTab("prezzi", "Prezzi", tab);
  else (window.StudioEstensioni = window.StudioEstensioni || []).push({tab: "prezzi", etichetta: "Prezzi", render: tab});
})();
