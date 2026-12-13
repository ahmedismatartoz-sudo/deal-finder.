/* Skovo Studio, modulo browser (studio_browser.py): «Jarvis sta usando il tuo browser».
   - pannello sempre in vista mentre Jarvis lavora nel Chrome del salone: anteprima dal vivo (ultima schermata), passo
     corrente, STOP grande; richieste di conferma («Sto per cliccare Invia ordine…» Sì / No) e di aiuto («entra tu
     nell'account, poi Fatto, continua») grandi e dette a voce; a fine lavoro l'esito in chat e a voce;
   - registro di ogni azione con le schermate ridotte;
   - sezione «Browser»: siti consentiti a Jarvis (il salone li aggiunge e li toglie), estensione accesa sì/no, ultimi
     compiti;
   - se Studio è aperto nello stesso Chrome dell'estensione, le passa la chiave e la avvisa subito di un compito nuovo
     (e dello STOP) senza aspettare il suo giro di 30 secondi. */
"use strict";
(function () {
  const St = window.Studio;
  if (!St) return;
  const {api, esc, toast, S} = St;
  const L = x => Array.isArray(x) ? x : [];
  const B = {stato: null, timer: 0, visto: "", aperto: null, detto: {}, finiti: new Set(), est: null, inviata: false, occupato: false, qui: "", quiT: 0};

  /* ---------- estensione nello stesso Chrome (ponte.js) ---------- */
  const allEstensione = (tipo, extra) => { try { window.postMessage({skovo: "skovo-gestionale", tipo, ...(extra || {})}, location.origin); } catch (e) {} };
  /* semplice 13/12: Studio aperto nello stesso browser dell'estensione -> lo dice al server (versione e Jarvis acceso
     sì/no), così «apri autoscout» parte subito qui, o Jarvis risponde subito «accendi Jarvis nel browser» invece di
     restare in attesa. Al massimo una volta al minuto, o quando cambia. */
  const diQui = (jarvis) => {
    const chiave = B.est + ":" + jarvis;
    if (B.qui === chiave && Date.now() - (B.quiT || 0) < 60000) return;
    B.qui = chiave; B.quiT = Date.now();
    api("/api/studio/browser/qui", {method: "POST", body: {versione: B.est, jarvis}}).catch(() => {});
  };
  window.addEventListener("message", e => {
    if (e.source !== window || !e.data || e.data.skovo !== "skovo-estensione") return;
    if (e.data.tipo === "pronta") {
      const prima = B.est;
      B.est = String(e.data.versione || "");
      if (!prima) allEstensione("browser_via");          // risponde "browser": dice se Jarvis è acceso in questo browser
      if (S.tab === "browser") St.rendiTab();
    }
    if (e.data.tipo === "browser" && B.est) {
      const spento = !e.data.ok && /non è acceso/i.test(String(e.data.errore || ""));
      diQui(spento ? false : e.data.ok ? true : null);
    }
  });

  /* ---------- stato dal server ---------- */
  async function leggi() {
    if (S.fuori || !S.token) return null;
    try { B.stato = await api("/api/studio/browser"); } catch (e) { return null; }
    const st = B.stato || {};
    if (st.chiave && !B.inviata) { B.inviata = true; allEstensione("ciao", {chiave: st.chiave}); }
    return st;
  }
  function prossimo(ms) { clearTimeout(B.timer); B.timer = setTimeout(giro, ms); }
  async function giro() {
    if (document.hidden) return prossimo(4000);
    const st = await leggi();
    disegna(st);
    prossimo(st && st.attivo ? 1500 : 5000);
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden) prossimo(50); });

  /* ---------- pannello ---------- */
  function pannello() {
    let p = document.getElementById("stb");
    if (!p) {
      p = document.createElement("section");
      p.id = "stb"; p.className = "stb"; p.setAttribute("aria-live", "polite"); p.setAttribute("aria-label", "Jarvis nel browser");
      p.hidden = true;
      document.body.appendChild(p);
    }
    return p;
  }
  const telefono = () => matchMedia("(max-width: 979px)").matches;
  function vibra() { try { navigator.vibrate && navigator.vibrate([120, 80, 120]); } catch (e) {} }
  function diUnaVolta(chiave, testo) {
    if (!testo || B.detto[chiave]) return;
    B.detto[chiave] = true;
    try { St.parla(testo); } catch (e) {}
  }
  function riga(v) {
    const icona = {azione: "•", pensiero: "💬", conferma: "✋", avviso: "⚠️", sospetto: "🛡️", fine: "🏁"}[v.tipo] || "•";
    return `<li class="stb-r ${esc(v.tipo)}"><span class="stb-ora">${esc(v.t)}</span><span class="stb-ic" aria-hidden="true">${icona}</span>
      <span class="stb-tx">${esc(v.testo)}</span>${v.mini ? `<img class="stb-mini" alt="" loading="lazy" src="${esc(v.mini)}">` : ""}</li>`;
  }
  function registroHtml(c, aperto) {
    const reg = L(c.registro);
    if (!reg.length) return "";
    return `<details class="stb-reg"${aperto ? " open" : ""}><summary>Cosa ho fatto (${reg.length})</summary>
      <ol>${reg.slice().reverse().map(riga).join("")}</ol></details>`;
  }
  function disegna(st) {
    const p = pannello();
    const c = st && (st.attivo || st.ultimo);
    if (!c || (B.finiti.has(c.id) && !st.attivo)) { p.hidden = true; document.body.classList.remove("stb-on"); return; }
    if (B.aperto === null) B.aperto = !telefono();
    const attivo = !!st.attivo;
    const conf = c.conferma, dom = c.domanda;
    if (conf || dom || c.estensione_manca) B.aperto = true;      /* semplice: «Non trovo l'estensione» si vede subito */
    if (attivo && c.id !== B.visto) {
      B.visto = c.id;
      allEstensione("browser_via");                         // stesso Chrome: parte subito
    }
    if (conf) { vibra(); diUnaVolta("c" + conf.id, conf.riassunto + " Confermi?"); }
    if (dom) diUnaVolta("d" + c.id + dom.testo, (dom.tipo === "login" ? "Serve te: " : "") + dom.testo);
    if (!attivo && !B.detto["f" + c.id]) {
      B.detto["f" + c.id] = true;
      const testo = c.stato === "finito" ? (c.esito || "Finito.") : `${c.stato_testo}: ${c.motivo || c.esito || ""}`;
      /* unione 12/12: cose nel carrello -> propone il promemoria ("sì" a voce o il tasto: la frase va a Jarvis, che usa
         lo strumento promemoria); l'acquisto lo completa sempre il titolare */
      const pr = c.proposta;
      try {
        const b = St.bolla("🖥️ " + testo + (pr ? " " + pr.testo : ""), "lui");
        if (pr && b) b.insertAdjacentHTML("beforeend", `<div class="st-links"><button class="st-btn pic" data-sugg="${esc(pr.si)}">${esc(pr.tasto || "Ricordamelo")}</button></div>`);
        if (pr && St.proponi) St.proponi({si: pr.si});
        St.parla(testo + (pr ? " " + pr.testo : ""));
      } catch (e) {}
    }
    /* ondata4-browser-cloud: se l'estensione non si è mai vista, il tasto per installarla */
    const maiVista = st.estensione && !st.estensione.versione;
    const avviso = st.estensione && !st.estensione.viva && c.stato === "in_attesa_estensione"
      ? `<p class="stb-avv">Il Chrome del salone non risponde: aprilo sul PC del salone (estensione Skovo con «Jarvis può usare il browser» acceso).</p>`
        + (maiVista && !c.estensione_manca ? `<p class="stb-inst"><a class="st-btn pic" href="${esc(st.installa || "/estensione")}" target="_blank" rel="noopener">Installa l'estensione</a>
           <small>Sul PC del salone: la pagina /estensione ti guida in 4 passi.</small></p>` : "") : "";
    /* semplice 13/12: dopo 20 s senza estensione il server chiude il compito: qui i tasti grandi per sistemare */
    const manca = c.estensione_manca ? `<div class="stb-manca"><p class="stb-q">Non trovo l'estensione</p>
        <p>Il Chrome del salone non ha risposto. Se l'estensione non c'è, installala (2 minuti); se c'è, accendi «Jarvis può usare il browser».</p>
        <div class="stb-tasti"><a class="st-btn ok stb-big" href="${esc(c.installa || "/estensione")}" target="_blank" rel="noopener">Installa l'estensione</a>
        <a class="st-btn leggero stb-big" href="${esc((c.installa || "/estensione") + "#jarvis")}" target="_blank" rel="noopener">Accendi Jarvis nel browser</a></div></div>` : "";
    const cloud = c.braccio === "cloud";
    const sospetti = L(c.sospetti).length ? `<p class="stb-sosp">🛡️ Su una pagina c'era un testo che provava a darmi ordini: l'ho ignorato.</p>` : "";
    let centro = "";
    if (conf) {
      centro = `<div class="stb-conf" role="alertdialog" aria-label="Conferma"><p class="stb-q">${esc(conf.riassunto)}</p>
        <p class="stb-q2">Confermi?</p>
        <div class="stb-tasti"><button class="st-btn ok stb-big" data-stb="si" data-id="${esc(c.id)}" data-conf="${esc(conf.id)}">Sì, fallo</button>
        <button class="st-btn leggero stb-big" data-stb="no" data-id="${esc(c.id)}" data-conf="${esc(conf.id)}">No</button></div></div>`;
    } else if (dom) {
      centro = `<div class="stb-conf stb-dom"><p class="stb-q">${esc(dom.testo)}</p>
        ${dom.tipo === "login" ? `<p class="stb-q2">Entra tu nell'account nella finestra di Jarvis sul PC del salone, poi premi qui.</p>
          <div class="stb-tasti"><button class="st-btn ok stb-big" data-stb="fatto" data-id="${esc(c.id)}">Fatto, continua</button></div>`
        : `<form class="stb-risp" data-id="${esc(c.id)}"><input name="t" maxlength="300" placeholder="Rispondi a Jarvis" aria-label="Risposta">
           <button class="st-btn ok" type="submit">Invia</button></form>`}</div>`;
    }
    const anteprima = c.anteprima ? `<img class="stb-ant" alt="Quello che vede Jarvis adesso" src="${esc(c.anteprima)}">` : `<div class="stb-ant vuota">${attivo ? "Aspetto la prima schermata…" : ""}</div>`;
    const testa = `<div class="stb-testa">
        <button class="stb-apri" data-stb="apri" aria-expanded="${B.aperto ? "true" : "false"}">
          <span class="stb-pallino ${attivo ? "on" : ""}" aria-hidden="true"></span>
          <span class="stb-tit"><b>${attivo ? (cloud ? "Jarvis cerca dal suo browser" : "Jarvis sta usando il tuo browser") : c.estensione_manca ? "Non trovo l'estensione" : "Jarvis ha finito nel browser"}</b>
          <small>${esc(attivo ? (conf ? "Aspetta il tuo sì" : dom ? "Serve te" : c.adesso || c.stato_testo) : (c.stato === "finito" ? c.esito || c.stato_testo : `${c.stato_testo}: ${c.motivo || ""}`))}</small></span></button>
        ${attivo ? `<button class="st-btn stb-stop" data-stb="stop" data-id="${esc(c.id)}">■ STOP</button>` : `<button class="st-btn leggero pic" data-stb="chiudi" data-id="${esc(c.id)}">Chiudi</button>`}
      </div>`;
    const corpo = !B.aperto ? "" : `<div class="stb-corpo">
        <p class="stb-ob"><b>Compito:</b> ${esc(c.obiettivo)}</p>
        ${avviso}${manca}${centro}
        ${c.estensione_manca ? "" : `<div class="stb-vista">${anteprima}<div class="stb-info">
          ${c.braccio_testo ? `<span class="st-tag stb-braccio ${cloud ? "cloud" : ""}">${cloud ? "☁️" : "💻"} ${esc(c.braccio_testo)}</span>` : ""}
          ${c.sito ? `<span class="st-tag">${esc(c.sito)}</span>` : ""}
          <span class="stb-passo">Passo ${esc(c.passi)} di massimo ${esc(c.passi_max)}</span>
          <span class="stb-adesso">${esc(c.adesso || "")}</span></div></div>`}
        ${!attivo && c.esito ? `<p class="stb-esito">${esc(c.esito)}</p>` : ""}${!attivo && c.motivo && c.stato !== "finito" && !c.estensione_manca ? `<p class="stb-avv">${esc(c.motivo)}</p>` : ""}
        ${sospetti}${registroHtml(c, false)}</div>`;
    const html = testa + corpo;
    const firma = html.replace(/src="data:[^"]{40,}"/g, m => m.length + m.slice(-40));
    if (p.dataset.firma !== firma) {
      const reg = p.querySelector(".stb-reg"), eraAperto = reg && reg.open;
      const focus = document.activeElement && p.contains(document.activeElement) && document.activeElement.name === "t" ? document.activeElement.value : null;
      p.innerHTML = html;
      p.dataset.firma = firma;
      if (eraAperto) { const r = p.querySelector(".stb-reg"); if (r) r.open = true; }
      if (focus !== null) { const i = p.querySelector(".stb-risp input"); if (i) { i.value = focus; i.focus(); } }
    }
    p.classList.toggle("aperto", !!B.aperto);
    p.classList.toggle("chiede", !!(conf || dom));
    p.classList.toggle("fatto", !attivo && c.stato === "finito");
    p.hidden = false;
    document.body.classList.add("stb-on");
  }

  /* ---------- tocchi ---------- */
  document.addEventListener("click", async e => {
    const t = e.target.closest("[data-stb]");
    if (!t) return;
    const d = t.dataset;
    try {
      if (d.stb === "apri") { B.aperto = !B.aperto; return disegna(B.stato); }
      if (d.stb === "chiudi") { B.finiti.add(d.id); return disegna(B.stato); }
      if (B.occupato) return;
      B.occupato = true;
      if (d.stb === "stop") {
        allEstensione("browser_stop");
        t.textContent = "Fermo…";
        await api("/api/studio/browser/ferma", {body: {id: d.id}});
        toast("Fermato");
      } else if (d.stb === "si" || d.stb === "no") {
        await api("/api/studio/browser/decidi", {body: {id: d.id, si: d.stb === "si", conferma: d.conf}});
        toast(d.stb === "si" ? "Ok, procedo" : "Ok, non lo faccio");
      } else if (d.stb === "fatto") {
        await api("/api/studio/browser/rispondi", {body: {id: d.id, testo: "fatto, sono entrato: continua"}});
        toast("Riprendo");
      } else if (d.stb === "sugg-sito") {
        const st = await api("/api/studio/browser?siti=1");
        await api("/api/studio/browser/siti", {body: {siti: L(st.siti).concat([d.sito]).join(",")}});
        toast("Aggiunto: ora Jarvis può lavorare su " + d.sito); St.rendiTab();
      } else if (d.stb === "via-sito") {
        const st = await api("/api/studio/browser?siti=1");
        await api("/api/studio/browser/siti", {body: {siti: L(st.siti).filter(x => x !== d.sito).join(",")}});      // testo: Studio accetta solo valori semplici
        toast("Tolto"); St.rendiTab();
      }
    } catch (err) { toast(err.message); }
    finally { B.occupato = false; prossimo(100); }
  });
  document.addEventListener("submit", async e => {
    const f = e.target;
    if (f.classList && f.classList.contains("stb-risp")) {
      e.preventDefault();
      const v = String(new FormData(f).get("t") || "").trim();
      if (!v) return;
      try { await api("/api/studio/browser/rispondi", {body: {id: f.dataset.id, testo: v}}); toast("Riprendo"); } catch (err) { toast(err.message); }
      return prossimo(100);
    }
    if (f.id === "stb-siti") {
      e.preventDefault();
      const v = String(new FormData(f).get("sito") || "").trim();
      if (!v) return;
      try {
        const st = await api("/api/studio/browser?siti=1");
        const o = await api("/api/studio/browser/siti", {body: {siti: L(st.siti).concat(v.split(/[\s,;]+/)).join(",")}});
        toast("Aggiunto: ora Jarvis può lavorare su " + L(o.siti).slice(-1)[0]); St.rendiTab();
      } catch (err) { toast(err.message); }
    }
    if (f.id === "stb-prova") {
      e.preventDefault();
      const v = String(new FormData(f).get("ob") || "").trim();
      if (!v) return;
      try { const o = await api("/api/studio/browser/avvia", {body: {obiettivo: v}}); toast(o.frase || "Parto"); B.aperto = true; prossimo(50); }
      catch (err) { toast(err.message); }
    }
  });

  /* ---------- sezione «Browser» ---------- */
  const soldi = v => (Number(v) || 0).toFixed(2).replace(".", ",");
  async function render() {
    const st = (await api("/api/studio/browser?siti=1")) || {};
    const est = st.estensione || {};
    const qui = B.est ? `In questo Chrome c'è l'estensione ${esc(B.est)}.` : "";
    const statoEst = est.viva ? `<p class="st-ok">✓ Il browser del salone è pronto${est.versione ? ` (estensione ${esc(est.versione)})` : ""}.</p>`
      : `<p>Il browser del salone non si è fatto sentire negli ultimi minuti. Sul computer del salone: Chrome aperto, estensione Skovo
         aggiornata (versione <b>1.3.0</b> o più nuova) e, nelle sue impostazioni, «Jarvis può usare il browser» acceso. ${qui}</p>
         <div class="st-azioni"><a class="st-btn pic" href="${esc((st.installa || "/estensione") + (est.prontezza === "spenta" || est.prontezza === "silenzio" ? "#jarvis" : ""))}" target="_blank" rel="noopener">${est.prontezza === "spenta" || est.prontezza === "silenzio" ? "Accendi Jarvis nel browser" : "Installa l'estensione"}</a></div>`;   /* semplice */
    const siti = L(st.siti);
    /* ondata4-browser-cloud: i due browser di Jarvis */
    const cl = st.cloud || {};
    const dueBrowser = `<div class="st-card"><h2>I due browser di Jarvis</h2><ul class="stb-regole">
        <li>☁️ <b>Il suo browser nel cloud</b>: per cercare ricambi, confrontare prezzi, leggere un annuncio o controllare un sito pubblico.
          Parte subito, senza il tuo computer, sempre vuoto (niente tuoi account). ${cl.ok ? `<span class="st-ok">✓ Pronto${cl.nome ? ` (${esc(cl.nome)}${cl.dove ? ", " + esc(cl.dove) : ""})` : ""}.</span>` : "<span>Non ancora acceso: lo attiva Skovo con una chiave.</span>"}</li>
        <li>💻 <b>Il tuo Chrome</b> (estensione Skovo): per carrello e ordini a tuo nome, messaggi, annunci e aree riservate dove sei già entrato.
          ${est.viva ? '<span class="st-ok">✓ Pronto.</span>' : (!est.versione ? `<a class="st-btn pic" href="${esc(st.installa || "/estensione")}" target="_blank" rel="noopener">Installa l'estensione</a>` : "")}</li>
        <li>Jarvis sceglie da solo e te lo dice; puoi anche dire «fallo dal mio Chrome».</li></ul></div>`;
    return `${dueBrowser}<div class="st-card"><h2>Jarvis nel browser del salone</h2>
        <p>Per le cose che non hanno un collegamento con Skovo (siti dei fornitori di ricambi, area concessionari, messaggi dei
        portali) Jarvis lavora nel Chrome del salone come una persona: guarda, legge, clicca, scrive. Diglielo e basta:</p>
        <ul class="stb-es"><li>«Ordina 2 pastiglie anteriori della Panda su ricambi-rossi.it»</li><li>«Controlla i messaggi su AutoScout24»</li>
        <li>«Metti nel carrello su Amazon 2 tappetini per la Panda»</li>
        <li>«Rinnova l'annuncio della Golf su Subito»</li></ul>
        <form class="st-form" id="stb-prova"><label class="st-campo largo">Oppure scrivilo qui<input name="ob" maxlength="600" placeholder="Cosa deve fare Jarvis nel browser"></label>
          <div class="st-campo st-tasti"><button class="st-btn" type="submit">Vai</button></div></form>
        ${statoEst}</div>
      <div class="st-card"><h2>Le regole che non cambiano</h2><ul class="stb-regole">
        <li>✋ Prima di <b>inviare, ordinare, cancellare o pubblicare</b> ti chiede il sì, con il riassunto.</li>
        <li>🛒 <b>Aggiungi al carrello</b> lo fa da solo; <b>Acquista ora, Procedi all'ordine, Paga</b> non li preme mai: l'acquisto lo completi tu (e se vuoi te lo ricorda).</li>
        <li>🔑 <b>Password e codici</b> non li scrive mai: se serve entrare in un account entri tu.</li>
        <li>🏦 <b>Mai banche</b> o siti di pagamento, e solo i siti qui sotto.</li>
        <li>🛡️ Se una pagina prova a dargli ordini, non li esegue e te lo dice.</li>
        <li>■ <b>STOP</b> sempre: qui in Studio, nell'icona Skovo e nel tasto rosso nella sua finestra.</li>
        <li>🌙 Da solo mai dalle 22 alle 8. Al massimo ${esc(soldi(st.spesa_giorno_max))} $ di AI al giorno per il browser (oggi ${esc(soldi(st.spesa_oggi))} $).</li></ul></div>
      <div class="st-card"><h2>Siti dove Jarvis può lavorare</h2>
        ${siti.length ? siti.map(s => `<div class="st-riga"><div class="t"><b>${esc(s)}</b></div>
          <div class="n"><button class="st-btn pic leggero" data-stb="via-sito" data-sito="${esc(s)}">Togli</button></div></div>`).join("")
          : '<p class="st-vuoto">Nessun sito: aggiungi quelli dei tuoi fornitori.</p>'}
        ${L(st.siti_suggeriti).length ? `<p class="stb-sugg-t">Suggeriti:</p><div class="stb-sugg">${L(st.siti_suggeriti).map(x =>
          `<button class="st-chip" data-stb="sugg-sito" data-sito="${esc(x)}">+ ${esc(x)}</button>`).join("")}</div>` : ""}
        <form class="st-form" id="stb-siti"><label class="st-campo largo">Aggiungi un sito<input name="sito" maxlength="200" inputmode="url" placeholder="ricambi-rossi.it"></label>
          <div class="st-campo st-tasti"><button class="st-btn" type="submit">Aggiungi</button></div></form></div>
      <div class="st-card"><h2>Ultimi lavori nel browser</h2>
        ${L(st.recenti).length ? L(st.recenti).map(c => `<div class="st-riga"><div class="t"><b>${esc(c.obiettivo)}</b>
          <small>${esc(c.creato)} · ${esc(c.stato_testo)} · ${esc(c.passi)} passi${c.esito ? " · " + esc(c.esito) : c.motivo ? " · " + esc(c.motivo) : ""}</small></div></div>`).join("")
          : '<p class="st-vuoto">Ancora niente.</p>'}</div>`;
  }

  const stile = document.createElement("style");
  stile.textContent = `
.stb{position:fixed;z-index:40;right:16px;bottom:16px;width:400px;max-width:calc(100vw - 32px);box-sizing:border-box;background:var(--card);color:var(--ink);
  border-radius:var(--r-card,18px);box-shadow:var(--sh-3,0 8px 30px rgba(0,0,0,.25));border:2px solid #b3261e;max-height:calc(100vh - 32px);display:flex;flex-direction:column;overflow:hidden}
.stb[hidden]{display:none}
.stb.chiede{border-color:#c27c0e;box-shadow:0 0 0 4px rgba(194,124,14,.25),var(--sh-3,0 8px 30px rgba(0,0,0,.25))}
.stb-testa{display:flex;align-items:center;gap:8px;padding:10px 10px 10px 12px}
.stb-apri{flex:1;min-width:0;display:flex;align-items:center;gap:10px;border:0;background:transparent;color:inherit;text-align:left;cursor:pointer;padding:4px 0;min-height:44px}
.stb-tit{min-width:0}.stb-tit b{display:block;font:600 15px/20px var(--body,inherit)}
.stb-tit small{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;color:var(--muted);font-size:13px;line-height:18px;overflow:hidden;overflow-wrap:anywhere}
.stb.fatto{border-color:var(--good,#1a7f37)}
.stb-pallino{flex:none;width:12px;height:12px;border-radius:50%;background:var(--muted)}
.stb-pallino.on{background:#d93025;animation:stb-pulsa 1.2s ease-in-out infinite alternate}
@keyframes stb-pulsa{from{opacity:1}to{opacity:.35}}
.stb-stop{flex:none;background:#b3261e!important;color:#fff!important;font-weight:800;min-height:48px;min-width:96px;font-size:16px;border-radius:14px}
.stb-corpo{overflow:auto;padding:0 14px 14px;display:flex;flex-direction:column;gap:10px}
.stb-ob{margin:0;font-size:14px;overflow-wrap:anywhere}
.stb-vista{display:flex;flex-direction:column;gap:6px}
.stb-ant{width:100%;aspect-ratio:16/10;object-fit:contain;object-position:top;background:var(--fill);border-radius:12px;border:1px solid var(--line,rgba(0,0,0,.1))}
.stb-ant.vuota{display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:13px}
.stb-info{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;font-size:13px;color:var(--muted)}
.stb-adesso{flex-basis:100%;color:var(--ink);font-size:14px;overflow-wrap:anywhere}
.stb-conf{background:color-mix(in srgb,#c27c0e 14%,var(--card));border-radius:14px;padding:14px}
.stb-manca{background:color-mix(in srgb,#b3261e 10%,var(--card));border-radius:14px;padding:14px;margin:6px 0}.stb-manca p{margin:4px 0}.stb-manca .stb-tasti a{text-decoration:none;text-align:center}
.stb-q{margin:0;font:600 17px/24px var(--body,inherit);overflow-wrap:anywhere}
.stb-q2{margin:6px 0 0;font-size:15px}
.stb-tasti{display:flex;gap:10px;margin-top:12px}
.stb-big{flex:1;min-height:56px;font-size:18px;border-radius:14px}
.stb-risp{display:flex;gap:8px;margin-top:10px}.stb-risp input{flex:1;min-width:0;min-height:44px;font-size:16px;border-radius:10px;border:1px solid var(--line,#ccc);padding:0 10px;background:var(--card);color:var(--ink)}
.stb-avv{margin:0;color:var(--warn,#9a5236);font-size:14px}
.stb-sosp{margin:0;font-size:14px}
.stb-sugg-t{margin:8px 0 4px;color:var(--muted);font:var(--t-foot,13px/18px inherit)}
.stb-sugg{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:8px}
.stb-esito{margin:0;font:600 15px/22px var(--body,inherit);overflow-wrap:anywhere}
.stb-reg summary{cursor:pointer;font-weight:600;padding:6px 0;min-height:32px}
.stb-reg ol{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px}
.stb-r{display:grid;grid-template-columns:auto auto 1fr;gap:4px 8px;font-size:13px;align-items:start;border-top:1px solid var(--line,rgba(0,0,0,.08));padding-top:6px}
.stb-ora{color:var(--muted);font-variant-numeric:tabular-nums}
.stb-tx{overflow-wrap:anywhere}
.stb-r.sospetto .stb-tx,.stb-r.avviso .stb-tx{color:var(--warn,#9a5236)}
.stb-mini{grid-column:3;width:160px;max-width:100%;border-radius:8px;border:1px solid var(--line,rgba(0,0,0,.1))}
.stb-braccio.cloud{background:color-mix(in srgb,#1a73e8 14%,var(--card))}
.stb-inst{margin:0;display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center}.stb-inst small{color:var(--muted)}
.stb-inst .st-btn{min-height:44px;display:inline-flex;align-items:center;font-weight:700}
.stb-es{margin:6px 0 10px;padding-left:20px}.stb-es li{margin:3px 0}
.stb-regole{list-style:none;margin:0;padding:0}.stb-regole li{padding:6px 0;border-top:1px solid var(--line,rgba(0,0,0,.08))}.stb-regole li:first-child{border-top:0}
@media (max-width:979px){
  .stb{left:8px;right:8px;bottom:max(8px,env(safe-area-inset-bottom));width:auto;max-width:none;max-height:80vh}
  .stb:not(.aperto){bottom:max(92px,calc(env(safe-area-inset-bottom) + 84px))}
  .stb-testa{padding:6px 6px 6px 12px}
  .stb-ant{max-height:30vh}
  .stb.chiede .stb-ant{max-height:22vh}
}`;
  document.head.appendChild(stile);
  St.registraTab("browser", "Browser", render);
  prossimo(800);
})();
