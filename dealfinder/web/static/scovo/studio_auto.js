/* Skovo Studio, scheda "Occasioni" (modulo studio_auto.py): le auto del deal finder come su Skovo.
   Le schede usano gli stessi pezzi grafici della pagina Skovo (app.css: .card.k5, .k5-*, .ap-*) e gli stessi dati:
   elenco da /api/studio/auto (le auto di /api/affari con i filtri del sito), scheda completa da /api/affari/<id>,
   contatto da /api/affari/<id>/contatto, "Avvisami" da /api/ricerche, "Comprata" da /api/gestionale/da_sito/<id>,
   appuntamento da /api/affari/<id>/appuntamento. 13/12: il tasto «Contatta» scrive lui al venditore (WhatsApp Web del
   salone o chat di Subito, POST /api/studio/auto/<id>/contatta); il resto prepara i link e tocchi tu.
   Tempo reale: ogni 45 s (solo con la pagina in vista) l'elenco si aggiorna da solo (nuove, prezzo cambiato, sparite)
   e le auto nuove delle ricerche salvate le dice Jarvis (mai tra le 22 e le 8: lo decide il server). */
"use strict";
(function () {
  const ST = () => window.Studio;
  const esc = s => ST().esc(s);
  const L = x => Array.isArray(x) ? x : [];
  const num = n => n == null || n === "" || isNaN(n) ? "–" : String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const eur = n => n == null || n === "" || isNaN(n) ? "–" : num(n) + " €";
  const sicuro = u => { const t = String(u ?? "").trim(); return /^(https?:\/\/|\/(?![\/\\]))/i.test(t) ? esc(t) : "#"; };  /* ondata4-sicurezza: anche "/\\sito.it" (il browser lo apre come //sito.it) */
  const OGNI_MS = 45000;
  const FRECCIA = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>';
  const CAR_SVG = '<svg viewBox="0 0 72 40" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M6 28h60v-6l-8-3-8-9H24l-9 9-9 3z"/><circle cx="20" cy="30" r="5"/><circle cx="52" cy="30" r="5"/></svg>';
  const ORDINI = [["margine", "Più margine"], ["voto", "Voto più alto"], ["nuove", "Più nuove"], ["prezzo", "Prezzo più basso"], ["km", "Meno km"], ["vicine", "Più vicine"]];
  /* 13/12: gli stessi filtri e gli stessi valori del pannello Filtri di Skovo (app.js: P_STEPS, KM_STEPS, RAGGI, zone) */
  const PREZZI = [500, 1000, 1500, 2000, 2500, 3000, 4000, 5000, 6000, 7000, 8000, 10000, 12500, 15000, 20000, 25000, 30000, 40000];
  const KM = [10000, 20000, 30000, 50000, 75000, 100000, 125000, 150000, 180000];
  const CARB = ["benzina", "diesel", "gpl", "metano", "ibrida", "elettrica"];
  const RAGGI = [20, 50, 100, 200, 500];
  const ZONE = [["milano", "Milano"], ["torino", "Torino"], ["novara", "Novara"], ["ravenna", "Ravenna"], ["roma", "Roma"]];
  const STATI = [["sane", "Senza danni"], ["danni", "Con danni"]];
  const CAMBI = [["manuale", "Manuale"], ["automatico", "Automatico"]];
  const CAMPI = ["marca", "modello", "prezzo_min", "prezzo_max", "km_min", "km_max", "anno_min", "anno_max", "carburante", "cambio", "raggio", "zona", "stato"];
  const mem = {get: k => ST().mem.get("studio.auto." + k), set: (k, v) => ST().mem.set("studio.auto." + k, v)};

  /* stato: filtri della pagina (o della voce), elenco, differenze per il tempo reale */
  const A = {f: mem.get("f") || {}, ordina: mem.get("ordina") || "margine", titolo: null, ids: null, dati: null, err: "",
             prezzi: null, nuove: new Set(), cambiate: {}, sparite: {}, aperta: null, dett: {}, giro: null, carica: false, ultimo: 0};

  /* ---------- testi come in app.js (gainTxt arriva già fatto dal server: ricerche_salvate.gain_txt) ---------- */
  function gainLbl(c) { return c.trattare ? "se la tratti a " + eur(c.trattare.prezzo_obiettivo) : c.pv ? (c.pv.margine != null ? "margine prudente" : "sotto la media") : c.economica ? "guadagno possibile" : "guadagno stimato"; }
  function nomeCorto(c) {
    const w = String(c.nome || "").trim().split(/\s+/), nm = String(c.marca || "").trim().split(/\s+/).length || 1;
    const mw = String(c.modello || "").trim().split(/\s+/).filter(Boolean), low = x => String(x).toLowerCase();
    const conMod = mw.length > 1 && mw.length <= 3 && w.length > nm + mw.length && mw.every((x, j) => low(w[nm + j]) === low(x));
    return w.slice(0, Math.min(w.length, nm + (conMod ? mw.length : 1))).join(" ");
  }
  function resto(c) { const n = nomeCorto(c); return String(c.nome || "").slice(n.length).trim(); }
  function statoTxt(c) { if (c.incidentata) return c.danno === "grave" ? "Incidente pesante" : c.danno === "leggero" ? "Danno leggero" : "Incidentata"; return c.rip_hi === 0 ? (c.danno === "sconosciuto" ? "Senza danni dichiarati" : "Sana") : c.danno === "leggero" ? "Danno leggero" : "Da sistemare"; }
  function segno(c) {
    if (c.avviso_verifica) return null;
    if (c.incidentata || c.rip_hi > 0) return {t: statoTxt(c), cls: "warn"};
    if (c.aperta) return {t: "Già contattata", cls: "seen"};
    if (c.chat_subito) return {t: "Chat Subito", cls: "chat"};
    return null;
  }
  const votoCls = v => v >= 8 ? "su" : v >= 5 ? "" : "giu";
  function contattoTxt(c) { return c.telefono ? "Numero nell'annuncio" : c.chat_subito ? "Solo chat di Subito" : "Scrivi dall'annuncio"; }

  const CONTATTATA = '<span class="sa-chip sa-gia">Già contattata</span>';
  /* appena contattata: il segno compare subito sulla scheda, non al prossimo aggiornamento */
  function segnaContattata(id) {
    const c = cardDi(id); c.aperta = true;
    const k = document.querySelector(`.sa-card[data-sa-card="${Number(id)}"]`), i = k && k.querySelector(".sa-info");
    if (i && !k.querySelector(".k5-sg.seen,.sa-gia")) i.insertAdjacentHTML("beforeend", CONTATTATA);
  }

  /* ---------- scheda (card) ---------- */
  function card(c, i) {
    const zona = c.zona ? String(c.zona).replace(/\s*\([A-Z]{2}\)\s*$/, "") : "";
    const ctx = [c.anno, c.km ? num(c.km) + " km" : "km da chiedere", c.carb, zona].filter(Boolean).join(" · ");
    const sg = segno(c), nuova = c.nuova || A.nuove.has(c.id), era = A.cambiate[c.id], via = A.sparite[c.id];
    const info = [
      c.voto ? `<span class="sa-chip voto ${votoCls(c.voto)}" title="Quanto si vende in fretta">Voto ${esc(c.voto)}/10</span>` : "",
      c.giorni_vendita ? `<span class="sa-chip">Si vende in ~${esc(c.giorni_vendita)} gg</span>` : "",
      c.telefono ? '<span class="sa-chip ok">☎ Numero: sì</span>' : c.chat_subito ? "" : '<span class="sa-chip">Numero: no</span>',
      c.aperta && !(sg && sg.cls === "seen") ? CONTATTATA : "",      /* con danni o da verificare l'etichetta era un'altra e «già contattata» non si vedeva */
      c.distanza != null ? `<span class="sa-chip">${num(c.distanza)} km</span>` : "",
      era != null ? `<span class="sa-chip cambio">Prezzo cambiato: era ${eur(era)}</span>` : ""].join("");
    return `<article class="card k5 sa-card${nuova ? " sa-nuova" : ""}${via ? " sa-via" : ""}" data-sa-card="${esc(c.id)}">
      <button class="sa-apri" data-sa-apri="${esc(c.id)}" aria-label="${esc(c.nome)}, ${eur(c.prezzo)}, guadagno ${esc(c.guadagno)}${c.voto ? ", voto " + esc(c.voto) + " su 10" : ""}">
        <div class="photo${c.foto ? "" : " nofoto"}">${CAR_SVG}${c.foto ? `<img src="${sicuro(c.foto)}" alt="" ${i < 3 ? "" : 'loading="lazy"'} decoding="async">` : ""}
          ${nuova ? '<span class="sa-nuova-tag">Nuova</span>' : ""}${via ? '<span class="sa-via-tag">Non più disponibile</span>' : ""}</div>
        <div class="card-body k5-b">
          <div class="k5-id"><span class="k5-nome">${esc(nomeCorto(c))}</span><span class="k5-ctx"><span class="k5-ct">${esc(ctx)}</span>${sg ? `<span class="k5-sg ${sg.cls}">${esc(sg.t)}</span>` : ""}</span>${c.avviso_verifica ? '<span class="k5-avv">⚠︎ Verificare prima di pagare</span>' : ""}</div>
          <div class="k5-soldi"><div class="k5-p"><b>${eur(c.prezzo)}</b><span>Prezzo</span></div><div class="k5-g"><b>${esc(c.guadagno)}</b><span>${esc(gainLbl(c))}</span></div></div>
        </div></button>
      <div class="sa-info">${info}</div>
      ${via ? "" : `<div class="sa-tasti">
        <button class="st-btn pic" data-sa-contatta="${esc(c.id)}">Contatta</button>
        <button class="st-btn pic leggero" data-sa-numero="${esc(c.id)}">📞 Numero</button>
        <button class="st-btn pic leggero" data-sa-avvisa="${esc(c.id)}">🔔 Avvisami</button>
        <button class="st-btn pic leggero" data-sa-comprata="${esc(c.id)}">Comprata</button>
        <button class="st-btn pic leggero" data-sa-annuncio="${esc(c.id)}">Annuncio</button></div>`}
    </article>`;
  }

  /* 28/12: sul telefono la lista si allunga a gruppi mentre scendi (prima content-visibility: su iPhone lasciava schede bianche).
     Il posto delle schede che mancano resta riservato, così la barra di scorrimento e il ritorno al punto di prima sono giusti */
  const GRUPPO = 12, ALTA = 560, telefono = () => matchMedia("(max-width: 979px)").matches;
  let restanti = [];
  /* 29/12: il posto riservato è corto. Con tutte le schede mancanti la pagina era alta 100.000 px e iPhone, tornando da un'altra app,
     non la ridisegnava più: restava il bianco sotto la prima scheda. */
  const alto = () => Math.min(restanti.length * ALTA, 1200);
  const posto = () => restanti.length ? `<div class="sa-poi" aria-hidden="true" style="height:${alto()}px"></div>` : "";
  const vediPoi = window.IntersectionObserver && new IntersectionObserver(v => { if (v.some(x => x.isIntersecting)) allunga(); }, {rootMargin: "1600px 0px"});
  function guardaPoi() { if (!vediPoi) return; vediPoi.disconnect(); const p = document.querySelector(".sa-lista .sa-poi"); if (p) vediPoi.observe(p); }
  function aGruppi(lista) {
    if (!vediPoi || !telefono()) { restanti = []; return lista.map(card).join(""); }
    const n = Math.min(lista.length, Math.max(GRUPPO, A.fino || 0)); restanti = lista.slice(n); requestAnimationFrame(guardaPoi);
    return lista.slice(0, n).map(card).join("") + posto();
  }
  function allunga() {
    const p = document.querySelector(".sa-lista .sa-poi"); if (!p || !restanti.length) return;
    /* tornando in un punto lontano ne mancano tante: si arriva subito fin lì, non un gruppo per volta */
    const quante = Math.max(GRUPPO, Math.ceil((innerHeight + 1600 - p.getBoundingClientRect().top) / ALTA)), nuove = restanti.splice(0, quante), da = p.parentElement.querySelectorAll(".sa-card").length;
    A.fino = da + nuove.length; p.insertAdjacentHTML("beforebegin", nuove.map((c, i) => card(c, da + i)).join(""));
    if (restanti.length) p.style.height = alto() + "px"; else p.remove();
    guardaPoi();
  }
  /* se l'avviso del browser non arriva (pagina ripresa dallo sfondo) lo scorrimento allunga lo stesso */
  const manca = () => { const p = document.querySelector(".sa-lista .sa-poi"); if (p && p.getBoundingClientRect().top < innerHeight + 1600) allunga(); };
  let tManca = 0; addEventListener("scroll", () => { if (!tManca) tManca = setTimeout(() => { tManca = 0; manca(); }, 160); }, {passive: true});
  /* tornando da un'altra app o scheda iPhone può tenere pezzi di pagina non disegnati: si rifà il disegno, stesso punto, senza
     toccare i dati. Mai mentre si scrive in un campo. */
  function ridisegna() {
    const p = document.getElementById("st-pannello"), a = document.activeElement;
    if (!p || document.hidden || !telefono() || (p.contains(a) && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName))) return;
    const y = scrollY, h = p.style.minHeight; p.parentElement.style.minHeight = p.parentElement.offsetHeight + "px";
    p.style.display = "none"; void p.offsetHeight; p.style.display = ""; void p.offsetHeight;
    p.parentElement.style.minHeight = ""; p.style.minHeight = h; if (scrollY !== y) scrollTo({top: y, behavior: "instant"}); manca();
  }
  const tornato = () => { if (!document.hidden) [30, 450].forEach(ms => setTimeout(ridisegna, ms)); };
  document.addEventListener("visibilitychange", tornato); addEventListener("pageshow", e => { if (e.persisted) tornato(); });

  /* ---------- dati ---------- */
  function query() {
    const p = new URLSearchParams();
    if (A.ids) p.set("ids", A.ids.join(","));
    else for (const [k, v] of Object.entries(A.f)) if (v !== "" && v != null && v !== false) p.set(k, v);
    p.set("ordina", A.ordina);
    if (A.vista) p.set("vista", "1");                   /* elenco cambiato da te: «contatta la seconda» è la seconda di questo */
    if (A.mossa) p.set("mossa", "1");                   /* filtri appena toccati da te (non il giro ogni 45 s): Jarvis impara cosa cerchi */
    return p.toString();
  }
  /* 23/12: una richiesta tua (filtri, «mostrami le auto») non si perde più se intanto gira l'aggiornamento da solo: vale
     sempre l'ultima, e una risposta arrivata in ritardo non copre quella nuova */
  let giroC = 0;
  async function carica(silenzioso) {
    if (A.carica && silenzioso) return;
    const mio = ++giroC;
    A.carica = true;
    try {
      const d = (await ST().api("/api/studio/auto?" + query())) || {};
      if (mio !== giroC) return;
      const prima = A.prezzi;
      if (!silenzioso) { A.nuove = new Set(); A.cambiate = {}; A.sparite = {}; }     /* elenco nuovo: via le «non più disponibili» di quello di prima */
      /* elenco tagliato (più di 200 auto) o «nuove di oggi»: un'auto può uscirne e essere ancora in vendita */
      const intero = !d.altre && !(A.dati && A.dati.altre) && !A.f.nuove_ore;
      const ora = new Map(L(d.auto).map(c => [c.id, c.prezzo]));
      if (prima && silenzioso) {                       /* tempo reale: cosa è cambiato dall'ultima volta */
        for (const c of L(d.auto)) {
          if (!prima.has(c.id)) { if (intero || c.nuova) A.nuove.add(c.id); delete A.sparite[c.id]; }
          else if (prima.get(c.id) !== c.prezzo) A.cambiate[c.id] = prima.get(c.id);
        }
        if (intero) for (const [id] of prima) if (!ora.has(id) && A.dati) {
          const vecchia = L(A.dati.auto).find(x => x.id === id);
          if (vecchia) A.sparite[id] = vecchia;
        }
      }
      A.prezzi = ora; A.dati = d; A.err = ""; A.ultimo = Date.now();
    } catch (e) { if (mio === giroC) { A.err = e.message; if (!silenzioso) A.dati = null; } }      /* mai le auto di prima spacciate per quelle nuove */
    finally { if (mio === giroC) { A.carica = false; A.mossa = false; A.vista = false; } }
  }

  /* ---------- vista: elenco ---------- */
  function filtriHtml() {
    const f = A.f, sc = (A.dati && A.dati.scelte) || {};
    /* un valore che non è tra quelli della tendina («sotto 18.000» detto a voce) si aggiunge: prima la tendina restava
       vuota e al primo filtro toccato il limite spariva */
    const con = (lista, cur) => cur == null || cur === "" || lista.some(v => String(v) === String(cur)) || isNaN(cur) ? lista : lista.concat(Number(cur)).sort((a, b) => lista[0] > lista[lista.length - 1] ? b - a : a - b);
    const opt = (lista, cur, vuoto, fmt) => `<option value="">${vuoto}</option>` + con(lista, cur).map(v => `<option value="${esc(v)}" ${String(cur) === String(v) ? "selected" : ""}>${esc(fmt(v))}</option>`).join("");
    const coppie = (lista, cur, vuoto) => `<option value="">${vuoto}</option>` + lista.map(([v, t]) => `<option value="${esc(v)}" ${String(cur) === String(v) ? "selected" : ""}>${esc(t)}</option>`).join("");
    const sel = (nome, etichetta, inner, cur) => `<select name="${nome}" aria-label="${etichetta}" class="${cur !== undefined && cur !== "" && cur != null ? "on" : ""}">${inner}</select>`;
    const marca = sc.marca || f.marca || "", modello = sc.modello || f.modello || "";
    const marche = L(sc.marche).map(([m, n]) => [m, m + " (" + n + ")"]);
    if (marca && !marche.some(([m]) => m === marca)) marche.unshift([marca, marca]);
    const modelli = L(sc.modelli).map(([m, n]) => [m, m + " (" + n + ")"]);
    if (modello && !modelli.some(([m]) => m === modello)) modelli.unshift([modello, modello]);
    const anni = []; for (let y = new Date().getFullYear(); y >= 2007; y--) anni.push(y);
    const cap = v => v.charAt(0).toUpperCase() + v.slice(1);
    return `<form class="sa-filtri" id="sa-filtri" autocomplete="off">
      <label class="sa-cerca"><span class="sr">Marca o modello</span><input name="testo" value="${esc(f.testo || "")}" placeholder="Marca o modello: Golf, Panda, BMW…" enterkeyhint="search"></label>
      <div class="sa-riga">
        ${sel("ordina", "Ordina", ORDINI.map(([v, t]) => `<option value="${v}" ${A.ordina === v ? "selected" : ""}>${t}</option>`).join(""))}
        ${sel("marca", "Marca", coppie(marche, marca, "Tutte le marche"), marca)}
        ${sel("modello", "Modello", marca ? coppie(modelli, modello, "Tutti i modelli") : '<option value="">Modello: scegli la marca</option>', modello)}
        ${sel("prezzo_min", "Prezzo da", opt(PREZZI, f.prezzo_min, "Prezzo da", v => "Da " + num(v) + " €"), f.prezzo_min)}
        ${sel("prezzo_max", "Prezzo fino a", opt(PREZZI, f.prezzo_max, "Prezzo fino a", v => "Fino a " + num(v) + " €"), f.prezzo_max)}
        ${sel("km_min", "Km da", opt(KM, f.km_min, "Km da", v => "Da " + num(v) + " km"), f.km_min)}
        ${sel("km_max", "Km fino a", opt(KM, f.km_max, "Km fino a", v => "Fino a " + num(v) + " km"), f.km_max)}
        ${sel("anno_min", "Anno dal", opt(anni.slice().reverse(), f.anno_min, "Anno dal", v => "Dal " + v), f.anno_min)}
        ${sel("anno_max", "Anno fino al", opt(anni, f.anno_max, "Anno fino al", v => "Fino al " + v), f.anno_max)}
        ${sel("carburante", "Alimentazione", opt(CARB, f.carburante, "Alimentazione", v => v === "gpl" ? "GPL" : cap(v)), f.carburante)}
        ${sel("cambio", "Cambio", coppie(CAMBI, f.cambio, "Cambio"), f.cambio)}
        ${sel("raggio", "Distanza", opt(RAGGI, f.raggio, "Tutte le distanze", v => "Entro " + v + " km"), f.raggio)}
        ${sel("zona", "Zona", coppie(ZONE, f.zona, "Tutte le zone"), f.zona)}
        ${sel("stato", "Stato", coppie(STATI, f.stato, "Stato: tutte"), f.stato)}
      <span class="sa-sep" aria-hidden="true"></span>
        <button type="button" class="st-chip" data-sa-rapido="nuove_ore" aria-pressed="${!!f.nuove_ore}">Nuove di oggi</button>
        <button type="button" class="st-chip" data-sa-rapido="sezione" aria-pressed="${f.sezione === "trattare"}">Da trattare</button>
        ${Object.keys(f).length || A.ids ? '<button type="button" class="st-chip" data-sa-azzera="1">Togli i filtri</button>' : ""}
      </div></form>`;
  }
  function vistaElenco() {
    const d = A.dati;
    if (!d) return `<div class="st-card"><h2>Occasioni</h2><p class="st-vuoto">${A.err ? esc(A.err) : "Carico le auto del deal finder…"}</p>
      ${A.err ? '<button class="st-btn" data-sa-ricarica="1">Riprova</button>' : ""}</div>`;
    /* le auto arrivate mentre guardi vanno in cima, così si vedono subito */
    const lista = L(d.auto).filter(c => A.nuove.has(c.id)).concat(L(d.auto).filter(c => !A.nuove.has(c.id))).concat(Object.values(A.sparite).filter(v => !L(d.auto).some(c => c.id === v.id)));
    const g = L(d.auto).map(c => c.gain).filter(x => typeof x === "number" && x > -1e5);
    const media = g.length ? g.reduce((a, b) => a + b, 0) / g.length : null;
    const ora = A.ultimo ? new Date(A.ultimo).toLocaleTimeString("it-IT", {hour: "2-digit", minute: "2-digit"}) : "";
    const titolo = A.titolo || (A.ids ? "Auto scelte" : d.nome && d.nome !== "Tutte le auto" ? d.nome : "Occasioni di oggi");
    return (window.StudioIncarichi ? window.StudioIncarichi.box() : "") + `<div class="st-card sa-testa"><div class="sa-tit"><h2>${esc(titolo)}</h2>
        <button class="sa-agg" data-sa-ricarica="1" aria-label="Aggiorna adesso">↻</button></div>
      <p class="sa-riass">${A.titolo ? `<b class="sa-cosa">${esc(A.titolo)}</b> · ` : ""}<span class="sa-live" title="Si aggiorna da solo"><i></i>In tempo reale${ora ? " · " + esc(ora) : ""}</span> · <b>${num(d.totale)}</b> ${d.totale === 1 ? "auto" : "auto"}${media != null && g.length > 1 ? ` · margine medio <b class="sa-g">${eur(media)}</b>` : ""}${A.nuove.size ? ` · <b>${A.nuove.size}</b> nuove da quando sei qui` : ""}</p>
      ${filtriHtml()}
      <div class="st-azioni"><button class="st-btn sa-avv-f" data-sa-avvisa-filtri="1">🔔 Avvisami quando esce un'auto così</button>
        <button class="st-btn leggero" data-sa-pos="1">📍 Usa la mia posizione</button></div></div>
    ${lista.length ? `<div class="sa-lista">${aGruppi(lista)}</div>${d.altre ? `<p class="st-vuoto">E altre ${num(d.altre)}: restringi i filtri per vederle.</p>` : ""}`
      : `<div class="st-card"><p class="st-vuoto">Nessuna auto con questi filtri adesso. Tocca «Avvisami» e ti dico io quando esce.</p></div>`}`;
  }

  /* ---------- vista: scheda completa (stessi dati di /api/affari/<id>) ---------- */
  const riga = (k, v, tono, sub) => `<div class="ap-row"><div class="ap-k"><span>${esc(k)}</span>${sub ? `<small>${esc(sub)}</small>` : ""}</div><b class="${tono || ""}">${v}</b></div>`;
  const sez = (t, corpo) => corpo ? `<section class="k5-sec" aria-label="${esc(t)}"><h2 class="k5-h">${esc(t)}</h2>${corpo}</section>` : "";
  function vistaDettaglio(id) {
    const x = A.dett[id] || {};
    const c = x.card || {}, d = x.d || {};
    if (x.err) return `<div class="st-card"><button class="st-btn leggero" data-sa-indietro="1">← Torna alle auto</button><p>${esc(x.err)}</p></div>`;
    if (!x.card && !x.d) return `<div class="st-card"><button class="st-btn leggero" data-sa-indietro="1">← Torna alle auto</button><p class="st-vuoto">Carico la scheda…</p></div>`;
    const a = Object.assign({}, d, c);
    const foto = L(d.foto_tutte).length ? d.foto_tutte : (a.foto ? [a.foto] : []);
    const t = d.trattativa || {}, mk = t.mercato || {}, comp = t.comportamento || {}, val = d.valutazione || {}, pv = a.pv || {};
    const seg = v => `<div class="ap-seg" aria-hidden="true">${Array.from({length: 10}, (_, i) => `<i class="${i < v ? "on" : ""}"></i>`).join("")}</div>`;
    const conto = (pv.M || val.M ? riga("Prezzo di mercato", eur(pv.M || val.M), "", val.n ? val.n + " auto confrontate" : "") : "")
      + (a.riv ? riga("Rivendita prudente", eur(a.riv)) : "") + (val.totale_costi != null ? riga("Costi", eur(val.totale_costi), "", "passaggio, tagliando, pulizia…") : "")
      + (a.rip_hi ? riga("Riparazioni", eur(a.rip_lo) + "–" + eur(a.rip_hi), "warn", "solo pezzi") : "")
      + riga("Guadagno", esc(a.guadagno || "–"), "good");
    const vendita = (a.voto ? `<div class="ap-card ap-vd ${a.voto >= 7 ? "good" : a.voto <= 3 ? "warn" : "info"}"><div class="ap-vd-top"><div><span class="ap-sub">Quanto si vende in fretta</span><b>${a.giorni_vendita ? "In media in " + esc(a.giorni_vendita) + " giorni" : "Dato in arrivo"}</b></div><div class="ap-voto" role="img" aria-label="${esc(a.voto)} su 10">${esc(a.voto)}<span>/10</span></div></div>${seg(a.voto)}</div>` : "")
      + (mk.in_vendita != null || mk.medio ? `<div class="ap-list">${mk.medio ? riga("Prezzo medio", eur(mk.medio)) : ""}${mk.in_vendita != null ? riga("Simili in vendita", num(mk.in_vendita)) : ""}${mk.giorni_veloci ? riga("Le più veloci", mk.giorni_veloci + " giorni") : ""}</div>` : "");
    const venditore = comp.righe ? `<div class="ap-card ap-vd ${comp.tono === "good" ? "good" : comp.tono === "warn" ? "warn" : "info"}"><div class="ap-vd-top"><div><span class="ap-sub">Disponibilità a trattare</span><b>${esc(comp.sintesi || "")}</b></div><div class="ap-voto" role="img" aria-label="${esc(comp.voto)} su 10">${esc(comp.voto)}<span>/10</span></div></div>${seg(comp.voto)}</div>
      <div class="ap-list">${L(comp.righe).map(r => riga(r.k, esc(r.v), r.tono)).join("")}${(t.prezzi || {}).apertura ? riga("Offerta d'apertura", eur(t.prezzi.apertura), "good") : ""}</div>${comp.attesa ? `<p class="ap-foot">${esc(comp.attesa)}</p>` : ""}` : "";
    const storico = L(t.storico).length ? `<div class="ap-list">${L(t.storico).map(p => riga(new Date(p.data + "T12:00").toLocaleDateString("it-IT", {day: "numeric", month: "short"}), eur(p.prezzo), p.variazione < 0 ? "good" : p.variazione > 0 ? "warn" : "", p.variazione ? (p.variazione < 0 ? "−" : "+") + eur(Math.abs(p.variazione)) : "primo prezzo")).join("")}</div>` : "";
    const per = d.perizia || {};
    const avvisi = `${a.avviso_verifica ? `<div class="note-box bad" role="note"><b>Verificare prima di pagare.</b> Alcuni segnali dell'annuncio vanno controllati: guarda l'auto e i documenti dal vivo e non dare soldi prima di averla vista.</div>` : ""}
      ${L(d.controlli).length ? `<ul class="checks">${d.controlli.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      ${per.giudizio ? `<div class="ap-list">${riga("Parere del perito", esc(per.giudizio))}${per.prezzo_vendita ? riga("Si rivende a", eur(per.prezzo_vendita)) : ""}</div>` : ""}
      ${!a.avviso_verifica && !L(d.controlli).length ? '<p class="k5-none">Nessun avviso particolare. Guarda comunque l\'auto e i documenti dal vivo prima di pagare.</p>' : ""}`;
    return `<div class="sa-det">
      <div class="sa-det-top"><button class="st-btn leggero" data-sa-indietro="1">← Tutte le auto</button></div>
      ${foto.length ? `<div class="sa-gal-w"><div class="sa-gal" aria-label="Foto" tabindex="0">${foto.map((p, i) => `<img src="${sicuro(p)}" alt="Foto ${i + 1} di ${foto.length}" ${i ? 'loading="lazy"' : ""} decoding="async" draggable="false">`).join("")}</div>${foto.length > 1 ? `<button type="button" class="sa-gal-f" data-sa-gal="-1" aria-label="Foto prima" disabled>${FRECCIA}</button><button type="button" class="sa-gal-f" data-sa-gal="1" aria-label="Foto dopo">${FRECCIA}</button><span class="sa-gal-n" aria-live="polite">1 / ${foto.length}</span>` : ""}</div>` : ""}
      <div class="d-body k5-d">
        <div class="d-head k5-dh"><h1 class="d-name"><span class="nm-1">${esc(nomeCorto(a))}</span>${resto(a) ? `<span class="nm-2">${esc(resto(a))}</span>` : ""}</h1>
          <div class="d-loc"><span>${esc([a.anno, a.km ? num(a.km) + " km" : "", a.carb, a.zona].filter(Boolean).join(" · "))}</span></div></div>
        ${sez("Prezzo e guadagno", `<div class="k5-sum"><div class="k5-sum-r"><div class="k5-p"><span>Prezzo</span><b>${eur(a.prezzo)}</b></div>
          <div class="k5-g"><span>${esc(gainLbl(a))}</span><b>${esc(a.guadagno || "–")}</b></div></div>
          ${pv.etichetta ? `<p class="k5-tag"><span>${esc(pv.etichetta)}</span></p>` : ""}${a.avviso_verifica ? '<p class="k5-warn">⚠︎ Verificare prima di pagare · leggi gli avvisi in fondo</p>' : ""}</div>
          <div class="ap-list">${conto}</div>`)}
        ${sez("Quanto si vende", vendita)}
        ${sez("Il venditore", venditore)}
        ${sez("Storico del prezzo", storico)}
        ${sez("Stato e contatto", `<div class="ap-list">${riga("Condizioni", esc(statoTxt(a)), a.incidentata || a.rip_hi > 0 ? "warn" : "")}${riga("Venditore", a.commerciante || d.privato === false ? "Commerciante" : "Privato")}${riga("Contatto", esc(contattoTxt(a)), "info")}${riga("Annuncio", esc(a.fonte || "–"))}</div>`)}
        ${sez("Controlli e avvisi", avvisi)}
        ${x.dErr ? `<p class="st-vuoto">${esc(x.dErr)}</p>` : ""}
      </div>
      <div class="sa-dock">
        <button class="st-btn" data-sa-contatta="${esc(id)}">Contatta</button>
        <button class="st-btn leggero" data-sa-numero="${esc(id)}">📞 Numero</button>
        <button class="st-btn leggero" data-sa-app="${esc(id)}">Appuntamento</button>
        <button class="st-btn leggero" data-sa-avvisa="${esc(id)}">🔔 Avvisami</button>
        <button class="st-btn leggero" data-sa-comprata="${esc(id)}">Comprata</button>
        <button class="st-btn leggero" data-sa-annuncio="${esc(id)}">Annuncio</button></div></div>`;
  }
  async function apri(id) {
    id = Number(id); if (!id) return;
    if (!A.aperta) A.scrollY = ST().S.tab === "auto" ? window.scrollY : 0;
    A.aperta = id; A.dett[id] = A.dett[id] || {};
    A.dett[id].err = A.dett[id].dErr = "";                  /* un errore di prima (rete) non resta per sempre sulla scheda */
    const card0 = A.dati && L(A.dati.auto).find(c => c.id === id);
    if (card0) A.dett[id].card = card0;
    vai(); window.scrollTo(0, 0);
    const [c, d] = await Promise.all([
      card0 ? Promise.resolve({auto: [card0]}) : ST().api("/api/studio/auto?ids=" + id).catch(e => ({errore: e.message})),
      ST().api("/api/affari/" + id).catch(e => ({_err: e.message}))]);
    const x = A.dett[id];
    x.card = L((c || {}).auto)[0] || x.card;
    if (d && !d._err) x.d = d; else x.dErr = (d && d._err) || "";
    if (!x.card && !x.d) x.err = (c && c.errore) || x.dErr || "Questa auto non è più disponibile";
    if (A.aperta === id) ST().rendiTab();
  }
  /* 26/12: sul telefono la barra «Contatta…» sta in basso sopra la scheda: quando finirebbe sopra nome, anno, km e zona si
     fa da parte, e torna appena quelle righe sono più su */
  let guardaNome = null;
  function barraNome() {
    if (guardaNome) { guardaNome.disconnect(); guardaNome = null; }
    const b = document.querySelector("#st-pannello .sa-det .sa-dock"), n = document.querySelector("#st-pannello .sa-det .d-head");
    if (!b || !n || !window.IntersectionObserver || getComputedStyle(b).position !== "sticky") return;
    const sotto = parseFloat(getComputedStyle(b).bottom) || 0, alto = b.offsetHeight;
    guardaNome = new IntersectionObserver(v => { for (const x of v) b.classList.toggle("sa-via", x.isIntersecting); }, {rootMargin: `-${Math.max(0, Math.round(innerHeight - sotto - alto))}px 0px -${Math.round(sotto)}px 0px`});
    guardaNome.observe(n);
  }
  addEventListener("resize", () => { if (A.aperta) barraNome(); }, {passive: true});
  function cardDi(id) { id = Number(id); const x = A.dett[id] || {}; return (A.dati && L(A.dati.auto).find(c => c.id === id)) || x.card || A.sparite[id] || {id}; }

  /* ---------- tasti ---------- */
  function waDa(tel, testo) {
    const estero = /^\s*(\+|00)/.test(String(tel || ""));
    let n = String(tel || "").replace(/\D/g, "");
    if (n.startsWith("00")) n = n.slice(2);
    if (/^3\d{8,9}$/.test(n)) n = "39" + n;
    if (!/^393\d{8,9}$/.test(n) && (!estero || n.startsWith("39"))) return null;      /* numero fisso: su WhatsApp non c'è */
    return n ? "https://wa.me/" + n + "?text=" + encodeURIComponent(testo || "") : null;
  }
  /* la finestra con i link per farlo a mano (annunci da verificare, estensione non pronta, WhatsApp Web col QR):
     stessa apertura di "Parla col venditore" del sito (conta per il massimo di commercianti per auto) */
  async function aMano(id, perche, soloAnnuncio, apriWa, tel, collega) {
    const c = cardDi(id);
    const r = (await ST().api(`/api/affari/${encodeURIComponent(id)}/contatto`, {method: "POST"})) || {};
    segnaContattata(id);
    /* 23/12: numero non scritto nel testo ma mostrato da AutoScout24: lo legge il server al tocco, solo per questa auto */
    if (!r.tel && tel) r.tel = tel;
    if (!r.tel && !soloAnnuncio && !perche && /autoscout24\.it/i.test(String(r.url || "")))
      r.tel = ((await ST().api(`/api/studio/auto/${encodeURIComponent(id)}/numero`).catch(() => null)) || {}).tel || null;
    const msg = ((A.dett[id] || {}).d || {}).trattativa && A.dett[id].d.trattativa.messaggio
      || `Buongiorno, ho visto la sua ${nomeCorto(c)} su ${c.fonte || "Subito"}. È ancora disponibile? Sono un commerciante: posso venire a vederla in giornata.`;
    const annuncio = /^https?:\/\//i.test(String(r.url || "")) ? `<a class="st-btn leggero" href="${sicuro(r.url)}" target="_blank" rel="noopener">Apri l'annuncio${c.fonte ? " su " + esc(c.fonte) : ""}</a>` : "";
    if (soloAnnuncio) return ST().finestra(nomeCorto(c), `<p>L'annuncio originale si apre in una scheda nuova.</p><div class="st-azioni">${annuncio || "<p>Link non disponibile.</p>"}</div>`);
    const wa = r.tel ? waDa(r.tel, msg) : null;
    if (apriWa && wa) {   /* 21/12: WhatsApp subito, il titolare tocca Invia; dal computer in una scheda a parte, Jarvis resta aperto */
      try { if (/Android|iPhone|iPad|iPod/i.test(navigator.userAgent)) window.location.href = wa; else window.open(wa, "_blank", "noopener"); } catch (e) { /* resta il tasto qui sotto */ }
    }
    ST().finestra("Contatta il venditore", `<p><b>${esc(nomeCorto(c))}</b> · ${eur(c.prezzo)}</p>
      ${perche ? `<p class="sa-perche">${esc(perche)}</p>` : ""}
      ${r.tel ? `<p class="sa-numero" style="font-size:28px;font-weight:700;margin:6px 0">${esc(String(r.tel))}</p>` : ""}
      <p class="st-vuoto">${r.tel ? "Il numero del venditore è nell'annuncio." : c.telefono ? "Il numero è sull'annuncio: aprilo e tocca «Mostra numero»." : c.chat_subito ? "Il venditore non mostra il numero: gli scrivi nella chat di Subito." : "Nessun numero: gli scrivi dall'annuncio."} Qui non mando niente io: tocchi tu.</p>
      <div class="st-azioni sa-contatti">${r.tel ? `<a class="st-btn" href="tel:${esc(String(r.tel).replace(/[^\d+]/g, ""))}">☎ Chiama</a>` : ""}
        ${wa ? `<a class="st-btn wa" href="${sicuro(wa)}" target="_blank" rel="noopener">Scrivi su WhatsApp</a>` : ""}${annuncio}</div>
      ${wa ? `<p class="st-vuoto">Il messaggio è già pronto: lo controlli e lo mandi tu.</p>` : ""}
      ${collega ? `<p class="st-vuoto">Per farlo scrivere a Jarvis da solo, collega il WhatsApp del salone.</p><div class="st-azioni"><button class="st-btn leggero" type="button" data-posta-waqr>Collega WhatsApp</button></div>` : ""}`);
  }
  /* 13/12 (titolare, 21:27): «Contatta» fa tutto da solo. Il tocco è il sì per QUEL venditore e per il messaggio
     standard: il server (POST /api/studio/auto/<id>/contatta) prende il numero, apre WhatsApp Web nel Chrome del salone
     e scrive; senza numero lo dice, scrive nella chat di Subito e propone le simili che il numero ce l'hanno; dopo salva
     da solo la ricerca simile. In chat resta la riga «Sto scrivendo al venditore su WhatsApp: …» con «Ferma».
     Annunci «Verificare prima di pagare», estensione non pronta o WhatsApp Web col QR: la finestra con i link. */
  const SEGUI_MS = 3000, SEGUI_MAX = 120;
  function similiHtml(lista) {
    lista = L(lista);
    if (!lista.length) return "";
    for (const x of lista) { A.dett[x.id] = A.dett[x.id] || {}; A.dett[x.id].card = A.dett[x.id].card || x; }
    return `<div class="sa-simili"><b>Simili con il numero nell'annuncio:</b>${lista.map(x => `<div class="st-riga"><div class="t"><b>${esc(nomeCorto(x))}</b>
      <small>${esc([x.anno, x.km ? num(x.km) + " km" : "", eur(x.prezzo), x.guadagno ? "guadagno " + x.guadagno : ""].filter(Boolean).join(" · "))}</small></div>
      <div class="n"><button class="st-btn pic" data-sa-contatta="${esc(x.id)}">Contatta</button><button class="st-btn pic leggero" data-sa-apri="${esc(x.id)}">Guarda</button></div></div>`).join("")}</div>`;
  }
  function rigaContatto(r) {
    const b = ST().bolla(r.frase || "", "lui");
    if (!b) return null;
    b.classList.add("sa-contatto");
    b.insertAdjacentHTML("beforeend", `${r.coda ? `<small class="sa-c-nota">${esc(r.coda)}</small>` : ""}
      ${r.compito ? `<small class="sa-c-stato" role="status">${esc(r.adesso || r.stato_testo || "")}</small>
      <span class="sa-c-tasti"><button class="st-btn pic leggero" data-sa-ferma="${esc(r.compito)}">Ferma</button></span>` : ""}
      ${r.promemoria ? `<span class="sa-c-tasti"><button class="st-btn pic leggero" data-sa-chiedi="${esc(r.promemoria.si)}">${esc(r.promemoria.testo)}</button></span>` : ""}
      ${r.vai && /^\/(?![\/\\])/.test(String(r.vai.url || "")) ? `<span class="sa-c-tasti"><a class="st-btn pic leggero" href="${sicuro(r.vai.url)}" target="_blank" rel="noopener">${esc(r.vai.testo || "Apri")}</a></span>` : ""}
      ${similiHtml(r.simili)}
      ${r.ricerca && r.ricerca.frase ? `<small class="sa-c-nota">🔔 ${esc(r.ricerca.frase)} <button class="st-btn pic leggero" data-pro-via="${esc(r.ricerca.id)}">Non mi serve</button></small>` : ""}`);
    const chat = document.getElementById("st-chat");
    if (chat) chat.scrollTop = chat.scrollHeight;
    return b;
  }
  function fineContatto(b, v, id) {
    if (!b) return;
    const st = b.querySelector(".sa-c-stato"), tasto = b.querySelector("[data-sa-ferma]");
    if (tasto) tasto.remove();
    if (st) st.textContent = v.mandato ? (v.esito || "Fatto: messaggio mandato.") : (v.motivo || "Non l'ho mandato.");
    b.classList.add(v.mandato ? "sa-c-ok" : "sa-c-no");
    if (v.ripiego) aMano(id, v.motivo || "Non sono riuscito a mandarlo io: puoi farlo tu da qui.").catch(e => ST().toast(e.message));
  }
  async function segui(b, compito, id) {
    for (let i = 0; i < SEGUI_MAX; i++) {
      await new Promise(r => setTimeout(r, SEGUI_MS));
      if (!b || !b.isConnected || b.dataset.fermo) return;
      let v;
      try { v = (await ST().api("/api/studio/auto/contatto?compito=" + encodeURIComponent(compito))) || {}; } catch (e) { return; }
      const st = b.querySelector(".sa-c-stato");
      if (v.attivo) { if (st) st.textContent = v.in_coda ? "In fila: parte appena finisco il messaggio di prima" : (v.adesso || v.stato_testo || ""); continue; }
      return fineContatto(b, v, id);
    }
  }
  async function ferma(t) {
    const b = t.closest(".sa-contatto");
    t.disabled = true;
    await ST().api("/api/studio/browser/ferma", {body: {id: t.dataset.saFerma}});
    if (b) { b.dataset.fermo = "1"; const st = b.querySelector(".sa-c-stato"); if (st) st.textContent = "Fermato: non mando niente."; b.classList.add("sa-c-no"); }
    t.remove();
  }
  /* un tocco solo per volta: AutoScout24 può metterci qualche secondo e il secondo tocco mandava un'altra richiesta */
  const inViaggio = new Set();
  async function unaVolta(id, t, scritta, fai) {
    id = String(id); if (inViaggio.has(id)) return;
    inViaggio.add(id);
    const era = t && t.innerHTML;
    if (t) { t.disabled = true; t.setAttribute("aria-busy", "true"); t.textContent = scritta; }
    try { return await fai(); }
    finally { inViaggio.delete(id); if (t) { t.disabled = false; t.removeAttribute("aria-busy"); t.innerHTML = era; } }
  }
  async function contatta(id, soloAnnuncio) {
    if (soloAnnuncio) return aMano(id, "", true);
    const j = document.getElementById("st-jarvis");
    let r;
    try { r = (await ST().api(`/api/studio/auto/${encodeURIComponent(id)}/contatta`, {method: "POST", body: {}})) || {}; }
    catch (e) { if (j) j.classList.add("aperto"); ST().bolla(e.message, "lui"); return; }
    if (j) j.classList.add("aperto");
    if (r.ok) segnaContattata(id);
    const b = rigaContatto(r);
    if (r.ok && r.compito && r.attivo !== false) segui(b, r.compito, Number(id));
    if (b && r.via === "unipile") b.classList.add(r.mandato ? "sa-c-ok" : "sa-c-no");   /* 14/12: dal WhatsApp collegato col QR */
    if (r.ripiego) return aMano(id, r.frase, false, !!r.apri_wa, r.tel, !!r.collega);
  }
  function filtriAuto(c) {
    const carb = String(c.carb || "").toLowerCase().startsWith("ibrid") ? "ibrida" : String(c.carb || "").toLowerCase();
    return {marche: c.marca ? [c.marca] : [], modello: c.modello || "", annoMin: c.anno ? c.anno - 1 : null, annoMax: c.anno ? c.anno + 1 : null,
            carb: CARB.includes(carb) ? [carb] : [], max: c.prezzo ? Math.round(c.prezzo * 1.15 / 100) * 100 : null};
  }
  async function avvisa(filtri) {
    /* la stessa ricerca salvata del sito (email comprese): Studio in più te lo dice appena esce */
    try {
      const r = (await ST().api("/api/ricerche", {body: {filtri}})) || {};
      ST().toast(`Fatto: ti avviso quando esce «${r.nome || "questa ricerca"}»`);
    } catch (e) { ST().toast(e.message); }
  }
  function comprata(id) {
    const c = cardDi(id);
    ST().finestra("L'hai comprata?", `<p><b>${esc(nomeCorto(c))}</b>: la metto nello stock del tuo gestionale già compilata (dati, foto, prezzo di rivendita consigliato, testo dell'annuncio). Tu controlli e pubblichi.</p>
      <form class="st-form" id="sa-compra" data-id="${esc(id)}"><label class="st-campo">Comprata a (€)<input name="comprata_a" type="number" inputmode="numeric" value="${esc(c.prezzo_annuncio || c.prezzo || "")}"></label>
      <div class="st-campo st-tasti"><button class="st-btn ok" type="submit">Sì, mettila nel gestionale</button></div></form><div id="sa-compra-out" role="status"></div>`);
  }
  function appuntamento(id) {
    const c = cardDi(id), oggi = new Date(), max = new Date(); max.setDate(max.getDate() + 14);
    const iso = d => d.toISOString().slice(0, 10);
    const ore = []; for (let h = 9; h <= 19; h++) for (const m of ["00", "30"]) if (!(h === 19 && m === "30")) ore.push(h + ":" + m);
    ST().finestra("Fissa appuntamento", `<p>Per vedere la <b>${esc(nomeCorto(c))}</b>: lo staff di Skovo contatta il venditore e ti conferma l'orario.</p>
      <form class="st-form" id="sa-app" data-id="${esc(id)}"><label class="st-campo">Giorno<input name="giorno" type="date" min="${iso(oggi)}" max="${iso(max)}" value="${iso(new Date(Date.now() + 864e5))}" required></label>
        <label class="st-campo">Ora<select name="ora">${ore.map(o => `<option ${o === "10:00" ? "selected" : ""}>${o}</option>`).join("")}</select></label>
        <label class="st-campo largo">Nota (facoltativa)<input name="nota" maxlength="300"></label>
        <div class="st-campo largo"><button class="st-btn ok" type="submit">Sì, chiedi l'appuntamento</button></div></form><div id="sa-app-out" role="status"></div>`);
  }

  /* 18/12 (titolare): «basta concedere la posizione e dà le macchine in base alla distanza, come nel deal finder».
     Stessa posizione del sito (PUT /api/me, arrotondata a circa 1 km): vale per tutti e due. */
  function posizione(t) {
    if (!navigator.geolocation) return ST().toast && ST().toast("Questo browser non dà la posizione");
    t.disabled = true;
    navigator.geolocation.getCurrentPosition(async (p) => {
      try {
        await ST().api("/api/me", {method: "PUT", body: {posizione: {lat: Math.round(p.coords.latitude * 100) / 100,
          lon: Math.round(p.coords.longitude * 100) / 100, comune: "", fonte: "gps"}}});
        ST().toast && ST().toast("Fatto: le auto sono in base alla distanza da te");
        await carica(false); await ST().rendiTab();
      } catch (e) { t.disabled = false; }
    }, () => { t.disabled = false; ST().toast && ST().toast("Posizione non concessa: la puoi attivare dalle impostazioni del browser"); },
    {enableHighAccuracy: false, timeout: 15000, maximumAge: 600000});
  }
  function vai() {
    const ch = window.StudioChat;      /* la Chat grande copriva le auto: si chiude, come per le altre sezioni */
    if (ch && ch.stato && ch.stato.aperta && typeof ch.chiudi === "function") { try { ch.chiudi(); } catch (e) {} }
    const S = ST().S; if (S.tab !== "auto") { S.tab = "auto"; ST().mem.set("studio.tab", "auto"); } return ST().rendiTab();
  }
  /* dalla scheda all'elenco, dov'eri rimasto */
  async function chiudiScheda() {
    A.aperta = null; await ST().rendiTab(); const y = A.scrollY || 0, mio = giroC;
    window.scrollTo(0, y); [60, 250].forEach(ms => setTimeout(() => { if (mio === giroC && !A.aperta && ST().S.tab === "auto") window.scrollTo(0, y); }, ms));
  }
  /* la cronologia del browser (studio_nuovo_comodo.js): id = la scheda che c'era, null = l'elenco */
  function daStoria(id) {
    if (id) { if (Number(id) !== A.aperta) return apri(id, true); return; }
    if (A.aperta) return chiudiScheda();
  }
  /* «Occasioni» toccato nel menu, o cambio di sezione: si riparte dall'elenco, mai dalla scheda aperta tempo fa */
  document.addEventListener("click", e => {
    const b = e.target.closest && e.target.closest("[data-tab]"); if (!b || b.id === "st-pannello" || b.classList.contains("sa-det")) return;
    if (b.tagName !== "BUTTON" || !A.aperta) return;
    if (b.dataset.tab !== "auto" || ST().S.tab !== "auto") { A.aperta = null; return; }
    e.preventDefault(); e.stopPropagation(); if ((history.state || {}).auto) history.back(); else chiudiScheda();
  }, true);
  async function clic(e) {
    const t = e.target.closest("[data-sa-apri],[data-sa-indietro],[data-sa-contatta],[data-sa-numero],[data-sa-pos],[data-sa-ferma],[data-sa-chiedi],[data-sa-annuncio],[data-sa-avvisa],[data-sa-avvisa-filtri],[data-sa-comprata],[data-sa-app],[data-sa-ricarica],[data-sa-rapido],[data-sa-azzera]");
    if (!t || !ST()) return;
    const ds = t.dataset;
    try {
      if (ds.saApri) return await apri(ds.saApri);
      if (ds.saIndietro) { if ((history.state || {}).auto) return history.back(); return await chiudiScheda(); }      /* 23/12: un solo «indietro»: tasto, freccia e browser */
      if (ds.saContatta) return await unaVolta(ds.saContatta, t, "Un attimo…", () => contatta(ds.saContatta));
      if (ds.saNumero) return await unaVolta(ds.saNumero, t, "Cerco…", () => aMano(ds.saNumero, ""));
      if (ds.saPos) return posizione(t);        /* 18/12: il numero sulla schermata, come sul sito */
      if (ds.saFerma) return await ferma(t);
      if (ds.saChiedi) { t.disabled = true; return ST().chiedi(ds.saChiedi); }
      if (ds.saAnnuncio) return await contatta(ds.saAnnuncio, true);
      if (ds.saAvvisa) return await avvisa(filtriAuto(cardDi(ds.saAvvisa)));
      if (ds.saAvvisaFiltri) {
        /* elenco di auto scelte: non ha filtri, e salvarlo voleva dire un avviso per OGNI auto che entra */
        if (A.ids) return ST().toast("Questo è un elenco di auto scelte: tocca «Avvisami» sull'auto che ti interessa");
        return await avvisa((A.dati && A.dati.filtri) || {});
      }
      if (ds.saComprata) return comprata(ds.saComprata);
      if (ds.saApp) return appuntamento(ds.saApp);
      if (ds.saRicarica) { await carica(false); return ST().rendiTab(); }
      if (ds.saAzzera) { A.f = {}; A.ids = null; A.titolo = null; A.vista = true; mem.set("f", A.f); await carica(false); return ST().rendiTab(); }
      if (ds.saRapido) {
        const k = ds.saRapido, val = {nuove_ore: 24, stato: "sane", zona: "milano", sezione: "trattare"}[k];
        if (A.f[k]) delete A.f[k]; else A.f[k] = val;
        A.ids = null; A.titolo = null; A.vista = true; mem.set("f", A.f); await carica(false); return ST().rendiTab();
      }
    } catch (err) { ST().toast(err.message); }
  }
  async function invia(e) {
    const f = e.target;
    if (!f || !["sa-filtri", "sa-compra", "sa-app"].includes(f.id) || !ST()) return;
    e.preventDefault(); e.stopImmediatePropagation();
    const d = Object.fromEntries(new FormData(f).entries());
    try {
      if (f.id === "sa-filtri") return await filtra(f);
      if (f.id === "sa-compra") {
        const v = Number(String(d.comprata_a || "").replace(/\./g, ""));
        if (v && v < 100) return ST().toast("Scrivi il prezzo a cui l'hai comprata");
        const r = (await ST().api("/api/gestionale/da_sito/" + encodeURIComponent(f.dataset.id), {body: v ? {comprata_a: v} : {}})) || {};
        const out = document.getElementById("sa-compra-out");
        if (out) out.innerHTML = `<p>${r.gia ? "Era già nel tuo gestionale." : "Fatto: è nello stock del gestionale."}</p><a class="st-btn" href="${sicuro(r.link || "/gestionale")}">Apri nel gestionale</a>`;
        delete ST().S.dati.stock; return;
      }
      if (f.id === "sa-app") {
        const r = (await ST().api(`/api/affari/${encodeURIComponent(f.dataset.id)}/appuntamento`, {body: {proposte: [{giorno: d.giorno, ora: d.ora}], nota: d.nota || ""}})) || {};
        const out = document.getElementById("sa-app-out");
        if (out) out.innerHTML = `<p>${r.gia_inviata ? "Questa richiesta era già partita." : "Fatto: richiesta mandata. Ti confermiamo l'orario appena sentito il venditore."}</p>`;
      }
    } catch (err) {
      const out = document.getElementById(f.id + "-out");
      if (out) out.textContent = err.message; else ST().toast(err.message);
    }
  }
  async function filtra(f, cambiato) {
    A.fino = 0;                                                  /* filtri nuovi: la lista riparte dal primo gruppo */
    const d = Object.fromEntries(new FormData(f).entries());
    const nf = {};
    for (const k of ["nuove_ore", "sezione", "guadagno_min", "che_mi_piacciono"]) if (A.f[k]) nf[k] = A.f[k];      /* detti a voce: restano finché li togli */
    for (const k of CAMPI) if (d[k]) nf[k] = d[k];
    if (A.f.vicino_a && nf.raggio) nf.vicino_a = A.f.vicino_a;
    if (cambiato === "marca") delete nf.modello;                 /* marca nuova: i modelli sono altri */
    const testo = String(d.testo || "").trim();
    if (cambiato === "marca" || cambiato === "modello") { /* scelta dalla tendina: la casella di testo si svuota */ }
    else if (testo && testo === A.f.testo) { for (const k of ["testo", "marca", "modello", "versione"]) { if (A.f[k]) nf[k] = A.f[k]; else delete nf[k]; } }
    /* la divide il server, che conosce marche e modelli: qui «Alfa Romeo Giulietta» diventava Alfa + «Romeo Giulietta» = zero auto */
    else if (testo) { nf.testo = testo; nf.marca = testo; delete nf.modello; }
    else if (A.f.testo && !cambiato) { delete nf.marca; delete nf.modello; }      /* casella svuotata: via marca e modello */
    A.ordina = d.ordina || A.ordina; mem.set("ordina", A.ordina);
    A.f = nf; A.ids = null; A.titolo = null; mem.set("f", A.f);
    A.mossa = !!(nf.marca || nf.modello); A.vista = true;
    await carica(false);
    ST().rendiTab();
  }
  /* 30/12: «le foto non si possono scorrere»: col mouse non c'era modo. Frecce, tasti ← →, trascinando; col dito come prima */
  const galA = (g, i) => { const im = g.children[i]; if (im) g.scrollTo({left: im.offsetLeft - g.children[0].offsetLeft, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"}); };
  const galQui = g => { const o = g.children[0].offsetLeft; let m = 0; [...g.children].forEach((x, i) => { if (Math.abs(x.offsetLeft - o - g.scrollLeft) < Math.abs(g.children[m].offsetLeft - o - g.scrollLeft)) m = i; }); return g.scrollLeft > 4 && g.scrollLeft + g.clientWidth >= g.scrollWidth - 4 ? g.children.length - 1 : m; };
  document.addEventListener("scroll", e => { const g = e.target; if (!g.classList || !g.classList.contains("sa-gal")) return; const w = g.parentElement, i = galQui(g), n = w.querySelector(".sa-gal-n"), f = w.querySelectorAll(".sa-gal-f"); if (!n) return; n.textContent = `${i + 1} / ${g.children.length}`; f[0].disabled = i === 0; f[1].disabled = i === g.children.length - 1; }, true);
  document.addEventListener("click", e => { const b = e.target.closest && e.target.closest("[data-sa-gal]"); if (!b) return; e.preventDefault(); const g = b.parentElement.querySelector(".sa-gal"); galA(g, galQui(g) + Number(b.dataset.saGal)); });
  document.addEventListener("keydown", e => { const g = e.target.closest && e.target.closest(".sa-gal"); if (!g || (e.key !== "ArrowLeft" && e.key !== "ArrowRight")) return; e.preventDefault(); galA(g, galQui(g) + (e.key === "ArrowRight" ? 1 : -1)); });
  document.addEventListener("pointerdown", e => { const g = e.pointerType === "mouse" && e.button === 0 && e.target.closest && e.target.closest(".sa-gal"); if (!g || g.children.length < 2) return; const x0 = e.clientX, da = galQui(g);
    const su = v => { removeEventListener("pointerup", su); const d = v.clientX - x0; if (Math.abs(d) > 40) galA(g, da + (d < 0 ? 1 : -1)); }; addEventListener("pointerup", su); });
  /* foto: compaiono a caricamento finito, come su Skovo (app.css: .photo img.ok) */
  document.addEventListener("load", e => { const t = e.target; if (t && t.tagName === "IMG" && t.closest(".sa-card")) t.classList.add("ok"); }, true);
  document.addEventListener("error", e => { const t = e.target; if (t && t.tagName === "IMG" && t.closest(".sa-card")) t.classList.add("ko"); }, true);
  document.addEventListener("click", clic);
  document.addEventListener("submit", invia, true);
  document.addEventListener("change", e => { const f = e.target.form; if (f && f.id === "sa-filtri" && e.target.tagName === "SELECT") filtra(f, e.target.name); });

  /* ---------- tempo reale ---------- */
  async function giro() {
    if (!ST() || ST().S.fuori || document.visibilityState !== "visible") return;
    try {
      const n = (await ST().api("/api/studio/auto/novita")) || {};
      const S = ST().S;
      for (const x of L(n.da_dire).slice(0, 3)) {
        A.nuove.add(x.auto_id);
        const b = ST().bolla("🔔 " + x.titolo + (x.testo ? " — " + x.testo : ""), "avviso");
        if (b) b.insertAdjacentHTML("beforeend", ` <button class="st-btn pic leggero" data-sa-apri="${esc(x.auto_id)}">Guarda</button>`);
      }
      const primo = L(n.da_dire)[0];
      if (primo && !n.silenzio && !S.occupato && !S.audio) ST().parla(primo.titolo + (L(n.da_dire).length > 1 ? `. E altre ${L(n.da_dire).length - 1} dalle tue ricerche.` : ". Corrisponde a una tua ricerca."));
    } catch (e) { if (e.status === 400 || e.status === 403) { clearInterval(A.giro); return; } }   /* senza accesso alle auto: si smette */
    if (ST().S.tab === "auto" && !A.aperta) {
      const conta = () => A.nuove.size + Object.keys(A.cambiate).length + Object.keys(A.sparite).length;
      const prima = conta();
      await carica(true);
      const scrive = document.activeElement && document.activeElement.closest && document.activeElement.closest("#sa-filtri");
      if (conta() !== prima && !scrive) ST().rendiTab();
      else { const l = document.querySelector(".sa-live"); if (l) l.innerHTML = "<i></i>In tempo reale · " + esc(new Date(A.ultimo).toLocaleTimeString("it-IT", {hour: "2-digit", minute: "2-digit"})); }
    }
  }
  function avviaGiro() { clearInterval(A.giro); A.giro = setInterval(giro, OGNI_MS); }
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && A.ultimo && Date.now() - A.ultimo > OGNI_MS) giro(); });

  /* ---------- quello che dice Jarvis va sullo schermo ---------- */
  async function schermo(sch) {
    if (!sch || !ST()) return;
    const S = ST().S;
    if (sch.auto) {
      const x = sch.auto;
      A.aperta = null; A.titolo = x.titolo || null; A.ids = L(x.ids).length ? x.ids : null;
      if (!A.ids) {
        const f = x.filtri || {}, nf = {};
        if (L(f.marche).length) nf.marca = f.marche.join(", ");
        if (f.modello) nf.modello = f.modello;
        if (f.versione) nf.versione = f.versione;
        for (const [k, q] of [["min", "prezzo_min"], ["max", "prezzo_max"], ["kmMax", "km_max"], ["kmMin", "km_min"], ["annoMin", "anno_min"], ["annoMax", "anno_max"], ["raggio", "raggio"], ["guadagno_min", "guadagno_min"]]) if (f[k]) nf[q] = f[k];
        if (L(f.carb).length) nf.carburante = f.carb[0];
        for (const k of ["cambio"]) if (f[k]) nf[k] = f[k];
        if (f.stato && f.stato !== "tutte") nf.stato = f.stato;
        if (f.zona && f.zona !== "tutte") nf.zona = f.zona;
        if (f.vicino_a) nf.vicino_a = f.vicino_a;                 /* «zona Milano»: i km della Distanza si contano da lì */
        if (f.sezione && f.sezione !== "affari") nf.sezione = f.sezione;
        if (x.nuove_ore) nf.nuove_ore = x.nuove_ore;
        if (x.che_mi_piacciono) nf.che_mi_piacciono = 1;
        nf.testo = [nf.marca, nf.modello, nf.versione].filter(Boolean).join(" ");
        if (!nf.testo) delete nf.testo;
        A.f = nf; mem.set("f", A.f);
      }
      if (x.ordina) A.ordina = x.ordina;
      A.prezzi = null; A.nuove = new Set(); A.cambiate = {}; A.sparite = {};
      A.dati = null; A.err = ""; const arrivano = carica(false), su = () => ST().dallAlto ? ST().dallAlto("auto") : window.scrollTo(0, 0); su(); vai();                                 /* subito nella sezione («Carico le auto…»), poi l'elenco */
      await arrivano;
      if (window.matchMedia("(max-width:979px)").matches && document.getElementById("st-jarvis")) document.getElementById("st-jarvis").classList.remove("aperto");
      su(); await vai(); su();
    }
    if (sch.auto_aperta) {
      if (window.matchMedia("(max-width:979px)").matches && document.getElementById("st-jarvis")) document.getElementById("st-jarvis").classList.remove("aperto");
      await apri(sch.auto_aperta);
    }
    if (sch.comprata) { delete S.dati.stock; ST().toast("Messa nello stock del gestionale"); }
  }
  function mostra(out) {
    /* risposte con le auto di cerca_affari: le schede vanno nel pannello (le apre schermo()), in chat solo un rimando */
    if (out && out.schermo && out.schermo.auto) {
      const b = ST().bolla(`Le ${out.schermo.auto.totale != null ? num(out.schermo.auto.totale) + " " : ""}auto sono nella sezione Occasioni`, "lui");
      if (b) b.classList.add("sa-rimando");
      return true;
    }
    return false;
  }

  async function tab() {
    if (A.aperta) { setTimeout(barraNome, 0); return vistaDettaglio(A.aperta); }
    if (!A.dati && A.carica) return vistaElenco();
    if (!A.dati || Date.now() - A.ultimo > OGNI_MS) await carica(!!A.dati);
    return vistaElenco();
  }
  function daIndirizzo() { const m = location.hash.match(/auto=(\d+)/); if (m && ST()) apri(m[1]); }
  window.addEventListener("hashchange", daIndirizzo);
  window.StudioAuto = {schermo, mostra, daStoria, elenco: () => { A.aperta = null; }, apri, carica, giro, contatta, stato: A};
  if (window.Studio && window.Studio.registraTab) window.Studio.registraTab("auto", "Occasioni", tab);
  else (window.StudioEstensioni = window.StudioEstensioni || []).push({tab: "auto", etichetta: "Occasioni", render: tab});
  avviaGiro();
  setTimeout(daIndirizzo, 600);
})();
