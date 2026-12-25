/* Skovo Studio, scheda "Assistente" (modulo studio_bot.py, 14/12): l'assistente che risponde ai clienti.
   Acceso/spento, di notte, ricontatto; i numeri del mese; le richieste per il titolare (domande, preventivi, risposte
   pronte da mandare a mano); le ultime conversazioni con «Rispondo io» / «Lascia all'assistente».
   Mandare una risposta passa sempre da Jarvis (un sì). Tutto quello che arriva dal server passa da esc(). */
"use strict";
(function () {
  const ST = () => window.Studio;
  const esc = s => ST().esc(s);
  const L = x => Array.isArray(x) ? x : [];
  const TIPI = {domanda: "Domanda per te", preventivo: "Preventivo da approvare", da_mandare: "Risposta pronta da mandare"};

  function interruttore(nome, acceso, testo, sotto) {
    return `<label class="st-riga as-int"><div class="t"><b>${esc(testo)}</b><small>${esc(sotto)}</small></div>
      <div class="n"><input type="checkbox" data-as-imposta="${esc(nome)}" ${acceso ? "checked" : ""} aria-label="${esc(testo)}"></div></label>`;
  }

  function numeri(n) {
    if (!n) return "";
    const t = n.tempo_risposta_min;
    const box = (v, s) => `<div><b>${esc(v == null ? "–" : v)}</b><small>${esc(s)}</small></div>`;
    const canali = Object.entries(n.per_canale || {}).map(([k, v]) => `<span class="st-tag">${esc(k)} ${esc(v)}</span>`).join(" ");
    return `<div class="st-card"><h2>Ultimi ${esc(n.giorni)} giorni</h2><div class="st-num">
      ${box(n.contatti, "clienti che hanno scritto")}${box(n.risposte_assistente, "risposte dell'assistente")}
      ${box(t == null ? null : (t < 1 ? "< 1 min" : `${t} min`), "tempo di risposta")}${box(n.visite_fissate, "visite fissate")}
      ${box(n.passati_al_titolare, "volte che ha chiesto a te")}</div>${canali ? `<p class="as-canali">${canali}</p>` : ""}</div>`;
  }

  function richieste(lista) {
    if (!lista.length) return `<div class="st-card"><h2>Richieste per te</h2><p class="st-vuoto">Nessuna: l'assistente se la cava da solo.</p></div>`;
    return `<div class="st-card"><h2>Richieste per te <span class="st-tag urg">${esc(lista.length)}</span></h2>${lista.map(r => {
      const pronto = r.preventivo_pronto || r.risposta_pronta;
      return `<div class="st-riga as-rich"><div class="t"><b>${esc(TIPI[r.tipo] || "Richiesta")}</b>
        <small>${esc(r.cliente || r.canale)} · ${esc(r.da)}</small><p>${esc(r.domanda)}</p>
        ${pronto ? `<pre class="as-testo" style="white-space:pre-wrap;font:inherit;margin:.4em 0">${esc(pronto)}</pre>` : ""}</div>
        <div class="n">${pronto ? `<button class="st-btn pic leggero" data-as-copia="${esc(r.richiesta_id)}">Copia</button>` : ""}
          ${r.tipo !== "da_mandare" ? `<button class="st-btn pic ok" data-as-jarvis="${esc(r.richiesta_id)}" data-as-tipo="${esc(r.tipo)}">${r.tipo === "preventivo" ? "Mandalo" : "Rispondi"}</button>` : ""}
          <button class="st-btn pic leggero" data-as-chiudi="${esc(r.richiesta_id)}">Fatto</button></div></div>`;
    }).join("")}</div>`;
  }

  function conversazioni(lista) {
    if (!lista.length) return `<div class="st-card"><h2>Conversazioni</h2><p class="st-vuoto">Ancora nessun messaggio dai clienti.</p></div>`;
    return `<div class="st-card"><h2>Conversazioni</h2>${lista.map(c => `<div class="st-riga"><div class="t">
        <b>${esc(c.nome)}</b><small><span class="st-tag">${esc(c.canale)}</span> ${esc(c.quando)}${c.manuale ? ' · <span class="st-tag urg">rispondi tu</span>' : ""}</small>
        <p>«${esc(c.ultimo)}»</p>${c.risposta ? `<p class="as-risp">↳ ${esc(c.risposta)}</p>` : ""}</div>
        <div class="n"><button class="st-btn pic leggero" data-as-chat="${esc(c.chat_id)}" data-as-manuale="${c.manuale ? 0 : 1}">${c.manuale ? "Lascia all'assistente" : "Rispondo io"}</button></div></div>`).join("")}</div>`;
  }

  let ULTIMO = null;
  async function tab() {
    const d = (await ST().api("/api/studio/assistente")) || {};
    ULTIMO = d;
    const canali = L(d.canali);
    return `<div class="st-card"><h2>Assistente clienti</h2>
      <p class="as-nota">Risponde ai clienti con i dati veri dello stock, si presenta come assistente virtuale, fissa le visite negli
      orari liberi e ti passa sconti, permute e dubbi. I preventivi partono solo col tuo sì.</p>
      ${interruttore("attivo", d.attivo, d.attivo ? "Acceso" : "Spento", d.attivo ? "Risponde da solo" : "Ai clienti rispondi tu")}
      ${interruttore("notte", d.notte, "Anche di notte", d.notte ? "Risponde normalmente dalle 22 alle 8" : "Di notte dice solo «vi rispondiamo domattina»")}
      ${interruttore("ricontatto", d.ricontatto, "Ricontatto", "Riscrive una volta a chi non risponde (dalle 9 alle 20)")}
      <p class="as-canali">${canali.length ? "Canali: " + canali.map(c => `<span class="st-tag verde">${esc(c)}</span>`).join(" ")
        : '<span class="st-tag urg">Nessun canale collegato</span> WhatsApp ed email da Posta, Instagram/Facebook/TikTok da Social'}</p></div>
      ${window.StudioDirezione ? window.StudioDirezione.deleghe() : ""}
      ${richieste(L(d.richieste))}
      <div class="st-card"><h2>Cosa deve sapere</h2>
      <p class="as-nota">Regole e informazioni del salone che usa con i clienti: garanzia, officina, consegna e trasporto,
      documenti, pagamenti, finanziamenti in generale. Una cosa per riga. Puoi anche dirlo a Jarvis: «l'assistente deve sapere che…».</p>
      <textarea id="as-sapere" rows="7" maxlength="8000" style="width:100%;box-sizing:border-box;font:inherit"
        placeholder="- Garanzia 12 mesi su tutte le auto&#10;- Officina interna: tagliando prima della consegna&#10;- Consegna a domicilio fino a 100 km">${esc(d.sapere || "")}</textarea>
      <button class="st-btn ok" data-as-sapere="1">Salva</button></div>
      ${numeri(d.numeri)}${conversazioni(L(d.conversazioni))}`;
  }

  async function clic(e) {
    const el = e.target.closest("[data-as-chiudi],[data-as-jarvis],[data-as-chat],[data-as-copia],[data-as-sapere]");
    if (!el || !ST()) return;
    const ds = el.dataset;
    try {
      if (ds.asSapere) {
        const t = (document.getElementById("as-sapere") || {}).value || "";
        await ST().api("/api/studio/assistente/sapere", {body: {testo: t}});
        return ST().toast("Salvato: l'assistente lo usa con i clienti");
      }
      if (ds.asCopia) {
        const r = L(ULTIMO && ULTIMO.richieste).find(x => String(x.richiesta_id) === ds.asCopia) || {};
        await navigator.clipboard.writeText(r.preventivo_pronto || r.risposta_pronta || "");
        return ST().toast("Copiato");
      }
      if (ds.asJarvis) {
        const frase = ds.asTipo === "preventivo" ? `manda il preventivo della richiesta ${ds.asJarvis}` : `rispondi alla richiesta ${ds.asJarvis}`;
        return ST().chiedi(frase);
      }
      if (ds.asChiudi) {
        await ST().api(`/api/studio/assistente/richiesta/${encodeURIComponent(ds.asChiudi)}/chiudi`, {method: "POST"});
        ST().toast("Fatto"); return ST().rendiTab();
      }
      if (ds.asChat) {
        await ST().api(`/api/studio/assistente/chat/${encodeURIComponent(ds.asChat)}/manuale`, {body: {manuale: ds.asManuale === "1"}});
        ST().toast(ds.asManuale === "1" ? "Questa la segui tu" : "Torna all'assistente"); return ST().rendiTab();
      }
    } catch (err) { ST().toast(err.message); }
  }

  async function cambio(e) {
    const el = e.target;
    if (!el || !el.dataset || !el.dataset.asImposta || !ST()) return;
    try {
      await ST().api("/api/studio/assistente/imposta", {body: {[el.dataset.asImposta]: !!el.checked}});
      ST().toast("Salvato"); ST().rendiTab();
    } catch (err) { el.checked = !el.checked; ST().toast(err.message); }
  }
  document.addEventListener("click", clic);
  document.addEventListener("change", cambio);

  if (window.Studio && window.Studio.registraTab) window.Studio.registraTab("assistente", "Assistente", tab);
  else (window.StudioEstensioni = window.StudioEstensioni || []).push({tab: "assistente", etichetta: "Assistente", render: tab});
})();
