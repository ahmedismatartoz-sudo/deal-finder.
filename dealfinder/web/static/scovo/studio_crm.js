/* Skovo Studio, modulo CRM (studio_crm.py): schede "Clienti" (trattative, scheda del cliente, contatto nuovo con il
   WhatsApp di benvenuto) e "Fatture" (emesse e ricevute, scadenzario, XML dei fornitori, pagata, solleciti).
   Tutti i dati del server passano da esc() (testo) o sicuro() (link); i messaggi non partono mai da soli: i link WhatsApp li prepara il server. */
"use strict";
(function () {
  const St = window.Studio;
  if (!St) return;
  const {api, esc, eur2, toast, finestra, chiudi, linkHtml, mem} = St;
  const L = x => Array.isArray(x) ? x : [];
  const linkOk = u => /^(https?:\/\/|mailto:|tel:|\/(?![\/\\]))/i.test(String(u ?? "").trim());  /* ondata4-sicurezza: anche "/\\sito.it" (il browser lo apre come //sito.it) */
  const sicuro = u => linkOk(u) ? esc(String(u).trim()) : "#";
  const id = x => encodeURIComponent(x);
  const STATI = {nuovo: "Nuovo", in_corso: "In corso", preventivo: "Preventivo", vinto: "Vinto", perso: "Perso"};
  const FONTI = {telefono: "Telefono", whatsapp: "WhatsApp", email: "Email", portale: "Portale", salone: "In salone", sito: "Sito", altro: "Altro"};
  const FILTRI_T = [["aperte", "Aperte"], ["da_richiamare", "Da richiamare"], ["scadute", "Passi scaduti"], ["vinto", "Vinte"], ["perso", "Perse"], ["tutte", "Tutte"]];
  const FILTRI_F = [["tutte", "Tutte"], ["da_pagare", "Da pagare"], ["da_incassare", "Da incassare"], ["scadute", "Scadute"],
                    ["ricevute", "Ricevute"], ["emesse", "Emesse"], ["differenze", "Differenze ordini"], ["pagate", "Pagate"]];
  const TAG_F = {pagata: "verde", scaduta: "urg", da_pagare: "", da_incassare: "aperto"};
  /* date ISO del server -> 12/12/2026 e 15:30 (senza fusi del telefono) */
  const giorno = s => { const t = String(s ?? ""); return /^\d{4}-\d{2}-\d{2}/.test(t) ? `${t.slice(8, 10)}/${t.slice(5, 7)}/${t.slice(0, 4)}` : ""; };
  const ora = s => { const t = String(s ?? ""); return /T\d{2}:\d{2}/.test(t) ? t.slice(11, 16) : ""; };
  const quando = s => [giorno(s), ora(s)].filter(Boolean).join(" ");
  const campo = (nome, et, val, tipo = "text", largo) =>
    `<label class="st-campo ${largo ? "largo" : ""}">${esc(et)}<input name="${esc(nome)}" type="${esc(tipo)}" value="${esc(val ?? "")}" ${tipo === "number" ? 'inputmode="decimal" step="any"' : ""}></label>`;
  const scelta = (nome, et, voci, val) => `<label class="st-campo">${esc(et)}<select name="${esc(nome)}">${voci.map(([k, l]) =>
    `<option value="${esc(k)}" ${k === val ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>`;
  const datiForm = f => { const o = {}; new FormData(f).forEach((v, k) => { if (typeof v === "string" && v.trim() !== "") o[k] = v.trim(); }); return o; };
  const chip = (attr, k, l, attivo, n) => `<button class="st-chip" data-${attr}="${esc(k)}" aria-pressed="${attivo === k}">${esc(l)}${n ? ` (${esc(n)})` : ""}</button>`;
  function links(out) {
    const ls = [];
    if (out && linkOk(out.whatsapp)) ls.push({tipo: "whatsapp", url: out.whatsapp});
    if (out && linkOk(out.email)) ls.push({tipo: "email", url: out.email});
    return linkHtml(ls);
  }
  function messaggioPronto(out) {
    if (!out) return "";
    return `${out.testo ? `<p class="crm-msg">${esc(out.testo)}</p>` : ""}${links(out)}${out.manca ? `<p class="st-vuoto">${esc(out.manca)}.</p>` : ""}`;
  }
  async function scarica(path, nome) {
    try {
      const blob = await api(path, {blob: true});
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = nome;
      document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    } catch (e) { toast(e.message); }
  }

  /* ---------- scheda Clienti ---------- */
  function rigaTrattativa(t) {
    const cosa = t.auto || t.interesse || "";
    const passo = t.prossimo_passo ? String(t.prossimo_passo) + (t.prossimo_il ? " · " + quando(t.prossimo_il) : "") : "";   /* testo: esc() sotto */
    return `<div class="st-riga st-click" data-crm-cliente="${esc(t.cliente_id)}"><div class="t"><b>${esc(t.cliente || "Cliente")}</b>
      <small>${esc([cosa, t.fonte_nome].filter(Boolean).join(" · "))}</small>
      ${passo ? `<small>${t.passo_scaduto ? '<span class="st-tag urg">in ritardo</span> ' : ""}${esc(passo)}</small>` : ""}
      ${t.richiamare_entro ? `<small><span class="st-tag urg">richiamare entro ${esc(quando(t.richiamare_entro))}</span></small>` : ""}</div>
      <div class="n"><span class="st-tag ${t.stato === "vinto" ? "verde" : t.stato === "nuovo" ? "urg" : ""}">${esc(STATI[t.stato] || t.stato || "")}</span>
      ${t.valore ? `<br><small>${eur2(t.valore)}</small>` : ""}</div></div>`;
  }
  async function tabClienti() {
    const f = mem.get("crm.filtro") || "aperte", testo = mem.get("crm.testo") || "";
    const d = (await api(`/api/studio/crm/trattative?stato=${id(f)}${testo ? "&testo=" + id(testo) : ""}`)) || {};
    const c = d.conteggi || {}, tt = L(d.trattative);
    const aperte = (c.nuovo || 0) + (c.in_corso || 0) + (c.preventivo || 0);
    const nessuno = !aperte && !c.vinto && !c.perso && !testo;               /* comodo-primo-uso: niente quattro "0" il primo giorno */
    return `<div class="st-card"><h2>Clienti e trattative</h2>${nessuno ? "" : `<div class="st-num">
        <div><b>${esc(aperte)}</b><small>aperte</small></div><div><b>${esc(c.nuovo || 0)}</b><small>nuove</small></div>
        <div><b>${esc(c.preventivo || 0)}</b><small>preventivi</small></div><div><b>${esc(c.vinto || 0)}</b><small>vinte</small></div></div>`}
      <div class="st-azioni"><button class="st-btn" data-crm-az="nuovo">+ È arrivato un cliente</button></div>
      <div class="st-azioni">${FILTRI_T.map(([k, l]) => chip("crm-filtro", k, l, f)).join("")}</div>
      <form class="st-form" id="crm-cerca" autocomplete="off">${campo("testo", "Cerca cliente o auto", testo)}
        <div class="st-campo"><span>&nbsp;</span><button class="st-btn leggero" type="submit">Cerca</button></div></form>
      ${tt.length ? tt.map(rigaTrattativa).join("") : `<p class="st-vuoto">${aperte || c.vinto || testo ? "Nessuna trattativa qui." : "Nessun cliente ancora. Quando entra qualcuno in salone o ti chiama, tocca «+ È arrivato un cliente» o di' «È passato Marco Bianchi, cerca una Golf diesel»."}</p>`}</div>`;
  }
  function finestraContatto() {
    finestra("È arrivato un cliente", `<form class="st-form" id="crm-contatto" autocomplete="off">
      ${campo("nome", "Nome")}${campo("telefono", "Telefono", "", "tel")}${campo("email", "Email", "", "email")}
      ${scelta("fonte", "Da dove", Object.entries(FONTI), "salone")}
      ${campo("auto", "Auto dello stock (marca, modello o targa)")}${campo("interesse", "Oppure cosa cerca")}
      ${scelta("tipo", "Vuole", [["acquisto", "comprare"], ["vendita", "vendere / permutare"], ["officina", "officina"], ["altro", "altro"]], "acquisto")}
      ${campo("prossimo_passo", "Prossimo passo")}${campo("quando", "Quando", "", "datetime-local")}
      ${campo("note", "Note", "", "text", true)}
      <div class="st-campo largo"><button class="st-btn" type="submit">Salva e prepara il benvenuto</button></div></form><div id="crm-out" role="status"></div>`);
  }
  async function apriCliente(cid) {
    const d = (await api(`/api/studio/crm/clienti/${id(cid)}`)) || {};
    const c = d.cliente || {};
    const tt = L(d.trattative);
    const trattHtml = tt.map(t => `<div class="crm-tratt"><p><b>${esc(t.auto || t.interesse || "Trattativa")}</b> · ${esc(t.fonte_nome || "")}
        <span class="st-tag ${t.stato === "vinto" ? "verde" : t.stato === "nuovo" ? "urg" : ""}">${esc(STATI[t.stato] || t.stato || "")}</span>
        ${t.valore ? " · " + eur2(t.valore) : ""}<br><small>${t.prossimo_passo ? esc(t.prossimo_passo) + (t.prossimo_il ? " · " + esc(quando(t.prossimo_il)) : "") : "Nessun passo fissato"}</small></p>
      ${["nuovo", "in_corso", "preventivo"].includes(t.stato) ? `<div class="st-azioni">
        ${["in_corso", "preventivo", "vinto", "perso"].filter(s => s !== t.stato).map(s => `<button class="st-btn pic leggero" data-crm-tstato="${esc(s)}" data-crm-t="${esc(t.id)}" data-crm-c="${esc(c.id)}">${esc(STATI[s])}</button>`).join("")}
        ${!t.richiamato_il ? `<button class="st-btn pic" data-crm-richiamato="${esc(t.id)}" data-crm-c="${esc(c.id)}">Richiamato</button>` : ""}
        ${t.prossimo_passo ? `<button class="st-btn pic leggero" data-crm-fatto="${esc(t.id)}" data-crm-c="${esc(c.id)}">Passo fatto</button>` : ""}</div>
      <form class="st-form crm-passo" data-crm-t="${esc(t.id)}" data-crm-c="${esc(c.id)}" autocomplete="off">${campo("prossimo_passo", "Prossimo passo")}${campo("quando", "Quando", "", "datetime-local")}
        <div class="st-campo"><span>&nbsp;</span><button class="st-btn leggero" type="submit">Fissa</button></div></form>` : ""}</div>`).join("");
    const fat = L(d.fatture).map(f => `<tr class="st-click" data-crm-fattura="${esc(f.id)}"><td>${esc(f.numero)}<br><small>${esc(giorno(f.data))}</small></td>
      <td class="n">${eur2(f.totale)}</td><td class="n"><span class="st-tag ${TAG_F[f.stato] || ""}">${esc(f.stato_nome || "")}</span></td></tr>`).join("");
    const auto = L(d.auto).map(a => `<li>${esc(a.auto || "Auto")} · ${esc(a.come || "")}${a.prezzo ? " · " + eur2(a.prezzo) : ""}</li>`).join("");
    const storico = L(d.storico).slice(0, 40).map(s => `<li><small>${esc(quando(s.quando) || giorno(s.quando))} · ${esc(s.tipo)}</small><br>${esc(s.testo || "")}</li>`).join("");
    const corpo = `<p><b>${esc(c.nome || "")}</b>${c.telefono ? ` · <a href="${sicuro("tel:" + c.telefono)}">${esc(c.telefono)}</a>` : ""}${c.email ? " · " + esc(c.email) : ""}
        ${d.da_incassare ? `<br><span class="st-tag ${d.fatture_scadute ? "urg" : ""}">Da incassare ${eur2(d.da_incassare)}</span>` : ""}</p>
      ${linkOk(d.whatsapp) ? `<div class="st-azioni"><a class="st-btn pic wa" href="${sicuro(d.whatsapp)}" target="_blank" rel="noopener">Apri WhatsApp</a></div>` : ""}
      <h3>Trattative</h3>${trattHtml || '<p class="st-vuoto">Nessuna trattativa.</p>'}
      <form class="st-form" id="crm-nota" data-crm-c="${esc(c.id)}" autocomplete="off">${campo("nota", "Nota", "", "text", true)}
        <div class="st-campo"><button class="st-btn leggero" type="submit">Aggiungi nota</button></div></form>
      <form class="st-form" id="crm-messaggio" data-crm-c="${esc(c.id)}" autocomplete="off">${campo("testo", "Messaggio al cliente", "", "text", true)}
        <div class="st-campo"><button class="st-btn leggero" type="submit">Prepara</button></div></form><div id="crm-cli-out" role="status"></div>
      ${auto ? `<h3>Auto</h3><ul class="crm-lista">${auto}</ul>` : ""}
      ${fat ? `<h3>Fatture</h3><table class="st-tab">${fat}</table>` : ""}
      ${L(d.lavori).length ? `<h3>Officina</h3><ul class="crm-lista">${L(d.lavori).map(l => `<li>#${esc(l.numero)} · ${esc(l.descrizione || "")} <small>${esc([l.marca, l.modello, l.targa].filter(Boolean).join(" "))}</small></li>`).join("")}</ul>` : ""}
      <h3>Storico</h3>${storico ? `<ul class="crm-lista">${storico}</ul>` : '<p class="st-vuoto">Ancora niente.</p>'}`;
    finestra(c.nome || "Cliente", corpo);
  }

  /* ---------- scheda Fatture ---------- */
  function rigaFattura(f) {
    const verso = f.direzione === "emessa" ? "↗" : "↙";
    return `<tr class="st-click" data-crm-fattura="${esc(f.id)}"><td>${esc(verso)} ${esc(f.controparte || "")}<br><small>${esc(f.tipo_nome || "")} ${esc(f.numero)} · ${esc(giorno(f.data))}
        ${f.differenze ? ` <span class="st-tag urg">${esc(f.differenze)} differenze</span>` : ""}</small></td>
      <td class="n">${eur2(f.totale)}${f.pagata || Math.abs(Number(f.totale) - Number(f.residuo)) < 0.01 ? "" : `<br><small>resta ${eur2(f.residuo)}</small>`}</td>
      <td class="n"><span class="st-tag ${TAG_F[f.stato] || ""}">${esc(f.stato_nome || "")}</span><br><small>${f.scadenza && !f.pagata ? esc(giorno(f.scadenza)) : ""}</small></td></tr>`;
  }
  async function tabFatture() {
    const f = mem.get("crm.ffiltro") || "tutte", per = mem.get("crm.periodo") || "settimana", chi = mem.get("crm.chi") || "";
    const [d, sc] = (await Promise.all([api(`/api/studio/crm/fatture?filtro=${id(f)}${chi ? "&fornitore=" + id(chi) : ""}`),
                                       api(`/api/studio/crm/scadenze?periodo=${id(per)}`)])).map(x => x || {});
    const pg = sc.da_pagare || {}, inc = sc.da_incassare || {}, ff = L(d.fatture);
    return `<div class="st-card"><h2>Scadenze ${esc(sc.periodo || "")}</h2>
        <div class="st-azioni">${[["settimana", "Settimana"], ["mese", "Mese"], ["30_giorni", "30 giorni"]].map(([k, l]) => chip("crm-periodo", k, l, per)).join("")}</div>
        <div class="st-num"><div><b>${eur2(pg.totale)}</b><small>da pagare${pg.scaduto ? ` (scaduto ${eur2(pg.scaduto)})` : ""}</small></div>
        <div><b>${eur2(inc.totale)}</b><small>da incassare${inc.scaduto ? ` (scaduto ${eur2(inc.scaduto)})` : ""}</small></div>
        <div><b>${eur2(sc.saldo)}</b><small>saldo</small></div></div></div>
      <div class="st-card"><h2>Fatture</h2>
        <div class="st-azioni"><label class="st-btn">Carica fattura XML / p7m<input type="file" id="crm-xml" accept=".xml,.p7m,.XML,.P7M,application/xml,text/xml,application/pkcs7-mime" hidden></label>
          <button class="st-btn leggero" data-crm-az="manuale">+ Fattura a mano</button>
          <button class="st-btn leggero" data-crm-az="solleciti">Solleciti ai clienti</button>
          <button class="st-btn leggero" data-crm-az="scarica-ricevute">Scarica dal programma fatture</button></div>
        <div class="st-azioni">${FILTRI_F.map(([k, l]) => chip("crm-ffiltro", k, l, f)).join("")}</div>
        <form class="st-form" id="crm-fcerca" autocomplete="off">${campo("chi", "Fornitore o cliente", chi)}
          <div class="st-campo"><span>&nbsp;</span><button class="st-btn leggero" type="submit">Cerca</button></div></form>
        <p class="st-vuoto">Da pagare ${eur2(d.da_pagare)} · da incassare ${eur2(d.da_incassare)}</p><div id="crm-f-out" role="status"></div>
        ${ff.length ? `<table class="st-tab"><tr><th>Fattura</th><th class="n">Totale</th><th class="n">Stato</th></tr>${ff.map(rigaFattura).join("")}</table>`
          : '<p class="st-vuoto">Nessuna fattura qui.</p>'}</div>`;
  }
  /* testo semplice: chi lo mette nella pagina lo passa da esc() */
  function fraseDiff(x) {
    const d = String(x.descrizione ?? "");
    if (x.tipo === "prezzo") return d + ": ordinato " + eur2(x.ordinato) + ", fatturato " + eur2(x.fatturato);
    if (x.tipo === "quantita") return d + ": " + String(x.in_piu ?? "") + " in più dell'ordine";
    return d + ": non risulta ordinato";
  }
  async function apriFattura(fid) {
    const f = ((await api(`/api/studio/crm/fatture/${id(fid)}`)) || {}).fattura || {};
    const ctl = f.controllo || {};
    const rate = L(f.scadenze).map((r, i) => `<tr><td>${esc(giorno(r.data))}${r.modalita ? `<br><small>${esc(r.modalita)}${r.iban ? " · " + esc(r.iban) : ""}</small>` : ""}</td>
      <td class="n">${eur2(r.importo)}</td><td class="n">${r.pagata ? '<span class="st-tag verde">pagata</span>'
        : `<button class="st-btn pic leggero" data-crm-pagata="${esc(f.id)}" data-crm-rata="${esc(i)}">${f.direzione === "emessa" ? "Incassata" : "Pagata"}</button>`}</td></tr>`).join("");
    const righe = L(f.righe).slice(0, 200).map(r => `<tr><td>${esc(r.descrizione || "")}${r.codice ? `<br><small>${esc(r.codice)}</small>` : ""}</td>
      <td class="n">${esc(r.quantita ?? "")}</td><td class="n">${eur2(r.prezzo_totale)}</td><td class="n">${r.natura ? esc(r.natura) : esc(r.aliquota ?? "") + "%"}</td></tr>`).join("");
    const diff = L(ctl.differenze), anom = L(ctl.anomalie).concat(L(ctl.avvertenze));
    const corpo = `<p><b>${esc(f.controparte || "")}</b> · ${esc(f.tipo_nome || "")} ${esc(f.numero || "")} del ${esc(giorno(f.data))}<br>
        <span class="st-tag ${TAG_F[f.stato] || ""}">${esc(f.stato_nome || "")}</span>${f.giorni_ritardo ? ` · ${esc(f.giorni_ritardo)} giorni di ritardo` : ""}
        ${f.ordine_id ? ` · ordine ${esc(f.ordine_id)}` : ""}${f.scheda ? ` · scheda ${esc(f.scheda)}` : ""}</p>
      <table class="st-tab"><tr><td>Imponibile</td><td class="n">${eur2(f.imponibile)}</td></tr><tr><td>IVA</td><td class="n">${eur2(f.iva)}</td></tr>
        ${f.ritenuta ? `<tr><td>Ritenuta</td><td class="n">${eur2(f.ritenuta)}</td></tr>` : ""}
        <tr><td><b>Totale</b></td><td class="n"><b>${eur2(f.totale)}</b></td></tr><tr><td>Da ${f.direzione === "emessa" ? "incassare" : "pagare"}</td><td class="n">${eur2(f.netto)}</td></tr></table>
      ${diff.length ? `<h3>Differenze con gli ordini</h3><ul class="crm-lista">${diff.map(x => `<li><span class="st-tag urg">${esc(x.tipo === "non_ordinato" ? "non ordinato" : x.tipo)}</span> ${esc(fraseDiff(x))}</li>`).join("")}</ul>` : ""}
      ${anom.length ? `<h3>Da controllare</h3><ul class="crm-lista">${anom.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      <h3>Scadenze</h3><table class="st-tab">${rate}</table>
      ${righe ? `<h3>Righe</h3><table class="st-tab"><tr><th>Descrizione</th><th class="n">Q.tà</th><th class="n">Importo</th><th class="n">IVA</th></tr>${righe}</table>` : ""}
      <div class="st-azioni">${f.direzione === "emessa" && !f.pagata ? `<button class="st-btn" data-crm-sollecito="${esc(f.id)}">Prepara sollecito</button>` : ""}
        ${f.pagata ? `<button class="st-btn pic leggero" data-crm-nonpagata="${esc(f.id)}">Rimetti da pagare</button>` : `<button class="st-btn ok" data-crm-pagata="${esc(f.id)}">${f.direzione === "emessa" ? "Incassata tutta" : "Pagata tutta"}</button>`}
        ${f.scarica ? `<button class="st-btn leggero" data-crm-xmlfile="${esc(f.id)}">Scarica XML</button>` : ""}</div><div id="crm-fat-out" role="status"></div>`;
    finestra(`Fattura ${f.numero || ""}`, corpo);
  }
  function finestraManuale() {
    finestra("Fattura a mano", `<form class="st-form" id="crm-fattura" autocomplete="off">
      ${scelta("direzione", "Fattura", [["ricevuta", "ricevuta da un fornitore"], ["emessa", "emessa a un cliente"]], "ricevuta")}
      ${campo("controparte", "Fornitore o cliente")}${campo("numero", "Numero")}${campo("data", "Data", "", "date")}
      ${campo("imponibile", "Imponibile €", "", "number")}${campo("aliquota", "IVA %", 22, "number")}${campo("totale", "Totale € (se non dai l'imponibile)", "", "number")}
      ${campo("scadenza", "Scadenza", "", "date")}${campo("descrizione", "Descrizione", "", "text", true)}
      <div class="st-campo largo"><button class="st-btn" type="submit">Salva</button></div></form><div id="crm-man-out" role="status"></div>`);
  }
  async function caricaXml(file) {
    const box = document.getElementById("crm-f-out");
    if (box) box.textContent = "Leggo la fattura…";
    try {
      const o = (await api("/api/studio/crm/fatture/xml", {method: "POST", raw: file})) || {};
      const imp = L(o.importate);
      let html = imp.map(x => `<p><b>${esc(x.tipo_nome || "Fattura")} ${esc(x.numero)}</b> di ${esc(x.controparte || "")}: ${eur2(x.totale)}
        ${L(x.differenze).length ? `<br><span class="st-tag urg">${esc(L(x.differenze).length)} differenze con gli ordini</span> ${L(x.differenze).slice(0, 3).map(d => esc(fraseDiff(d))).join("; ")}` : ""}
        ${L(x.anomalie).length ? `<br><small>Da controllare: ${L(x.anomalie).slice(0, 3).map(esc).join("; ")}</small>` : ""}</p>`).join("");
      if (!imp.length) html = `<p>${esc(o.motivo || o.errore || "Fattura non caricata")}</p>`;
      html += L(o.avvertenze).map(a => `<p class="st-tag urg">${esc(a)}</p>`).join("");
      await St.rendiTab();
      const b2 = document.getElementById("crm-f-out"); if (b2) b2.innerHTML = html;
      toast(imp.length ? "Fattura caricata" : (o.motivo || "Fattura già presente"));
    } catch (e) { const b2 = document.getElementById("crm-f-out"); if (b2) b2.textContent = e.message; toast(e.message); }
  }

  /* ---------- eventi (solo i nostri data-crm-*: i tasti di studio.js hanno i loro) ---------- */
  document.addEventListener("click", async e => {
    const t = e.target.closest("[data-crm-az], [data-crm-filtro], [data-crm-ffiltro], [data-crm-periodo], [data-crm-cliente], [data-crm-fattura], " +
                                "[data-crm-tstato], [data-crm-richiamato], [data-crm-fatto], [data-crm-pagata], [data-crm-pagata-si], [data-crm-nonpagata], " +
                                "[data-crm-sollecito], [data-crm-xmlfile]");
    if (!t) return;
    const ds = t.dataset;
    if (t.dataset.crmOccupato) return;                         /* un tocco alla volta */
    t.dataset.crmOccupato = "1";
    try {
      if (ds.crmAz === "nuovo") return finestraContatto();
      if (ds.crmAz === "manuale") return finestraManuale();
      if (ds.crmAz === "solleciti") {
        const o = (await api("/api/studio/crm/scadenze?periodo=oggi")) || {};
        const el = L((o.da_incassare || {}).elenco).filter(x => x.scaduta);
        return finestra("Solleciti", el.length ? `<p>Fatture dei clienti scadute: tocca per preparare il messaggio.</p>${el.map(x =>
          `<div class="st-riga"><div class="t"><b>${esc(x.controparte || "Cliente")}</b><small>Fattura ${esc(x.numero)} · ${esc(x.giorni_ritardo)} giorni</small></div>
          <div class="n">${eur2(x.importo)}<br><button class="st-btn pic" data-crm-sollecito="${esc(x.fattura_id)}">Sollecito</button></div></div>`).join("")}<div id="crm-fat-out"></div>`
          : '<p class="st-vuoto">Nessuna fattura scaduta: tutti in regola.</p>');
      }
      if (ds.crmAz === "scarica-ricevute") {
        const o = (await api("/api/studio/crm/fatture/scarica", {method: "POST", body: {}})) || {};
        toast(o.ok === false ? (o.errore || "Scarico non riuscito") : `${L(o.nuove).length} fatture nuove`); return St.rendiTab();
      }
      if (ds.crmFiltro) { mem.set("crm.filtro", ds.crmFiltro); return St.rendiTab(); }
      if (ds.crmFfiltro) { mem.set("crm.ffiltro", ds.crmFfiltro); return St.rendiTab(); }
      if (ds.crmPeriodo) { mem.set("crm.periodo", ds.crmPeriodo); return St.rendiTab(); }
      if (ds.crmCliente) return apriCliente(ds.crmCliente);
      if (ds.crmFattura) return apriFattura(ds.crmFattura);
      if (ds.crmTstato || ds.crmRichiamato || ds.crmFatto) {
        const tid = ds.crmT || ds.crmRichiamato || ds.crmFatto;
        const body = ds.crmTstato ? {stato: ds.crmTstato} : ds.crmRichiamato ? {richiamato: true} : {fatto: true};
        const o = (await api(`/api/studio/crm/trattative/${id(tid)}`, {body})) || {};
        if (o.suggerimento) toast(o.suggerimento.charAt(0).toUpperCase() + o.suggerimento.slice(1));
        await apriCliente(ds.crmC); return St.rendiTab();
      }
      /* pagata: il tasto chiede e basta; segna solo "Sì" (un doppio tocco non paga per sbaglio) */
      if (ds.crmPagata) {
        const box = document.getElementById("crm-fat-out");
        if (box) box.innerHTML = `<p>Confermi? <button class="st-btn ok pic" data-crm-pagata-si="${esc(ds.crmPagata)}" ${ds.crmRata != null ? `data-crm-rata="${esc(ds.crmRata)}"` : ""}>Sì</button></p>`;
        return;
      }
      if (ds.crmPagataSi || ds.crmNonpagata) {
        const fid = ds.crmPagataSi || ds.crmNonpagata;
        const body = ds.crmNonpagata ? {pagata: false} : (ds.crmRata != null ? {rata: Number(ds.crmRata)} : {});
        await api(`/api/studio/crm/fatture/${id(fid)}/pagata`, {body});
        toast("Fatto"); await apriFattura(fid); return St.rendiTab();
      }
      if (ds.crmSollecito) {
        const o = (await api(`/api/studio/crm/fatture/${id(ds.crmSollecito)}/sollecito`, {body: {}})) || {};
        const box = document.getElementById("crm-fat-out");
        if (box) box.innerHTML = messaggioPronto(o); else finestra("Sollecito", messaggioPronto(o));
        return;
      }
      if (ds.crmXmlfile) return scarica(`/api/studio/crm/fatture/${id(ds.crmXmlfile)}/xml`, "fattura.xml");
    } catch (err) { toast(err.message); }
    finally { delete t.dataset.crmOccupato; }
  });
  document.addEventListener("submit", async e => {
    const f = e.target;
    if (!f || !(f.id || "").startsWith("crm-") && !f.classList.contains("crm-passo")) return;
    e.preventDefault();
    if (f.dataset.crmInvio) return;
    f.dataset.crmInvio = "1";
    try {
      const a = datiForm(f);
      if (a.quando) a.quando = a.quando.replace("T", " ");
      if (f.id === "crm-cerca") { mem.set("crm.testo", a.testo || ""); return St.rendiTab(); }
      if (f.id === "crm-fcerca") { mem.set("crm.chi", a.chi || ""); return St.rendiTab(); }
      if (f.id === "crm-contatto") {
        const o = (await api("/api/studio/crm/contatti", {body: a})) || {};
        const box = document.getElementById("crm-out");
        if (box) box.innerHTML = `<p><b>${esc(o.cliente || "")}</b> salvato${o.gia_in_corso ? " (trattativa già aperta: aggiornata)" : ""}.
          ${o.nota ? `<br><small>${esc(o.nota)}</small>` : ""}${o.richiamare_entro ? `<br><small>Da richiamare entro ${esc(o.richiamare_entro)}</small>` : ""}</p>${messaggioPronto(o)}`;
        f.reset(); return St.rendiTab();
      }
      if (f.classList.contains("crm-passo")) {
        await api(`/api/studio/crm/trattative/${id(f.dataset.crmT)}`, {body: a});
        toast("Passo fissato"); await apriCliente(f.dataset.crmC); return St.rendiTab();
      }
      if (f.id === "crm-nota") { await api(`/api/studio/crm/clienti/${id(f.dataset.crmC)}/nota`, {body: a}); toast("Nota salvata"); return apriCliente(f.dataset.crmC); }
      if (f.id === "crm-messaggio") {
        const o = (await api(`/api/studio/crm/clienti/${id(f.dataset.crmC)}/messaggio`, {body: a})) || {};
        const box = document.getElementById("crm-cli-out"); if (box) box.innerHTML = messaggioPronto(o); return;
      }
      if (f.id === "crm-fattura") {
        const o = (await api("/api/studio/crm/fatture", {body: a})) || {};
        chiudi(); toast(`Fattura ${o.fattura && o.fattura.numero ? o.fattura.numero : ""} salvata`); return St.rendiTab();
      }
    } catch (err) { toast(err.message); }
    finally { delete f.dataset.crmInvio; }
  });
  document.addEventListener("change", e => {
    if (e.target && e.target.id === "crm-xml" && e.target.files && e.target.files[0]) { caricaXml(e.target.files[0]); e.target.value = ""; }
  });
  const stile = document.createElement("style");
  stile.textContent = ".crm-msg{white-space:pre-wrap;overflow-wrap:anywhere;background:var(--fill);padding:10px 12px;border-radius:12px}" +
    ".crm-lista{padding-left:18px;margin:4px 0;overflow-wrap:anywhere}.crm-lista li{margin:4px 0}" +
    ".crm-tratt{border-top:1px solid var(--fill);padding-top:6px;margin-top:6px}";
  document.head.appendChild(stile);
  St.registraTab("crm", "Clienti", tabClienti);
  St.registraTab("fatture", "Fatture", tabFatture);
})();
