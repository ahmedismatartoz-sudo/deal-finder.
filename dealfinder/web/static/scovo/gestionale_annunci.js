/* Pubblicità del gestionale (29/11, decisione del cliente 00:27): link dei feed Google (vehicle ads) e Meta (catalogo
   Veicoli), controllo qualità (auto escluse e perché), codice negozio del Profilo dell'attività e guida passo-passo.
   Si carica DOPO gestionale.js e ne usa G, api, esc, toast, render, AZIONI; gestionale.js chiama GSA solo da due
   agganci ("aggancio annunci/rata": schede e vista). Nessun account pubblicitario gestito da qui, nessuna password. */
"use strict";

const GSA = (() => {
  const S = {dati: null, carico: false, err: "", at: 0};
  async function caricaPub() {
    S.carico = true;
    try { S.dati = await api("/api/gestionale/pubblicita"); S.err = ""; } catch (e) { S.err = e.message; }
    S.carico = false; S.at = Date.now();
    if (G.tab === "pubblicita" && !$dlg.open) render();
  }
  const url = (u, apri) => `<div class="gs-url"><span>${esc(u)}</span>${apri ? `<a class="gs-btn small" href="${esc(u)}" target="_blank" rel="noopener">Apri</a>` : ""}<button class="gs-btn small" data-act="copia" data-v="${esc(u)}">Copia</button></div>`;
  const si = ok => ok ? `<span class="gsa-ok">Nel feed</span>` : `<span class="gsa-no">Fuori</span>`;

  function vista() {
    if (!S.carico && Date.now() - S.at > 15000) caricaPub();          /* dopo una modifica dell'auto i dati cambiano */
    if (!S.dati) return `<p class="gs-wait">${S.err ? esc(S.err) : "Controllo i feed…"}</p>`;
    const d = S.dati;
    if (!d.link) return `<section class="gs-panel"><h2>Pubblicità</h2><p class="gs-err">Prima compila la scheda <button class="gs-btn small" data-act="tab" data-v="salone">Salone</button>: servono nome, indirizzo e comune del salone.</p></section>`;
    const fuori = d.auto.filter(a => !a.google || !a.meta);
    const avvisi = d.auto.filter(a => a.meta && a.avvisi_meta.length);
    const righe = d.auto.map(a => `<tr><td><b>${esc(a.titolo)}</b> <small>Rif. ${a.id}</small></td>
        <td>${si(a.google)}${a.motivi_google.length ? `<em>manca: ${esc(a.motivi_google.join(", "))}</em>` : ""}</td>
        <td>${si(a.meta)}${a.motivi_meta.length ? `<em>manca: ${esc(a.motivi_meta.join(", "))}</em>` : ""}${a.avvisi_meta.length ? `<small>${esc(a.avvisi_meta.join("; "))}</small>` : ""}</td>
        <td>${!a.google || !a.meta || a.avvisi_meta.length ? `<button class="gs-btn small" data-act="modifica" data-id="${a.id}">Completa</button>` : ""}</td></tr>`).join("");
    return `<section class="gs-panel"><h2>I tuoi feed per la pubblicità</h2>
      <p>Due indirizzi da incollare negli account pubblicitari del salone. Si aggiornano da soli con le auto in vendita. Nessuna password: Skovo non entra nei tuoi account e non crea campagne.${d.attivo ? "" : " <b>Mini-sito e feed sono spenti nella scheda Salone.</b>"}</p>
      <h3 class="gsa-h">Google (annunci di veicoli, Merchant Center e Performance Max)</h3>${url(d.link.google, true)}
      <p class="gs-note">${d.google} auto nel feed Google su ${d.in_vendita} in vendita.${d.salone_google.length ? ` <b class="gsa-warn">Feed vuoto finché manca: ${esc(d.salone_google.join(", "))}.</b>` : ""}</p>
      <h3 class="gsa-h">Meta (catalogo Veicoli di Commerce Manager: Facebook e Instagram)</h3>${url(d.link.meta_xml, true)}${url(d.link.meta_csv)}
      <p class="gs-note">${d.meta} auto nel catalogo Meta su ${d.in_vendita} in vendita.${d.salone_meta.length ? ` <b class="gsa-warn">Catalogo vuoto finché manca: ${esc(d.salone_meta.join(", "))} (scheda Salone).</b>` : ""} XML o CSV: scegline uno solo.</p>
      <p class="gs-note">Il telaio (VIN) va solo in questi due feed: non compare mai nel mini-sito. La targa non va da nessuna parte. Nei feed non ci sono rate: una rata si può mostrare solo con l'esempio rappresentativo completo.</p></section>
    <section class="gs-panel"><h2>Codice negozio Google</h2>
      <p>Google vuole sapere in quale sede si vede l'auto: è il "codice negozio" della tua scheda nel Profilo dell'attività su Google (Business Profile Manager › la tua sede › Informazioni › Codice negozio). Copialo identico: maiuscole e minuscole contano.</p>
      <form id="f-negozio" class="gs-form">
        <label class="gs-f">Codice negozio<input id="codice_negozio_pub" name="codice_negozio" value="${esc(d.codice_negozio)}" maxlength="64" spellcheck="false" autocapitalize="none" placeholder="es. SALONE-MONZA-1"></label>
        <div class="gsa-end"><button class="gs-btn main" type="submit">Salva il codice</button></div>
        <p class="gs-err wide" id="e-negozio" role="alert" hidden></p></form></section>
    <section class="gs-panel"><h2>Controllo qualità</h2>
      <p>${fuori.length ? `${fuori.length} auto restano fuori da almeno un feed. Google chiede per l'usato in Italia: prezzo, km, anno e mese di immatricolazione, colore, telaio (VIN) e almeno una foto. Meta chiede prezzo, km, anno, colore e foto.` : "Tutte le auto in vendita sono nei due feed."}${avvisi.length ? ` ${avvisi.length} auto sono nel catalogo Meta con qualche limite (vedi sotto).` : ""}</p>
      ${d.auto.length ? `<div class="gsa-tab"><table><thead><tr><th>Auto</th><th>Google</th><th>Meta</th><th></th></tr></thead><tbody>${righe}</tbody></table></div>` : `<p class="gs-note">Nessuna auto in vendita.</p>`}
      <p class="gs-note">Il mese di immatricolazione è nella scheda dell'auto: senza, Google riceve solo l'anno.</p></section>
    <section class="gs-panel"><h2>Collegare il feed a Google</h2>
      <ol class="gsa-steps">
        <li><b>Account Merchant Center dedicato.</b> Crea un account Google Merchant Center solo per i veicoli, con i dati della tua azienda in Italia. Google, per gli annunci di veicoli in Europa, vuole un account <i>senza</i> altri feed, senza annunci Shopping o schede gratuite e non ancora collegato a Google Ads mentre lo approva.</li>
        <li><b>Profilo dell'attività.</b> In Merchant Center collega il Profilo dell'attività su Google della sede (indirizzo giusto, orari, aperto) e scrivi qui sopra il suo codice negozio.</li>
        <li><b>Sito.</b> Google chiede di verificare il sito delle pagine delle auto. Le schede sono sul dominio di Skovo: <b>scrivi a Skovo prima di questo passo</b>, ti diciamo come procedere.</li>
        <li><b>Attiva gli annunci di veicoli.</b> Impostazioni › Componenti aggiuntivi › Annunci di veicoli › Aggiungi in Italia (in Europa può servire il modulo di contatto di Google).</li>
        <li><b>Carica il feed.</b> Origini dati › Aggiungi origine dati dei prodotti › Aggiungi prodotti da un file › Inserisci un link: incolla il link Google qui sopra, aggiornamento ogni giorno.</li>
        <li><b>Revisione delle pagine.</b> Google controlla la scheda dell'auto: nome del salone, luogo, prezzo, km e il riferimento (Rif.) sono già scritti. Il telaio per scelta non è pubblico: se Google lo chiede sulla pagina, scrivici.</li>
        <li><b>Campagna.</b> In Google Ads collega Merchant Center e crea una campagna Performance Max con il feed dei veicoli; come conversioni usa chiamate e richieste dal mini-sito.</li></ol></section>
    <section class="gs-panel"><h2>Collegare il catalogo a Meta (Facebook e Instagram)</h2>
      <ol class="gsa-steps">
        <li><b>Catalogo.</b> In Meta Commerce Manager (business.facebook.com/commerce) › Aggiungi catalogo › tipo <i>Veicoli</i> (settore automobilistico), con il Business Manager del salone.</li>
        <li><b>Origine dei dati.</b> Catalogo › Origini dei dati › Aggiungi articoli › Feed di dati › Feed pianificato: incolla il link Meta (XML oppure CSV), aggiornamento ogni giorno, valuta EUR.</li>
        <li><b>Controllo.</b> Dopo il primo caricamento Commerce Manager mostra gli articoli e gli eventuali errori: confrontali con il controllo qualità qui sopra.</li>
        <li><b>Campagna.</b> In Gestione inserzioni crea una campagna con il catalogo (inserzioni per l'inventario auto) collegata alla Pagina Facebook del salone.</li>
        <li><b>Rate nelle inserzioni.</b> Se nel testo di un'inserzione scrivi una rata o un tasso, è pubblicità del credito: servono l'esempio rappresentativo completo e la categoria speciale "Credito" di Meta. Il catalogo di Skovo non contiene rate.</li></ol></section>`;
  }

  document.addEventListener("submit", async e => {
    if (e.target.id !== "f-negozio") return;
    e.preventDefault();
    const el = document.getElementById("e-negozio"); el.hidden = true;
    try {
      S.dati = await api("/api/gestionale/pubblicita", {method: "PUT", body: {codice_negozio: e.target.querySelector("#codice_negozio_pub").value.trim()}});
      if (G.dati && G.dati.salone) G.dati.salone.codice_negozio = S.dati.codice_negozio;
      S.at = Date.now(); toast("Codice negozio salvato"); render(); carica(true);
    } catch (x) { el.textContent = x.message; el.hidden = false; }
  });
  return {
    tabs: [["pubblicita", "Pubblicità"]],
    vista(tab) { return tab === "pubblicita" ? vista() : null; },
    aggiorna() { S.at = 0; }
  };
})();
window.GSA = GSA;
