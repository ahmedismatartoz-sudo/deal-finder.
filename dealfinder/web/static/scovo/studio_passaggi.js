/* Skovo Studio, comodità "passaggi" (studio_passaggi.py): le cose di tutti i giorni con meno tocchi.
   - ricerca unica in alto (targa, cliente, auto, scheda) con gli ultimi aperti; "/" o Ctrl+K sul PC;
   - "Fai subito" e "Consegne di oggi" in Oggi; "Tutti visti" sugli avvisi;
   - tasti rapidi sulle righe: Pronta / Avvisa / Fattura (officina), Prezzo / Venduta (stock, UNA conferma);
   - valori già proposti: targa che riempie cliente e auto, lavori frequenti, ultimo meccanico, quando del promemoria;
   - il "Sì" delle conferme prende il fuoco: sul PC basta Invio. Le conferme restano una, mai tolte.
   Tutto quello che viene dal server passa da esc(); i link WhatsApp li prepara il server (wa.me), mai inviati da soli. */
"use strict";
(function () {
  const St = window.Studio;
  if (!St) return;
  const {api, esc, eur, eur2, toast, finestra, chiudi, mem, S, $} = St;
  const L = x => Array.isArray(x) ? x : [];
  const enc = x => encodeURIComponent(String(x ?? ""));
  const linkOk = u => /^(https?:\/\/|mailto:|tel:|\/(?![\/\\]))/i.test(String(u ?? "").trim());  /* ondata4-sicurezza: anche "/\\sito.it" (il browser lo apre come //sito.it) */
  const sicuro = u => linkOk(u) ? esc(String(u).trim()) : "#";
  const targa = s => String(s || "").toUpperCase().replace(/[^A-Z0-9]/g, "");
  const pareTarga = s => /^[A-Z]{2}\d{3}[A-Z]{2}$/.test(targa(s));
  const haTab = k => !!document.querySelector(`#st-tabs [data-tab="${k}"]`);
  const scrivendo = el => el && (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable);
  const numero = v => { const n = Number(String(v ?? "").replace(/[€\s.]/g, "").replace(",", ".")); return isFinite(n) ? n : NaN; };

  /* ---------- ultimi aperti (ripetibili con un tocco) ---------- */
  function recenti() { return L(mem.get("passaggi.recenti")).filter(r => r && r.t && r.id != null).slice(0, 6); }
  function ricorda(t, id, nome, sub) {
    if (id == null || id === "") return;
    const r = recenti().filter(x => !(x.t === t && String(x.id) === String(id)));
    r.unshift({t, id: String(id), nome: String(nome || "").slice(0, 80), sub: String(sub || "").slice(0, 80)});
    mem.set("passaggi.recenti", r.slice(0, 6));
  }

  /* ---------- ricerca unica ---------- */
  const C = {giro: 0, timer: null, q: ""};
  function montaCerca() {
    const top = document.querySelector(".st-top");
    if (!top || $("pg-cerca")) return;
    top.insertAdjacentHTML("beforeend", `<form class="pg-cerca" id="pg-cerca" role="search" autocomplete="off">
      <input id="pg-q" type="search" enterkeyhint="search" placeholder="${matchMedia("(max-width: 979px)").matches ? "Cerca tutto…" : "Cerca targa o cliente"}"
        aria-label="Cerca targa, cliente, auto, scheda, permuta, richiesta dal sito, post, commerciante o numero di fattura">
      <kbd class="pg-kbd" aria-hidden="true">/</kbd></form>`);
    const r = top.querySelector(".st-top-r");
    if (r) top.insertBefore($("pg-cerca"), r);
    document.body.insertAdjacentHTML("beforeend", '<div id="pg-esiti" class="pg-esiti" role="listbox" aria-label="Risultati" hidden></div>');
  }
  function posiziona() {
    const box = $("pg-esiti"), f = $("pg-cerca");
    if (!box || !f || box.hidden) return;     /* unione ondata 3: chiuso non serve (e un resize al caricamento lo segnava sì e no) */
    const r = f.getBoundingClientRect();
    box.style.top = Math.round(r.bottom + 6) + "px";
    /* ondata4-comodita-finale: sul PC i risultati stanno sotto la casella (non al centro dello schermo) */
    if (!matchMedia("(max-width: 979px)").matches) { box.style.left = Math.round(Math.min(r.left, innerWidth - Math.max(r.width, 560) - 12)) + "px";
      box.style.transform = "none"; box.style.width = Math.round(Math.max(r.width, 560)) + "px"; }
    else { box.style.left = ""; box.style.transform = ""; box.style.width = ""; }
  }
  function apriEsiti(html) { const box = $("pg-esiti"); if (!box) return; box.innerHTML = html; box.hidden = false; posiziona(); }
  function chiudiEsiti() { const box = $("pg-esiti"); if (box) { box.hidden = true; box.innerHTML = ""; } }
  const voce = (attr, testo, sub, extra = "") => `<button type="button" class="pg-es" ${attr}><span><b>${testo}</b>${sub ? `<small>${sub}</small>` : ""}</span>${extra}</button>`;
  function mostraRecenti() {
    const r = recenti();
    apriEsiti(r.length ? `<h3>Aperti di recente</h3>${r.map(x => x.t === "lavoro"
        ? voce(`data-lavoro="${esc(x.id)}" data-pg-nome="${esc(x.nome)}"`, esc(x.nome), esc(x.sub))
        : x.t === "cliente" ? voce(`data-crm-cliente="${esc(x.id)}" data-pg-nome="${esc(x.nome)}"`, esc(x.nome), esc(x.sub || "cliente"))
        : voce(`data-pg-auto-q="${esc(x.nome)}"`, esc(x.nome), esc(x.sub || "auto"))).join("")}`
      : '<p class="st-vuoto">Scrivi una targa (AB123CD), un nome, un modello o il numero di una fattura. Trovo anche permute, richieste dal sito, post e commercianti.</p>');
  }
  async function cerca(q) {
    q = q.trim(); C.q = q;
    if (!q) return mostraRecenti();
    if (q.length < 2) return;
    const mio = ++C.giro;
    let ko = null; const prendi = p => api(p).catch(e => { ko = ko || e; return {}; });      /* senza rete non è «niente trovato» */
    const [cl, st, lv, tu] = await Promise.all([prendi("/api/studio/clienti?testo=" + enc(q)),
      prendi("/api/studio/stock?stato=tutte&testo=" + enc(q)), prendi("/api/studio/lavori?stato=tutti&limite=8&testo=" + enc(q)),
      prendi("/api/studio/passaggi/cerca?testo=" + enc(q))]);           /* ondata4-comodita-finale: anche i moduli nuovi */
    if (mio !== C.giro) return;
    const clienti = L((cl || {}).clienti).slice(0, 6), auto = L((st || {}).auto).slice(0, 6), lav = L((lv || {}).lavori).slice(0, 6);
    let h = "";
    if (pareTarga(q)) {
      const tg = targa(q), chi = clienti.find(c => targa(c.veicoli).includes(tg));
      h += voce(`data-pg-nuova="${esc(tg)}" data-pg-cli="${esc(chi ? chi.nome : "")}"`, `＋ Nuova scheda per ${esc(tg)}`,
        chi ? esc(chi.nome + " · " + (chi.veicoli || "")) : "veicolo nuovo", "");
    }
    if (lav.length) h += `<h3>Schede</h3>` + lav.map(l => { const n = `#${l.numero} · ${[l.marca, l.modello].filter(Boolean).join(" ") || "Veicolo"} ${l.targa || ""}`;
      return voce(`data-lavoro="${esc(l.id)}" data-pg-nome="${esc(n)}" data-pg-sub="${esc(l.cliente || "")}"`, esc(n),
        esc([l.cliente, l.descrizione].filter(Boolean).join(" · ")), `<span class="st-tag ${esc(l.stato)}">${esc(l.stato_testo || l.stato || "")}</span>`); }).join("");
    if (clienti.length) h += `<h3>Clienti</h3>` + clienti.map(c => voce(`data-crm-cliente="${esc(c.id)}" data-pg-nome="${esc(c.nome)}" data-pg-sub="${esc(c.veicoli || c.telefono || "")}"`,
      esc(c.nome), esc([c.telefono, c.veicoli].filter(Boolean).join(" · ")))).join("");
    if (auto.length) h += `<h3>Auto del salone</h3>` + auto.map(a => rigaAuto(a)).join("");
    h += altriEsiti(tu || {});
    if (ko && !S.fuori) h += `<div class="pg-ko" role="alert"><p>${h ? "Non ho potuto cercare dappertutto. " : ""}${esc(ko.umano ? ko.message : "La ricerca non ha funzionato")}.</p><button type="button" class="st-btn pic leggero" data-pg-auto-q="${esc(q)}">Riprova la ricerca</button></div>`;
    if (!h) h = `<p class="st-vuoto">Niente per «${esc(q)}». Prova con la targa intera, il cognome o il numero della fattura.</p>`;
    apriEsiti(h);
  }
  /* ondata4-comodita-finale: permute, richieste dal sito, post, commercianti, fatture (anche per numero). Ogni voce
     apre la sua cosa: la permuta e la fattura nella loro finestra, il resto nella sua sezione. */
  const giornoIt = d => { const m = /^(\d{4})-(\d{2})-(\d{2})(.*)$/.exec(String(d || "")); return m ? `${m[3]}/${m[2]}${m[4] || ""}` : String(d || ""); };
  const stato = (t, urg) => t ? `<span class="pg-st${urg ? " urg" : ""}">${esc(t)}</span>` : "";
  function altriEsiti(d) {
    let h = "";
    const sez = (titolo, righe, f) => { if (L(righe).length) h += `<h3>${titolo}</h3>` + L(righe).map(f).join(""); };
    sez("Permute", d.permute, x => voce(`data-pm-apri="${esc(x.id)}" data-pg-chiudi`, esc(x.nome),
      esc([x.targa, x.cliente, x.offerta ? "offerta " + eur(x.offerta) : ""].filter(Boolean).join(" · ")), stato(x.stato)));
    if (haTab("sito")) sez("Richieste dal sito", d.richieste, x => voce(`data-tab="sito" data-pg-chiudi`, esc(x.nome),
      esc([x.tipo, x.auto, giornoIt(x.quando)].filter(Boolean).join(" · ")), stato(x.da_gestire ? "Da gestire" : "Gestita", x.da_gestire)));
    if (haTab("social")) sez("Post sui social", d.post, x => voce(`data-tab="social" data-pg-chiudi`, esc(x.titolo), esc(x.reti || ""), stato(x.stato)));
    if (haTab("commercianti")) sez("Commercianti", d.commercianti, x => voce(`data-tab="commercianti" data-pg-chiudi`, esc(x.nome),
      esc([x.comune, x.auto ? "proposta: " + x.auto : ""].filter(Boolean).join(" · "))));
    sez("Fatture", d.fatture, x => voce(`data-crm-fattura="${esc(x.id)}" data-pg-chiudi`, `${x.emessa ? "Fattura" : "Fattura ricevuta"} n. ${esc(x.numero)}`,
      esc([x.controparte, giornoIt(x.data), x.totale != null ? eur2(x.totale) : ""].filter(Boolean).join(" · ")),
      stato(x.pagata ? (x.emessa ? "Incassata" : "Pagata") : (x.emessa ? "Da incassare" : "Da pagare"), !x.pagata)));
    return h;
  }
  function rigaAuto(a) {
    const nome = [a.marca, a.modello, a.versione].filter(Boolean).join(" ");
    const sub = [a.anno, a.km != null ? St.num(a.km) + " km" : "", a.targa].filter(Boolean).join(" · ");
    const venduta = a.stato === "venduta";
    return `<div class="pg-es pg-auto-r" data-pg-auto="${esc(a.id)}" data-pg-prezzo="${esc(a.prezzo ?? "")}" data-pg-nome="${esc(nome)}">
      <span><b>${esc(nome)}</b><small>${esc(sub)}${venduta ? " · venduta" : ""}</small></span>
      <span class="pg-r">${eur(a.prezzo)}${venduta ? "" : `<span class="pg-tasti"><button type="button" class="st-btn pic leggero" data-pg-apri="prezzo">Prezzo</button>
        <button type="button" class="st-btn pic leggero" data-pg-apri="venduta">Venduta</button></span>`}</span></div>`;
  }

  /* ---------- Prezzo / Venduta: un campo già pronto e UN "Sì" ---------- */
  function formAuto(tipo, id, prezzo, nome) {
    const p = numero(prezzo);
    const v = tipo === "prezzo" ? "" : (isFinite(p) && p > 0 ? String(p) : "");
    return `<form class="pg-form" data-pg-tipo="${tipo}" data-pg-id="${esc(id)}" data-pg-prima="${esc(isFinite(p) ? p : "")}" data-pg-nome="${esc(nome)}">
      <label class="st-campo">${tipo === "prezzo" ? `Prezzo nuovo € <small>(ora ${eur(p)})</small>` : "Venduta a €"}
        <input name="v" type="text" inputmode="numeric" enterkeyhint="done" required value="${esc(v)}" placeholder="${tipo === "prezzo" ? esc(isFinite(p) ? p : "") : ""}"></label>
      <p class="pg-diff" aria-live="polite">${tipo === "venduta" ? "La tolgo da tutti i portali." : ""}</p>
      <div class="pg-tasti"><button class="st-btn ok" type="submit">${tipo === "prezzo" ? "Sì, cambia il prezzo" : "Sì, segna venduta"}</button>
        <button class="st-btn leggero" type="button" data-pg-via>No</button></div><div class="pg-out" role="status"></div></form>`;
  }
  function apriFormAuto(btn) {
    const r = btn.closest("[data-pg-auto]");
    if (!r) return;
    const sv = window.SkovoVenduta;                                  /* 02/01: «Venduta» ha la sua finestra (studio_venduta.js): cliente, garanzia, contratto, Carmove */
    if (btn.dataset.pgApri === "venduta" && sv && sv.studio) { ricorda("auto", r.dataset.pgAuto, r.dataset.pgNome, "auto del salone"); chiudiEsiti(); sv.apri({id: r.dataset.pgAuto, nome: r.dataset.pgNome, ...sv.studio}).catch(e => toast(e.message, "errore")); return; }
    const tipo = btn.dataset.pgApri, id = r.dataset.pgAuto, html = formAuto(tipo, id, r.dataset.pgPrezzo, r.dataset.pgNome);
    document.querySelectorAll(".pg-form-box").forEach(x => x.remove());
    let box;
    if (r.tagName === "TR") { r.insertAdjacentHTML("afterend", `<tr class="pg-form-box"><td colspan="${[...r.children].reduce((n, c) => n + (c.colSpan || 1), 0)}">${html}</td></tr>`); box = r.nextElementSibling; }
    else { r.insertAdjacentHTML("afterend", `<div class="pg-form-box">${html}</div>`); box = r.nextElementSibling; }
    const inp = box.querySelector("input");
    if (inp) { inp.focus(); inp.select(); aggiornaDiff(box.querySelector("form")); }
    ricorda("auto", id, r.dataset.pgNome, "auto del salone");
  }
  function aggiornaDiff(f) {
    if (!f || f.dataset.pgTipo !== "prezzo") return;
    const prima = numero(f.dataset.pgPrima), dopo = numero(f.elements.v.value), out = f.querySelector(".pg-diff");
    if (!out) return;
    out.textContent = isFinite(dopo) && dopo > 0 ? `Da ${eur(prima)} a ${eur(dopo)}` + (isFinite(prima) && prima ? ` (${dopo >= prima ? "+" : "−"}${eur(Math.abs(dopo - prima))})` : "") : "";
  }
  async function inviaAuto(f) {
    const out = f.querySelector(".pg-out"), tasto = f.querySelector("button[type=submit]");
    const v = numero(f.elements.v.value);
    if (!isFinite(v) || v <= 0) { out.textContent = "Scrivi il prezzo in euro"; return f.elements.v.focus(); }
    const strumento = f.dataset.pgTipo === "prezzo" ? "cambia_prezzo" : "vendi_auto";
    tasto.disabled = true; out.textContent = "Un attimo…";
    try {
      const p = (await api("/api/studio/passaggi/prepara", {body: {strumento, id: Number(f.dataset.pgId),
        [strumento === "cambia_prezzo" ? "prezzo" : "prezzo_vendita"]: Math.round(v)}})) || {};
      if (!p.azione_id) { out.textContent = p.errore || "Non si può fare"; return; }
      const o = (await api(`/api/studio/azioni/${enc(p.azione_id)}/conferma`, {method: "POST"})) || {};
      toast(o.risposta || "Fatto");
      out.textContent = o.risposta || "Fatto";
      if (o.ok === false) return;
      tasto.hidden = true;
      delete S.dati.stock; delete S.dati.prezzi;
      const box = f.closest(".pg-form-box");
      if (box && box.closest("#pg-esiti")) { box.innerHTML = `<p class="st-ok">${esc(o.risposta || "Fatto")}</p>`; if (C.q) cerca(C.q); }
      else St.rendiTab();
      if (strumento === "cambia_prezzo" && window.SkovoVenduta && window.SkovoVenduta.studio) window.SkovoVenduta.dopoPrezzo({id: f.dataset.pgId, ...window.SkovoVenduta.studio});
    } catch (e) { out.textContent = e.message; }
    finally { tasto.disabled = false; }
  }

  /* ---------- tasti rapidi sulle schede (officina) ---------- */
  function statoRiga(r) { const t = r.querySelector(".n .st-tag"); return t ? [...t.classList].find(c => c !== "st-tag") || "" : ""; }
  function tastiLavoro(r) {
    if (r.querySelector(".pg-tasti") || r.closest("#pg-esiti")) return;
    const st = statoRiga(r), id = r.dataset.lavoro, n = r.querySelector(".n");
    if (!n || !st || st === "fatturato" || st === "annullato") return;
    const t = [];
    if (["aperto", "in_lavorazione", "attesa_ricambi"].includes(st)) t.push(`<button type="button" class="st-btn pic ok" data-pg-pronta="${esc(id)}">Pronta</button>`);
    if (st === "pronto") t.push(`<button type="button" class="st-btn pic wa" data-pg-avvisa="${esc(id)}">Avvisa</button>`);
    if (st === "pronto" || st === "consegnato") t.push(`<button type="button" class="st-btn pic" data-pg-fattura="${esc(id)}">Fattura</button>`);
    if (t.length) n.insertAdjacentHTML("beforeend", `<span class="pg-tasti pg-riga-t">${t.join("")}</span>`);
  }
  function linkWa(m) { return m && linkOk(m.whatsapp) ? `<a class="st-btn pic wa" href="${sicuro(m.whatsapp)}" target="_blank" rel="noopener">Manda su WhatsApp</a>` : ""; }
  async function pronta(btn, id) {
    const o = (await api(`/api/studio/lavori/${enc(id)}/stato`, {body: {stato: "pronto"}})) || {};
    delete S.dati.officina;
    const m = o.messaggio_cliente || {}, box = btn.closest(".pg-tasti");
    const tag = btn.closest("[data-lavoro]") && btn.closest("[data-lavoro]").querySelector(".n .st-tag");
    if (tag) { tag.className = "st-tag pronto"; tag.textContent = "Pronto"; }
    if (box) box.innerHTML = linkWa(m) || `<small>${esc(m.manca ? m.manca : "Pronta")}</small>`;
    toast(linkWa(m) ? "Segnata pronta: tocca «Manda su WhatsApp»" : "Segnata pronta");
  }
  async function avvisa(btn, id) {
    const o = (await api(`/api/studio/lavori/${enc(id)}/messaggio`, {body: {modello: "pronta"}})) || {};
    const box = btn.closest(".pg-tasti");
    if (box) box.innerHTML = linkWa(o) || `<small>${esc(o.manca || "Manca il telefono del cliente")}</small>`;
  }

  /* ---------- Oggi: fai subito, consegne di oggi, tutti visti ---------- */
  const CONS = {quando: 0, html: "", inCorso: null};
  /* ondata4-comodita-finale: «Fai subito» = 6 tasti grandi, scelti dal salone (Su misura) tra quelli di tutti i moduli.
     Di base i 6 più usati in un salone con officina. Gli altri ci sono nella pagina ma nascosti (data-pg-extra): in
     modifica si vedono sbiaditi e con un tocco si «mettono»; Su misura tiene la scelta e l'ordine (riordina). */
  const SUBITO_BASE = ["subito.nuova_scheda", "subito.appuntamento", "subito.cliente", "subito.permuta", "subito.prezzo", "subito.promemoria"];
  function tastiSubito() {
    const t = [];
    const g = (id, attr, ico, testo, extra = "") => t.push({id, html: (base, ex) =>
      `<button type="button" class="pg-g${extra}" ${attr}${ex ? " data-pg-extra" : ""}><span aria-hidden="true">${ico}</span><b>${testo}</b></button>`});
    g("subito.nuova_scheda", 'data-az="accetta"', "🔧", "Nuova scheda");
    g("subito.appuntamento", 'data-az="nuovo-app"', "📅", "Appuntamento");
    if (haTab("crm")) g("subito.cliente", 'data-crm-az="nuovo"', "🙋", "Cliente in salone");
    if (haTab("permuta")) g("subito.permuta", "data-pm-nuova", "🚘", "Valuta permuta", " pm-subito");
    g("subito.prezzo", 'data-tab="stock"', "🏷️", "Prezzo o vendita");
    if (haTab("notifiche")) g("subito.promemoria", "data-pg-prom", "⏰", "Promemoria");
    if (haTab("fatture")) g("subito.incassare", 'data-tab="fatture" data-pg-ffiltro="da_incassare"', "💶", "Da incassare");
    t.push({id: "subito.auto_nuova", html: (b, ex) => `<a class="pg-g" href="/gestionale#aggiungi"${ex ? " data-pg-extra" : ""}><span aria-hidden="true">🚗</span><b>Auto nuova</b></a>`});
    g("subito.ricambio", 'data-az="carica"', "📦", "Carica ricambio");
    if (haTab("social")) g("subito.post", 'data-tab="social" data-pg-k="post"', "📣", "Post sui social");
    if (haTab("sito")) g("subito.richieste", 'data-tab="sito" data-pg-k="richieste"', "🌐", "Richieste dal sito");
    if (haTab("commercianti")) g("subito.commercianti", 'data-tab="commercianti" data-pg-k="commercianti"', "🤝", "Vendi ai commercianti");
    return t;
  }
  function cardSubito() {
    const sm = window.StudioSuMisura;
    const scelti = L(sm && sm.subito ? sm.subito() : null).length ? sm.subito() : SUBITO_BASE;
    const t = tastiSubito(), pos = id => { const i = scelti.indexOf(id); return i < 0 ? 99 : i; };
    t.sort((a, b) => pos(a.id) - pos(b.id));
    return `<div class="st-card pg-subito"><h2>Fai subito</h2><div class="pg-griglia">
      ${t.map(x => x.html(true, !scelti.includes(x.id))).join("")}</div></div>`;
  }
  async function consegneOggi() {
    if (!haTab("consegne")) return "";
    if (Date.now() - CONS.quando < 60000) return CONS.html;
    if (CONS.inCorso) return CONS.inCorso;
    CONS.inCorso = (async () => {
      let d;
      try { d = (await api("/api/studio/officina/consegne?giorni=1")) || {}; } catch (e) { return ""; }
      const ora = s => { const m = /T(\d{2}:\d{2})/.exec(String(s || "")); return m ? m[1] : ""; };
      const righe = [...L(d.in_ritardo).map(c => ({...c, rit: true})), ...L(d.calendario).flatMap(g => L(g.consegne))];
      const pronte = L(d.pronte);
      CONS.html = `<div class="st-card pg-consegne"><h2>Consegne di oggi</h2>
        ${righe.map(c => `<div class="st-riga st-click" data-lavoro="${esc(c.id)}"><div class="t"><b>${esc(ora(c.consegna_il))} · #${esc(c.numero)} ${esc(c.veicolo || "")}</b>
          <small>${esc([c.cliente, c.descrizione].filter(Boolean).join(" · "))}</small></div>
          <div class="n">${c.rit ? '<span class="st-tag urg">In ritardo</span>' : `<span class="st-tag ${esc(c.stato)}">${esc(c.stato_testo || c.stato || "")}</span>`}</div></div>`).join("")}
        ${pronte.length ? `<h3>Pronte da ritirare</h3>${pronte.map(c => `<div class="st-riga"><div class="t"><b>#${esc(c.scheda)} ${esc(c.veicolo || "")}</b>
          <small>${esc(c.cliente || "")}${c.pronta_dal ? " · pronta dal " + esc(c.pronta_dal) : ""}</small></div><div class="n">${eur2(c.totale)}</div></div>`).join("")}` : ""}
        ${!righe.length && !pronte.length ? '<p class="st-vuoto">Nessuna consegna promessa oggi.</p>' : ""}
        <div class="st-azioni"><button type="button" class="st-btn pic leggero" data-tab="consegne">Tutte le consegne</button></div></div>`;
      CONS.quando = Date.now();
      return CONS.html;
    })();
    try { return await CONS.inCorso; } finally { CONS.inCorso = null; }
  }
  async function ritoccaOggi(p) {
    if (!p.querySelector(".pg-subito")) p.insertAdjacentHTML("afterbegin", cardSubito());
    const avvisi = [...p.querySelectorAll(".st-card")].find(c => c.querySelector("[data-letto]"));
    if (avvisi && avvisi.querySelectorAll("[data-letto]").length >= 2 && !avvisi.querySelector("[data-pg-tutti]")) {
      const h = avvisi.querySelector("h2");
      if (h) h.insertAdjacentHTML("afterend", '<div class="st-azioni pg-tutti-r"><button type="button" class="st-btn pic leggero" data-pg-tutti>Tutti visti</button></div>');
    }
    if (C.vaiAvvisi) { C.vaiAvvisi = false; const a = [...p.querySelectorAll(".st-card h2")].find(h => /Avvisi/.test(h.textContent)); if (a) a.scrollIntoView({block: "start", behavior: "smooth"}); }
    if (!p.querySelector(".pg-consegne")) {
      const h = await consegneOggi();
      if (h && S.tab === "oggi" && !p.querySelector(".pg-consegne")) { const s = p.querySelector(".pg-subito"); if (s) s.insertAdjacentHTML("afterend", h); }
    }
  }
  async function tuttiVisti() {
    const ids = [...document.querySelectorAll("#st-pannello [data-letto]")].flatMap(b => b.dataset.letto.split(",").map(Number)).filter(Boolean);
    if (!ids.length) return;
    await api("/api/studio/avvisi", {body: {letti: ids}});
    S.avvisi = L(S.avvisi).filter(a => !ids.includes(Number(a.id)));
    const n = $("st-avvisi-n"); if (n) { n.hidden = !S.avvisi.length; n.textContent = St.quantiAvvisi(); }
    toast("Tutti segnati come visti");
    return St.rendiTab();
  }

  /* ---------- promemoria: cosa + quando con un tocco ---------- */
  const QUANDO = ["tra 1 ora", "oggi alle 17", "domani alle 9", "lunedì alle 9"];
  const chipsQuando = () => `<div class="st-campo largo pg-chips" role="group" aria-label="Quando, già pronti">${QUANDO.map(q =>
    `<button type="button" class="st-chip" data-pg-quando="${esc(q)}">${esc(q)}</button>`).join("")}</div>`;
  function finestraPromemoria() {
    finestra("Promemoria", `<form class="st-form" id="pg-prom" autocomplete="off">
      <label class="st-campo largo">Cosa<input name="testo" required maxlength="500" placeholder="Chiamare il carrozziere" enterkeyhint="next"></label>
      <label class="st-campo largo">Quando<input name="quando" maxlength="80" placeholder="alle 17 · tra 20 minuti · ogni lunedì alle 9" enterkeyhint="done"></label>
      ${chipsQuando()}<div class="st-campo largo"><button class="st-btn" type="submit">Ricordamelo</button></div></form>
      <p class="st-vuoto">Tocca un orario qui sopra: lo salvo subito.</p><div id="pg-prom-out" role="status"></div>`);
    const i = document.querySelector("#pg-prom [name=testo]"); if (i) i.focus();
  }
  async function salvaPromemoria(f) {
    const testo = f.elements.testo.value.trim(), quando = f.elements.quando.value.trim() || mem.get("passaggi.quando") || "";
    if (!testo) { f.elements.testo.focus(); return toast("Scrivi cosa ricordarti"); }
    if (!quando) { f.elements.quando.focus(); return toast("Scegli quando"); }
    let o;
    try { o = (await api("/api/studio/notifiche/promemoria", {body: {testo, quando}})) || {}; }
    catch (e) { const b = $("pg-prom-out"); if (b) b.textContent = e.message; throw e; }        /* 26/12: si legge sotto il modulo, e quello scritto resta */
    if (!o.ok) { const b = $("pg-prom-out"); if (b) b.textContent = o.errore || "Non salvato"; return; }
    mem.set("passaggi.quando", quando);
    toast("Te lo ricordo " + (o.ripeti || o.quando_frase || o.quando || ""));
    chiudi();
    if (S.tab === "notifiche") St.rendiTab();
  }

  /* ---------- finestre: valori già proposti ---------- */
  const LAVORI = ["Tagliando", "Cambio gomme", "Freni", "Revisione", "Diagnosi", "Frizione"];
  function ritoccaFinestra(d) {
    const acc = d.querySelector("#st-acc-form");
    if (acc && !acc.dataset.pg) {
      acc.dataset.pg = "1";
      const desc = acc.elements.descrizione;
      if (desc) desc.closest(".st-campo").insertAdjacentHTML("afterend", `<div class="st-campo largo pg-chips" role="group" aria-label="Lavori frequenti">${LAVORI.map(l =>
        `<button type="button" class="st-chip" data-pg-lavoro="${esc(l)}">${esc(l)}</button>`).join("")}</div>`);
      acc.insertAdjacentHTML("afterbegin", '<p class="st-campo largo pg-nota" id="pg-acc-nota" role="status"></p>');
      if (C.nuova) { acc.elements.targa.value = C.nuova.targa; if (C.nuova.cliente) acc.elements.intestatario.value = C.nuova.cliente; const n = C.nuova; C.nuova = null; trovaTarga(acc, n.targa); if (desc) desc.focus(); }
      else if (acc.elements.targa && !matchMedia("(max-width: 979px)").matches) acc.elements.targa.focus();   /* sul telefono la tastiera copriva «Foto del libretto» */
    }
    const op = d.querySelector("#st-op");
    if (op && !op.dataset.pg) {                                     /* l'ultimo meccanico scelto resta */
      op.dataset.pg = "1";
      const v = mem.get("passaggi.operatore");
      if (v && [...op.options].some(o => o.value === v)) op.value = v;
    }
    const cont = d.querySelector("#crm-contatto");
    if (cont && !cont.dataset.pg) { cont.dataset.pg = "1"; if (cont.elements.nome) cont.elements.nome.focus(); }
  }
  async function trovaTarga(f, t) {
    t = targa(t);
    if (t.length < 5) return;
    let c;
    try { c = L(((await api("/api/studio/clienti?testo=" + enc(t))) || {}).clienti).find(x => targa(x.veicoli).includes(t)); } catch (e) { return; }
    if (!c || targa(f.elements.targa.value) !== t) return;
    const v = String(c.veicoli || "").split(",").map(s => s.trim()).find(s => targa(s.split(" ")[0]) === t) || "";
    const [, marca, ...mod] = v.split(" ");
    const metti = (k, x) => { if (f.elements[k] && !f.elements[k].value && x) f.elements[k].value = x; };
    metti("intestatario", c.nome); metti("telefono", c.telefono); metti("marca", marca); metti("modello", mod.join(" "));
    const n = $("pg-acc-nota"); if (n) n.textContent = `Già in rubrica: ${c.nome}${v ? " · " + v : ""}. Ho riempito io i dati.`;
  }

  /* ---------- stock: tasti sulle righe, cerca al volo, auto nuova ---------- */
  function ritoccaStock(p) {
    /* i tasti in una riga tutta loro sotto l'auto: sul telefono stanno affiancati, non uno sopra l'altro */
    p.querySelectorAll("tr[data-pg-auto]:not(.pg-tasti-tr)").forEach(tr => {
      const nx = tr.nextElementSibling;
      if (nx && nx.classList.contains("pg-tasti-tr")) return;
      const a = k => esc(tr.getAttribute(k) || "");
      tr.classList.add("pg-con-tasti");
      tr.insertAdjacentHTML("afterend", `<tr class="pg-tasti-tr" data-pg-auto="${a("data-pg-auto")}" data-pg-prezzo="${a("data-pg-prezzo")}" data-pg-nome="${a("data-pg-nome")}"
        data-pg-targa="${a("data-pg-targa")}"><td colspan="${tr.children.length}"><span class="pg-tasti"><button type="button" class="st-btn pic leggero" data-pg-apri="prezzo">Cambia prezzo</button>
        <button type="button" class="st-btn pic leggero" data-pg-apri="venduta">Venduta</button></span></td></tr>`);
    });
    const card = p.querySelector(".st-card");
    if (card && !card.querySelector(".pg-stock-r")) {
      const h = card.querySelector("h2");
      if (h) h.insertAdjacentHTML("afterend", `<div class="st-azioni pg-stock-r"><label class="pg-filtro"><span class="pg-sr">Cerca nello stock</span>
        <input type="search" id="pg-stock-q" placeholder="Cerca nello stock: modello o targa" enterkeyhint="search"></label>
        <a class="st-btn" href="/gestionale#aggiungi">＋ Auto nuova</a></div>`);
    }
  }
  function filtraStock(q) {
    q = String(q || "").toLowerCase().trim();
    document.querySelectorAll("#st-pannello tr[data-pg-auto]:not(.pg-tasti-tr)").forEach(tr => {
      const via = !!q && !(tr.textContent.toLowerCase().includes(q) || targa(tr.dataset.pgTarga).includes(targa(q)) && targa(q).length >= 3);
      tr.hidden = via;
      for (let x = tr.nextElementSibling; x && !x.matches("tr[data-pg-auto]:not(.pg-tasti-tr)"); x = x.nextElementSibling) x.hidden = via;
    });
  }

  /* ---------- notifiche: quando già pronto ---------- */
  function ritoccaNotifiche(p) {
    const f = p.querySelector("#st-notif-prom");
    if (f && !f.querySelector(".pg-chips")) { const q = f.elements.quando; if (q) q.closest(".st-campo").insertAdjacentHTML("afterend", chipsQuando()); }
  }

  /* ---------- ritocchi dopo ogni disegno ---------- */
  function ritocca() {
    const p = $("st-pannello");
    if (!p || p.querySelector(".st-wait") || !p.querySelector(".st-card:not(.pg-subito):not(.pg-consegne)")) return;   /* a sezione disegnata */
    p.querySelectorAll("[data-lavoro]").forEach(tastiLavoro);
    if (S.tab === "oggi") ritoccaOggi(p);
    if (S.tab === "stock") ritoccaStock(p);
    if (S.tab === "notifiche") ritoccaNotifiche(p);
  }
  /* il "Sì" delle conferme prende il fuoco: sul PC basta Invio (resta UNA conferma, nessun passo in più) */
  const SI = "[data-conferma], [data-prz-si], [data-fattura-si], [data-crm-pagata-si], [data-pg-fattura-si]";
  function fuocoSi(nodi) {
    if (scrivendo(document.activeElement)) return;
    for (const n of nodi) {
      if (!(n instanceof Element)) continue;
      const b = n.matches(SI) ? n : n.querySelector(SI);
      if (b && b.offsetParent !== null) { b.focus({preventScroll: false}); return; }
    }
  }
  let attesa = null;
  new MutationObserver(ms => {
    fuocoSi(ms.flatMap(m => [...m.addedNodes]));
    if (ms.some(m => m.target.id === "st-pannello" || (m.target.closest && m.target.closest("#st-pannello")))) {
      clearTimeout(attesa); attesa = setTimeout(ritocca, 0);
    }
    const d = $("st-dlg"); if (d && d.open) ritoccaFinestra(d);
  }).observe(document.body, {childList: true, subtree: true});

  /* ---------- eventi ---------- */
  /* ondata4-comodita-finale: una voce dei moduli scelta nella ricerca: l'apre il suo modulo, qui si chiudono i risultati */
  document.addEventListener("click", e => {
    const v = e.target.closest && e.target.closest("#pg-esiti [data-pg-chiudi]");
    if (v) setTimeout(() => { chiudiEsiti(); const q = $("pg-q"); if (q) q.blur(); }, 0);
  });
  document.addEventListener("click", async e => {
    const t = e.target.closest("[data-pg-apri], [data-pg-via], [data-pg-pronta], [data-pg-avvisa], [data-pg-fattura], [data-pg-fattura-si], " +
      "[data-pg-tutti], [data-pg-prom], [data-pg-quando], [data-pg-lavoro], [data-pg-nuova], [data-pg-auto-q], [data-pg-ffiltro], " +
      "[data-lavoro], [data-crm-cliente], #st-avvisi-btn");
    if (!t) { if (!e.target.closest("#pg-esiti, #pg-cerca")) chiudiEsiti(); return; }
    const ds = t.dataset;
    /* questi passano anche ai gestori di studio.js / crm: qui solo il ricordo e la chiusura dei risultati */
    if (ds.lavoro || ds.crmCliente) {
      const b = t.querySelector("b");
      ricorda(ds.lavoro ? "lavoro" : "cliente", ds.lavoro || ds.crmCliente, ds.pgNome || (b ? b.textContent.trim() : ""), ds.pgSub || "");
      if (t.closest("#pg-esiti")) { chiudiEsiti(); const q = $("pg-q"); if (q) q.blur(); }
      return;
    }
    if (t.id === "st-avvisi-btn") { C.vaiAvvisi = true; if (S.tab === "oggi") ritocca(); return; }
    if (ds.pgFfiltro) { mem.set("crm.ffiltro", ds.pgFfiltro); return; }       /* poi data-tab apre Fatture già filtrate */
    e.stopPropagation();
    if (t.tagName === "BUTTON" && t.disabled) return;
    const blocca = t.tagName === "BUTTON";
    if (blocca) t.disabled = true;
    try {
      if (ds.pgApri) return apriFormAuto(t);
      if ("pgVia" in ds) { const b = t.closest(".pg-form-box"); if (b) b.remove(); return; }
      if (ds.pgPronta) return await pronta(t, ds.pgPronta);
      if (ds.pgAvvisa) return await avvisa(t, ds.pgAvvisa);
      if (ds.pgFattura) {                                     /* il tasto chiede e basta: emette solo "Sì, emetti" */
        const box = t.closest(".pg-tasti");
        if (box) box.innerHTML = `<span class="pg-chiedi">Emetto la fattura? <button type="button" class="st-btn ok pic" data-pg-fattura-si="${esc(ds.pgFattura)}">Sì, emetti</button></span>`;
        return;
      }
      if (ds.pgFatturaSi) {
        const o = (await api(`/api/studio/lavori/${enc(ds.pgFatturaSi)}/fattura`, {body: {}})) || {};
        /* ondata 3 manuale: mancano i dati del cliente -> si apre la scheda con il mini-modulo (solo i campi che mancano) */
        if (!o.ok && Array.isArray(o.campi) && o.campi.length && o.cliente_id != null && St.fatturaBloccata) return await St.fatturaBloccata(ds.pgFatturaSi, o);
        if (!o.ok) { const box = t.closest(".pg-tasti"); if (box) box.innerHTML = `<small>${esc(o.motivo || "Fattura non emessa")}</small>`; return; }
        toast(o.frase || `Fattura ${o.numero || ""} emessa`); delete S.dati.officina; return St.rendiTab();
      }
      if ("pgTutti" in ds) return await tuttiVisti();
      if ("pgProm" in ds) return finestraPromemoria();
      if (ds.pgQuando) {
        const f = t.closest("form"); if (!f) return;
        f.elements.quando.value = ds.pgQuando;
        if (!f.elements.testo.value.trim()) return f.elements.testo.focus();
        return f.requestSubmit();
      }
      if (ds.pgLavoro) { const f = t.closest("form"); if (f && f.elements.descrizione) { f.elements.descrizione.value = ds.pgLavoro; f.querySelector("button[type=submit]").focus(); } return; }
      if (ds.pgNuova) { chiudiEsiti(); C.nuova = {targa: ds.pgNuova, cliente: ds.pgCli}; return St.finestraAccetta && St.finestraAccetta(); }
      if (ds.pgAutoQ) { const q = $("pg-q"); if (q) { q.value = ds.pgAutoQ; cerca(ds.pgAutoQ); } return; }
    } catch (err) { toast(err.message); }
    finally { if (blocca) t.disabled = false; }
  }, true);

  document.addEventListener("submit", async e => {
    const f = e.target;
    if (f.id === "pg-cerca") { e.preventDefault(); e.stopImmediatePropagation(); const x = document.querySelector("#pg-esiti .pg-es"); if (x) x.click(); return; }
    if (f.classList.contains("pg-form")) { e.preventDefault(); e.stopImmediatePropagation(); return inviaAuto(f); }
    if (f.id === "pg-prom") { e.preventDefault(); e.stopImmediatePropagation(); try { await salvaPromemoria(f); } catch (err) { toast(err.message); } }
  }, true);

  document.addEventListener("input", e => {
    const t = e.target;
    if (t.id === "pg-q") { clearTimeout(C.timer); C.timer = setTimeout(() => cerca(t.value), 220); return; }
    if (t.id === "pg-stock-q") return filtraStock(t.value);
    if (t.closest && t.closest(".pg-form")) return aggiornaDiff(t.closest(".pg-form"));
    if (t.name === "targa" && t.form && t.form.id === "st-acc-form") { clearTimeout(C.tt); C.tt = setTimeout(() => trovaTarga(t.form, t.value), 300); }
  });
  document.addEventListener("change", e => { if (e.target.id === "st-op") mem.set("passaggi.operatore", e.target.value); });
  document.addEventListener("focusin", e => { if (e.target.id === "pg-q" && !e.target.value.trim()) mostraRecenti(); });

  /* tastiera (PC): / o Ctrl+K cerca, n scheda nuova, c cliente, p promemoria, 1-9 sezioni, ? aiuto */
  document.addEventListener("keydown", e => {
    const q = $("pg-q"), esiti = $("pg-esiti");
    if (e.target === q) {
      if (e.key === "Escape") { q.value = ""; chiudiEsiti(); q.blur(); }
      if (e.key === "ArrowDown") { const x = esiti && esiti.querySelector(".pg-es"); if (x) { e.preventDefault(); x.focus(); } }
      return;
    }
    if (esiti && !esiti.hidden && e.target.closest && e.target.closest("#pg-esiti") && /^Arrow(Up|Down)$/.test(e.key)) {
      const v = [...esiti.querySelectorAll("button.pg-es, .pg-es button")], i = v.indexOf(document.activeElement);
      e.preventDefault(); const j = i + (e.key === "ArrowDown" ? 1 : -1);
      if (j < 0) q.focus(); else if (v[j]) v[j].focus();
      return;
    }
    if (e.key === "Escape" && esiti && !esiti.hidden) return chiudiEsiti();
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); if (q) { q.focus(); q.select(); } return; }
    if (e.ctrlKey || e.metaKey || e.altKey || scrivendo(e.target) || ($("st-dlg") && $("st-dlg").open)) return;
    if (e.key === "/") { e.preventDefault(); if (q) q.focus(); return; }
    if (e.key === "n" && St.finestraAccetta) { e.preventDefault(); return St.finestraAccetta(); }
    if (e.key === "c" && haTab("crm")) { e.preventDefault(); const b = document.createElement("button"); b.dataset.crmAz = "nuovo"; b.hidden = true; document.body.appendChild(b); b.click(); b.remove(); return; }
    if (e.key === "p" && haTab("notifiche")) { e.preventDefault(); return finestraPromemoria(); }
    if (e.key === "?") { e.preventDefault(); return aiuto(); }
    if (/^[1-9]$/.test(e.key)) { const b = document.querySelectorAll("#st-tabs [data-tab]")[Number(e.key) - 1]; if (b) { e.preventDefault(); b.click(); } }
  });
  function aiuto() {
    finestra("Scorciatoie da tastiera", `<table class="st-tab pg-aiuto">
      <tr><td><kbd>/</kbd> o <kbd>Ctrl</kbd>+<kbd>K</kbd></td><td>Cerca targa, cliente, auto o scheda</td></tr>
      <tr><td><kbd>n</kbd></td><td>Nuova scheda in officina</td></tr><tr><td><kbd>c</kbd></td><td>È arrivato un cliente</td></tr>
      <tr><td><kbd>p</kbd></td><td>Promemoria</td></tr><tr><td><kbd>1</kbd>…<kbd>9</kbd></td><td>Sezioni (1 = Oggi)</td></tr>
      <tr><td><kbd>Invio</kbd></td><td>Conferma il «Sì» mostrato (uno solo, sempre)</td></tr><tr><td><kbd>Esc</kbd></td><td>Chiude</td></tr></table>`);
  }
  window.addEventListener("resize", posiziona);

  montaCerca();
  if ($("st-pannello")) ritocca();
})();
