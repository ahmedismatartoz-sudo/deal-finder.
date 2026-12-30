/* Skovo Studio, scheda "Social" (studio_social.py): i video pronti su Instagram, Facebook, TikTok e YouTube.
   1. Profili: si collegano con l'accesso UFFICIALE della piattaforma (mai password), uno o due tocchi.
   2. Video pronti: "Pubblica" apre la finestra con anteprima, didascalia già scritta (dati veri, prezzo, link, hashtag),
      dove e quando; "Controlla" mostra il riassunto e solo il "Sì, pubblica" lo manda (stessa conferma di Jarvis).
   3. Calendario: bozze, programmati, pubblicati (con i numeri), non riusciti (con il motivo e "Riprova").
   4. Video con l'IA: quali servizi esterni sono attivi (Creatomate, Submagic, HeyGen); senza, il nostro motore. */
"use strict";
(function () {
  const ST = () => window.Studio;
  const esc = s => ST().esc(s);
  const L = x => Array.isArray(x) ? x : [];
  const sicuro = u => /^\/(?![\/\\])/.test(String(u || "")) ? esc(u) : "#";  /* ondata4-sicurezza: anche "/\\sito.it" (il browser lo apre come //sito.it) */
  const fuori = u => /^https:\/\//.test(String(u || "")) ? esc(u) : "#";
  const SS = {dati: null, scelto: null};
  const STATO = {bozza: ["Bozza", ""], programmato: ["Programmato", "aperto"], in_pubblicazione: ["Sta uscendo", "in_lavorazione"],
                 pubblicato: ["Pubblicato", "pronto"], errore: ["Non riuscito", "urg"], annullato: ["Annullato", ""]};
  const num = n => String(Math.round(Number(n || 0))).replace(/\B(?=(\d{3})+(?!\d))/g, ".");

  async function render() {
    const d = SS.dati = (await ST().api("/api/studio/social")) || {};
    let inbox = "";
    try {
      const dati = await ST().api("/api/studio/connect/inbox");
      const chat = L(dati && dati.conversazioni);
      if (chat.length) inbox = `<div class="st-card ss"><h2>Ultimi messaggi</h2>
        <p>Ultimi messaggi ricevuti. Gli invii automatici sono disattivati.</p>
        ${chat.map(c => `<div class="st-riga"><div class="t"><b>${esc(/^[0-9a-f]{16,}$|^\d{10,}$/i.test(c.contatto || "") ? "Cliente" : c.contatto)} · ${esc(c.nome)} (${esc(c.canale)})</b>
        <small>${esc(c.testo)}</small></div><button class="st-btn pic" type="button"
        data-ss-chat="${esc(c.id)}" data-manuale="${c.manuale ? "0":"1"}">${c.manuale ? "Riattiva bozze":"Gestisci tu"}</button></div>`).join("")}</div>`;
    } catch (_) { inbox = '<p class="st-vuoto">I messaggi non si caricano in questo momento: riprova tra poco.</p>'; }
    return `${inbox}<div class="st-card ss"><h2>I tuoi profili</h2>${profili(d)}</div>
      <div class="st-card ss"><h2>Video pronti da pubblicare</h2>${pronti(d)}</div>
      <div class="st-card ss"><h2>Calendario dei post</h2><div id="ss-cal">${calendario(d)}</div></div>
      <div class="st-card ss"><h2>Video con l'intelligenza artificiale</h2>${servizi(d)}</div>`;
  }

  function profili(d) {
    const righe = L(d.reti).map(r => {
      const c = r.collegato;
      let destra;
      if (c && c.stato === "attivo") destra = `<span class="st-tag pronto">Collegato</span>`;
      else if (c) destra = `<button type="button" class="st-btn pic" data-ss-collega="${esc(r.fornitore)}">Ricollega</button>`;
      else if (r.disponibile) destra = `<button type="button" class="st-btn pic" data-ss-collega="${esc(r.fornitore)}">Collega</button>`;
      else destra = `<span class="st-tag">Non ancora attivo</span>`;
      const sotto = c && c.stato === "attivo" ? esc(c.nome || "") + (r.approvata ? "" : " · per ora i video escono privati (app in approvazione)")
        : c ? esc(c.errore || "Va ricollegato") : r.disponibile ? "Si entra con l'accesso ufficiale: io non vedo la password"
        : "";                       /* ondata4-comodita-finale: il «non disponibile» si dice una volta sola, sotto l'elenco */
      return `<div class="st-riga"><div class="t"><b>${esc(r.nome)}</b>${sotto ? `<small>${sotto}</small>` : ""}</div><div class="n">${destra}</div></div>`;
    }).join("");
    const meta = L(d.reti).some(r => r.fornitore === "meta" && r.collegato);
    return righe + (L(d.reti).some(r => r.collegato) ? `<div class="st-azioni"><button type="button" class="st-btn pic leggero" data-ss-scollega>Scollega un profilo</button></div>` : "")
      + (L(d.reti).some(r => !r.collegato && !r.disponibile) ? `<p class="st-vuoto">Quelli «Non ancora attivo» li attiva Skovo: chiedilo all'assistenza e poi li colleghi da qui.</p>` : "")
      + (meta ? "" : `<p class="st-vuoto">Instagram deve essere un profilo professionale (Business o Creator) collegato alla Pagina Facebook del salone.</p>`);
  }

  function pronti(d) {
    const v = L(d.video);
    if (!v.length) return `<p class="st-vuoto">Nessun video pronto. Di' a Jarvis «fammi un reel della Golf» oppure vai nella sezione Video.</p>`;
    return `<div class="ss-video">${v.map(l => { const u = L(l.uscite)[0] || {};
      return `<figure class="ss-vid"><video playsinline preload="metadata" muted src="${sicuro(u.url)}" ${l.anteprima ? `poster="${sicuro(l.anteprima)}"` : ""}></video>
        <figcaption><b>${esc(l.titolo || "Video")}</b><small>${esc(u.formato || "")}${u.durata ? " · " + Math.round(u.durata) + " s" : ""}</small>
        <button type="button" class="st-btn" data-ss-pubblica="${esc(l.id)}">Pubblica…</button></figcaption></figure>`; }).join("")}</div>`;
  }

  function stat(s) {
    const pezzi = [];
    Object.entries(s || {}).forEach(([rete, x]) => {
      const p = [x.visualizzazioni != null ? num(x.visualizzazioni) + " visualizzazioni" : "", x.mi_piace != null ? num(x.mi_piace) + " mi piace" : "",
                 x.commenti != null ? num(x.commenti) + " commenti" : ""].filter(Boolean);
      if (p.length) pezzi.push(`${esc(rete[0].toUpperCase() + rete.slice(1))}: ${esc(p.join(", "))}`);
    });
    return pezzi.length ? `<small>📈 ${pezzi.join(" · ")}</small>` : "";
  }

  function calendario(d) {
    const post = L(d.post);
    if (!post.length) return `<p class="st-vuoto">Ancora nessun post. Tocca «Pubblica…» su un video, oppure di' «pubblicalo su Instagram stasera alle 19».</p>`;
    return post.map(p => {
      const [st, cl] = STATO[p.stato] || [p.stato, ""];
      const esiti = Object.entries(p.esiti || {});
      const attesa = esiti.some(([,e]) => e && e.in_lavorazione);
      const link = esiti.filter(([, e]) => e && e.url).map(([r, e]) => `<a class="st-btn pic leggero" href="${fuori(e.url)}" target="_blank" rel="noopener">Apri su ${esc(r)}</a>`).join("");
      const err = attesa ? "TikTok sta elaborando il video. Nessun nuovo caricamento." : esiti.filter(([, e]) => e && e.errore).map(([r, e]) => `${esc(r)}: ${esc(e.errore)}`).join(" · ");
      return `<div class="st-riga ss-post" data-ss-post="${esc(p.id)}"><div class="t"><b>${esc(p.titolo || "Video")}</b>
          <small>${esc(p.quando_frase || "")} · ${esc(L(p.reti).map(r => r[0].toUpperCase() + r.slice(1)).join(", "))}</small>
          ${err ? `<small class="ss-err">${err}</small>` : ""}${stat(p.statistiche)}${link ? `<span class="st-azioni">${link}</span>` : ""}</div>
        <div class="n"><span class="st-tag ${cl}">${esc(st)}</span>
          ${p.stato === "programmato" ? `<button type="button" class="st-btn pic leggero" data-ss-annulla="${esc(p.id)}">Annulla</button>` : ""}
          ${p.stato === "bozza" || p.stato === "errore" ? `<button type="button" class="st-btn pic" data-ss-riprova="${esc(p.id)}" data-ss-lavoro="${esc(p.lavoro_id || "")}">${p.stato === "errore" ? "Riprova" : "Pubblica…"}</button>` : ""}
          ${p.stato === "pubblicato" ? `<button type="button" class="st-btn pic leggero" data-ss-numeri="${esc(p.id)}">Numeri</button>` : ""}
          ${p.stato === "pubblicato" && p.lavoro_id ? `<button type="button" class="st-btn pic leggero" data-ss-ripubblica="${esc(p.id)}" data-ss-lavoro="${esc(p.lavoro_id)}">Ripubblica</button>` : ""}
          ${p.stato === "bozza" || p.stato === "errore" ? `<button type="button" class="st-btn pic leggero" data-ss-via="${esc(p.id)}" aria-label="Elimina">✕</button>` : ""}</div></div>`;
    }).join("");
  }

  function servizi(d) {
    const s = L(d.servizi);
    const FA = {montaggio: "montaggio a modello", sottotitoli: "sottotitoli animati", avatar: "presentatore virtuale"};
    return `<p class="st-vuoto">Senza servizi esterni i video li fa il nostro motore (foto, prezzo, musica nostra, voce). Se il salone attiva un servizio, Jarvis lo usa da solo.</p>`
      + s.map(x => `<div class="st-riga"><div class="t"><b>${esc(x.etichetta)}</b><small>${esc(L(x.fa).map(f => FA[f] || f).join(", "))} · ${esc(x.prezzo || "")}</small></div>
        <div class="n"><span class="st-tag ${x.attivo ? "pronto" : ""}">${x.attivo ? "Attivo" : "Non attivo"}</span></div></div>`).join("")
      + `<p class="st-vuoto">Musica: solo la nostra, quella caricata dal salone con i diritti o le librerie con licenza dei servizi. Mai canzoni famose.</p>`;
  }

  /* ---------- finestra "Pubblica il video" ---------- */
  function domani(h, m) { const d = new Date(); d.setDate(d.getDate() + 1); d.setHours(h, m, 0, 0); return d; }
  function oggiAlle(h, m) { const d = new Date(); d.setHours(h, m, 0, 0); return d; }
  const isoLocale = d => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

  /* unione ondata 3: «Ripubblica» su un post già uscito = un post NUOVO dello stesso video (stesse reti e didascalia,
     si possono cambiare) con di_nuovo: il riassunto dice "lo hai chiesto di nuovo: è già pubblicato su ..." e serve il sì */
  async function apriPubblica(lavoroId, postId, ripubblica, quandoPreset) {
    const d = SS.dati || {};
    const lav = L(d.video).find(l => String(l.id) === String(lavoroId)) || {};
    const u = L(lav.uscite)[0] || {};
    const post = L(d.post).find(p => String(p.id) === String(postId));
    const collegate = L(d.reti).filter(r => r.collegato && r.collegato.stato === "attivo");
    if (!collegate.length) return ST().toast("Prima collega almeno un profilo (Instagram, Facebook, TikTok o YouTube)");
    let testo = post ? post.didascalia : "";
    if (!testo) {
      try { testo = ((await ST().api("/api/studio/social/didascalia", {body: {lavoro_id: lavoroId}})) || {}).didascalia || ""; }
      catch (e) { ST().toast(e.message); }
    }
    const scelte = post ? L(post.reti) : collegate.map(r => r.rete);
    const sera = oggiAlle(19, 0), ora = new Date();
    const chip = [["subito", "Subito"], ...(sera > ora ? [[isoLocale(sera), "Stasera 19:00"]] : []),
                  [isoLocale(domani(12, 30)), "Domani 12:30"], [isoLocale(domani(19, 0)), "Domani 19:00"]];
    SS.scelto = {lavoro: lavoroId, post: ripubblica ? null : (postId || null), quando: "subito", di_nuovo: !!ripubblica};
    ST().finestra(ripubblica ? "Ripubblica il video" : "Pubblica il video", `<form class="st-form ss-form" id="ss-form" autocomplete="off">
      ${u.url || (post && post.video) ? `<video class="ss-mini" controls playsinline preload="metadata" src="${sicuro(u.url || post.video)}" ${lav.anteprima ? `poster="${sicuro(lav.anteprima)}"` : ""}></video>` : ""}
      <fieldset class="ss-reti"><legend>Dove</legend>${collegate.map(r => `<label class="st-libere"><input type="checkbox" name="rete" value="${esc(r.rete)}" ${scelte.includes(r.rete) ? "checked" : ""}> ${esc(r.nome)}</label>`).join("")}</fieldset>
      <fieldset class="ss-quando"><legend>Quando</legend><div class="st-sugg">${chip.map(([v, t], k) => `<button type="button" class="st-chip" data-ss-quando="${esc(v)}" aria-pressed="${k === 0}">${esc(t)}</button>`).join("")}</div>
        <label class="st-campo">Altro giorno e ora<input type="datetime-local" name="quando_libero" min="${isoLocale(ora)}"></label>
        <small class="st-vuoto">Tra le 22 e le 8 non pubblico (le persone dormono). <label><input type="checkbox" name="notte"> Lo voglio proprio di notte</label></small></fieldset>
      <label class="st-campo largo">Didascalia (scritta con i dati veri: cambiala se vuoi)<textarea name="didascalia" rows="7" maxlength="2200">${esc(testo)}</textarea></label>
      ${ripubblica ? `<p class="st-vuoto" id="ss-di-nuovo">Questo video è già uscito: lo pubblico di nuovo come un post nuovo, dopo il tuo sì.</p>` : ""}
      <div class="st-azioni"><button type="submit" class="st-btn">${ripubblica ? "Controlla e ripubblica" : "Controlla e pubblica"}</button><button type="button" class="st-btn leggero" data-chiudi>Non ora</button></div>
      <div id="ss-conferma" role="status"></div></form>`);
    /* 14/12: dal calendario (giorno e ora già scelti) */
    if (quandoPreset) {
      const f = document.querySelector("#ss-form [name=quando_libero]"); if (f) f.value = String(quandoPreset).slice(0, 16);
      document.querySelectorAll("[data-ss-quando]").forEach(x => x.setAttribute("aria-pressed", "false"));
    }
  }
  /* 14/12: il calendario e la pagina Video aprono la stessa finestra (anche senza essere passati da Social) */
  window.StudioSocial = {
    async pubblica(lavoroId, postId, ripubblica, quandoPreset) {
      if (!SS.dati) SS.dati = (await ST().api("/api/studio/social")) || {};
      return apriPubblica(lavoroId, postId, ripubblica, quandoPreset);
    },
    async ricarica() { SS.dati = (await ST().api("/api/studio/social")) || {}; return SS.dati; }
  };

  async function controlla(form) {
    const reti = [...form.querySelectorAll("input[name=rete]:checked")].map(i => i.value);
    if (!reti.length) return ST().toast("Scegli almeno un social");
    const libero = form.querySelector("[name=quando_libero]").value;
    const quando = libero ? libero.replace("T", " ") : (SS.scelto.quando === "subito" ? "subito" : SS.scelto.quando.replace("T", " "));
    const corpo = {lavoro_id: SS.scelto.lavoro, post_id: SS.scelto.post, reti, quando, notte: form.querySelector("[name=notte]").checked,
                   didascalia: form.querySelector("[name=didascalia]").value};
    if (SS.scelto.di_nuovo) corpo.di_nuovo = true;
    const box = document.getElementById("ss-conferma");
    try {
      const o = (await ST().api("/api/studio/social/prepara", {body: corpo})) || {};
      const az = o.azione || {}, m = az.mostra || {};
      SS.scelto.post = m.post_id || SS.scelto.post;
      box.innerHTML = `<div class="st-azione ss-ok"><p><b>Controlla:</b> ${esc(az.riassunto || "")}</p>
        ${L(m.note).length ? `<p><small>${L(m.note).map(esc).join(" · ")}</small></p>` : ""}
        <div class="st-sino"><button type="button" class="st-btn ok" data-ss-si="${esc(az.id)}">✓ Sì, ${SS.scelto.di_nuovo ? "ripubblica" : "pubblica"}</button>
        <button type="button" class="st-btn leggero" data-ss-no="${esc(az.id)}">✕ No</button></div></div>`;
      const si = box.querySelector("[data-ss-si]"); if (si) { si.focus(); box.scrollIntoView({block: "nearest", behavior: "smooth"}); }
    } catch (e) { box.innerHTML = `<p class="st-tag urg">${esc(e.message)}</p>`; }
  }

  async function decidi(id, si) {
    try {
      const o = (await ST().api(`/api/studio/azioni/${encodeURIComponent(id)}/${si ? "conferma" : "annulla"}`, {method: "POST"})) || {};
      ST().chiudi(); ST().toast(o.risposta || (si ? "Fatto" : "Lasciato stare"));
      return ST().rendiTab();
    } catch (e) { ST().toast(e.message); }
  }

  async function collega(fornitore) {
    try {
      const o = (await ST().api(`/api/studio/social/${encodeURIComponent(fornitore)}/collega`)) || {};
      if (o.url && /^https:\/\//.test(o.url)) location.href = o.url;
    } catch (e) { ST().toast(e.message); }
  }

  document.addEventListener("click", async e => {
    const t = e.target.closest("[data-ss-chat],[data-ss-collega],[data-ss-scollega],[data-ss-pubblica],[data-ss-riprova],[data-ss-quando],[data-ss-si],[data-ss-no],[data-ss-annulla],[data-ss-numeri],[data-ss-via],[data-ss-ripubblica]");
    if (!t) return;
    const ds = t.dataset;
    try {
      if (ds.ssChat) {
        await ST().api(`/api/studio/connect/chat/${encodeURIComponent(ds.ssChat)}/operatore`, {body:{manuale:ds.manuale === "1"}});
        return ST().rendiTab();
      }
      if (ds.ssCollega) return collega(ds.ssCollega);
      if ("ssScollega" in ds) {
        const quale = prompt("Quale profilo scollego? Scrivi: instagram, tiktok o youtube (Instagram e Facebook vanno insieme)");
        if (!quale) return;
        await ST().api("/api/studio/social/scollega", {body: {rete: quale.trim().toLowerCase()}}); ST().toast("Scollegato"); return ST().rendiTab();
      }
      if (ds.ssPubblica) return apriPubblica(ds.ssPubblica, null);
      if (ds.ssRiprova) return apriPubblica(ds.ssLavoro, ds.ssRiprova);
      if (ds.ssRipubblica) return apriPubblica(ds.ssLavoro, ds.ssRipubblica, true);
      if (ds.ssQuando != null) {
        document.querySelectorAll("[data-ss-quando]").forEach(b => b.setAttribute("aria-pressed", String(b === t)));
        SS.scelto.quando = ds.ssQuando; const f = document.querySelector("#ss-form [name=quando_libero]"); if (f) f.value = ""; return;
      }
      if (ds.ssSi) return decidi(ds.ssSi, true);
      if (ds.ssNo) { await decidi(ds.ssNo, false); return; }
      if (ds.ssAnnulla) { await ST().api(`/api/studio/social/post/${encodeURIComponent(ds.ssAnnulla)}/annulla`, {method: "POST"}); ST().toast("Post annullato: non esce"); return ST().rendiTab(); }
      if (ds.ssVia) { await ST().api(`/api/studio/social/post/${encodeURIComponent(ds.ssVia)}`, {method: "DELETE"}); return ST().rendiTab(); }
      if (ds.ssNumeri) { const o = (await ST().api(`/api/studio/social/post/${encodeURIComponent(ds.ssNumeri)}/statistiche`)) || {}; ST().toast(o.frase || o.motivo || "Niente numeri per ora"); return ST().rendiTab(); }
    } catch (err) { ST().toast(err.message); }
  });
  document.addEventListener("submit", e => { if (e.target.id === "ss-form") { e.preventDefault(); controlla(e.target); } });

  /* ritorno dall'accesso ufficiale: #social-ok / -errore / -annullato; #social apre la scheda */
  const h = location.hash || "";
  if (h.startsWith("#social")) {
    try { ST().mem.set("studio.tab", "social"); } catch (e) {}
    const msg = {"#social-ok": "Profilo collegato: adesso posso pubblicare lì", "#social-errore": "Collegamento non riuscito: riprova",
                 "#social-annullato": "Collegamento annullato"}[h];
    if (msg) setTimeout(() => ST().toast(msg), 800);
    history.replaceState(null, "", location.pathname + location.search);
  }

  const css = document.createElement("style");
  css.textContent = `.ss-video{display:flex;gap:12px;overflow-x:auto;padding:4px 0 10px;scroll-snap-type:x mandatory}
    .ss-vid{margin:0;flex:0 0 150px;width:150px;min-width:0;display:flex;flex-direction:column;gap:6px;scroll-snap-align:start}
    .ss-vid video{width:100%;aspect-ratio:9/16;object-fit:cover;border-radius:14px;background:#000}
    .ss-vid figcaption{display:flex;flex-direction:column;gap:4px;min-width:0}
    .ss-vid figcaption b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .ss-vid .st-btn{justify-content:center}
    .ss-post .t{min-width:0}.ss-post .t small{overflow-wrap:anywhere}.ss-err{color:var(--st-urg,#c0392b)}
    .ss-form{display:flex!important;flex-direction:column;gap:14px}.ss-form>*{width:100%;max-width:100%}
    .ss-form .st-azioni{display:flex;flex-wrap:wrap;gap:10px}.ss-form .st-azioni .st-btn{flex:1 1 140px;border-radius:999px;aspect-ratio:auto;min-height:48px}
    .ss-form fieldset{border:0;padding:0;margin:0;display:flex;flex-wrap:wrap;gap:8px 14px}
    .ss-form legend{font-weight:700;margin-bottom:6px;width:100%}
    .ss-form textarea{width:100%;resize:vertical;font:inherit;min-height:120px}
    .ss-mini{width:min(160px,40vw);aspect-ratio:9/16;object-fit:cover;border-radius:12px;background:#000;align-self:center}
    .ss-prima{display:flex;gap:12px;align-items:flex-start;margin-bottom:8px}
    .ss-prima video{flex:0 0 110px;width:110px;aspect-ratio:9/16;object-fit:cover;border-radius:12px;background:#000}
    .ss-prima>div{min-width:0}.ss-testo{white-space:pre-wrap;overflow-wrap:anywhere;max-height:180px;overflow:auto;font-size:.92em}`;
  document.head.appendChild(css);

  if (window.Studio && window.Studio.registraTab) window.Studio.registraTab("social", "Social", render);
  else (window.StudioEstensioni = window.StudioEstensioni || []).push({tab: "social", etichetta: "Social", render});
})();
