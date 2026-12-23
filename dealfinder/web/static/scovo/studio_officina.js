/* Skovo Studio, modulo officina (studio_officina.py): scheda "Consegne" con consegne promesse e a rischio, ricambi in
   arrivo / arrivati (anche in parte), preventivi in attesa, carico dei meccanici e primi orari liberi, scadenze dei
   clienti, movimenti di magazzino, azioni sulla scheda (consegna, preventivo, pianifica, annulla, nota di credito).
   Tutto quello che viene dal server passa da esc(); i link da sicuro()/linkHtml (mai "javascript:"). */
"use strict";
(function () {
  const St = window.Studio;
  if (!St) return;
  const {api, esc, eur2, toast, finestra, chiudi, linkHtml, rendiTab, S} = St;
  const L = x => Array.isArray(x) ? x : [];
  const B = "/api/studio/officina";
  const enc = x => encodeURIComponent(String(x ?? ""));
  const dec = n => n == null || n === "" || isNaN(n) ? "–" : String(Math.round(Number(n) * 10) / 10).replace(".", ",");
  const ora = iso => { const m = /T(\d{2}:\d{2})/.exec(String(iso || "")); return m ? m[1] : ""; };
  const gg = iso => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || "")); return m ? `${m[3]}/${m[2]}` : ""; };
  const RISCHIO = {alto: ["urg", "A rischio"], medio: ["attesa_ricambi", "Da tenere d'occhio"]};

  /* link pronti (WhatsApp / email) trovati in una risposta */
  function links(out) {
    const l = [];
    (function visita(x) { if (x && typeof x === "object") for (const [k, v] of Object.entries(x)) {
      if ((k === "whatsapp" || k === "email") && typeof v === "string" && v) l.push({tipo: k, url: v});
      else if (k === "scarica" && typeof v === "string" && v) l.push({tipo: "scarica", url: v});
      else visita(v); } })(out);
    return linkHtml(l);
  }
  function esitoHtml(out) {
    out = out || {};
    const righe = [];
    if (out.attenzione) righe.push(`<p class="st-tag urg">${esc(out.attenzione)}</p>`);
    if (out.motivo) righe.push(`<p>${esc(out.motivo)}</p>`);
    if (L(out.motivi).length) righe.push(`<ul>${L(out.motivi).map(m => `<li>${esc(m)}</li>`).join("")}</ul>`);
    if (L(out.consegne_a_rischio).length) righe.push(`<p><b>Consegne a rischio:</b></p><ul>${L(out.consegne_a_rischio).map(c =>
      `<li>Scheda ${esc(c.scheda)} (${esc(c.consegna)}): ${esc(L(c.motivi).join("; "))}</li>`).join("")}</ul>`);
    if (out.link) righe.push(`<p style="overflow-wrap:anywhere"><small>${esc(out.link)}</small></p>`);
    if (out.messaggio_cliente && out.messaggio_cliente.testo) righe.push(`<p style="white-space:pre-wrap">${esc(out.messaggio_cliente.testo)}</p>`);
    return righe.join("") + links(out);
  }

  /* ---------- la scheda "Consegne" ---------- */
  function rigaConsegna(c) {
    const r = RISCHIO[c.rischio];
    const tag = r ? `<span class="st-tag ${r[0]}">${esc(r[1])}</span>` : `<span class="st-tag ${esc(c.stato)}">${esc(c.stato_testo || c.stato)}</span>`;
    const mot = L(c.motivi).length ? `<br><small>${L(c.motivi).map(esc).join(" · ")}</small>` : "";
    return `<div class="st-riga"><div class="t"><b>${esc(ora(c.consegna_il))} · #${esc(c.numero)} ${esc(c.veicolo || "")}</b>
      <small>${esc([c.cliente, c.descrizione].filter(Boolean).join(" · "))}</small>
      <small>${esc(c.meccanico || "nessun meccanico")} · ${dec(c.ore_fatte)}/${dec(c.ore_stimate)} h${c.stima === "stima" ? " (stima)" : ""}</small>${mot}</div>
      <div class="n">${tag}<br><button class="st-btn pic leggero" data-of-scheda="${esc(c.id)}" data-of-num="${esc(c.numero)}">Azioni</button></div></div>`;
  }
  function rigaArrivo(x) {
    const quando = x.arrivo_previsto ? gg(x.arrivo_previsto) + (x.stimato ? " (stima)" : "") : "senza data";
    return `<div class="st-riga"><div class="t"><b>${esc(dec(x.quantita))} × ${esc(x.descrizione || x.codice || "ricambio")}</b>
      <small>${esc(["ordine " + x.ordine_id, x.fornitore, x.scheda ? "scheda " + x.scheda : "scorta"].filter(Boolean).join(" · "))}</small></div>
      <div class="n"><small>${esc(quando)}</small><br><button class="st-btn pic leggero" data-of-arrivo="${esc(x.ordine_id)}">Arrivato</button>
      <button class="st-btn pic leggero" data-of-data="${esc(x.ordine_id)}">Data</button></div></div>`;
  }
  async function tabConsegne() {
    const prendi = p => api(p).catch(e => ({errore: e.message}));
    const [c, r, p, k, s, m] = await Promise.all([prendi(B + "/consegne?giorni=14"), prendi(B + "/arrivi"), prendi(B + "/preventivi"),
      prendi(B + "/carico?giorni=6"), prendi(B + "/scadenze?limite=40") /* ondata4-velocita: ne mostra 40 */, prendi(B + "/movimenti?limite=30")]);
    const err = x => x && x.errore ? `<p class="st-vuoto">${esc(x.errore)}</p>` : "";
    const cal = L((c || {}).calendario), rit = L((c || {}).in_ritardo);
    let h = `<div class="st-card"><h2>Consegne</h2>${err(c)}
      <form class="st-form" id="st-of-scheda"><label class="st-campo">Scheda n.<input name="numero" type="number" min="1" required></label>
      <div class="st-campo"><button class="st-btn" type="submit">Azioni sulla scheda</button></div></form>`;
    if (rit.length) h += `<h3>In ritardo</h3>${rit.map(rigaConsegna).join("")}`;
    h += cal.length ? cal.map(g => `<h3>${esc(g.nome)}</h3>${L(g.consegne).map(rigaConsegna).join("")}`).join("")
      : (rit.length ? "" : '<p class="st-vuoto">Nessuna consegna promessa nei prossimi 14 giorni.</p>');
    h += "</div>";
    r && (h += `<div class="st-card"><h2>Ricambi</h2>${err(r)}`
      + [["in_ritardo", "In ritardo"], ["oggi", "Arrivano oggi"], ["domani", "Arrivano domani"], ["prossimi", "Più avanti"], ["senza_data", "Senza data"]]
        .map(([k2, t]) => L(r[k2]).length ? `<h3>${esc(t)}</h3>${L(r[k2]).map(rigaArrivo).join("")}` : "").join("")
      + (r.da_arrivare ? "" : '<p class="st-vuoto">Nessun ricambio in arrivo.</p>')
      + (r.da_ordinare ? `<p><small>${esc(r.da_ordinare)} ricambi delle schede ancora da ordinare.</small></p>` : "")
      + `<h3>Arrivati oggi</h3>${L((r.arrivati_oggi || {}).ricambi).length ? L(r.arrivati_oggi.ricambi).map(x =>
          `<div class="st-riga"><div class="t"><b>${esc(dec(x.quantita))} × ${esc(x.descrizione || "")}</b><small>${esc(x.scheda ? "scheda " + x.scheda : "a magazzino")}${x.chi ? " · " + esc(x.chi) : ""}</small></div></div>`).join("")
          + (L(r.arrivati_oggi.schede_sbloccate).length ? `<p class="st-tag verde">Si sbloccano le schede ${esc(r.arrivati_oggi.schede_sbloccate.join(", "))}</p>` : "")
        : '<p class="st-vuoto">Niente di arrivato oggi.</p>'}</div>`);
    const pv = L((p || {}).preventivi);
    h += `<div class="st-card"><h2>Preventivi</h2>${err(p)}${pv.length ? pv.map(x => `<div class="st-riga"><div class="t"><b>#${esc(x.scheda)} ${esc(x.veicolo || "")} · ${eur2(x.totale)}</b>
      <small>${esc(x.cliente || "")} · ${esc(x.stato === "approvato" ? "approvato" : x.stato === "scaduto" ? "scaduto" : `in attesa da ${dec(x.ore_attesa)} h${x.visto ? " (aperto)" : ""}`)}</small></div>
      <div class="n">${x.messaggio_cliente ? linkHtml([{tipo: "whatsapp", url: x.messaggio_cliente.whatsapp}]) : ""}</div></div>`).join("")
      : '<p class="st-vuoto">Nessun preventivo in attesa.</p>'}</div>`;
    const gi = L((k || {}).giorni);
    h += `<div class="st-card"><h2>Meccanici</h2>${err(k)}<div style="overflow-x:auto"><table class="st-tab"><tr><th></th>${gi.map(g => `<th>${esc(String(g.nome || "").replace(/^([a-zà-ù]{3})[a-zà-ù]+/i, "$1"))}</th>`).join("")}</tr>`
      + (gi[0] ? L(gi[0].meccanici).map((m, i) => `<tr><th>${esc(m.meccanico || "Officina")}</th>${gi.map(g => { const x = L(g.meccanici)[i] || {};
          return `<td>${g.aperto ? `${dec(x.libere)} h<br><small>libere</small>` : "<small>chiuso</small>"}</td>`; }).join("")}</tr>`).join("") : "")
      + `</table></div>${L((k || {}).arretrato).length ? `<h3>Da pianificare</h3>${L(k.arretrato).map(x => `<div class="st-riga"><div class="t"><b>#${esc(x.numero)} ${esc(x.descrizione)}</b>
          <small>${esc(x.meccanico || "nessun meccanico")} · ${dec(x.ore_da_pianificare)} h</small></div><div class="n"><button class="st-btn pic leggero" data-of-pianifica="${esc(x.id)}">Pianifica</button></div></div>`).join("")}` : ""}
      <form class="st-form" id="st-of-liberi"><label class="st-campo">Ore di lavoro<input name="ore" type="number" step="0.5" min="0.5" value="2" required></label>
      <label class="st-campo">Meccanico<input name="meccanico"></label><div class="st-campo"><button class="st-btn" type="submit">Primi orari liberi</button></div></form><div id="st-of-liberi-out"></div></div>`;
    const sc = L((s || {}).scadenze);
    h += `<div class="st-card"><h2>Scadenze dei clienti</h2>${err(s)}${sc.length ? sc.slice(0, 40).map(x => `<div class="st-riga"><div class="t"><b>${esc(x.tipo)} · ${esc(x.veicolo)}</b>
      <small>${esc(x.cliente || "")} · entro ${esc(gg(x.entro))}${x.stimata ? " (calcolata)" : ""}</small></div><div class="n">${links(x.messaggio_cliente)}</div></div>`).join("")
      : '<p class="st-vuoto">Nessun tagliando o revisione in scadenza nei prossimi 30 giorni.</p>'}</div>`;
    const mv = L((m || {}).movimenti);
    h += `<div class="st-card"><h2>Movimenti di magazzino</h2>${err(m)}${mv.length ? mv.map(x => `<div class="st-riga"><div class="t"><b>${esc(x.tipo_testo || x.tipo)} · ${esc(x.descrizione || x.codice || "")}</b>
      <small>${esc(gg(x.quando))} ${esc(ora(x.quando))}${x.chi ? " · " + esc(x.chi) : ""}${x.scheda ? " · scheda " + esc(x.scheda) : ""}${x.ordine_id ? " · ordine " + esc(x.ordine_id) : ""}</small></div>
      <div class="n">${Number(x.quantita) > 0 ? "+" : ""}${esc(dec(x.quantita))}<br><small>${esc(dec(x.dopo))} in magazzino</small></div></div>`).join("")
      : '<p class="st-vuoto">Nessun movimento negli ultimi 30 giorni.</p>'}</div>`;
    return h;
  }

  /* ---------- finestre ---------- */
  function finestraScheda(id, numero) {
    const base = id ? `${B}/lavori/${enc(id)}` : `${B}/scheda/${enc(numero)}`;
    const campo = (n, t, tipo = "text", extra = "") => `<label class="st-campo">${esc(t)}<input name="${esc(n)}" type="${esc(tipo)}" ${extra}></label>`;
    finestra(`Scheda ${numero || ""}`, `<form class="st-form" id="st-of-consegna" data-base="${esc(base)}" data-id="${esc(id || "")}">
        ${campo("quando", "Consegna promessa", "datetime-local")}${campo("ore_stimate", "Ore stimate", "number", 'step="0.25" min="0.25"')}${campo("meccanico", "Meccanico")}
        <div class="st-campo largo"><button class="st-btn" type="submit">Salva la consegna</button></div></form>
      <div class="st-azioni"><button class="st-btn leggero" data-of-az="preventivo" data-base="${esc(base)}" data-id="${esc(id || "")}">Preventivo con link</button>
        <button class="st-btn leggero" data-of-az="pianifica" data-base="${esc(base)}" data-id="${esc(id || "")}">Metti in agenda</button>
        <button class="st-btn leggero" data-of-az="annulla" data-base="${esc(base)}" data-id="${esc(id || "")}">Annulla la scheda</button>
        <button class="st-btn leggero" data-of-az="nota_credito" data-base="${esc(base)}" data-id="${esc(id || "")}">Nota di credito</button></div>
      <div id="st-of-out"></div>`);
  }
  const percorso = (base, id, az) => id ? `${base}/${az === "consegna" ? "consegna" : az}` : `${base}/${az}`;
  async function azioneScheda(t) {
    const az = t.dataset.ofAz, base = t.dataset.base, id = t.dataset.id, out = document.getElementById("st-of-out");
    const corpo = t.dataset.conferma ? {conferma: true} : {};
    const o = (await api(percorso(base, id, az), {body: corpo})) || {};
    if (o.da_confermare) {
      if (out) out.innerHTML = `<p>Confermi? ${esc(o.riassunto)}</p><button class="st-btn ok pic" data-of-az="${esc(az)}" data-base="${esc(base)}" data-id="${esc(id || "")}" data-conferma="1">Sì, fallo</button>`;
      return;
    }
    if (out) out.innerHTML = o.ok === false ? `<p>${esc(o.motivo || "Non fatto")}</p>` : esitoHtml(o) || "<p>Fatto.</p>";
    if (o.ok !== false) { toast(az === "annulla" ? "Scheda annullata" : az === "nota_credito" ? `Nota di credito ${o.numero || ""} pronta` : "Fatto"); S.dati = {}; }
  }
  async function finestraArrivo(oid) {
    const r = (await api(B + "/arrivi")) || {};
    const righe = ["in_ritardo", "oggi", "domani", "prossimi", "senza_data"].flatMap(k => L(r[k])).filter(x => String(x.ordine_id) === String(oid));
    finestra(`Arrivo dell'ordine ${oid}`, `<form class="st-form" id="st-of-arrivo" data-ordine="${esc(oid)}">${righe.map(x =>
      `<label class="st-campo">${esc(x.descrizione || x.codice || "ricambio")} (mancano ${esc(dec(x.quantita))})<input name="r${esc(x.riga)}" type="number" step="any" min="0" max="${esc(x.quantita)}" value="${esc(x.quantita)}"></label>`).join("")}
      <label class="st-campo">Chi lo riceve<input name="chi"></label><div class="st-campo largo"><button class="st-btn" type="submit">Registra l'arrivo</button></div></form><div id="st-of-out"></div>`);
  }
  function finestraData(oid) {
    finestra(`Quando arriva l'ordine ${oid}?`, `<form class="st-form" id="st-of-data" data-ordine="${esc(oid)}"><label class="st-campo">Data prevista<input name="data" type="date" required></label>
      <div class="st-campo largo"><button class="st-btn" type="submit">Salva</button></div></form><div id="st-of-out"></div>`);
  }
  const dati = f => { const o = {}; new FormData(f).forEach((v, k) => { if (String(v).trim() !== "") o[k] = String(v).trim(); }); return o; };

  document.addEventListener("click", async e => {
    const t = e.target.closest("[data-of-scheda], [data-of-az], [data-of-arrivo], [data-of-data], [data-of-pianifica]");
    if (!t) return;
    e.stopPropagation();
    if (t.disabled) return;
    t.disabled = true;
    try {
      if (t.dataset.ofScheda) return finestraScheda(t.dataset.ofScheda, t.dataset.ofNum);
      if (t.dataset.ofAz) return await azioneScheda(t);
      if (t.dataset.ofArrivo) return await finestraArrivo(t.dataset.ofArrivo);
      if (t.dataset.ofData) return finestraData(t.dataset.ofData);
      if (t.dataset.ofPianifica) { const o = (await api(`${B}/lavori/${enc(t.dataset.ofPianifica)}/pianifica`, {body: {}})) || {};
        toast(o.ok ? `In agenda: ${L(o.blocchi).map(b => b.quando).join(", ")}` : (o.motivo || "Non pianificata")); S.dati = {}; return rendiTab(); }
    } catch (err) { toast(err.message); }
    finally { t.disabled = false; }
  }, true);

  document.addEventListener("submit", async e => {
    const f = e.target;
    if (!f.id || !f.id.startsWith("st-of-")) return;
    e.preventDefault();
    if (f.dataset.invio) return;
    f.dataset.invio = "1";
    const out = document.getElementById("st-of-out");
    try {
      const a = dati(f);
      if (f.id === "st-of-scheda") return finestraScheda("", a.numero);
      if (f.id === "st-of-consegna") {
        if (a.quando) a.quando = a.quando.replace("T", " ");
        const base = f.dataset.base, id = f.dataset.id;
        const o = (await api(id ? `${base}/consegna` : `${base}/consegna`, {body: a})) || {};
        if (out) out.innerHTML = (o.quando ? `<p>Consegna: <b>${esc(o.quando)}</b>${o.spostata_da ? ` (prima: ${esc(o.spostata_da)})` : ""}</p>` : "<p>Salvato.</p>") + esitoHtml(o);
        S.dati = {}; return;
      }
      if (f.id === "st-of-liberi") {
        const q = new URLSearchParams(a).toString();
        const o = (await api(`${B}/orari_liberi?${q}`)) || {};
        const box = document.getElementById("st-of-liberi-out");
        if (box) box.innerHTML = (o.attenzione ? `<p class="st-tag urg">${esc(o.attenzione)}</p>` : "") + L(o.orari).map(x =>
          `<div class="st-riga"><div class="t"><b>${esc(x.quando)}</b><small>${esc(x.meccanico || "officina")} · fino alle ${esc(x.fino_alle)}</small></div></div>`).join("");
        return;
      }
      if (f.id === "st-of-arrivo") {
        const righe = Object.entries(a).filter(([k]) => /^r\d+$/.test(k)).map(([k, v]) => ({riga: Number(k.slice(1)), quantita: Number(v)})).filter(x => x.quantita > 0);
        if (!righe.length) return toast("Scrivi quanti pezzi sono arrivati");
        const o = (await api(`${B}/ordini/${enc(f.dataset.ordine)}/arrivo`, {body: {righe, chi: a.chi}})) || {};
        toast(o.completo ? "Ordine arrivato tutto" : `Arrivo registrato: mancano ancora ${L(o.mancano).length} righe`);
        if (L(o.schede_sbloccate).length) toast(`Si sbloccano le schede ${o.schede_sbloccate.join(", ")}`);
        chiudi(); S.dati = {}; return rendiTab();
      }
      if (f.id === "st-of-data") {
        const o = (await api(`${B}/arrivi/data`, {body: {ordine_id: Number(f.dataset.ordine), data: a.data}})) || {};
        if (out) out.innerHTML = `<p>Arrivo previsto: <b>${esc(o.quando || "")}</b></p>` + esitoHtml(o);
        S.dati = {}; return;
      }
    } catch (err) { if (out) out.innerHTML = `<p>${esc(err.message)}</p>`; toast(err.message); }
    finally { delete f.dataset.invio; }
  }, true);

  St.registraTab("consegne", "Consegne", tabConsegne);
  if (S && S.tab === "consegne") rendiTab();
})();
