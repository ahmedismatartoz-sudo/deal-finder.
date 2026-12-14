/* Skovo Studio, scheda "Calendario" (studio_planner.py, 14/12): il calendario dei post social.
   Mese, settimana o elenco; colori per stato; trascina un post su un altro giorno (computer) o «Sposta» (telefono);
   dettaglio con anteprima, didascalia ed esito per rete; nuovo post da un giorno (stessa finestra di Social, col sì);
   orari migliori evidenziati e orari fissi del salone (la coda). Si aggiorna da solo ogni 20 secondi.
   Tutto quello che arriva dal server passa da esc(). */
"use strict";
(function () {
  const ST = () => window.Studio;
  const esc = s => ST().esc(s);
  const L = x => Array.isArray(x) ? x : [];
  const P = {vista: null, rif: null, dati: null, timer: null, trascina: null};
  const STATI = {bozza: ["Bozza", "#8a8f98"], programmato: ["Programmato", "#2563eb"], in_pubblicazione: ["Sta uscendo", "#d97706"],
                 pubblicato: ["Pubblicato", "#15803d"], errore: ["Non riuscito", "#c0392b"]};
  const RETE = {instagram: "IG", facebook: "FB", tiktok: "TT", youtube: "YT", Instagram: "IG", Facebook: "FB", TikTok: "TT", YouTube: "YT"};
  const GG = ["Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom"];
  const MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"];
  const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const giorno = s => { const [y, m, d] = String(s).split("-").map(Number); return new Date(y, m - 1, d); };
  const dow = d => (d.getDay() + 6) % 7;                       /* 0 = lunedì */
  function mem(k, v) { const m = ST().mem; if (v === undefined) return m.get("studio.planner." + k); m.set("studio.planner." + k, v); }

  function periodo() {
    const r = new Date(P.rif);
    if (P.vista === "settimana") { const da = new Date(r); da.setDate(r.getDate() - dow(r)); const a = new Date(da); a.setDate(da.getDate() + 6); return [da, a]; }
    if (P.vista === "elenco") { const da = new Date(r); const a = new Date(r); a.setDate(r.getDate() + 30); return [da, a]; }
    const primo = new Date(r.getFullYear(), r.getMonth(), 1), da = new Date(primo); da.setDate(1 - dow(primo));
    const a = new Date(da); a.setDate(da.getDate() + 41); return [da, a];
  }

  async function carica() {
    const [da, a] = periodo();
    P.dati = (await ST().api(`/api/studio/planner?da=${iso(da)}&a=${iso(a)}`)) || {};
    return P.dati;
  }

  function chipPost(p) {
    const [nome, col] = STATI[p.stato] || [p.stato, "#666"];
    const reti = L(p.reti).map(r => `<span class="pl-rete">${esc(RETE[r] || r)}</span>`).join("");
    return `<button type="button" class="pl-post" style="--c:${col}" data-pl-post="${esc(p.id)}" ${p.spostabile ? 'draggable="true"' : ""}
      title="${esc(nome)} · ${esc(p.titolo || p.didascalia || "")}"><span class="pl-ora">${esc(p.ora)}</span>
      <span class="pl-tit">${esc(p.titolo || (p.didascalia || "Post").slice(0, 40))}</span>${reti}</button>`;
  }

  function cella(d, perGiorno, mese) {
    const k = iso(d), oggi = (P.dati || {}).oggi, ps = perGiorno[k] || [];
    const consigli = L(((P.dati || {}).orari || {})[String(dow(d) + 1)]);
    const passato = k < oggi;
    return `<div class="pl-cella ${mese === false ? "fuori" : ""} ${k === oggi ? "oggi" : ""} ${passato ? "passato" : ""}" data-pl-giorno="${esc(k)}">
      <div class="pl-num"><span>${d.getDate()}</span>${!passato ? `<button type="button" class="pl-piu" data-pl-nuovo="${esc(k)}" aria-label="Nuovo post il ${esc(k)}">+</button>` : ""}</div>
      ${ps.map(chipPost).join("")}
      ${!passato && !ps.length && P.vista === "settimana" ? consigli.map(o => `<button type="button" class="pl-slot" data-pl-nuovo="${esc(k)}" data-pl-ora="${esc(o)}">★ ${esc(o)}</button>`).join("") : ""}</div>`;
  }

  function griglia() {
    const d = P.dati || {}, perGiorno = {};
    L(d.post).forEach(p => (perGiorno[p.giorno] = perGiorno[p.giorno] || []).push(p));
    const [da, a] = periodo();
    if (P.vista === "elenco") {
      const giorni = Object.keys(perGiorno).sort();
      if (!giorni.length) return '<p class="st-vuoto">Niente in programma nei prossimi 30 giorni. Tocca «+ Nuovo post».</p>';
      return giorni.map(k => `<div class="pl-elenco"><h3>${esc(giorno(k).toLocaleDateString("it-IT", {weekday: "long", day: "numeric", month: "long"}))}</h3>
        ${perGiorno[k].map(p => riga(p)).join("")}</div>`).join("");
    }
    const giorni = []; for (let x = new Date(da); x <= a; x.setDate(x.getDate() + 1)) giorni.push(new Date(x));
    const m = P.rif.getMonth();
    return `<div class="pl-griglia ${P.vista}">${GG.map(g => `<div class="pl-testa">${g}</div>`).join("")}
      ${giorni.map(x => cella(x, perGiorno, P.vista === "mese" ? x.getMonth() === m : true)).join("")}</div>`;
  }

  function riga(p) {
    const [nome, col] = STATI[p.stato] || [p.stato, "#666"];
    return `<div class="st-riga pl-riga" data-pl-post="${esc(p.id)}" style="--c:${col}"><div class="t"><b>${esc(p.ora)} · ${esc(p.titolo || "Post")}</b>
      <small>${L(p.reti).map(r => esc(r)).join(", ")} · <span class="pl-stato">${esc(p.stato_frase || nome)}</span></small></div>
      <div class="n"><button type="button" class="st-btn pic leggero" data-pl-apri="${esc(p.id)}">Apri</button></div></div>`;
  }

  function titolo() {
    const [da, a] = periodo();
    if (P.vista === "mese") return `${MESI[P.rif.getMonth()]} ${P.rif.getFullYear()}`;
    if (P.vista === "settimana") return `${da.getDate()} ${MESI[da.getMonth()].slice(0, 3)} – ${a.getDate()} ${MESI[a.getMonth()].slice(0, 3)} ${a.getFullYear()}`;
    return "Prossimi 30 giorni";
  }

  async function render() {
    if (!P.vista) P.vista = mem("vista") || (innerWidth < 700 ? "elenco" : "mese");
    if (!P.rif) P.rif = new Date();
    const d = await carica();
    pianifica();
    const conta = d.conta || {}, collegate = L(d.reti).filter(r => r.collegato);
    return `<div class="st-card pl"><div class="pl-barra">
        <div class="pl-nav"><button type="button" class="st-btn pic leggero" data-pl-sposta="-1" aria-label="Indietro">‹</button>
          <button type="button" class="st-btn pic leggero" data-pl-oggi>Oggi</button>
          <button type="button" class="st-btn pic leggero" data-pl-sposta="1" aria-label="Avanti">›</button>
          <h2>${esc(titolo())}</h2></div>
        <div class="st-sugg" role="tablist">${[["mese", "Mese"], ["settimana", "Settimana"], ["elenco", "Elenco"]].map(([k, t]) =>
          `<button type="button" class="st-chip" data-pl-vista="${k}" aria-pressed="${P.vista === k}">${t}</button>`).join("")}</div>
        <button type="button" class="st-btn" data-pl-nuovo="">+ Nuovo post</button></div>
      <p class="pl-legenda">${Object.entries(STATI).map(([k, [t, c]]) => `<span style="--c:${c}"><i></i>${esc(t)}${conta[k] ? " " + esc(conta[k]) : ""}</span>`).join("")}
        ${d.prossimo_libero ? `<span class="pl-coda">Prossimo orario libero: <b>${esc(new Date(d.prossimo_libero).toLocaleString("it-IT", {weekday: "short", day: "numeric", hour: "2-digit", minute: "2-digit"}))}</b></span>` : ""}</p>
      ${collegate.length ? "" : '<p class="st-tag urg">Nessun social collegato: collegali dalla sezione Social.</p>'}
      <div id="pl-corpo">${griglia()}</div>
      <p class="st-vuoto">Trascina un post su un altro giorno per spostarlo (dal telefono: aprilo e tocca «Sposta»). ★ = orari che di solito rendono di più. Tra le 22 e le 8 non pubblico.</p></div>
      <div class="st-card"><h2>Orari fissi del salone</h2><p class="st-vuoto">La coda usa questi orari: «Metti in coda» sceglie il primo libero.</p>
        <div class="pl-orari">${GG.map((g, i) => `<label class="st-campo">${g}<input type="text" data-pl-orari="${i + 1}" value="${esc(L((d.orari || {})[String(i + 1)]).join(", "))}" placeholder="es. 12:30, 19:00" inputmode="numeric"></label>`).join("")}</div>
        <div class="st-azioni"><button type="button" class="st-btn" data-pl-salva-orari>Salva orari</button>
          <button type="button" class="st-btn leggero" data-pl-consigliati>Usa quelli consigliati</button></div></div>`;
  }

  function pianifica() {
    clearTimeout(P.timer);
    P.timer = setTimeout(async () => {
      if (ST().S.tab !== "planner" || !document.getElementById("pl-corpo") || document.querySelector("dialog[open]")) return pianifica();
      try {
        const prima = JSON.stringify(L((P.dati || {}).post).map(p => [p.id, p.stato, p.giorno, p.ora]));
        await carica();
        if (JSON.stringify(L(P.dati.post).map(p => [p.id, p.stato, p.giorno, p.ora])) !== prima) {
          const c = document.getElementById("pl-corpo"); if (c) c.innerHTML = griglia();
        }
      } catch (e) {}
      pianifica();
    }, 20000);
  }

  function dettaglio(id) {
    const p = L((P.dati || {}).post).find(x => String(x.id) === String(id));
    if (!p) return;
    const esiti = Object.entries(p.esiti || {}).map(([rete, e]) => `<div class="st-riga"><div class="t"><b>${esc(rete)}</b>
      <small>${esc(e.stato || "")}${e.errore ? " · " + esc(e.errore) : ""}</small></div>
      <div class="n">${e.url && /^https:\/\//.test(e.url) ? `<a class="st-btn pic leggero" href="${esc(e.url)}" target="_blank" rel="noopener">Apri</a>` : ""}</div></div>`).join("");
    const prossimo = (P.dati || {}).prossimo_libero;
    ST().finestra(p.titolo || "Post", `<div class="pl-det">
      ${p.video ? `<video controls playsinline preload="metadata" src="${esc(p.video)}" ${p.anteprima ? `poster="${esc(p.anteprima)}"` : ""}></video>` : ""}
      <div><p><span class="st-tag" style="background:${(STATI[p.stato] || [])[1] || "#666"};color:#fff">${esc(p.stato_frase || p.stato)}</span> ${esc(p.quando_frase || "")}</p>
        <p><b>Dove:</b> ${L(p.reti).map(esc).join(", ")}</p>
        <p class="pl-testo">${esc(p.didascalia || "")}</p></div></div>
      ${esiti}
      ${p.spostabile ? `<form class="st-form" id="pl-sposta-form" data-pl-id="${esc(p.id)}"><label class="st-campo">Nuovo giorno e ora
          <input type="datetime-local" name="quando" value="${esc(p.giorno)}T${esc(p.ora)}"></label>
          <label class="st-libere"><input type="checkbox" name="notte" ${p.notte ? "checked" : ""}> Anche di notte</label>
          <div class="st-azioni"><button type="submit" class="st-btn">Sposta</button>
          ${prossimo ? `<button type="button" class="st-btn leggero" data-pl-in-coda="${esc(p.id)}" data-pl-q="${esc(prossimo)}">Prossimo orario libero</button>` : ""}</div></form>` : ""}
      <div class="st-azioni">
        ${p.stato === "programmato" ? `<button type="button" class="st-btn leggero" data-pl-annulla="${esc(p.id)}">Annulla il post</button>` : ""}
        ${(p.stato === "bozza" || p.stato === "errore") && p.lavoro_id ? `<button type="button" class="st-btn" data-pl-conferma="${esc(p.id)}" data-pl-lavoro="${esc(p.lavoro_id)}">${p.stato === "errore" ? "Riprova" : "Controlla e pubblica"}</button>` : ""}
        ${p.stato === "pubblicato" && p.lavoro_id ? `<button type="button" class="st-btn leggero" data-pl-ripubblica="${esc(p.id)}" data-pl-lavoro="${esc(p.lavoro_id)}">Ripubblica</button>` : ""}
        <button type="button" class="st-btn leggero" data-chiudi>Chiudi</button></div>`);
  }

  function nuovo(giornoK, ora) {
    const d = P.dati || {}, vid = L(d.video_pronti);
    const q = giornoK ? `${giornoK}T${ora || (L((d.orari || {})[String(dow(giorno(giornoK)) + 1)])[0] || "12:30")}` : (d.prossimo_libero || "");
    if (!vid.length) return ST().finestra("Nuovo post", `<p>Non hai video pronti. Fanne uno dalla sezione <b>Video</b> (o di' a Jarvis «fammi il video della Golf») e poi lo programmi qui.</p>
      <div class="st-azioni"><button type="button" class="st-btn" data-pl-vai="video">Vai a Video</button><button type="button" class="st-btn leggero" data-chiudi>Chiudi</button></div>`);
    ST().finestra("Quale video?", `<p class="st-vuoto">${q ? "Uscirà il " + esc(new Date(q).toLocaleString("it-IT", {weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit"})) + " (puoi cambiarlo dopo)." : ""}</p>
      <div class="pl-video">${vid.map(v => `<button type="button" class="pl-vid" data-pl-scegli="${esc(v.id)}" data-pl-q="${esc(q)}">
        ${v.anteprima ? `<img src="${esc(v.anteprima)}" alt="" loading="lazy">` : '<span class="pl-vuota">🎬</span>'}<span>${esc(v.titolo || "Video")}</span></button>`).join("")}</div>`);
  }

  async function social(lavoro, post, rip, q) {
    ST().chiudi();
    if (!window.StudioSocial) return ST().toast("Apri prima la sezione Social");
    try { await window.StudioSocial.pubblica(lavoro, post, rip, q); } catch (e) { ST().toast(e.message); }
  }

  async function sposta(id, quando, notte) {
    try {
      const o = (await ST().api(`/api/studio/planner/post/${encodeURIComponent(id)}/sposta`, {body: {quando, notte: !!notte}})) || {};
      ST().chiudi(); ST().toast(o.frase || "Spostato"); return ST().rendiTab();
    } catch (e) { ST().toast(e.message); }
  }

  document.addEventListener("click", async e => {
    const t = e.target.closest("[data-pl-vista],[data-pl-sposta],[data-pl-oggi],[data-pl-nuovo],[data-pl-post],[data-pl-apri],[data-pl-scegli],[data-pl-annulla],[data-pl-conferma],[data-pl-ripubblica],[data-pl-in-coda],[data-pl-salva-orari],[data-pl-consigliati],[data-pl-vai]");
    if (!t || !document.getElementById("pl-corpo") && !t.closest("dialog")) return;
    const ds = t.dataset;
    try {
      if (ds.plVista) { P.vista = ds.plVista; mem("vista", P.vista); return ST().rendiTab(); }
      if (ds.plSposta) {
        const n = Number(ds.plSposta);
        if (P.vista === "mese") P.rif = new Date(P.rif.getFullYear(), P.rif.getMonth() + n, 1);
        else P.rif.setDate(P.rif.getDate() + n * (P.vista === "settimana" ? 7 : 30));
        return ST().rendiTab();
      }
      if ("plOggi" in ds) { P.rif = new Date(); return ST().rendiTab(); }
      if ("plNuovo" in ds) { e.stopPropagation(); return nuovo(ds.plNuovo, ds.plOra); }
      if (ds.plScegli) return social(ds.plScegli, null, false, ds.plQ);
      if (ds.plConferma) return social(ds.plLavoro, ds.plConferma, false);
      if (ds.plRipubblica) return social(ds.plLavoro, ds.plRipubblica, true);
      if (ds.plAnnulla) { await ST().api(`/api/studio/social/post/${encodeURIComponent(ds.plAnnulla)}/annulla`, {method: "POST"}); ST().chiudi(); ST().toast("Annullato: non esce"); return ST().rendiTab(); }
      if (ds.plInCoda) return sposta(ds.plInCoda, ds.plQ, false);
      if (ds.plVai) { ST().chiudi(); ST().S.tab = ds.plVai; return ST().rendiTab(); }
      if ("plConsigliati" in ds) { const c = (P.dati || {}).consigliati || {}; document.querySelectorAll("[data-pl-orari]").forEach(i => { i.value = L(c[i.dataset.plOrari]).join(", "); }); return; }
      if ("plSalvaOrari" in ds) {
        const slot = {}; document.querySelectorAll("[data-pl-orari]").forEach(i => { slot[i.dataset.plOrari] = i.value.split(/[,;\s]+/).map(x => x.trim().replace(".", ":")).filter(Boolean).map(x => /^\d:\d\d$/.test(x) ? "0" + x : x); });
        await ST().api("/api/studio/planner/orari", {body: {slot}}); ST().toast("Orari salvati"); return ST().rendiTab();
      }
      if (ds.plApri) return dettaglio(ds.plApri);
      if (ds.plPost) return dettaglio(ds.plPost);
    } catch (err) { ST().toast(err.message); }
  });
  document.addEventListener("submit", e => {
    if (e.target.id !== "pl-sposta-form") return;
    e.preventDefault();
    const f = e.target; sposta(f.dataset.plId, f.querySelector("[name=quando]").value, f.querySelector("[name=notte]").checked);
  });
  /* trascina e lascia (computer): un post spostabile su un altro giorno, alla stessa ora */
  document.addEventListener("dragstart", e => { const t = e.target.closest && e.target.closest("[data-pl-post][draggable=true]"); if (!t) return; P.trascina = t.dataset.plPost; e.dataTransfer.effectAllowed = "move"; try { e.dataTransfer.setData("text/plain", P.trascina); } catch (x) {} });
  document.addEventListener("dragover", e => { const c = e.target.closest && e.target.closest("[data-pl-giorno]"); if (c && P.trascina && !c.classList.contains("passato")) { e.preventDefault(); c.classList.add("sopra"); } });
  document.addEventListener("dragleave", e => { const c = e.target.closest && e.target.closest("[data-pl-giorno]"); if (c) c.classList.remove("sopra"); });
  document.addEventListener("drop", e => {
    const c = e.target.closest && e.target.closest("[data-pl-giorno]"); if (!c || !P.trascina) return;
    e.preventDefault(); c.classList.remove("sopra");
    const p = L((P.dati || {}).post).find(x => String(x.id) === String(P.trascina)); P.trascina = null;
    if (!p || p.giorno === c.dataset.plGiorno) return;
    sposta(p.id, `${c.dataset.plGiorno}T${p.ora}`, p.notte);
  });

  const css = document.createElement("style");
  css.textContent = `.pl-barra{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;margin-bottom:8px}
    .pl-nav{display:flex;gap:6px;align-items:center;min-width:0}.pl-nav h2{margin:0 0 0 6px;font-size:1.15em}.pl-nav h2::first-letter{text-transform:uppercase}
    .pl-nav .st-btn{white-space:nowrap;width:auto;min-width:44px;aspect-ratio:auto;padding-inline:12px}
    .pl-legenda{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:.85em;margin:4px 0 10px}.pl-legenda span{display:inline-flex;align-items:center;gap:5px}
    .pl-legenda i{width:10px;height:10px;border-radius:3px;background:var(--c);display:inline-block}.pl-coda{margin-left:auto}
    .pl-griglia{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:4px}
    .pl-testa{font-size:.78em;font-weight:700;text-align:center;opacity:.7;padding:2px 0}
    .pl-cella{min-height:92px;border:1px solid rgba(127,127,127,.25);border-radius:10px;padding:4px;display:flex;flex-direction:column;gap:3px;min-width:0;background:var(--st-card,transparent)}
    .pl-griglia.settimana .pl-cella{min-height:240px}
    .pl-cella.fuori{opacity:.45}.pl-cella.passato{background:rgba(127,127,127,.06)}.pl-cella.oggi{outline:2px solid #2563eb}
    .pl-cella.sopra{outline:2px dashed #2563eb;background:rgba(37,99,235,.08)}
    .pl-num{display:flex;justify-content:space-between;align-items:center;font-size:.8em;font-weight:700}
    .pl-piu{border:0;background:transparent;font-size:1.2em;line-height:1;cursor:pointer;opacity:.5;padding:0 4px;color:inherit}.pl-piu:hover{opacity:1}
    .pl-post{display:flex;align-items:center;gap:4px;width:100%;border:0;border-left:4px solid var(--c);border-radius:6px;padding:3px 5px;
      background:color-mix(in srgb,var(--c) 14%,transparent);color:inherit;font:inherit;font-size:.74em;cursor:pointer;text-align:left;min-width:0}
    .pl-post[draggable=true]{cursor:grab}.pl-ora{font-weight:700;flex:0 0 auto}.pl-tit{flex:1 1 auto;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
    .pl-rete{flex:0 0 auto;font-size:.85em;font-weight:700;opacity:.75}
    .pl-slot{border:1px dashed rgba(127,127,127,.5);border-radius:6px;background:transparent;color:inherit;font:inherit;font-size:.72em;padding:2px;cursor:pointer;opacity:.7}
    .pl-riga{border-left:4px solid var(--c);padding-left:8px}.pl-elenco h3{text-transform:capitalize;font-size:.95em;margin:14px 0 4px}
    .pl-orari{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px}
    .pl-det{display:flex;gap:14px;align-items:flex-start;flex-wrap:wrap}.pl-det video{width:min(180px,45vw);aspect-ratio:9/16;object-fit:cover;border-radius:12px;background:#000}
    .pl-det>div{flex:1 1 220px;min-width:0}.pl-testo{white-space:pre-wrap;overflow-wrap:anywhere;max-height:200px;overflow:auto;font-size:.92em}
    .pl-video{display:grid;grid-template-columns:repeat(auto-fill,minmax(110px,1fr));gap:10px}
    .pl-vid{display:flex;flex-direction:column;gap:6px;border:1px solid rgba(127,127,127,.3);border-radius:12px;padding:6px;background:transparent;color:inherit;font:inherit;cursor:pointer;text-align:left}
    .pl-vid img,.pl-vuota{width:100%;aspect-ratio:9/16;object-fit:cover;border-radius:8px;background:#111;display:flex;align-items:center;justify-content:center;font-size:2em}
    .pl-vid span{font-size:.85em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    @media (max-width:640px){.pl-griglia.mese .pl-cella{min-height:62px}.pl-griglia.mese .pl-tit,.pl-griglia.mese .pl-rete{display:none}
      .pl-griglia.settimana{grid-template-columns:1fr}.pl-griglia.settimana .pl-testa{display:none}.pl-griglia.settimana .pl-cella{min-height:0}.pl-coda{margin-left:0}}`;
  document.head.appendChild(css);

  if (window.Studio && window.Studio.registraTab) window.Studio.registraTab("planner", "Calendario", render);
  else (window.StudioEstensioni = window.StudioEstensioni || []).push({tab: "planner", etichetta: "Calendario", render});
})();
