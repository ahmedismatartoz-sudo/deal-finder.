/* Skovo Studio, scheda "Commercianti" (modulo studio_b2b.py): vendita a commercianti delle auto ferme.
   Prepara la proposta (prezzo riservato, email, lista con il perché), la manda SOLO dopo il sì, poi interessati e offerte.
   Tutto quello che arriva dal server passa da esc(); i link solo https, mailto o della pagina stessa. */
"use strict";
(function () {
  const B = {prop: null, azione: null, esito: null, vendi: null};
  const ST = () => window.Studio;
  const esc = s => ST().esc(s);
  const nb = s => esc(s).replace(/ €/g, "\u00a0€");          /* "12.500 €" mai spezzato a capo */
  const plur = (n, uno, tanti) => `${num(n)} ${Number(n) === 1 ? uno : tanti}`;
  const eur = n => ST().eur(n);
  const num = n => ST().num(n);
  const L = x => Array.isArray(x) ? x : [];
  const linkOk = u => /^(https:\/\/|mailto:|\/api\/studio\/b2b\/)/i.test(String(u ?? "").trim());
  const fotoOk = u => /^\/salone-foto\/\d+\.jpg\?/.test(String(u ?? ""));

  function conferma(az, si, testoSi) {
    return `<div class="st-azione"><p>Confermi? ${nb(az.riassunto)}</p><div>
      <button class="st-btn ok" data-b2b-si="${esc(az.azione_id)}" data-b2b-cosa="${esc(si)}">${esc(testoSi)}</button>
      <button class="st-btn leggero" data-b2b-no="${esc(az.azione_id)}">No</button></div></div>`;
  }

  function vistaProposta(p) {
    const dest = L(p.destinatari);
    const bozza = p.stato === "bozza";
    /* unione ondata 3: sotto costo si può, ma si vede chiaro */
    const marg = p.margine == null ? "" : Number(p.sotto_costo) > 0
      ? `<div><b class="b2b-giu">−${eur(p.sotto_costo)}</b><small>stai vendendo sotto costo</small></div>`
      : `<div><b class="${p.margine > 0 ? "b2b-su" : "b2b-giu"}">${eur(p.margine)}</b><small>margine che ti resta</small></div>`;
    const lista = dest.length ? dest.map(d => `<div class="st-riga b2b-dest${d.stato === "tolto" ? " b2b-tolto" : ""}"><div class="t">
        <b>${esc(d.nome || "Commerciante")}</b><small>${nb(d.perche)}${d.comune ? ` · ${esc(d.comune)}` : ""} · <span class="st-tag">${esc(d.fonte)}</span>
        ${d.stato === "inviata" ? ' · <span class="st-tag verde">mandata</span>' : ""}${d.vista_il ? ' · <span class="st-tag">vista</span>' : ""}
        ${d.interessato_il ? ' · <span class="st-tag urg">interessato</span>' : ""}</small></div>
        <div class="n">${bozza ? `<button class="st-btn pic leggero" data-b2b-dest="${esc(d.id)}" data-b2b-scelto="${d.stato === "tolto" ? 1 : 0}">${d.stato === "tolto" ? "Rimetti" : "Togli"}</button>` : ""}
        ${linkOk(d.whatsapp) && !bozza ? `<a class="st-btn pic leggero" href="${esc(d.whatsapp)}" target="_blank" rel="noopener">WhatsApp</a>` : ""}</div></div>`).join("")
      : '<p class="st-vuoto">Nessun commerciante adatto entro il raggio: prova con un prezzo più basso o allarga il raggio nelle regole.</p>';
    const foto = L(p.foto).filter(fotoOk).map(u => `<img src="${esc(u)}" alt="" loading="lazy">`).join("");
    return `<div class="st-card b2b-prop"><h2>${esc(p.auto)}</h2>
      <div class="st-num"><div><b>${eur(p.prezzo_b2b)}</b><small>ai commercianti</small></div>
        <div><b>${eur(p.prezzo_pubblico)}</b><small>al pubblico</small></div>${marg}
        <div><b>${num(p.scelti)}</b><small>commercianti entro ${num(p.raggio_km)} km</small></div></div>
      ${bozza ? `<form class="st-form" id="b2b-prezzo"><input type="hidden" name="proposta_id" value="${esc(p.proposta_id)}">
        <label class="st-campo">Prezzo per i commercianti (€)<input name="prezzo_b2b" type="number" inputmode="numeric" min="300" step="100" value="${esc(p.prezzo_b2b)}"></label>
        <div class="st-campo st-tasti"><button class="st-btn leggero" type="submit">Cambia prezzo</button></div></form>` : ""}
      <h3>L'email che mando</h3>
      <div class="b2b-email"><div class="b2b-ogg">${nb(p.oggetto)}</div>${foto ? `<div class="b2b-foto">${foto}</div>` : ""}
        <div class="b2b-testo">${nb(p.testo)}</div>
        <div class="b2b-piede">[Apri la scheda riservata] · contatti del salone · link per non ricevere più proposte</div></div>
      ${B.azione ? conferma(B.azione, "invio", `Sì, manda a ${p.da_mandare}`) : bozza ? `<div class="st-azioni">
        <button class="st-btn ok" data-b2b-manda="${esc(p.proposta_id)}" ${p.da_mandare ? "" : "disabled"}>Manda a ${num(p.da_mandare)} commercianti</button>
        <button class="st-btn leggero" data-b2b-chiudi="1">Lascia stare</button></div>
        <p class="st-vuoto">Prima di mandare ti chiedo il sì. Mai di notte, al massimo il tetto di email al giorno.${p.invio_automatico ? "" : " Email automatiche non attive: ti preparo l'elenco e il messaggio da mandare tu."}</p>` : ""}
      <h3>A chi (${num(p.scelti)})</h3>${lista}</div>`;
  }

  function vistaRisposte(lista) {
    lista = L(lista);
    if (!lista.length) return "";
    return `<div class="st-card"><h2>Risposte dei commercianti</h2>${lista.map(p => `<div class="b2b-risp">
      <b>${esc(p.auto)} a ${eur(p.prezzo_b2b)}</b> ${p.stato === "venduta" ? '<span class="st-tag verde">venduta</span>' : ""}
      <small class="b2b-conti">${plur(p.inviate, "mandata", "mandate")} · ${plur(p.viste, "vista", "viste")} · ${plur(p.interessati, "interessato", "interessati")}</small>
      ${L(p.chi).map(c => `<div class="st-riga"><div class="t"><b>${esc(c.nome)}</b><small>${c.km != null ? (c.km >= 1 ? `${num(c.km)} km · ` : "stesso comune · ") : ""}interessato</small></div>
        <div class="n">${p.stato !== "venduta" ? `<button class="st-btn pic" data-b2b-vendi="${esc(c.destinatario_id)}">Venduta a lui</button>` : ""}</div></div>`).join("")}
      ${L(p.offerte).length ? `<small>Offerte: ${L(p.offerte).map(o => `${esc(o.nome || "")} ${o.importo ? eur(o.importo) : ""}${o.nota ? ` («${esc(o.nota)}»)` : ""}`).join(" · ")}</small>` : ""}
      </div>`).join("")}${B.vendi ? conferma(B.vendi, "vendi", "Sì, venduta") : ""}</div>`;
  }

  async function tab() {
    const d = (await ST().api("/api/studio/b2b")) || {};
    const r = d.regole || {};
    let corpo = "";
    if (B.esito) {
      const e = B.esito.esito || {};
      corpo = `<div class="st-card"><h2>Fatto</h2><p>${esc(B.esito.risposta)}</p><div class="st-azioni">
        ${linkOk(e.csv) ? `<a class="st-btn leggero" href="${esc(e.csv)}">Scarica l'elenco (CSV)</a>` : ""}
        ${linkOk(e.mailto) ? `<a class="st-btn leggero" href="${esc(e.mailto)}">Apri l'email pronta</a>` : ""}
        <button class="st-btn leggero" data-b2b-chiudi="1">Chiudi</button></div></div>`;
    } else if (B.prop) corpo = vistaProposta(B.prop);
    const ferme = L(d.ferme);
    return `<div class="st-card"><h2>Vendi ai commercianti</h2>
        <p class="st-vuoto">Le auto ferme da ${num(r.soglia_giorni || 60)} giorni (o già al prezzo minimo) le propongo ai commercianti
        della zona con un prezzo riservato. Scelgo chi tratta auto simili, entro ${num(r.raggio_km || 50)} km. Nessuna email parte senza il tuo sì.</p>
        ${ferme.length ? ferme.map(x => `<div class="st-riga"><div class="t"><b>${esc(x.titolo)}</b>
          <small>${x.al_minimo ? "prezzo già al minimo" : `ferma da ${num(x.giorni)} giorni`} · al pubblico ${eur(x.prezzo)} · ai commercianti ${eur(x.prezzo_b2b)}${x.costo ? ` · margine ${eur(x.prezzo_b2b - x.costo)}` : ""}</small></div>
          <div class="n"><button class="st-btn pic" data-b2b-proponi="${esc(x.auto_id)}"${x.bozza ? ` data-b2b-bozza="${esc(x.bozza)}"` : ""}>${x.bozza ? "Riprendi" : "Proponi"}</button></div></div>`).join("")
        : '<p class="st-vuoto">Nessuna auto ferma da proporre: bene così!</p>'}</div>
      ${corpo}${vistaRisposte(d.proposte)}
      <div class="st-card"><h2>Regole</h2><form class="st-form" id="b2b-regole">
        <label class="st-campo">Proponi dopo (giorni)<input name="soglia_giorni" type="number" inputmode="numeric" min="15" max="365" value="${esc(r.soglia_giorni ?? 60)}"></label>
        <label class="st-campo">Raggio (km, massimo 50)<input name="raggio_km" type="number" inputmode="numeric" min="5" max="50" value="${esc(r.raggio_km ?? 50)}"></label>
        <label class="st-campo">Email al giorno (massimo)<input name="tetto_giorno" type="number" inputmode="numeric" min="1" max="200" value="${esc(r.tetto_giorno ?? 40)}"></label>
        <label class="st-campo">Concorrenti da non contattare (nomi o siti, separati da virgola)<input name="concorrenti" type="text" value="${esc(r.concorrenti || "")}"></label>
        <label class="st-campo"><span><input name="mattina" type="checkbox" ${r.mattina !== false ? "checked" : ""}> Proponimelo la mattina</span></label>
        <div class="st-campo st-tasti"><button class="st-btn leggero" type="submit">Salva</button></div></form></div>`;
  }

  async function clic(e) {
    const t = e.target.closest("[data-b2b-proponi], [data-b2b-dest], [data-b2b-manda], [data-b2b-si], [data-b2b-no], [data-b2b-chiudi], [data-b2b-vendi]");
    if (!t || !ST()) return;
    const ds = t.dataset;
    try {
      if (ds.b2bProponi) {
        B.esito = B.azione = null;
        t.disabled = true;
        /* «Riprendi» riapre la bozza lasciata a metà (prezzo e commercianti scelti): prima ne faceva una nuova da capo */
        if (ds.b2bBozza) { B.prop = (await ST().api("/api/studio/b2b/proposta/" + encodeURIComponent(ds.b2bBozza))) || null; return ST().rendiTab(); }
        t.textContent = "Cerco i commercianti…";
        B.prop = (await ST().api("/api/studio/b2b/proponi", {body: {auto_id: Number(ds.b2bProponi)}})) || null;
        return ST().rendiTab();
      }
      if (ds.b2bDest) {
        B.prop = (await ST().api("/api/studio/b2b/destinatario", {body: {proposta_id: Number(B.prop.proposta_id),
          destinatario_id: Number(ds.b2bDest), scelto: ds.b2bScelto === "1"}})) || B.prop;
        B.azione = null; return ST().rendiTab();
      }
      if (ds.b2bManda) { B.azione = (await ST().api("/api/studio/b2b/prepara", {body: {proposta_id: Number(ds.b2bManda)}})) || null; return ST().rendiTab(); }
      if (ds.b2bVendi) { B.vendi = (await ST().api("/api/studio/b2b/vendi", {body: {destinatario_id: Number(ds.b2bVendi)}})) || null; return ST().rendiTab(); }
      if (ds.b2bChiudi) { B.prop = B.azione = B.esito = B.vendi = null; return ST().rendiTab(); }
      if (ds.b2bNo) {
        await ST().api(`/api/studio/azioni/${encodeURIComponent(ds.b2bNo)}/annulla`, {method: "POST"});
        B.azione = B.vendi = null; return ST().rendiTab();
      }
      if (ds.b2bSi) {
        const out = (await ST().api(`/api/studio/azioni/${encodeURIComponent(ds.b2bSi)}/conferma`, {method: "POST"})) || {};
        ST().toast(out.risposta || "Fatto");
        if (ds.b2bCosa === "invio") { B.esito = out; B.prop = null; }
        B.azione = B.vendi = null; if (ST().S && ST().S.dati) delete ST().S.dati.stock;
        return ST().rendiTab();
      }
    } catch (err) { ST().toast(err.message); ST().rendiTab(); }
  }

  async function invia(e) {
    const f = e.target;
    if (!f || !["b2b-prezzo", "b2b-regole"].includes(f.id) || !ST()) return;
    e.preventDefault();
    const d = Object.fromEntries(new FormData(f).entries());
    try {
      if (f.id === "b2b-prezzo") {
        B.prop = (await ST().api("/api/studio/b2b/prezzo", {body: {proposta_id: Number(d.proposta_id), prezzo_b2b: Number(d.prezzo_b2b)}})) || B.prop;
        B.azione = null; ST().toast("Prezzo cambiato: email e lista rifatte"); return ST().rendiTab();
      }
      await ST().api("/api/studio/b2b/regole", {body: {soglia_giorni: Number(d.soglia_giorni), raggio_km: Number(d.raggio_km),
        tetto_giorno: Number(d.tetto_giorno), concorrenti: d.concorrenti || "", mattina: !!d.mattina}});
      ST().toast("Regole salvate"); return ST().rendiTab();
    } catch (err) { ST().toast(err.message); }
  }
  document.addEventListener("click", clic);
  document.addEventListener("submit", invia);
  /* unione 12/12: l'anteprima dei destinatari accanto al "Confermi?" della chat (studio.js anteprimaAzione), anche
     quando "mandala ai commercianti" è un passo di un piano a un solo sì */
  window.StudioAnteprime = window.StudioAnteprime || {};
  window.StudioAnteprime.b2b = m => `<div class="b2b-prima"><p><b>${esc(m.auto || "")}</b> · ${nb(eur(m.prezzo))}${Number(m.sotto_costo) > 0 ? ` · <b class="b2b-giu">stai vendendo ${nb(eur(m.sotto_costo))} sotto costo</b>` : m.margine == null ? "" : ` · margine ${nb(eur(m.margine))}`}<br>
    <small>${esc(plur(m.quanti, "commerciante", "commercianti"))} entro ${esc(m.raggio_km)} km${m.oggetto ? ` · «${esc(m.oggetto)}»` : ""}</small></p>
    <ul class="b2b-prima-lista">${L(m.destinatari).map(d => `<li>${esc(d.nome)}${d.comune ? ` · ${esc(d.comune)}` : ""}${d.km != null ? ` · ${esc(Math.round(d.km))} km` : ""}</li>`).join("")}${Number(m.quanti) > L(m.destinatari).length ? `<li>e altri ${esc(Number(m.quanti) - L(m.destinatari).length)}</li>` : ""}</ul></div>`;

  if (window.Studio && window.Studio.registraTab) window.Studio.registraTab("commercianti", "Commercianti", tab);
  else (window.StudioEstensioni = window.StudioEstensioni || []).push({tab: "commercianti", etichetta: "Commercianti", render: tab});
})();
