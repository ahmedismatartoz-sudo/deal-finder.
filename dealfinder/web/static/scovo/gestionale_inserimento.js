/* Gestionale Skovo: "Aggiungi auto" con l'inserimento automatico (28/11). Il commerciante fa le foto; l'AI legge la
   targa, riconosce l'auto, trova la versione e compila la scheda; lui scrive SOLO i km e il sito consiglia il prezzo
   dalle auto simili (mai sopra la mediana, nessun numero con pochi confronti). Telefono prima di tutto (390 px).
   Si apre da gestionale.js: SkovoIns.apri({api, toast, fine, aMano}). La targa resta solo nell'area del commerciante. */
"use strict";
(function () {
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const num = n => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const eur = n => num(n) + " €";
  const FONTE = {targa: "Targa", foto: "Foto", ai: "AI", mano: "Tu"};
  const CAMPI = [["marca", "Marca"], ["modello", "Modello"], ["anno", "Anno"], ["carburante", "Alimentazione"],
                 ["cambio", "Cambio"], ["potenza_kw", "Potenza kW"], ["cilindrata_cc", "Cilindrata cm³"],
                 ["carrozzeria", "Carrozzeria"], ["colore", "Colore"], ["porte", "Porte"], ["posti", "Posti"],
                 ["euro", "Classe Euro"], ["prima_immatricolazione", "Prima immatricolazione"]];
  const NOMI = {benzina: "Benzina", diesel: "Diesel", gpl: "GPL", metano: "Metano", ibrida: "Ibrida", elettrica: "Elettrica",
                manuale: "Manuale", automatico: "Automatico"};
  const LATO = 1920;
  let D = null;            // dipendenze da gestionale.js
  const S = {ins: null, locali: [], caricando: 0, poll: null, lingua: "it", prezzoT: null, catalogo: {}, salvata: null,
             testiModificati: false, prezzoScelto: null, km: ""};
  let $r = null;

  /* ---------- avvio ---------- */
  async function apri(dip) {
    D = dip;
    $r = document.getElementById("gs-ins");
    document.getElementById("gs").hidden = true;
    $r.hidden = false;
    window.scrollTo(0, 0);
    S.locali = []; S.salvata = null; S.testiModificati = false; S.prezzoScelto = null; S.km = "";
    $r.innerHTML = `<p class="gs-wait">Preparo la scheda…</p>`;
    try { S.ins = await D.api("/api/gestionale/inserimento", {method: "POST", body: {}}); }
    catch (e) { $r.innerHTML = `<div class="gsi-pad"><p class="gs-err">${esc(e.message)}</p><button class="gs-btn" data-gi="esci">Torna allo stock</button></div>`; return; }
    S.km = S.ins.km != null ? String(S.ins.km) : "";
    if (S.ins.analisi.stato === "in_corso") seguiAnalisi();
    disegna();
    if (S.ins.foto.some(f => f.migliora_stato === "in_coda" || f.migliora_stato === "in_corso")) seguiFoto();
  }
  function esci(fatto) {
    clearTimeout(S.poll);
    $r.hidden = true; $r.innerHTML = "";
    document.getElementById("gs").hidden = false;
    if (location.hash === "#aggiungi") history.replaceState(null, "", location.pathname);
    D.fine(fatto);
  }

  /* ---------- foto: riduzione nel telefono e caricamento progressivo ---------- */
  async function riduci(file) {
    let img;
    try { img = await createImageBitmap(file, {imageOrientation: "from-image"}); } catch (e) { img = await createImageBitmap(file); }
    const k = Math.min(1, LATO / Math.max(img.width, img.height));
    const c = document.createElement("canvas");
    c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    if (img.close) img.close();
    return c.toDataURL("image/jpeg", 0.85);
  }
  function aggiungiFile(files) {
    const max = S.ins.limiti.foto_max - S.ins.foto.length - S.locali.filter(l => l.stato !== "errore").length;
    const lista = [...files].filter(f => /^image\//.test(f.type)).slice(0, Math.max(0, max));
    if (files.length > lista.length) D.toast(`Al massimo ${S.ins.limiti.foto_max} foto: ne ho tenute ${lista.length}`);
    for (const f of lista) S.locali.push({chiave: Math.random().toString(36).slice(2), file: f, url: URL.createObjectURL(f), stato: "attesa"});
    disegnaFoto();
    pompa();
  }
  async function pompa() {
    while (S.caricando < 2) {
      const l = S.locali.find(x => x.stato === "attesa");
      if (!l) break;
      l.stato = "carico"; S.caricando++; disegnaFoto();
      (async () => {
        try {
          const r = await D.api(`/api/gestionale/inserimento/${S.ins.id}/foto`, {method: "POST", body: {foto: await riduci(l.file)}});
          l.stato = "fatta"; l.id = r.id;
        } catch (e) { l.stato = "errore"; l.err = e.message; }
        S.caricando--;
        if (!S.locali.some(x => x.stato === "attesa" || x.stato === "carico")) await finiti(); else disegnaFoto();
        pompa();
      })();
    }
  }
  async function finiti() {
    const ordine = ordineCorrente();
    try { S.ins = await D.api(`/api/gestionale/inserimento/${S.ins.id}/foto`, {method: "PUT", body: {ordine}}); } catch (e) { D.toast(e.message); }
    S.locali.filter(l => l.stato === "fatta").forEach(l => URL.revokeObjectURL(l.url));
    S.locali = S.locali.filter(l => l.stato === "errore");
    disegna();
  }
  function elementi() {     /* foto del server + foto in caricamento, nell'ordine mostrato */
    return S.ins.foto.map(f => ({tipo: "s", id: f.id, f})).concat(S.locali.map(l => ({tipo: "l", chiave: l.chiave, l})));
  }
  function ordineCorrente() {
    return elementi().map(e => e.tipo === "s" ? e.id : e.l.id).filter(Boolean);
  }

  /* riordino a trascinamento (dito o mouse): si tiene premuta la foto e la si porta al posto giusto */
  let drag = null;
  function iniziaDrag(ev, el) {
    if (ev.button > 0 || ev.target.closest("button")) return;
    const parti = () => {
      drag = {el, id: el.dataset.k, x0: ev.clientX, y0: ev.clientY};
      el.classList.add("gsi-drag");
      el.setPointerCapture && el.setPointerCapture(ev.pointerId);
      if (navigator.vibrate) navigator.vibrate(10);
    };
    if (ev.pointerType === "mouse") { parti(); return; }
    const t = setTimeout(parti, 220);
    const via = () => { clearTimeout(t); el.removeEventListener("pointerup", via); el.removeEventListener("pointercancel", via); };
    el.addEventListener("pointerup", via); el.addEventListener("pointercancel", via);
    el._annulla = (e2) => { if (Math.hypot(e2.clientX - ev.clientX, e2.clientY - ev.clientY) > 8) via(); };
  }
  function muoviDrag(ev) {
    if (!drag) { const el = ev.target.closest && ev.target.closest(".gsi-th"); if (el && el._annulla) el._annulla(ev); return; }
    ev.preventDefault();
    drag.el.style.transform = `translate(${ev.clientX - drag.x0}px,${ev.clientY - drag.y0}px) scale(1.04)`;
    drag.el.style.pointerEvents = "none";
    const sotto = document.elementFromPoint(ev.clientX, ev.clientY);
    drag.el.style.pointerEvents = "";
    const altra = sotto && sotto.closest(".gsi-th");
    if (altra && altra !== drag.el && altra.dataset.k) { drag.sopra = altra.dataset.k; document.querySelectorAll(".gsi-th.sopra").forEach(x => x.classList.remove("sopra")); altra.classList.add("sopra"); }
  }
  async function fineDrag() {
    if (!drag) return;
    const {id, sopra} = drag;
    drag.el.classList.remove("gsi-drag"); drag.el.style.transform = "";
    drag = null;
    if (!sopra || sopra === id) { disegnaFoto(); return; }
    sposta(id, sopra);
  }
  function sposta(da, a) {
    const el = elementi(), k = e => e.tipo === "s" ? "s" + e.id : "l" + e.chiave;
    const i = el.findIndex(e => k(e) === da), j = el.findIndex(e => k(e) === a);
    if (i < 0 || j < 0) return;
    const [x] = el.splice(i, 1); el.splice(j, 0, x);
    S.ins.foto = el.filter(e => e.tipo === "s").map(e => e.f);
    S.locali = el.filter(e => e.tipo === "l").map(e => e.l);
    disegnaFoto();
    if (!S.locali.length) D.api(`/api/gestionale/inserimento/${S.ins.id}/foto`, {method: "PUT", body: {ordine: ordineCorrente()}})
      .then(r => { S.ins = r; }).catch(e => D.toast(e.message));
  }

  /* ---------- analisi ---------- */
  async function analizza() {
    try {
      await D.api(`/api/gestionale/inserimento/${S.ins.id}/analizza`, {method: "POST"});
      S.ins.analisi.stato = "in_corso"; disegna(); seguiAnalisi();
    } catch (e) { D.toast(e.message); }
  }
  let passo = 0;
  async function seguiAnalisi() {
    clearTimeout(S.poll);
    S.poll = setTimeout(async () => {
      try {
        const r = await D.api(`/api/gestionale/inserimento/${S.ins.id}`);
        S.ins = r; passo++;
        if (r.analisi.stato === "in_corso") { aggiornaAttesa(); seguiAnalisi(); return; }
        disegna(); window.scrollTo({top: 0});
        if (r.analisi.stato === "errore") D.toast(r.analisi.messaggio || "Analisi non riuscita");
      } catch (e) { seguiAnalisi(); }
    }, 1500);
  }
  function aggiornaAttesa() {
    const el = document.getElementById("gsi-passi");
    if (!el) return;
    el.querySelectorAll("li").forEach((li, i) => li.classList.toggle("on", i <= Math.min(3, Math.floor(passo / 2))));
  }
  async function seguiFoto() {
    setTimeout(async () => {
      try {
        const r = await D.api(`/api/gestionale/inserimento/${S.ins.id}`);
        S.ins.foto = r.foto; disegnaMigliora();
        if (r.foto.some(f => f.migliora_stato === "in_coda" || f.migliora_stato === "in_corso")) seguiFoto();
      } catch (e) { seguiFoto(); }
    }, 2500);
  }

  /* ---------- disegno ---------- */
  function badge(c) {
    if (!c) return "";
    return `<span class="gsi-src ${esc(c.da)}${c.controlla ? " chk" : ""}">${c.controlla ? "Da controllare" : FONTE[c.da] || ""}</span>`;
  }
  function vistaFoto() {
    const n = S.ins.foto.length + S.locali.filter(l => l.stato !== "errore").length, lim = S.ins.limiti;
    const occupato = S.locali.some(l => l.stato === "attesa" || l.stato === "carico");
    const analizzata = S.ins.analisi.stato === "fatta";
    return `<section class="gsi-card" aria-labelledby="gsi-t-foto">
      <div class="gsi-h"><h2 id="gsi-t-foto">Foto</h2><span class="gsi-count${n < lim.foto_min ? " poche" : ""}">${n}/${lim.foto_max}</span></div>
      <p class="gsi-sub">${n < lim.foto_min ? `Ne servono almeno ${lim.foto_min}: 3/4 davanti, lati, retro, interni, cruscotto, bagagliaio.` : "Tieni premuta una foto e trascinala per cambiare l'ordine. La prima è la copertina."}</p>
      <div class="gsi-grid" id="gsi-grid">${griglia()}</div>
      <div class="gsi-add">
        <label class="gs-btn main gsi-file"><input type="file" accept="image/*" capture="environment" multiple data-gi-file>Scatta foto</label>
        <label class="gs-btn gsi-file"><input type="file" accept="image/jpeg,image/png,image/webp,image/heic" multiple data-gi-file>Dalla galleria</label>
      </div>
      ${S.ins.foto.length && !analizzata && S.ins.analisi.stato !== "in_corso" ? `<button class="gs-btn main gsi-big" data-gi="analizza" ${occupato ? "disabled" : ""}>${occupato ? "Carico le foto…" : S.ins.possibilita.ai ? "Riconosci l'auto con l'AI" : "Continua"}</button>
        ${S.ins.possibilita.ai ? `<p class="gsi-note">Una sola lettura di tutte le foto: targa, modello, colore, foto mancanti o venute male.</p>` : `<p class="gsi-note">AI non disponibile ora: sceglierai marca, modello e versione dalla lista.</p>`}` : ""}
      ${analizzata && S.ins.possibilita.ai ? `<button class="gs-btn small" data-gi="analizza">Rileggi le foto</button>` : ""}
    </section>`;
  }
  function griglia() {
    const el = elementi();
    if (!el.length) return `<p class="gsi-vuoto">Nessuna foto ancora</p>`;
    return el.map((e, i) => {
      const k = e.tipo === "s" ? "s" + e.id : "l" + e.chiave;
      if (e.tipo === "s") {
        const f = e.f;
        const prob = f.problemi && f.problemi.length;
        return `<figure class="gsi-th${prob ? " warn" : ""}" data-k="${k}" tabindex="0" aria-label="Foto ${i + 1}${f.tipo_nome ? ", " + esc(f.tipo_nome) : ""}">
          <img src="${esc(f.scelta === "migliorata" && f.url_migliorata ? f.url_migliorata : f.url)}" alt="" draggable="false" decoding="async">
          ${i === 0 ? `<span class="gsi-cover">Copertina</span>` : ""}
          <figcaption>${f.tipo_nome ? esc(f.tipo_nome) : `Foto ${i + 1}`}${prob ? ` · <b>${esc(f.problemi.join(", "))}</b>` : ""}</figcaption>
          <button type="button" class="gsi-del" data-gi="foto-via" data-f="${f.id}" aria-label="Elimina la foto ${i + 1}">✕</button></figure>`;
      }
      const l = e.l;
      return `<figure class="gsi-th ${l.stato}" data-k="${k}" aria-label="Foto ${i + 1} in caricamento"><img src="${esc(l.url)}" alt="" draggable="false">
        <span class="gsi-prog">${l.stato === "errore" ? "Non caricata" : l.stato === "carico" ? "Carico…" : "In coda"}</span>
        ${l.stato === "errore" ? `<button type="button" class="gsi-del" data-gi="locale-via" data-k="${l.chiave}" aria-label="Togli">✕</button>` : ""}</figure>`;
    }).join("");
  }
  function vistaAttesa() {
    return `<section class="gsi-card gsi-wait" aria-live="polite"><h2>Sto guardando le foto…</h2>
      <ol id="gsi-passi"><li class="on">Classifico le foto e controllo le inquadrature</li><li>Leggo la targa</li><li>Cerco il modello esatto</li><li>Preparo la scheda</li></ol>
      <div class="gsi-bar"><i></i></div></section>`;
  }
  function vistaAvvisi() {
    const av = S.ins.analisi.avvisi || [];
    const msg = S.ins.analisi.messaggio;
    if (!av.length && !msg) return "";
    return `<section class="gsi-card gsi-avv" aria-label="Avvisi sulle foto">${msg ? `<p><b>${esc(msg)}</b></p>` : ""}
      ${av.length ? `<ul>${av.map(a => `<li>${esc(a)}</li>`).join("")}</ul>` : ""}</section>`;
  }
  function vistaTarga() {
    const t = S.ins.targa, vis = S.ins.analisi.visura;
    const stato = t.testo ? (t.da === "mano" ? "scritta da te" : `letta dalle foto${t.confidenza != null ? ` (${Math.round(t.confidenza * 100)}%)` : ""}`) : "non letta";
    return `<section class="gsi-card" aria-labelledby="gsi-t-targa"><div class="gsi-h"><h2 id="gsi-t-targa">Targa</h2><span class="gsi-src ${t.testo ? (t.da_confermare ? "ai chk" : t.da === "mano" ? "mano" : "foto") : "chk"}">${t.da_confermare ? "Da confermare" : stato}</span></div>
      <form class="gsi-row" data-gi-form="targa"><input class="gsi-plate" id="gsi-targa" value="${esc(t.testo || "")}" maxlength="9" autocapitalize="characters" spellcheck="false" autocomplete="off" aria-label="Targa" placeholder="AB123CD">
        <button class="gs-btn" type="submit">${t.testo ? "Conferma" : "Cerca"}</button></form>
      <p class="gsi-note">${esc(t.nota)}.${S.ins.possibilita.visura ? " Con la targa leggiamo i dati tecnici dal servizio targhe." : " Servizio targhe non attivo: i dati vengono dalle foto e dalla lista."}</p>
      ${vis && vis.messaggio ? `<p class="gsi-note warn">${esc(vis.messaggio)}</p>` : vis && vis.ok ? `<p class="gsi-note good">Dati tecnici trovati dalla targa${vis.da_cache ? " (già cercata, nessun costo)" : ""}.</p>` : ""}
    </section>`;
  }
  function opzioni(lista, v, vuoto) {
    return `<option value="">${vuoto}</option>` + lista.map(([k, t]) => `<option value="${esc(k)}" ${String(v ?? "") === String(k) ? "selected" : ""}>${esc(t)}</option>`).join("");
  }
  function vistaScheda() {
    const c = S.ins.campi, L = S.ins.liste, ver = S.ins.versione;
    const campo = ([k, t]) => {
      const v = c[k] ? c[k].v : "";
      let input;
      if (k === "carburante") input = `<select data-campo="${k}">${opzioni(L.carburanti.map(x => [x, NOMI[x]]), v, "Scegli")}</select>`;
      else if (k === "cambio") input = `<select data-campo="${k}">${opzioni(L.cambi.map(x => [x, NOMI[x]]), v, "Scegli")}</select>`;
      else if (k === "carrozzeria") input = `<select data-campo="${k}">${opzioni(L.carrozzerie, v, "Scegli")}</select>`;
      else if (k === "marca") input = `<input data-campo="${k}" value="${esc(v)}" list="gsi-marche" autocomplete="off">`;
      else if (k === "modello") input = `<input data-campo="${k}" value="${esc(v)}" list="gsi-modelli" autocomplete="off">`;
      else input = `<input data-campo="${k}" value="${esc(v)}" ${["anno", "potenza_kw", "cilindrata_cc", "porte", "posti"].includes(k) ? 'inputmode="numeric"' : ""} autocomplete="off">`;
      return `<label class="gsi-f${c[k] && c[k].controlla ? " chk" : ""}"><span>${t}${badge(c[k])}</span>${input}</label>`;
    };
    const alt = ver && ver.alternative && ver.alternative.length ? `<div class="gsi-chips" role="group" aria-label="Altre versioni">${ver.alternative.slice(0, 6).map(a => `<button type="button" class="gsi-chip" data-gi="versione" data-v="${esc(a)}">${esc(a)}</button>`).join("")}</div>` : "";
    const verTxt = ver && ver.scelta
      ? `<p class="gsi-ver"><b>Versione:</b> ${esc(ver.scelta)} <span class="gsi-src ${ver.sicura ? "targa" : "chk"}">${ver.sicura ? "sicura" : "da confermare"}</span></p><p class="gsi-note">${esc(ver.testo || "")}</p>`
      : `<p class="gsi-ver"><b>Versione:</b> da scegliere</p>`;
    return `<section class="gsi-card" aria-labelledby="gsi-t-auto"><div class="gsi-h"><h2 id="gsi-t-auto">${esc(S.ins.titolo || "L'auto")}</h2></div>
      ${verTxt}${alt}
      <div class="gsi-row"><button type="button" class="gs-btn small" data-gi="lista-versioni">Scegli dalla lista</button>
        <input id="gsi-ver-mano" placeholder="o scrivi la versione" aria-label="Versione scritta a mano" value="" autocomplete="off"><button type="button" class="gs-btn small" data-gi="versione-mano">Usa</button></div>
      <div id="gsi-lista"></div>
      <div class="gsi-campi">${CAMPI.map(campo).join("")}</div>
      <datalist id="gsi-marche">${(S.catalogo.marche || []).map(m => `<option value="${esc(m)}">`).join("")}</datalist>
      <datalist id="gsi-modelli">${(S.catalogo.modelli || []).map(m => `<option value="${esc(m)}">`).join("")}</datalist>
      <p class="gsi-legend"><span class="gsi-src targa">Targa</span> dal servizio targhe · <span class="gsi-src foto">Foto</span> visto nelle foto · <span class="gsi-src ai">AI</span> stimato · <span class="gsi-src chk">Da controllare</span></p>
    </section>`;
  }
  function vistaKm() {
    const kt = S.ins.km_tipici;
    return `<section class="gsi-card gsi-km" aria-labelledby="gsi-t-km"><div class="gsi-h"><h2 id="gsi-t-km"><label for="gsi-kmin">Chilometri</label></h2><span class="gsi-req">obbligatorio</span></div>
      <div class="gsi-kmbox"><input id="gsi-kmin" inputmode="numeric" autocomplete="off" required aria-required="true" aria-describedby="gsi-kmaiuto" value="${esc(S.km)}"><span>km</span></div>
      <p class="gsi-aiuto" id="gsi-kmaiuto">${kt ? esc(kt.testo) : "L'unico dato che non possiamo sapere: leggilo sul cruscotto"}</p></section>`;
  }
  function vistaPrezzo() {
    const p = S.ins.prezzo;
    if (!S.km) return `<section class="gsi-card gsi-price muted" aria-label="Prezzo consigliato"><h2>Prezzo consigliato</h2><p class="gsi-note">Arriva appena scrivi i km.</p></section>`;
    if (!p) return `<section class="gsi-card gsi-price muted"><h2>Prezzo consigliato</h2><p class="gsi-note">Calcolo…</p></section>`;
    if (p.stato !== "ok") return `<section class="gsi-card gsi-price" aria-labelledby="gsi-t-p"><h2 id="gsi-t-p">Prezzo consigliato</h2><p class="gsi-insuff"><b>Dati insufficienti</b>${esc(p.testo || "")}</p>
      <label class="gsi-f"><span>Il tuo prezzo €</span><input id="gsi-prezzo" inputmode="numeric" value="${esc(S.prezzoScelto ?? "")}" autocomplete="off"></label></section>`;
    const prezzo = S.prezzoScelto ?? p.consigliato;
    const fa = prezzo <= p.fasce.veloce_fino ? "veloce" : prezzo <= p.fasce.alto_oltre ? "in_linea" : "alto";
    const FT = {veloce: "Vende in fretta", in_linea: "In linea col mercato", alto: "Alto: rischia di restare fermo"};
    return `<section class="gsi-card gsi-price" aria-labelledby="gsi-t-p"><h2 id="gsi-t-p">Prezzo consigliato</h2>
      <p class="gsi-big-price">${eur(p.consigliato)}</p>
      <p class="gsi-note">${esc(p.testo)}. Mai sopra la mediana delle auto simili.</p>
      <ol class="gsi-fasce" aria-label="Fasce di prezzo">
        <li class="veloce${fa === "veloce" ? " on" : ""}"><b>Vende in fretta</b>fino a ${eur(p.fasce.veloce_fino)}</li>
        <li class="in_linea${fa === "in_linea" ? " on" : ""}"><b>In linea</b>${eur(p.fasce.veloce_fino + 100)} – ${eur(p.fasce.alto_oltre)}</li>
        <li class="alto${fa === "alto" ? " on" : ""}"><b>Alto</b>oltre ${eur(p.fasce.alto_oltre)}</li></ol>
      <label class="gsi-f"><span>Il tuo prezzo €</span><input id="gsi-prezzo" inputmode="numeric" value="${esc(prezzo)}" autocomplete="off"></label>
      <p class="gsi-fascia ${fa}" id="gsi-fascia" aria-live="polite">${FT[fa]}</p></section>`;
  }
  function disegnaPrezzo() {
    const el = document.getElementById("gsi-prezzo-box");
    if (el) el.innerHTML = vistaPrezzo();
  }
  function vistaMigliora() {
    const ins = S.ins, est = ins.foto.filter(f => f.esterna);
    const pr = ins.possibilita.foto_ai;
    const copri = `<label class="gs-check"><input type="checkbox" id="gsi-copri" ${ins.opzioni.copri_targa ? "checked" : ""}>Copri la targa nelle foto pubblicate${ins.foto.some(f => f.targa_trovata) ? "" : " (non l'abbiamo trovata nelle foto)"}</label>
      <label class="gsi-logo">Logo del salone sulla targa (facoltativo)<input type="file" accept="image/png,image/jpeg,image/webp" id="gsi-logo"></label>`;
    if (!pr || !est.length) return `<section class="gsi-card" aria-labelledby="gsi-t-m"><h2 id="gsi-t-m">Targa nelle foto</h2>${copri}</section>`;
    const inCorso = est.some(f => f.migliora_stato === "in_coda" || f.migliora_stato === "in_corso");
    const fatte = est.filter(f => f.url_migliorata);
    return `<section class="gsi-card" aria-labelledby="gsi-t-m"><div class="gsi-h"><h2 id="gsi-t-m">Foto da showroom</h2><span class="gsi-count">${est.length} esterne</span></div>
      <p class="gsi-etica">${esc(ins.vincolo_foto)}</p>
      <div class="gsi-chips" role="radiogroup" aria-label="Sfondo">${ins.sfondi.map(s => `<button type="button" role="radio" aria-checked="${ins.opzioni.sfondo === s.k}" class="gsi-chip sf" data-gi="sfondo" data-v="${s.k}"><i style="background:${esc(s.colore)}"></i>${esc(s.nome)}</button>`).join("")}</div>
      ${vistaShowroom()}
      ${copri}
      ${vistaCosto()}
      <button class="gs-btn main gsi-big" data-gi="migliora" ${inCorso ? "disabled" : ""}>${inCorso ? "Miglioro le foto…" : fatte.length ? "Rifai le foto esterne" : "Migliora le foto esterne"}</button>
      <div id="gsi-pd">${vistaPrimaDopo()}</div></section>`;
  }
  function euro(v) { return v == null ? "" : v.toLocaleString("it-IT", {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function vistaShowroom() {
    const ss = S.ins.sfondo_salone;
    if (!ss || S.ins.opzioni.sfondo !== "salone") return "";
    return `<div class="gsi-showroom"><img src="${esc(ss.anteprima)}" alt="Il tuo showroom: ${esc(ss.nome)}" loading="lazy" width="320" height="200" style="max-width:100%;height:auto;border-radius:8px">
      <p class="gsi-note">Il tuo showroom: <b>${esc(ss.nome)}</b>. È solo tuo e uguale su tutte le tue auto.</p>
      <div class="gsi-row"><select id="gsi-stile" aria-label="Stile dello showroom">${ss.stili.map(x => `<option value="${esc(x.k)}" ${x.k === ss.stile ? "selected" : ""}>${esc(x.nome)}</option>`).join("")}</select>
        <button type="button" class="gs-btn" data-gi="stile">Usa questo stile</button><button type="button" class="gs-btn" data-gi="stile-altro">Un altro a sorpresa</button></div></div>`;
  }
  function vistaCosto() {
    const c = S.ins.costo_foto;
    if (!c) return "";
    const tetto = `<p class="gsi-note">In automatico lavoriamo fino a ${c.tetto} foto esterne: la copertina con l'AI (massima qualità), le altre con lo sfondo ricomposto in 4K. Le altre restano originali.</p>`;
    if (!c.lavorate || c.costo_usd == null) return tetto;
    return tetto + `<p class="gsi-note good">Costo stimato di queste foto: <b>${euro(c.costo_usd)} $</b>${c.senza_risparmio_usd != null ? ` (tutte con l'AI completa sarebbero ${euro(c.senza_risparmio_usd)} $)` : ""}${c.da_cache ? `, ${c.da_cache} già pagate prima (gratis)` : ""}. Auto verificata identica in ${c.verificate} foto su ${c.lavorate}.</p>`;
  }
  function vistaLavoro(f) {
    const l = f.lavoro;
    if (!l || !l.modo) return "";
    const ok = l.controllo && l.controllo.ok;
    return `<p class="gsi-note ${ok ? "good" : "warn"}">${esc(l.modo_nome || "")}${l.da_cache ? " · già pagata prima: gratis" : l.costo_usd != null ? ` · ${euro(l.costo_usd)} $` : ""} · ${esc(l.controllo ? l.controllo.testo : "")}${l.nota ? ` · ${esc(l.nota)}` : ""}</p>`;
  }
  function vistaPrimaDopo() {
    const est = S.ins.foto.filter(f => f.esterna && f.migliora_stato !== "no");
    if (!est.length) return "";
    return `<ul class="gsi-pd">${est.map(f => `<li><div class="gsi-pd-img">
        <figure${f.scelta === "originale" ? ' class="on"' : ""}><img src="${esc(f.url)}" alt="Prima: ${esc(f.tipo_nome || "")}" loading="lazy"><figcaption>Prima</figcaption></figure>
        <figure${f.scelta === "migliorata" ? ' class="on"' : ""}>${f.url_migliorata ? `<img src="${esc(f.url_migliorata)}" alt="Dopo: ${esc(f.tipo_nome || "")}" loading="lazy">` : `<span class="gsi-ph">${f.migliora_stato === "errore" ? esc(f.migliora_errore || "Non riuscita") : f.migliora_stato === "in_corso" ? "Lavoro…" : "In coda"}</span>`}<figcaption>Dopo</figcaption></figure></div>
      ${vistaLavoro(f)}
      ${f.url_migliorata ? `<div class="gsi-seg" role="radiogroup" aria-label="Quale tenere: ${esc(f.tipo_nome || "")}"><button type="button" role="radio" aria-checked="${f.scelta === "originale"}" data-gi="scegli" data-f="${f.id}" data-v="originale">Tieni l'originale</button><button type="button" role="radio" aria-checked="${f.scelta === "migliorata"}" data-gi="scegli" data-f="${f.id}" data-v="migliorata">Tieni la migliorata</button></div>` : ""}</li>`).join("")}</ul>`;
  }
  async function cambiaStile(stile) {
    try { S.ins.sfondo_salone = await D.api("/api/gestionale/sfondo-salone", {method: "POST", body: {stile}}); disegnaMigliora(); }
    catch (e) { D.toast(e.message); }
  }
  function disegnaMigliora() { const el = document.getElementById("gsi-m-box"); if (el) el.innerHTML = vistaMigliora(); const g = document.getElementById("gsi-grid"); if (g) g.innerHTML = griglia(); }
  function vistaTesti() {
    const t = S.ins.testi, an = S.ins.analisi, L = S.lingua;
    const dot = (S.dotazioni ?? (an.dotazioni || []).join("\n"));
    const cur = t && t[L] ? t[L] : {titolo: "", descrizione: ""};
    return `<section class="gsi-card" aria-labelledby="gsi-t-t"><div class="gsi-h"><h2 id="gsi-t-t">Annuncio</h2>${t ? `<span class="gsi-src ${t.da === "ai" ? "ai" : "mano"}">${t.da === "ai" ? "Scritto dall'AI" : "Modello base"}</span>` : ""}</div>
      ${an.difetti && an.difetti.length ? `<p class="gsi-note warn"><b>Segni d'uso visti nelle foto</b> (restano nell'annuncio): ${esc(an.difetti.join("; "))}</p>` : ""}
      <label class="gsi-f"><span>Dotazioni <small>una per riga${an.dotazioni && an.dotazioni.length ? ", quelle viste nelle foto sono da controllare" : ""}</small></span><textarea id="gsi-dot" rows="4">${esc(dot)}</textarea></label>
      <label class="gsi-f"><span>Note del salone <small>tagliandi, garanzia, proprietari: solo se vere</small></span><textarea id="gsi-note" rows="3">${esc(S.note || "")}</textarea></label>
      <button class="gs-btn${t ? "" : " main"}" data-gi="testi">${t ? "Riscrivi i testi" : "Scrivi i testi (italiano, tedesco, inglese)"}</button>
      ${t ? `<div class="gs-tabs gsi-lang" role="tablist">${[["it", "Italiano"], ["de", "Deutsch"], ["en", "English"]].map(([k, n]) => `<button role="tab" aria-selected="${L === k}" data-gi="lingua" data-v="${k}">${n}</button>`).join("")}</div>
        <label class="gsi-f"><span>Titolo</span><input id="gsi-tit" value="${esc(cur.titolo)}" maxlength="150"></label>
        <label class="gsi-f"><span>Descrizione</span><textarea id="gsi-desc" rows="9" maxlength="5000">${esc(cur.descrizione)}</textarea></label>
        <p class="gsi-note">Rileggilo: niente promesse che non puoi mantenere, nessun difetto nascosto. Il tedesco e l'inglese servono per mobile.de.</p>` : ""}
    </section>`;
  }
  function vistaSalva() {
    const ok = S.km !== "" && S.ins.campi.marca && S.ins.campi.modello;
    return `<div class="gsi-dock"><div><b>${esc(S.ins.titolo || "Nuova auto")}</b><span>${S.km ? num(Number(S.km)) + " km" : "Mancano i km"}${S.prezzoScelto || (S.ins.prezzo && S.ins.prezzo.consigliato) ? " · " + eur(S.prezzoScelto || S.ins.prezzo.consigliato) : ""}</span></div>
      <button class="gs-btn main" data-gi="salva" ${ok ? "" : "disabled"}>Salva nello stock</button></div>`;
  }
  function disegnaFoto() { const g = document.getElementById("gsi-grid"); if (g) g.innerHTML = griglia(); else disegna(); const c = document.querySelector(".gsi-count"); if (c) { const n = S.ins.foto.length + S.locali.filter(l => l.stato !== "errore").length; c.textContent = `${n}/${S.ins.limiti.foto_max}`; } }
  function disegna() {
    if (S.salvata) {
      $r.innerHTML = `<div class="gsi-pad"><section class="gsi-card gsi-done"><h2>Auto nello stock</h2><p>${esc(S.salvata.auto.titolo)} è nel tuo piazzale${S.salvata.auto.prezzo ? " a " + eur(S.salvata.auto.prezzo) : ""}.</p>
        <div class="gsi-row"><button class="gs-btn main" data-gi="esci-fatto">Vai allo stock</button><button class="gs-btn" data-gi="altra">Aggiungi un'altra auto</button></div></section></div>`;
      return;
    }
    const an = S.ins.analisi.stato;
    const dopo = an === "fatta" || an === "errore" || (an === "no" && S.manuale);
    $r.innerHTML = `<header class="gsi-top"><button class="gsi-back" data-gi="esci" aria-label="Torna allo stock">‹ Stock</button><h1>Aggiungi auto</h1>
        <button class="gsi-link" data-gi="ricomincia">Ricomincia</button></header>
      <div class="gsi-pad">
        ${an === "in_corso" ? vistaAttesa() : ""}
        ${dopo ? vistaAvvisi() : ""}
        ${vistaFoto()}
        ${dopo ? vistaTarga() + vistaScheda() + vistaKm() + `<div id="gsi-prezzo-box">${vistaPrezzo()}</div>` + `<div id="gsi-m-box">${vistaMigliora()}</div>` + vistaTesti() : ""}
        <p class="gsi-note gsi-mano">Preferisci scrivere tutto tu? <button class="gsi-link" data-gi="a-mano">Scheda a mano</button></p>
      </div>${dopo ? vistaSalva() : ""}`;
    if (dopo && !S.catalogo.marche) caricaMarche();
  }
  function aggiornaDock() { const d = document.querySelector(".gsi-dock"); if (d) d.outerHTML = vistaSalva(); }

  /* ---------- catalogo per la scelta a mano ---------- */
  async function caricaMarche() {
    try { S.catalogo.marche = (await D.api("/api/gestionale/inserimento/catalogo")).marche; const dl = document.getElementById("gsi-marche"); if (dl) dl.innerHTML = S.catalogo.marche.map(m => `<option value="${esc(m)}">`).join(""); } catch (e) {}
    caricaModelli();
  }
  async function caricaModelli() {
    const m = S.ins.campi.marca && S.ins.campi.marca.v;
    if (!m) return;
    try { S.catalogo.modelli = (await D.api("/api/gestionale/inserimento/catalogo?marca=" + encodeURIComponent(m))).modelli || []; const dl = document.getElementById("gsi-modelli"); if (dl) dl.innerHTML = S.catalogo.modelli.map(x => `<option value="${esc(x)}">`).join(""); } catch (e) {}
  }
  async function listaVersioni() {
    const c = S.ins.campi, box = document.getElementById("gsi-lista");
    if (!c.marca || !c.modello) { D.toast("Prima marca e modello"); return; }
    box.innerHTML = `<p class="gsi-note">Cerco le versioni…</p>`;
    const q = new URLSearchParams({marca: c.marca.v, modello: c.modello.v});
    if (c.carburante) q.set("carburante", c.carburante.v);
    if (c.anno) q.set("anno", c.anno.v);
    try {
      const r = await D.api("/api/gestionale/inserimento/catalogo?" + q);
      box.innerHTML = r.versioni && r.versioni.length
        ? `<ul class="gsi-vlist">${r.versioni.map(v => `<li><button type="button" data-gi="versione" data-v="${esc(v.versione)}">${esc(v.versione)}<small>${[NOMI[v.carburante] || v.carburante, v.kw ? v.kw + " kW" : null, v.n + " annunci"].filter(Boolean).join(" · ")}</small></button></li>`).join("")}</ul>`
        : `<p class="gsi-note">Nessuna versione nei nostri annunci: scrivila a mano.</p>`;
    } catch (e) { box.innerHTML = `<p class="gs-err">${esc(e.message)}</p>`; }
  }

  /* ---------- modifiche ---------- */
  async function modifica(body) {
    try {
      S.ins = await D.api(`/api/gestionale/inserimento/${S.ins.id}`, {method: "PUT", body});
      const y = window.scrollY; disegna(); window.scrollTo(0, y);
      if (S.km) chiediPrezzo();
    } catch (e) { D.toast(e.message); }
  }
  async function chiediPrezzo() {
    clearTimeout(S.prezzoT);
    if (!S.km) { S.ins.prezzo = null; disegnaPrezzo(); aggiornaDock(); return; }
    S.prezzoT = setTimeout(async () => {
      try {
        const r = await D.api(`/api/gestionale/inserimento/${S.ins.id}/prezzo`, {method: "POST", body: {km: S.km}});
        S.ins.prezzo = r.prezzo; S.prezzoScelto = null;
      } catch (e) { S.ins.prezzo = {stato: "errore", testo: e.message}; }
      disegnaPrezzo(); aggiornaDock();
    }, 500);
  }
  function testiDalForm() {
    const t = S.ins.testi;
    if (!t) return;
    const tit = document.getElementById("gsi-tit"), desc = document.getElementById("gsi-desc");
    if (tit && desc) t[S.lingua] = {titolo: tit.value, descrizione: desc.value};
  }

  const AZ = {
    esci() { esci(false); },
    "esci-fatto"() { esci(true); },
    async altra() { S.salvata = null; await apri(D); },
    async ricomincia() {
      if (!confirm("Ricomincio da capo? Le foto caricate si cancellano.")) return;
      try { S.ins = await D.api("/api/gestionale/inserimento", {method: "POST", body: {nuovo: true}}); S.locali = []; S.km = ""; S.manuale = false; S.dotazioni = null; S.note = ""; disegna(); } catch (e) { D.toast(e.message); }
    },
    "a-mano"() { esci(false); D.aMano(); },
    analizza() { if (S.ins.possibilita.ai) analizza(); else { S.manuale = true; disegna(); } },
    async "foto-via"(el) {
      try { S.ins = await D.api(`/api/gestionale/inserimento/foto/${el.dataset.f}`, {method: "DELETE"}); disegna(); } catch (e) { D.toast(e.message); }
    },
    "locale-via"(el) { S.locali = S.locali.filter(l => l.chiave !== el.dataset.k); disegnaFoto(); },
    versione(el) { modifica({versione: el.dataset.v}); },
    "versione-mano"() { const v = document.getElementById("gsi-ver-mano").value.trim(); if (v) modifica({versione: v}); },
    "lista-versioni"() { listaVersioni(); },
    async sfondo(el) { S.ins.opzioni.sfondo = el.dataset.v; disegnaMigliora(); try { await D.api(`/api/gestionale/inserimento/${S.ins.id}`, {method: "PUT", body: {opzioni: {sfondo: el.dataset.v}}}); } catch (e) { D.toast(e.message); } },
    async migliora() {
      try { const r = await D.api(`/api/gestionale/inserimento/${S.ins.id}/migliora`, {method: "POST", body: {sfondo: S.ins.opzioni.sfondo}});
        if (r.stima_costo_usd != null) D.toast(`Foto in lavorazione: costo stimato al massimo ${euro(r.stima_costo_usd)} $${r.fuori_tetto ? ` (${r.fuori_tetto} foto restano originali)` : ""}`);
        S.ins = await D.api(`/api/gestionale/inserimento/${S.ins.id}`); disegnaMigliora(); seguiFoto(); }
      catch (e) { D.toast(e.message); }
    },
    async stile() { await cambiaStile(document.getElementById("gsi-stile").value); },
    async "stile-altro"() { await cambiaStile(null); },
    async scegli(el) {
      try { const r = await D.api(`/api/gestionale/inserimento/foto/${el.dataset.f}`, {method: "PUT", body: {scelta: el.dataset.v}}); S.ins.foto = r.foto; disegnaMigliora(); } catch (e) { D.toast(e.message); }
    },
    lingua(el) { testiDalForm(); S.lingua = el.dataset.v; const y = window.scrollY; disegna(); window.scrollTo(0, y); },
    async testi(el) {
      el.disabled = true; el.textContent = "Scrivo…";
      S.dotazioni = document.getElementById("gsi-dot").value; S.note = document.getElementById("gsi-note").value;
      try {
        const r = await D.api(`/api/gestionale/inserimento/${S.ins.id}/testi`, {method: "POST", body: {dotazioni: S.dotazioni.split("\n").map(x => x.trim()).filter(Boolean), note: S.note}});
        S.ins.testi = r.testi; S.testiModificati = false; const y = window.scrollY; disegna(); window.scrollTo(0, y);
      } catch (e) { D.toast(e.message); el.disabled = false; el.textContent = "Scrivi i testi"; }
    },
    async salva(el) {
      if (!S.km) { D.toast("Scrivi i km: è l'unico dato che non possiamo sapere"); document.getElementById("gsi-kmin").focus(); return; }
      testiDalForm();
      el.disabled = true; el.textContent = "Salvo…";
      const dotEl = document.getElementById("gsi-dot"), noteEl = document.getElementById("gsi-note"), pEl = document.getElementById("gsi-prezzo");
      const prezzo = pEl && pEl.value.trim() ? pEl.value.trim() : (S.ins.prezzo && S.ins.prezzo.consigliato) || null;
      try {
        S.salvata = await D.api(`/api/gestionale/inserimento/${S.ins.id}/salva`, {method: "POST", body: {
          km: S.km, prezzo, dotazioni: (dotEl ? dotEl.value : "").split("\n").map(x => x.trim()).filter(Boolean),
          note: noteEl ? noteEl.value : "", testi: S.ins.testi, testi_modificati: S.testiModificati,
          copri_targa: document.getElementById("gsi-copri") ? document.getElementById("gsi-copri").checked : true}});
        disegna(); window.scrollTo(0, 0);
      } catch (e) { D.toast(e.message); el.disabled = false; el.textContent = "Salva nello stock"; }
    }
  };

  /* ---------- eventi ---------- */
  document.addEventListener("click", e => {
    if (!$r || $r.hidden) return;
    const el = e.target.closest("[data-gi]");
    if (el && AZ[el.dataset.gi]) { e.preventDefault(); AZ[el.dataset.gi](el); }
  });
  document.addEventListener("change", async e => {
    if (!$r || $r.hidden) return;
    const t = e.target;
    if (t.matches("[data-gi-file]") && t.files.length) { aggiungiFile(t.files); t.value = ""; return; }
    if (t.matches("[data-campo]")) {
      const k = t.dataset.campo;
      await modifica({campi: {[k]: t.value.trim()}});
      if (k === "marca") caricaModelli();
      return;
    }
    if (t.id === "gsi-copri") { S.ins.opzioni.copri_targa = t.checked; try { S.ins = await D.api(`/api/gestionale/inserimento/${S.ins.id}`, {method: "PUT", body: {opzioni: {copri_targa: t.checked}}}); disegnaMigliora(); } catch (err) { D.toast(err.message); } return; }
    if (t.id === "gsi-logo" && t.files[0]) {
      try { await D.api("/api/gestionale/logo", {method: "POST", body: {logo: await riduci(t.files[0])}}); D.toast("Logo salvato: lo usiamo sulle targhe"); S.ins = await D.api(`/api/gestionale/inserimento/${S.ins.id}`); disegnaMigliora(); }
      catch (err) { D.toast(err.message); }
    }
  });
  document.addEventListener("input", e => {
    if (!$r || $r.hidden) return;
    const t = e.target;
    if (t.id === "gsi-kmin") {
      const pulito = t.value.replace(/[^\d]/g, "");
      S.km = pulito;
      if (t.value !== (pulito ? num(Number(pulito)) : "")) { t.value = pulito ? num(Number(pulito)) : ""; }
      chiediPrezzo(); aggiornaDock();
    } else if (t.id === "gsi-prezzo") {
      const v = Number(t.value.replace(/[^\d]/g, "")) || null;
      S.prezzoScelto = v;
      const p = S.ins.prezzo, el = document.getElementById("gsi-fascia");
      if (p && p.stato === "ok" && el && v) {
        const fa = v <= p.fasce.veloce_fino ? "veloce" : v <= p.fasce.alto_oltre ? "in_linea" : "alto";
        el.className = "gsi-fascia " + fa;
        el.textContent = {veloce: "Vende in fretta", in_linea: "In linea col mercato", alto: "Alto: rischia di restare fermo"}[fa];
        document.querySelectorAll(".gsi-fasce li").forEach(li => li.classList.toggle("on", li.classList.contains(fa)));
      }
      aggiornaDock();
    } else if (t.id === "gsi-tit" || t.id === "gsi-desc") { S.testiModificati = true; testiDalForm(); }
    else if (t.id === "gsi-dot") S.dotazioni = t.value;
    else if (t.id === "gsi-note") S.note = t.value;
  });
  document.addEventListener("submit", e => {
    if (!$r || $r.hidden) return;
    if (e.target.dataset.giForm === "targa") { e.preventDefault(); modifica({targa: document.getElementById("gsi-targa").value.trim()}); }
  });
  document.addEventListener("pointerdown", e => { if (!$r || $r.hidden) return; const el = e.target.closest(".gsi-th[data-k]"); if (el) iniziaDrag(e, el); });
  document.addEventListener("pointermove", muoviDrag, {passive: false});
  document.addEventListener("pointerup", fineDrag);
  document.addEventListener("pointercancel", fineDrag);
  document.addEventListener("touchmove", e => { if (drag) e.preventDefault(); }, {passive: false});
  document.addEventListener("keydown", e => {   /* riordino da tastiera: frecce sulla foto selezionata */
    if (!$r || $r.hidden) return;
    const el = e.target.closest && e.target.closest(".gsi-th[data-k]");
    if (!el || !["ArrowLeft", "ArrowRight"].includes(e.key)) return;
    const tutte = [...document.querySelectorAll(".gsi-th[data-k]")], i = tutte.indexOf(el), j = i + (e.key === "ArrowLeft" ? -1 : 1);
    if (j < 0 || j >= tutte.length) return;
    e.preventDefault(); sposta(el.dataset.k, tutte[j].dataset.k);
    setTimeout(() => { const n = document.querySelector(`.gsi-th[data-k="${el.dataset.k}"]`); if (n) n.focus(); }, 0);
  });

  window.SkovoIns = {apri};
})();
