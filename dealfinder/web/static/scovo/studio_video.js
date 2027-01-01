/* Skovo Studio, scheda "Video" (studio_video.py): video delle auto dello stock e montaggio dei video caricati.
   Scegli un'auto o carica i video, scrivi o di' cosa vuoi, oppure usa i tasti rapidi (Reel 9:16, Orizzontale,
   Sottotitoli). I video si preparano in coda sul server: la scheda si aggiorna da sola finché non sono pronti.
   Anteprima e download con link firmati (il lettore video non può mandare il token). */
"use strict";
(function () {
  const ST = () => window.Studio;
  const esc = s => ST().esc(s);
  const L = x => Array.isArray(x) ? x : [];
  const mb = b => (Number(b || 0) / 1e6).toFixed(1).replace(".", ",") + " MB";
  const sec = s => s == null ? "" : Math.round(Number(s)) + " s";
  const sicuro = u => /^\/(?![\/\\])/.test(String(u || "")) ? esc(u) : "#";        /* solo link del sito */  /* ondata4-sicurezza: anche "/\\sito.it" (il browser lo apre come //sito.it) */
  const V = {modo: null, auto: null, clip: new Set(), dati: null, timer: null, firma: "", rec: null, pezzi: []};
  const STATO = {in_coda: "In coda", in_corso: "In preparazione", pronto: "Pronto", errore: "Non riuscito", annullato: "Annullato"};
  const CLASSE = {in_coda: "aperto", in_corso: "in_lavorazione", pronto: "pronto", errore: "urg", annullato: ""};

  function mem(k, v) { const m = ST().mem; if (v === undefined) return m.get("studio.video." + k); m.set("studio.video." + k, v); }

  async function render() {
    const d = V.dati = (await ST().api("/api/studio/video")) || {};
    if (V.modo == null) V.modo = mem("modo") || "auto";
    const auto = L(d.auto), clip = L((d.file || {}).clip);
    if (V.auto == null || !auto.some(a => a.id === V.auto)) V.auto = (auto.find(a => a.foto > 0) || {}).id ?? null;
    V.clip = new Set([...V.clip].filter(id => clip.some(c => c.id === id)));
    pianificaGiro();
    const sceltaAuto = auto.length ? `<label class="st-campo largo">Auto<select id="sv-auto">${auto.map(a =>
        `<option value="${esc(a.id)}" ${a.id === V.auto ? "selected" : ""} ${a.foto ? "" : "disabled"}>${esc(a.marca)} ${esc(a.modello)} ${esc(a.anno || "")} · ${a.prezzo ? esc(ST().eur(a.prezzo)) : "senza prezzo"} · ${esc(a.foto)} foto</option>`).join("")}</select></label>`
      : '<p class="st-vuoto">Nessuna auto in vendita: carica un\'auto con le foto nel <a href="/gestionale" target="_blank" rel="noopener">gestionale</a> e qui ne faccio un video. Oppure tocca «I miei video» e carica i tuoi filmati.</p>';
    const sceltaClip = `<div class="st-azioni"><label class="st-btn">🎬 Carica video<input type="file" accept="video/*" multiple id="sv-file-clip" hidden></label></div>
      <div id="sv-progresso"></div>
      ${clip.length ? clip.map(c => `<label class="st-riga sv-clip"><span class="t"><b><input type="checkbox" data-sv-clip="${esc(c.id)}" ${V.clip.has(c.id) ? "checked" : ""}> ${esc(c.nome)}</b>
        <small>${mb(c.byte)}${c.durata_s ? " · " + sec(c.durata_s) : ""}</small></span>
        <span class="n"><button type="button" class="st-btn pic leggero" data-sv-file-via="${esc(c.id)}" aria-label="Elimina">✕</button></span></label>`).join("")
        : '<p class="st-vuoto">Carica i video dal telefono: poi scegli quali montare.</p>'}`;
    return `<div class="st-card sv"><h2>Nuovo video</h2>
      <div class="st-sugg" role="tablist"><button type="button" class="st-chip" data-sv-modo="auto" aria-pressed="${V.modo === "auto"}">Auto dello stock</button>
        <button type="button" class="st-chip" data-sv-modo="clip" aria-pressed="${V.modo === "clip"}">I miei video</button></div>
      <form id="sv-form" class="st-form" autocomplete="off">
        ${V.modo === "auto" ? sceltaAuto : sceltaClip}
        <label class="st-campo largo">Cosa vuoi?<textarea id="sv-richiesta" name="richiesta" rows="2" maxlength="1500"
          placeholder="${V.modo === "auto" ? "Es. reel con il prezzo grande e la musica" : "Es. taglia i primi 3 secondi e metti i sottotitoli"}">${esc(mem("bozza") || "")}</textarea></label>
        <div class="st-azioni"><button type="button" class="st-btn leggero" id="sv-mic" aria-label="Detta la richiesta">🎤 Detta</button>
          ${V.modo === "auto" ? `<label class="st-libere"><input type="checkbox" id="sv-voce" ${mem("voce") ? "checked" : ""}> Voce fuori campo</label>
          <label class="st-libere"><input type="checkbox" id="sv-prezzo" ${mem("prezzo") ? "checked" : ""}> Prezzo grande</label>` : ""}
          <label class="st-libere"><input type="checkbox" id="sv-musica" ${(mem("musica") ?? V.modo === "auto") ? "checked" : ""}> Musica</label></div>
        <div class="st-azioni sv-rapidi">
          <button type="button" class="st-btn" data-sv-rapido="reel">📱 Reel 9:16</button>
          <button type="button" class="st-btn" data-sv-rapido="orizzontale">🖥 Orizzontale</button>
          <button type="button" class="st-btn" data-sv-rapido="sottotitoli">💬 Sottotitoli</button>
          <button type="submit" class="st-btn leggero">Fai come ho scritto</button></div>
      </form></div>
      <div class="st-card"><h2>I tuoi video</h2><div id="sv-lavori">${listaLavori(d)}</div></div>
      <div class="st-card"><h2>Logo e musica</h2>
        <p class="st-vuoto">Il logo va nei video; la musica solo tua (o quella che facciamo noi): niente canzoni di altri.</p>
        <div class="st-azioni"><label class="st-btn leggero">Carica logo<input type="file" accept="image/png,image/jpeg" id="sv-file-logo" hidden></label>
          <label class="st-btn leggero">Carica musica<input type="file" accept="audio/*" id="sv-file-musica" hidden></label></div>
        ${[...L((d.file || {}).logo).slice(0, 1).map(f => ["Logo", f]), ...L((d.file || {}).musica).map(f => ["Musica", f])].map(([t, f]) =>
          `<div class="st-riga"><div class="t"><b>${esc(t)}: ${esc(f.nome)}</b><small>${mb(f.byte)}</small></div>
           <div class="n"><button type="button" class="st-btn pic leggero" data-sv-file-via="${esc(f.id)}">Elimina</button></div></div>`).join("")}
        <p class="st-vuoto">Spazio usato ${esc(String((d.spazio || {}).usato_mb ?? 0).replace(".", ","))} di ${esc((d.spazio || {}).max_mb)} MB · i video si cancellano da soli dopo ${esc((d.limiti || {}).giorni || 30)} giorni.</p></div>`;
  }

  /* 14/12: stato in tempo reale (avanzamento, posto in coda, minuti) e controllo completo (rifai, programma sui social) */
  function barra(l) {
    if (l.stato !== "in_coda" && l.stato !== "in_corso") return "";
    const pc = Math.max(3, Math.min(100, Number(l.avanzamento || 0)));
    const testo = l.stato === "in_coda" ? (l.posizione ? `${l.posizione}° in coda` : "In coda") : `${esc(l.fase || "In preparazione")} · ${pc}%`;
    return `<div class="sv-barra" role="progressbar" aria-valuenow="${pc}" aria-valuemin="0" aria-valuemax="100"><i style="width:${l.stato === "in_coda" ? 3 : pc}%"></i></div>
      <small class="sv-stato">${testo}${l.da_min != null ? ` · da ${l.da_min < 1 ? "meno di un minuto" : Math.round(l.da_min) + " min"}` : ""}</small>`;
  }
  function listaLavori(d) {
    const el = L(d.lavori);
    const srv = d.server && d.server.ok === false ? `<p class="st-tag urg">${esc(d.server.frase || "Il server dei video è in ritardo")}</p>` : "";
    if (!el.length) return srv + '<p class="st-vuoto">Nessun video ancora. Scegli un\'auto e tocca «Reel 9:16».</p>';
    return srv + el.map(l => {
      const us = L(l.uscite);
      const testa = `<div class="st-riga"><div class="t"><b>${esc(l.titolo || "Video")}</b><small>${esc(l.richiesta || (l.tipo === "auto" ? "Video dell'auto" : "Montaggio"))}${l.fase ? " · " + esc(l.fase) : ""}</small></div>
        <div class="n"><span class="st-tag ${CLASSE[l.stato] || ""}">${esc(STATO[l.stato] || l.stato)}</span>
        <button type="button" class="st-btn pic leggero" data-sv-via="${esc(l.id)}">${l.stato === "in_coda" || l.stato === "in_corso" ? "Annulla" : "Elimina"}</button></div></div>`;
      const err = (l.stato === "errore" ? `<p class="st-tag urg">${esc(l.errore || "Non riuscito")}</p>` : "") + barra(l)
        + (l.stato === "pronto" || l.stato === "errore" || l.stato === "annullato" ? `<div class="st-azioni sv-az">
          ${l.stato === "pronto" ? `<button type="button" class="st-btn pic" data-sv-social="${esc(l.id)}">📅 Programma sui social</button>` : ""}
          <button type="button" class="st-btn pic leggero" data-sv-rifai="${esc(l.id)}">↻ Rifai</button></div>` : "");
      const note = L(l.note).length ? `<p class="st-vuoto">${L(l.note).map(n => esc(String(n).replace(/\s*\(\w*(?:Error|Exception|Timeout)\)/g, ""))).join(" · ")}</p>` : "";
      const video = us.map(u => `<figure class="sv-video ${u.formato === "16:9" ? "oriz" : ""}">
          <video controls playsinline preload="metadata" ${l.anteprima ? `poster="${sicuro(l.anteprima)}"` : ""} src="${sicuro(u.url)}"></video>
          <figcaption>${esc(u.formato)} · ${sec(u.durata)} · ${mb(u.mb * 1e6)}
          <a class="st-btn pic" href="${sicuro(u.scarica)}" download="${esc(u.nome || "video.mp4")}">Scarica</a></figcaption></figure>`).join("");
      return testa + err + note + (video ? `<div class="sv-videos">${video}</div>` : "");
    }).join("");
  }

  /* la lista si aggiorna da sola finché c'è un video in coda o in preparazione (solo se cambia qualcosa) */
  function pianificaGiro() {
    clearTimeout(V.timer);
    const attivi = L((V.dati || {}).lavori).some(l => l.stato === "in_coda" || l.stato === "in_corso");
    if (!attivi) return;
    V.timer = setTimeout(async () => {
      if (ST().S.tab !== "video" || !document.getElementById("sv-lavori")) return;
      try {
        const d = (await ST().api("/api/studio/video/lavori")) || {};
        const firma = JSON.stringify(L(d.lavori).map(l => [l.id, l.stato, l.fase, l.posizione, Math.round(l.da_min || 0)]));
        const prima = JSON.stringify(L((V.dati || {}).lavori).map(l => [l.id, l.stato, l.fase, l.posizione, Math.round(l.da_min || 0)]));
        V.dati.lavori = d.lavori; V.dati.server = d.server;
        if (firma !== prima) {
          const box = document.getElementById("sv-lavori"); if (box) box.innerHTML = listaLavori(V.dati);
          const pronto = L(d.lavori).find(l => l.stato === "pronto" && L((JSON.parse(prima) || [])).some(x => x[0] === l.id && x[1] !== "pronto"));
          const fallito = L(d.lavori).find(l => l.stato === "errore" && L((JSON.parse(prima) || [])).some(x => x[0] === l.id && x[1] !== "errore"));
          if (fallito) ST().toast(`Il video ${fallito.titolo || ""} non è riuscito: tocca «Rifai»`);
          if (pronto) ST().toast(`Il video ${pronto.titolo || ""} è pronto`);
        }
      } catch (e) {}
      pianificaGiro();
    }, 5000);
  }

  async function crea(extra) {
    const richiesta = (document.getElementById("sv-richiesta") || {}).value || "";
    const chk = id => !!(document.getElementById(id) || {}).checked;
    const corpo = {richiesta: richiesta.trim(), musica: chk("sv-musica"), ...extra};
    if (V.modo === "auto") {
      if (V.auto == null) return ST().toast("Scegli un'auto con almeno una foto");
      Object.assign(corpo, {tipo: "auto", auto_id: V.auto, voce: chk("sv-voce"), prezzo_grande: chk("sv-prezzo")});
      mem("voce", chk("sv-voce")); mem("prezzo", chk("sv-prezzo"));
    } else {
      if (!V.clip.size) return ST().toast("Carica e scegli almeno un video");
      Object.assign(corpo, {tipo: "clip", clip: [...V.clip]});
    }
    mem("musica", chk("sv-musica"));
    const o = (await ST().api("/api/studio/video/lavori", {body: corpo})) || {};
    if (o.ok === false || o.errore) return ST().toast(o.errore || "Video non messo in coda");
    mem("bozza", "");
    ST().toast(o.messaggio || "Video in preparazione");
    return ST().rendiTab();
  }

  function carica(file, tipo) {
    /* XHR per vedere l'avanzamento; il server riconosce il tipo vero dai primi byte e controlla i limiti */
    return new Promise((ok, ko) => {
      const x = new XMLHttpRequest();
      x.open("POST", `/api/studio/video/carica?tipo=${encodeURIComponent(tipo)}&nome=${encodeURIComponent(file.name || tipo)}`);
      const S = ST().S;
      if (S.token) x.setRequestHeader("Authorization", "Bearer " + S.token);
      x.setRequestHeader("Content-Type", file.type || "application/octet-stream");
      const box = document.getElementById("sv-progresso");
      x.upload.onprogress = e => { if (box && e.lengthComputable) box.innerHTML = `<p class="st-vuoto">Carico ${esc(file.name)}: ${Math.round(e.loaded / e.total * 100)}%</p>`; };
      x.onload = () => {
        if (box) box.innerHTML = "";
        let d = null; try { d = JSON.parse(x.responseText); } catch (e) {}
        if (x.status >= 200 && x.status < 300) return ok(d || {});
        ko(new Error((d && (d.error || d.errore)) || (x.status === 413 ? "File troppo grande" : "Caricamento non riuscito")));
      };
      x.onerror = () => { if (box) box.innerHTML = ""; ko(new Error("Caricamento non riuscito: controlla la connessione")); };
      x.send(file);
    });
  }

  async function caricaTutti(files, tipo) {
    for (const f of files) {
      try { const o = await carica(f, tipo); if (tipo === "clip" && o.id) V.clip.add(o.id); }
      catch (e) { ST().toast(e.message); break; }
    }
    return ST().rendiTab();
  }

  /* dettatura: registra e trascrive con /api/studio/trascrivi (come l'assistente); altrimenti il riconoscimento del telefono */
  async function detta(btn) {
    const box = document.getElementById("sv-richiesta");
    if (V.rec) { V.rec.stop(); return; }
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!navigator.mediaDevices || !window.MediaRecorder) {
      if (!SR) return ST().toast("Il telefono non permette di dettare qui: scrivi");
      const r = new SR(); r.lang = "it-IT"; r.onresult = e => { box.value = (box.value + " " + e.results[0][0].transcript).trim(); mem("bozza", box.value); }; r.start(); return;
    }
    let flusso;
    try { flusso = await navigator.mediaDevices.getUserMedia({audio: true}); } catch (e) { return ST().toast("Microfono non disponibile"); }
    V.pezzi = [];
    const rec = V.rec = new MediaRecorder(flusso);
    rec.ondataavailable = e => { if (e.data && e.data.size) V.pezzi.push(e.data); };
    rec.onstop = async () => {
      flusso.getTracks().forEach(t => t.stop()); V.rec = null; btn.textContent = "🎤 Detta";
      const blob = new Blob(V.pezzi, {type: rec.mimeType || "audio/webm"});
      if (blob.size < 2500) return;
      try { const o = (await ST().api("/api/studio/trascrivi", {raw: blob, method: "POST"})) || {};
        if (o.testo) { box.value = (box.value + " " + o.testo).trim(); mem("bozza", box.value); } }
      catch (e) { ST().toast(e.message); }
    };
    rec.start(); btn.textContent = "■ Fine";
    setTimeout(() => { if (V.rec === rec) rec.stop(); }, 30000);
  }

  document.addEventListener("click", async e => {
    const t = e.target.closest("[data-sv-modo], [data-sv-rapido], [data-sv-via], [data-sv-file-via], [data-sv-rifai], [data-sv-social], #sv-mic");
    if (!t) return;
    const ds = t.dataset;
    try {
      if (ds.svRifai) { await ST().api(`/api/studio/video/lavori/${encodeURIComponent(ds.svRifai)}/rifai`, {method: "POST"}); ST().toast("Di nuovo in coda"); return ST().rendiTab(); }
      if (ds.svSocial) { if (!window.StudioSocial) return ST().toast("Apri la sezione Social"); return await window.StudioSocial.pubblica(ds.svSocial, null, false); }
      if (ds.svModo) { V.modo = ds.svModo; mem("modo", V.modo); return ST().rendiTab(); }
      if (ds.svRapido) return await crea({rapido: ds.svRapido, ...(ds.svRapido === "sottotitoli" && V.modo === "auto" ? {voce: true} : {})});
      if (ds.svVia) { await ST().api("/api/studio/video/lavori/" + encodeURIComponent(ds.svVia), {method: "DELETE"}); return ST().rendiTab(); }
      if (ds.svFileVia) { await ST().api("/api/studio/video/file/" + encodeURIComponent(ds.svFileVia), {method: "DELETE"}); V.clip.delete(Number(ds.svFileVia)); return ST().rendiTab(); }
      if (t.id === "sv-mic") return await detta(t);
    } catch (err) { ST().toast(err.message); }
  });
  document.addEventListener("submit", e => { if (e.target.id === "sv-form") { e.preventDefault(); crea({}).catch(err => ST().toast(err.message)); } });
  document.addEventListener("change", e => {
    const t = e.target;
    if (t.id === "sv-auto") V.auto = Number(t.value);
    if (t.dataset && t.dataset.svClip) { const id = Number(t.dataset.svClip); if (t.checked) V.clip.add(id); else V.clip.delete(id); }
    if (t.id === "sv-file-clip" && t.files.length) { caricaTutti([...t.files], "clip"); t.value = ""; }
    if (t.id === "sv-file-logo" && t.files.length) { caricaTutti([t.files[0]], "logo"); t.value = ""; }
    if (t.id === "sv-file-musica" && t.files.length) { caricaTutti([t.files[0]], "musica"); t.value = ""; }
  });
  document.addEventListener("input", e => { if (e.target.id === "sv-richiesta") mem("bozza", e.target.value); });

  /* stile della scheda (piccolo: il resto viene da studio.css) */
  const css = document.createElement("style");
  css.textContent = `.sv-barra{height:8px;border-radius:99px;background:rgba(127,127,127,.18);overflow:hidden;margin:6px 0 2px}
    .sv-barra i{display:block;height:100%;background:#2563eb;border-radius:99px;transition:width .6s ease}
    .sv-stato{display:block;opacity:.75;margin-bottom:6px}.sv-az{margin:4px 0 10px}
    .sv .st-form{display:flex;flex-direction:column;gap:10px;margin-top:10px}
    .sv textarea{resize:vertical;min-height:64px;font:var(--t-sub)}
    .sv-rapidi .st-btn{flex:1 1 auto;justify-content:center}
    .sv-clip{cursor:pointer}.sv-clip input{width:18px;height:18px;vertical-align:middle;accent-color:var(--st-acc)}
    .sv-videos{display:flex;gap:12px;flex-wrap:wrap;padding:4px 0 12px}
    .sv-video{margin:0;flex:0 1 220px;display:flex;flex-direction:column;gap:6px}
    .sv-video.oriz{flex-basis:340px}
    .sv-video video{width:100%;border-radius:14px;background:#000;aspect-ratio:9/16;object-fit:contain}
    .sv-video.oriz video{aspect-ratio:16/9}
    .sv-video figcaption{font:var(--t-foot);color:var(--muted);display:flex;gap:8px;align-items:center;flex-wrap:wrap}`;
  document.head.appendChild(css);

  if (window.Studio && window.Studio.registraTab) window.Studio.registraTab("video", "Video", render);
  else (window.StudioEstensioni = window.StudioEstensioni || []).push({tab: "video", etichetta: "Video", render});
})();
