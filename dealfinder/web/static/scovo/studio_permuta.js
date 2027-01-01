/* Skovo Studio, "Valuta permuta" (modulo studio_permuta.py): foto dell'auto + quello che dice il venditore ->
   PREZZO MASSIMO DI RITIRO (solo per il salone), offerta di partenza, conto voce per voce, cosa controllare.
   - tasto grande in "Fai subito" e scheda "Permute" (elenco, storico, regole del salone);
   - finestra della permuta: foto (anche più d'una), microfono (tieni premuto o tocca) o testo, "Valuta";
   - a voce ("valutami questa permuta") la finestra si apre da sola con la scheda di adesso;
   - "Ritirata": UNA conferma (stesso sì dell'assistente), poi l'auto è nello stock del gestionale.
   Tutto quello che arriva dal server passa da esc(); le foto sono solo data:image/jpeg del server. */
"use strict";
(function () {
  const St = window.Studio;
  if (!St) return;
  const {api, esc, eur, num, toast, finestra, S, $} = St;
  const L = x => Array.isArray(x) ? x : [];
  const PM = {id: null, s: null, azione: null, rec: null, voce: null, occupato: false};
  const IMG = u => /^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(String(u || "")) ? u : "";
  const FONTI = {mano: "scritto da te", voce: "detto a voce", libretto: "dal libretto", targa: "dalla targa", foto: "dalla foto", ai: "stimato dalla foto"};
  const STATI = {bozza: "Da valutare", valutata: "Valutata", ritirata: "Ritirata", rifiutata: "Non fatta"};
  const SCATTI = ["Davanti", "Dietro", "Lati", "Interni", "Cruscotto (km)", "Libretto"];
  /* ondata 3 manuale: date all'italiana ("oggi 14:30", "ieri", "11/12/2026"), mai "2026-12-11T14:30+01:00". Il server
     le manda già nell'ora di Roma: si leggono i numeri così come sono (niente fuso del telefono). */
  function dataIt(v, conOra) {
    const m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/.exec(String(v || ""));
    if (!m) return "";
    const [, a, me, g, h, mi] = m, ora = conOra && h ? ` ${h}:${mi}` : "";
    const oggi = new Date(), d0 = new Date(+a, +me - 1, +g), o0 = new Date(oggi.getFullYear(), oggi.getMonth(), oggi.getDate());
    const giorni = Math.round((o0 - d0) / 864e5);
    if (giorni === 0) return "oggi" + ora;
    if (giorni === 1) return "ieri" + ora;
    return `${g}/${me}/${a}${ora}`;
  }
  window.StudioPermuta = Object.assign(window.StudioPermuta || {}, {dataIt});

  /* ---------- stile (qui e non in studio.css: altri lavorano su quel file) ---------- */
  if (!document.getElementById("pm-stile")) {
    const st = document.createElement("style"); st.id = "pm-stile";
    st.textContent = `/* comodo-permuta */
.pm-grande{display:flex;align-items:center;gap:14px;width:100%;border:0;cursor:pointer;text-align:left;border-radius:20px;padding:16px 18px;margin:0 0 12px;
  background:linear-gradient(135deg,var(--st-acc,#3b6fb0),var(--st-acc-2,#6aa0d8));color:#fff;box-shadow:var(--sh-1);min-height:72px;font:inherit}
.pm-grande span{font-size:30px;line-height:1}.pm-grande b{display:block;font:700 19px/24px var(--disp,inherit)}.pm-grande small{display:block;font:500 14px/19px var(--body,inherit);opacity:.92}
.pm-grande:active{transform:scale(.99)}.pm-grande:focus-visible{outline:3px solid var(--focus);outline-offset:3px}
.pm-foto{display:grid;grid-template-columns:repeat(auto-fill,minmax(84px,1fr));gap:8px;margin:4px 0 8px}
.pm-foto figure{margin:0;position:relative;aspect-ratio:4/3;border-radius:12px;overflow:hidden;background:var(--soft)}
.pm-foto img{width:100%;height:100%;object-fit:cover;display:block}
.pm-foto figure button{position:absolute;top:4px;right:4px;width:28px;height:28px;border-radius:50%;border:0;background:rgba(0,0,0,.55);color:#fff;cursor:pointer;font-size:14px}
.pm-foto figcaption{position:absolute;left:0;right:0;bottom:0;font:600 11px/15px var(--body);color:#fff;background:linear-gradient(transparent,rgba(0,0,0,.6));padding:8px 6px 4px}
.pm-scatta{aspect-ratio:4/3;border-radius:12px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;cursor:pointer;
  background:var(--fill);color:var(--ink);font:600 13px/17px var(--body);border:2px dashed var(--line);text-align:center;padding:4px}
.pm-scatta span{font-size:26px}
.pm-scatti{margin:0 0 6px;font:var(--t-foot);color:var(--muted)}
.pm-parla{display:flex;gap:8px;align-items:stretch;margin:8px 0}
.pm-mic{flex:none;width:64px;min-height:56px;border-radius:18px;border:0;cursor:pointer;font-size:26px;background:var(--cta);color:var(--cta-ink);touch-action:none;-webkit-user-select:none;user-select:none}
.pm-mic[aria-pressed="true"]{background:#e0393e;color:#fff;animation:pm-pulsa 1s ease-in-out infinite alternate}
@keyframes pm-pulsa{to{box-shadow:0 0 0 8px rgba(224,57,62,.25)}}
@media (prefers-reduced-motion:reduce){.pm-mic[aria-pressed="true"]{animation:none}}
.pm-parla form{flex:1;display:flex;gap:6px;min-width:0}
.pm-parla input{flex:1;min-width:0;border:0;background:var(--fill);color:var(--ink);border-radius:var(--r-ctl,12px);padding:11px 14px;font:var(--t-sub);min-height:56px;box-sizing:border-box}
.pm-note{display:flex;flex-direction:column;gap:6px;margin:6px 0}
.pm-note p{margin:0;padding:8px 12px;border-radius:14px;background:var(--soft);font:var(--t-sub);overflow-wrap:anywhere}
.pm-esito{border-radius:20px;padding:16px;margin:10px 0;background:var(--good-soft,#e6f4ec)}
.pm-esito.no{background:var(--warn-soft)}
.pm-max small,.pm-off small{display:block;font:700 12px/16px var(--body);letter-spacing:.04em;text-transform:uppercase;color:var(--muted)}
.pm-max b{display:block;font:800 40px/46px var(--disp,inherit);color:var(--good,#1f7a4d)}
.pm-off{margin-top:8px}.pm-off b{display:block;font:700 26px/32px var(--disp,inherit)}
.pm-riservato{display:inline-block;margin-top:4px;font:600 12px/16px var(--body);color:var(--muted)}
.pm-frase{margin:10px 0 0;font:var(--t-sub)}
.pm-domanda{border-radius:16px;padding:12px 14px;margin:10px 0;background:var(--warn-soft);color:var(--warn);font:600 16px/22px var(--body)}
.pm-valuta{width:100%;justify-content:center;min-height:56px;font-size:18px;border-radius:18px;margin:8px 0}
.pm-danno.tolto .t b{text-decoration:line-through;opacity:.6}
.pm-conto{width:100%;border-collapse:collapse;font:var(--t-sub)}
.pm-conto td{padding:6px 0;border-top:1px solid var(--line)}.pm-conto td.n{text-align:right;white-space:nowrap;font-weight:600}
.pm-conto tr.tot td{font-weight:800;border-top:2px solid var(--ink)}
.pm-lista{margin:4px 0 0;padding-left:20px}.pm-lista li{margin:4px 0;font:var(--t-sub)}
.pm-chip{display:inline-block;margin:2px 4px 2px 0;font:600 12px/16px var(--body);padding:3px 8px;border-radius:999px;background:var(--fill);color:var(--ink-2)}
.pm-ritira{display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end;margin-top:8px}
.pm-ritira label{display:flex;flex-direction:column;gap:4px;font:var(--t-cap);color:var(--muted);flex:1;min-width:140px}
.pm-ritira input{border:0;background:var(--fill);color:var(--ink);border-radius:var(--r-ctl,12px);padding:11px 14px;font:var(--t-sub);min-height:48px}
.pm-regole summary{cursor:pointer;font:var(--t-head);padding:6px 0}
@media (max-width:420px){.pm-max b{font-size:34px;line-height:40px}}`;
    document.head.appendChild(st);
  }

  /* ---------- scheda "Permute" ---------- */
  async function tab() {
    const d = (await api("/api/studio/permuta")) || {};
    const r = d.regole || {}, nomi = d.nomi_regole || {};
    const righe = L(d.permute);
    const campoR = k => `<label class="st-campo">${esc(nomi[k] || k)}<input name="${esc(k)}" type="number" inputmode="decimal" step="any" value="${esc(r[k] ?? "")}"></label>`;
    return `<div class="st-card"><h2>Permute</h2>
        <button type="button" class="pm-grande" data-pm-nuova><span aria-hidden="true">🚘</span><span><b>Valuta una permuta</b><small>Foto all'auto e dimmi cosa ha: ti dico a quanto ritirarla</small></span></button>
        <p class="st-vuoto">Il prezzo massimo di ritiro resta qui, solo per voi. Al cliente si dice l'offerta di partenza.</p></div>
      <div class="st-card"><h2>Valutate</h2>${righe.length ? righe.map(x => `<div class="st-riga st-click" data-pm-apri="${esc(x.id)}" role="button" tabindex="0">
          <div class="t"><b>${esc(x.titolo)}${x.km ? ` · ${num(x.km)} km` : ""}</b><small>${esc([x.cliente, x.targa, STATI[x.stato] || x.stato, dataIt(x.aggiornato)].filter(Boolean).join(" · "))}</small></div>
          <div class="n">${x.stato === "ritirata" ? `${eur(x.ritirata_a)}<br><small class="st-tag verde">in stock</small>` : x.prezzo_max != null ? `max ${eur(x.prezzo_max)}<br><small>offerta ${eur(x.offerta)}</small>` : '<span class="st-tag">da valutare</span>'}</div></div>`).join("")
        : '<p class="st-vuoto">Nessuna permuta ancora. Tocca «Valuta una permuta», fai le foto e dimmi cosa ha l\'auto.</p>'}</div>
      <div class="st-card"><details class="pm-regole"><summary>Regole del salone per le permute</summary>
        <form class="st-form" id="pm-regole">${["margine_pct", "margine_min", "sconto_minimo_pct", "offerta_sconto_pct", "trattativa_pct", "passaggio", "preparazione", "pubblicita", "garanzia_pct", "garanzia_min", "garanzia_max", "rischio_extra_pct"].map(campoR).join("")}
          <label class="st-campo largo"><span><input name="iva_margine" type="checkbox" ${r.iva_margine !== false ? "checked" : ""}> ${esc(nomi.iva_margine || "Conta l'IVA sul margine")}</span></label>
          <h3 class="st-campo largo">Costi di ripristino (€)</h3>
          ${L(d.tabella).map(t => `<label class="st-campo">${esc(t.nome)}<input name="costo_${esc(t.voce)}" type="number" inputmode="numeric" min="0" max="20000" value="${esc(t.euro)}"></label>`).join("")}
          <div class="st-campo largo st-tasti"><button class="st-btn" type="submit">Salva le regole</button></div></form></details></div>`;
  }

  /* ---------- la finestra della permuta ---------- */
  function htmlFoto(s) {
    const f = L(s.foto);
    return `<div class="pm-foto">${f.map((x, i) => `<figure>${IMG(x.mini) ? `<img src="${esc(IMG(x.mini))}" alt="Foto ${i + 1}">` : ""}
        ${x.tipo ? `<figcaption>${esc(String(x.tipo).replace(/_/g, " "))}</figcaption>` : ""}
        ${s.stato !== "ritirata" ? `<button type="button" data-pm-via-foto="${esc(x.id)}" aria-label="Togli la foto ${i + 1}">✕</button>` : ""}</figure>`).join("")}
      ${s.stato !== "ritirata" && f.length < 12 ? `<label class="pm-scatta"><span aria-hidden="true">📷</span>${f.length ? "Altra foto" : "Fai le foto"}
        <input type="file" accept="image/*" capture="environment" multiple id="pm-file" hidden></label>` : ""}</div>
      ${!f.length ? `<p class="pm-scatti">Davanti, dietro, i lati, interni, cruscotto con i km e libretto: anche solo 3-4 vanno bene.</p>` : ""}`;
  }
  function htmlEsito(s) {
    const c = s.calcolo;
    if (!c) return "";
    const ctrl = L(s.da_controllare);
    const danni = L(s.danni);
    return `<div class="pm-esito ${c.non_conviene ? "no" : ""}" role="status">
        <div class="pm-max"><small>Prezzo massimo di ritiro</small><b>${eur(c.prezzo_max)}</b><span class="pm-riservato">🔒 solo per voi, non dirlo al cliente</span></div>
        <div class="pm-off"><small>Offerta di partenza</small><b>${eur(c.offerta)}</b></div>
        <p class="pm-frase">${esc(c.frase || "")}</p></div>
      <div class="st-num">
        <div><b>${eur(c.rivendita)}</b><small>${c.fonte === "autoscout24" ? "rivendita su AutoScout24" : "rivendita in zona, non da AutoScout24"} · ${c.fonte === "stima" ? "stima" : esc(num(c.confronti)) + " auto simili"}</small></div>
        <div><b>${eur(c.margine_atteso)}</b><small>margine atteso</small></div>
        <div><b>${c.giorni_previsti ? esc(num(c.giorni_previsti)) + " giorni" : "–"}</b><small>per venderla (con la preparazione)</small></div>
        <div><b>−${esc(num(c.sotto_mercato_pct))}%</b><small>sotto il mercato</small></div></div>
      ${ctrl.length ? `<h3>Da controllare ancora</h3><ul class="pm-lista">${ctrl.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      <h3>Lavori da fare</h3>${danni.length ? danni.map(d => `<div class="st-riga pm-danno ${d.tolto ? "tolto" : ""}"><div class="t"><b>${esc(d.nome)}${d.quantita > 1 ? " × " + esc(d.quantita) : ""}</b>
          <small>${esc(d.descrizione && d.descrizione !== d.nome ? d.descrizione : "")} ${d.da === "foto" ? "· visto nelle foto" : "· detto a voce"}${d.stimato_ai ? " · costo stimato" : ""}</small></div>
          <div class="n">${eur(d.costo)}${s.stato !== "ritirata" ? ` <button type="button" class="st-btn pic leggero" data-pm-danno="${esc(d.indice)}" data-tolto="${d.tolto ? "0" : "1"}">${d.tolto ? "Rimetti" : "Togli"}</button>` : ""}</div></div>`).join("")
        : '<p class="st-vuoto">Nessun lavoro: se vedi un difetto, dimmelo («graffio sulla portiera»).</p>'}
      <details><summary class="st-btn pic leggero" style="margin-top:10px">Il conto voce per voce</summary>
        <table class="pm-conto">${L(c.voci).filter(v => v.euro).map(v => `<tr><td>${esc(v.nome)}</td><td class="n">${v.euro > 0 ? "" : "−"}${eur(Math.abs(v.euro))}</td></tr>`).join("")}
          <tr class="tot"><td>Prezzo massimo di ritiro</td><td class="n">${eur(c.prezzo_max)}</td></tr></table>
        ${L(c.rischi).length ? `<p class="st-vuoto">Rischio: ${esc(L(c.rischi).map(r => `${r.testo} ${r.pct > 0 ? "+" : ""}${r.pct}%`).join(" · "))}</p>` : ""}</details>`;
  }
  function htmlVeicolo(s) {
    const v = s.veicolo || {}, pr = s.provenienza || {};
    const pezzi = [["Targa", s.targa], ["Km", v.km != null ? num(v.km) : null, pr.km], ["Anno", v.anno, pr.anno], ["Alimentazione", v.carburante, pr.carburante],
                   ["Versione", v.versione, pr.versione], ["Cambio", v.cambio, pr.cambio]].filter(x => x[1] != null && x[1] !== "");
    return `${pezzi.length ? `<p>${pezzi.map(([k, x, da]) => `<span class="pm-chip" title="${esc(FONTI[da] || "")}">${esc(k)}: ${esc(x)}</span>`).join("")}</p>` : ""}
      ${L(s.pregi).length ? `<p>${L(s.pregi).map(p => `<span class="pm-chip">👍 ${esc(p)}</span>`).join("")}</p>` : ""}`;
  }
  function htmlScheda(s) {
    const fatta = s.stato === "ritirata";
    const note = L(s.note).slice(-3);
    const az = PM.azione;
    return `<div class="pm-scheda" data-pm-id="${esc(s.id)}">
      ${htmlFoto(s)}
      ${!fatta ? `<div class="pm-parla"><button type="button" class="pm-mic" id="pm-mic" aria-pressed="false" aria-label="Tieni premuto e parla">🎙️</button>
        <form id="pm-nota" autocomplete="off"><input name="testo" maxlength="1500" placeholder="«Targa AB123CD, 140.000 km, graffio sulla portiera»" enterkeyhint="send" aria-label="Scrivi o detta cosa ha l'auto">
        <button class="st-btn" type="submit" aria-label="Aggiungi">➤</button></form></div>` : ""}
      ${note.length ? `<div class="pm-note">${note.map(n => `<p>«${esc(n.testo)}»</p>`).join("")}</div>` : ""}
      ${htmlVeicolo(s)}
      ${s.domanda ? `<div class="pm-domanda">${esc(s.domanda)}</div>` : ""}
      ${s.nota ? `<div class="pm-domanda">${esc(s.nota)}</div>` : ""}
      ${s.analisi_foto ? `<p class="st-vuoto">${esc(s.analisi_foto)}</p>` : ""}
      ${!fatta ? `<button type="button" class="st-btn pm-valuta" data-pm-valuta>${s.calcolo ? "↻ Rifai il conto" : "✓ Valuta"}</button>` : ""}
      ${htmlEsito(s)}
      ${s.calcolo && !fatta ? `<div class="st-azioni"><button type="button" class="st-btn leggero" data-pm-dimmi>🔊 Dimmelo</button>
          <button type="button" class="st-btn leggero" data-pm-frase>Frase per il cliente</button>
          ${s.stato !== "rifiutata" ? '<button type="button" class="st-btn leggero" data-pm-rifiuta>Non la ritiriamo</button>' : ""}</div>
        <div id="pm-frase-out"></div>
        ${az ? `<div class="st-azione"><p>Confermi? ${esc(az.riassunto)}</p><div class="st-sino"><button type="button" class="st-btn ok" data-pm-si="${esc(az.azione_id)}">✓ Sì, mettila in stock</button>
            <button type="button" class="st-btn leggero" data-pm-no="${esc(az.azione_id)}">✕ No</button></div></div>`
          : `<form class="pm-ritira" id="pm-ritira"><label>Il cliente accetta? Ritirata a (€)<input name="prezzo" type="text" inputmode="numeric" value="${esc(s.offerta ?? "")}"></label>
            <button class="st-btn ok" type="submit">Ritirata ✓</button></form>`}` : ""}
      ${fatta ? `<p class="st-tag verde">Ritirata a ${eur(s.ritirata_a)}: è nello stock del gestionale${s.lavoro_id ? ", con la scheda d'officina dei lavori" : ""}.</p>
        <div class="st-azioni"><a class="st-btn leggero" href="/gestionale">Apri il gestionale</a></div>` : ""}
      <h3>Cliente</h3>${s.cliente ? `<p>${esc(s.cliente.nome)}${s.trattativa_id ? " · collegata alla sua trattativa" : ""}</p>` : ""}
      ${!s.cliente && !fatta ? `<form class="st-form" id="pm-cliente"><label class="st-campo">Nome<input name="cliente" autocomplete="off"></label>
        <label class="st-campo">Telefono<input name="telefono" type="tel" inputmode="tel"></label><div class="st-campo st-tasti"><button class="st-btn leggero" type="submit">Collega</button></div></form>` : ""}
      ${L(s.storico).length > 1 ? `<h3>Storico</h3>${L(s.storico).map(x => `<div class="st-riga"><div class="t"><b>max ${eur(x.prezzo_max)} · offerta ${eur(x.offerta)}</b><small>${esc(dataIt(x.creato, true))} · ${esc(x.motivo || "")}</small></div></div>`).join("")}` : ""}
      </div>`;
  }
  function mostra(s) {
    PM.s = s; PM.id = s.id;
    const d = $("st-dlg");
    const giaQui = d && d.open && d.querySelector(".pm-scheda");
    const top = giaQui ? d.querySelector(".body").scrollTop : 0;
    finestra(s.titolo === "Auto in permuta" ? "Valuta permuta" : "Permuta: " + s.titolo, htmlScheda(s));
    if (giaQui) d.querySelector(".body").scrollTop = top;
  }
  async function apri(id) {
    PM.azione = null;
    mostra((await api("/api/studio/permuta/" + encodeURIComponent(id))) || {});
  }
  async function nuova() {
    PM.azione = null;
    const s = (await api("/api/studio/permuta", {body: {}})) || {};
    mostra(s);
    if (S.tab === "permuta") St.rendiTab();
  }
  const dettoBreve = c => { if (!c) return ""; const x = c.capito || {}; const p = [];
    if (x.targa) p.push("targa " + x.targa); if (x.km) p.push(num(x.km) + " km"); if (x.anno) p.push("anno " + x.anno);
    L(c.difetti).forEach(d => p.push(d.split(" (")[0].toLowerCase())); L(c.pregi).forEach(d => p.push(d.toLowerCase()));
    return p.length ? "Capito: " + p.join(", ") : "Annotato"; };
  async function nota(testo) {
    testo = String(testo || "").trim();
    if (!testo || !PM.id) return;
    const prima = PM.s && PM.s.prezzo_max;
    const s = (await api(`/api/studio/permuta/${encodeURIComponent(PM.id)}/nota`, {body: {testo}})) || {};
    mostra(s); toast(dettoBreve(s.capito), "ok");
    if (s.calcolo && prima != null && s.prezzo_max !== prima) St.parla(`Adesso il massimo è ${eur(s.prezzo_max)}, prima era ${eur(prima)}.`);
    const i = document.querySelector("#pm-nota [name=testo]"); if (i && !matchMedia("(max-width: 979px)").matches) i.focus();
  }
  async function valuta() {
    if (!PM.id) return;
    const b = document.querySelector("[data-pm-valuta]"); if (b) b.textContent = "Guardo foto e mercato…";
    const s = (await api(`/api/studio/permuta/${encodeURIComponent(PM.id)}/valuta`, {body: {}})) || {};
    mostra(s);
    const detto = s.domanda || s.nota || (s.calcolo && s.calcolo.frase);
    if (detto) St.parla(detto);
    const e = document.querySelector(".pm-domanda, .pm-esito"); if (e) e.scrollIntoView({block: "center", behavior: "smooth"});
    if (S.tab === "permuta") St.rendiTab();
  }
  async function fotoLeggera(file) {
    try {
      const img = await createImageBitmap(file);
      const k = Math.min(1, 1600 / Math.max(img.width, img.height));
      const c = document.createElement("canvas"); c.width = Math.max(1, Math.round(img.width * k)); c.height = Math.max(1, Math.round(img.height * k));
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      const u = c.toDataURL("image/jpeg", 0.85);
      if (u.startsWith("data:image/jpeg")) return u;
    } catch (e) {}
    return new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(file); });
  }
  async function caricaFoto(files) {
    files = [...files].slice(0, 12);
    let s = null, n = 0;
    for (const f of files) {
      toast(`Carico la foto ${++n} di ${files.length}…`);
      try { s = (await api(`/api/studio/permuta/${encodeURIComponent(PM.id)}/foto`, {body: {foto: await fotoLeggera(f)}})) || s; }
      catch (e) { toast(e.message, "errore"); break; }
    }
    if (s) { mostra(s); toast(n === 1 ? "Foto aggiunta" : `${n} foto aggiunte`, "ok"); }
  }

  /* ---------- microfono: tieni premuto e parla (o tocca per iniziare e finire) ---------- */
  const riconoscitore = () => window.SpeechRecognition || window.webkitSpeechRecognition;
  function micStato(su) { const m = $("pm-mic"); if (m) { m.setAttribute("aria-pressed", su ? "true" : "false"); m.textContent = su ? "⏺" : "🎙️"; } }
  async function inizia() {
    if (PM.rec || PM.voce) return;
    const serve = S.voceServer !== false && window.MediaRecorder && navigator.mediaDevices && navigator.mediaDevices.getUserMedia;
    if (serve) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true}});
        const pezzi = []; const rec = new MediaRecorder(stream);
        rec.ondataavailable = e => { if (e.data && e.data.size) pezzi.push(e.data); };
        rec.onstop = async () => {
          stream.getTracks().forEach(t => t.stop()); micStato(false);
          const blob = new Blob(pezzi, {type: rec.mimeType || "audio/webm"}); PM.rec = null;
          if (!blob.size) return;
          try { const o = (await api("/api/studio/trascrivi", {raw: blob, method: "POST"})) || {};
            if (o.testo) await nota(o.testo); else toast("Non ho sentito: riprova"); }
          catch (e) { toast(e.message, "errore"); }
        };
        rec.start(); PM.rec = rec; micStato(true); return;
      } catch (e) { PM.rec = null; }
    }
    const R = riconoscitore();
    if (!R) { toast("Qui il microfono non va: scrivilo nel campo accanto"); const i = document.querySelector("#pm-nota [name=testo]"); if (i) i.focus(); return; }
    const r = new R(); r.lang = "it-IT"; r.interimResults = false; PM.voce = r; micStato(true);
    r.onresult = e => { const t = [...e.results].map(x => x[0].transcript).join(" "); nota(t).catch(err => toast(err.message, "errore")); };
    r.onend = () => { PM.voce = null; micStato(false); };
    r.onerror = () => { PM.voce = null; micStato(false); };
    try { r.start(); } catch (e) { PM.voce = null; micStato(false); }
  }
  function ferma() { if (PM.rec && PM.rec.state !== "inactive") PM.rec.stop(); if (PM.voce) try { PM.voce.stop(); } catch (e) {} }
  let premuto = 0;
  document.addEventListener("pointerdown", e => { if (e.target.closest && e.target.closest("#pm-mic")) { premuto = Date.now(); if (!PM.rec && !PM.voce) inizia(); else ferma(); } });
  document.addEventListener("pointerup", e => { if (e.target.closest && e.target.closest("#pm-mic") && premuto && Date.now() - premuto > 600) ferma(); premuto = 0; });

  /* ---------- tocchi ---------- */
  async function clic(e) {
    const t = e.target.closest("[data-pm-nuova], [data-pm-apri], [data-pm-valuta], [data-pm-via-foto], [data-pm-danno], [data-pm-dimmi], [data-pm-frase], [data-pm-si], [data-pm-no], [data-pm-rifiuta]");
    if (!t) return;
    const ds = t.dataset;
    if (PM.occupato) return;
    PM.occupato = true; if (t.tagName === "BUTTON") t.disabled = true;
    try {
      if ("pmNuova" in ds) return await nuova();
      if (ds.pmApri) return await apri(ds.pmApri);
      if ("pmValuta" in ds) return await valuta();
      if (ds.pmViaFoto) return mostra((await api(`/api/studio/permuta/${encodeURIComponent(PM.id)}/foto/${encodeURIComponent(ds.pmViaFoto)}`, {method: "DELETE"})) || {});
      if (ds.pmDanno) return mostra((await api(`/api/studio/permuta/${encodeURIComponent(PM.id)}/danno`, {body: {indice: Number(ds.pmDanno), tolto: ds.tolto === "1"}})) || {});
      if ("pmDimmi" in ds) return St.parla((PM.s && PM.s.calcolo && PM.s.calcolo.frase) || "");
      if ("pmFrase" in ds) {
        const o = (await api(`/api/studio/permuta/${encodeURIComponent(PM.id)}/frase`, {body: {}})) || {};
        const box = $("pm-frase-out");
        if (box) box.innerHTML = `<div class="st-azione"><p style="font-weight:500">${esc(o.frase)}</p>
          <div>${o.whatsapp && /^https:\/\/wa\.me\//.test(o.whatsapp) ? `<a class="st-btn pic wa" href="${esc(o.whatsapp)}" target="_blank" rel="noopener">Manda su WhatsApp</a>` : ""}
          <button type="button" class="st-btn pic leggero" data-pm-copia>Copia</button></div><small>Solo l'offerta di partenza: il massimo resta vostro.</small></div>`;
        PM.frase = o.frase; return;
      }
      if (ds.pmSi) {
        const o = (await api(`/api/studio/azioni/${encodeURIComponent(ds.pmSi)}/conferma`, {method: "POST"})) || {};
        PM.azione = null; toast(o.risposta || "Fatto", o.ok ? "ok" : "errore"); if (o.ok) St.parla(o.risposta);
        delete S.dati.stock; delete S.dati.officina;
        return await apri(PM.id);
      }
      if (ds.pmNo) { await api(`/api/studio/azioni/${encodeURIComponent(ds.pmNo)}/annulla`, {method: "POST"}); PM.azione = null; return mostra(PM.s); }
      if ("pmRifiuta" in ds) { mostra((await api(`/api/studio/permuta/${encodeURIComponent(PM.id)}/rifiuta`, {body: {}})) || {}); toast("Segnata come non fatta"); if (S.tab === "permuta") St.rendiTab(); }
    } catch (err) { toast(err.message || "Qualcosa non ha funzionato: riprova", "errore"); }
    finally { PM.occupato = false; if (t.isConnected && t.tagName === "BUTTON") t.disabled = false; }
  }
  document.addEventListener("click", e => {
    if (e.target.closest && e.target.closest("[data-pm-copia]")) { try { navigator.clipboard.writeText(PM.frase || ""); toast("Copiata", "ok"); } catch (x) {} return; }
    clic(e);
  });
  document.addEventListener("keydown", e => { if ((e.key === "Enter" || e.key === " ") && e.target.matches && e.target.matches("[data-pm-apri]")) { e.preventDefault(); apri(e.target.dataset.pmApri).catch(err => toast(err.message, "errore")); } });
  document.addEventListener("change", e => { if (e.target.id === "pm-file" && e.target.files.length) { caricaFoto(e.target.files); e.target.value = ""; } });
  document.addEventListener("submit", async e => {
    const f = e.target;
    if (!f || !["pm-nota", "pm-ritira", "pm-cliente", "pm-regole"].includes(f.id)) return;
    e.preventDefault();
    try {
      if (f.id === "pm-nota") { const v = f.elements.testo.value; f.elements.testo.value = ""; return await nota(v); }
      if (f.id === "pm-ritira") {
        const p = String(f.elements.prezzo.value || "").trim(); if (!p) return toast("Scrivi a quanto l'hai ritirata");
        PM.azione = (await api(`/api/studio/permuta/${encodeURIComponent(PM.id)}/ritira`, {body: {prezzo: p}})) || null;
        mostra(PM.s); const si = document.querySelector("[data-pm-si]"); if (si) si.focus(); return;
      }
      if (f.id === "pm-cliente") {
        const d = Object.fromEntries(new FormData(f).entries()); if (!d.cliente && !d.telefono) return toast("Scrivi nome o telefono");
        mostra((await api(`/api/studio/permuta/${encodeURIComponent(PM.id)}/cliente`, {body: d})) || {}); return toast("Collegata al cliente", "ok");
      }
      if (f.id === "pm-regole") {
        const d = {}; new FormData(f).forEach((v, k) => { if (String(v).trim() !== "") d[k] = String(v).trim(); });
        d.iva_margine = !!f.elements.iva_margine.checked;
        await api("/api/studio/permuta/regole", {body: d}); toast("Regole salvate", "ok"); return St.rendiTab();
      }
    } catch (err) { toast(err.message || "Qualcosa non ha funzionato: riprova", "errore"); }
  });

  /* ---------- "Fai subito": il tasto grande in cima ---------- */
  const TASTO = `<button type="button" class="pm-grande pm-subito" data-pm-nuova><span aria-hidden="true">🚘</span><span><b>Valuta permuta</b><small>Foto + voce: ti dico a quanto ritirarla</small></span></button>`;
  function ritocca() {
    const p = $("st-pannello");
    if (!p || S.tab !== "oggi") return;
    const sub = p.querySelector(".pg-subito h2"), c = p.querySelector(".pm-subito");
    /* ondata4-comodita-finale: se «Fai subito» ha già il suo tasto «Valuta permuta» (uno dei 6), niente tasto grande in più */
    if (p.querySelector(".pg-subito .pm-subito")) {
      p.querySelectorAll(".pm-subito").forEach(x => { if (x.closest(".pg-subito")) return; const card = x.closest(".st-card"); if (card && card.children.length === 1) card.remove(); else x.remove(); });
      return;
    }
    if (c && (!sub || c.closest(".pg-subito"))) return;
    if (!sub && document.documentElement.classList.contains("nx")) return;   /* aspetto nuovo: «Fai subito» arriva un attimo dopo e il tasto ce l'ha già */
    if (c) { const card = c.closest(".st-card"); if (card && !card.classList.contains("pg-subito")) card.remove(); else c.remove(); }
    if (sub) sub.insertAdjacentHTML("afterend", TASTO);
    else if (p.querySelector(".st-card") && !p.querySelector(".st-scheletro, .st-skel")) p.insertAdjacentHTML("afterbegin", `<div class="st-card">${TASTO}</div>`);
  }
  try { const p = $("st-pannello"); if (p) new MutationObserver(ritocca).observe(p, {childList: true, subtree: true}); } catch (e) {}

  /* ---------- a voce: "valutami questa permuta" apre la scheda di adesso ----------
     unione 12/12: arriva dal canale schermo unico (valuta_permuta/aggiorna_permuta -> "_schermo": {"permuta": id},
     studio.js mostraSchermo -> window.StudioSchermi.permuta), non più da un evento a parte */
  window.StudioSchermi = window.StudioSchermi || {};
  window.StudioSchermi.permuta = id => { if (id) apri(id).catch(() => {}); };

  St.permuta = {apri, nuova, nota};
  if (St.registraTab) St.registraTab("permuta", "Permute", tab);
  else (window.StudioEstensioni = window.StudioEstensioni || []).push({tab: "permuta", etichetta: "Permute", render: tab});
})();
