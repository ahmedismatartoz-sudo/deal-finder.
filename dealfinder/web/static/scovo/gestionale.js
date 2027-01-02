/* Gestionale Skovo v1: stock del salone, prezzo giusto, auto ferme, annuncio pronto, esportazioni, feed Google e
   mini-sito. Una pagina sola; i dati arrivano da /api/gestionale con lo stesso accesso del sito (token in memoria
   del browser). Nessuna pubblicazione sui portali da qui: si copia il testo, si scaricano le foto e i file. */
"use strict";

const $gs = document.getElementById("gs"), $dlg = document.getElementById("gs-dlg");
const mem = {
  get(k) { try { const v = localStorage.getItem("scovo." + k); return v == null ? null : JSON.parse(v); } catch (e) { return null; } },
  set(k, v) { try { localStorage.setItem("scovo." + k, JSON.stringify(v)); } catch (e) {} }
};
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num = n => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
const eur = n => num(n) + " €";
const G = {token: mem.get("token"), dati: null, tab: "stock", filtro: "attive", err: "", prezzi: false, imp: null};
const CARB = [["benzina","Benzina"],["diesel","Diesel"],["gpl","GPL"],["metano","Metano"],["ibrida","Ibrida"],["elettrica","Elettrica"]];
const CONSIGLIO = {alto: "Prezzo alto", in_linea: "Prezzo in linea", basso: "Prezzo basso", senza_prezzo: "Manca il prezzo", dati_insufficienti: "Pochi confronti"};

/* ---------- rete ---------- */
async function api(path, opts = {}) {
  const headers = {"Content-Type": "application/json"};
  if (G.token) headers.Authorization = "Bearer " + G.token;
  let res;
  try { res = await fetch(path, {method: opts.method || "GET", headers, body: opts.body ? JSON.stringify(opts.body) : undefined}); }
  catch (e) { throw new Error(navigator.onLine ? "Il server non risponde, riprova tra poco" : "Sei senza connessione"); }
  const nuovo = res.headers.get("X-Scovo-Token");
  if (nuovo && G.token) { G.token = nuovo; mem.set("token", nuovo); }
  if (opts.blob && res.ok) return res.blob();
  let data = null;
  try { data = await res.json(); } catch (e) {}
  if (res.status === 401) { G.token = null; render(); throw new Error((data && data.error) || "Accesso scaduto: entra di nuovo"); }
  if (!res.ok) throw new Error((data && (data.error || data.errore)) || "Errore " + res.status);
  return data;
}
async function scarica(path, nome) {
  try {
    const blob = await api(path, {blob: true});
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = nome; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  } catch (e) { toast(e.message); }
}
let toastT;
function toast(msg) {
  const el = document.getElementById("gs-toast");
  el.textContent = msg; el.hidden = false;
  clearTimeout(toastT); toastT = setTimeout(() => { el.hidden = true; }, 3200);
}
/* 02/01: chi ha Studio vende dalla finestra (studio_venduta.js): cliente, garanzia, contratto, Carmove. false = si fa come prima */
const chiamaStudio = (p, body) => api(p, body ? {method: "POST", body} : {});
async function vendita(id) { const a = auto(id), sv = window.SkovoVenduta; if (!sv) return false; try { return await sv.apri({id, nome: [a.marca, a.modello].filter(Boolean).join(" "), chiama: chiamaStudio, scarica, dopo: carica}); } catch (e) { toast(e.message); return true; } }
const mancaAuto = a => (a.google_manca || []).filter(x => !x.startsWith("codice negozio"));   /* il codice negozio è del salone, non dell'auto */
const auto = id => (G.dati.auto || []).find(a => a.id === Number(id));

async function carica(silenzioso) {
  try {
    G.dati = await api("/api/gestionale"); G.err = "";
    G.imp = G.dati.importazione;
  } catch (e) { G.err = e.message; }
  if (!silenzioso || !$dlg.open) render();
  if (G.dati && location.hash === "#aggiungi" && document.getElementById("gs-ins").hidden) apriAggiungi();
  if (G.dati) vaiAllAuto();
  if (G.dati && !G.prezzi && G.dati.auto.some(a => a.stato !== "venduta" && a.mercato_vecchio)) aggiornaPrezzi();
  if (G.imp && G.imp.stato === "in_corso") setTimeout(seguiImport, 4000);
}
/* il prezzo di mercato si calcola a gruppi: si richiama finché non resta nulla (al massimo 12 giri) */
async function aggiornaPrezzi(tutte) {
  G.prezzi = true; render();
  try {
    for (let i = 0; i < 12; i++) {
      const r = await api("/api/gestionale/prezzi", {method: "POST", body: {tutte: !!tutte && i === 0}});
      if (!r.restano) break;
    }
    G.dati = await api("/api/gestionale");
  } catch (e) { toast(e.message); }
  G.prezzi = false;
  if (!$dlg.open) render();
}
async function seguiImport() {
  try {
    const r = await api("/api/gestionale/import");
    G.imp = r.importazione;
    if (G.imp && G.imp.stato === "in_corso") { setTimeout(seguiImport, 4000); return; }
    if (G.imp && G.imp.stato === "fatto") { toast(G.imp.nuove + " auto importate: controllale"); G.filtro = "bozze"; G.tab = "stock"; }
    carica();
  } catch (e) { /* si riprova al prossimo caricamento */ }
}

/* 29/11 "L'ho comprata" dal sito: /gestionale#auto=<id> apre lo stock su quell'auto (evidenziata) */
function vaiAllAuto() {
  const m = /^#auto=(\d+)$/.exec(location.hash || "");
  if (!m) return;
  const a = auto(m[1]);
  history.replaceState(null, "", location.pathname);
  if (!a) return;
  G.tab = "stock"; G.filtro = a.stato === "bozza" ? "bozze" : a.stato === "venduta" ? "vendute" : "attive"; G.evid = a.id;
  render();
  const el = document.getElementById("gs-auto-" + a.id);
  if (el) { el.scrollIntoView({block: "center"}); el.focus({preventScroll: true}); }
  if (a.stato === "bozza" && a.da_sito) toast("Auto nel tuo stock: controlla i dati e pubblica");
}
/* margine reale: comprata a X, rivendita consigliata Y, guadagno stimato Y − X (solo per te) */
function margine(a) {
  const m = a.margine;
  if (!m || a.stato === "venduta") return "";
  const riv = m.rivendita ? `<span>Rivendita consigliata <b>${eur(m.rivendita)}</b></span>` : `<span>Rivendita: pochi confronti, nessun numero</span>`;
  const g = m.guadagno != null ? `<span class="gs-mg-g ${m.guadagno >= 0 ? "pos" : "neg"}">Guadagno stimato <b>${m.guadagno >= 0 ? "" : "−"}${eur(Math.abs(m.guadagno))}</b></span>` : "";
  return `<div class="gs-mg" title="Solo per te: non va nel mini-sito, nel feed né sui portali"><span>Comprata a <b>${eur(m.comprata_a)}</b></span>${riv}${g}</div>`;
}

/* ---------- viste ---------- */
function meta(a) {
  return [a.anno, a.km != null ? num(a.km) + " km" : null, (CARB.find(c => c[0] === a.carburante) || [])[1], a.cambio,
          a.potenza_kw ? a.potenza_kw + " kW" : null].filter(Boolean).join(" · ");
}
function consiglio(a) {
  if (a.stato === "venduta") return "";
  const m = a.mercato;
  if (!m) return `<div class="gs-adv"><strong>Prezzo di mercato</strong>${G.prezzi ? "Lo sto calcolando…" : "Non ancora calcolato"}</div>`;
  const conf = m.confronti ? `<br>${m.confronti} confronti${m.fonte === "vendute" ? " (auto vendute)" : m.fonte === "autoscout24" ? " (AutoScout24)" : " (commercianti)"}` : "";
  const merc = m.mercato ? `Mercato ${eur(m.mercato)}` : esc(m.testo || "");
  const diff = m.differenza != null && m.consiglio !== "in_linea" ? ` · ${m.differenza > 0 ? "+" : "−"}${eur(Math.abs(m.differenza))}` : "";
  return `<div class="gs-adv ${esc(m.consiglio)}" title="${esc(m.testo || "")}"><strong>${CONSIGLIO[m.consiglio] || ""}</strong>${merc}${diff}${conf}</div>`;
}
function riga(a) {
  const foto = a.foto[0] ? `<img class="gs-ph" src="${esc(a.foto[0].url)}" alt="" loading="lazy" decoding="async">` : `<span class="gs-ph">Senza foto</span>`;
  const tag = [];
  if (a.stato === "bozza") tag.push(`<span class="gs-tag draft">${a.da_sito ? "Comprata su Skovo: da controllare" : "Importata: da controllare"}</span>`);
  if (a.stato === "venduta") tag.push(`<span class="gs-tag good">Venduta${a.venduta_il ? " il " + esc(a.venduta_il.split("-").reverse().join("/")) : ""}</span>`);
  if (a.stato !== "venduta") tag.push(`<span class="gs-tag${a.avviso ? " warn" : ""}">${a.giorni} giorni in stock</span>`);
  if (a.testo_annuncio) tag.push(`<span class="gs-tag">Annuncio pronto</span>`);
  const gm = mancaAuto(a);
  if (a.stato === "in_vendita" && gm.length) tag.push(`<span class="gs-tag" title="Per il feed Google manca: ${esc(gm.join(", "))}">Google: manca ${esc(gm.join(", "))}</span>`);
  const ferma = a.avviso ? `<div class="gs-stall"><span>${esc(a.avviso.testo)}</span>${a.proposta
      ? `<span class="gs-tag good">Proposta alla rete il ${esc(a.proposta.split("-").reverse().join("/"))}</span>`
      : `<button class="gs-btn small" data-act="proponi" data-id="${a.id}">Proponi alla rete</button>`}</div>` : "";
  const azioni = a.stato === "venduta"
    ? `<button class="gs-btn small" data-act="rimetti" data-id="${a.id}">Rimetti in vendita</button><button class="gs-btn small danger" data-act="elimina" data-id="${a.id}">Elimina</button>`
    : `<button class="gs-btn small" data-act="modifica" data-id="${a.id}">Modifica</button>
       ${a.stato === "bozza" && a.da_sito ? `<button class="gs-btn small main" data-act="controlla" data-id="${a.id}">Controlla e pubblica</button>`
         : a.stato === "bozza" ? `<button class="gs-btn small main" data-act="conferma" data-id="${a.id}">Conferma e metti in vendita</button>`
                             : `<button class="gs-btn small" data-act="annuncio" data-id="${a.id}">Annuncio</button><button class="gs-btn small" data-act="venduta" data-id="${a.id}">Venduta</button>`}
       <button class="gs-btn small danger" data-act="elimina" data-id="${a.id}">Elimina</button>`;
  /* aggancio pratica: GSP.riga(a) = pulsante "Contratto e documenti" (gestionale_pratica.js) */
  return `<li class="gs-car${a.stato === "venduta" ? " sold" : ""}${G.evid === a.id ? " evid" : ""}" id="gs-auto-${a.id}" tabindex="-1">${foto}
    <div><h2>${esc(a.titolo)}</h2><p class="gs-meta">${esc(meta(a)) || "Dati da completare"}</p>
      <div class="gs-tags">${tag.join("")}</div>${margine(a)}<div class="gs-acts">${azioni}</div>${window.GSC ? GSC.riga(a) : ""}${window.GSP ? GSP.riga(a) : ""}</div>
    <div class="gs-price"><b>${a.prezzo ? eur(a.prezzo) : "Senza prezzo"}</b>${consiglio(a)}${ferma}</div></li>`;
}
function vistaStock() {
  const d = G.dati, c = d.conteggi;
  const filtri = {attive: a => a.stato !== "venduta", bozze: a => a.stato === "bozza", ferme: a => !!a.avviso, vendute: a => a.stato === "venduta"};
  const lista = d.auto.filter(filtri[G.filtro] || filtri.attive);
  const box = (k, n, t, cls) => `<button data-act="filtro" data-v="${k}" aria-pressed="${G.filtro === k}" class="${cls || ""}"><b>${n}</b><span>${t}</span></button>`;
  const vuoto = !d.auto.length
    ? `<div class="gs-empty"><h2>Il tuo stock è vuoto</h2><p>Aggiungi la prima auto a mano, oppure importa quelle che hai già su AutoScout24 o Subito: leggiamo la pagina pubblica del tuo salone e prepariamo le schede da controllare.</p>
       <button class="gs-btn main" data-act="nuova">Aggiungi un'auto</button> <button class="gs-btn" data-act="tab" data-v="importa">Importa lo stock</button></div>`
    : `<div class="gs-empty"><p>Nessuna auto in questo elenco.</p></div>`;
  return `${strisciaCosaFa()}<div class="gs-sum">${box("attive", c.in_vendita + c.bozze, "nel piazzale")}${box("bozze", c.bozze, "da controllare")}
      ${box("ferme", c.ferme, "ferme da 30 giorni o più", c.ferme ? "warn" : "")}${box("vendute", c.vendute, "vendute")}</div>
    <div class="gs-bar"><span class="gs-note" style="margin:0">Il prezzo di mercato è la media di AutoScout24 per auto uguali. Se lì non c'è, viene dalle auto simili dei commercianti della tua zona.</span>
      <span style="display:flex;gap:8px;flex-wrap:wrap"><button class="gs-btn" data-act="prezzi" ${G.prezzi ? "disabled" : ""}>${G.prezzi ? "Calcolo i prezzi…" : "Ricalcola i prezzi"}</button>
      <button class="gs-btn main" data-act="nuova">Aggiungi un'auto</button></span></div>
    ${lista.length ? `<ul class="gs-list">${lista.map(riga).join("")}</ul>` : vuoto}`;
}
/* 30/11 (cliente): "far vedere tutto quello che fa lo stock" - pagina "Cosa fa" e striscia in cima allo stock */
const COSA_FA = [
  ["Aggiungi un'auto dalle foto", "Carichi le foto dal telefono: l'AI legge la targa, trova la versione esatta e compila la scheda da sola. I km li scrivi tu.", "nuova"],
  ["Foto da showroom con l'AI", "<b>Cosa cambia:</b> lo sfondo (il tuo showroom, bianco, grigio o antracite), la luce e la nitidezza, fino al 4K; la targa viene coperta, anche con il logo del salone. <b>Cosa NON cambia:</b> l'auto. Graffi, ammaccature e difetti restano come sono. Solo foto esterne. Vedi prima e dopo e scegli tu: l'originale resta sempre.", "nuova"],
  ["Prezzo giusto per la tua zona", "Per ogni auto: prezzo alto, in linea o basso rispetto alle auto simili dei commercianti e a quelle vendute vicino a te. Con pochi confronti non diamo numeri.", "stock"],
  ["Annuncio scritto per te", "Titolo e descrizione pronti in italiano, tedesco e inglese. Li cambi come vuoi.", "stock"],
  ["Pubblica su 7 canali", "Subito, AutoScout24, Facebook Marketplace, Automobile.it, Autosupermarket, mobile.de e Google. L'estensione per Chrome compila i moduli dei portali al posto tuo.", "canali"],
  ["Venduta? Togli ovunque", "Segni l'auto come venduta e ti aiutiamo a toglierla da tutti i portali.", "canali"],
  ["Auto ferme", "Giorni nel piazzale per ogni auto, avviso a 30 e 60 giorni, «Proponi alla rete» agli altri commercianti.", "stock"],
  ["Pubblicità su Google e Facebook", "Feed per gli annunci di veicoli di Google e catalogo per Meta, aggiornati da soli.", "pubblicita"],
  ["Il sito del tuo salone", "Una pagina con le tue auto, il simulatore della rata e la prenotazione della visita o della prova.", "salone"],
  ["Contratto, firma e fattura", "Dall'auto venduta: contratto in PDF, firma elettronica, fattura elettronica (anche in regime del margine), promemoria del passaggio di proprietà.", "stock"],
  ["Importa lo stock che hai già", "Incolli il link del tuo salone su AutoScout24 o Subito: le schede arrivano pronte da controllare. Non ci servono le tue password.", "importa"],
  ["Dagli affari allo stock", "Hai comprato un'auto trovata su Skovo? «L'ho comprata» e entra qui già compilata, con prezzo consigliato e guadagno stimato.", null],
  ["File dello stock", "CSV ed XML dello stock, per Excel o per caricare le auto a mano dove vuoi.", "pubblica"],
];
function vistaCosaFa() {
  const vai = k => !k ? "" : k === "nuova" ? `<button class="gs-btn small main" data-act="nuova">Prova adesso</button>`
    : `<button class="gs-btn small" data-act="tab" data-v="${k}">Apri</button>`;
  return `<section class="gs-panel"><h2>Tutto quello che fa il tuo stock</h2>
    <p>Il gestionale è incluso con Skovo. Ecco ogni cosa che fa per te, dall'auto appena comprata all'auto venduta.</p>
    <ul class="gs-cosafa">${COSA_FA.map(([t, d, k]) => `<li><div><h3>${esc(t)}</h3><p>${d}</p></div>${vai(k)}</li>`).join("")}</ul></section>`;
}
function strisciaCosaFa() {
  return `<div class="gs-cf-strip"><span><b>Foto da showroom con l'AI</b> (l'auto non si tocca: cambiano solo sfondo, luce e nitidezza) · prezzo giusto · 7 portali · contratto e fattura</span>
    <button class="gs-btn small" data-act="tab" data-v="cosafa">Vedi tutto quello che fa</button></div>`;
}
function vistaPubblica() {
  const d = G.dati, s = d.salone;
  const manca = d.auto.filter(a => a.stato === "in_vendita" && mancaAuto(a).length);
  const senza = `<p class="gs-err">Prima compila la scheda <button class="gs-btn small" data-act="tab" data-v="salone">Salone</button>: serve per il mini-sito e per il feed.</p>`;
  return `<section class="gs-panel"><h2>File dello stock</h2>
      <p>Per caricare le auto a mano sui portali, e più avanti per l'integrazione ufficiale. CSV con separatore punto e virgola (si apre con Excel) e XML generico, una voce per auto con i link delle foto.</p>
      <label class="gs-check"><input type="checkbox" id="ex-vendute">Anche le auto vendute</label>
      <label class="gs-check"><input type="checkbox" id="ex-riservati">Aggiungi targa e telaio (file solo per te: non vanno in pubblico)</label>
      <div class="gs-acts"><button class="gs-btn main" data-act="esporta" data-v="csv">Scarica CSV</button><button class="gs-btn" data-act="esporta" data-v="xml">Scarica XML</button></div></section>
    <section class="gs-panel"><h2>Feed per Google (annunci di veicoli)</h2>
      <p>Un indirizzo da incollare in Google Merchant Center, come feed principale dei vehicle ads. Si aggiorna da solo: dentro ci sono le auto in vendita con prezzo, km e almeno una foto. Non serve dare password a nessuno.</p>
      ${s ? `<div class="gs-url"><span>${esc(s.link_feed)}</span><button class="gs-btn small" data-act="copia" data-v="${esc(s.link_feed)}">Copia</button></div>
        <p class="gs-note">${d.conteggi.nel_feed} auto nel feed su ${d.conteggi.in_vendita} in vendita.${s.codice_negozio ? "" : " Manca il codice negozio del tuo Profilo dell'attività su Google: scrivilo nella scheda Salone."}</p>
        ${manca.length ? `<ul class="gs-miss">${manca.slice(0, 40).map(a => `<li><span>${esc(a.titolo)}</span><em>manca: ${esc(mancaAuto(a).join(", "))}</em></li>`).join("")}</ul>` : ""}` : senza}</section>
    <section class="gs-panel"><h2>Mini-sito del salone</h2>
      <p>Una pagina pubblica con le tue auto in vendita. Google non la mette nei risultati finché non lo scegli tu nella scheda Salone.</p>
      ${s ? (s.sito_attivo ? `<div class="gs-url"><span>${esc(s.link_sito)}</span><a class="gs-btn small" href="${esc(s.link_sito)}" target="_blank" rel="noopener">Apri</a><button class="gs-btn small" data-act="copia" data-v="${esc(s.link_sito)}">Copia</button></div>
        <p class="gs-note">${s.indicizzabile ? "Visibile su Google." : "Non visibile su Google (noindex)."}</p>` : `<p class="gs-note">Il mini-sito è spento.</p>`) : senza}</section>`;
}
function campo(l, id, v, extra) { return `<label class="gs-f${extra && extra.wide ? " wide" : ""}">${l}${extra && extra.nota ? ` <small>${extra.nota}</small>` : ""}<input id="${id}" name="${id}" value="${esc(v ?? "")}" ${extra && extra.attr || ""}></label>`; }
function vistaSalone() {
  const s = G.dati.salone || {sito_attivo: true};
  return `<section class="gs-panel"><h2>Il tuo salone</h2>
    <p>Questi dati compaiono nel mini-sito e nel feed Google. Il telefono è quello che vuoi far vedere ai clienti.</p>
    <form id="f-salone" class="gs-form">
      ${campo("Nome del salone", "nome", s.nome, {attr: 'required maxlength="80" autocomplete="organization"'})}
      ${campo("Indirizzo della pagina", "slug", s.slug, {nota: "skovo…/salone/questo-nome", attr: 'maxlength="50" autocapitalize="none" spellcheck="false"'})}
      ${campo("Via e numero", "indirizzo", s.indirizzo, {attr: 'maxlength="120" autocomplete="street-address"'})}
      ${campo("Comune", "comune", s.comune, {attr: 'maxlength="60"'})}
      ${window.GSC ? GSC.campiSalone(s) : ""}
      ${campo("Provincia (sigla)", "provincia", s.provincia, {nota: "serve anche per i confronti di prezzo", attr: 'maxlength="2" autocapitalize="characters"'})}
      ${campo("Telefono per i clienti", "telefono", s.telefono, {attr: 'type="tel" maxlength="25" autocomplete="tel"'})}
      ${campo("Codice negozio Google", "codice_negozio", s.codice_negozio, {nota: "dal Profilo dell'attività, per il feed", attr: 'maxlength="64" spellcheck="false"'})}
      <label class="gs-f wide">Due righe sul salone<textarea id="descrizione" name="descrizione" maxlength="1200">${esc(s.descrizione || "")}</textarea></label>
      <label class="gs-check wide"><input type="checkbox" id="sito_attivo" ${s.sito_attivo ? "checked" : ""}>Mini-sito e feed attivi</label>
      <label class="gs-check wide"><input type="checkbox" id="indicizzabile" ${s.indicizzabile ? "checked" : ""}>Fai trovare il mini-sito su Google (se non lo spunti resta nascosto ai motori di ricerca)</label>
      <p class="gs-err wide" id="e-salone" role="alert" hidden></p>
      <div class="wide"><button class="gs-btn main" type="submit">Salva</button></div>
    </form></section>`;
}
function vistaImporta() {
  const i = G.imp;
  const stato = !i ? "" : i.stato === "in_corso" ? `<p class="gs-note">Sto leggendo la pagina del salone… può volerci un minuto.</p>`
    : i.stato === "fatto" ? `<p class="gs-note">Ultima importazione: ${i.trovate} auto trovate, ${i.nuove} nuove.${i.messaggio ? " " + esc(i.messaggio) + "." : ""}</p>`
    : `<p class="gs-err">${esc(i.messaggio || "Importazione non riuscita")}</p>`;
  return `<section class="gs-panel"><h2>Importa lo stock che hai già online</h2>
    <p>Incolla il link della pagina del tuo salone su AutoScout24 o su Subito. Leggiamo solo gli annunci pubblici di quella pagina, una volta, adesso. Le schede arrivano come “da controllare”: le guardi, le correggi e le metti in vendita tu. Non ci servono le tue password e non pubblichiamo nulla sui portali.</p>
    <form id="f-import" class="gs-form">
      ${campo("Link della pagina del salone", "link", "", {wide: true, attr: 'required inputmode="url" placeholder="https://www.autoscout24.it/concessionari/nome-del-salone" spellcheck="false"'})}
      <p class="gs-err wide" id="e-import" role="alert" hidden></p>
      <div class="wide"><button class="gs-btn main" type="submit" ${i && i.stato === "in_corso" ? "disabled" : ""}>Importa adesso</button></div>
    </form>${stato}</section>`;
}
function render() {
  if (!G.token) {
    $gs.innerHTML = `<div class="gs-top"><div><h1>Gestionale Skovo</h1><p>Il tuo stock, il prezzo giusto e gli annunci pronti.</p></div></div>
      <div class="gs-empty"><h2>Entra con il tuo account Skovo</h2><p>Il gestionale è gratuito per i saloni. Si entra con lo stesso accesso del sito.</p><a class="gs-btn main" href="/#/entra">Entra</a></div>`;
    return;
  }
  if (!G.dati) { $gs.innerHTML = `<p class="gs-wait">${G.err ? esc(G.err) : "Carico il tuo stock…"}</p>`; return; }
  const tabs = [["stock", "Stock"], ["cosafa", "Cosa fa"], ["canali", "Canali"], ["pubblica", "Esporta e pubblica"], ["salone", "Salone"], ["importa", "Importa"]];
  tabs.splice(3, 0, ...(window.GSA ? GSA.tabs : []), ...(window.GSR ? GSR.tabs : []));          /* aggancio annunci/rata */
  const extra = (window.GSA && GSA.vista(G.tab)) || (window.GSR && GSR.vista(G.tab));            /* aggancio annunci/rata */
  const corpo = extra ? extra : G.tab === "canali" && window.GSC ? GSC.vista() : G.tab === "pubblica" ? vistaPubblica() : G.tab === "salone" ? vistaSalone() : G.tab === "importa" ? vistaImporta() : G.tab === "cosafa" ? vistaCosaFa() : vistaStock();
  $gs.innerHTML = `<header class="gs-top"><div><h1>${esc((G.dati.salone && G.dati.salone.nome) || "Il tuo stock")}</h1><p>Gestionale Skovo</p></div>
      <nav><a href="/">Torna agli affari</a></nav></header>
    <div class="gs-tabs" role="tablist">${tabs.map(([k, t]) => `<button role="tab" data-act="tab" data-v="${k}" aria-selected="${G.tab === k}">${t}</button>`).join("")}</div>
    ${corpo}`;
}

/* ---------- finestre: scheda dell'auto e annuncio ---------- */
function fotoGriglia(a) {
  return a.foto.map((f, i) => `<figure><img src="${esc(f.url)}" alt="Foto ${i + 1}" loading="lazy">${i === 0 ? '<span class="cover">Copertina</span>' : ""}
    <figcaption><button type="button" data-act="foto-su" data-id="${a.id}" data-f="${f.id}" ${i === 0 ? "disabled" : ""} aria-label="Sposta prima la foto ${i + 1}">←</button>
    <button type="button" data-act="foto-giu" data-id="${a.id}" data-f="${f.id}" ${i === a.foto.length - 1 ? "disabled" : ""} aria-label="Sposta dopo la foto ${i + 1}">→</button>
    <button type="button" data-act="foto-via" data-id="${a.id}" data-f="${f.id}" aria-label="Elimina la foto ${i + 1}">✕</button></figcaption></figure>`).join("");
}
function apriScheda(a, pubblica) {
  a = a || {dotazioni: [], foto: []};
  const sel = (id, lista, v, vuoto) => `<select id="${id}" name="${id}"><option value="">${vuoto}</option>${lista.map(([k, t]) => `<option value="${k}" ${v === k ? "selected" : ""}>${t}</option>`).join("")}</select>`;
  $dlg.innerHTML = `<form id="f-auto" data-id="${a.id || ""}"${pubblica ? ' data-pubblica="1"' : ""}>
    <header><h2 id="gs-dlg-t">${pubblica ? "Controlla e pubblica" : a.id ? "Modifica l'auto" : "Nuova auto"}</h2><button type="button" class="gs-x" data-act="chiudi" aria-label="Chiudi">✕</button></header>
    <div class="body"><div class="gs-form">
      ${campo("Marca", "marca", a.marca, {attr: 'required maxlength="60"'})}
      ${campo("Modello", "modello", a.modello, {attr: 'required maxlength="80"'})}
      ${campo("Versione", "versione", a.versione, {wide: true, attr: 'maxlength="160" placeholder="es. 1.6 TDI 115 CV Business"'})}
      ${campo("Anno", "anno", a.anno, {attr: 'inputmode="numeric" maxlength="4"'})}
      ${campo("Km", "km", a.km, {attr: 'inputmode="numeric"'})}
      <label class="gs-f">Alimentazione${sel("carburante", CARB, a.carburante, "Scegli")}</label>
      <label class="gs-f">Cambio${sel("cambio", [["manuale", "Manuale"], ["automatico", "Automatico"]], a.cambio, "Scegli")}</label>
      ${campo("Potenza kW", "potenza_kw", a.potenza_kw, {attr: 'inputmode="numeric"'})}
      ${campo("Prezzo €", "prezzo", a.prezzo, {nota: a.margine && a.margine.rivendita ? "rivendita consigliata " + eur(a.margine.rivendita) : "", attr: 'inputmode="numeric"'})}
      ${campo("Comprata a €", "comprata_a", a.comprata_a, {nota: "solo per te, per il guadagno", attr: 'inputmode="numeric"'})}
      ${campo("Colore", "colore", a.colore, {nota: "Google lo chiede", attr: 'maxlength="40"'})}
      ${campo("In stock dal", "in_stock_dal", a.in_stock_dal, {attr: 'type="date"'})}
      ${campo("Targa", "targa", a.targa, {nota: "facoltativa, mai mostrata in pubblico", attr: 'maxlength="9" autocapitalize="characters" spellcheck="false"'})}
      ${campo("Telaio (VIN)", "telaio", a.telaio, {nota: "facoltativo, solo per il feed Google", attr: 'maxlength="17" autocapitalize="characters" spellcheck="false"'})}
      ${window.GSC ? GSC.campiScheda(a, sel) : ""}
      <label class="gs-f wide">Dotazioni <small>una per riga</small><textarea id="dotazioni" name="dotazioni">${esc((a.dotazioni || []).join("\n"))}</textarea></label>
      <label class="gs-f wide">Note e descrizione<textarea id="descrizione" name="descrizione" maxlength="5000">${esc(a.descrizione || "")}</textarea></label>
      <div class="gs-f wide">Foto <small>${a.id ? `al massimo ${G.dati.limiti.foto}; la prima è la copertina` : "salva la scheda, poi aggiungi le foto"}</small>
        ${a.id ? `<div class="gs-photos" id="gs-photos">${fotoGriglia(a)}</div><input type="file" id="foto-file" accept="image/jpeg,image/png,image/webp" multiple>` : ""}</div>
    </div><p class="gs-err" id="e-auto" role="alert" hidden></p></div>
    <footer><button type="button" class="gs-btn" data-act="chiudi">Chiudi</button><button class="gs-btn main" type="submit">${pubblica ? "Metti in vendita e pubblica" : a.id ? "Salva" : "Salva e aggiungi le foto"}</button></footer></form>`;
  if (!$dlg.open) $dlg.showModal();
}
function apriAnnuncio(a) {
  $dlg.innerHTML = `<form id="f-annuncio" data-id="${a.id}">
    <header><h2 id="gs-dlg-t">Annuncio pronto</h2><button type="button" class="gs-x" data-act="chiudi" aria-label="Chiudi">✕</button></header>
    <div class="body"><p class="gs-note" style="margin-top:0">${esc(a.titolo)} · ${esc(meta(a))}. Il testo usa solo i dati della scheda: rileggilo prima di pubblicarlo.</p>
      <div class="gs-form" style="margin-top:12px">
      <label class="gs-f wide">Titolo<input id="titolo_annuncio" maxlength="150" value="${esc(a.titolo_annuncio || "")}"></label>
      <label class="gs-f wide">Descrizione<textarea id="testo_annuncio" maxlength="5000" style="min-height:220px">${esc(a.testo_annuncio || "")}</textarea></label></div>
      <div class="gs-acts"><button type="button" class="gs-btn" data-act="scrivi" data-id="${a.id}">${a.testo_annuncio ? "Riscrivi il testo" : "Scrivi il testo"}</button>
        <button type="button" class="gs-btn" data-act="copia-testo">Copia testo</button>
        <button type="button" class="gs-btn" data-act="zip" data-id="${a.id}" ${a.foto.length ? "" : "disabled"}>Scarica foto (zip)</button></div>
      <p class="gs-err" id="e-annuncio" role="alert" hidden></p></div>
    <footer><button type="button" class="gs-btn" data-act="chiudi">Chiudi</button><button class="gs-btn main" type="submit">Salva il testo</button></footer></form>`;
  if (!$dlg.open) $dlg.showModal();
}
function errore(id, msg) { const el = document.getElementById(id); if (el) { el.textContent = msg; el.hidden = !msg; } else if (msg) toast(msg); }
function valori(form, nomi) { const o = {}; nomi.forEach(n => { const el = form.querySelector("#" + n); if (el) o[n] = el.type === "checkbox" ? el.checked : el.value.trim(); }); return o; }
function sostituisci(a) { const i = G.dati.auto.findIndex(x => x.id === a.id); if (i >= 0) G.dati.auto[i] = a; else G.dati.auto.unshift(a); }

/* una foto alla volta, ridotta nel browser prima di partire (lato lungo 1920) */
async function riduciFoto(file) {
  const img = await createImageBitmap(file);
  const k = Math.min(1, 1920 / Math.max(img.width, img.height));
  const c = document.createElement("canvas");
  c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
  c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
  return c.toDataURL("image/jpeg", 0.88);
}
async function caricaFoto(id, files) {
  const a = auto(id);
  for (const f of files) {
    try {
      const r = await api(`/api/gestionale/auto/${id}/foto`, {method: "POST", body: {foto: await riduciFoto(f)}});
      a.foto = r.foto;
      const g = document.getElementById("gs-photos"); if (g) g.innerHTML = fotoGriglia(a);
    } catch (e) { errore("e-auto", e.message); break; }
  }
}

/* "Aggiungi auto": inserimento automatico (gestionale_inserimento.js); se non c'è, la scheda a mano */
function apriAggiungi() {
  if (!window.SkovoIns) { apriScheda(null); return; }
  SkovoIns.apri({api, toast, aMano: () => apriScheda(null), fine: fatto => { if (fatto) { G.filtro = "attive"; G.tab = "stock"; } carica(); }});
}

/* ---------- azioni ---------- */
const AZIONI = {
  tab(el) { G.tab = el.dataset.v; render(); window.scrollTo(0, 0); },
  filtro(el) { G.filtro = el.dataset.v; render(); },
  nuova() { apriAggiungi(); },
  "nuova-mano"() { apriScheda(null); },
  modifica(el) { apriScheda(auto(el.dataset.id)); },
  controlla(el) { apriScheda(auto(el.dataset.id), true); },
  annuncio(el) { apriAnnuncio(auto(el.dataset.id)); },
  chiudi() { $dlg.close(); render(); },
  prezzi() { aggiornaPrezzi(true); },
  async conferma(el) {
    try { sostituisci((await api(`/api/gestionale/auto/${el.dataset.id}`, {method: "PUT", body: {stato: "in_vendita"}})).auto); toast("Auto in vendita"); carica(); }
    catch (e) { toast(e.message); }
  },
  async rimetti(el) { return AZIONI.conferma(el); },
  async venduta(el) {
    if (await vendita(el.dataset.id)) return;
    if (!confirm("Segno l'auto come venduta? Esce dal mini-sito e dal feed.")) return;
    try { await api(`/api/gestionale/auto/${el.dataset.id}/venduta`, {method: "POST"}); carica(); } catch (e) { toast(e.message); }
  },
  async elimina(el) {
    /* 23/12: eliminata con l'annuncio online, poi nessuno lo toglieva più dal portale */
    const su = Object.entries((auto(el.dataset.id) || {}).canali || {}).filter(([k, c]) => k !== "google" && c && ["pubblicato", "da_aggiornare", "da_togliere"].includes(c.stato)).map(([k]) => k);
    if (!confirm(su.length ? `Attenzione: l'annuncio è ancora online su ${su.join(", ")} e dopo non lo posso più togliere. Meglio prima «Venduta» o toglierla dai portali. Elimino lo stesso?`
      : "Elimino l'auto e le sue foto? Non si può annullare.")) return;
    try { await api(`/api/gestionale/auto/${el.dataset.id}`, {method: "DELETE"}); carica(); } catch (e) { toast(e.message); }
  },
  async proponi(el) {
    try { await api(`/api/gestionale/auto/${el.dataset.id}/proponi`, {method: "POST"}); toast("Richiesta salvata: ti contattiamo noi"); carica(); }
    catch (e) { toast(e.message); }
  },
  async copia(el) { try { await navigator.clipboard.writeText(el.dataset.v); toast("Copiato"); } catch (e) { toast("Copia non riuscita: seleziona il testo a mano"); } },
  async "copia-testo"() {
    const t = document.getElementById("titolo_annuncio").value.trim(), d = document.getElementById("testo_annuncio").value.trim();
    if (!t && !d) { errore("e-annuncio", "Prima scrivi il testo"); return; }
    try { await navigator.clipboard.writeText([t, d].filter(Boolean).join("\n\n")); toast("Testo copiato"); } catch (e) { toast("Copia non riuscita: seleziona il testo a mano"); }
  },
  async scrivi(el) {
    el.disabled = true; el.textContent = "Scrivo…"; errore("e-annuncio", "");
    try {
      const r = await api(`/api/gestionale/auto/${el.dataset.id}/annuncio`, {method: "POST"});
      const a = auto(el.dataset.id);
      Object.assign(a, {titolo_annuncio: r.titolo, testo_annuncio: r.descrizione, testo_da: r.scritto_da, titolo: r.titolo});
      apriAnnuncio(a);
      if (r.scritto_da !== "ai") toast("Testo scritto dal modello base");
    } catch (e) { errore("e-annuncio", e.message); el.disabled = false; el.textContent = "Scrivi il testo"; }
  },
  zip(el) { scarica(`/api/gestionale/auto/${el.dataset.id}/foto.zip`, `foto-auto-${el.dataset.id}.zip`); },
  esporta(el) {
    const q = [document.getElementById("ex-vendute").checked ? "vendute=1" : "", document.getElementById("ex-riservati").checked ? "riservati=1" : ""].filter(Boolean).join("&");
    scarica(`/api/gestionale/esporta.${el.dataset.v}${q ? "?" + q : ""}`, `stock-skovo.${el.dataset.v}`);
  },
  async "foto-via"(el) {
    try { const r = await api(`/api/gestionale/foto/${el.dataset.f}`, {method: "DELETE"}); const a = auto(el.dataset.id); a.foto = r.foto; document.getElementById("gs-photos").innerHTML = fotoGriglia(a); }
    catch (e) { errore("e-auto", e.message); }
  },
  async "foto-su"(el) { return sposta(el, -1); },
  async "foto-giu"(el) { return sposta(el, 1); }
};
async function sposta(el, passo) {
  const a = auto(el.dataset.id), ids = a.foto.map(f => f.id), i = ids.indexOf(Number(el.dataset.f)), j = i + passo;
  if (i < 0 || j < 0 || j >= ids.length) return;
  [ids[i], ids[j]] = [ids[j], ids[i]];
  try { a.foto = (await api(`/api/gestionale/auto/${a.id}/foto`, {method: "PUT", body: {ordine: ids}})).foto; document.getElementById("gs-photos").innerHTML = fotoGriglia(a); }
  catch (e) { errore("e-auto", e.message); }
}
document.addEventListener("click", e => {
  const el = e.target.closest("[data-act]");
  if (el && AZIONI[el.dataset.act]) { e.preventDefault(); AZIONI[el.dataset.act](el); }
});
document.addEventListener("change", e => {
  if (e.target.id === "foto-file" && e.target.files.length) {
    const id = e.target.closest("form").dataset.id;
    caricaFoto(id, [...e.target.files]).then(() => { e.target.value = ""; });
  }
});
$dlg.addEventListener("close", () => { if (G.dati) render(); });
document.addEventListener("submit", async e => {
  const f = e.target;
  e.preventDefault();
  const btn = f.querySelector('button[type="submit"]');
  if (btn) btn.disabled = true;
  try {
    if (f.id === "f-auto") {
      errore("e-auto", "");
      const v = valori(f, ["marca", "modello", "versione", "anno", "km", "carburante", "cambio", "potenza_kw", "prezzo", "comprata_a", "colore", "in_stock_dal", "targa", "telaio", "descrizione"]);
      if (f.dataset.pubblica) v.stato = "in_vendita";
      v.dotazioni = f.querySelector("#dotazioni").value.split("\n").map(x => x.trim()).filter(Boolean);
      if (window.GSC) Object.assign(v, GSC.valoriScheda(f));
      const id = f.dataset.id, prima = id ? (auto(id) || {}).prezzo : null;
      const r = await api(id ? `/api/gestionale/auto/${id}` : "/api/gestionale/auto", {method: id ? "PUT" : "POST", body: v});
      sostituisci(r.auto);
      if (id && f.dataset.pubblica && window.GSC) { $dlg.close(); toast("In vendita: scegli dove pubblicarla"); GSC.apriPubblica(r.auto); carica(true); }
      else if (id) { $dlg.close(); toast("Salvata"); carica(); if (window.SkovoVenduta && prima && r.auto.prezzo !== prima) window.SkovoVenduta.dopoPrezzo({id, chiama: chiamaStudio}); } else { apriScheda(r.auto); toast("Salvata: ora aggiungi le foto"); carica(true); }
    } else if (f.id === "f-annuncio") {
      errore("e-annuncio", "");
      const r = await api(`/api/gestionale/auto/${f.dataset.id}`, {method: "PUT", body: valori(f, ["titolo_annuncio", "testo_annuncio"])});
      sostituisci(r.auto); $dlg.close(); toast("Testo salvato"); render();
    } else if (f.id === "f-salone") {
      errore("e-salone", "");
      const r = await api("/api/gestionale/salone", {method: "PUT", body: {...valori(f, ["nome", "slug", "indirizzo", "comune", "provincia", "telefono", "codice_negozio", "descrizione", "sito_attivo", "indicizzabile"]), ...(window.GSC ? GSC.valoriSalone(f) : {})}});
      G.dati.salone = r.salone; toast("Salone salvato"); carica();
    } else if (f.id === "f-import") {
      errore("e-import", "");
      await api("/api/gestionale/import", {method: "POST", body: valori(f, ["link"])});
      G.imp = {stato: "in_corso"}; render(); setTimeout(seguiImport, 4000);
    }
  } catch (err) {
    errore({"f-auto": "e-auto", "f-annuncio": "e-annuncio", "f-salone": "e-salone", "f-import": "e-import"}[f.id], err.message);
  }
  if (btn && btn.isConnected) btn.disabled = false;
});

if (G.token) carica(); else render();
