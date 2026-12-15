/* Skovo Studio, scheda "Portali" (studio_portali.py): dove vanno le auto (mini-sito, Google, Facebook/Instagram,
   Subito, AutoScout24, Facebook Marketplace, Automobile.it, Autosupermarket, mobile.de), collegato o no e COME
   (automatico, feed, estensione Chrome, chiave ufficiale), stato dell'estensione, cosa è pubblicato dove, errori.
   "Collega" spiega 2-3 passi semplici. Nessuna password dei portali passa di qui: entri tu sul sito del portale.
   Se questa pagina è aperta nel Chrome con l'estensione, le si dà la chiave (per la coda "pubblica a voce") e si
   mostra se sei entrato nei portali (sì/no, lo sa solo l'estensione). */
"use strict";
(function () {
  const St = window.Studio;
  if (!St) return;
  const {api, esc, toast, finestra, chiudi} = St;
  const L = x => Array.isArray(x) ? x : [];
  const linkOk = u => /^https?:\/\//i.test(String(u ?? "").trim());
  const P = {dati: null, qui: null, chiave: null};
  const COME = {automatico: "Automatico", feed: "Con il feed", estensione: "Con l'estensione", api: "Chiave ufficiale"};
  const ICONA = {sito: "🌐", google: "🔎", meta: "📣", subito: "🟠", autoscout24: "🟡", facebook: "🛒", automobile: "🚗",
                 autosupermarket: "🛍️", mobilede: "🇩🇪"};
  const HOME = {subito: "https://www.subito.it/", autoscout24: "https://www.autoscout24.it/", facebook: "https://www.facebook.com/marketplace/",
                automobile: "https://www.automobile.it/", autosupermarket: "https://www.autosupermarket.it/", mobilede: "https://www.mobile.de/"};
  const CHIP = {pubblicato: "verde", da_aggiornare: "urg", richiesto: "", compilato: "", da_togliere: "urg", fuori: "spento", tolto: "spento"};

  /* ---------- estensione in QUESTO browser (ponte.js): chiave per la coda e "sei entrato" ---------- */
  window.addEventListener("message", e => {
    if (e.source !== window || e.origin !== location.origin || !e.data || e.data.skovo !== "skovo-estensione") return;
    if (e.data.tipo === "pronta") {
      P.qui = {versione: e.data.versione, accessi: e.data.accessi || {}};
      const el = document.getElementById("stp-qui");
      if (el) el.innerHTML = quiHtml();
    }
  });
  function salutaEstensione(chiave) {
    if (!chiave || P.chiave === chiave) return;
    P.chiave = chiave;
    try { window.postMessage({skovo: "skovo-gestionale", tipo: "ciao", chiave}, location.origin); } catch (e) {}
  }
  function quiHtml() {
    if (!P.qui) return `<small>Su questo dispositivo l'estensione non c'è (dal telefono è normale: serve il computer del salone).</small>`;
    const nomi = Object.fromEntries(L((P.dati || {}).portali).map(p => [p.id, p.nome]));
    const acc = Object.entries(P.qui.accessi || {}).filter(([k]) => nomi[k]);
    return `<small>✅ Su questo computer l'estensione è attiva${P.qui.versione ? " (versione " + esc(P.qui.versione) + ")" : ""}.</small>
      ${acc.length ? `<div class="stp-chips">${acc.map(([k, v]) => `<span class="st-tag ${v && v.loggato ? "verde" : "urg"}">${esc(nomi[k])}: ${v && v.loggato ? "sei entrato" : "non sei entrato"}</span>`).join("")}</div>` : ""}`;
  }

  /* ---------- pagina ---------- */
  function estensioneCard(e) {
    const st = e.stato === "accesa" ? "verde" : e.stato === "spenta" ? "urg" : "";
    return `<div class="st-card stp-est"><h2>Estensione Chrome</h2>
      <div class="stp-est-riga"><span class="stp-luce ${esc(e.stato)}" aria-hidden="true"></span>
        <div><b>${esc(e.testo)}</b><small>Lei apre i portali nel tuo Chrome (dove sei già entrato), compila l'annuncio e tu premi Pubblica. Toglie gli annunci quando glielo dici.</small></div></div>
      <div id="stp-qui">${quiHtml()}</div>
      <div class="st-azioni"><a class="st-btn pic ${st === "verde" ? "leggero" : ""}" href="${esc(e.scarica || "/estensione")}" target="_blank" rel="noopener">Installa l'estensione</a>
        <button class="st-btn pic leggero" data-stp-guida-est>Come si installa</button></div></div>`;
  }
  function tessera(p) {
    const n = [p.pubblicate ? `${p.pubblicate} pubblicat${p.pubblicate === 1 ? "a" : "e"}` : "",
               p.in_coda ? `${p.in_coda} in attesa` : "", p.in_uscita ? `${p.in_uscita} in uscita` : ""].filter(Boolean).join(" · ");
    const btn = p.modo === "automatico" || (p.modo === "feed" && p.collegato)
      ? `<button class="st-btn pic leggero" data-stp-collega="${esc(p.id)}">Come funziona</button>`
      : `<button class="st-btn pic ${p.collegato || p.fermo ? "leggero" : ""}" data-stp-collega="${esc(p.id)}">${p.collegato || p.fermo ? "Dettagli" : "Collega"}</button>`;
    /* 15/12: collegato ma con Chrome spento = «fermo», non «Non collegato» (non c'è niente da ricollegare) */
    return `<div class="stp-tess ${p.collegato || p.fermo ? "si" : "no"}" data-stp-portale="${esc(p.id)}">
      <div class="stp-tess-t"><span class="stp-ico" aria-hidden="true">${ICONA[p.id] || "•"}</span><b>${esc(p.nome)}</b>
        <span class="st-tag ${p.collegato ? "verde" : ""}"${p.fermo ? ' title="Parte appena Chrome con l\'estensione è acceso"' : ""}>${p.collegato ? "Collegato" : p.fermo ? "Collegato · fermo, accendi Chrome" : "Non collegato"}</span></div>
      <small class="stp-come">${esc(COME[p.modo] || p.modo)} · ${esc(p.testo || "")}</small>
      ${n ? `<small class="stp-num">${esc(n)}</small>` : ""}
      ${p.errore ? `<small class="st-tag urg">${esc(p.errore)}</small>` : ""}${p.avviso ? `<small class="st-tag urg">${esc(p.avviso)}</small>` : ""}
      <div class="stp-tess-a">${btn}</div></div>`;
  }
  function feedCard(link) {
    link = link || {};
    const riga = (t, u, nota) => u ? `<div class="stp-link"><div><b>${esc(t)}</b><small>${esc(nota)}</small></div>
      <button class="st-btn pic leggero" data-stp-copia="${esc(u)}">Copia link</button></div>` : "";
    return `<div class="st-card"><h2>Link dei feed</h2>
      <p class="st-vuoto">Si incollano una volta sola nel sito che li legge: poi lo stock si aggiorna da solo.</p>
      ${riga("Google (annunci auto)", link.google, "Google Merchant Center")}
      ${riga("Facebook e Instagram", link.meta, "Meta Commerce Manager, catalogo Veicoli")}
      ${link.stock_xml ? riga("Feed dello stock (XML)", link.stock_xml, "privato: per chi importa il tuo stock (AutoScout24, multipubblicatori)")
        + riga("Feed dello stock (CSV)", link.stock_csv, "lo stesso, in tabella") : ""}
      <div class="st-azioni"><button class="st-btn pic ${link.stock_xml ? "leggero" : ""}" data-stp-feed>${link.stock_xml ? "Nuovo link privato (il vecchio smette)" : "Crea il link privato dello stock"}</button></div></div>`;
  }
  function autoCard(auto) {
    auto = L(auto);
    return `<div class="st-card"><h2>Dove sono le tue auto</h2>
      ${auto.length ? `<p class="st-vuoto">Dì a Jarvis «metti la Golf su Subito» o «togli la Panda da AutoScout».</p>` + auto.map(a => `<div class="st-riga stp-auto"><div class="t"><b>${esc(a.titolo)}</b>
        <div class="stp-chips">${L(a.dove).map(d => {
          const t = `${esc(d.nome)}: ${esc(d.testo)}`;
          const u = d.apri || d.url;
          return linkOk(u) ? `<a class="st-tag ${CHIP[d.stato] ?? ""}" href="${esc(u)}" target="_blank" rel="noopener">${t}</a>` : `<span class="st-tag ${CHIP[d.stato] ?? ""}">${t}</span>`;
        }).join("")}</div></div></div>`).join("") : '<p class="st-vuoto">Nessuna auto in vendita.</p>'}</div>`;
  }
  async function render() {
    const d = await api("/api/studio/portali");
    P.dati = d || {};
    salutaEstensione(P.dati.chiave);
    const por = L(P.dati.portali);
    const collegati = por.filter(p => p.collegato || p.fermo).length;
    return `${estensioneCard(P.dati.estensione || {})}
      <div class="st-card"><h2>Portali · ${collegati} di ${por.length} collegati</h2>
        <p class="st-vuoto">Le password le metti solo tu, sui siti dei portali. Io non le vedo e non le chiedo.</p>
        <div class="stp-griglia">${por.map(tessera).join("")}</div></div>
      ${feedCard(P.dati.link)}${autoCard(P.dati.auto)}`;
  }
  St.registraTab("portali", "Portali", render);

  /* ---------- "Collega": 2-3 passi ---------- */
  const passiHtml = arr => `<ol class="stp-passi">${L(arr).map(x => `<li>${esc(x)}</li>`).join("")}</ol>`;
  function apriCollega(id) {
    const p = L((P.dati || {}).portali).find(x => x.id === id);
    if (!p) return;
    const link = (P.dati || {}).link || {};
    let corpo = `<p class="stp-sotto">${esc(COME[p.modo] || p.modo)} · ${esc(p.testo || "")}</p>${passiHtml(p.passi)}`;
    let piede = "";
    if (p.id === "google" || p.id === "meta") {
      const u = p.id === "google" ? link.google : link.meta;
      corpo += u ? `<div class="stp-link"><div><b>Il tuo link</b><small>${esc(u)}</small></div><button class="st-btn pic" data-stp-copia="${esc(u)}">Copia link</button></div>`
                 : `<p class="st-tag urg">Prima compila la scheda Salone nel gestionale.</p>`;
    } else if (HOME[p.id]) {
      piede = `<a class="st-btn" href="${esc(HOME[p.id])}" target="_blank" rel="noopener">Apri ${esc(p.nome)}</a>
        ${p.collegato || p.fermo ? `<button class="st-btn leggero" data-stp-scollega="${esc(p.id)}">Non lo uso più</button>`
                      : `<button class="st-btn leggero" data-stp-usa="${esc(p.id)}">Fatto, lo uso</button>`}`;
      if (p.ufficiale) {
        corpo += `<h3>Collegamento ufficiale (facoltativo)</h3>${passiHtml(p.ufficiale)}`;
        if (p.id === "mobilede") {
          corpo += `<form class="st-form" id="stp-chiave"><label class="st-campo">Numero cliente mobile.de<input name="cliente" inputmode="numeric" autocomplete="off"></label>
            <label class="st-campo">Utente dell'API<input name="utente" autocomplete="off"></label>
            <label class="st-campo">Password dell'API<input name="password" type="password" autocomplete="new-password"></label>
            <div class="st-campo largo"><button class="st-btn" type="submit">Prova e collega</button></div></form><div id="stp-chiave-out"></div>`;
        } else if (link.stock_xml) {
          corpo += `<div class="stp-link"><div><b>Feed dello stock</b><small>${esc(link.stock_xml)}</small></div><button class="st-btn pic" data-stp-copia="${esc(link.stock_xml)}">Copia link</button></div>`;
        } else {
          corpo += `<div class="st-azioni"><button class="st-btn pic" data-stp-feed>Crea il link del feed dello stock</button></div>`;
        }
      }
    }
    finestra(`${ICONA[p.id] || ""} ${p.nome}`, corpo, piede);
  }

  async function rifai() { delete St.S.dati.portali; if (St.S.tab === "portali") St.rendiTab(); }
  async function manda(path, body, msg) {
    try { const out = await api(path, {method: "POST", body: body || {}}); if (msg || (out && out.frase)) toast(msg || out.frase); await rifai(); return out; }
    catch (e) { toast(e.message); return null; }
  }
  async function copia(u) {
    try { await navigator.clipboard.writeText(u); toast("Link copiato"); }
    catch (e) { finestra("Copia il link", `<p style="overflow-wrap:anywhere;user-select:all">${esc(u)}</p>`); }
  }

  document.addEventListener("click", async e => {
    const b = e.target.closest("[data-stp-collega],[data-stp-usa],[data-stp-scollega],[data-stp-feed],[data-stp-copia],[data-stp-guida-est]");
    if (!b) return;
    const ds = b.dataset;
    if (ds.stpCollega) return apriCollega(ds.stpCollega);
    if (ds.stpCopia) return copia(ds.stpCopia);
    if (ds.stpUsa) { chiudi(); return manda("/api/studio/portali/usa", {portale: ds.stpUsa, si: true}, "Collegato: me ne accorgo appena lo apri nel Chrome con l'estensione"); }
    if (ds.stpScollega) { chiudi(); return manda("/api/studio/portali/scollega", {portale: ds.stpScollega}, "Tolto dai portali che usi"); }
    if (ds.stpFeed !== undefined) { chiudi(); return manda("/api/studio/portali/feed", {}, "Link del feed pronto"); }
    if (ds.stpGuidaEst !== undefined) return finestra("Installare l'estensione", passiHtml([
      "Sul computer del salone tocca «Installa l'estensione»: si apre una pagina con un tasto (o 4 passi illustrati).",
      "Segui la pagina finché dice «Estensione installata ✓».",
      "Apri Studio una volta da quel Chrome: l'estensione si collega da sola."]));
  });
  document.addEventListener("submit", async e => {
    if (e.target.id !== "stp-chiave") return;
    e.preventDefault();
    const f = e.target, o = {portale: "mobilede"};
    new FormData(f).forEach((v, k) => { o[k] = String(v).trim(); });
    const out = document.getElementById("stp-chiave-out");
    if (out) out.innerHTML = '<p class="st-vuoto">Provo la chiave con mobile.de…</p>';
    try {
      const r = await api("/api/studio/portali/chiave", {method: "POST", body: o});
      f.reset(); chiudi(); toast((r && r.frase) || "Collegato"); rifai();
    } catch (err) { if (out) out.innerHTML = `<p class="st-tag urg">${esc(err.message)}</p>`; }
  });
})();
