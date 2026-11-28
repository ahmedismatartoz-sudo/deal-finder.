/* Rata e visite del gestionale (29/11, decisione del cliente 00:27): condizioni della finanziaria convenzionata per il
   simulatore della scheda pubblica, prova del simulatore, prenotazioni (con il link della caparra del commerciante) e
   contatti dei clienti. Si carica DOPO gestionale.js e ne usa G, api, esc, toast, render, AZIONI, $dlg.
   La rata si mostra SEMPRE con l'esempio rappresentativo completo che arriva dal server (gestionale_rata.esempio).
   Skovo non raccoglie domande di finanziamento e non incassa caparre. */
"use strict";

const GSR = (() => {
  const S = {dati: null, carico: false, err: "", at: 0};
  async function caricaRata() {
    S.carico = true;
    try { S.dati = await api("/api/gestionale/rata"); S.err = ""; } catch (e) { S.err = e.message; }
    S.carico = false; S.at = Date.now();
    if (G.tab === "rata" && !$dlg.open) render();
  }
  const n = v => (v === null || v === undefined ? "" : String(v).replace(".", ","));
  const f = (l, id, v, attr, nota) => `<label class="gs-f">${l}${nota ? ` <small>${nota}</small>` : ""}<input id="${id}" name="${id}" value="${esc(v ?? "")}" ${attr || ""}></label>`;
  const risultato = e => `<div class="gsr-ris"><p class="gsr-big"><span>Rata <b>${esc(e.rata_txt)}</b> al mese per ${e.durata} mesi</span><span>TAN fisso <b>${esc(e.tan_txt)}</b></span><span>TAEG <b>${esc(e.taeg_txt)}</b></span></p><p class="gsr-es">${esc(e.testo)}</p></div>`;

  function richieste(d) {
    if (!d.richieste.length) return `<p class="gs-note">Nessuna richiesta per ora. Arrivano qui e per email quando un cliente usa i pulsanti della scheda dell'auto nel mini-sito.</p>`;
    return `<ul class="gsr-req">${d.richieste.map(r => `<li class="${r.stato === "gestita" ? "done" : ""}">
      <div><b>${esc(r.tipo_txt)}</b>${r.giorno ? ` · <b>${esc(r.giorno.split("-").reverse().join("/"))} alle ${esc(r.ora)}</b>` : ""}
        <span class="gs-tag ${r.stato === "gestita" ? "" : "warn"}">${r.stato === "gestita" ? "Gestita" : "Nuova"}</span>
        <p>${esc(r.auto_titolo || "")}${r.auto_id ? ` <small>Rif. ${r.auto_id}</small>` : ""}</p>
        <p>${esc(r.nome)} · <a href="tel:${esc(String(r.telefono).replace(/[^0-9+]/g, ""))}">${esc(r.telefono)}</a>${r.email ? ` · <a href="mailto:${esc(r.email)}">${esc(r.email)}</a>` : ""}</p>
        ${r.messaggio ? `<p class="gs-note">“${esc(r.messaggio)}”</p>` : ""}
        ${r.rata ? `<p class="gs-note">Ha simulato: ${esc(r.rata.rata_txt)} × ${r.rata.durata} mesi, anticipo ${esc(r.rata.anticipo)} €, TAN ${esc(r.rata.tan_txt)}, TAEG ${esc(r.rata.taeg_txt)}</p>` : ""}
        <small>Arrivata il ${esc(r.creato.replace("T", " "))}${r.email_inviata ? " · email inviata" : ""}</small></div>
      <div class="gs-acts"><button class="gs-btn small" data-act="rich-stato" data-id="${r.id}" data-v="${r.stato === "gestita" ? "nuova" : "gestita"}">${r.stato === "gestita" ? "Da gestire" : "Segna gestita"}</button>
        <button class="gs-btn small danger" data-act="rich-via" data-id="${r.id}">Elimina</button></div></li>`).join("")}</ul>`;
  }

  function vista() {
    if (!S.carico && Date.now() - S.at > 15000) caricaRata();
    if (!S.dati) return `<p class="gs-wait">${S.err ? esc(S.err) : "Carico…"}</p>`;
    const d = S.dati, i = d.impostazioni;
    if (!d.salone) return `<section class="gs-panel"><h2>Rata e visite</h2><p class="gs-err">Prima compila la scheda <button class="gs-btn small" data-act="tab" data-v="salone">Salone</button>.</p></section>`;
    const auto = (G.dati.auto || []).filter(a => a.stato !== "venduta" && a.prezzo);
    const dur = d.durate_ammesse.map(m => `<label class="gs-check"><input type="checkbox" name="fin_durate" value="${m}" ${i.durate.includes(m) ? "checked" : ""}>${m} mesi</label>`).join("");
    return `<section class="gs-panel"><h2>Richieste dei clienti ${d.nuove ? `<span class="gs-tag warn">${d.nuove} nuove</span>` : ""}</h2>
      <p>Prenotazioni di visita o prova e richieste di informazioni sul finanziamento mandate dalla scheda dell'auto, sempre con il consenso del cliente. Si cancellano da sole dopo 12 mesi.</p>${richieste(d)}</section>
    <form id="f-rata">
    <section class="gs-panel"><h2>Simulatore di rata</h2>
      <p>Sulla scheda pubblica dell'auto il cliente sceglie anticipo e durata e vede la rata con le condizioni della <b>tua</b> finanziaria convenzionata. Sotto ogni rata compare sempre l'esempio rappresentativo completo (TAN, TAEG, importo del credito, rate, spese, importo totale dovuto) con la dicitura "Messaggio pubblicitario con finalità promozionale… salvo approvazione della finanziaria". Il cliente può solo chiederti di essere ricontattato: Skovo non raccoglie domande di finanziamento e non confronta finanziarie.</p>
      <div class="gs-form">
        <label class="gs-check wide"><input type="checkbox" id="fin_attivo" ${i.attivo ? "checked" : ""}>Mostra il simulatore sulle schede delle auto</label>
        ${f("Finanziaria convenzionata", "fin_nome", i.nome, 'maxlength="80" placeholder="es. Banca Esempio S.p.A."')}
        ${f("TAN fisso annuo %", "fin_tan", n(i.tan), 'inputmode="decimal" placeholder="es. 7,49"')}
        ${f("Spese di istruttoria €", "fin_spese_istruttoria", n(i.istruttoria), 'inputmode="decimal"', "una volta, finanziate")}
        ${f("Spese di incasso per rata €", "fin_spese_incasso", n(i.incasso), 'inputmode="decimal"')}
        ${f("Imposta di bollo €", "fin_imposta_bollo", n(i.bollo), 'inputmode="decimal"', "una volta, finanziata")}
        ${f("Anticipo dell'esempio %", "fin_anticipo_pct", i.anticipo_pct, 'inputmode="numeric"', "del prezzo")}
        <div class="gs-f wide">Durate che offri <div class="gsr-dur">${dur}</div></div>
        <label class="gs-f wide">Note dell'offerta <small>facoltative, es. validità</small><input id="fin_note" name="fin_note" value="${esc(i.note || "")}" maxlength="300" placeholder="Offerta valida fino al 31/12/2026."></label>
      </div>
      <p class="gs-note">Usa i valori del listino in vigore della finanziaria (e sotto il tasso soglia d'usura del trimestre). Il TAEG lo calcoliamo noi, con il metodo della normativa, da TAN e spese.</p></section>
    <section class="gs-panel"><h2>Prenotazione di visita e prova</h2>
      <p>Sulla scheda dell'auto il cliente sceglie giorno e ora; ti arriva un'email e la trovi qui sopra. Se vuoi, dopo la prenotazione gli mostriamo il <b>tuo</b> link di pagamento per una caparra (Stripe, PayPal…): il pagamento va a te, Skovo non incassa nulla.</p>
      <div class="gs-form">
        <label class="gs-check wide"><input type="checkbox" id="prenota_attivo" ${i.prenota_attivo ? "checked" : ""}>Mostra "Prenota una visita / prova" sulle schede delle auto</label>
        <label class="gs-f wide">Link di pagamento della caparra <small>facoltativo, https</small><input id="caparra_link" name="caparra_link" value="${esc(i.caparra_link || "")}" inputmode="url" spellcheck="false" maxlength="300" placeholder="https://buy.stripe.com/..."></label>
        <label class="gs-f wide">Email per le richieste <small>vuota = quella del tuo account</small><input id="email_richieste" name="email_richieste" type="email" value="${esc(i.email_richieste || "")}" maxlength="120"></label>
        <p class="gs-err wide" id="e-rata" role="alert" hidden></p>
        <div class="wide"><button class="gs-btn main" type="submit">Salva</button></div></div></section></form>
    <section class="gs-panel"><h2>Prova il simulatore</h2>
      <p>Con le condizioni salvate (anche a simulatore spento): è quello che vede il cliente.</p>
      <form id="f-simula" class="gs-form">
        <label class="gs-f">Auto<select id="sim_auto" name="sim_auto"><option value="">Prezzo a mano</option>${auto.map(a => `<option value="${a.id}">${esc(a.titolo)} · ${esc(String(a.prezzo))} €</option>`).join("")}</select></label>
        ${f("Prezzo €", "sim_prezzo", "15000", 'inputmode="numeric"')}
        ${f("Anticipo €", "sim_anticipo", "", 'inputmode="numeric"', "vuoto = quello dell'esempio")}
        <label class="gs-f">Durata<select id="sim_durata">${i.durate.map(m => `<option value="${m}" ${m === 60 ? "selected" : ""}>${m} mesi</option>`).join("")}</select></label>
        <div class="wide"><button class="gs-btn" type="submit">Calcola</button></div></form>
      <div id="gsr-sim-out" aria-live="polite"></div></section>`;
  }

  Object.assign(AZIONI, {
    async "rich-stato"(el) {
      try { await api(`/api/gestionale/richieste/${el.dataset.id}`, {method: "PUT", body: {stato: el.dataset.v}}); S.at = 0; render(); }
      catch (e) { toast(e.message); }
    },
    async "rich-via"(el) {
      if (!confirm("Elimino la richiesta e i dati del cliente?")) return;
      try { await api(`/api/gestionale/richieste/${el.dataset.id}`, {method: "DELETE"}); S.at = 0; render(); }
      catch (e) { toast(e.message); }
    }
  });
  document.addEventListener("submit", async e => {
    const form = e.target;
    if (form.id === "f-rata") {
      e.preventDefault();
      const el = document.getElementById("e-rata"); el.hidden = true;
      const v = k => form.querySelector("#" + k);
      const body = {fin_attivo: v("fin_attivo").checked, prenota_attivo: v("prenota_attivo").checked,
                    fin_durate: [...form.querySelectorAll('input[name="fin_durate"]:checked')].map(x => Number(x.value))};
      ["fin_nome", "fin_tan", "fin_spese_istruttoria", "fin_spese_incasso", "fin_imposta_bollo", "fin_anticipo_pct", "fin_note",
       "caparra_link", "email_richieste"].forEach(k => { body[k] = v(k).value.trim(); });
      try { S.dati = await api("/api/gestionale/rata", {method: "PUT", body}); S.at = Date.now(); toast("Salvato"); render(); }
      catch (x) { el.textContent = x.message; el.hidden = false; }
    } else if (form.id === "f-simula") {
      e.preventDefault();
      const aid = form.querySelector("#sim_auto").value;
      const body = {anticipo: form.querySelector("#sim_anticipo").value.trim(), durata: Number(form.querySelector("#sim_durata").value)};
      if (aid) body.auto_id = Number(aid); else body.prezzo = form.querySelector("#sim_prezzo").value.trim();
      const out = document.getElementById("gsr-sim-out");      /* solo il risultato: il resto della pagina resta com'è */
      try { out.innerHTML = risultato(await api("/api/gestionale/rata/simula", {method: "POST", body})); }
      catch (x) { out.innerHTML = `<p class="gs-err">${esc(x.message)}</p>`; }
    }
  });
  return {tabs: [["rata", "Rata e visite"]], vista(tab) { return tab === "rata" ? vista() : null; }};
})();
window.GSR = GSR;
