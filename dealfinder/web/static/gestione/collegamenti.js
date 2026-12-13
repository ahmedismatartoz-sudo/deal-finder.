/* ondata4-collegamenti: /gestione → «Collegamenti» (solo amministratori di Skovo).
   Area "semplice" (13/12): la pagina parte SEMPLICE:
   - «Collega tutto»: una cosa alla volta, un tasto grande, due righe, «Fatto» / «Salta per ora» (prima ciò che non
     richiede attese);
   - (A) «Una volta sola, per Skovo» (app e chiavi della piattaforma) e (B) «Per ogni salone» (un tasto «Collega»
     ciascuno, appena le app di A sono pronte), con i permessi chiesti al salone in una riga;
   - chiavi incollate QUI, salvate cifrate sul server (mai mostrate dopo), oppure nel gruppo «dealfinder-secrets» su
     Render (il servizio web ha raggiunto il limite di 300 variabili): tasto «Copia nome»;
   - «Genera» per le chiavi generate (notifiche, posta); «Sostituisci» e «Scollega»; per salvare serve la password
     ripetuta da meno di 15 minuti; registro delle modifiche; «Fai spazio» (variabili che nessun codice usa); avvisi.
   La vista tecnica di prima (tutte le schede, «Prova») resta sotto «Tutti i dettagli».
   Caricato PRIMA di app.js: usa api(), esc(), toast(), state e $view di app.js solo quando viene chiamato. */
"use strict";

const COLL_STATI = { attivo: ["Attivo", "coll-ok"], manca: ["Manca", "coll-manca"], da_verificare: ["Da verificare", "coll-verifica"] };
const collLink = (u) => /^(https:\/\/|\/)/.test(String(u || "")) ? String(u) : "#";
const COLL = { g: null, passo: null, ricevuta: null, vista: "semplice", saltati: new Set() };
try { COLL.saltati = new Set(JSON.parse(localStorage.getItem("coll.saltati") || "[]")); } catch (e) {}
const collSalvaSaltati = () => { try { localStorage.setItem("coll.saltati", JSON.stringify([...COLL.saltati])); } catch (e) {} };

/* ---------- vista tecnica (ondata 4) ---------- */
function collScheda(c) {
  const [et, cl] = COLL_STATI[c.stato] || [c.stato, ""];
  const vars = (c.variabili || []).map((v) => `<li><code>${esc(v.nome)}</code>
      <span class="coll-pill ${v.presente ? "coll-ok" : (v.obbligatoria ? "coll-manca" : "coll-facolt")}">${v.presente ? (v.fonte === "archivio" ? "c'è (qui, cifrata)" : "c'è") : (v.obbligatoria ? "manca" : "facoltativa")}</span>
      <button class="coll-copia" type="button" data-copia="${esc(v.nome)}" aria-label="Copia il nome ${esc(v.nome)}">Copia nome</button>
      <small>${esc(v.cosa)} · <b>${esc(v.dove)}</b></small></li>`).join("");
  const up = c.ultima_prova;
  return `<article class="coll-card" id="coll-${esc(c.id)}" data-stato="${esc(c.stato)}">
    <header><span class="coll-ic" aria-hidden="true">${esc(c.icona)}</span>
      <div class="coll-tit"><h3>${esc(c.nome)}</h3><p>${esc(c.serve)}</p></div>
      <span class="coll-stato ${cl}" title="${esc(c.motivo)}">${esc(et)}</span></header>
    <p class="coll-meta"><span>⏱ ${esc(c.tempo)}</span><span>€ ${esc(c.costo)}</span></p>
    ${vars ? `<ul class="coll-vars">${vars}</ul>` : `<p class="note">Nessuna variabile: è un passo a mano, si conferma con «Prova».</p>`}
    <details class="coll-passi"><summary>Come si fa (${(c.passi || []).length} passi)</summary>
      <ol>${(c.passi || []).map((p) => `<li>${esc(p)}</li>`).join("")}</ol>
      ${c.render ? `<p class="note"><b>Dove si mette:</b> ${esc(c.render)}</p>` : ""}
      ${(c.link || []).length ? `<p class="coll-link">${c.link.map((l) => `<a href="${esc(collLink(l.url))}" target="_blank" rel="noopener noreferrer">${esc(l.testo)} ↗</a>`).join("")}</p>` : ""}
    </details>
    <div class="coll-prova">
      ${c.prova ? `<button class="btn primary" data-coll-prova="${esc(c.id)}">Prova</button>` : ""}
      <p class="coll-esito ${up ? (up.ok ? "ok" : "ko") : ""}" role="status">${up ? `${up.ok ? "✓" : "✗"} ${esc(up.frase)} <small>(${esc(up.quando)})</small>` : ""}</p>
    </div></article>`;
}

async function viewTecnica(box) {
  let d;
  try { d = await api("/api/studio/admin/collegamenti"); }
  catch (err) { box.innerHTML = `<div class="empty error">${esc(err.message)}</div>`; return; }
  const k = d.conta || {};
  box.innerHTML = `<div class="coll-riass" role="group" aria-label="Riepilogo">
      <span class="coll-stato coll-ok">${esc(k.attivo || 0)} attivi</span><span class="coll-stato coll-verifica">${esc(k.da_verificare || 0)} da verificare</span>
      <span class="coll-stato coll-manca">${esc(k.manca || 0)} mancano</span>
      <button class="btn" data-coll-tutti>Prova tutti</button></div>
    <p class="note">Ordine consigliato: prima il gruppo 1 (subito), poi AVVIA le approvazioni del gruppo 2 (sono lunghe).
      La lista completa è in docs/studio_collegamenti_domani.md. Indirizzo del sito usato nei passi: <b>${esc(d.base)}</b></p>
    ${(d.gruppi || []).map((g) => {
      const qui = (d.collegamenti || []).filter((c) => c.gruppo === g.id);
      return qui.length ? `<h2>${esc(g.titolo)}</h2><div class="coll-griglia">${qui.map(collScheda).join("")}</div>` : "";
    }).join("")}`;
}

/* ---------- chiamate che scrivono: password ripetuta (15 minuti) ---------- */
async function collScrivi(path, body) {
  const fai = async () => {
    const headers = { "Content-Type": "application/json", Authorization: "Bearer " + state.token };
    if (COLL.ricevuta) headers["x-skovo-conferma"] = COLL.ricevuta;
    const res = await fetch(path, { method: "POST", headers, body: JSON.stringify(body || {}) });
    let data = null;
    try { data = await res.json(); } catch (e) {}
    return { res, data: data || {} };
  };
  let { res, data } = await fai();
  if (res.status === 403 && data.conferma) {
    const ok = await collChiediPassword();
    if (!ok) throw new Error("Serve la password per salvare");
    ({ res, data } = await fai());
  }
  if (res.status === 401) { logout(); throw new Error("Sessione scaduta: accedi di nuovo"); }
  if (!res.ok) throw new Error(data.error || "Errore del server (" + res.status + ")");
  return data;
}

function collChiediPassword() {
  return new Promise((fine) => {
    const d = document.createElement("div");
    d.className = "coll-modale"; d.setAttribute("role", "dialog"); d.setAttribute("aria-modal", "true"); d.setAttribute("aria-label", "Conferma con la password");
    d.innerHTML = `<form class="coll-modale-box">
      <h2>Per sicurezza, la tua password</h2>
      <p>Prima di salvare o cambiare una chiave la chiedo ogni 15 minuti.</p>
      <input type="password" name="pw" autocomplete="current-password" aria-label="Password di Skovo" required>
      <p class="coll-err" role="alert"></p>
      <div class="coll-azioni"><button class="btn primary coll-grande" type="submit">Conferma</button>
      <button class="btn" type="button" data-annulla>Annulla</button></div></form>`;
    document.body.appendChild(d);
    const f = d.querySelector("form"), inp = f.pw;
    setTimeout(() => inp.focus(), 30);
    const chiudi = (v) => { d.remove(); fine(v); };
    d.querySelector("[data-annulla]").onclick = () => chiudi(false);
    f.onsubmit = async (e) => {
      e.preventDefault();
      try {
        const r = await api("/api/studio/admin/segreti/conferma", { method: "POST", body: { password: inp.value } });
        inp.value = "";
        COLL.ricevuta = r.conferma;                       /* solo in memoria: chiudendo la pagina si richiede */
        chiudi(true);
      } catch (err) { f.querySelector(".coll-err").textContent = err.message; inp.select(); }
    };
  });
}

/* ---------- la procedura guidata ---------- */
const fonteTesto = (f) => f === "archivio" ? "salvata qui, cifrata" : f === "render" ? "su Render" : "";

function collCampo(c, passo) {
  const presente = c.presente;
  const input = c.righe > 1
    ? `<textarea name="${esc(c.nome)}" rows="${esc(c.righe)}" autocomplete="off" spellcheck="false" placeholder="${esc(c.esempio || "")}"></textarea>`
    : `<input name="${esc(c.nome)}" type="${c.segreto ? "password" : "text"}" autocomplete="off" spellcheck="false" placeholder="${esc(c.esempio || "")}">`;
  return `<div class="w-campo" data-campo="${esc(c.nome)}">
      <label><span>${esc(c.etichetta)}</span> <code>${esc(c.nome)}</code>
        <button class="coll-copia" type="button" data-copia="${esc(c.nome)}">Copia nome</button></label>
      ${presente ? `<p class="w-ce">✓ C'è (${esc(fonteTesto(c.fonte))}). <button class="btn" type="button" data-sostituisci="${esc(c.nome)}">Sostituisci</button>
        ${c.fonte === "archivio" ? `<button class="btn" type="button" data-scollega="${esc(c.nome)}">Scollega</button>` : ""}</p>
        <div class="w-nuovo" hidden>${input}</div>` : input}
    </div>`;
}

function collPassoHtml(p, i, tot) {
  const campi = (p.campi || []).filter((c) => c.archiviabile);
  const azione = p.genera
    ? (p.fatto ? `<p class="w-fatto">✓ Già generate (${esc(p.variabili.map((v) => fonteTesto(v.fonte)).filter(Boolean)[0] || "c'è")}).</p>`
               : `<button class="btn primary w-grande" data-genera="${esc(p.genera)}">Genera</button>`)
    : p.tasto ? `<a class="btn primary w-grande" href="${esc(collLink(p.tasto.url))}" target="_blank" rel="noopener noreferrer">${esc(p.tasto.testo)} ↗</a>` : "";
  const nomi = [...new Set([...(p.variabili || []).map((v) => v.nome), ...(p.campi || []).map((c) => c.nome)])];
  return `<section class="w-card" id="w-passo" data-passo="${esc(p.id)}" aria-labelledby="w-tit">
    <p class="w-n">Passo ${i + 1} di ${tot} · ${p.attesa ? "⏳ poi c'è un'approvazione da aspettare: avviala oggi" : "⚡ subito, senza attese"}</p>
    <h2 id="w-tit"><span aria-hidden="true">${esc(p.icona)}</span> ${esc(p.titolo)} ${p.fatto ? `<span class="coll-stato coll-ok">Fatto</span>` : ""}</h2>
    <p class="w-righe">${p.righe.map(esc).join("<br>")}</p>
    ${azione}
    ${(p.copia || []).map((c) => `<div class="w-copia"><span>${esc(c.etichetta)}</span><code>${esc(c.testo)}</code>
      <button class="coll-copia" type="button" data-copia="${esc(c.testo)}">Copia</button></div>`).join("")}
    ${campi.length ? `<form class="w-form" data-salva="${esc(p.id)}">${campi.map((c) => collCampo(c, p)).join("")}
      ${campi.some((c) => !c.presente) ? `<button class="btn primary" type="submit">Salva (cifrata)</button>` : `<button class="btn primary" type="submit" hidden>Salva (cifrata)</button>`}</form>` : ""}
    <p class="w-lucchetto">🔒 La chiave incollala solo qui (si salva cifrata e non si vede più) o su Render. Mai in una chat, nemmeno con Jarvis.</p>
    ${p.genera && !p.fatto ? `<details class="w-render"><summary>Preferisci metterle su Render?</summary>
      <p>Premi «Genera per Render»: ti mostro UNA volta il blocco da incollare in Environment Groups → «${esc(COLL.g.gruppo)}» → «Add from .env».</p>
      <button class="btn" data-genera-render="${esc(p.genera)}">Genera per Render</button><div class="w-blocco"></div></details>` : ""}
    ${!p.genera && nomi.length ? `<details class="w-render"><summary>Preferisci Render? Ecco dove cliccare</summary>
      <ol><li>Apri <a href="https://dashboard.render.com/env-groups" target="_blank" rel="noopener noreferrer">dashboard.render.com → Environment Groups</a>.</li>
        <li>Apri «${esc(COLL.g.gruppo)}» (NON il servizio «scovo»: ha raggiunto il limite di 300 variabili).</li>
        <li>«+ Add Environment Variable»: in «Key» incolla il nome (tasto qui sotto), in «Value» la chiave.</li>
        <li>«Save Changes» e scegli di rifare il deploy.</li></ol>
      <p class="w-nomi">${nomi.map((n) => `<button class="coll-copia" type="button" data-copia="${esc(n)}">Copia ${esc(n)}</button>`).join(" ")}</p></details>` : ""}
    <p class="coll-esito ${p.ultima_prova ? (p.ultima_prova.ok ? "ok" : "ko") : ""}" role="status" id="w-esito">${p.ultima_prova ? `${p.ultima_prova.ok ? "✓" : "✗"} ${esc(p.ultima_prova.frase)}` : ""}</p>
    <div class="w-piede"><button class="btn primary w-grande" data-w="fatto">Fatto ✓</button>
      <button class="btn" data-w="salta">Salta per ora</button></div>
  </section>`;
}

function collProssimo(daId) {
  const passi = COLL.g.passi;
  const i = passi.findIndex((p) => p.id === daId);                 /* -1 (nessuno): si parte dal primo */
  const dopo = passi.slice(i + 1).concat(passi.slice(0, i + 1));
  const p = dopo.find((x) => !x.fatto && !COLL.saltati.has(x.id)) || dopo.find((x) => !x.fatto);
  return p ? p.id : null;
}

function collDisegnaGuida() {
  const box = document.getElementById("w-box");
  if (!box || !COLL.g) return;
  const passi = COLL.g.passi;
  let i = passi.findIndex((p) => p.id === COLL.passo);
  if (i < 0) { COLL.passo = collProssimo(null); i = passi.findIndex((p) => p.id === COLL.passo); }
  box.innerHTML = i < 0 ? `<section class="w-card w-finito"><h2>🎉 Le app di Skovo sono tutte collegate</h2>
      <p class="w-righe">Ora ogni salone collega le sue cose con un tasto: guarda «Per ogni salone» qui sotto.</p></section>`
    : collPassoHtml(passi[i], i, passi.length);
}

function collRiga(p) {
  const st = p.fatto ? `<span class="coll-stato coll-ok">Fatto</span>` : COLL.saltati.has(p.id) ? `<span class="coll-stato coll-facolt">Saltato</span>` : `<span class="coll-stato coll-manca">Da fare</span>`;
  return `<li><button class="w-riga" data-apri="${esc(p.id)}"><span aria-hidden="true">${esc(p.icona)}</span>
      <span class="w-riga-t">${esc(p.titolo)}${p.attesa ? ` <small>⏳ approvazione</small>` : ""}</span>${st}</button></li>`;
}

function collSalone(s) {
  return `<li class="w-sal" data-sal="${esc(s.chiave)}"><span aria-hidden="true">${esc(s.ic)}</span>
    <div><b>${esc(s.nome)}</b>${s.permessi ? `<small>🔒 ${esc(s.permessi)}</small>` : ""}</div>
    ${s.pronto ? `<span class="coll-stato coll-ok">Pronto: il salone ha il tasto «Collega»</span>`
               : `<span class="coll-stato coll-verifica">Aspetta: ${esc(s.manca.join(", "))}</span>`}</li>`;
}

async function viewCollegamenti(passo) {
  if (passo) COLL.passo = String(passo);
  $view.innerHTML = `<h1>Collegamenti</h1>
    <p class="sub">Una cosa alla volta. Le chiavi si incollano qui e si salvano cifrate: non si vedono più, né qui né altrove.</p>
    <div class="coll-schede" role="tablist" aria-label="Vista">
      <button role="tab" class="btn" data-vista="semplice" aria-selected="${COLL.vista === "semplice"}">Semplice</button>
      <button role="tab" class="btn" data-vista="tecnica" aria-selected="${COLL.vista === "tecnica"}">Tutti i dettagli</button></div>
    <div id="coll"><p class="note">Carico…</p></div>`;
  const box = document.getElementById("coll");
  if (COLL.vista === "tecnica") { box.innerHTML = `<h2 class="coll-h">Collegamenti Studio</h2><div id="coll-tec"><p class="note">Carico…</p></div>`; return viewTecnica(document.getElementById("coll-tec")); }
  try { COLL.g = await api("/api/studio/admin/collegamenti/guida"); }
  catch (err) { box.innerHTML = `<div class="empty error">${esc(err.message)}</div>`; return; }
  if (!COLL.g || !Array.isArray(COLL.g.passi)) { box.innerHTML = `<div class="empty error">Risposta inattesa del server: ricarica la pagina.</div>`; return; }
  collDisegna();
}

function collDisegna() {
  const box = document.getElementById("coll"), g = COLL.g;
  if (!box || !g) return;
  const av = g.avvisi || [], sp = g.spazio || {}, ar = g.archivio || {};
  box.innerHTML = `
    ${av.length ? `<div class="coll-avvisi" role="alert"><b>Da sistemare</b><ul>${av.map((a) => `<li class="${a.grave ? "grave" : ""}">${esc(a.testo)}</li>`).join("")}</ul></div>` : ""}
    <div class="w-testa"><h2>Collega tutto</h2><span class="w-prog">${esc(g.fatti)} di ${esc(g.totale)} fatti</span>
      <div class="coll-barra" role="progressbar" aria-label="App di Skovo collegate" aria-valuemin="0" aria-valuemax="${esc(g.totale)}" aria-valuenow="${esc(g.fatti)}"><i style="width:${Math.round(100 * g.fatti / Math.max(1, g.totale))}%"></i></div></div>
    <div id="w-box"></div>
    <div class="w-colonne">
      <section><h2>A · Una volta sola, per Skovo</h2><p class="note">Le app e le chiavi della piattaforma: le fai tu, una volta.</p>
        <ul class="w-lista">${g.passi.map(collRiga).join("")}</ul></section>
      <section><h2>B · Per ogni salone</h2><p class="note">Il salone li collega da sé con un tasto «Collega» in Studio (entra col suo account). Prima del login legge cosa permette.</p>
        <ul class="w-lista">${(g.salone || []).map(collSalone).join("")}</ul></section></div>
    <details class="coll-spazio"><summary>Fai spazio su Render (${esc((sp.inutili || []).length)} variabili inutili)</summary>
      <p>Il servizio web ha un limite di ${esc(sp.limite || 300)} variabili. Queste non le legge nessun codice: cancellale dal servizio «scovo».</p>
      <p class="note">${esc(sp.come || "")}</p>
      <ul class="w-nomi-lista">${(sp.inutili || []).map((n) => `<li><code>${esc(n)}</code> <button class="coll-copia" type="button" data-copia="${esc(n)}">Copia nome</button></li>`).join("") || "<li>Nessuna: ottimo.</li>"}</ul>
      ${(sp.spostabili || []).length ? `<p>Queste si possono spostare nell'archivio cifrato (poi le cancelli da Render e liberi posto):</p>
        <ul class="w-nomi-lista">${sp.spostabili.map((n) => `<li><code>${esc(n)}</code> <button class="btn" type="button" data-sposta="${esc(n)}">Sposta nell'archivio</button></li>`).join("")}</ul>` : ""}
    </details>
    <details class="coll-registro"><summary>Registro delle modifiche</summary>
      <p class="note">Chi, quando, quale chiave. La chiave in sé non c'è mai. Chiave madre: ${esc(ar.madre || "")}.</p>
      <ul>${(ar.registro || []).map((r) => `<li><span>${esc(String(r.quando || "").slice(0, 16))}</span> <b>${esc(r.azione)}</b> ${esc(r.nome || "")} <small>${esc(r.chi_nome || r.chi || "")}</small></li>`).join("") || "<li>Nessuna modifica.</li>"}</ul></details>`;
  collDisegnaGuida();
}

async function collRicarica() {
  try { COLL.g = await api("/api/studio/admin/collegamenti/guida"); collDisegna(); } catch (err) { toast(err.message); }
}

async function collProva(id, btn) {
  const card = document.getElementById("coll-" + id);
  if (btn) { btn.disabled = true; btn.textContent = "Provo…"; }
  try {
    const r = await api("/api/studio/admin/collegamenti/prova", { method: "POST", body: { id } });
    if (card && r.collegamento) card.outerHTML = collScheda(r.collegamento);
    return r;
  } catch (err) {
    toast(err.message);
    if (btn) { btn.disabled = false; btn.textContent = "Prova"; }
    return null;
  }
}

async function collCopia(testo) {
  try { await navigator.clipboard.writeText(testo); toast("Copiato: " + (testo.length > 40 ? testo.slice(0, 40) + "…" : testo)); }
  catch (e) { window.prompt("Copia da qui:", testo); }
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-coll-prova],[data-coll-tutti],[data-copia],[data-vista],[data-apri],[data-w],[data-genera],[data-genera-render],[data-sostituisci],[data-scollega],[data-sposta]");
  if (!b) return;
  const d = b.dataset;
  if (d.copia !== undefined) return collCopia(d.copia);
  if (d.vista) { COLL.vista = d.vista; return viewCollegamenti(); }
  if (d.apri) { COLL.passo = d.apri; collDisegnaGuida(); document.getElementById("w-box").scrollIntoView({ behavior: "smooth", block: "start" }); return; }
  if (d.collProva) return collProva(d.collProva, b);
  if (d.collTutti !== undefined) {
    b.disabled = true;
    const ids = [...document.querySelectorAll("[data-coll-prova]")].map((x) => x.dataset.collProva);
    let ok = 0;
    for (const id of ids) { const r = await collProva(id, document.querySelector(`[data-coll-prova="${id}"]`)); if (r && r.ok) ok++; }
    b.disabled = false;
    return toast(`Prove finite: ${ok} su ${ids.length} vanno.`);
  }
  const passo = COLL.g && COLL.g.passi.find((p) => p.id === COLL.passo);
  if (d.w === "salta") { COLL.saltati.add(COLL.passo); collSalvaSaltati(); COLL.passo = collProssimo(COLL.passo); collDisegna(); return; }
  if (d.w === "fatto") {
    COLL.saltati.delete(COLL.passo); collSalvaSaltati();
    b.disabled = true; b.textContent = "Controllo…";
    let r = null;
    if (passo && passo.catalogo) { try { r = await api("/api/studio/admin/collegamenti/prova", { method: "POST", body: { id: passo.catalogo } }); } catch (err) { toast(err.message); } }
    await collRicarica();
    const ora = COLL.g.passi.find((p) => p.id === (passo && passo.id));
    if (ora && !ora.fatto) { COLL.passo = ora.id; collDisegnaGuida(); const es = document.getElementById("w-esito"); if (es) { es.className = "coll-esito ko"; es.textContent = "✗ " + (r && !r.ok ? r.frase : "Manca ancora qualcosa: incolla la chiave qui sopra e premi «Salva»."); } return; }
    if (r && !r.ok) toast("Salvato, ma la prova dice: " + r.frase);
    COLL.passo = collProssimo(passo && passo.id); collDisegnaGuida(); return;
  }
  try {
    if (d.genera) {
      b.disabled = true;
      const r = await collScrivi("/api/studio/admin/segreti/genera", { cosa: d.genera });
      toast("Fatto: chiavi create e salvate cifrate."); if (r.guida) { COLL.g = { ...COLL.g, ...r.guida }; } return collRicarica();
    }
    if (d.generaRender) {
      const r = await collScrivi("/api/studio/admin/segreti/genera", { cosa: d.generaRender, modo: "render" });
      const box = b.parentElement.querySelector(".w-blocco");
      box.innerHTML = `<p class="w-attenzione">Si vede SOLO adesso: copialo nel gruppo su Render, poi chiudi questa pagina. Non incollarlo in chat.</p>
        <textarea readonly rows="3" aria-label="Blocco da incollare su Render"></textarea><button class="btn primary" type="button" data-copia-blocco>Copia il blocco</button>`;
      box.querySelector("textarea").value = r.blocco;
      box.querySelector("[data-copia-blocco]").onclick = () => collCopia(r.blocco);
      b.disabled = true;
      return;
    }
    if (d.sostituisci) {
      const c = b.closest(".w-campo"); c.querySelector(".w-nuovo").hidden = false; c.querySelector("input,textarea").focus();
      const f = b.closest("form"); const s = f && f.querySelector("button[type=submit]"); if (s) s.hidden = false; return;
    }
    if (d.scollega) {
      if (!confirm(`Scollego ${d.scollega}? Il collegamento smette di funzionare finché non la rimetti.`)) return;
      await collScrivi("/api/studio/admin/segreti/togli", { nome: d.scollega }); toast("Scollegata."); return collRicarica();
    }
    if (d.sposta) {
      const r = await collScrivi("/api/studio/admin/segreti/sposta", { nome: d.sposta }); toast(r.nota || "Spostata."); return collRicarica();
    }
  } catch (err) { toast(err.message); b.disabled = false; }
});

document.addEventListener("submit", async (e) => {
  const f = e.target.closest("form[data-salva]");
  if (!f) return;
  e.preventDefault();
  const chiavi = {};
  f.querySelectorAll("input[name],textarea[name]").forEach((i) => { if (i.value.trim()) chiavi[i.name] = i.value; });
  if (!Object.keys(chiavi).length) return toast("Incolla prima la chiave nella casella");
  const btn = f.querySelector("button[type=submit]");
  if (btn) btn.disabled = true;
  try {
    const r = await collScrivi("/api/studio/admin/segreti/salva", { dati: chiavi, passo: f.dataset.salva });
    f.querySelectorAll("input,textarea").forEach((i) => { i.value = ""; });           /* la chiave incollata non resta nella pagina */
    toast((r.note && r.note[0]) || "Salvata cifrata ✓");
    await collRicarica();
  } catch (err) { toast(err.message); if (btn) btn.disabled = false; }
});
window.viewCollegamenti = viewCollegamenti;
