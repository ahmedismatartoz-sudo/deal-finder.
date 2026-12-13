/* Skovo Studio, scheda "Il tuo sito" (modulo studio_sito.py): il sito del salone costruito e guidato da qui e da Jarvis.
   - in alto: stato (online, visibile su Google, visite, richieste) e le richieste arrivate dal sito con la risposta pronta;
   - "Costruisci con Jarvis": frasi pronte, modifiche in bozza, Pubblica (UNA conferma), storico e Annulla;
   - anteprima della bozza: tocca una parte del sito e di' cosa cambiare (la richiesta va a Jarvis);
   - Google: come appare, ultime auto (in evidenza, correggi il testo); impostazioni, orari, dominio e i passi per Google.
   Tutto quello che arriva dal server passa da esc(); i link solo del sito, https, tel:, mailto: o wa.me. */
"use strict";
(function () {
  const ST = () => window.Studio;
  const esc = s => ST().esc(s);
  const eur = n => ST().eur(n);
  const L = x => Array.isArray(x) ? x : [];
  const linkOk = u => /^(https:\/\/|tel:|mailto:|\/(?![\/\\]))/i.test(String(u ?? "").trim());  /* ondata4-sicurezza: anche "/\\sito.it" (il browser lo apre come //sito.it) */
  const sicuro = u => linkOk(u) ? esc(String(u).trim()) : "#";
  const P = {dati: null, tocco: null, larghezza: "telefono", percorso: "/", azione: null};
  const GIORNI = {"1": "Lun", "2": "Mar", "3": "Mer", "4": "Gio", "5": "Ven", "6": "Sab", "7": "Dom"};
  const NOMI_EL = {"testi.home_titolo": "il titolo della home", "testi.home_sottotitolo": "il sottotitolo della home",
    "testi.chi_siamo": "il testo Chi siamo", "testi.officina_intro": "il testo dell'officina", "testi.permuta_intro": "il testo della permuta",
    "testi.finanziamento_intro": "il testo del finanziamento", "testi.contatti_intro": "il testo dei contatti", "testi.auto_intro": "il testo dell'elenco auto",
    "stile.logo_testo": "il logo", "copertina": "la foto di copertina", "promo": "le promozioni", "faq": "le domande frequenti",
    "servizi": "i servizi", "prezzi_officina": "i prezzi dell'officina", "articoli": "gli articoli"};
  const nomeEl = k => NOMI_EL[k] || (k.startsWith("pagina.") ? `la pagina «${k.slice(7)}»` : k.startsWith("articolo.") ? "l'articolo" : "questa parte");
  const FRASI = ["Fammi il sito del salone", "Cambia il colore in blu", "Metti la Golf in evidenza sul sito",
    "Aggiungi una promozione: tagliando scontato fino al 31 dicembre", "Scrivi un articolo su come scegliere un'auto usata",
    "Aggiungi una pagina per il noleggio", "Come siamo messi su Google?", "Chi mi ha scritto dal sito?"];

  function orariTesto(o) { return Object.fromEntries(Object.keys(GIORNI).map(g => [g, L((o || {})[g]).map(f => `${f[0]}-${f[1]}`).join(", ")])); }
  function orariDa(form, pref) {
    const out = {};
    for (const g of Object.keys(GIORNI)) {
      const v = String(form.elements[`${pref}_${g}`]?.value || "").trim();
      out[g] = v && !/^chiuso$/i.test(v) ? v.split(/[,;]+/).map(x => x.trim()).filter(Boolean).map(x => x.split(/\s*[-–]\s*/)) : [];
    }
    return out;
  }

  function richieste(d) {
    const r = L(d.richieste);
    if (!r.length) return '<p class="st-vuoto">Nessuna richiesta dal sito, per ora. Arrivano qui, nei Clienti e negli avvisi.</p>';
    return r.slice(0, 20).map(x => `<div class="st-riga sw-riga${x.stato === "gestita" ? " sw-fatta" : ""}"><div class="t">
        <b>${esc(x.nome)} <span class="st-tag ${x.da_confermare ? "urg" : ""}">${esc(x.tipo_txt)}${x.da_confermare ? " · da confermare" : ""}</span></b>
        <small>${esc(x.auto_titolo || "")}${x.giorno && x.tipo !== "tagliando" ? ` · ${esc(x.giorno.split("-").reverse().join("/"))} ${esc(x.ora || "")}` : ""}${x.messaggio ? ` · ${esc(x.messaggio)}` : ""} · ${esc(x.creato || "")}</small></div>
      <div class="n sw-tasti">${x.da_confermare ? `<button class="st-btn pic ok" data-sw-conferma="${esc(x.id)}">Conferma</button>` : ""}
        ${x.whatsapp ? `<a class="st-btn pic wa" href="${sicuro(x.whatsapp)}" target="_blank" rel="noopener">WhatsApp</a>` : ""}
        ${x.tel ? `<a class="st-btn pic leggero" href="${sicuro(x.tel)}">Chiama</a>` : ""}
        ${x.mailto ? `<a class="st-btn pic leggero" href="${sicuro(x.mailto)}">Email</a>` : ""}
        ${x.stato === "nuova" ? `<button class="st-btn pic leggero" data-sw-fatta="${esc(x.id)}">Fatto</button>` : ""}</div></div>`).join("");
  }

  function costruzione(d) {
    const c = d.costruzione || {};
    const note = L(c.note);
    return `<div class="st-card sw-costruisci"><h2>Costruisci con Jarvis</h2>
      <p class="st-vuoto">Dillo a voce o tocca una frase: le modifiche vanno in bozza, le vedi nell'anteprima e vanno online solo quando dici «pubblica».</p>
      <div class="sw-frasi">${FRASI.map(f => `<button class="st-chip" data-sw-frase="${esc(f)}">${esc(f)}</button>`).join("")}</div>
      ${note.length ? `<h3>In bozza (non ancora online)</h3><ul class="sw-note">${note.map(n => `<li>${esc(n)}</li>`).join("")}</ul>
        ${P.azione ? `<div class="st-azione"><p>${esc(P.azione.riassunto)}</p><div><button class="st-btn ok" data-sw-si="${esc(P.azione.azione_id)}">Sì, pubblica</button>
          <button class="st-btn leggero" data-sw-no="${esc(P.azione.azione_id)}">No</button></div></div>`
        : `<div class="st-azioni"><button class="st-btn ok" data-sw-pubblica="1">Pubblica</button><button class="st-btn leggero" data-sw-scarta="1">Butta via la bozza</button></div>`}`
      : '<p class="st-vuoto">Nessuna modifica in attesa: l\'anteprima è uguale al sito online.</p>'}
      ${L(c.storico).length ? `<h3>Ultime pubblicazioni</h3>${L(c.storico).map(v => `<div class="st-riga"><div class="t"><b>${esc(v.nota)}</b><small>${esc(v.quando)}</small></div></div>`).join("")}
        <div class="st-azioni"><button class="st-btn leggero" data-sw-annulla="1">Annulla l'ultima modifica</button></div>` : ""}</div>`;
  }

  function anteprimaCard(d) {
    const t = P.tocco;
    return `<div class="st-card sw-ant"><h2>Anteprima</h2>
      <p class="st-vuoto">Tocca una parte del sito (titolo, testo, foto, promozioni...) e di' cosa cambiare.</p>
      <div class="st-azioni"><button class="st-btn pic ${P.larghezza === "telefono" ? "" : "leggero"}" data-sw-largo="telefono">Telefono</button>
        <button class="st-btn pic ${P.larghezza === "pc" ? "" : "leggero"}" data-sw-largo="pc">PC</button>
        <button class="st-btn pic leggero" data-sw-vai="/">Home</button><button class="st-btn pic leggero" data-sw-vai="/auto">Auto</button>
        <button class="st-btn pic leggero" data-sw-vai="/officina">Officina</button><button class="st-btn pic leggero" data-sw-vai="/contatti">Contatti</button></div>
      ${t ? `<form class="st-form sw-tocco" id="sw-tocco"><p><b>Hai toccato ${esc(nomeEl(t.el))}</b>${t.testo ? `: «${esc(t.testo.slice(0, 120))}»` : ""}</p>
        <label class="st-campo largo">Cosa cambio?<input name="cosa" placeholder="es. scrivi: Le migliori usate di Sesto" autocomplete="off"></label>
        <div class="st-campo st-tasti"><button class="st-btn" type="submit">Chiedi a Jarvis</button><button class="st-btn leggero" type="button" data-sw-tocco-via="1">Lascia stare</button></div></form>` : ""}
      <div class="sw-cornice ${P.larghezza}"><iframe id="sw-frame" title="Anteprima del sito" sandbox="allow-same-origin"></iframe></div></div>`;
  }

  function google(d) {
    const a = d.anteprima || {}, i = d.indicizzazione || {};
    const auto = L(d.ultime_auto);
    return `<div class="st-card"><h2>Su Google</h2>
      <div class="sw-g"><small>${esc(a.url)}</small><b>${esc(a.titolo)}</b><p>${esc(a.descrizione)}</p></div>
      <div class="st-num"><div><b>${esc(i.pagine_sitemap)}</b><small>pagine per Google</small></div><div><b>${esc(i.auto_online)}</b><small>auto online</small></div>
        <div><b>${i.indicizzabile ? "Sì" : "No"}</b><small>visibile su Google</small></div><div><b>${i.google_codice ? "Sì" : "No"}</b><small>Search Console</small></div></div>
      <p>${esc(i.testo)} ${i.ultima_notifica_bing ? `Ultimo avviso a Bing: ${esc(i.ultima_notifica_bing)}.` : ""}</p>
      <div class="st-azioni"><button class="st-btn leggero" data-sw-frase="Come siamo messi su Google?">Come siamo messi su Google?</button>
        <a class="st-btn leggero" href="${sicuro(d.link_sitemap)}" target="_blank" rel="noopener">Sitemap</a></div>
      <h3>Ultime auto pubblicate</h3>${auto.length ? auto.map(x => `<div class="st-riga sw-riga"><div class="t"><b>${esc(x.titolo)} · ${eur(x.prezzo)}</b>
          <small>${esc(x.google_titolo)}</small>
          <details><summary>${x.testo_da === "mano" ? "Descrizione (tua)" : x.testo_da === "ai" ? "Descrizione (scritta da Jarvis)" : "Descrizione"}</summary>
            <form class="st-form" data-sw-testo="${esc(x.id)}"><label class="st-campo largo"><textarea name="testo" rows="5">${esc(x.descrizione)}</textarea></label>
            <div class="st-campo st-tasti"><button class="st-btn pic" type="submit">Salva il testo</button></div></form></details></div>
        <div class="n sw-tasti"><button class="st-btn pic ${x.in_evidenza ? "" : "leggero"}" data-sw-evid="${esc(x.id)}" data-si="${x.in_evidenza ? "0" : "1"}">${x.in_evidenza ? "★ In evidenza" : "☆ Evidenza"}</button>
          <a class="st-btn pic leggero" href="${sicuro(x.link)}" target="_blank" rel="noopener">Apri</a></div></div>`).join("")
        : '<p class="st-vuoto">Nessuna auto in vendita: quando ne metti una nel gestionale, la pagina nasce da sola.</p>'}</div>`;
  }

  function impostazioni(d) {
    const im = d.impostazioni || {}, sal = d.salone || {}, o = d.orari || {}, dom = d.dominio || {};
    const os = orariTesto(o.salone), oo = orariTesto(o.officina);
    const riga = (pref, v) => Object.keys(GIORNI).map(g => `<label class="st-campo sw-or">${GIORNI[g]}<input name="${pref}_${g}" value="${esc(v[g])}" placeholder="chiuso"></label>`).join("");
    const gd = d.guida || {};
    return `<div class="st-card"><h2>Impostazioni del sito</h2><form class="st-form" id="sw-imp">
        <label class="st-campo largo"><span><input type="checkbox" name="indicizzabile" ${sal.indicizzabile ? "checked" : ""}> Fatti trovare su Google</span></label>
        <label class="st-campo">WhatsApp del salone<input name="whatsapp" type="tel" value="${esc(im.whatsapp || "")}" placeholder="${esc(sal.telefono || "")}"></label>
        <label class="st-campo">Email per i clienti<input name="email_pubblica" type="email" value="${esc(im.email_pubblica || "")}"></label>
        <label class="st-campo largo"><span><input type="checkbox" name="officina_attiva" ${im.officina_attiva !== false ? "checked" : ""}> Officina sul sito</span></label>
        <label class="st-campo largo">Servizi dell'officina (uno per riga)<textarea name="servizi" rows="4">${esc(d.servizi || "")}</textarea></label>
        <h3 class="largo">Orari del salone <small>(es. 9:00-12:30, 15:00-19:00)</small></h3>${riga("s", os)}
        <h3 class="largo">Orari dell'officina</h3>${riga("o", oo)}
        <label class="st-campo">Codice di Google (Search Console)<input name="google_verifica" value="${esc(im.google_verifica || "")}" placeholder="incolla il codice o il meta tag"></label>
        <label class="st-campo">Codice di Bing<input name="bing_verifica" value="${esc(im.bing_verifica || "")}"></label>
        <label class="st-campo">Il tuo dominio<input name="dominio" value="${esc(im.dominio || "")}" placeholder="www.iltuosalone.it" autocapitalize="none"></label>
        <div class="st-campo st-tasti"><button class="st-btn" type="submit">Salva</button>
          ${im.dominio ? `<button class="st-btn leggero" type="button" data-sw-dominio="1">Controlla il dominio</button>` : ""}</div></form>
      ${im.dominio ? `<p>${dom.verificato ? `✓ ${esc(im.dominio)} funziona${dom.controllato_il ? ` (controllato ${esc(dom.controllato_il)})` : ""}.` : `${esc(im.dominio)} non punta ancora a Skovo.`}</p>` : ""}
      <details><summary>Come collegare il tuo dominio</summary><ol>${L(gd.dominio).map(x => `<li>${esc(x)}</li>`).join("")}</ol></details>
      <details><summary>Come collegare Google Search Console</summary><ol>${L(gd.google).map(x => `<li>${esc(x)}</li>`).join("")}</ol></details>
      <details><summary>Bing</summary><ol>${L(gd.bing).map(x => `<li>${esc(x)}</li>`).join("")}</ol></details></div>`;
  }

  async function tab() {
    const d = (await ST().api("/api/studio/sito")) || {};
    P.dati = d;
    if (!d.sito) {
      return `<div class="st-card"><h2>Il tuo sito</h2><p>Il sito del salone si costruisce da solo con le auto dello stock. Dimmi i dati e lo preparo.</p>
        <form class="st-form" id="sw-crea"><label class="st-campo">Nome del salone<input name="nome" required></label>
        <label class="st-campo">Indirizzo<input name="indirizzo"></label><label class="st-campo">Comune<input name="comune"></label>
        <label class="st-campo">Provincia<input name="provincia" maxlength="2"></label><label class="st-campo">Telefono<input name="telefono" type="tel"></label>
        <div class="st-campo st-tasti"><button class="st-btn" type="submit">Prepara il sito</button></div></form>
        <p class="st-vuoto">Oppure dillo a Jarvis: «fammi il sito del salone».</p></div>`;
    }
    const i = d.indicizzazione || {}, v = d.visite || {};
    setTimeout(caricaAnteprima, 30);
    return `<div class="st-card sw-testa"><h2>Il tuo sito</h2>
        <div class="st-num"><div><b>${esc(i.auto_online)}</b><small>auto online</small></div><div><b>${esc(v.visite)}</b><small>visite in 7 giorni</small></div>
          <div><b>${esc(d.richieste_aperte)}</b><small>richieste nuove</small></div><div><b>${i.indicizzabile ? "Sì" : "No"}</b><small>su Google</small></div></div>
        <div class="st-azioni"><a class="st-btn" href="${sicuro(d.link)}" target="_blank" rel="noopener">Apri il sito</a>
          ${d.da_confermare ? `<span class="st-tag urg">${esc(d.da_confermare)} da confermare</span>` : ""}</div></div>
      <div class="st-card"><h2>Richieste dal sito</h2>${richieste(d)}</div>
      ${costruzione(d)}${anteprimaCard(d)}${google(d)}${impostazioni(d)}`;
  }

  /* anteprima: la pagina della bozza dentro una cornice senza script (sandbox); i tocchi li legge questa pagina */
  async function caricaAnteprima() {
    const fr = document.getElementById("sw-frame"), d = P.dati;
    if (!fr || !d || !d.costruzione) return;
    const base = String(d.costruzione.anteprima || "");
    const m = base.match(/^(\/salone\/[a-z0-9-]+)(\/[^?]*)?\?anteprima=([a-f0-9]+)$/);
    if (!m) return;
    const url = m[1] + (P.percorso === "/" ? "" : P.percorso) + "?anteprima=" + m[3];
    try {
      const r = await fetch(url, {headers: {Accept: "text/html"}});
      fr.srcdoc = await r.text();
    } catch (e) { return; }
    fr.onload = () => {
      const doc = fr.contentDocument;
      if (!doc) return;
      doc.addEventListener("click", ev => {
        const el = ev.target.closest("[data-el]");
        const a = ev.target.closest("a[href]");
        ev.preventDefault();
        if (el) {
          P.tocco = {el: el.getAttribute("data-el"), testo: (el.innerText || el.getAttribute("alt") || "").trim()};
          ST().rendiTab();
          return;
        }
        if (a) {
          const h = a.getAttribute("href") || "";
          const p = h.match(/^\/salone\/[a-z0-9-]+(\/[^?#]*)?/);
          if (p) { P.percorso = p[1] || "/"; caricaAnteprima(); }
        }
      }, true);
    };
  }

  async function azione(path) {
    P.azione = (await ST().api(path, {method: "POST", body: {}})) || null;
    return ST().rendiTab();
  }
  async function clic(e) {
    const t = e.target.closest("[data-sw-frase],[data-sw-conferma],[data-sw-fatta],[data-sw-pubblica],[data-sw-scarta],[data-sw-annulla],[data-sw-si],[data-sw-no],[data-sw-evid],[data-sw-largo],[data-sw-vai],[data-sw-tocco-via],[data-sw-dominio]");
    if (!t || !ST()) return;
    const ds = t.dataset;
    try {
      if (ds.swFrase) return ST().chiedi(ds.swFrase);
      if (ds.swConferma) { const o = (await ST().api(`/api/studio/sito/richieste/${encodeURIComponent(ds.swConferma)}/conferma`, {method: "POST", body: {}})) || {};
        ST().toast(o.risposta || "Confermata"); if (o.whatsapp && linkOk(o.whatsapp)) window.open(o.whatsapp, "_blank", "noopener"); return ST().rendiTab(); }
      if (ds.swFatta) { await ST().api(`/api/studio/sito/richieste/${encodeURIComponent(ds.swFatta)}/fatta`, {method: "POST", body: {}}); return ST().rendiTab(); }
      if (ds.swPubblica) return await azione("/api/studio/sito/pubblica");
      if (ds.swAnnulla) return await azione("/api/studio/sito/annulla");
      if (ds.swScarta) { const o = (await ST().api("/api/studio/sito/scarta", {method: "POST", body: {}})) || {}; ST().toast(o.risposta || "Fatto"); return ST().rendiTab(); }
      if (ds.swSi) { const o = (await ST().api(`/api/studio/azioni/${encodeURIComponent(ds.swSi)}/conferma`, {method: "POST"})) || {};
        P.azione = null; ST().toast(o.risposta || "Fatto"); return ST().rendiTab(); }
      if (ds.swNo) { await ST().api(`/api/studio/azioni/${encodeURIComponent(ds.swNo)}/annulla`, {method: "POST"}); P.azione = null; return ST().rendiTab(); }
      if (ds.swEvid) { const o = (await ST().api("/api/studio/sito/evidenza", {body: {id: Number(ds.swEvid), togli: ds.si === "0"}})) || {};
        ST().toast(o.risposta || "Fatto"); return ST().rendiTab(); }
      if (ds.swLargo) { P.larghezza = ds.swLargo; return ST().rendiTab(); }
      if (ds.swVai) { P.percorso = ds.swVai; return caricaAnteprima(); }
      if (ds.swToccoVia) { P.tocco = null; return ST().rendiTab(); }
      if (ds.swDominio) { const o = (await ST().api("/api/studio/sito/dominio", {method: "POST", body: {}})) || {}; ST().toast(o.risposta || ""); return ST().rendiTab(); }
    } catch (err) { ST().toast(err.message, "errore"); }
  }
  async function invia(e) {
    const f = e.target;
    if (!f || !ST() || !(f.id === "sw-imp" || f.id === "sw-crea" || f.id === "sw-tocco" || f.dataset.swTesto)) return;
    e.preventDefault();
    const d = Object.fromEntries(new FormData(f).entries());
    try {
      if (f.id === "sw-tocco") {
        const cosa = String(d.cosa || "").trim();
        if (!cosa) return ST().toast("Scrivi cosa cambiare");
        const t = P.tocco || {};
        P.tocco = null;
        ST().chiedi(`Sul sito, ${nomeEl(t.el)}${t.testo ? ` (ora: "${t.testo.slice(0, 200)}")` : ""} [parte: ${t.el}]: ${cosa}`);
        return;
      }
      if (f.id === "sw-crea") { await ST().api("/api/studio/sito/proposta", {body: d}); ST().toast("Sito preparato: guarda l'anteprima"); return ST().rendiTab(); }
      if (f.dataset.swTesto) { const o = (await ST().api("/api/studio/sito/testo", {body: {id: Number(f.dataset.swTesto), testo: d.testo}})) || {};
        ST().toast(o.risposta || "Salvato"); return ST().rendiTab(); }
      const corpo = {indicizzabile: !!d.indicizzabile, officina_attiva: !!d.officina_attiva, whatsapp: d.whatsapp || "",
        email_pubblica: d.email_pubblica || "", servizi: d.servizi || "", google_verifica: d.google_verifica || "",
        bing_verifica: d.bing_verifica || "", dominio: d.dominio || "", orari: {salone: orariDa(f, "s"), officina: orariDa(f, "o")}};
      const o = (await ST().api("/api/studio/sito/impostazioni", {body: corpo})) || {};
      ST().toast(o.risposta || "Salvato"); return ST().rendiTab();
    } catch (err) { ST().toast(err.message, "errore"); }
  }
  document.addEventListener("click", clic);
  document.addEventListener("submit", invia);
  if (window.Studio && window.Studio.registraTab) window.Studio.registraTab("sito", "Il tuo sito", tab);
  else (window.StudioEstensioni = window.StudioEstensioni || []).push({tab: "sito", etichetta: "Il tuo sito", render: tab});
})();
