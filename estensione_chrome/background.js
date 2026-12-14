/* Service worker dell'estensione Skovo.

   Flusso: il gestionale (pagina di Skovo) manda al "ponte" (ponte.js) la scheda dell'auto e i portali scelti; qui si
   apre una scheda del browser per portale, una dopo l'altra, sulla pagina di inserimento; quando la pagina è caricata
   si inietta il compilatore (lib/ + adapters/<portale>.js). Il compilatore riempie i campi e si ferma: il clic su
   "Pubblica" lo fa il commerciante. Dopo il suo clic il compilatore riconosce la pagina di conferma e qui si salva il
   link dell'annuncio nel gestionale (POST /api/gestionale/auto/<id>/canali con la ricevuta firmata della scheda).

   Vendita (cliente, 28/11 20:34): "Togli ovunque" dal gestionale, oppure la coda "togli dagli altri portali" che
   il gestionale prepara quando un annuncio sparisce da un portale (controllata con chrome.alarms ogni 5 minuti):
   qui si apre ogni annuncio in una scheda, lib/togli.js preme "Elimina" e la conferma del portale (UNICA eccezione
   alla regola "mai clic": solo per togliere annunci del commerciante su sua richiesta), si verifica che risulti chiuso
   e si segna "Tolto" nel gestionale. Alla fine una notifica di Chrome.

   Prezzo cambiato (12/12, "aggiorna prezzo sui portali"): coda "prezzi" letta dal gestionale con la stessa chiave
   (chrome.alarms). Un annuncio alla volta, pausa "umana" tra uno e l'altro, tetto al giorno per portale, mai dalle 22
   alle 8 (lib/ritmo.js): prima si chiede al gestionale "inizio" (che ricontrolla orario, tetto e prezzo), poi si apre
   la pagina di modifica, lib/prezzo.js mette il prezzo e salva, e l'esito torna al gestionale (aggiornato / errore /
   intervento). Se serve il commerciante (captcha, accesso) la scheda resta aperta e arriva una notifica.

   Cosa resta nel browser (chrome.storage): lavori in corso (session), storico delle ultime compilazioni, selettori
   imparati, indirizzi delle pagine di inserimento, se sei entrato nei portali (local). Nient'altro, a nessuno. */
"use strict";
importScripts("config.js", "lib/ritmo.js", "lib/jarvis.js");

const LAVORO_ORE = 6;            // una scheda aperta per un portale resta "in compilazione" al massimo per 6 ore
const PROSSIMA_DOPO_MS = 45000;  // se un portale non risponde, dopo 45 secondi si apre comunque il successivo
const STORICO_MAX = 20;
const FOTO_MAX_BYTE = 12 * 1024 * 1024;
const TOGLI_MAX_MS = 70000;      // tempo massimo per togliere un annuncio
const CODA_MIN = 5;              // ogni quanti minuti si guarda la coda "togli dagli altri portali" (e quella dei prezzi)
const PREZZO_MAX_MS = 150000;    // tempo massimo per aggiornare il prezzo di un annuncio

/* ---------- memoria ---------- */
async function leggi(area, chiave, vuoto) {
  try { const r = await chrome.storage[area].get(chiave); return r[chiave] ?? vuoto; } catch (e) { return vuoto; }
}
async function scrivi(area, chiave, valore) { await chrome.storage[area].set({[chiave]: valore}); }
async function lavori() { return leggi("session", "lavori", {}); }
async function salvaLavori(l) { return scrivi("session", "lavori", l); }

async function urlInserimento(portale) {
  const personali = await leggi("local", "url_inserimento", {});
  return personali[portale] || SKOVO.portali[portale].url;
}

/* ---------- controlli su quello che arriva dal gestionale ---------- */
const CAMPI_TESTO = ["marca", "modello", "versione", "carburante", "carburante_testo", "cambio", "cambio_testo", "carrozzeria",
  "carrozzeria_testo", "colore", "titolo", "descrizione", "comune", "provincia", "cap"];
const CAMPI_NUMERO = ["auto_id", "anno", "mese", "km", "potenza_kw", "potenza_cv", "porte", "posti", "prezzo"];

/* Solo i campi previsti, con il tipo giusto; le foto solo dallo stesso sito di Skovo che ha chiesto. */
function schedaPulita(s, origine) {
  if (!s || typeof s !== "object") return null;
  const out = {};
  for (const k of CAMPI_TESTO) out[k] = s[k] == null ? null : String(s[k]).slice(0, 5000);
  for (const k of CAMPI_NUMERO) out[k] = Number.isFinite(Number(s[k])) && s[k] !== null && s[k] !== "" ? Number(s[k]) : null;
  out.dotazioni = Array.isArray(s.dotazioni) ? s.dotazioni.slice(0, 80).map(x => String(x).slice(0, 120)) : [];
  out.foto = (Array.isArray(s.foto) ? s.foto : []).slice(0, 20).map(f => {
    try { const u = new URL(f.url); return u.origin === origine ? {url: u.href, nome: String(f.nome || "foto.jpg").slice(0, 40)} : null; }
    catch (e) { return null; }
  }).filter(Boolean);
  out.lingue = {};
  for (const lg of ["de", "en"]) {
    const t = s.lingue && s.lingue[lg];
    if (t) out.lingue[lg] = {titolo: String(t.titolo || "").slice(0, 150), descrizione: String(t.descrizione || "").slice(0, 5000)};
  }
  const r = s.ritorno || {};
  out.ritorno = {url: new URL(String(r.url || "/"), origine).href, scade: Number(r.scade) || 0,
                 firme: Object.fromEntries(Object.entries(r.firme || {}).map(([k, v]) => [k, String(v).slice(0, 64)]))};
  out.ritorno.scade_togli = Number(r.scade_togli) || 0;
  out.ritorno.firme_togli = Object.fromEntries(Object.entries(r.firme_togli || {}).map(([k, v]) => [k, String(v).slice(0, 64)]));
  if (new URL(out.ritorno.url).origin !== origine) out.ritorno.url = null;
  if (!out.auto_id || !out.marca) return null;
  return out;
}

/* ---------- risposte al gestionale ---------- */
async function ciao(origine, msg) {
  await scrivi("local", "collegamento", {origine, quando: Date.now()});
  // chiave del commerciante per la coda "togli dagli altri" e annunci già pubblicati (per riconoscere quando li togli tu)
  if (msg && /^\d{1,12}\.\d{10}\.[0-9a-f]{32}$/.test(String(msg.chiave || ""))) await salvaChiave(origine, msg.chiave, msg.salone);
  if (msg && Array.isArray(msg.annunci)) {
    const noti = {};
    for (const a of msg.annunci.slice(0, 2000)) { const v = annuncioPulito(a, origine); if (v) noti[v.url] = v; }
    await scrivi("local", "annunci", noti);
  }
  const ch = await leggi("local", "chiave", null), perm = await permessi();
  return {
    versione: SKOVO.versione,
    portali: Object.entries(SKOVO.portali).map(([id, p]) => ({id, nome: p.nome, pronto: p.pronto})),
    accessi: await leggi("local", "accessi", {}),
    // 1.4.0 zero passi: la pagina di Skovo mostra «Estensione collegata ✓» (o cosa manca) senza chiedere niente al salone
    collegata: !!(ch && ch.origine === origine), salone: ch && ch.origine === origine ? ch.salone || "" : "",
    permessi: perm.tutti, jarvis: (await leggi("local", "jarvis_acceso", true)) !== false
  };
}

/* Un "giro": i portali scelti per un'auto, aperti uno dopo l'altro. */
async function avviaGiro(scheda, portali, origine, daSola) {
  portali = [...new Set(portali)].filter(p => SKOVO.portali[p] && SKOVO.portali[p].pronto);
  if (!portali.length) return {ok: false, errore: "Nessun portale scelto"};
  const giro = {id: Date.now().toString(36) + Math.random().toString(36).slice(2, 6), scheda, portali, origine, prossimo: 0,
                pubblica_da_sola: daSola === true};          // 1.4.3: solo dalla coda di Studio con il sì del titolare
  await scrivi("session", "giro_" + giro.id, giro);
  await apriProssimo(giro.id, true);
  return {ok: true, portali};
}

async function apriProssimo(giroId, primo) {
  const giro = await leggi("session", "giro_" + giroId, null);
  if (!giro || giro.prossimo >= giro.portali.length) return;
  const portale = giro.portali[giro.prossimo];
  giro.prossimo += 1;
  await scrivi("session", "giro_" + giroId, giro);
  const tab = await chrome.tabs.create({url: await urlInserimento(portale), active: !!primo});
  const l = await lavori();
  l[tab.id] = {giro: giroId, portale, creato: Date.now(), avanzato: false};
  await salvaLavori(l);
  await aggiungiStorico({id: giroId + "-" + portale, portale, titolo: giro.scheda.titolo || `${giro.scheda.marca} ${giro.scheda.modello}`,
                         auto_id: giro.scheda.auto_id, quando: Date.now(), stato: "aperto"});
  // se il portale non risponde (pagina di accesso, modulo che non arriva), si va avanti lo stesso
  setTimeout(() => avanza(tab.id), PROSSIMA_DOPO_MS);
}

async function avanza(tabId) {
  const l = await lavori();
  const lav = l[tabId];
  if (!lav || lav.avanzato) return;
  lav.avanzato = true;
  await salvaLavori(l);
  await apriProssimo(lav.giro, false);
}

async function lavoroDi(tabId) {
  const l = await lavori();
  const lav = l[tabId];
  if (!lav) return null;
  if (lav.tipo === "togli" || lav.tipo === "prezzo") return lav;
  if (Date.now() - lav.creato > LAVORO_ORE * 3600e3) { delete l[tabId]; await salvaLavori(l); return null; }
  const giro = await leggi("session", "giro_" + lav.giro, null);
  return giro ? {...lav, giro} : null;
}

/* un annuncio pubblicato (o da togliere): link sul portale giusto, ricevuta per il gestionale di Skovo */
function annuncioPulito(a, origine) {
  if (!a || !SKOVO.portali[a.portale]) return null;
  let url, ritorno;
  try { url = new URL(String(a.url)).href; ritorno = new URL(String(a.ritorno || ""), origine).href; } catch (e) { return null; }
  if (SKOVO.portaleDi(url) !== a.portale || new URL(ritorno).origin !== origine) return null;
  return {url, portale: a.portale, auto_id: Number(a.auto_id) || 0, titolo: String(a.titolo || "").slice(0, 120),
          ritorno, firma: String(a.firma || "").slice(0, 64), scade: Number(a.scade) || 0};
}

/* ---------- storico (popup) ---------- */
async function aggiungiStorico(voce) {
  const st = await leggi("local", "storico", []);
  const i = st.findIndex(x => x.id === voce.id);
  if (i >= 0) st[i] = {...st[i], ...voce}; else st.unshift(voce);
  await scrivi("local", "storico", st.slice(0, STORICO_MAX));
}

/* ---------- ritorno al gestionale: compilato / pubblicato con il link ---------- */
async function avvisaGestionale(giro, portale, stato, url) {
  const r = giro.scheda.ritorno;
  if (!r || !r.url || !r.firme[portale]) return {ok: false, errore: "Ricevuta mancante: segna lo stato dal gestionale"};
  try {
    const res = await fetch(r.url, {method: "POST", credentials: "omit", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({portale, stato, url: url || undefined, firma: r.firme[portale], scade: r.scade})});
    if (!res.ok) {
      let msg = "Errore " + res.status;
      try { msg = (await res.json()).error || msg; } catch (e) {}
      return {ok: false, errore: msg};
    }
    return {ok: true};
  } catch (e) {
    return {ok: false, errore: "Skovo non risponde: segna lo stato dal gestionale"};
  }
}

/* ---------- foto: dal nostro server al modulo del portale ---------- */
function base64(buf) {
  const b = new Uint8Array(buf);
  let s = "";
  for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
  return btoa(s);
}
async function foto(giro, indice) {
  const f = giro.scheda.foto[indice];
  if (!f) return {ok: false, errore: "Foto non trovata"};
  try {
    const res = await fetch(f.url, {credentials: "omit"});
    const tipo = res.headers.get("content-type") || "";
    if (!res.ok || !tipo.startsWith("image/")) return {ok: false, errore: "Foto non scaricata"};
    const buf = await res.arrayBuffer();
    if (buf.byteLength > FOTO_MAX_BYTE) return {ok: false, errore: "Foto troppo grande"};
    return {ok: true, nome: f.nome, tipo, dati: base64(buf)};
  } catch (e) {
    return {ok: false, errore: "Foto non scaricata"};
  }
}

/* ---------- iniezione del compilatore nelle schede aperte per un portale ---------- */
function paginaAmmessa(portale, indirizzo) {
  if (SKOVO.portaleDi(indirizzo) === portale) return true;
  try { return SKOVO.origini_prova.includes(new URL(indirizzo).hostname); } catch (e) { return false; }
}
chrome.tabs.onUpdated.addListener(async (tabId, info, tab) => {
  if (info.status !== "complete") return;
  const lav = await lavoroDi(tabId);
  if (lav && lav.tipo === "prezzo") {
    // pagina fuori dal portale (accesso su un altro dominio, verifica...): ci pensa il commerciante
    if (!tab.url || !paginaAmmessa(lav.item.portale, tab.url)) {
      finisciPrezzo(tabId, "intervento", "il portale ha aperto una pagina fuori dall'annuncio (accesso o verifica?)");
      return;
    }
    try { await chrome.scripting.executeScript({target: {tabId}, files: ["config.js", "lib/ritmo.js", "lib/motore.js", "lib/prezzo.js"]}); } catch (e) {}
    return;
  }
  if (!lav || !tab.url || !paginaAmmessa(lav.tipo === "togli" ? lav.item.portale : lav.portale, tab.url)) return;
  if (lav.tipo === "togli") {
    try { await chrome.scripting.executeScript({target: {tabId}, files: ["config.js", "lib/motore.js", "lib/togli.js"]}); } catch (e) {}
    return;
  }
  try {
    await chrome.scripting.executeScript({target: {tabId}, files: [
      "config.js", "lib/accesso.js", "lib/motore.js", "lib/pannello.js", "lib/impara.js", "lib/valori.js",
      "adapters/" + lav.portale + ".js", "lib/avvio.js"]});
  } catch (e) { /* pagina non ammessa o chiusa */ }
});
chrome.tabs.onRemoved.addListener(async tabId => {
  const l = await lavori();
  if (l[tabId]) { delete l[tabId]; await salvaLavori(l); }
});

/* ---------- messaggi ---------- */
async function daSkovo(msg, origine) {
  if (!SKOVO.origineAmmessa(origine)) return {ok: false, errore: "Sito non ammesso"};
  if (msg.tipo === "ciao") {
    const r = {ok: true, ...(await ciao(origine, msg))};
    guardaPrezzi();                                  // il gestionale è aperto: si guarda subito se ci sono prezzi da cambiare
    guardaPortali();                                 // e se Jarvis ha qualcosa da pubblicare o togliere (Studio "Portali")
    return r;
  }
  if (msg.tipo === "togli") {
    const lista = (Array.isArray(msg.annunci) ? msg.annunci : []).map(a => annuncioPulito(a, origine)).filter(Boolean);
    if (!lista.length) return {ok: false, errore: "Nessun annuncio da togliere"};
    await accoda(lista);
    return {ok: true, n: lista.length};
  }
  if (msg.tipo === "compila") {
    const scheda = schedaPulita(msg.scheda, origine);
    if (!scheda) return {ok: false, errore: "Dati dell'auto non validi"};
    const portali = Array.isArray(msg.portali) ? msg.portali.map(String) : [String(msg.portale || "")];
    await scrivi("local", "collegamento", {origine, quando: Date.now()});
    return avviaGiro(scheda, portali, origine);
  }
  // 1.2.0: Studio aperto in questo Chrome dice "c'è un compito per Jarvis" (o STOP): niente attesa dei 30 secondi
  if (msg.tipo === "browser_via") return SkovoJarvis.attendi(true);
  if (msg.tipo === "browser_stop") return SkovoJarvis.ferma("Studio");
  // 1.4.0: Studio vede che Chrome non dà il permesso -> l'estensione apre la SUA pagina con un solo tasto «Consenti»
  if (msg.tipo === "apri_consenti") { await apriBenvenuto(true); return {ok: true}; }
  return {ok: false, errore: "Richiesta sconosciuta"};
}

async function daPortale(msg, tabId) {
  if (msg.tipo === "accesso") {                     // solo sì/no: entrato nel portale (nessun dato dell'account)
    const p = SKOVO.portali[msg.portale] ? msg.portale : null;
    if (!p || typeof msg.loggato !== "boolean") return {ok: false};
    const acc = await leggi("local", "accessi", {});
    acc[p] = {loggato: msg.loggato, quando: Date.now()};
    await scrivi("local", "accessi", acc);
    return {ok: true};
  }
  if (msg.tipo === "impara") {
    if (!SKOVO.portali[msg.portale] || typeof msg.selettore !== "string" || msg.selettore.length > 500) return {ok: false};
    const imp = await leggi("local", "imparati", {});
    imp[msg.portale] = {...(imp[msg.portale] || {}), [String(msg.chiave)]: msg.selettore};
    await scrivi("local", "imparati", imp);
    return {ok: true};
  }
  if (msg.tipo === "visto_annuncio" || msg.tipo === "eliminato_qui") return sentinella(msg, tabId);
  const lav = await lavoroDi(tabId);
  if (!lav) return {ok: false, nessuno: true};
  if (lav.tipo === "prezzo") return daPaginaPrezzo(msg, tabId, lav);
  if (lav.tipo === "togli") {
    if (msg.tipo === "lavoro") return {ok: true, tipo: "togli", portale: lav.item.portale, url: lav.item.url};
    if (msg.tipo === "togli_esito") { finisciTogli(tabId, !!msg.ok, String(msg.motivo || "")); return {ok: true}; }
    return {ok: false};
  }
  const id = lav.giro.id + "-" + lav.portale;
  if (msg.tipo === "lavoro") {
    const imp = await leggi("local", "imparati", {});
    const {ritorno, ...scheda} = lav.giro.scheda;            // la ricevuta resta qui, alla pagina non serve
    return {ok: true, tipo: "compila", portale: lav.portale, scheda, imparati: imp[lav.portale] || {}, pubblicato: !!lav.pubblicato,
            pubblica_da_sola: lav.giro.pubblica_da_sola === true};      // 1.4.3: il sì del titolare a Jarvis (Studio)
  }
  if (msg.tipo === "foto") return foto(lav.giro, Number(msg.indice));
  if (msg.tipo === "esito") {
    const c = msg.conteggi || {};
    await aggiungiStorico({id, compilati: c.compilati | 0, totale: c.totale | 0, mancanti: (msg.mancanti || []).slice(0, 30).map(String),
                           stato: lav.pubblicato ? "pubblicato" : (msg.mancanti || []).length ? "incompleto" : "compilato", quando: Date.now()});
    if (!c.totale || c.compilati !== c.totale || (msg.mancanti || []).length) {
      return {ok: true, incompleto: true};
    }
    if (!lav.segnato) {
      const l = await lavori();
      if (l[tabId]) { l[tabId].segnato = true; await salvaLavori(l); }
      avvisaGestionale(lav.giro, lav.portale, "compilato");
    }
    avanza(tabId);
    return {ok: true};
  }
  if (msg.tipo === "pubblicato") {
    if (lav.pubblicato) return {ok: true, gia: true};
    const r = await avvisaGestionale(lav.giro, lav.portale, "pubblicato", msg.url);
    const l = await lavori();
    if (l[tabId] && r.ok) { l[tabId].pubblicato = true; await salvaLavori(l); }
    const rit = lav.giro.scheda.ritorno;
    if (r.ok && msg.url && rit && rit.firme_togli[lav.portale]) {        // per riconoscerlo se un giorno lo togli tu
      const noti = await leggi("local", "annunci", {});
      const v = annuncioPulito({url: msg.url, portale: lav.portale, auto_id: lav.giro.scheda.auto_id, titolo: lav.giro.scheda.titolo,
                                ritorno: rit.url, firma: rit.firme_togli[lav.portale], scade: rit.scade_togli}, new URL(rit.url).origin);
      if (v) { noti[v.url] = v; await scrivi("local", "annunci", noti); }
    }
    await aggiungiStorico({id, stato: r.ok ? "pubblicato" : "compilato", url: msg.url || null, quando: Date.now()});
    return r;
  }
  if (msg.tipo === "fine") {
    const l = await lavori();
    delete l[tabId];
    await salvaLavori(l);
    return {ok: true};
  }
  return {ok: false};
}

chrome.runtime.onMessage.addListener((msg, sender, rispondi) => {
  // 1.4.0: dalla pagina «Consenti» (benvenuto.html) o dal popup: permesso dato o Jarvis riacceso -> si ricontrolla tutto
  if (msg && sender.id === chrome.runtime.id && msg.tipo === "ricontrolla" && !sender.tab?.url?.startsWith("http")) {
    controllaTutto("permesso").then(rispondi, () => rispondi({ok: false}));
    return true;
  }
  // 1.2.0: STOP di Jarvis dal popup (senza scheda) o dal riquadro "FERMA JARVIS" nelle pagine della sua finestra
  if (msg && sender.id === chrome.runtime.id && msg.tipo === "jarvis_stop") {
    SkovoJarvis.ferma(msg.da === "popup" ? "popup" : "pagina").then(rispondi, () => rispondi({ok: false}));
    return true;
  }
  if (!msg || sender.id !== chrome.runtime.id || !sender.tab) return false;
  const lavoro = msg.da === "ponte" ? daSkovo(msg, sender.origin || new URL(sender.url).origin) : daPortale(msg, sender.tab.id);
  lavoro.then(rispondi, e => rispondi({ok: false, errore: String(e && e.message || e)}));
  return true;                                             // risposta asincrona
});

/* Le pagine di Skovo possono anche parlare direttamente con l'estensione (externally_connectable, se conoscono il suo id). */
chrome.runtime.onMessageExternal.addListener((msg, sender, rispondi) => {
  if (!msg || !sender.url) return false;
  daSkovo(msg, sender.origin || new URL(sender.url).origin).then(rispondi, () => rispondi({ok: false}));
  return true;
});

/* ================================================================== vendita: togliere gli annunci
   Una coda sola (chrome.storage.session "togli"), un annuncio alla volta, in una scheda in secondo piano. */
async function accoda(lista) {
  const coda = await leggi("session", "togli", []);
  const recenti = await leggi("local", "tolti_recenti", {});
  for (const a of lista) {
    const k = a.auto_id + ":" + a.portale;
    if (coda.some(x => x.auto_id + ":" + x.portale === k)) continue;
    if (recenti[k] && Date.now() - recenti[k] < 30 * 60e3) continue;      // appena fatto: non si rifà
    coda.push({...a, stato: "in_coda"});
  }
  await scrivi("session", "togli", coda);
  prossimoTogli();
}

let togliInCorso = false;
async function prossimoTogli() {
  if (togliInCorso || prezzoInCorso) return;
  const coda = await leggi("session", "togli", []);
  const item = coda.find(x => x.stato === "in_coda");
  if (!item) return;
  togliInCorso = true;
  item.stato = "in_corso";
  await scrivi("session", "togli", coda);
  const tab = await chrome.tabs.create({url: item.url, active: false});
  const l = await lavori();
  l[tab.id] = {tipo: "togli", item, creato: Date.now()};
  await salvaLavori(l);
  setTimeout(() => finisciTogli(tab.id, false, "il portale non ha risposto in tempo"), TOGLI_MAX_MS);
}

async function finisciTogli(tabId, ok, motivo) {
  const l = await lavori();
  const lav = l[tabId];
  if (!lav || lav.tipo !== "togli") return;
  delete l[tabId];
  await salvaLavori(l);
  const it = lav.item;
  let esito = ok;
  if (ok) {                                                     // segnato "Tolto" nel gestionale
    try {
      const res = await fetch(it.ritorno, {method: "POST", credentials: "omit", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({portale: it.portale, stato: "tolto", firma: it.firma, scade: it.scade})});
      esito = res.ok;
      if (!res.ok) motivo = "il gestionale non ha accettato (" + res.status + ")";
    } catch (e) { esito = false; motivo = "Skovo non risponde"; }
    try { await chrome.tabs.remove(tabId); } catch (e) {}
  }                                                             // se non è riuscito la scheda resta aperta: si finisce a mano
  const recenti = await leggi("local", "tolti_recenti", {});
  recenti[it.auto_id + ":" + it.portale] = Date.now();
  await scrivi("local", "tolti_recenti", recenti);
  const noti = await leggi("local", "annunci", {});
  if (esito && noti[it.url]) { delete noti[it.url]; await scrivi("local", "annunci", noti); }
  const coda = await leggi("session", "togli", []);
  const voce = coda.find(x => x.auto_id === it.auto_id && x.portale === it.portale);
  if (voce) { voce.stato = esito ? "tolto" : "non_riuscito"; voce.motivo = motivo; }
  await aggiungiStorico({id: "togli-" + it.auto_id + "-" + it.portale, portale: it.portale, titolo: it.titolo, auto_id: it.auto_id,
                         stato: esito ? "tolto" : "da_togliere", url: it.url, quando: Date.now()});
  // finita l'auto (nessun suo annuncio ancora in coda): notifica
  const dellAuto = coda.filter(x => x.auto_id === it.auto_id);
  if (dellAuto.every(x => x.stato === "tolto" || x.stato === "non_riuscito")) {
    const nome = p => (SKOVO.portali[p] || {}).nome || p;
    const tolti = dellAuto.filter(x => x.stato === "tolto").map(x => nome(x.portale));
    const no = dellAuto.filter(x => x.stato === "non_riuscito").map(x => nome(x.portale));
    notifica(`${it.titolo || "Auto"} venduta: ` + (tolti.length ? "tolta da " + tolti.join(", ") : "nessun annuncio tolto"),
             no.length ? `Da togliere a mano: ${no.join(", ")} (link nel gestionale)` : "Tolta da tutti i portali");
    await scrivi("session", "togli", coda.filter(x => x.auto_id !== it.auto_id));
  } else {
    await scrivi("session", "togli", coda);
  }
  togliInCorso = false;
  prossimoTogli();
  prossimoPrezzo();
}

function notifica(titolo, testo) {
  try {
    chrome.notifications.create("skovo-" + Date.now(), {type: "basic", iconUrl: "icone/128.png", title: titolo.slice(0, 120),
                                                         message: testo.slice(0, 250), priority: 1});
  } catch (e) {}
}

/* coda preparata dal gestionale (annuncio sparito da un portale = togli dagli altri, dopo 10 minuti per annullare) */
async function guardaCoda() {
  // il service worker può essere stato fermato a metà: un annuncio "in corso" senza scheda aperta torna in coda
  if (!togliInCorso) {
    const coda = await leggi("session", "togli", []), l = await lavori();
    if (coda.some(x => x.stato === "in_corso") && !Object.values(l).some(x => x.tipo === "togli")) {
      coda.forEach(x => { if (x.stato === "in_corso") x.stato = "in_coda"; });
      await scrivi("session", "togli", coda);
      prossimoTogli();
    }
  }
  const ch = await leggi("local", "chiave", null);
  if (!ch || !SKOVO.origineAmmessa(ch.origine)) return;
  try {
    const res = await fetch(ch.origine + "/api/gestionale/estensione/coda?k=" + encodeURIComponent(ch.k), {credentials: "omit"});
    if (!res.ok) return;
    const lista = ((await res.json()).annunci || []).map(a => annuncioPulito(a, ch.origine)).filter(Boolean);
    if (lista.length) await accoda(lista);
  } catch (e) { /* Skovo non raggiungibile: si riprova al prossimo giro */ }
}
chrome.alarms.create("skovo-annunci", {periodInMinutes: 1, delayInMinutes: 1});
chrome.alarms.create("skovo-coda", {periodInMinutes: CODA_MIN, delayInMinutes: 1});
chrome.alarms.create("skovo-prezzi", {periodInMinutes: 1, delayInMinutes: 1});      // riprende dopo le pause (il service worker dorme)
chrome.alarms.create("skovo-jarvis", {periodInMinutes: 0.5, delayInMinutes: 0.5});   // 1.2.0: compiti di Jarvis (solo se acceso)
chrome.alarms.onAlarm.addListener(a => {
  if (a.name === "skovo-annunci") guardaPortali();
  if (a.name === "skovo-coda") { guardaCoda(); guardaPrezzi(); controllaTutto("giro"); }
  if (a.name === "skovo-prezzi") prossimoPrezzo();
  if (a.name === "skovo-jarvis") SkovoJarvis.attendi(false);
});
chrome.runtime.onStartup.addListener(() => { guardaCoda(); guardaPrezzi(); guardaPortali(); SkovoJarvis.attendi(false); controllaTutto("avvio"); });

/* 12/12 Studio "Portali": "metti la Golf su Subito" / "togli la Panda da AutoScout" detti a Jarvis. Skovo prepara la
   coda (/api/studio/portali/coda, stessa chiave): per pubblicare si apre il modulo del portale e si compila come dal
   gestionale; 1.4.3: se Skovo la manda con il sì del titolare a Jarvis (pubblica_da_sola) «Pubblica» lo preme
   l'estensione per QUELL'annuncio, altrimenti resta del commerciante (arriva una notifica); per togliere si usa la coda
   "togli" di sempre. Con la lettura si dice solo in quali portali sei entrato (sì/no), nessun dato dell'account. */
let portaliInCorso = false;
async function guardaPortali() {
  if (portaliInCorso) return;
  const ch = await leggi("local", "chiave", null);
  if (!ch || !SKOVO.origineAmmessa(ch.origine)) return;
  if (portaliInCorso) return;
  portaliInCorso = true;
  try {
    const acc = await leggi("local", "accessi", {});
    const quali = v => Object.keys(acc).filter(p => SKOVO.portali[p] && acc[p] && acc[p].loggato === v).join(",");
    const res = await fetch(ch.origine + "/api/studio/portali/coda?k=" + encodeURIComponent(ch.k) + "&v=" + encodeURIComponent(SKOVO.versione) +
                            "&entrato=" + encodeURIComponent(quali(true)) + "&fuori=" + encodeURIComponent(quali(false)), {credentials: "omit"});
    if (!res.ok) return;
    const d = await res.json();
    const togli = (Array.isArray(d.togli) ? d.togli : []).map(a => annuncioPulito(a, ch.origine)).filter(Boolean);
    if (togli.length) await accoda(togli);
    for (const v of (Array.isArray(d.pubblica) ? d.pubblica : []).slice(0, 3)) {
      const s = v && v.scheda;
      if (!s || typeof s !== "object") continue;
      // le foto arrivano con l'indirizzo relativo: si completano con il sito di Skovo che ha dato la chiave
      s.foto = (Array.isArray(s.foto) ? s.foto : []).map(f => { try { return {...f, url: new URL(String(f.url || ""), ch.origine).href}; } catch (e) { return null; } }).filter(Boolean);
      const scheda = schedaPulita(s, ch.origine);
      if (!scheda) continue;
      const daSola = v.pubblica_da_sola === true;
      const r = await avviaGiro(scheda, (Array.isArray(v.portali) ? v.portali : []).map(String), ch.origine, daSola);
      const dove = r && r.ok ? r.portali.map(p => (SKOVO.portali[p] || {}).nome || p).join(", ") : "";
      if (r && r.ok) notifica(`${scheda.titolo || "Auto"}: ${daSola ? "lo pubblico io" : "annuncio pronto"}`,
        daSola ? "Hai detto sì in Studio: compilo e premo io Pubblica su " + dove : "Controlla e premi tu Pubblica su " + dove);
    }
  } catch (e) { /* Skovo non raggiungibile: si riprova al prossimo giro */ }
  finally { portaliInCorso = false; }
}

/* il commerciante toglie lui un annuncio sul portale: se l'annuncio è uno dei suoi (pubblicato dal gestionale) e
   subito dopo compare la conferma di eliminazione nella stessa scheda, lo si dice al gestionale */
async function sentinella(msg, tabId) {
  const noti = await leggi("local", "annunci", {});
  const ultimi = await leggi("session", "visti", {});
  if (msg.tipo === "visto_annuncio") {
    const u = String(msg.url || "").split("#")[0];
    const a = noti[u] || Object.values(noti).find(x => u.startsWith(x.url.split("?")[0]));
    if (!a) return {ok: true, noto: false};
    ultimi[tabId] = {url: a.url, quando: Date.now()};
    await scrivi("session", "visti", ultimi);
    return {ok: true, noto: true};
  }
  const v = ultimi[tabId];
  const a = v && Date.now() - v.quando < 15 * 60e3 ? noti[v.url] : null;
  if (!a) return {ok: true, noto: false};
  delete ultimi[tabId];
  await scrivi("session", "visti", ultimi);
  try {
    const res = await fetch(a.ritorno, {method: "POST", credentials: "omit", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({portale: a.portale, stato: "tolto_sul_portale", firma: a.firma, scade: a.scade})});
    if (res.ok) {
      delete noti[a.url];
      await scrivi("local", "annunci", noti);
      notifica(`${a.titolo || "Auto"}: tolta da ${SKOVO.portali[a.portale].nome}`,
               "Se è venduta la tolgo anche dagli altri portali tra 10 minuti. Non era venduta? Annulla dal gestionale.");
      return {ok: true, noto: true, segnalato: true};
    }
  } catch (e) {}
  return {ok: false};
}

/* ================================================================== prezzo cambiato: aggiorna prezzo sui portali (12/12)
   Coda in chrome.storage.session "prezzi" ({auto_id, portale, url, prezzo, prezzo_prima, firma, scade, ritorno, stato}).
   Ritmi (lib/ritmo.js): un annuncio alla volta, pausa umana tra uno e l'altro ("prezzi_dopo"), tetto al giorno per
   portale ("prezzi_oggi" in local), mai dalle 22 alle 8 (ora di Roma). Il gestionale ricontrolla tutto a "inizio". */
const R = self.SkovoRitmo;
let prezzoInCorso = false;

function prezzoPulito(a, origine) {
  const base = annuncioPulito(a, origine);
  const prezzo = Number(a && a.prezzo), prima = Number(a && a.prezzo_prima);
  if (!base || !Number.isInteger(prezzo) || prezzo < 100 || !/^[0-9a-f]{32}$/.test(base.firma)) return null;
  return {...base, prezzo, prezzo_prima: Number.isInteger(prima) ? prima : null};
}

async function guardaPrezzi() {
  try {
    if ((await leggi("local", "prezzi_auto", true)) === false) return;      // spento dalle Opzioni
    if (!R.oraAmmessa(new Date())) return;
    const ch = await leggi("local", "chiave", null);
    if (!ch || !SKOVO.origineAmmessa(ch.origine)) return;
    const res = await fetch(ch.origine + "/api/gestionale/estensione/prezzi?k=" + encodeURIComponent(ch.k) + "&v=" + encodeURIComponent(SKOVO.versione),
                            {credentials: "omit"});
    if (!res.ok) return;
    const lista = ((await res.json()).annunci || []).map(a => prezzoPulito(a, ch.origine)).filter(Boolean);
    await accodaPrezzi(lista);
  } catch (e) { /* Skovo non raggiungibile: al prossimo giro */ }
}

async function accodaPrezzi(lista) {
  let coda = await leggi("session", "prezzi", []);
  // le voci finite da più di un'ora escono (se il gestionale le ridà, si rifanno)
  coda = coda.filter(x => ["in_coda", "in_corso"].includes(x.stato) || Date.now() - (x.finito || 0) < 3600e3);
  for (const a of lista) {
    const i = coda.findIndex(x => x.auto_id === a.auto_id && x.portale === a.portale);
    if (i >= 0) {
      const x = coda[i];
      if (x.stato === "in_corso") continue;
      if (x.prezzo === a.prezzo && x.stato !== "in_coda" && Date.now() - (x.finito || 0) < 3600e3) continue;
      coda[i] = {...a, stato: "in_coda"};
    } else {
      coda.push({...a, stato: "in_coda"});
    }
  }
  await scrivi("session", "prezzi", coda.slice(-100));
  prossimoPrezzo();
}

async function inviaEsito(it, esito, extra) {
  try {
    const res = await fetch(it.ritorno, {method: "POST", credentials: "omit", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({auto_id: it.auto_id, portale: it.portale, prezzo: it.prezzo, firma: it.firma, scade: it.scade, esito, ...(extra || {})})});
    let d = {};
    try { d = await res.json(); } catch (e) {}
    return {ok: res.ok, status: res.status, dati: d, errore: d.error || ("Errore " + res.status)};
  } catch (e) {
    return {ok: false, status: 0, errore: "Skovo non risponde"};
  }
}

async function prossimoPrezzo() {
  if (prezzoInCorso || togliInCorso) return;
  if (!R.oraAmmessa(new Date())) return;
  if (Date.now() < await leggi("session", "prezzi_dopo", 0)) return;
  if ((await leggi("local", "prezzi_auto", true)) === false) return;
  const coda = await leggi("session", "prezzi", []);
  const conteggi = await leggi("local", "prezzi_oggi", null);
  const item = coda.find(x => x.stato === "in_coda" && SKOVO.portali[x.portale] && SKOVO.portali[x.portale].prezzo &&
                              !R.tettoRaggiunto(conteggi, x.portale, new Date(), SKOVO.portali[x.portale].prezzo.tetto));
  if (!item) return;
  prezzoInCorso = true;
  item.stato = "in_corso";
  await scrivi("session", "prezzi", coda);
  const r = await inviaEsito(item, "inizio");
  if (!r.ok) {                                    // il gestionale dice di no (orario, tetto, prezzo cambiato, già fatto...)
    item.stato = "saltato"; item.motivo = r.errore; item.finito = Date.now();
    if (r.status === 429) {                       // tetto del portale: per oggi basta anche qui
      const c = R.conta(conteggi, item.portale, new Date());
      c.n[item.portale] = Math.max(c.n[item.portale], SKOVO.portali[item.portale].prezzo.tetto);
      await scrivi("local", "prezzi_oggi", c);
    }
    await scrivi("session", "prezzi", coda);
    prezzoInCorso = false;
    setTimeout(prossimoPrezzo, 3000);
    return;
  }
  await scrivi("local", "prezzi_oggi", R.conta(conteggi, item.portale, new Date()));
  const conf = SKOVO.portali[item.portale].prezzo;
  const modifica = R.urlModifica(conf, item.url);
  const url = modifica && SKOVO.portaleDi(modifica) === item.portale ? modifica : item.url;
  const tab = await chrome.tabs.create({url, active: false});
  const l = await lavori();
  const prima = r.dati && Number.isInteger(r.dati.prezzo_prima) ? r.dati.prezzo_prima : item.prezzo_prima;
  l[tab.id] = {tipo: "prezzo", item: {...item, prezzo_prima: prima}, creato: Date.now(), fase: "apri", passi: 0};
  await salvaLavori(l);
  setTimeout(() => finisciPrezzo(tab.id, "errore", "il portale non ha risposto in tempo"), PREZZO_MAX_MS);
}

async function daPaginaPrezzo(msg, tabId, lav) {
  if (msg.tipo === "lavoro") {
    const imp = await leggi("local", "imparati", {});
    const it = lav.item;
    return {ok: true, tipo: "prezzo", portale: it.portale, url: it.url, prezzo: it.prezzo, prezzo_prima: it.prezzo_prima,
            fase: lav.fase, passi: lav.passi, imparato: (imp[it.portale] || {}).prezzo || null};
  }
  if (msg.tipo === "prezzo_passo") {
    const l = await lavori();
    if (!l[tabId] || l[tabId].tipo !== "prezzo") return {ok: false};
    if (msg.fase === "modifica") l[tabId].passi = (l[tabId].passi || 0) + 1;
    if (msg.fase === "salvato") l[tabId].fase = "salvato";
    await salvaLavori(l);
    return {ok: true};
  }
  if (msg.tipo === "prezzo_esito") {
    const e = ["aggiornato", "errore", "intervento"].includes(msg.esito) ? msg.esito : "errore";
    const visto = Number.isInteger(msg.visto) ? msg.visto : null;
    finisciPrezzo(tabId, e, String(msg.motivo || "").slice(0, 200), visto);
    return {ok: true};
  }
  return {ok: false};
}

async function finisciPrezzo(tabId, esito, motivo, visto) {
  const l = await lavori();
  const lav = l[tabId];
  if (!lav || lav.tipo !== "prezzo") return;
  delete l[tabId];
  await salvaLavori(l);
  const it = lav.item;
  const r = await inviaEsito(it, esito, {motivo: motivo || undefined, visto: visto == null ? undefined : visto});
  const stato = !r.ok ? "non_segnato" : esito === "aggiornato" ? "aggiornato" : esito === "intervento" ? "a_mano" : "errore";
  const nome = (SKOVO.portali[it.portale] || {}).nome || it.portale;
  if (esito === "intervento") {
    // la scheda resta aperta: il commerciante risolve (captcha, accesso) e poi preme "Riprova" nel gestionale
    notifica(`${it.titolo || "Auto"}: prezzo da aggiornare a mano su ${nome}`, motivo || "Serve il tuo intervento");
  } else {
    try { await chrome.tabs.remove(tabId); } catch (e) {}
  }
  const coda = await leggi("session", "prezzi", []);
  const voce = coda.find(x => x.auto_id === it.auto_id && x.portale === it.portale);
  if (voce) { voce.stato = stato; voce.motivo = motivo; voce.finito = Date.now(); }
  await scrivi("session", "prezzi", coda);
  await aggiungiStorico({id: "prezzo-" + it.auto_id + "-" + it.portale, portale: it.portale, titolo: it.titolo, auto_id: it.auto_id,
                         stato: esito === "aggiornato" && r.ok ? "prezzo_aggiornato" : esito === "intervento" ? "prezzo_a_mano" : "prezzo_errore",
                         prezzo: it.prezzo, motivo: motivo || "", url: it.url, quando: Date.now()});
  // pausa "umana" prima del prossimo annuncio (riprende anche dall'allarme di 1 minuto se il service worker dorme)
  const pausa = R.pausaUmana();
  await scrivi("session", "prezzi_dopo", Date.now() + pausa);
  prezzoInCorso = false;
  prossimoTogli();
  setTimeout(prossimoPrezzo, pausa + 500);
}

/* ================================================================== 1.4.0 «zero passi» (13/12)
   Dopo l'installazione il salone non deve fare altro:
   - permesso: <all_urls> è tra gli host_permissions OBBLIGATORI, Chrome lo chiede una volta sola all'installazione
     («Aggiungi estensione»). Se il salone (o Chrome) l'ha tolto da «Accesso ai siti», qui ce ne accorgiamo
     (chrome.permissions.contains): badge rosso «!», e una volta (all'installazione/aggiornamento, poi al massimo ogni
     12 ore) si apre benvenuto.html con UN tasto «Consenti» (chrome.permissions.request vuole il clic di una persona);
   - collegamento: il ponte (ponte.js) sulle pagine di Skovo prende da solo la chiave del salone se in quel Chrome si è
     già entrati in Skovo (vedi ponte.js); le schede di Skovo già aperte prima dell'installazione ricevono il ponte
     subito (niente «ricarica la pagina»). Se non si è mai entrati, benvenuto.html mostra una volta «Entra in Skovo»;
   - battito: SkovoJarvis.attendi chiede i compiti ogni 30 s anche senza Studio aperto (e, se Jarvis è spento o manca il
     permesso, lo dice a Skovo con j=0 / p=0: così Jarvis sa cosa rispondere invece di «non la vedo»). */
const BENVENUTO_OGNI_MS = 12 * 3600e3;
async function permessi() {
  const c = async o => { try { return await chrome.permissions.contains({origins: o}); } catch (e) { return false; } };
  return {skovo: await c(SKOVO.permessi_skovo), tutti: await c(SKOVO.permessi_tutti)};
}
async function salvaChiave(origine, k, salone) {
  const prima = await leggi("local", "chiave", null);
  const nome = String(salone || (prima && prima.k.split(".")[0] === k.split(".")[0] ? prima.salone || "" : "")).slice(0, 80);
  await scrivi("local", "chiave", {origine, k, salone: nome, quando: Date.now()});
  if (!prima || prima.k.split(".")[0] !== k.split(".")[0] || prima.origine !== origine) {
    notifica("Estensione collegata ✓", (nome ? nome + ": " : "") + "Skovo e Jarvis lavorano in questo Chrome. Non devi fare altro.");
    SkovoJarvis.attendi(false);                    // primo battito subito: Studio vede «Estensione collegata ✓»
  }
}
function badgePermessi(p) {
  try {
    if (!p.tutti) { chrome.action.setBadgeText({text: "!"}); chrome.action.setBadgeBackgroundColor({color: "#b3261e"}); }
    else chrome.action.getBadgeText({}).then(t => { if (t === "!") chrome.action.setBadgeText({text: ""}); }, () => {});
  } catch (e) {}
}
/* il ponte nelle schede di Skovo già aperte (un content script entra solo nelle pagine caricate dopo l'installazione) */
async function iniettaPonte() {
  let tabs = [];
  try { tabs = await chrome.tabs.query({url: SKOVO.origini.map(o => o + "/*")}); } catch (e) {}
  for (const t of tabs) { try { await chrome.scripting.executeScript({target: {tabId: t.id}, files: ["ponte.js"]}); } catch (e) {} }
  return tabs.length;
}
async function apriBenvenuto(forza) {
  const ultima = await leggi("local", "benvenuto_aperto", 0);
  if (!forza && Date.now() - ultima < BENVENUTO_OGNI_MS) return false;
  await scrivi("local", "benvenuto_aperto", Date.now());
  const url = chrome.runtime.getURL("benvenuto.html");
  try {
    const gia = await chrome.tabs.query({url});
    if (gia.length) { await chrome.tabs.update(gia[0].id, {active: true}); return true; }
  } catch (e) {}
  try { await chrome.tabs.create({url, active: true}); } catch (e) { return false; }
  return true;
}
/* motivo: install | update | avvio | giro | permesso */
async function controllaTutto(motivo) {
  try { return await controlla(motivo); } catch (e) { return {ok: false, errore: String(e && e.message || e)}; }
}
async function controlla(motivo) {
  const p = await permessi();
  await scrivi("local", "permessi", {...p, quando: Date.now()});
  badgePermessi(p);
  if (p.skovo) await iniettaPonte();
  if (motivo === "install") await new Promise(r => setTimeout(r, 5000));   // il ponte nelle schede aperte si collega da solo
  const ch = await leggi("local", "chiave", null);
  let aperta = false;
  if (!p.tutti) aperta = await apriBenvenuto(motivo === "install" || motivo === "update");
  else if (!ch && motivo === "install") aperta = await apriBenvenuto(true);       // «Entra in Skovo»: una volta sola
  if (motivo === "permesso" || motivo === "install" || motivo === "update") SkovoJarvis.attendi(false);
  return {ok: true, permessi: p, collegata: !!ch, salone: ch ? ch.salone || "" : "", benvenuto: aperta};
}
try {
  chrome.runtime.onInstalled.addListener(d => {
    const r = d && d.reason;
    controllaTutto(r === "install" ? "install" : r === "update" ? "update" : "giro");
  });
} catch (e) { /* chrome finto delle prove vecchie */ }
try { chrome.permissions.onAdded.addListener(() => controllaTutto("permesso")); chrome.permissions.onRemoved.addListener(() => controllaTutto("giro")); } catch (e) {}
