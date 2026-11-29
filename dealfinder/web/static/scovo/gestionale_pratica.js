/* Pratica completa del gestionale (29/11, decisione del cliente 00:27): dalla scheda dell'auto venduta
   "Contratto e documenti" apre una finestra con i dati del contratto (acquirente, prezzo, caparra, permuta, consegna,
   garanzia), il contratto in PDF, la firma (elettronica se attiva, altrimenti a mano con la scansione), la fattura
   elettronica (regime del margine o IVA ordinaria), i documenti dell'auto e il promemoria del passaggio di proprietà.
   Si carica DOPO gestionale.js e ne usa le funzioni (G, api, esc, toast, render, carica, auto, AZIONI, $dlg, campo,
   eur, scarica): gestionale.js chiama GSP solo dalla riga dell'auto ("aggancio pratica").
   Dati personali: restano nella finestra e nelle chiamate al server, mai in localStorage né in console. */
"use strict";

const GSP = (() => {
  const S = {id: null, d: null, anteprima: null};
  const PAG = [["", "Scegli"], ["bonifico", "Bonifico"], ["contanti", "Contanti (nei limiti di legge)"], ["assegno", "Assegno"], ["assegno_circolare", "Assegno circolare"], ["carta", "Carta"], ["finanziamento", "Finanziamento"], ["misto", "Misto (scrivi nelle note)"]];
  const FIRMA = {inviato: ["Inviato alla firma", "warn"], firmato: ["Firmato", "good"], rifiutato: ["Rifiutato", "bad"], scaduto: ["Scaduto", "bad"], annullato: ["Annullato", ""]};
  const SDI = {inviata: ["Inviata allo SDI", "warn"], consegnata: ["Consegnata", "good"], mancata_consegna: ["Emessa: nel cassetto fiscale del cliente", "good"], scartata: ["Scartata dallo SDI", "bad"], rifiutata: ["Rifiutata", "bad"], da_inviare: ["Da inviare", ""]};
  const dataIt = s => s ? String(s).slice(0, 10).split("-").reverse().join("/") : "";
  const kb = n => n > 1048576 ? (n / 1048576).toFixed(1).replace(".", ",") + " MB" : Math.max(1, Math.round(n / 1024)) + " KB";
  const sel = (id, lista, v) => `<select id="${id}" name="${id}">${lista.map(([k, t]) => `<option value="${k}" ${String(v ?? "") === k ? "selected" : ""}>${t}</option>`).join("")}</select>`;
  const tag = (m, k) => m[k] ? `<span class="gs-tag ${m[k][1]}">${m[k][0]}</span>` : "";

  function riga(a) {
    if (a.stato === "bozza") return "";
    return `<div class="gsp-riga"><button class="gs-btn small${a.stato === "venduta" ? " main" : ""}" data-act="gsp-apri" data-id="${a.id}">${a.stato === "venduta" ? "Contratto e documenti" : "Prepara contratto"}</button></div>`;
  }

  async function apri(id) {
    S.id = Number(id); S.anteprima = null;
    try { S.d = await api(`/api/gestionale/auto/${S.id}/pratica`); } catch (e) { toast(e.message); return; }
    disegna();
    if (!$dlg.open) $dlg.showModal();
  }

  function passi(d) {
    const docs = d.documenti.filter(x => x.attuale), ha = t => docs.some(x => x.tipo === t);
    const p = [["Dati", !!(d.pratica.acquirente.cognome || d.pratica.acquirente.denominazione)], ["Contratto", ha("contratto")],
               ["Firma", d.firma.stato === "firmato"], ["Fattura", ha("fattura_xml")], ["Passaggio", false]];
    return `<ol class="gsp-passi">${p.map(([t, ok], i) => `<li class="${ok ? "ok" : ""}"><b>${ok ? "✓" : i + 1}</b>${t}</li>`).join("")}</ol>`;
  }

  function vistaSalone(s) {
    const c = (l, k, x) => campo(l, "gsps-" + k, s[k], x);
    return `<details class="gsp-box" ${s.salvato && s.piva ? "" : "open"}><summary><b>Dati del salone</b> <small>${s.salvato && s.piva ? esc(s.ragione_sociale || "") + " · P.IVA " + esc(s.piva) : "da completare: servono per contratto e fattura"}</small></summary>
      <div class="gs-form">
        ${c("Ragione sociale", "ragione_sociale", {wide: true, attr: 'maxlength="80"'})}
        ${c("Partita IVA", "piva", {attr: 'inputmode="numeric" maxlength="13"'})}
        ${c("Codice fiscale", "codice_fiscale", {nota: "se diverso dalla P.IVA", attr: 'maxlength="16" autocapitalize="characters"'})}
        ${c("Indirizzo della sede", "indirizzo", {attr: 'maxlength="60"'})}${c("Civico", "civico", {attr: 'maxlength="8"'})}
        ${c("CAP", "cap", {attr: 'inputmode="numeric" maxlength="5"'})}${c("Comune", "comune", {attr: 'maxlength="60"'})}
        ${c("Provincia", "provincia", {attr: 'maxlength="2" autocapitalize="characters"'})}${c("PEC", "pec", {attr: 'type="email" maxlength="120"'})}
        ${c("Legale rappresentante", "legale_rappresentante", {wide: true, attr: 'maxlength="80"'})}
        ${c("Chi firma: nome", "nome_firma", {attr: 'maxlength="60"'})}${c("Chi firma: cognome", "cognome_firma", {attr: 'maxlength="60"'})}
        ${c("Chi firma: email", "email_firma", {nota: "riceve il link di firma", attr: 'type="email" maxlength="120"'})}${c("Chi firma: telefono", "telefono_firma", {nota: "per il codice SMS", attr: 'inputmode="tel" maxlength="20"'})}
        ${campo("Prossimo numero di fattura", "gsps-fattura_prossimo", "", {nota: "solo se continui la numerazione del tuo programma", attr: 'inputmode="numeric" placeholder="automatico"'})}
      </div><div class="gs-acts"><button type="button" class="gs-btn" data-act="gsp-salone">Salva i dati del salone</button></div></details>`;
  }

  function vistaForm(d) {
    const c = d.pratica.contratto, a = d.pratica.acquirente, p = d.pratica.permuta, au = d.auto, az = a.tipo === "azienda";
    const ca = (l, k, x) => campo(l, "gspa-" + k, a[k], x), cc = (l, k, v, x) => campo(l, "gspc-" + k, v, x);
    return `<section class="gsp-box"><h3>Acquirente</h3>
      <div class="gsp-seg" role="radiogroup" aria-label="Tipo di acquirente">
        <label><input type="radio" name="gspa-tipo" value="privato" ${az ? "" : "checked"}> Privato</label>
        <label><input type="radio" name="gspa-tipo" value="azienda" ${az ? "checked" : ""}> Azienda / partita IVA</label></div>
      <div class="gs-form">
        ${az ? ca("Ragione sociale", "denominazione", {wide: true, attr: 'maxlength="80"'}) : ""}
        ${ca(az ? "Rappresentante: nome" : "Nome", "nome", {attr: 'maxlength="60" autocomplete="off"'})}${ca(az ? "Rappresentante: cognome" : "Cognome", "cognome", {attr: 'maxlength="60" autocomplete="off"'})}
        ${ca("Codice fiscale", "codice_fiscale", {attr: 'maxlength="16" autocapitalize="characters" spellcheck="false" autocomplete="off"'})}
        ${az ? ca("Partita IVA", "piva", {attr: 'inputmode="numeric" maxlength="13"'}) : ""}
        ${ca(az ? "Sede: indirizzo" : "Residenza: indirizzo", "indirizzo", {attr: 'maxlength="60" autocomplete="off"'})}${ca("Civico", "civico", {attr: 'maxlength="8"'})}
        ${ca("CAP", "cap", {attr: 'inputmode="numeric" maxlength="5"'})}${ca("Comune", "comune", {attr: 'maxlength="60"'})}
        ${ca("Provincia", "provincia", {attr: 'maxlength="2" autocapitalize="characters"'})}
        ${az ? "" : ca("Documento", "documento_tipo", {attr: 'maxlength="40" placeholder="carta d\'identità, patente…"'})}
        ${az ? "" : ca("Numero del documento", "documento_numero", {attr: 'maxlength="30" autocomplete="off"'})}
        ${az ? "" : ca("Rilasciato da", "documento_rilasciato_da", {attr: 'maxlength="80"'})}
        ${az ? "" : ca("Scadenza", "documento_scadenza", {attr: 'type="date"'})}
        ${ca("Email", "email", {nota: "per la firma elettronica", attr: 'type="email" maxlength="120" autocomplete="off"'})}${ca("Telefono", "telefono", {nota: "per il codice SMS", attr: 'inputmode="tel" maxlength="20" autocomplete="off"'})}
        ${az ? ca("Codice destinatario SDI", "codice_destinatario", {attr: 'maxlength="7" autocapitalize="characters"'}) + ca("PEC", "pec", {attr: 'type="email" maxlength="120"'}) : ""}
      </div></section>
      <section class="gsp-box"><h3>Auto</h3><p class="gs-note">${esc([au.marca, au.modello, au.versione].filter(Boolean).join(" "))}${au.anno ? " · " + au.anno : ""}. La targa va solo nei documenti tra le parti, mai negli annunci.</p>
      <div class="gs-form">
        ${cc("Telaio (VIN)", "telaio", d.pratica.telaio || au.telaio, {attr: 'maxlength="17" autocapitalize="characters" spellcheck="false"'})}
        ${cc("Targa", "targa", d.pratica.targa || au.targa, {attr: 'maxlength="9" autocapitalize="characters" spellcheck="false"'})}
        ${cc("Km alla consegna", "km", c.km ?? au.km, {attr: 'inputmode="numeric"'})}
        ${cc("Prima immatricolazione", "immatricolazione", c.immatricolazione, {attr: 'maxlength="20" placeholder="mm/aaaa"'})}
      </div></section>
      <section class="gsp-box"><h3>Vendita</h3><div class="gs-form">
        ${cc("Prezzo €", "prezzo", c.prezzo ?? au.prezzo, {attr: 'inputmode="decimal" required'})}
        ${cc("Caparra o acconto €", "caparra", c.caparra, {attr: 'inputmode="decimal"'})}
        <label class="gs-f">Che cos'è la somma versata${sel("gspc-caparra_tipo", [["acconto", "Acconto sul prezzo"], ["confirmatoria", "Caparra confirmatoria (art. 1385 c.c.)"]], c.caparra_tipo)}</label>
        <label class="gs-f">Pagamento del saldo${sel("gspc-pagamento", PAG, c.pagamento)}</label>
        ${cc("Note sul pagamento", "pagamento_note", c.pagamento_note, {wide: true, attr: 'maxlength="200" placeholder="es. finanziamento con…"'})}
        ${cc("Data del contratto", "data_contratto", c.data_contratto, {attr: 'type="date"'})}
        ${cc("Data di consegna", "data_consegna", c.data_consegna, {attr: 'type="date"'})}
        ${cc("Luogo di consegna", "luogo_consegna", c.luogo_consegna, {wide: true, nota: "vuoto = sede del salone", attr: 'maxlength="120"'})}
      </div>
      <label class="gs-check gsp-perm"><input type="checkbox" id="gspp-presente" ${p.presente ? "checked" : ""}> C'è un'auto in permuta</label>
      <div class="gs-form" id="gsp-permuta" ${p.presente ? "" : "hidden"}>
        ${campo("Marca", "gspp-marca", p.marca, {attr: 'maxlength="60"'})}${campo("Modello", "gspp-modello", p.modello, {attr: 'maxlength="80"'})}
        ${campo("Targa", "gspp-targa", p.targa, {attr: 'maxlength="9" autocapitalize="characters"'})}${campo("Telaio", "gspp-telaio", p.telaio, {attr: 'maxlength="17" autocapitalize="characters"'})}
        ${campo("Km", "gspp-km", p.km, {attr: 'inputmode="numeric"'})}${campo("Valore concordato €", "gspp-valore", p.valore, {attr: 'inputmode="decimal"'})}
      </div></section>
      <section class="gsp-box"><h3>Garanzia, passaggio e clausole</h3><div class="gs-form">
        <label class="gs-f">Garanzia legale <small>24 mesi; per l'usato riducibile per iscritto fino a 12</small>${sel("gspc-garanzia_mesi", [["24", "24 mesi"], ["18", "18 mesi"], ["12", "12 mesi (riduzione da approvare per iscritto)"]], String(c.garanzia_mesi || 24))}</label>
        <label class="gs-f">Spese del passaggio a carico di${sel("gspc-passaggio_carico", [["acquirente", "Acquirente"], ["venditore", "Venditore"]], c.passaggio_carico || "acquirente")}</label>
        ${cc("Difetti e particolarità segnalati", "stato_note", c.stato_note, {wide: true, attr: 'maxlength="1500" placeholder="es. graffio sul paraurti posteriore, pneumatici al 50%"'})}
        <label class="gs-f wide">Altri accordi <small>finiscono nel contratto così come li scrivi</small><textarea id="gspc-clausole_extra" maxlength="3000">${esc(c.clausole_extra || "")}</textarea></label>
        ${az ? cc("Foro competente", "foro", c.foro, {nota: "solo tra aziende; vuoto = comune del salone", attr: 'maxlength="60"'}) : ""}
      </div></section>
      <section class="gsp-box"><h3>Fattura</h3>
        <div class="gsp-seg gsp-seg-col" role="radiogroup" aria-label="Regime della fattura">
          <label><input type="radio" name="gspc-regime" value="margine" ${c.regime !== "ordinaria" ? "checked" : ""}> <span><b>Regime del margine</b><small>Auto comprata da un privato. In fattura niente IVA: «${esc(d.fattura.dicitura_margine)}», natura N5.</small></span></label>
          <label><input type="radio" name="gspc-regime" value="ordinaria" ${c.regime === "ordinaria" ? "checked" : ""}> <span><b>IVA ordinaria 22%</b><small>Auto comprata con fattura e IVA esposta. Il prezzo del contratto è IVA inclusa.</small></span></label>
        </div><p class="gs-note">${esc(d.nota_fiscale)}</p></section>`;
  }

  function vistaAzioni(d) {
    const f = d.firma, ft = d.fattura, fo = d.fornitori, docs = d.documenti.filter(x => x.attuale);
    const ha = t => docs.find(x => x.tipo === t);
    const mc = d.mancano.contratto, mf = d.mancano.fattura;
    const contratto = ha("contratto"), firmato = ha("contratto_firmato"), xml = ha("fattura_xml");
    const bloccoFirma = !contratto ? `<p class="gs-note">Prima prepara il contratto.</p>`
      : f.stato === "firmato" ? `<p class="gs-note">Contratto firmato${f.provider === "mano" ? " a mano (scansione caricata)" : " elettronicamente"}.</p>`
      : fo.firma ? (f.stato === "inviato"
          ? `<p class="gs-note">Venditore e acquirente hanno ricevuto il link di firma via email (codice via SMS o email).</p><div class="gs-acts"><button type="button" class="gs-btn" data-act="gsp-firma-aggiorna">Aggiorna lo stato</button></div>`
          : `<div class="gs-acts"><button type="button" class="gs-btn main" data-act="gsp-firma">Invia alla firma elettronica</button></div><p class="gs-note">Arriva un'email a te e all'acquirente; si firma con un codice via SMS (o email se manca il telefono).</p>`)
        : `<p class="gs-note">Firma elettronica non attiva: scarica il contratto, firmatelo a mano e carica qui la scansione.</p>`;
    const caricaScan = contratto && f.stato !== "firmato" ? `<label class="gs-btn small gsp-file">Carica il contratto firmato<input type="file" id="gsp-scan" accept="application/pdf,image/jpeg,image/png" hidden></label>` : "";
    const bloccoSdi = !xml ? "" : ft.sdi_stato ? `<div class="gs-acts">${tag(SDI, ft.sdi_stato)}${["inviata"].includes(ft.sdi_stato) ? `<button type="button" class="gs-btn small" data-act="gsp-sdi-aggiorna">Aggiorna l'esito</button>` : ""}</div>`
      : fo.sdi ? `<div class="gs-acts"><button type="button" class="gs-btn main" data-act="gsp-sdi">Invia allo SDI</button></div>`
      : `<p class="gs-note">Invio diretto non attivo: scarica l'XML e caricalo nel tuo programma di fatturazione (o mandalo al commercialista).</p>`;
    return `<section class="gsp-box gsp-step"><h3>1 · Contratto ${contratto ? `<span class="gs-tag good">Pronto${d.pratica.contratto_numero ? " · n. " + d.pratica.contratto_numero : ""}</span>` : ""}</h3>
        ${mc.length ? `<p class="gsp-manca">Manca: ${esc(mc.join(", "))}</p>` : ""}
        <div class="gs-acts"><button type="button" class="gs-btn${contratto ? "" : " main"}" data-act="gsp-contratto" ${mc.length || ["firmato", "inviato"].includes(f.stato) ? "disabled" : ""}>${contratto ? "Rifai il contratto" : "Prepara il contratto"}</button>
        ${contratto ? `<button type="button" class="gs-btn" data-act="gsp-vedi" data-d="${contratto.id}">Anteprima</button><button type="button" class="gs-btn" data-act="gsp-scarica" data-d="${contratto.id}" data-n="${esc(contratto.nome)}">Scarica PDF</button>` : ""}</div>
        <p class="gs-note gsp-legale">${esc(d.nota_legale)}</p></section>
      <section class="gsp-box gsp-step"><h3>2 · Firma ${tag(FIRMA, f.stato)}</h3>${bloccoFirma}<div class="gs-acts">${caricaScan}${firmato ? `<button type="button" class="gs-btn small" data-act="gsp-scarica" data-d="${firmato.id}" data-n="${esc(firmato.nome)}">Scarica il firmato</button>` : ""}</div></section>
      <section class="gsp-box gsp-step"><h3>3 · Fattura elettronica ${xml ? `<span class="gs-tag good">n. ${ft.numero}/${ft.anno} · ${ft.regime === "ordinaria" ? "IVA 22%" : "margine"}</span>` : ""}</h3>
        ${mf.length ? `<p class="gsp-manca">Manca: ${esc(mf.join(", "))}</p>` : ""}
        <div class="gs-acts"><button type="button" class="gs-btn${xml ? "" : " main"}" data-act="gsp-fattura" ${mf.length || ["inviata", "consegnata", "mancata_consegna"].includes(ft.sdi_stato) ? "disabled" : ""}>${xml ? "Rifai l'XML" : "Prepara la fattura (XML)"}</button>
        ${xml ? `<button type="button" class="gs-btn" data-act="gsp-scarica" data-d="${xml.id}" data-n="${esc(xml.nome)}">Scarica XML</button>` : ""}</div>${bloccoSdi}</section>`;
  }

  function vistaDocumenti(d) {
    if (!d.documenti.length) return `<section class="gsp-box"><h3>Documenti dell'auto</h3><p class="gs-note">Ancora nessun documento. Qui trovi contratto, contratto firmato, fattura XML e ricevuta SDI.</p></section>`;
    return `<section class="gsp-box"><h3>Documenti dell'auto</h3><ul class="gsp-docs">${d.documenti.map(x => `<li class="${x.attuale ? "" : "old"}">
      <span><b>${esc(x.titolo)}</b><small>${esc(x.nome)} · ${kb(x.byte)} · ${dataIt(x.creato)}${x.attuale ? "" : " · versione precedente"}</small></span>
      <span class="gs-acts">${x.mime === "application/pdf" ? `<button type="button" class="gs-btn small" data-act="gsp-vedi" data-d="${x.id}">Apri</button>` : ""}<button type="button" class="gs-btn small" data-act="gsp-scarica" data-d="${x.id}" data-n="${esc(x.nome)}">Scarica</button></span></li>`).join("")}</ul></section>`;
  }

  function vistaPassaggio(d) {
    const p = d.passaggio, i = p.ipt;
    return `<section class="gsp-box"><h3>Promemoria passaggio di proprietà</h3>
      <ol class="gsp-todo">${p.passi.map(x => `<li>${esc(x)}</li>`).join("")}</ol>
      <table class="gsp-costi"><tbody>${p.fissi.map(x => `<tr><td>${esc(x.voce)}</td><td>${eur2(x.importo)}</td></tr>`).join("")}
        <tr class="sub"><td>Costi fissi</td><td>${eur2(p.totale_fissi)}</td></tr>
        <tr><td>IPT ${i.kw ? `(${esc(i.formula)})` : ""}</td><td>${i.importo ? eur2(i.importo) : "—"}</td></tr>
        <tr class="tot"><td>Totale indicativo a carico ${p.a_carico === "venditore" ? "del venditore" : "dell'acquirente"}</td><td>${p.totale ? eur2(p.totale) : "—"}</td></tr></tbody></table>
      <div class="gs-form gsp-ipt">${campo("Potenza kW", "gspi-kw", i.kw ?? d.auto.potenza_kw ?? "", {attr: 'inputmode="numeric"'})}${campo("Maggiorazione della provincia %", "gspi-m", i.maggiorazione_pct, {nota: "da 0 a 30", attr: 'inputmode="decimal"'})}</div>
      <div class="gs-acts"><button type="button" class="gs-btn small" data-act="gsp-ipt">Ricalcola l'IPT</button></div>
      <p class="gs-note">${esc(i.nota)} ${esc(p.nota)}</p></section>`;
  }
  const eur2 = n => (Number(n) || 0).toLocaleString("it-IT", {minimumFractionDigits: 2, maximumFractionDigits: 2}) + " €";

  function disegna() {
    const d = S.d;
    $dlg.innerHTML = `<form id="gsp-f" class="gsp" data-id="${S.id}">
      <header><h2 id="gs-dlg-t">Contratto e documenti</h2><button type="button" class="gs-x" data-act="chiudi" aria-label="Chiudi">✕</button></header>
      <div class="body">
        <p class="gs-note gsp-auto">${esc([d.auto.marca, d.auto.modello].filter(Boolean).join(" "))}${d.auto.venduta_il ? " · venduta il " + dataIt(d.auto.venduta_il) : ""}</p>
        ${passi(d)}
        ${d.pratica.dati_illeggibili ? `<p class="gsp-manca">I dati dell'acquirente salvati prima non sono più leggibili: riscrivili e salva.</p>` : ""}
        ${S.anteprima ? `<section class="gsp-box gsp-prev"><h3>Anteprima <button type="button" class="gs-btn small" data-act="gsp-chiudi-prev">Chiudi l'anteprima</button></h3><iframe title="Anteprima del documento" src="${S.anteprima}#toolbar=0&view=FitH"></iframe></section>` : ""}
        <div class="gsp-griglia"><div class="gsp-col">${vistaAzioni(d)}${vistaDocumenti(d)}${vistaPassaggio(d)}</div>
        <div class="gsp-col">${vistaSalone(d.salone)}${vistaForm(d)}</div></div>
        <p class="gs-err" id="e-gsp" role="alert" hidden></p></div>
      <footer><button type="button" class="gs-btn" data-act="chiudi">Chiudi</button><button class="gs-btn main" type="submit">Salva i dati</button></footer></form>`;
  }

  /* ---------- lettura del modulo ---------- */
  const v = id => { const el = document.getElementById(id); return el ? (el.type === "checkbox" ? el.checked : el.value.trim()) : undefined; };
  const radio = n => { const el = document.querySelector(`input[name="${n}"]:checked`); return el ? el.value : undefined; };
  function valoriPratica() {
    const a = {tipo: radio("gspa-tipo") || "privato"};
    ["nome", "cognome", "denominazione", "codice_fiscale", "piva", "indirizzo", "civico", "cap", "comune", "provincia", "documento_tipo", "documento_numero", "documento_rilasciato_da", "documento_scadenza", "email", "telefono", "codice_destinatario", "pec"]
      .forEach(k => { const x = v("gspa-" + k); if (x !== undefined) a[k] = x; });
    const p = {presente: v("gspp-presente")};
    ["marca", "modello", "targa", "telaio", "km", "valore"].forEach(k => { p[k] = v("gspp-" + k); });
    const out = {acquirente: a, permuta: p, auto: {telaio: v("gspc-telaio"), targa: v("gspc-targa"), km: v("gspc-km"), immatricolazione: v("gspc-immatricolazione")}, regime: radio("gspc-regime")};
    ["prezzo", "caparra", "caparra_tipo", "pagamento", "pagamento_note", "data_contratto", "data_consegna", "luogo_consegna", "garanzia_mesi", "passaggio_carico", "stato_note", "clausole_extra", "foro"]
      .forEach(k => { const x = v("gspc-" + k); if (x !== undefined) out[k] = x; });
    out.ipt_maggiorazione = v("gspi-m");
    return out;
  }
  function errore(msg) { const el = document.getElementById("e-gsp"); if (el) { el.textContent = msg; el.hidden = !msg; if (msg) el.scrollIntoView({block: "nearest"}); } else if (msg) toast(msg); }
  async function passo(el, url, msgOk, conSalva) {
    el.disabled = true; errore("");
    try {
      if (conSalva) S.d = await api(`/api/gestionale/auto/${S.id}/pratica`, {method: "PUT", body: valoriPratica()});
      S.d = await api(url, {method: "POST"});
      disegna(); if (msgOk) toast(msgOk);
    } catch (e) { errore(e.message); el.disabled = false; }
  }
  async function blob(id) { return api(`/api/gestionale/pratica/documento/${id}`, {blob: true}); }

  Object.assign(AZIONI, {
    "gsp-apri"(el) { apri(el.dataset.id); },
    async "gsp-salone"(el) {
      el.disabled = true; errore("");
      const b = {};
      ["ragione_sociale", "piva", "codice_fiscale", "indirizzo", "civico", "cap", "comune", "provincia", "pec", "legale_rappresentante", "nome_firma", "cognome_firma", "email_firma", "telefono_firma", "fattura_prossimo"].forEach(k => { b[k] = v("gsps-" + k); });
      try { await api("/api/gestionale/pratica/salone", {method: "PUT", body: b}); S.d = await api(`/api/gestionale/auto/${S.id}/pratica`); disegna(); toast("Dati del salone salvati"); }
      catch (e) { errore(e.message); el.disabled = false; }
    },
    "gsp-contratto"(el) { return passo(el, `/api/gestionale/auto/${S.id}/pratica/contratto`, "Contratto pronto", true); },
    "gsp-firma"(el) { if (confirm("Invio il contratto alla firma? Venditore e acquirente ricevono un'email.")) return passo(el, `/api/gestionale/auto/${S.id}/pratica/firma`, "Inviato alla firma"); },
    "gsp-firma-aggiorna"(el) { return passo(el, `/api/gestionale/auto/${S.id}/pratica/firma/aggiorna`); },
    "gsp-fattura"(el) { return passo(el, `/api/gestionale/auto/${S.id}/pratica/fattura`, "Fattura pronta", true); },
    "gsp-sdi"(el) { if (confirm("Invio la fattura allo SDI? Dopo l'invio non si può più cambiare.")) return passo(el, `/api/gestionale/auto/${S.id}/pratica/fattura/invia`, "Fattura inviata"); },
    "gsp-sdi-aggiorna"(el) { return passo(el, `/api/gestionale/auto/${S.id}/pratica/fattura/aggiorna`); },
    "gsp-scarica"(el) { scarica(`/api/gestionale/pratica/documento/${el.dataset.d}`, el.dataset.n || "documento"); },
    async "gsp-vedi"(el) {
      try { if (S.anteprima) URL.revokeObjectURL(S.anteprima); S.anteprima = URL.createObjectURL(await blob(el.dataset.d)); disegna(); document.querySelector(".gsp-prev").scrollIntoView({block: "start"}); }
      catch (e) { errore(e.message); }
    },
    "gsp-chiudi-prev"() { if (S.anteprima) URL.revokeObjectURL(S.anteprima); S.anteprima = null; disegna(); },
    async "gsp-ipt"() {
      try { S.d.passaggio = await api(`/api/gestionale/pratica/ipt?kw=${encodeURIComponent(v("gspi-kw") || "")}&maggiorazione=${encodeURIComponent(v("gspi-m") || "")}&carico=${encodeURIComponent(v("gspc-passaggio_carico") || "acquirente")}`); disegna(); }
      catch (e) { errore(e.message); }
    }
  });

  document.addEventListener("submit", async e => {
    if (e.target.id !== "gsp-f") return;
    e.preventDefault();
    errore("");
    try { S.d = await api(`/api/gestionale/auto/${S.id}/pratica`, {method: "PUT", body: valoriPratica()}); disegna(); toast("Dati salvati"); }
    catch (err) { errore(err.message); }
  });
  document.addEventListener("change", async e => {
    const t = e.target;
    if (t.id === "gspp-presente") { const b = document.getElementById("gsp-permuta"); if (b) b.hidden = !t.checked; }
    if (t.name === "gspa-tipo") {           // cambia i campi dell'acquirente senza perdere quello già scritto
      const {acquirente, permuta, auto: au, regime, ...resto} = valoriPratica(), pr = S.d.pratica;
      pr.acquirente = {...acquirente, tipo: t.value}; pr.permuta = permuta; pr.targa = au.targa; pr.telaio = au.telaio;
      Object.assign(pr.contratto, resto, {km: au.km, immatricolazione: au.immatricolazione, regime});
      disegna();
    }
    if (t.id === "gsp-scan" && t.files.length) {
      const f = t.files[0];
      if (f.size > 8e6) { errore("File troppo grande: al massimo 8 MB"); return; }
      const url = await new Promise((ok, ko) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = ko; r.readAsDataURL(f); });
      try { S.d = await api(`/api/gestionale/auto/${S.id}/pratica/firmato`, {method: "POST", body: {file: url}}); disegna(); toast("Contratto firmato salvato"); }
      catch (err) { errore(err.message); }
    }
  });
  $dlg.addEventListener("close", () => { if (S.anteprima) { URL.revokeObjectURL(S.anteprima); S.anteprima = null; } S.d = null; });

  return {riga, apri};
})();
window.GSP = GSP;
