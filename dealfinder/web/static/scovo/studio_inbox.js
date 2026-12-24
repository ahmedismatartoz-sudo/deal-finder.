/* Skovo Studio, scheda "Inbox" (studio_inbox.py, 14/12): tutti i messaggi dei clienti in un posto solo.
   Sinistra l'elenco (filtri, ricerca, canali), destra la conversazione con la risposta. Si aggiorna ogni 8 secondi.
   «Invia» col testo davanti è il sì del titolare (un tocco = un messaggio); rispondendo, la conversazione passa a lui.
   Sul telefono una colonna alla volta (← Elenco). Tutto quello che arriva dal server passa da esc(). */
"use strict";
(function () {
  const ST = () => window.Studio;
  const esc = s => ST().esc(s);
  const L = x => Array.isArray(x) ? x : [];
  const I = {filtro: "tutti", canale: "", q: "", aperta: null, elenco: null, chat: null, timer: null, bozze: {}};
  const COL = {WhatsApp: "#25d366", Instagram: "#d62976", Messenger: "#0084ff", TikTok: "#111", Email: "#6b7280"};
  const FILTRI = [["tutti", "Tutti"], ["da_rispondere", "Da rispondere"], ["non_letti", "Non letti"], ["tu", "Li segui tu"], ["assistente", "Assistente"]];

  async function carica() {
    const p = new URLSearchParams({filtro: I.filtro}); if (I.canale) p.set("canale", I.canale); if (I.q) p.set("q", I.q);
    I.elenco = (await ST().api("/api/studio/inbox?" + p)) || {};
  }
  async function caricaChat() {
    const id = I.aperta;
    if (!id) { I.chat = null; return; }
    try { const c = (await ST().api(`/api/studio/inbox/${encodeURIComponent(id)}`)) || null; if (I.aperta === id) I.chat = c; }   /* due tocchi veloci: vale l'ultima chat toccata, mai la risposta alla persona sbagliata */
    catch (e) { if (I.aperta === id) { I.aperta = null; I.chat = null; } }
  }

  function lista() {
    const c = L((I.elenco || {}).conversazioni);
    if (!c.length) return '<p class="st-vuoto">Nessuna conversazione qui. I messaggi di WhatsApp, Instagram, Messenger, TikTok, email e dei portali arrivano da soli.</p>';
    return c.map(x => `<button type="button" class="ib-voce ${String(x.id) === String(I.aperta) ? "attiva" : ""} ${x.non_letto ? "nuova" : ""}" data-ib-apri="${esc(x.id)}">
      <span class="ib-av" style="--c:${COL[x.canale] || "#555"}">${esc((x.nome || "?").slice(0, 1).toUpperCase())}</span>
      <span class="ib-t"><b>${esc(x.nome)}</b><small>${x.chi_ultimo === "noi" ? "↳ " : ""}${esc(x.ultimo)}</small></span>
      <span class="ib-m"><small>${esc(x.quando)}</small><span class="ib-can" style="--c:${COL[x.canale] || "#555"}">${esc(x.canale)}</span>
        ${x.richieste ? `<span class="st-tag urg">${esc(x.richieste)}</span>` : ""}${x.manuale ? '<span class="st-tag">tu</span>' : ""}</span></button>`).join("");
  }

  function conversazione() {
    const c = I.chat;
    if (!c) return '<div class="ib-vuota"><p>Scegli una conversazione a sinistra.</p></div>';
    const msg = L(c.messaggi).map(m => `<div class="ib-msg ${m.chi}"><div class="ib-bolla">${esc(m.testo)}</div>
      <small>${m.chi === "assistente" ? "Assistente · " : m.chi === "tu" ? "Tu · " : ""}${esc(m.quando)}${m.stato ? " · " + esc(m.stato) : ""}</small></div>`).join("");
    const rich = L(c.richieste).map(r => `<div class="st-azione"><p><b>${r.tipo === "preventivo" ? "Preventivo da approvare" : r.tipo === "da_mandare" ? "Risposta pronta" : "L'assistente ti chiede"}:</b> ${esc(r.domanda)}</p>
      ${r.pronto ? `<pre class="ib-pronto">${esc(r.pronto)}</pre><div class="st-azioni"><button type="button" class="st-btn pic" data-ib-usa="${esc(r.richiesta_id)}">Metti nella risposta</button></div>` : ""}</div>`).join("");
    const tel = c.telefono ? `<a class="st-btn pic leggero" href="tel:${esc(String(c.telefono).replace(/[^\d+]/g, ""))}">📞 Chiama</a>` : "";
    return `<div class="ib-testa"><button type="button" class="st-btn pic leggero ib-indietro" data-ib-chiudi>← Elenco</button>
        <div class="ib-chi"><b>${esc(c.nome)}</b><small>${esc(c.canale)} · ${esc(c.contatto || "")}</small></div>
        <div class="ib-az">${tel}<button type="button" class="st-btn pic ${c.manuale ? "" : "leggero"}" data-ib-manuale="${c.manuale ? 0 : 1}">${c.manuale ? "Lascia all'assistente" : "Rispondo io"}</button></div></div>
      <div class="ib-msgs" id="ib-msgs">${msg || '<p class="st-vuoto">Nessun messaggio.</p>'}</div>${rich}
      ${c.puo_rispondere ? `<form class="ib-scrivi" id="ib-form"><textarea id="ib-testo" rows="2" maxlength="3000" placeholder="Scrivi la risposta…">${esc(I.bozze[c.id] || "")}</textarea>
        <button type="submit" class="st-btn" ${String(I.invio || "") === String(c.id) ? "disabled" : ""}>Invia</button></form><p class="ib-nota">Toccando «Invia» il messaggio parte su ${esc(c.canale)}; da quel momento questa conversazione la segui tu.</p>`
        : `<p class="st-tag">Da qui questo canale non manda: copia il testo pronto e incollalo sul portale, oppure chiama il cliente.</p>`}`;
  }

  async function render() {
    await carica(); await caricaChat(); pianifica();
    const e = I.elenco || {}, n = e.conta || {};
    return `<div class="st-card ib ${I.aperta ? "con-chat" : ""}">
      <div class="ib-col1"><div class="ib-barra"><input type="search" id="ib-q" placeholder="Cerca nome o testo" value="${esc(I.q)}">
        <select id="ib-canale" aria-label="Canale"><option value="">Tutti i canali</option>${L(e.canali).map(k => `<option ${k === I.canale ? "selected" : ""}>${esc(k)}</option>`).join("")}</select></div>
        <div class="st-sugg ib-filtri">${FILTRI.map(([k, t]) => `<button type="button" class="st-chip" data-ib-filtro="${k}" aria-pressed="${I.filtro === k}">${t}${k === "non_letti" && n.non_letti ? " " + esc(n.non_letti) : k === "da_rispondere" && n.da_rispondere ? " " + esc(n.da_rispondere) : ""}</button>`).join("")}</div>
        ${e.assistente ? "" : '<p class="ib-nota">L\'assistente è spento: rispondi tu, oppure accendilo dalla sezione Assistente.</p>'}
        <div class="ib-lista" id="ib-lista">${lista()}</div></div>
      <div class="ib-col2" id="ib-chat">${conversazione()}</div></div>`;
  }

  function scorri() { const m = document.getElementById("ib-msgs"); if (m) m.scrollTop = m.scrollHeight; }
  function ridisegna(soloLista) {
    const l = document.getElementById("ib-lista"); if (l) l.innerHTML = lista();
    if (soloLista) return;
    const c = document.getElementById("ib-chat"); if (c) { c.innerHTML = conversazione(); scorri(); }
    const card = document.querySelector(".ib"); if (card) card.classList.toggle("con-chat", !!I.aperta);
  }

  function pianifica() {
    clearTimeout(I.timer);
    I.timer = setTimeout(async () => {
      if (ST().S.tab !== "inbox" || !document.getElementById("ib-lista")) return;
      try {
        const prima = JSON.stringify(L((I.elenco || {}).conversazioni).map(x => [x.id, x.quando, x.non_letto, x.manuale, x.richieste]));
        const primaChat = JSON.stringify(L((I.chat || {}).messaggi).length);
        await carica();
        if (JSON.stringify(L(I.elenco.conversazioni).map(x => [x.id, x.quando, x.non_letto, x.manuale, x.richieste])) !== prima) {
          const t = document.getElementById("ib-testo"); if (t && I.chat) I.bozze[I.chat.id] = t.value;
          ridisegna(true);
          if (I.aperta) { await caricaChat(); if (JSON.stringify(L((I.chat || {}).messaggi).length) !== primaChat) {
            const ta = document.activeElement && document.activeElement.id === "ib-testo";
            ridisegna(); if (ta) { const t2 = document.getElementById("ib-testo"); if (t2) { t2.focus(); t2.selectionStart = t2.value.length; } } } }
        }
      } catch (e) {}
      pianifica();
    }, 8000);
  }

  document.addEventListener("click", async e => {
    const t = e.target.closest("[data-ib-apri],[data-ib-filtro],[data-ib-chiudi],[data-ib-manuale],[data-ib-usa]");
    if (!t || !document.querySelector(".ib")) return;
    const ds = t.dataset;
    try {
      if (ds.ibApri) { const tx = document.getElementById("ib-testo"); if (tx && I.chat) I.bozze[I.chat.id] = tx.value;
        I.aperta = ds.ibApri; await caricaChat(); ridisegna(); return; }
      if (ds.ibFiltro) { I.filtro = ds.ibFiltro; return ST().rendiTab(); }
      if ("ibChiudi" in ds) { I.aperta = null; I.chat = null; ridisegna(); return; }
      if (ds.ibManuale != null && I.chat) {
        await ST().api(`/api/studio/inbox/${encodeURIComponent(I.chat.id)}/manuale`, {body: {manuale: ds.ibManuale === "1"}});
        ST().toast(ds.ibManuale === "1" ? "Questa la segui tu: l'assistente non risponde" : "Torna all'assistente");
        await carica(); await caricaChat(); ridisegna(); return;
      }
      if (ds.ibUsa && I.chat) {
        const r = L(I.chat.richieste).find(x => String(x.richiesta_id) === ds.ibUsa) || {};
        const tx = document.getElementById("ib-testo");
        if (tx) { tx.value = r.pronto || ""; tx.focus(); }
        else { try { await navigator.clipboard.writeText(r.pronto || ""); ST().toast("Copiato: incollalo sul portale"); } catch (x) {} }
        return;
      }
    } catch (err) { ST().toast(err.message); }
  });
  document.addEventListener("change", e => {
    if (e.target && e.target.id === "ib-canale") { I.canale = e.target.value; ST().rendiTab(); }
  });
  let qT;
  document.addEventListener("input", e => {
    if (e.target && e.target.id === "ib-q") { clearTimeout(qT); qT = setTimeout(async () => { I.q = e.target.value.trim(); await carica(); ridisegna(true); }, 350); }
  });
  document.addEventListener("submit", async e => {
    if (e.target.id !== "ib-form" || !I.chat) return;
    e.preventDefault();
    const tx = document.getElementById("ib-testo"), testo = (tx.value || "").trim(), id = I.chat.id;
    if (!testo || I.invio) return;                       /* un invio alla volta, anche se la pagina si ridisegna nel frattempo */
    const b = e.target.querySelector("button[type=submit]"); b.disabled = true;
    I.invio = id; I.bozze[id] = tx.value;                /* se non parte, il testo resta lì */
    try {
      const o = (await ST().api(`/api/studio/inbox/${encodeURIComponent(id)}/rispondi`, {body: {testo}})) || {};
      ST().toast(o.frase || "Inviato");
      const qui = document.getElementById("ib-testo"), ancora = I.chat && String(I.chat.id) === String(id);
      if (ancora && qui) I.bozze[id] = qui.value;
      if (o.ok && (I.bozze[id] || "").trim() === testo) I.bozze[id] = "";
      if (!ancora && qui && I.chat) I.bozze[I.chat.id] = qui.value;
      await carica(); await caricaChat(); I.invio = null; ridisegna();
    } catch (err) { ST().toast(err.message); }
    finally { I.invio = null; b.disabled = false; const x = document.querySelector("#ib-form button[type=submit]"); if (x) x.disabled = false; }
  });
  document.addEventListener("keydown", e => {
    if (e.target && e.target.id === "ib-testo" && e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); document.getElementById("ib-form").requestSubmit(); }
  });

  const css = document.createElement("style");
  css.textContent = `.ib{display:grid;grid-template-columns:minmax(260px,360px) 1fr;gap:0;padding:0!important;overflow:hidden;min-height:70vh}
    .ib-col1{border-right:1px solid rgba(127,127,127,.2);display:flex;flex-direction:column;min-width:0}
    .ib-barra{display:flex;gap:6px;padding:10px}.ib-barra input{flex:1;min-width:0}.ib-barra select{max-width:45%}
    .ib-filtri{padding:0 10px 8px;flex-wrap:wrap}
    .ib-lista{overflow:auto;max-height:70vh}
    .ib-voce{display:flex;gap:10px;align-items:center;width:100%;padding:10px 12px;border:0;border-bottom:1px solid rgba(127,127,127,.12);background:transparent;color:inherit;font:inherit;text-align:left;cursor:pointer}
    .ib-voce:hover{background:rgba(127,127,127,.07)}.ib-voce.attiva{background:rgba(37,99,235,.1)}
    .ib-voce.nuova b::after{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:#2563eb;margin-left:6px;vertical-align:middle}
    .ib-av{flex:0 0 38px;height:38px;border-radius:50%;background:var(--c);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700}
    .ib-t{flex:1;min-width:0;display:flex;flex-direction:column}.ib-t small,.ib-t b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .ib-m{display:flex;flex-direction:column;align-items:flex-end;gap:3px;flex:0 0 auto;font-size:.8em}
    .ib-can{font-size:.85em;font-weight:700;color:var(--c)}
    .ib-col2{display:flex;flex-direction:column;min-width:0;padding:10px 14px}
    .ib-testa{display:flex;gap:10px;align-items:center;border-bottom:1px solid rgba(127,127,127,.2);padding-bottom:8px}
    .ib-chi{flex:1;min-width:0;display:flex;flex-direction:column}.ib-chi small{overflow-wrap:anywhere}.ib-az{display:flex;gap:6px;flex-wrap:wrap}
    .ib-indietro{display:none}
    .ib-msgs{flex:1;overflow:auto;max-height:52vh;display:flex;flex-direction:column;gap:8px;padding:12px 0}
    .ib-msg{display:flex;flex-direction:column;max-width:78%}.ib-msg small{opacity:.6;font-size:.75em;margin-top:2px}
    .ib-msg.cliente{align-self:flex-start}.ib-msg.tu,.ib-msg.assistente{align-self:flex-end;align-items:flex-end}
    .ib-bolla{padding:8px 12px;border-radius:14px;white-space:pre-wrap;overflow-wrap:anywhere;background:rgba(127,127,127,.12)}
    .ib-msg.tu .ib-bolla{background:#2563eb;color:#fff}.ib-msg.assistente .ib-bolla{background:#e0ecff;color:#123}
    .ib-scrivi{display:flex;gap:8px;align-items:flex-end;margin-top:8px}.ib-scrivi textarea{flex:1;font:inherit;resize:vertical;min-height:48px}
    .ib-nota{font-size:.8em;opacity:.7;margin:4px 0}.ib-pronto{white-space:pre-wrap;font:inherit;margin:.4em 0}
    .ib-vuota{display:flex;align-items:center;justify-content:center;height:100%;opacity:.6}
    @media (max-width:760px){.ib{grid-template-columns:1fr}.ib .ib-col2{display:none}.ib.con-chat .ib-col1{display:none}
      .ib.con-chat .ib-col2{display:flex}.ib-indietro{display:inline-flex}.ib-lista{max-height:none}.ib-msgs{max-height:60vh}}`;
  document.head.appendChild(css);

  if (window.Studio && window.Studio.registraTab) window.Studio.registraTab("inbox", "Inbox", render);
  else (window.StudioEstensioni = window.StudioEstensioni || []).push({tab: "inbox", etichetta: "Inbox", render});
})();
