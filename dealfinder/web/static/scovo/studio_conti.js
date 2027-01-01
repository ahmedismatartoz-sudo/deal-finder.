/* Skovo Studio, modulo "conti" (studio_conti.py): la scheda "Conti" diventa il "come vado?" del salone.
   In alto utile o perdita del periodo (numero grande, verde o rosso, con il segno), poi dove vanno i soldi (barre),
   salone e officina separati, banca (estratto conto da file o collegamento in sola lettura), liquidità a 30/60/90
   giorni, movimenti da sistemare (categoria con un tocco, "sembra la fattura 45 di Rossi": Sì / No), margine per auto,
   IVA indicativa. Registra anche Studio.schermo: grafici e tabelle che Jarvis mette nella chat.
   Tutti i dati del server passano da esc(); nessun link esterno tranne quello della banca dato dal server (https). */
"use strict";
(function () {
  const St = window.Studio;
  if (!St) return;
  const {api, esc, toast, finestra, chiudi, mem} = St;
  const L = x => Array.isArray(x) ? x : [];
  const N = v => { const x = Number(v); return isFinite(x) ? x : 0; };
  const mig = n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ".");          /* 4.653 anche dove il telefono non mette il punto */
  const e0 = v => (v == null || v === "" || !isFinite(Number(v))) ? "–" : mig(Math.round(Math.abs(Number(v)))) + " €";
  const meno = v => (Math.round(Number(v) || 0) ? "−" : "") + e0(v);      /* mai «−0 €» */
  const conSegno = v => (v == null || !isFinite(Number(v))) ? "–" : (Number(v) < 0 ? "−" : Number(v) > 0 ? "+" : "") + e0(v);
  const e2 = v => { if (v == null || !isFinite(Number(v))) return "–"; const [i, d] = Math.abs(Number(v)).toFixed(2).split(".");
    return (Number(v) < 0 ? "−" : "") + mig(i) + "," + d + " €"; };
  const rispetto = p => { p = String(p || "prima"); for (const [a, b] of [["il ", "al "], ["la ", "alla "]]) if (p.startsWith(a)) return "rispetto " + b + p.slice(a.length); return "rispetto a " + p; };
  const giorno = s => { const t = String(s ?? ""); return /^\d{4}-\d{2}-\d{2}/.test(t) ? `${t.slice(8, 10)}/${t.slice(5, 7)}` : ""; };
  const giornoA = s => { const t = String(s ?? ""); return /^\d{4}-\d{2}-\d{2}/.test(t) ? `${t.slice(8, 10)}/${t.slice(5, 7)}/${t.slice(0, 4)}` : ""; };
  const segno = v => N(v) < 0 ? "neg" : "pos";
  const PERIODI = [["mese", "Questo mese"], ["mese_scorso", "Mese scorso"], ["trimestre", "Trimestre"], ["anno", "Anno"]];
  const FILTRI = [["da_sistemare", "Da sistemare"], ["tutti", "Tutti"], ["entrate", "Entrate"], ["uscite", "Uscite"]];
  const ACCETTA = ".csv,.txt,.xlsx,.xml,.ofx,.qif,.cbi,.rh,.sta,text/csv,application/xml,text/xml,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
  let ultimo = null;

  /* ---------- pezzi di disegno ---------- */
  function barre(voci) {
    voci = L(voci).filter(v => v && isFinite(Number(v.valore)) && Number(v.valore) !== 0);
    if (!voci.length) return "";
    const max = Math.max(...voci.map(v => Math.abs(N(v.valore)))) || 1;
    return `<div class="co-barre" role="list">${voci.map(v => `<div class="co-barra ${segno(v.valore)}" role="listitem">
        <span class="et">${esc(v.etichetta)}</span><b>${conSegno(v.valore)}</b>
        <span class="tr"><i style="width:${Math.max(2, Math.round(Math.abs(N(v.valore)) / max * 100))}%"></i></span></div>`).join("")}</div>`;
  }
  function kpi(voci) {
    voci = L(voci).filter(Boolean);
    return voci.length ? `<div class="co-kpi">${voci.map(k => `<div><small>${esc(k.etichetta)}</small><b class="${k.neutro ? "" : segno(k.valore)}">${k.neutro ? e0(k.valore) : conSegno(k.valore)}</b></div>`).join("")}</div>` : "";
  }
  function tabella(t) {
    if (!t || !L(t.righe).length) return "";
    const col = L(t.colonne);
    return `<table class="st-tab co-tab"><tr>${col.map((c, i) => `<th class="${i === col.length - 1 ? "n" : ""}">${esc(c)}</th>`).join("")}</tr>
      ${L(t.righe).map(r => `<tr>${L(r).map((c, i) => i === L(r).length - 1 && typeof c === "number"
        ? `<td class="n ${segno(c)}">${conSegno(c)}</td>` : `<td class="${typeof c === "number" ? "n" : ""}">${typeof c === "number" ? e0(c) : esc(c)}</td>`).join("")}</tr>`).join("")}</table>`;
  }
  function tastoCarica(testo) {
    return `<label class="st-btn co-carica">📄 ${esc(testo || "Carica estratto conto")}<input type="file" class="co-file" accept="${ACCETTA}" hidden></label>`;
  }

  /* ---------- nella chat: quello che Jarvis mostra dopo uno strumento ---------- */
  St.schermo = function (s) {
    if (!s || typeof s !== "object") return "";
    const az = L(s.azioni);
    return `<div class="co-schermo"><b class="co-tit">${esc(s.titolo || "")}</b>
      ${s.grande != null && isFinite(Number(s.grande)) ? `<div class="co-grande ${segno(s.grande)}">${conSegno(s.grande)}</div>` : ""}
      ${s.sotto ? `<small class="co-sotto">${esc(s.sotto)}</small>` : ""}${kpi(s.kpi)}${barre(s.barre)}${tabella(s.tabella)}
      ${az.includes("carica") ? tastoCarica() : ""}${az.includes("collega") ? `<button class="st-btn leggero" data-co="collega">🏦 Collega la banca</button>` : ""}
      ${s.nota ? `<small class="co-nota">${esc(s.nota)}</small>` : ""}
      ${s.apri === "conti" || s.apri === "fatture" ? `<button class="st-btn pic leggero" data-tab="${s.apri}">Apri ${s.apri === "conti" ? "Conti" : "Fatture"}</button>` : ""}</div>`;
  };

  /* ---------- la scheda Conti ---------- */
  function avvisi(av) {
    av = L(av);
    if (!av.length) return "";
    return `<div class="co-avvisi">${av.map(a => `<${a.apri ? `button data-tab="${esc(a.apri)}"` : "div"} class="co-avviso ${a.grave ? "grave" : ""}">
      ${a.grave ? "⚠︎ " : "• "}${esc(a.testo)}</${a.apri ? "button" : "div"}>`).join("")}</div>`;
  }
  function riga(et, v, forte, classe) {
    return `<div class="co-riga ${forte ? "forte" : ""}"><span>${esc(et)}</span><b class="${classe || ""}">${v}</b></div>`;
  }
  function parteSaloneOfficina(c) {
    const s = c.salone || {}, o = c.officina || {}, sp = c.spese || {};
    return `<div class="st-card"><h2>Salone e officina</h2><div class="co-due">
      <div><h3>🚗 Salone</h3>${riga("Auto vendute", esc(s.auto_vendute ?? 0))}${riga("Incassato", e0(s.ricavi))}
        ${riga("Costo delle auto (acquisto + lavori)", meno(s.costo_auto))}${s.iva_margine ? riga("IVA delle auto", meno(s.iva_margine)) : ""}
        ${riga("Margine", conSegno(s.margine), true, segno(s.margine))}
        ${s.senza_acquisto ? `<small class="co-nota">${esc(s.senza_acquisto)} auto senza prezzo d'acquisto: scrivilo nel gestionale.</small>` : ""}</div>
      <div><h3>🔧 Officina</h3>${riga("Lavori chiusi", esc(o.lavori ?? 0))}${riga("Fatturato (IVA esclusa)", e0(o.ricavi))}
        ${riga("Ricambi usati", meno(o.ricambi))}${riga("Margine", conSegno(o.margine), true, segno(o.margine))}</div></div>
      ${riga("Spese generali", meno(sp.totale))}
      ${riga("Utile prima delle tasse", conSegno(c.utile), true, segno(c.utile))}
      ${sp.fisco_totale ? riga("Tasse e F24 pagati", meno(sp.fisco_totale)) + riga("Dopo tasse e F24", conSegno(c.utile_dopo_fisco), true, segno(c.utile_dopo_fisco)) : ""}
      </div>`;
  }
  function parteBanca(c) {
    const b = c.banca || {}, col = c.collegamento || {}, liq = c.liquidita || {};
    const conti = L(b.conti);
    const prev = L(liq.previsioni);
    const max = Math.max(1, Math.abs(N(liq.oggi)), ...prev.map(p => Math.abs(N(p.saldo))));
    const colonna = (et, v) => `<div class="co-col ${segno(v)}"><span class="v">${conSegno(v)}</span><span class="b"><i style="height:${Math.max(4, Math.round(Math.abs(N(v)) / max * 100))}%"></i></span><small>${esc(et)}</small></div>`;
    return `<div class="st-card"><h2>Banca</h2>
      ${conti.length ? conti.map(x => `<div class="st-riga"><div class="t"><b>${esc(x.nome)} ${esc(x.iban || "")}</b>
          <small>${x.aggiornato_al ? "aggiornato al " + esc(giornoA(x.aggiornato_al)) : ""}${x.origine === "provider" ? " · collegato alla banca" : " · da file"}${x.esito && x.origine === "provider" ? " · " + esc(x.esito) : ""}</small></div>
          <div class="n ${x.noto ? segno(x.saldo) : ""}">${x.noto ? e2(x.saldo) : '<small class="co-nota">saldo da scrivere</small>'}</div></div>`).join("")
        : `<p class="co-vuoto">Carica l'estratto conto: lo trovi nell'home banking, in <b>Movimenti → Esporta</b> (Excel o CSV) o come file CBI.</p>`}
      <div class="st-azioni">${tastoCarica()}
        ${col.attivo ? `<button class="st-btn leggero" data-co="collega">🏦 ${conti.some(x => x.origine === "provider") ? "Collega un altro conto" : "Collega la banca"}</button>
          ${conti.some(x => x.origine === "provider") ? `<button class="st-btn leggero" data-co="aggiorna">↻ Aggiorna</button>
            <button class="st-btn leggero" data-co="scollega">Scollega la banca</button>` : ""}` : ""}</div>
      ${!col.attivo && col.cosa_serve ? `<details class="co-det"><summary>Collegamento automatico alla banca</summary><p>${esc(col.cosa_serve)}</p>
        <p>Solo lettura: Studio non può muovere soldi e non vede mai la password della banca. Il consenso dura fino a ${esc(col.consenso_giorni || 180)} giorni.</p></details>` : ""}
      ${conti.length && !b.noto ? `<form class="st-form co-saldo" id="co-saldo"><label class="st-campo">Quanto hai in banca oggi? €<input name="saldo" type="number" inputmode="decimal" step="any" required></label>
        <div class="st-campo"><span>&nbsp;</span><button class="st-btn leggero" type="submit">Salva</button></div></form>
        <small class="co-nota">Il file della banca non aveva il saldo: scrivilo una volta e da lì lo tengo aggiornato con i movimenti.</small>` : ""}
      ${b.noto ? `<h3>Quanto avrai in banca</h3><div class="co-liq">${colonna("oggi", liq.oggi)}${prev.map(p => colonna(`tra ${p.giorni} gg`, p.saldo)).join("")}</div>
        <small class="co-nota">${esc(liq.nota || "")}${liq.spese_fisse_mese ? ` Spese fisse circa ${e0(liq.spese_fisse_mese)} al mese.` : ""}</small>` : ""}</div>`;
  }
  function rigaMov(m, categorie) {
    const opz = Object.entries(categorie || {}).map(([k, v]) => `<option value="${esc(k)}" ${k === m.categoria ? "selected" : ""}>${esc(v)}</option>`).join("");
    return `<div class="co-mov ${m.insolita ? "insolita" : ""}"><div class="t"><small>${esc(giorno(m.data))}${m.insolita ? ' · <span class="st-tag urg">insolita</span>' : ""}</small>
        <b>${esc(m.controparte || m.descrizione || "Movimento")}</b>${m.controparte && m.descrizione ? `<small>${esc(m.descrizione)}</small>` : ""}
        ${m.collegato ? `<small class="co-ok">✓ ${esc(m.collegato)}</small>` : ""}
        ${m.proposta ? `<div class="co-prop"><span>${esc(m.proposta)}?</span><button class="st-btn pic ok" data-co-si="${esc(m.id)}">Sì</button><button class="st-btn pic leggero" data-co-no="${esc(m.id)}">No</button></div>` : ""}</div>
      <div class="n"><b class="${segno(m.importo)}">${conSegno(m.importo)}</b>
        <select class="co-cat ${m.categoria === "altro" ? "da" : ""}" data-co-cat="${esc(m.id)}" aria-label="Categoria">${opz}</select></div></div>`;
  }
  async function parteMovimenti(c) {
    const f = mem.get("conti.filtro") || (c.da_sistemare || c.proposte ? "da_sistemare" : "tutti");
    const d = (await api(`/api/studio/conti/movimenti?filtro=${encodeURIComponent(f)}&limite=60`)) || {};
    const mm = L(d.movimenti);
    return `<div class="st-card" id="co-movimenti"><h2>Movimenti</h2>
      <div class="st-azioni">${FILTRI.map(([k, l]) => `<button class="st-chip" data-co-filtro="${k}" aria-pressed="${k === f}">${l}${k === "da_sistemare" && (c.da_sistemare || c.proposte) ? ` (${esc((c.da_sistemare || 0) + (c.proposte || 0))})` : ""}</button>`).join("")}</div>
      ${mm.length ? mm.map(m => rigaMov(m, c.categorie)).join("") : `<p class="co-vuoto">${f === "da_sistemare" ? "Tutto a posto: nessun movimento da sistemare." : "Nessun movimento."}</p>`}
      ${mm.length ? `<small class="co-nota">Cambia la categoria con un tocco: la imparo per i movimenti uguali.</small>` : ""}</div>`;
  }
  function parteAuto(c) {
    const auto = L(c.auto);
    if (!auto.length) return "";
    return `<div class="st-card"><h2>Margine per auto venduta</h2><table class="st-tab co-tab"><tr><th>Auto</th><th class="n">Venduta</th><th class="n">Margine</th></tr>
      ${auto.map(a => `<tr><td>${esc(a.auto)} <small>${esc([a.targa, a.giorni_in_stock != null ? a.giorni_in_stock + " giorni in stock" : ""].filter(Boolean).join(" · "))}</small>
        ${a.margine == null ? `<br><small class="st-tag urg">manca il prezzo d'acquisto</small>` : a.iva_margine ? `<br><small>${a.regime === "ordinaria" ? "IVA" : "IVA sul margine"} ${e0(a.iva_margine)}</small>` : ""}</td>
        <td class="n">${e0(a.incasso)}</td><td class="n ${segno(a.margine_netto)}">${a.margine == null ? "–" : conSegno(a.margine_netto)}</td></tr>`).join("")}</table></div>`;
  }
  function parteIva(c) {
    const i = c.iva || {};
    return `<div class="st-card"><h2>IVA indicativa ${esc(c.periodo || "")}</h2>
      ${riga("IVA sulle fatture emesse", e0(i.vendite))}${i.sul_margine ? riga("IVA sul margine delle auto", e0(i.sul_margine)) : ""}
      ${riga("IVA sulle fatture ricevute", meno(i.acquisti))}
      ${riga(N(i.da_versare) >= 0 ? "Da versare (circa)" : "A credito (circa)", e0(i.da_versare), true)}
      ${i.auto_senza_calcolo ? `<small class="co-nota">${esc(i.auto_senza_calcolo)} auto senza fattura nel gestionale: la loro IVA non è contata.</small>` : ""}
      <p class="co-nota forte">${esc(c.nota || "Numeri indicativi: per tasse e dichiarazione chiedi al commercialista.")}</p></div>`;
  }
  async function parteAltri() {
    const per = mem.get("studio.periodo") || "mese";
    const base = ["oggi", "settimana", "mese", "mese_scorso", "anno"].includes(per) ? per : "mese";
    let c = {};
    try { c = (await api("/api/studio/conti?periodo=" + encodeURIComponent(base))) || {}; } catch (e) { return ""; }
    return `<details class="st-card co-det"><summary>Altri numeri (ore, lavori aperti, stock)</summary><div class="st-num">
      <div><b>${esc(c.ore_lavorate ?? 0)} h</b><small>ore lavorate</small></div><div><b>${esc(c.lavori_aperti ?? 0)}</b><small>lavori aperti · ${e0(c.valore_lavori_aperti)}</small></div>
      <div><b>${esc(c.stock_in_vendita ?? 0)}</b><small>auto in stock · ${e0(c.valore_stock)}</small></div></div></details>`;
  }
  async function tabConti() {
    const per = mem.get("studio.periodo") || "mese";
    const p = PERIODI.some(([k]) => k === per) ? per : "mese";
    const c = (await api("/api/studio/conti/riepilogo?periodo=" + encodeURIComponent(p))) || {};
    ultimo = c;
    const sp = c.spese || {};
    const voci = [{etichetta: "Margine auto", valore: (c.salone || {}).margine}, {etichetta: "Margine officina", valore: (c.officina || {}).margine},
                  ...Object.entries(sp.per_categoria || {}).map(([k, v]) => ({etichetta: (c.categorie || {})[k] || k, valore: -N(v)}))];
    const [mov, altri] = await Promise.all([parteMovimenti(c), parteAltri()]);
    const diff = N(c.differenza);
    /* ondata4-comodita-finale: il titolo «Conti» in cima, come in tutte le altre sezioni */
    return `<div class="st-card co-testa"><h2>Conti</h2><div class="st-azioni co-periodi">${PERIODI.map(([k, l]) => `<button class="st-chip" data-periodo="${k}" aria-pressed="${k === p}">${l}</button>`).join("")}</div>
        <small class="co-sotto">${N(c.utile) >= 0 ? "Sei in utile" : "Sei in perdita"} ${esc(c.periodo || "")}</small>
        <div class="co-grande ${segno(c.utile)}">${conSegno(c.utile)}</div>
        ${Math.abs(diff) >= 1 ? `<small class="co-sotto">${diff > 0 ? "▲" : "▼"} ${conSegno(diff)} ${esc(rispetto(c.prima))}</small>` : ""}
        ${avvisi(c.avvisi)}
        ${kpi([(c.banca || {}).noto ? {etichetta: "In banca", valore: (c.banca || {}).totale} : null,
               {etichetta: N((c.iva || {}).da_versare) >= 0 ? "IVA da versare" : "IVA a credito", valore: (c.iva || {}).da_versare, neutro: true},
               (c.banca || {}).noto ? {etichetta: "Tra 30 giorni", valore: (L((c.liquidita || {}).previsioni)[0] || {}).saldo} : null])}
        ${!c.movimenti_periodo ? `<p class="co-vuoto">Mancano le spese della banca: carica l'estratto conto per vedere l'utile vero.</p>` : ""}</div>
      <div class="st-card"><h2>Dove vanno i soldi</h2>${barre(voci) || '<p class="co-vuoto">Ancora niente in questo periodo.</p>'}</div>
      ${parteSaloneOfficina(c)}${parteBanca(c)}${mov}${parteAuto(c)}${parteIva(c)}${altri}`;
  }

  /* ---------- azioni ---------- */
  async function carica(file) {
    if (!file) return;
    if (file.size > 15 * 1024 * 1024) return toast("File troppo grande (massimo 15 MB)");
    toast("Leggo l'estratto conto…");
    try {
      const o = (await api("/api/studio/conti/estratto?nome=" + encodeURIComponent(file.name || ""), {method: "POST", raw: file})) || {};
      finestra("Estratto conto caricato", `<p>${esc(o.frase || "Fatto.")}</p>
        ${o.da_sistemare || o.proposte ? `<p class="co-nota">Nella sezione Conti, sotto «Da sistemare», confermi i collegamenti e scegli le categorie con un tocco.</p>` : ""}`,
        `<button class="st-btn" data-chiudi>Va bene</button>`);
      mem.set("conti.filtro", (o.da_sistemare || o.proposte) ? "da_sistemare" : "tutti");
      St.S.tab = "conti"; mem.set("studio.tab", "conti");
      St.rendiTab();
    } catch (e) { toast(e.message); }
  }
  async function collega() {
    let lista = [];
    try { lista = L(((await api("/api/studio/conti/banca/banche")) || {}).banche); } catch (e) { return toast(e.message); }
    finestra("Collega la banca", `<p>Scegli la tua banca: ti porto sul suo sito, entri come sempre e dai il consenso in <b>sola lettura</b>.
        Studio non vede la password e non può fare pagamenti.</p>
      <label class="st-campo largo">Banca<input id="co-cerca-banca" list="co-banche" autocomplete="off" placeholder="Intesa, UniCredit, BPER…"></label>
      <datalist id="co-banche">${lista.map(b => `<option value="${esc(b.nome)}">`).join("")}</datalist>`,
      `<button class="st-btn leggero" data-chiudi>Annulla</button><button class="st-btn" data-co="vai-banca">Continua</button>`);
  }
  document.addEventListener("submit", async e => {
    if (!e.target || e.target.id !== "co-saldo") return;
    e.preventDefault();
    const v = String(new FormData(e.target).get("saldo") || "").trim();          /* com'è scritto: "12.400" lo legge il server (Number lo faceva 12,40 €) */
    try { await api("/api/studio/conti/saldo", {body: {saldo: v}}); toast("Saldo salvato"); St.rendiTab(); } catch (err) { toast(err.message); }
  });
  document.addEventListener("change", async e => {
    const t = e.target;
    if (!t) return;
    if (t.classList && t.classList.contains("co-file") && t.files && t.files[0]) { const f = t.files[0]; t.value = ""; return carica(f); }
    if (t.dataset && t.dataset.coCat) {
      t.disabled = true;
      try {
        const o = (await api(`/api/studio/conti/movimenti/${encodeURIComponent(t.dataset.coCat)}/categoria`, {body: {categoria: t.value}})) || {};
        toast(o.anche_altri ? `Fatto, e cambiati anche ${o.anche_altri} movimenti uguali` : "Fatto: lo ricorderò");
        St.rendiTab();
      } catch (err) { toast(err.message); t.disabled = false; }
    }
  });
  document.addEventListener("click", async e => {
    const t = e.target.closest("[data-co], [data-co-si], [data-co-no], [data-co-filtro]");
    if (!t) return;
    const ds = t.dataset;
    try {
      if (ds.coFiltro) { mem.set("conti.filtro", ds.coFiltro); return St.rendiTab(); }
      if (ds.coSi || ds.coNo) {
        t.disabled = true;
        const o = (await api(`/api/studio/conti/movimenti/${encodeURIComponent(ds.coSi || ds.coNo)}/collega`, {body: {si: !!ds.coSi}})) || {};
        toast(ds.coSi ? (o.frase || "Collegato") : "Va bene, non lo collego");
        return St.rendiTab();
      }
      if (ds.co === "collega") return collega();
      if (ds.co === "scollega") {                     /* semplice 13/12: chiude il consenso anche presso la banca */
        if (!confirm("Scollego la banca? I movimenti già letti restano.")) return;
        const o = (await api("/api/studio/conti/banca/scollega", {method: "POST", body: {}})) || {};
        toast(o.frase || "Banca scollegata"); return St.rendiTab();
      }
      if (ds.co === "aggiorna") { t.disabled = true; const o = (await api("/api/studio/conti/banca/aggiorna", {method: "POST", body: {}})) || {};
        toast(o.nuovi ? `${o.nuovi} movimenti nuovi` : "Nessun movimento nuovo"); return St.rendiTab(); }
      if (ds.co === "vai-banca") {
        const nome = ((document.getElementById("co-cerca-banca") || {}).value || "").trim();
        if (!nome) return toast("Scrivi o scegli la banca");
        const o = (await api("/api/studio/conti/banca/collega", {body: {banca: nome}})) || {};
        if (/^https:\/\//.test(String(o.url || ""))) { location.href = o.url; } else toast("La banca non ha dato il link");
      }
    } catch (err) { toast(err.message); t.disabled = false; }
  });
  /* ritorno dal sito della banca */
  const qui = new URLSearchParams(location.search);
  if (qui.get("conti")) {
    const esito = qui.get("conti");
    mem.set("studio.tab", "conti");
    setTimeout(() => toast(esito === "collegato" ? "Banca collegata: leggo i movimenti" : esito === "annullato" ? "Collegamento annullato" : "Collegamento non riuscito: riprova"), 600);
    history.replaceState(null, "", location.pathname);
  }

  const stile = document.createElement("style");
  stile.textContent = `
.co-grande{font:800 40px/1.1 var(--disp);letter-spacing:-.02em;margin:4px 0}
.co-grande.pos,.co-kpi b.pos,.co-barra.pos b,td.pos,.n.pos,b.pos{color:var(--good)}
.co-grande.neg,.co-kpi b.neg,.co-barra.neg b,td.neg,.n.neg,b.neg{color:var(--bad)}
.co-sotto{display:block;color:var(--muted);font:var(--t-sub)}
.co-testa .co-periodi{margin-bottom:10px}
.co-kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:8px;margin-top:12px}
.co-kpi div{background:var(--soft);border-radius:14px;padding:10px 12px;min-width:0}
.co-kpi small{display:block;color:var(--muted);font:var(--t-foot)}
.co-kpi b{display:block;font:700 19px/24px var(--disp);white-space:nowrap}
.co-avvisi{display:flex;flex-direction:column;gap:6px;margin-top:10px}
.co-avviso{border:0;text-align:left;font:600 14px/19px var(--body);padding:9px 12px;border-radius:12px;background:var(--fill);color:var(--ink);overflow-wrap:anywhere}
.co-avviso.grave{background:var(--bad-soft);color:var(--bad)}
button.co-avviso{cursor:pointer}
.co-barre{display:flex;flex-direction:column;gap:8px}
.co-barra{display:grid;grid-template-columns:1fr auto;align-items:center;gap:2px 8px;font:var(--t-sub)}
.co-barra .et{overflow-wrap:anywhere}
.co-barra .tr{grid-column:1/-1;height:12px;background:var(--fill);border-radius:6px;overflow:hidden}
@media (min-width:700px){.co-barra{grid-template-columns:minmax(120px,30%) 1fr 96px}.co-barra .tr{grid-column:2;grid-row:1}.co-barra b{grid-column:3}}
.co-barra .tr i{display:block;height:100%;border-radius:7px}
.co-barra.pos .tr i{background:var(--good)}
.co-barra.neg .tr i{background:var(--bad)}
.co-barra b{font:700 14px/18px var(--body);white-space:nowrap;text-align:right}
.co-due{display:grid;grid-template-columns:1fr;gap:4px 24px}
@media (min-width:700px){.co-due{grid-template-columns:1fr 1fr}}
.co-due h3{margin:6px 0 2px}
.co-riga{display:flex;justify-content:space-between;gap:12px;padding:7px 0;border-top:1px solid var(--line);font:var(--t-sub)}
.co-riga b{white-space:nowrap}
.co-riga.forte{font-weight:700}
.co-riga.forte b{font:700 17px/22px var(--disp)}
.co-nota{display:block;color:var(--muted);font:var(--t-foot);margin-top:6px}
p.co-nota.forte{font-weight:600}
.co-vuoto{color:var(--muted);font:var(--t-sub);margin:6px 0}
.co-ok{color:var(--good)!important}
.co-liq{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;align-items:end;height:150px;margin-top:6px}
.co-col{display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%;gap:4px;min-width:0}
.co-col .b{flex:1;width:100%;max-width:56px;display:flex;align-items:flex-end}
.co-col .b i{display:block;width:100%;border-radius:4px 4px 0 0}
.co-col.pos .b i{background:var(--good)}
.co-col.neg .b i{background:var(--bad)}
.co-col .v{font:700 12px/16px var(--body);white-space:nowrap}
.co-col small{color:var(--muted);font:var(--t-foot);white-space:nowrap}
.co-mov{display:flex;justify-content:space-between;gap:10px;padding:10px 0;border-top:1px solid var(--line)}
.co-mov .t{min-width:0;flex:1}
.co-mov .t b{display:block;font:600 15px/20px var(--body);overflow-wrap:anywhere}
.co-mov .t small{display:block;color:var(--muted);font:var(--t-foot);overflow-wrap:anywhere}
.co-mov .n{display:flex;flex-direction:column;align-items:flex-end;gap:6px;flex-shrink:0;max-width:46%}
.co-mov .n b{font:700 15px/20px var(--body);white-space:nowrap}
.co-mov.insolita{background:linear-gradient(90deg,var(--warn-soft),transparent 70%);border-radius:10px;padding-left:8px}
.co-cat{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:10px;font:500 13px/18px var(--body);padding:6px 8px;min-height:36px;max-width:100%}
.co-cat.da{border-color:var(--warn);color:var(--warn)}
.co-prop{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-top:6px;background:var(--tip,var(--fill));padding:8px 10px;border-radius:12px;font:600 14px/19px var(--body)}
.co-prop span{flex:1 1 160px;overflow-wrap:anywhere}
.co-det summary{cursor:pointer;font:600 15px/20px var(--body);padding:6px 0}
.co-det p{font:var(--t-sub);color:var(--ink-2)}
.co-tab td small{color:var(--muted)}
.co-carica{cursor:pointer}
.st-msg.st-schermo{max-width:100%;width:100%;box-sizing:border-box}
.co-schermo{display:flex;flex-direction:column;gap:8px}
.co-schermo .co-tit{font:700 16px/21px var(--body)}
.co-schermo .co-grande{font-size:32px}
.co-schermo .co-kpi{margin-top:0}
.co-schermo .st-btn{align-self:flex-start}
@media (pointer:coarse){.co-cat{min-height:40px}}
`;
  document.head.appendChild(stile);
  St.registraTab("conti", "Conti", tabConti);
})();
