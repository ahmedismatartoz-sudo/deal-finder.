/* Canali del gestionale (28/11, decisioni del cliente 20:17, 20:24, 20:34). Si carica DOPO gestionale.js e ne usa le
   funzioni (G, api, esc, toast, render, carica, auto, AZIONI, mem, $dlg): gestionale.js chiama GSC solo da pochi
   agganci (riga dell'auto, scheda, salone, scheda "Canali").

   - Un solo pulsante per auto, "Pubblica": finestra con i 7 canali (caselle, preferiti ricordati), stato per canale,
     controllo dei dati obbligatori, "Pubblica sui selezionati". L'estensione Chrome di Skovo apre una scheda per
     portale, una dopo l'altra, e COMPILA il modulo: il clic su "Pubblica" lo fa sempre il commerciante. Poi
     l'estensione riconosce la pagina di conferma e salva qui il link (stato "Pubblicato").
   - Prezzo cambiato = "Da aggiornare", venduta = "Da togliere", con il link dell'annuncio a un clic.
   - 12/12: prezzo cambiato: l'estensione apre la pagina di modifica dell'annuncio, mette il prezzo nuovo e salva
     (un annuncio alla volta, mai dalle 22 alle 8, tetto al giorno per portale). Per ogni portale: "aggiornato da solo",
     "si aggiorna da solo" oppure "da fare a mano" con il link (captcha, accesso, pagina diversa) e "Riprova".
   - "Venduta / Togli ovunque": l'estensione apre ogni annuncio e lo toglie (unica eccezione alla regola "mai clic",
     solo per togliere annunci del commerciante su sua richiesta); avanzamento per portale.
   - Annuncio sparito da un portale: "Venduta?" e coda "togli dagli altri" dopo 10 minuti ("Non era venduta").
   - Pagina "Canali": portali collegati sì/no (lo vede l'estensione dai pulsanti del portale, senza credenziali),
     auto pubblicate, installazione dell'estensione e guida.
   Il gestionale parla con l'estensione solo con window.postMessage sulla stessa origine (ponte.js). */
"use strict";

const GSC = (() => {
  const CANALI = [
    {id: "subito", nome: "Subito"}, {id: "autoscout24", nome: "AutoScout24"}, {id: "facebook", nome: "Facebook Marketplace"},
    {id: "automobile", nome: "Automobile.it"}, {id: "autosupermarket", nome: "Autosupermarket.it"},
    {id: "mobilede", nome: "mobile.de", nota: "vendita all'estero: testo in tedesco e inglese"},
    {id: "google", nome: "Google", automatico: true, nota: "automatico: feed del gestionale"}];
  const PORTALI = CANALI.filter(c => !c.automatico);
  const nome = id => (CANALI.find(c => c.id === id) || {nome: id}).nome;
  const STATI = {
    da_pubblicare: ["Da pubblicare", ""], compilato: ["Compilato, in attesa del tuo clic", "warn"], pubblicato: ["Pubblicato", "good"],
    da_aggiornare: ["Da aggiornare (prezzo cambiato)", "warn"], da_togliere: ["Da togliere (venduta)", "bad"], tolto: ["Tolto", ""],
    automatico: ["Automatico: nel feed", "good"], fuori_feed: ["Fuori dal feed", ""]};
  const CHROME_STORE = null;          // link del Chrome Web Store quando l'estensione sarà pubblicata lì
  const ZIP = "/gestionale/estensione.zip";
  const CARROZZ = [["citycar", "City car"], ["berlina", "Berlina"], ["station wagon", "Station wagon"], ["suv", "SUV / fuoristrada"], ["monovolume", "Monovolume"], ["coupe", "Coupé"], ["cabrio", "Cabrio"], ["pick-up", "Pick-up"], ["furgone", "Furgone"]];
  const MESI = ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", "Luglio", "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"].map((m, i) => [String(i + 1), m]);
  const E = {ext: null, ultimo: null, segui: 0};       // ext: estensione (versione, portali, accessi)

  /* ---------- estensione: ponte con postMessage ---------- */
  const DA_EST = "skovo-estensione", A_EST = "skovo-gestionale";
  const attese = {};
  const allEstensione = msg => window.postMessage({skovo: A_EST, ...msg}, location.origin);
  window.addEventListener("message", e => {
    if (e.source !== window || e.origin !== location.origin || !e.data || e.data.skovo !== DA_EST) return;
    const m = e.data;
    if (m.tipo === "pronta") {
      const prima = !!E.ext;
      E.ext = {versione: String(m.versione || ""), accessi: m.accessi || {}};
      if (!prima) mandaCiao();
      if (G.dati && !$dlg.open && (!prima || G.tab === "canali")) render();
    } else if (m.tipo === "esito" && attese[m.richiesta]) { attese[m.richiesta](m); delete attese[m.richiesta]; }
  });
  function chiedi(msg) {
    const richiesta = Date.now() + "-" + Math.random().toString(36).slice(2, 8);
    const p = new Promise(ok => { attese[richiesta] = ok; setTimeout(() => ok({ok: false, errore: "L'estensione non ha risposto: ricarica la pagina"}), 8000); });
    allEstensione({...msg, richiesta});
    return p;
  }
  /* ad ogni caricamento dei dati: chiave per la coda "togli dagli altri" e annunci pubblicati (per riconoscerli) */
  function mandaCiao() {
    const x = G.dati && G.dati.estensione;
    allEstensione(x ? {tipo: "ciao", chiave: x.chiave, annunci: x.annunci} : {tipo: "ciao"});
  }
  setInterval(() => { if (G.dati && G.dati !== E.ultimo) { E.ultimo = G.dati; mandaCiao(); } }, 1500);
  allEstensione({tipo: "ciao"});
  /* dopo una compilazione o un "togli": si ricaricano gli stati per un po', per vedere l'avanzamento */
  function segui(secondi) {
    E.segui = Date.now() + secondi * 1000;
    const giro = () => { if (Date.now() > E.segui) return; if (!$dlg.open) carica(true); setTimeout(giro, 4000); };
    setTimeout(giro, 3000);
  }

  /* ---------- prezzo sui portali (12/12) ---------- */
  /* da fare a mano: il portale ha chiesto un intervento (captcha, accesso...) o qui non c'è l'estensione */
  const PREZZI_DA = [1, 1, 0];          // versione dell'estensione che aggiorna i prezzi da sola
  const extPrezzi = () => {
    if (!E.ext) return false;
    const v = E.ext.versione.split(".").map(Number);
    for (let i = 0; i < 3; i++) { if ((v[i] || 0) !== PREZZI_DA[i]) return (v[i] || 0) > PREZZI_DA[i]; }
    return true;
  };
  const manoPrezzo = c => !!c && c.stato === "da_aggiornare" && (!extPrezzi() || ((c.prezzo || {}).stato === "a_mano"));
  function testoPrezzo(c) {
    const pr = c && c.prezzo;
    if (!pr) return "";
    if (c.stato === "da_aggiornare" && !E.ext) return "Da fare a mano: estensione non installata in questo browser";
    if (c.stato === "da_aggiornare" && !extPrezzi()) return "Da fare a mano: aggiorna l'estensione Skovo (versione 1.1) per farlo da solo";
    return pr.testo || "";
  }

  /* ---------- riga dell'auto ---------- */
  const assoluto = u => new URL(u, location.origin).href;
  function chip(p, c) {
    const [t, cls] = STATI[c.stato] || [c.stato, ""];
    const corto = {compilato: "da confermare", da_aggiornare: "da aggiornare", da_togliere: "da togliere", pubblicato: "✓", tolto: "tolto", automatico: "✓"}[c.stato];
    return `<span class="gs-tag ${cls}" title="${esc(nome(p))}: ${esc(t)}">${esc(nome(p).replace(" Marketplace", ""))} ${esc(corto || "")}</span>`;
  }
  function riga(a) {
    const can = a.canali || {};
    const attivi = Object.entries(can).filter(([p, c]) => !["da_pubblicare", "fuori_feed"].includes(c.stato) && !(c.stato === "tolto" && a.stato !== "venduta"));
    const daTogliere = PORTALI.filter(p => (can[p.id] || {}).stato === "da_togliere");
    let avviso = "";
    if (a.togli_in_coda && a.stato !== "venduta") {
      /* 29/11: avviso del "togli ovunque" automatico, con i minuti che restano per dire "Non era venduta" */
      avviso = `<div class="gsc-avv warn" data-gsc="coda" role="status"><span><b>${esc(a.modello || a.titolo)}</b>: sembra venduta su ${esc(nome(a.togli_da))}, ${a.togli_tra_min ? `la togliamo da tutti tra ${a.togli_tra_min} ${a.togli_tra_min === 1 ? "minuto" : "minuti"}` : "la stiamo togliendo da tutti i portali"}</span>
        <button class="gs-btn small" data-act="gsc-annulla" data-id="${a.id}">Non era venduta</button></div>`;
    } else if (a.sparita_il && a.stato === "in_vendita") {
      avviso = `<div class="gsc-avv warn" data-gsc="venduta">Venduta? L'annuncio non c'è più su ${esc(nome(a.togli_da))}.
        <button class="gs-btn small main" data-act="gsc-togli" data-id="${a.id}">Sì, togli ovunque</button>
        <button class="gs-btn small" data-act="gsc-annulla" data-id="${a.id}">Non era venduta</button></div>`;
    }
    const link = daTogliere.length ? `<div class="gsc-avv bad">Da togliere: ${daTogliere.map(p => `<a href="${esc(can[p.id].url || "#")}" target="_blank" rel="noopener">${esc(p.nome)}</a>`).join(" · ")}
        <button class="gs-btn small danger" data-act="gsc-togli" data-id="${a.id}">Togli ovunque</button></div>` : "";
    const agg = PORTALI.filter(p => (can[p.id] || {}).stato === "da_aggiornare");
    const aMano = agg.filter(p => manoPrezzo(can[p.id]));
    const daSolo = agg.filter(p => !manoPrezzo(can[p.id]));
    const aggiorna = agg.length ? `<div class="gsc-avv warn" data-gsc="prezzo">Prezzo cambiato.${daSolo.length ? ` Si aggiorna da solo su ${daSolo.map(p => esc(p.nome)).join(", ")}.` : ""}
        ${aMano.length ? ` Da fare a mano: ${aMano.map(p => `<a href="${esc(can[p.id].url || "#")}" target="_blank" rel="noopener" title="${esc(((can[p.id] || {}).prezzo || {}).testo || "")}">${esc(p.nome)}</a>`).join(" · ")}
        ${extPrezzi() ? `<button class="gs-btn small" data-act="gsc-riprova" data-id="${a.id}">Riprova</button>` : ""}` : ""}</div>` : "";
    const pubblicati = PORTALI.some(p => ["pubblicato", "da_aggiornare"].includes((can[p.id] || {}).stato));
    const bottoni = a.stato === "in_vendita"
      ? `<button class="gs-btn small main" data-act="gsc-pubblica" data-id="${a.id}">Pubblica</button>${pubblicati ? `<button class="gs-btn small" data-act="gsc-togli" data-id="${a.id}">Venduta / Togli ovunque</button>` : ""}` : "";
    if (!bottoni && !attivi.length && !avviso && !link) return "";
    return `<div class="gsc-riga"><div class="gs-acts gsc-acts">${bottoni}${attivi.map(([p, c]) => chip(p, c)).join("")}</div>${avviso}${link}${aggiorna}</div>`;
  }

  /* ---------- finestra "Pubblica" ---------- */
  const preferiti = () => mem.get("canali.preferiti") || ["subito", "autoscout24", "facebook"];
  function apriPubblica(a, scelti) {
    scelti = scelti || preferiti();
    const can = a.canali || {};
    const righe = CANALI.map(c => {
      const st = can[c.id] || {stato: c.automatico ? "fuori_feed" : "da_pubblicare"};
      const [t, cls] = STATI[st.stato] || [st.stato, ""];
      const azioni = [];
      if (st.url) azioni.push(`<a class="gs-btn small" href="${esc(st.url)}" target="_blank" rel="noopener">Apri annuncio</a>`);
      if (st.stato === "da_aggiornare") azioni.push(`<button type="button" class="gs-btn small" data-act="gsc-stato" data-id="${a.id}" data-p="${c.id}" data-v="aggiornato">Fatto: aggiornato</button>`);
      if (st.stato === "da_aggiornare" && (st.prezzo || {}).stato === "a_mano" && extPrezzi()) azioni.push(`<button type="button" class="gs-btn small" data-act="gsc-riprova" data-id="${a.id}" data-p="${c.id}">Riprova da solo</button>`);
      const prezzo = testoPrezzo(st);
      if (st.stato === "da_togliere") azioni.push(`<button type="button" class="gs-btn small" data-act="gsc-stato" data-id="${a.id}" data-p="${c.id}" data-v="tolto">Fatto: tolto</button>`);
      if (st.stato === "compilato") azioni.push(`<button type="button" class="gs-btn small" data-act="gsc-link" data-id="${a.id}" data-p="${c.id}">Pubblicato? Incolla il link</button>`);
      const manca = c.automatico ? (a.google_manca || []).filter(x => !x.startsWith("codice negozio")) : (a.mancanti_canali || {})[c.id] || [];
      const casella = c.automatico ? `<span class="gsc-auto" aria-hidden="true">⟳</span>`
        : `<input type="checkbox" name="canale" value="${c.id}" ${scelti.includes(c.id) ? "checked" : ""} aria-label="${esc(c.nome)}">`;
      return `<li class="gsc-c" data-canale="${c.id}"><label>${casella}<span><b>${esc(c.nome)}</b>${c.nota ? `<small>${esc(c.nota)}</small>` : ""}
          ${manca.length && !c.automatico ? `<small class="gsc-manca">manca: ${esc(manca.join(", "))}</small>` : ""}
          ${c.automatico && st.stato !== "automatico" && manca.length ? `<small class="gsc-manca">per il feed manca: ${esc(manca.join(", "))}</small>` : ""}</span></label>
        <span class="gs-tag ${cls}">${esc(t)}</span>${prezzo ? `<small class="gsc-prezzo ${manoPrezzo(st) ? "bad" : ""}" data-gsc="prezzo-${c.id}">${esc(prezzo)}</small>` : ""}<span class="gsc-az">${azioni.join("")}</span></li>`;
    }).join("");
    $dlg.innerHTML = `<form id="gsc-f" data-id="${a.id}">
      <header><h2 id="gs-dlg-t">Pubblica: ${esc(a.titolo)}</h2><button type="button" class="gs-x" data-act="chiudi" aria-label="Chiudi">✕</button></header>
      <div class="body"><p class="gs-note" style="margin-top:0">Scegli dove. L'estensione Skovo apre una scheda per ogni portale, una dopo l'altra, e compila il modulo con i dati e le foto. Tu passi di scheda in scheda, controlli e premi <b>Pubblica</b>: da sola non pubblica niente.</p>
        <ul class="gsc-lista">${righe}</ul>
        <p class="gsc-avv bad" id="gsc-manca" role="alert" hidden></p>
        ${E.ext ? "" : `<p class="gsc-avv warn">Serve l'estensione Skovo per Chrome. <button type="button" class="gs-btn small" data-act="gsc-installa">Installa (1 minuto)</button></p>`}
      </div>
      <footer><button type="button" class="gs-btn" data-act="chiudi">Chiudi</button>
        <button type="button" class="gs-btn" data-act="modifica" data-id="${a.id}" id="gsc-modifica" hidden>Completa la scheda</button>
        <button type="submit" class="gs-btn main" id="gsc-via">Pubblica sui selezionati</button></footer></form>`;
    if (!$dlg.open) $dlg.showModal();
    controlla(a);
  }
  function selezionati() { return [...document.querySelectorAll("#gsc-f input[name=canale]:checked")].map(x => x.value); }
  /* controllo prima: dati obbligatori dei portali scelti (es. almeno 3 foto, km, prezzo) */
  function controlla(a) {
    const sel = selezionati();
    const manca = [...new Set(sel.flatMap(p => (a.mancanti_canali || {})[p] || []))];
    const el = document.getElementById("gsc-manca");
    if (!el) return [];
    el.hidden = !manca.length;
    el.textContent = manca.length ? `Prima di pubblicare completa la scheda: ${manca.join(", ")}.` : "";
    document.getElementById("gsc-modifica").hidden = !manca.length;
    document.getElementById("gsc-via").disabled = !sel.length || !!manca.length;
    return manca;
  }
  async function pubblicaSui(id, portali) {
    const a = auto(id);
    mem.set("canali.preferiti", portali);
    if (!E.ext) { guida(); return; }
    try {
      const r = await api(`/api/gestionale/auto/${id}/scheda_portale?portali=${encodeURIComponent(portali.join(","))}`);
      const scheda = {...r.scheda, foto: (r.scheda.foto || []).map(f => ({...f, url: assoluto(f.url)})),
                      ritorno: {...r.scheda.ritorno, url: assoluto(r.scheda.ritorno.url)}};
      const m = await chiedi({tipo: "compila", portali, scheda});
      if (!m.ok) { toast(m.errore || "Non riuscito"); return; }
      $dlg.close();
      toast(`Apro ${portali.map(nome).join(", ")}: controlla ogni scheda e premi tu Pubblica`);
      segui(600);
    } catch (e) { toast(e.message); }
    if (a) render();
  }

  /* ---------- vendita ---------- */
  async function togli(id) {
    const a = auto(id);
    if (a.stato !== "venduta" && typeof vendita === "function" && await vendita(id)) return;
    const pub = PORTALI.filter(p => ["pubblicato", "da_aggiornare", "da_togliere"].includes(((a.canali || {})[p.id] || {}).stato));
    if (!confirm(`Segno ${a.titolo} come venduta e la tolgo da ${pub.length ? pub.map(p => p.nome).join(", ") : "mini-sito e feed"}?`)) return;
    try {
      const r = await api(`/api/gestionale/auto/${id}/togli`, {method: "POST"});
      if (r.annunci.length && E.ext) {
        const m = await chiedi({tipo: "togli", annunci: r.annunci.map(x => ({...x, ritorno: assoluto(x.ritorno)}))});
        toast(m.ok ? `Tolgo l'auto da ${r.annunci.map(x => nome(x.portale)).join(", ")}: lo vedi qui sotto` : (m.errore || "Non riuscito"));
        segui(240);
      } else if (r.annunci.length) {
        toast("Senza l'estensione: togli gli annunci dai link qui sotto");
      } else toast("Auto venduta");
      carica();
    } catch (e) { toast(e.message); }
  }

  /* ---------- installazione e guida ---------- */
  function guida() {
    const passi = [
      ["Scarica l'estensione", `<a class="gs-btn small main" href="${ZIP}" download>Scarica estensione_chrome.zip</a> e aprilo: dentro c'è la cartella <b>estensione_chrome</b>.`, "scarica"],
      ["Apri le estensioni di Chrome", "Scrivi <b>chrome://extensions</b> nella barra degli indirizzi e premi Invio.", "indirizzo"],
      ["Accendi la modalità sviluppatore", "In alto a destra, l'interruttore <b>Modalità sviluppatore</b>.", "interruttore"],
      ["Carica l'estensione", "Premi <b>Carica estensione non pacchettizzata</b> e scegli la cartella estratta.", "carica"],
      ["Ricarica il gestionale", "Torna qui e ricarica la pagina: la scheda Canali dice “Estensione installata”.", "fatto"]];
    $dlg.innerHTML = `<form method="dialog"><header><h2 id="gs-dlg-t">Installa l'estensione Skovo per Chrome</h2><button type="button" class="gs-x" data-act="chiudi" aria-label="Chiudi">✕</button></header>
      <div class="body"><p><a class="gs-btn main" href="/estensione" target="_blank" rel="noopener">Apri la pagina di installazione</a> (semplice: un tasto, o 4 passi con le figure, e ti dice lei quando è installata).</p>${CHROME_STORE ? `<p><a class="gs-btn main" href="${CHROME_STORE}" target="_blank" rel="noopener">Installa dal Chrome Web Store</a> (un clic).</p>` : ""}
      <p>L'estensione compila i moduli dei portali nel tuo browser, dove sei già entrato con i tuoi account: la tua password non passa da Skovo e il clic su <b>Pubblica</b> lo fai sempre tu.</p>
      <ol class="gsc-passi">${passi.map(([t, d, img], i) => `<li><figure class="gsc-fig gsc-${img}" aria-hidden="true"><span>${i + 1}</span></figure><div><b>${t}</b><p>${d}</p></div></li>`).join("")}</ol></div>
      <footer><button type="button" class="gs-btn main" data-act="chiudi">Ho capito</button></footer></form>`;
    if (!$dlg.open) $dlg.showModal();
  }

  /* ---------- pagina "Canali" ---------- */
  function vista() {
    const d = G.dati, cont = d.canali || {}, acc = (E.ext && E.ext.accessi) || {}, imp = d.estensione || {};
    const quando = t => { const m = Math.round((Date.now() - t) / 60000); return m < 60 ? `${m} min fa` : m < 1440 ? `${Math.round(m / 60)} h fa` : `${Math.round(m / 1440)} g fa`; };
    const righe = CANALI.map(c => {
      const n = cont[c.id] || {};
      let coll;
      if (c.automatico) coll = d.salone ? `<span class="gs-tag good">Automatico</span>` : `<span class="gs-tag">Compila la scheda Salone</span>`;
      else if (!E.ext) coll = `<span class="gs-tag">Serve l'estensione</span>`;
      else if (acc[c.id]) coll = acc[c.id].loggato ? `<span class="gs-tag good">Collegato</span> <small>${quando(acc[c.id].quando)}</small>` : `<span class="gs-tag warn">Non sei entrato</span> <small>${quando(acc[c.id].quando)}</small>`;
      else coll = `<span class="gs-tag">Da verificare</span> <small>apri il portale una volta</small>`;
      const pubbl = c.automatico ? (n.automatico || 0) : (n.pubblicato || 0) + (n.da_aggiornare || 0) + (n.da_togliere || 0);
      const extra = [n.compilato ? `${n.compilato} in attesa del tuo clic` : "", n.da_aggiornare ? `${n.da_aggiornare} da aggiornare` : "", n.da_togliere ? `${n.da_togliere} da togliere` : ""].filter(Boolean).join(" · ");
      return `<tr data-canale="${c.id}"><th scope="row">${esc(c.nome)}${c.nota ? `<small>${esc(c.nota)}</small>` : ""}</th><td>${coll}</td><td><b>${pubbl}</b> ${c.automatico ? "nel feed" : "pubblicate"}${extra ? `<small>${esc(extra)}</small>` : ""}</td></tr>`;
    }).join("");
    return `<section class="gs-panel"><h2>Canali</h2>
        <p>Dove sono le tue auto. Con l'estensione Skovo per Chrome i moduli dei portali si compilano da soli nel tuo browser; tu controlli e premi Pubblica. Google è automatico: è il feed del gestionale.</p>
        <div class="gsc-ext">${E.ext ? `<span class="gs-tag good">Estensione installata</span> <small>versione ${esc(E.ext.versione)}</small>`
          : `<span class="gs-tag warn">Estensione non installata</span> <button class="gs-btn small main" data-act="gsc-installa">Installa l'estensione</button>`}
          <button class="gs-btn small" data-act="gsc-installa">Guida</button></div>
        <table class="gsc-tab"><thead><tr><th>Canale</th><th>Collegato</th><th>Auto</th></tr></thead><tbody>${righe}</tbody></table>
        <p class="gs-note">“Collegato” lo vede l'estensione dai pulsanti della pagina del portale (es. “Esci”, “I miei annunci”): nessuna password, nessun dato del tuo account.</p></section>
      <section class="gs-panel"><h2>Quando vendi</h2>
        <label class="gs-check"><input type="checkbox" id="gsc-togli-ovunque" ${imp.togli_ovunque !== false ? "checked" : ""} ${d.salone ? "" : "disabled"}>
          Quando tolgo un annuncio da un portale, toglilo da tutti (dopo ${imp.annulla_min || 10} minuti, per poter dire “Non era venduta”)</label>
        ${d.salone ? "" : `<p class="gs-note">Per cambiarlo compila prima la scheda Salone.</p>`}
        <p class="gs-note">“Venduta / Togli ovunque” sull'auto: l'estensione apre ogni annuncio e lo toglie dal portale per te. Se un portale non ci riesce resta “Da togliere” con il link.</p></section>`;
  }
  async function salvaTogliOvunque(si) {
    const s = G.dati.salone;
    if (!s) return;
    try {
      const r = await api("/api/gestionale/salone", {method: "PUT", body: {...s, togli_ovunque: si}});
      G.dati.salone = r.salone;
      G.dati.estensione.togli_ovunque = si;
      toast(si ? "Toglierò l'auto da tutti i portali" : "Toglierò solo dal portale dove l'hai tolta tu");
    } catch (e) { toast(e.message); }
  }

  /* ---------- campi in più della scheda e del salone ---------- */
  function campiScheda(a, sel) {
    return `<label class="gs-f">Mese di immatricolazione${sel("mese", MESI, a.mese != null ? String(a.mese) : "", "Scegli")}</label>
      <label class="gs-f">Carrozzeria${sel("carrozzeria", CARROZZ, a.carrozzeria, "Scegli")}</label>
      ${campo("Porte", "porte", a.porte, {attr: 'inputmode="numeric" maxlength="1"'})}
      ${campo("Posti", "posti", a.posti, {attr: 'inputmode="numeric" maxlength="1"'})}`;
  }
  const valoriScheda = f => valori(f, ["mese", "carrozzeria", "porte", "posti"]);
  const campiSalone = s => campo("CAP", "cap", s.cap, {nota: "lo chiedono i portali", attr: 'inputmode="numeric" maxlength="5" autocomplete="postal-code"'});
  const valoriSalone = f => ({...valori(f, ["cap"]), togli_ovunque: G.dati.salone ? G.dati.salone.togli_ovunque !== false : true});

  /* ---------- azioni ---------- */
  Object.assign(AZIONI, {
    "gsc-pubblica"(el) { apriPubblica(auto(el.dataset.id)); },
    "gsc-togli"(el) { togli(el.dataset.id); },
    "gsc-installa"() { guida(); },
    async "gsc-annulla"(el) {
      try { await api(`/api/gestionale/auto/${el.dataset.id}/annulla_togli`, {method: "POST"}); toast("Va bene: resta in vendita ovunque"); carica(); }
      catch (e) { toast(e.message); }
    },
    async "gsc-stato"(el) {
      try {
        const r = await api(`/api/gestionale/auto/${el.dataset.id}/canali`, {method: "POST", body: {portale: el.dataset.p, stato: el.dataset.v}});
        const a = auto(el.dataset.id); a.canali = r.canali; apriPubblica(a, selezionati()); carica(true);
      } catch (e) { toast(e.message); }
    },
    async "gsc-riprova"(el) {
      try {
        const r = await api(`/api/gestionale/auto/${el.dataset.id}/prezzo_riprova`, {method: "POST", body: el.dataset.p ? {portale: el.dataset.p} : {}});
        const a = auto(el.dataset.id); a.canali = r.canali;
        toast("Va bene: l'estensione ci riprova al prossimo giro (dalle 8 alle 22)");
        if ($dlg.open) apriPubblica(a, selezionati());
        carica(true);
      } catch (e) { toast(e.message); }
    },
    async "gsc-link"(el) {
      const url = prompt(`Incolla il link dell'annuncio su ${nome(el.dataset.p)}`);
      if (!url) return;
      try {
        const r = await api(`/api/gestionale/auto/${el.dataset.id}/canali`, {method: "POST", body: {portale: el.dataset.p, stato: "pubblicato", url: url.trim()}});
        const a = auto(el.dataset.id); a.canali = r.canali; apriPubblica(a, selezionati()); carica(true);
      } catch (e) { toast(e.message); }
    }
  });
  document.addEventListener("change", e => {
    if (e.target.name === "canale" && e.target.closest("#gsc-f")) controlla(auto(e.target.closest("form").dataset.id));
    if (e.target.id === "gsc-togli-ovunque") salvaTogliOvunque(e.target.checked);
  });
  document.addEventListener("submit", e => {
    if (e.target.id !== "gsc-f") return;
    e.preventDefault(); e.stopImmediatePropagation();
    const a = auto(e.target.dataset.id);
    if (controlla(a).length) return;
    pubblicaSui(a.id, selezionati());
  }, true);

  return {riga, vista, campiScheda, valoriScheda, campiSalone, valoriSalone, apriPubblica, pubblicaSui, guida, CANALI, stato: E};
})();
window.GSC = GSC;
