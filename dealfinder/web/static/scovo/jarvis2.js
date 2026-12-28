/* Jarvis 2, la pagina (docs/jarvis2.md). Qui non si pensa e non si decide: si manda la frase, si mostra quello che arriva, si legge ad alta voce.

   IL GIRO, uguale per chi parla e per chi scrive: frase -> chiedi() -> /j2/scrivi in streaming -> strumento (cosa sta facendo), carta (la scheda,
   subito), testo (una frase per volta, a voce si legge appena arriva), fine. A voce la frase la trascrive OpenAI Realtime, che fa solo da orecchio.

   COME È FATTA
   - S è tutto quello che si sa. vai(stato) è l'UNICO modo di cambiare stato; disegna() è l'UNICA che scrive sullo schermo, e lo fa sempre
     per intero partendo da S. Nessuno guarda la pagina per capire cosa sta succedendo, e nessuno la aggiusta dopo.
   - Gli stati: riposo, collego, ascolta, pensa, parla, errore. PASSAGGI dice quali si possono seguire; gli altri si rifiutano e si annotano
     (Jarvis2.rifiutati). Ogni passaggio finisce in Jarvis2.storia. Ogni stato che aspetta qualcuno ha una scadenza sola (SCADE), messa da vai().
   - V è l'orecchio (WebRTC). V.giro cambia ogni volta che si apre o si chiude: chi torna tardi se ne accorge e si ferma.
   - B è la bocca: le frasi da leggere, in fila. S.scritto è la richiesta in corso: una sola, l'ultima.
   - Il risultato si vede sempre e solo nella scheda: la pagina non si cambia mai da sola. I collegamenti si aprono a parte, con un tocco.
   - M è la bocca dal vivo (27/12): il modello vocale dice le frasi di Claude così come sono. Se non c'è, legge B.
   - La voce tutto-in-uno (sessione tipo «unico») resta in fondo, per confronto: parte solo se la accende il server. */
(() => {
"use strict";
const $ = id => document.getElementById(id), radice = $("j2");
/* il simulatore per i video (jarvis2_sim_*.js) usa questa stessa pagina: con SIM non parte nessuna richiesta al server. Nel Jarvis vero è sempre null */
const SIM = window.J2SIM || null;
const PASSAGGI = {
  riposo: ["riposo", "collego", "pensa", "errore"],
  collego: ["collego", "ascolta", "riposo", "errore"],
  ascolta: ["ascolta", "pensa", "parla", "riposo", "errore"],
  pensa: ["pensa", "ascolta", "parla", "riposo", "errore"],
  parla: ["parla", "ascolta", "pensa", "riposo", "errore"],
  errore: ["errore", "collego", "pensa", "riposo"]};
const SCADE = {collego: 15000, ascolta: 25000, pensa: 20000, parla: 60000};
const FRASI = {riposo: "Dimmi cosa ti serve", collego: "Dimmi cosa ti serve", ascolta: "Dimmi pure", pensa: "Un attimo", parla: "Ecco", errore: "Qualcosa non va: riprova"};
const ETICHETTE = {riposo: "Tocca e parla", collego: "Un secondo…", ascolta: "Ti ascolto", pensa: "Ci penso…", parla: "Tocca per fermarmi", errore: "Riprova"};
const AZIONE_TASTO = {riposo: "Parla con Jarvis", collego: "Annulla il collegamento", ascolta: "Smetti di ascoltare", pensa: "Ferma Jarvis", parla: "Interrompi Jarvis", errore: "Riprova a parlare con Jarvis"};
const VISO = {ascolta: "ascolto", pensa: "pensa", parla: "parla"};      /* i nomi che conosce la sfera (studio_nuovo_sfera.js). 28/12: mentre si collega resta calma, come a riposo */
const RIPRESA = 10 * 60000, DOPPIO = 600, SONDA = 3000, MUTO = 25000, PAUSA = 2500;

const S = {stato: "riposo", frase: "", luiParla: false, muto: false, carta: null, conferma: null, idCarta: 0, premuto: "", scrivo: false, nome: "Jarvis", basso: false,
  tocco: -1e9, riprendi: 0, scritto: "", lavori: new Set(), pronti: [], tScade: 0, tLavori: 0, guastiLavori: 0,
  orfani: new Set(), fallita: null, muta: false, file: []};      /* orfani: richieste lasciate a metà perché ha parlato d'altro; fallita: quella che la rete ha interrotto; muta: credito della voce finito; file: foto e PDF per la prossima frase */
const storia = [], rifiutati = [];
const nuovoId = p => p + "-" + (window.crypto && crypto.randomUUID ? crypto.randomUUID() : Date.now().toString(36) + Math.random().toString(36).slice(2));
const breve = (t, n) => { t = String(t == null ? "" : t).replace(/\s+/g, " ").trim(); return t.length > n ? t.slice(0, n - 1) + "…" : t; };

/* ================= lo stato ================= */
/* o: frase (quella da leggere; "" = quella di sempre), coda (il suono è appena finito: il microfono aspetta un attimo), luiParla (il titolare sta parlando), scade (ms, al posto di SCADE), perche (per la storia) */
function vai(stato, o = {}) {
  const da = S.stato;
  if (!PASSAGGI[stato] || !PASSAGGI[da].includes(stato)) { rifiutati.push({da, a: stato, perche: o.perche || "", t: Date.now()}); if (rifiutati.length > 50) rifiutati.shift(); return false; }
  S.stato = stato; S.luiParla = stato === "ascolta" && !!o.luiParla; if ("frase" in o) S.frase = o.frase || "";
  storia.push({da, a: stato, perche: o.perche || "", t: Date.now()}); if (storia.length > 200) storia.shift();
  clearTimeout(S.tScade); S.tScade = SCADE[stato] ? setTimeout(scaduto, o.scade || SCADE[stato], stato) : 0;
  microfono(!!o.coda); veglia(); disegna();
  if (!S.luiParla) { for (const libera of B.liberi.splice(0)) libera(); if (M.coda.length) queueMicrotask(dilla); }      /* le frasi tenute mentre parlava lui */
  if (S.pronti.length || V.daDire) queueMicrotask(avanti);
  return true;
}
function scaduto(stato) {
  if (S.stato !== stato) return;
  if (stato === "collego") return cade("errore", "Non riesco a collegarmi: riprova o scrivimi.", "scaduto");
  if (stato === "ascolta") { chiudiVoce(); return vai("riposo", {frase: "Sono qui quando vuoi.", perche: "silenzio"}); }
  if (viva()) { fermaRisposta(); V.turno = turno(); return vai("ascolta", stato === "parla" ? {perche: "scaduto"} : {frase: "Non ho sentito bene: ripeti.", perche: "scaduto"}); }
  fermaRisposta(); S.premuto = ""; vai("errore", {frase: S.premuto || !S.scritto ? "Ci sta mettendo troppo: riprova." : "Ci mette più del solito: il risultato arriva qui.", perche: "scaduto"});
}
/* la connessione è caduta o non parte: si torna fermi, con la frase e il tasto */
function cade(stato, frase, perche) { chiudiVoce(); vai(stato, {frase, perche}); }

/* ================= lo schermo ================= */
function el(nome, classe, testo) { const e = document.createElement(nome); if (classe) e.className = classe; if (testo != null) e.textContent = testo; return e; }
function disegna() {
  const conferma = !!S.conferma, d = radice.dataset, frase = S.muto ? "Il telefono sta usando il microfono" : S.frase || (S.luiParla ? "Ti ascolto" : FRASI[S.stato]);
  d.stato = S.stato; d.scheda = S.carta ? "si" : "no"; d.scrivo = S.scrivo ? "si" : "no"; d.basso = S.basso ? "si" : "no";
  const viso = conferma && ["riposo", "ascolta"].includes(S.stato) && !S.luiParla ? "conferma" : VISO[S.stato] || "";
  if (document.body.dataset.nxj !== viso) document.body.dataset.nxj = viso;
  $("j2-nome").textContent = S.nome;
  const f = $("j2-frase"); if (f.textContent !== frase || !f.firstElementChild) f.replaceChildren(el("span", "", frase));
  f.dataset.lunga = frase.length > 105 ? "2" : frase.length > 52 ? "1" : "0"; f.title = frase.length > 105 ? frase : "";
  $("j2-etichetta").textContent = S.muto ? "Microfono occupato" : S.luiParla ? "Ti sento" : S.muta && S.stato === "ascolta" ? "Ti ascolto e ti rispondo scritto" : ETICHETTE[S.stato];
  for (const id of ["j2-mic", "j2-sfera"]) $(id).setAttribute("aria-label", AZIONE_TASTO[S.stato]);
  $("j2-comandi").hidden = S.scrivo; $("j2-campo").hidden = !S.scrivo;
  allegati(); carta(); passo();
}
/* un indirizzo che arriva dal server si apre solo se è di un tipo conosciuto */
function indirizzo(u) { u = String(u || "").trim(); if (/^(?:tel:|mailto:)/i.test(u)) return u; try { const x = new URL(u, location.origin); return u && /^https?:$/.test(x.protocol) ? x.href : ""; } catch (e) { return ""; } }
const svg = p => { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), q = document.createElementNS("http://www.w3.org/2000/svg", "path"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); q.setAttribute("d", p); s.append(q); return s; };
let disegnata = null;
function carta() {
  const casa = $("j2-carta"), c = S.carta;
  if (disegnata !== c) {      /* solo quando cambia davvero: se no perderebbe il punto dove si è scorso */
    const nuova = !disegnata || !c || disegnata.id !== c.id; disegnata = c; casa.hidden = !c; if (nuova) casa.scrollTop = 0; casa.replaceChildren(); if (!c) return;
    casa.dataset.tipo = c.tipo; if (nuova) { casa.style.animation = "none"; void casa.offsetWidth; casa.style.animation = ""; }
    const testa = el("div", "j2-c-testa" + (c.grande ? " piccola" : "")); testa.append(el("h1", "", c.titolo));
    if (!S.conferma) { const x = el("button", "j2-c-x"); x.type = "button"; x.setAttribute("aria-label", "Chiudi la scheda"); x.append(svg("M6 6l12 12M18 6L6 18")); x.addEventListener("click", chiudiCarta); testa.append(x); }
    casa.append(testa); if (c.grande) casa.append(grande(c.grande, !c.tutte)); if (SIM && c.corpo) casa.append(c.corpo);
    const righe = c.righe.filter((r, i) => !c.grande || c.grande.togli !== i), poche = c.tutte || c.intera || righe.length <= RIGHE + 1 ? righe : righe.slice(0, RIGHE);
    if (righe.length) { const u = el("ul", "j2-righe"); for (const r of poche) u.append(riga(r));
      if (poche.length < righe.length) { const li = el("li", "j2-riga"), b = el("button", "j2-altre", `Mostra le altre ${righe.length - poche.length}`); b.type = "button"; b.addEventListener("click", () => { const y = casa.scrollTop; S.carta = {...S.carta, tutte: true}; disegna(); casa.scrollTop = y; }); li.append(b); u.append(li); }
      casa.append(u); }
    if (c.tasti.length) { const t = el("div", "j2-tasti"); t.dataset.n = Math.min(3, c.tasti.length); c.tasti.forEach((x, i) => { const b = el("button", x.classe || (c.scelta ? "" : i ? "leggero" : "primo"), x.testo); b.type = "button"; b.addEventListener("click", () => premi(x, c.id + "-" + i)); t.append(b); }); casa.append(t); }
  }
  casa.querySelectorAll(".j2-tasti button").forEach(b => { b.disabled = !!S.premuto; });
}
/* --- il dato grande in cima alla scheda: un numero che sale, un orologio che si mette all'ora, una spunta che si disegna --- */
const RIGHE = 3, CALMO = matchMedia("(prefers-reduced-motion: reduce)");
const NUM = /-?\d{1,3}(?:\.\d{3})+(?:,\d+)?|-?\d+(?:,\d+)?/, leggiNum = t => { const m = NUM.exec(t); return m ? Number(m[0].replace(/\./g, "").replace(",", ".")) : NaN; };
const soloNumero = t => /^(?:-?[\d.]+(?:,\d+)?(?:\s*(?:€|euro|%|km))?|\d+ su \d+)$/i.test(t), euro = t => t.replace(/(\d)\s*euro\b/gi, "$1 €");
/* «domani alle 9 e 30», «9:30» -> l'ora e il giorno */
function orario(t) { const m = /^(?:(.*?)\s*\balle\s+(\d{1,2})(?:\s*(?:e|:|\.)\s*(\d{1,2}))?|(\d{1,2})[:.](\d{2}))$/i.exec(t); if (!m) return null; const h = +(m[2] || m[4]), min = +(m[3] || m[5] || 0); return h < 24 && min < 60 ? {h, min, giorno: m[1] || ""} : null; }
const ore = o => o.h + ":" + String(o.min).padStart(2, "0");
const FATTO = /^(?:tolt[oa]|fatto|mandat[oa]|salvat[oa]|segnat[oa]|spostat[oa]|annullat[oa]|cambiat[oa]|pubblicat[oa]|vendut[oa]|ti avviso io|riparto|fermo)\b/i;
/* quale dato merita di essere enorme: lo può dire il server (carta.grande = {tipo: numero|ora|spunta, valore, da, sotto}); se no si ricava dalle righe */
function scegliGrande(c, dati, conferma) {
  const g = c.grande; if (g && typeof g === "object" && /^(?:numero|ora|spunta)$/.test(g.tipo)) { const o = g.tipo === "ora" && orario(testo(g.valore)); if (g.tipo !== "ora" || o) return {tipo: g.tipo, valore: o ? ore(o) : euro(testo(g.valore)), da: Number(g.da) || 0, sotto: [o && o.giorno, testo(g.sotto)].filter(Boolean).join(" · "), ora: o, togli: -1}; }
  if (conferma || c.scelta || c.tipo === "errore" || c.tipo === "cliente") return null;
  const r = c.righe, i0 = r.findIndex(x => x.valore), prima = r[0], togli = i => r[i].link || r[i].foto ? -1 : i, chi = x => [x.testo, x.sotto].filter(Boolean).join(" · "), o = prima && orario(prima.valore);
  if (o) return {tipo: "ora", ora: o, valore: ore(o), sotto: [o.giorno, chi(prima)].filter(Boolean).join(" · "), togli: togli(0)};
  if ((c.tipo === "messaggio" && dati.mandato !== false && prima && !prima.link) || FATTO.test(c.titolo)) return {tipo: "spunta", valore: prima ? prima.testo : c.titolo, sotto: prima ? [prima.sotto, prima.valore].filter(Boolean).join(" · ") : "", togli: prima ? togli(0) : -1};
  const n = Number(dati.totale) || (r.length > 1 ? r.length : 0);
  if ((c.tipo === "lista" || c.tipo === "auto") && r.length > 1 && n) return {tipo: "numero", valore: String(n), da: 0, sotto: "", togli: -1};
  const tot = r.findIndex(x => /^totale\b/i.test(x.testo) && soloNumero(x.valore)), i = tot >= 0 ? tot : i0;
  if (i >= 0 && soloNumero(r[i].valore)) { const x = r[i], era = /\bprima\b/i.test(x.sotto) ? leggiNum(x.sotto) : 0; return {tipo: "numero", valore: x.valore, da: era || 0, sotto: chi(x), togli: togli(i)}; }
  return null;
}
const forma = (tag, a) => { const e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const k in a) e.setAttribute(k, a[k]); return e; };
function grande(g, entra) {
  const casa = el("div", "j2-g"), si = entra && !CALMO.matches, scritte = el("div", "j2-g-t"), v = el("strong", "", g.valore); casa.dataset.g = g.tipo;
  if (g.tipo !== "numero") {
    const s = forma("svg", {viewBox: "0 0 48 48", "aria-hidden": "true", class: si ? "entra" : ""}); s.append(forma("circle", {cx: 24, cy: 24, r: 21, pathLength: 1}));
    if (g.tipo === "spunta") s.append(forma("path", {d: "M15 24.500l6.500 6.500L33.500 18", pathLength: 1, class: "segno"}));
    else for (const [cl, y, gradi] of [["ore", 14, g.ora.h % 12 * 30 + g.ora.min / 2], ["minuti", 9, g.ora.min * 6]]) { const l = forma("line", {x1: 24, y1: 24, x2: 24, y2: y, class: cl}); l.style.setProperty("--a", gradi + "deg"); s.append(l); }
    casa.append(s);
  }
  v.dataset.l = g.valore.length > 26 ? 3 : g.valore.length > 9 ? 2 : g.valore.length > 6 ? 1 : 0; scritte.append(v); if (g.sotto) scritte.append(el("span", "", g.sotto)); casa.append(scritte);
  if (g.tipo === "numero" && si) sali(v, g.valore, g.da || 0); return casa;
}
/* il numero sale (o scende, se è un prezzo cambiato) fino al valore vero, che per chi usa la lettura dello schermo c'è subito */
function sali(e, finale, da) {
  const a = leggiNum(finale); if (!isFinite(a) || a === da) return; const dec = (/,(\d+)/.exec(NUM.exec(finale)[0]) || ["", ""])[1].length, t0 = performance.now(); e.setAttribute("aria-label", finale);
  const f = t => { const k = Math.min(1, Math.max(0, (t - t0) / 750)), q = 1 - Math.pow(1 - k, 4); e.textContent = k < 1 ? finale.replace(NUM, () => (da + (a - da) * q).toLocaleString("it-IT", {minimumFractionDigits: dec, maximumFractionDigits: dec, useGrouping: "always"})) : finale; if (k < 1 && e.isConnected) requestAnimationFrame(f); };
  e.textContent = finale.replace(NUM, da.toLocaleString("it-IT", {maximumFractionDigits: dec, useGrouping: "always"})); requestAnimationFrame(f);
}
function riga(r) {
  const li = el("li", "j2-riga"), dove = indirizzo(r.link), q = el(dove ? "a" : "div", dove ? "j2-l" : "");
  if (dove) { q.href = dove; if (/^http/.test(dove)) { q.target = "_blank"; q.rel = "noopener"; } }      /* sempre a parte: la conversazione resta qui */
  const foto = r.foto && (SIM ? SIM.foto(r.foto) : indirizzo(r.foto)); if (foto && (SIM || /^http/.test(foto))) { const i = el("img", "j2-foto"); i.alt = ""; i.decoding = "async"; i.addEventListener("error", () => i.remove(), {once: true}); i.src = foto; q.append(i); }
  const t = el("div", "j2-t"); t.append(el("b", "", r.testo)); if (r.sotto) t.append(el("small", "", r.sotto)); q.append(t);
  if (r.valore !== "") q.append(el("span", "j2-v", r.valore)); li.append(q); return li;
}
/* i link dei documenti durano mezz'ora: finché la scheda è aperta si rinnovano, così il tocco apre sempre (un link chiesto DOPO il tocco iPhone lo blocca) */
let tDoc = 0;
async function rinnovaDocumenti() {
  clearTimeout(tDoc); const righe = S.carta && !SIM ? S.carta.righe.filter(r => /^\/documento\//.test(r.link)) : []; if (!righe.length) return;
  if (!document.hidden) await Promise.all(righe.map(async r => { const prima = r.link, d = await api(J2 + "documento", {link: prima}).catch(() => ({})), dopo = testo(d.link); if (!/^\/documento\//.test(dopo)) return;
    r.link = dopo; for (const a of document.querySelectorAll("#j2-carta a.j2-l")) if (a.getAttribute("href") === indirizzo(prima)) a.href = indirizzo(dopo); }));
  clearTimeout(tDoc); tDoc = setTimeout(rinnovaDocumenti, 10 * 60000);
}
const testo = x => x == null ? "" : typeof x === "object" ? "" : String(x), elenco = x => Array.isArray(x) ? x.filter(y => y && typeof y === "object") : [];
/* il risultato del server diventa la scheda: sempre l'ultimo, uno per volta. Un sì da dare ha i suoi due tasti anche se la scheda non li porta */
function mostra(r) {
  const c = r.carta && typeof r.carta === "object" ? r.carta : null, conf = r.conferma && r.conferma.id != null ? {id: r.conferma.id, cosa: testo(r.conferma.cosa)} : null;
  S.conferma = conf; S.carta = null;
  if (c || conf) {
    S.carta = {id: r.giro || nuovoId("carta"), tipo: conf ? "conferma" : testo((c || {}).tipo) || "lista", titolo: testo((c || {}).titolo) || (conf ? "Confermi?" : "Ecco"),
      righe: elenco((c || {}).righe).map(x => ({testo: euro(testo(x.testo)), sotto: euro(testo(x.sotto)), valore: euro(testo(x.valore)), foto: testo(x.foto), link: testo(x.link)})),
      tasti: conf ? [{testo: "Sì", classe: "si", nome: "conferma", argomenti: {id: conf.id, si: true}, detto: "sì"}, {testo: "No", classe: "no", nome: "conferma", argomenti: {id: conf.id, si: false}, detto: "no"}]
        : elenco((c || {}).tasti).filter(x => testo(x.testo) && testo(x.nome)).slice(0, 6).map(x => ({testo: breve(x.testo, 60), nome: testo(x.nome), argomenti: x.argomenti || {}}))};
    if (conf && !S.carta.righe.length && conf.cosa) S.carta.righe.push({testo: conf.cosa, sotto: "", valore: "", foto: "", link: ""});
    S.carta.scelta = !conf && /\?$/.test(S.carta.titolo);      /* «Quale?»: i tasti sono scelte alla pari, nessuno è quello principale */
    S.carta.scelta0 = (c || {}).grande; S.carta.grande = scegliGrande({...S.carta, grande: (c || {}).grande}, r.dati && typeof r.dati === "object" ? r.dati : {}, !!conf);
    if (SIM && c) Object.assign(S.carta, c.sim);
  }
  if (r.lavoro && r.lavoro.id != null) segui(String(r.lavoro.id));
  clearTimeout(tDoc); if (S.carta && S.carta.righe.some(x => /^\/documento\//.test(x.link))) tDoc = setTimeout(rinnovaDocumenti, 10 * 60000);
  disegna();
}
/* i numeri arrivano con «fine», dopo la scheda: se il dato grande cambia (12 trovate, 8 in elenco) sale da dov'era */
function completa(dati) {
  const c = S.carta; if (!c || !dati || typeof dati !== "object" || S.conferma) return; const g = scegliGrande({...c, grande: c.scelta0}, dati, false);
  if (g && g.tipo === "numero" && (!c.grande || g.valore !== c.grande.valore)) { S.carta = {...c, grande: {...g, da: c.grande ? leggiNum(c.grande.valore) : g.da}}; disegna(); }
}
/* «indietro» (tasto, gesto, freccia del browser) chiude una cosa sola, la più in alto: prima il campo per scrivere, poi la scheda; poi si esce.
   Finché c'è qualcosa da chiudere nella cronologia c'è UN passo in più. Chiusa con la ✕, quel passo si toglie: indietro non va mai a vuoto */
const P = {dentro: !!(history.state && history.state.j2), torno: false};
function passo() {
  if (P.torno || SIM) return; const serve = !!(S.scrivo || S.carta);
  if (serve && !P.dentro) { P.dentro = true; history.pushState({j2: 1}, ""); } else if (!serve && P.dentro) { P.torno = true; history.back(); }
}
addEventListener("popstate", () => {
  const nostro = P.torno; P.torno = false; P.dentro = !!(history.state && history.state.j2);
  if (nostro || P.dentro) return passo();
  if (S.scrivo) chiudiScrivi(); else if (S.carta) chiudiCarta();
});
function chiudiCarta() { S.carta = S.conferma = null; disegna(); avanti(); }

/* ================= il server ================= */
let gettone = null; try { gettone = JSON.parse(localStorage.getItem("scovo.token")); } catch (e) {}
async function chiama(dove, corpo, {limite = 12000, ferma = null, accetta = ""} = {}) {
  if (SIM) throw new Error("Simulatore");
  const c = new AbortController(), t = limite ? setTimeout(() => c.abort(), limite) : 0; if (ferma) { if (ferma.aborted) c.abort(); ferma.addEventListener("abort", () => c.abort(), {once: true}); }
  let r, d = null;
  try { r = await fetch(dove, {method: corpo ? "POST" : "GET", signal: c.signal, headers: {...(corpo ? {"Content-Type": corpo instanceof Blob ? "application/octet-stream" : "application/json"} : {}), ...(accetta ? {Accept: accetta} : {}), ...(gettone ? {Authorization: "Bearer " + gettone} : {})}, body: corpo instanceof Blob ? corpo : corpo ? JSON.stringify(corpo) : undefined}); }
  catch (e) { throw guastoRete(c.signal.aborted); } finally { clearTimeout(t); }
  const nuovo = r.headers.get("X-Scovo-Token"); if (nuovo) { gettone = nuovo; try { localStorage.setItem("scovo.token", JSON.stringify(nuovo)); } catch (e) {} }
  if (r.ok) return r;
  if (r.status === 401) throw new Error("Accesso scaduto: torna a Studio ed entra di nuovo.");
  if (r.status === 403) throw new Error("Jarvis non è attivo per questo account.");
  try { d = await r.json(); } catch (e) {}
  if (corpo instanceof Blob && testo((d || {}).errore)) throw new Error(breve(d.errore, 60));      /* perché quel file non va */
  if (r.status === 402) throw Object.assign(new Error(testo((d || {}).motivo)), {credito: true});
  if (r.status === 429) throw new Error(breve((d || {}).error || (d || {}).errore, 140) || "Troppe richieste: aspetta un minuto.");
  throw new Error("Il server ha avuto un problema: riprova.");
}
const guastoRete = lenta => Object.assign(new Error(navigator.onLine === false ? "Sei senza connessione." : lenta ? "La rete è lenta: riprova." : "Non riesco a raggiungere il server."), {rete: true});
async function api(dove, corpo, o) { const r = await chiama(dove, corpo, o); try { return (await r.json()) || {}; } catch (e) { throw guastoRete(false); } }
/* legge gli eventi uno per uno, appena arrivano; torna i dati di «fine». Righe con «:» = connessione viva. Risposta JSON semplice = solo «fine» */
async function flusso(dove, corpo, ferma, evento, vivo = () => {}) {
  const r = await chiama(dove, corpo, {limite: 20000, ferma, accetta: "text/event-stream"});
  if (!/event-stream/.test(r.headers.get("Content-Type") || "")) { try { return (await r.json()) || {}; } catch (e) { throw guastoRete(false); } }
  const l = r.body.getReader(), dec = new TextDecoder(); let resto = "", fine = null;
  ferma.addEventListener("abort", () => l.cancel().catch(() => {}), {once: true});
  try {
    /* il server si fa vivo ogni 8 secondi: 25 di silenzio = la linea è morta senza dirlo (cambio di cella, ascensore) */
    for (;;) { let t; const {done, value} = await Promise.race([l.read(), new Promise((_, no) => { t = setTimeout(no, MUTO, new Error("muto")); })]).finally(() => clearTimeout(t)); vivo(); resto += done ? dec.decode() + "\n\n" : dec.decode(value, {stream: true});
      const pezzi = resto.replace(/\r\n/g, "\n").split("\n\n"); resto = pezzi.pop();
      for (const p of pezzi) { let tipo = "", dati = ""; for (const x of p.split("\n")) { if (x.startsWith("event:")) tipo = x.slice(6).trim(); else if (x.startsWith("data:")) dati += x.slice(5); }
        if (!tipo || !dati) continue; let d; try { d = JSON.parse(dati); } catch (e) { continue; } if (tipo === "fine") fine = d; else evento(tipo, d); }
      if (done || fine) break; }
  } catch (e) { l.cancel().catch(() => {}); if (!fine) throw guastoRete(false); }
  if (!fine) throw guastoRete(false); return fine;
}
const J2 = "/api/studio/j2/";

/* ================= i tasti della scheda ================= */
/* lo stesso tasto porta sempre lo stesso `giro`: se la rete cade e si riprova, il server non rifà la cosa due volte */
async function premi(x, giro) {
  if (S.premuto) return;
  if (S.stato === "parla") interrompi("tasto"); 
  const mio = S.premuto = giro, carta = S.carta; fermaRisposta(); if (viva()) V.turno = turno();
  vai("pensa", {frase: "", perche: "tasto della scheda"}); disegna();
  const fine = frase => vai(viva() ? "ascolta" : "riposo", {frase, perche: "tasto fatto"});
  try {
    const r = await api(J2 + "azione", {nome: x.nome, argomenti: x.argomenti || {}, giro, detto: x.detto || "", tocco: true}, {limite: 20000}); if (S.premuto === mio) S.premuto = "";
    if (S.carta === carta || !S.carta) mostra({...r, giro: nuovoId("carta")}); else disegna();
    if (V.unico) manda({type: "conversation.item.create", item: {type: "message", role: "system", content: [{type: "input_text", text: `Il titolare ha toccato «${x.testo}» sullo schermo. Esito: ${testo(r.dillo)}`}]}});
    if (S.stato === "pensa") fine(testo(r.dillo));
  } catch (e) {      /* la scheda resta lì con i suoi tasti: un sì non va perso */
    if (S.premuto === mio) S.premuto = ""; disegna(); if (S.stato !== "pensa") return;
    if (viva()) fine(e.message); else vai("errore", {frase: e.message, perche: "tasto non riuscito"});
  }
}

/* ================= scrivere ================= */
function apriScrivi() { if (S.stato !== "riposo" && S.stato !== "errore" && (viva() || S.stato === "collego")) { chiudiVoce(); vai("riposo", {frase: "", perche: "scrive"}); } if (S.stato === "errore") vai("riposo", {frase: "", perche: "scrive"}); S.riprendi = 0; S.scrivo = true; disegna(); $("j2-testo").focus({preventScroll: true}); }
function chiudiScrivi() { S.scrivo = false; $("j2-testo").blur(); misura(); disegna(); }
async function invia(t) {
  t = String(t || "").trim(); if (!t && S.file.length) t = S.file.length > 1 ? "Guarda questi e dimmi cosa sono" : "Guarda questo e dimmi cos'è"; if (!t) return; const campo = $("j2-testo"); campo.value = ""; campo.blur();
  if (await chiedi(t.slice(0, 2000)) === "guasto" && !campo.value) campo.value = t;      /* quello che ha scritto non va perso */
}

/* ================= foto e PDF: si caricano come nella Chat, partono con la prossima frase (scritta o detta) ================= */
let disegnati = "";
function allegati() {
  const casa = $("j2-file"), k = JSON.stringify(S.file.map(x => [x.n, x.id, x.guasto])); casa.hidden = !S.file.length; if (k === disegnati) return; disegnati = k;
  casa.replaceChildren(...S.file.map(x => { const b = el("button", x.guasto ? "guasto" : ""); b.type = "button"; b.setAttribute("aria-label", "Togli " + x.nome); b.append(el("span", "", x.guasto || breve(x.nome, 24)), el("i", "", x.id || x.guasto ? "✕" : "…")); b.addEventListener("click", () => { S.file = S.file.filter(y => y !== x); disegna(); }); return b; }));
}
/* le foto dell'iPhone (HEIC) e quelle enormi diventano JPEG prima di partire: il server HEIC non lo apre */
async function leggera(f) {
  const heic = /image\/hei[cf]/i.test(f.type) || /\.hei[cf]$/i.test(f.name); if (!heic && (!/^image\//.test(f.type) || f.size < 3e6)) return f;
  const u = URL.createObjectURL(f);
  try { const i = new Image(); i.src = u; await i.decode(); const q = Math.min(1, 2560 / Math.max(i.naturalWidth, i.naturalHeight)), c = document.createElement("canvas"); c.width = Math.round(i.naturalWidth * q); c.height = Math.round(i.naturalHeight * q); c.getContext("2d").drawImage(i, 0, 0, c.width, c.height);
    const b = await new Promise(ok => c.toBlob(ok, "image/jpeg", .88)); return b ? new File([b], f.name.replace(/\.\w+$/, "") + ".jpg", {type: "image/jpeg"}) : f; } catch (e) { return f; } finally { URL.revokeObjectURL(u); }
}
async function allega(lista) {
  const nuovi = [...lista].slice(0, Math.max(0, 5 - S.file.length)).map(f => ({n: nuovoId("f"), nome: f.name || "foto.jpg", f})); if (!nuovi.length) return; S.file.push(...nuovi); if (!viva() && S.stato !== "collego") S.scrivo = true; disegna();
  return S.sale = Promise.all([S.sale, ...nuovi.map(async x => {
    try { const f = await leggera(x.f), d = await api("/api/studio/chat/file?nome=" + encodeURIComponent(f.name || x.nome), f, {limite: 120000}); x.id = d.id; if (!x.id) x.guasto = "Non caricato"; }
    catch (e) { x.guasto = e.message; } delete x.f; disegna(); })]);
}

/* ================= LA richiesta: scritta o detta, sempre la stessa. Una nuova ferma quella vecchia ================= */
let richiesta = null;
/* Una richiesta a metà non si butta: come = "stop" la ferma sul server e dice cosa era già fatto; "segui" (ha parlato d'altro, ha toccato un tasto)
   la lascia finire e, se cambia qualcosa, l'esito si vede; "" quando la frase nuova la contiene già */
function fermaRichiesta(come = "segui") {
  const g = S.scritto, c = richiesta; S.scritto = ""; richiesta = null; if (c) c.abort(); if (!g || !come) return;
  api(J2 + "ferma", {giro: g, ...(come === "segui" ? {segui: true} : {})}, {limite: 8000}).then(r => {
    if (r.id != null) { if (come === "segui") S.orfani.add(String(r.id)); segui(String(r.id)); }
    if (come === "stop" && testo(r.dillo) && ["riposo", "ascolta"].includes(S.stato) && !S.luiParla && !S.scritto) vai(S.stato, {frase: testo(r.dillo), perche: "fermato"});
  }).catch(() => {});
}
const tornaVisibile = () => new Promise(ok => { if (!document.hidden) return ok(); const f = () => { if (!document.hidden) { document.removeEventListener("visibilitychange", f); ok(); } }; document.addEventListener("visibilitychange", f); });
async function chiedi(frase, T = null, prima = null) {
  /* la stessa frase ridetta dopo un guasto di rete ha lo stesso giro: se il server l'aveva già fatta, non la rifà */
  const f0 = S.fallita, uguale = f0 && f0.frase === frase && Date.now() - f0.t < 10 * 60000 ? f0.giro : ""; S.fallita = null;
  fermaRisposta(prima ? "" : "segui"); const mio = S.scritto = uguale || nuovoId("g");
  const c = richiesta = new AbortController(), orecchio = V.giro, aVoce = () => !!T && orecchio === V.giro && viva(), mia = () => S.scritto === mio, vivo = () => { if (mia() && S.stato === "pensa") { clearTimeout(S.tScade); S.tScade = setTimeout(scaduto, 60000, "pensa"); } };
  if (T) V.ult = {giro: mio, frase, T, detta: false};
  if (!vai("pensa", {frase: "«" + breve(frase, 200) + "»", scade: 60000, perche: T ? "detto" : "scritto"})) { fermaRichiesta(); return "rifiutata"; }
  let vista = "", frasi = [];
  const scheda = x => { const k = JSON.stringify([x.carta || null, x.conferma || null]); if (k === vista) return false; vista = k; mostra({...x, giro: mio + "-" + nuovoId("c")}); return true; };
  const evento = (tipo, d) => {
    if (!mia()) return;
    if (tipo === "strumento") { if (T) T.strumento = T.strumento || testo(d.nome); if (S.stato === "pensa" && !frasi.length && testo(d.testo)) vai("pensa", {frase: testo(d.testo), scade: 60000, perche: "strumento"}); }
    else if (tipo === "carta") scheda(d);
    else if (tipo === "testo" && testo(d.frase)) { frasi.push(testo(d.frase)); if (T && V.ult && V.ult.giro === mio) V.ult.detta = true; if (aVoce() && !d.zitta) pronuncia(testo(d.frase), T); if (S.stato === "pensa") vai("pensa", {frase: aVoce() ? frasi[0] : frasi.join(" "), scade: 60000, perche: "frase"}); }
  };
  let r;
  try {
    if (S.file.some(x => x.f)) { vai("pensa", {frase: "Carico la foto", scade: 60000, perche: "allegati"}); await Promise.race([S.sale, new Promise(ok => setTimeout(ok, 60000))]); if (!mia()) return "superata"; }
    const file = S.file.filter(x => x.id).map(x => x.id), corpo = {testo: frase, giro: mio, ...(T && V.dalVivo ? {voce: true} : {}), ...(prima ? {unisci: prima.giro} : {}), ...(file.length ? {file} : {})};
    if (S.file.some(x => x.guasto) && !file.length) { S.file = []; throw new Error("La foto non è partita: riprova."); } S.file = []; allegati();
    try { r = await flusso(J2 + "scrivi", corpo, c.signal, evento, vivo); }
    catch (e) { if (!e.rete || !mia()) throw e; await tornaVisibile(); if (!mia()) return "superata"; r = await flusso(J2 + "scrivi", corpo, c.signal, evento, vivo); }      /* caduta a metà: stesso giro, il server non rifà niente */
  } catch (e) {
    if (!mia()) return "superata"; S.scritto = ""; zitta(); if (T) T.chiuso = true; if (e.rete) S.fallita = {frase, giro: mio, t: Date.now()};
    if (aVoce()) { if (!S.luiParla) vai("ascolta", {frase: e.message, perche: "richiesta non riuscita"}); return "guasto"; }
    if (["pensa", "riposo", "parla"].includes(S.stato)) vai("errore", {frase: e.message, perche: "richiesta non riuscita"}); return "guasto";
  }
  if (!mia()) return "superata"; S.scritto = ""; const dillo = testo(r.dillo) || frasi.join(" ") || (S.carta ? S.carta.titolo : "Fatto.");
  if (!scheda(r)) { if (r.lavoro && r.lavoro.id != null) segui(String(r.lavoro.id)); completa(r.dati); }
  if (!aVoce()) { if (["pensa", "riposo"].includes(S.stato)) vai("riposo", {frase: dillo, perche: "risposta"}); else if (["collego", "ascolta"].includes(S.stato) && !S.luiParla) vai(S.stato, {frase: dillo, perche: "risposta"}); avanti(); return "fatta"; }
  T.dillo = dillo; if (!frasi.length) pronuncia(dillo, T); if (!B.attesa) finitoDiDire(T); return "fatta";
}

/* ================= i lavori lunghi: si chiede ogni 3 secondi, solo finché ce n'è uno aperto ================= */
const APERTO = /^(?:aperto|nuovo|attesa|in_attesa|coda|in_coda|avviato|corso|in_corso|lavoro|in_lavoro)$/i;
/* gli id restano nel telefono: se la pagina si chiude, riaprendola il risultato si vede */
function ricorda() { try { S.lavori.size ? localStorage.setItem("j2.lavori", JSON.stringify([...S.lavori].slice(-10))) : localStorage.removeItem("j2.lavori"); } catch (e) {} }
function segui(id) { S.lavori.add(id); ricorda(); sonda(SONDA); }
function sonda(fra) {
  if (S.tLavori || !S.lavori.size || document.hidden) return;
  S.tLavori = setTimeout(async () => {
    try { const chiesti = [...S.lavori].sort((a, b) => a - b), r = await api(J2 + "lavori?dopo=" + encodeURIComponent(chiesti[0])), righe = elenco(r.lavori); S.guastiLavori = 0;
      for (const l of righe) { const id = testo(l.id); if (!S.lavori.has(id) || APERTO.test(testo(l.stato))) continue; S.lavori.delete(id);
        if (!S.orfani.delete(id) || l.fatto || l.conferma || l.ok === false) S.pronti.push(l); }      /* una lettura lasciata a metà non interessa più: non copre quello che guarda adesso */
      if (righe.length < 20) for (const id of chiesti) if (!righe.some(l => testo(l.id) === id)) S.lavori.delete(id);      /* il server non lo conosce più */
      ricorda(); avanti(); }
    catch (e) { S.guastiLavori++; }
    S.tLavori = 0; sonda(Math.min(30000, SONDA * (1 + S.guastiLavori)));
  }, fra);
}

/* ================= la voce ================= */
const turno = () => { const T = {detto: "", fine: 0, chiamate: 0, dire: [], strumento: "", contato: false, muto: false}; T.trascritta = new Promise(r => { T.ok = r; }); return T; };
const VUOTA = {unico: false, dalVivo: false, flusso: null, sfera: null, pc: null, dc: null, mic: null, orecchio: null, traccia: null, an: null, prima: "", risp: "", daDire: null, suona: "", scarta: false, ult: null, tSonda: 0, tRete: 0, tMic: 0, fondo: 0, forte: 0, inizio: 0};
const V = {giro: 0, ctx: null, turno: turno(), zitte: new Set(), testi: new Map(), fatte: new Set(), ...VUOTA};
const audio = $("j2-audio"), viva = () => !!(V.dc && V.dc.readyState === "open");
const manda = x => { if (!viva()) return false; V.dc.send(JSON.stringify(x)); return true; };

/* --- la bocca: le frasi si scaricano tutte subito e si dicono una dopo l'altra. Suonano nell'AudioContext già sbloccato dal tocco, così iPhone non chiede altro --- */
const B = {giro: 0, attesa: 0, lette: 0, fila: Promise.resolve(), liberi: [], fonti: new Set(), ferma: new AbortController(), uscita: null, bocca: null};
function uscita(comincia) {
  if (!B.uscita) { B.uscita = V.ctx.createGain(); B.uscita.connect(V.ctx.destination); try { B.bocca = V.ctx.createMediaStreamDestination(); B.uscita.connect(B.bocca); } catch (e) {} }
  if (comincia && B.bocca && window.StudioSfera) V.sfera = B.bocca, window.StudioSfera.voce({stream: B.bocca.stream}); return B.uscita;      /* la bocca della sfera segue questa voce */
}
/* il silenzio che i file hanno in testa e in coda si salta: fra una frase e l'altra non restano buchi */
function rifila(b) {
  const x = b.getChannelData(0), n = x.length; let da = 0, a = n - 1; while (da < n && Math.abs(x[da]) < .004) da += 16; while (a > da && Math.abs(x[a]) < .004) a -= 16; if (da >= a) return null;
  const inizio = Math.max(0, da / b.sampleRate - .02); return {b, inizio, dura: Math.min(b.duration, a / b.sampleRate + .10) - inizio};
}
/* La voce arriva a campioni (24 kHz) e si suona man mano: la prima parola parte quando il resto della frase deve ancora arrivare. Se il server
   manda un file intero (voce di riserva, Google) si decodifica come prima */
async function scaricaVoce(frase, ferma) {
  if (S.muta) return null;
  try { const r = await chiama(J2 + "voce", {testo: breve(frase, 400), pezzi: true}, {limite: 15000, ferma});
    if (/audio\/pcm/.test(r.headers.get("Content-Type") || "")) return corrente(r, ferma);
    const a = await r.arrayBuffer(); return rifila(await new Promise((ok, no) => { const p = V.ctx.decodeAudioData(a, ok, no); if (p && p.then) p.then(ok, no); })); }
  catch (e) { if (e.credito && !S.muta) { S.muta = true; disegna(); } return null; }
}
const HZ = 24000, PEZZO = HZ / 10;
/* una coda di pezzi da un decimo di secondo: prossimo() dà il prossimo, o null quando è finita. Torna appena c'è il primo suono vero (il silenzio in testa si salta) */
async function corrente(r, ferma) {
  const l = r.body.getReader(), pronti = []; let resto = new Uint8Array(0), x = [], n = 0, finito = false, inizio = true, sveglia = () => {}; ferma.addEventListener("abort", () => l.cancel().catch(() => {}), {once: true});
  const chiudi = () => { if (n) { const f = new Float32Array(n); let o = 0; for (const y of x) { f.set(y, o); o += y.length; } pronti.push(f); x = []; n = 0; } sveglia(); };
  (async () => {
    try { for (;;) { let t; const {done, value} = await Promise.race([l.read(), new Promise((_, no) => { t = setTimeout(no, 8000, new Error("muto")); })]).finally(() => clearTimeout(t)); if (done) break;
      const b = new Uint8Array(resto.length + value.length); b.set(resto); b.set(value, resto.length); const m = b.length >> 1, d = new DataView(b.buffer); resto = b.slice(m * 2); let f = new Float32Array(m); for (let i = 0; i < m; i++) f[i] = d.getInt16(i * 2, true) / 32768;
      if (inizio) { let i = 0; while (i < m && Math.abs(f[i]) < .004) i++; if (i === m) continue; inizio = false; f = f.slice(Math.max(0, i - HZ / 50)); }
      x.push(f); n += f.length; if (n >= PEZZO) chiudi(); } } catch (e) { l.cancel().catch(() => {}); }
    finito = true; chiudi();
  })();
  const prossimo = async () => { while (!pronti.length && !finito) await new Promise(ok => { sveglia = ok; }); return pronti.shift() || null; }, primo = await prossimo();
  return primo && {primo, prossimo};
}
/* i pezzi in fila sull'orologio dell'audio, senza buchi; se la rete rallenta si riprende appena arriva il prossimo */
async function suonaCorrente(q, giro) {
  let t = V.ctx.currentTime + .05, ultimo = null;
  for (let f = q.primo; f; f = await q.prossimo()) { if (giro !== B.giro) return;
    const b = V.ctx.createBuffer(1, f.length, HZ), n = V.ctx.createBufferSource(); b.copyToChannel(f, 0); n.buffer = b; n.connect(uscita(false)); t = Math.max(t, V.ctx.currentTime + .02); n.start(t); t += f.length / HZ;
    B.fonti.add(n); ultimo = new Promise(ok => { n.onended = () => { B.fonti.delete(n); ok(); }; }); }
  await ultimo;
}
/* LA BOCCA DAL VIVO (27/12): le frasi di Claude le dice il modello vocale di OpenAI Realtime, la stessa voce di prima, sulla linea già aperta per ascoltare.
   Una risposta per volta; quello che arriva mentre parla si dice tutto insieme subito dopo, con l'intonazione di un discorso. Non sente la
   conversazione e non decide niente: riceve solo il testo. Se tace o si guasta la frase la legge /j2/voce; al secondo guasto resta quella */
const M = {coda: [], ora: null, guasti: 0, spenta: false, stile: ""}, TELEFONO = /(?:\+|00)?(?:39[\s.-]?)?\b3\d{2}[\s./-]?\d{3}[\s./-]?\d{3,4}\b(?!\s*(?:€|euro|km))/g;
function pronuncia(frase, T) {
  if (!V.dalVivo || B.lette || S.muta) return leggiFrase(frase, T);
  B.attesa++; M.coda.push({frase: breve(frase, 400), T}); dilla();
}
function dilla() {
  if (M.ora || !M.coda.length || !viva() || S.luiParla) return;      /* mai sopra di lui */
  const T = M.coda[0].T, dette = []; let n = 0; while (M.coda.length && M.coda[0].T === T && (!n || n + M.coda[0].frase.length < 400)) { const f = M.coda.shift().frase; dette.push(f); n += f.length; }
  const x = M.ora = {id: nuovoId("v"), rid: "", T, frasi: dette, partita: false, fatta: false, tempi: []}; x.t = setTimeout(zoppica, 2500, x, "muta");
  manda({type: "response.create", event_id: x.id, response: {conversation: "none", input: [], metadata: {frase: x.id}, output_modalities: ["audio"], instructions: M.stile + "\nTESTO: «" + dette.join(" ").replace(TELEFONO, "•••") + "»"}});
}
/* true = era roba della bocca, l'orecchio non la guarda */
function bocca(m) {
  const x = M.ora, rid = m.response_id || (m.response && m.response.id) || "", mia = !!x && !!x.rid && (!rid || rid === x.rid);
  switch (m.type) {
    case "response.created": { const f = ((m.response || {}).metadata || {}).frase; if (x && f === x.id) x.rid = rid; else { V.zitte.add(rid); manda({type: "response.cancel", response_id: rid}); } return true; }
    case "output_audio_buffer.started":
      if (!mia) { manda({type: "output_audio_buffer.clear"}); return true; }
      if (S.luiParla) { smetti(x); ritira(x); M.coda.unshift(...x.frasi.map(frase => ({frase, T: x.T}))); return true; }      /* ha ripreso a parlare in quel momento: la frase aspetta */
      clearTimeout(x.t); x.partita = true; audio.muted = false; if (audio.paused) suona(); sveglia(); if (V.sfera !== V.flusso && window.StudioSfera) { V.sfera = V.flusso; window.StudioSfera.voce({stream: V.flusso}); }
      x.T.suono = x.T.suono || Date.now(); if (S.stato !== "parla") { V.inizio = V.forte = 0; V.fondo = .02; } vai("parla", {frase: x.frasi[0], perche: "si sente"});
      { let n = 0; for (const f of x.frasi) { if (n) x.tempi.push(setTimeout(() => { if (M.ora === x && S.stato === "parla") { S.frase = f; disegna(); } }, n * 65)); n += f.length; } } return true;      /* la frase scritta segue quella detta: circa 15 lettere al secondo */
    case "response.output_audio_transcript.done": if (mia) x.T.diversa = x.T.diversa || diversa(x.frasi.join(" "), testo(m.transcript)); return true;
    case "response.done": if (!mia) return true; x.fatta = true; { const r = m.response || {}, e = (r.status_details || {}).error || {}; if (r.status === "failed" && !x.partita) { if (senzaCredito(e)) creditoFinito(); else zoppica(x, "fallita"); } } return true;
    case "output_audio_buffer.stopped": case "output_audio_buffer.cleared": if (mia && x.partita) { M.guasti = 0; smetti(x); B.attesa -= x.frasi.length; if (!B.attesa) finitoDiDire(x.T); else dilla(); } return true;
    case "error": if (x && (m.error || {}).event_id === x.id && !senzaCredito(m.error)) { zoppica(x, "rifiutata"); return true; } return /cancel_not_active/.test((m.error || {}).code || "");
  }
  return /^(?:response|output_audio_buffer)\./.test(m.type || "");
}
function smetti(x) { clearTimeout(x.t); x.tempi.forEach(clearTimeout); if (M.ora === x) M.ora = null; }
/* ha detto altro da quello che c'era scritto? Si guardano le cifre e la lunghezza: solo per i registri, sullo schermo c'è sempre il testo giusto */
const diversa = (a, b) => { const c = t => (t.replace(/(\d)[.\s](?=\d{3})/g, "$1").match(/\d+/g) || []); const ci = new Set(c(a)); return c(b).some(n => !ci.has(n)) || b.length > a.length * 2.2 + 60; };
function ritira(x) { if (x.rid) { V.zitte.add(x.rid); if (!x.fatta) manda({type: "response.cancel", response_id: x.rid}); manda({type: "output_audio_buffer.clear"}); } audio.muted = true; }
/* la voce dal vivo non parte: la stessa frase, e quelle in coda, le legge subito l'altra */
function zoppica(x, perche) {
  if (M.ora !== x || x.partita) return; smetti(x); ritira(x); if (++M.guasti >= 2) V.dalVivo = false;
  storia.push({da: S.stato, a: S.stato, perche: "voce dal vivo " + perche, t: Date.now()}); x.T.ripiego = true;
  const resto = [...x.frasi.map(frase => ({frase, T: x.T})), ...M.coda.splice(0)]; B.attesa -= resto.length; for (const y of resto) leggiFrase(y.frase, y.T);
}
async function leggiFrase(frase, T) {
  B.lette++; const giro = B.giro, prima = B.fila, audio = scaricaVoce(frase, B.ferma.signal); let finita; B.fila = new Promise(ok => { finita = ok; }); B.attesa++;
  await prima; const q = await audio; if (giro !== B.giro) return;
  if (S.luiParla) { await new Promise(ok => B.liberi.push(ok)); if (giro !== B.giro) return; }      /* mai sopra di lui */
  if (q && V.ctx.state !== "running") await Promise.race([V.ctx.resume().catch(() => {}), new Promise(ok => setTimeout(ok, 400))]); if (giro !== B.giro) return;
  if (q && V.ctx.state === "running") {
    uscita(S.stato !== "parla"); T.suono = T.suono || Date.now(); if (S.stato !== "parla") { V.inizio = V.forte = 0; V.fondo = .02; } vai("parla", {frase, perche: "si sente"});
    if (q.prossimo) await suonaCorrente(q, giro);
    else { const n = V.ctx.createBufferSource(); B.fonti.add(n); n.buffer = q.b; n.connect(uscita(false)); const detta = new Promise(ok => { n.onended = ok; }); n.start(0, q.inizio, q.dura); await detta; B.fonti.delete(n); }
    if (giro !== B.giro) return;
  } else if (["pensa", "parla"].includes(S.stato)) { S.frase = frase; disegna(); }      /* la voce non c'è: la frase si legge */
  B.attesa--; B.lette--; finita(); if (!B.attesa) finitoDiDire(T);
}
function finitoDiDire(T) {
  if (S.stato !== "pensa" && S.stato !== "parla") return; const da = S.stato === "parla";
  if (S.scritto) { if (da) vai("pensa", {scade: 60000, coda: true, perche: "continua"}); return; }
  tempo(T, false); vai("ascolta", {frase: da ? S.frase : T.dillo || S.frase, coda: da, perche: "ha finito di parlare"}); avanti();
}
/* zitto subito: quella che suona e quelle in fila */
function zitta() { const x = M.ora; M.coda = []; if (x) { smetti(x); ritira(x); } B.giro++; B.attesa = B.lette = 0; B.fila = Promise.resolve(); B.ferma.abort(); B.ferma = new AbortController(); for (const libera of B.liberi.splice(0)) libera(); for (const n of B.fonti) { n.onended = null; try { n.stop(); } catch (e) {} } B.fonti.clear(); }

/* il tocco, sulla sfera o sul microfono: sempre la stessa cosa. Due tocchi veloci valgono uno */
function tocca() {
  const ora = performance.now(); if (ora - S.tocco < DOPPIO) return; S.tocco = ora; S.riprendi = 0;
  if (S.stato === "riposo" || S.stato === "errore") { S.scrivo = false; return parti(); }
  if (S.stato === "parla") return interrompi("tocco");
  if (S.stato === "pensa" && viva()) { fermaRisposta("stop"); V.turno = turno(); return vai("ascolta", {frase: "", perche: "fermato"}); }
  if (S.stato === "pensa") fermaRichiesta("stop");
  chiudiVoce(); vai("riposo", {frase: "", perche: "fermato"});
}

/* iPhone: suono e AudioContext si sbloccano DENTRO il tocco, prima di ogni attesa; poi si riusa sempre lo stesso <audio> */
function sblocca() {
  try { if (navigator.audioSession) navigator.audioSession.type = "play-and-record"; } catch (e) {}
  try {
    const b = new Uint8Array(844), d = new DataView(b.buffer), w = (o, t) => [...t].forEach((c, i) => { b[o + i] = c.charCodeAt(0); });      /* 50 ms di silenzio */
    w(0, "RIFF"); d.setUint32(4, 836, true); w(8, "WAVEfmt "); d.setUint32(16, 16, true); d.setUint16(20, 1, true); d.setUint16(22, 1, true); d.setUint32(24, 8000, true); d.setUint32(28, 16000, true); d.setUint16(32, 2, true); d.setUint16(34, 16, true); w(36, "data"); d.setUint32(40, 800, true);
    audio.srcObject = null; audio.muted = false; audio.src = URL.createObjectURL(new Blob([b], {type: "audio/wav"})); suona();
  } catch (e) {}
  try { V.ctx = V.ctx || new (window.AudioContext || window.webkitAudioContext)(); if (V.ctx.state !== "running") V.ctx.resume().catch(() => {}); } catch (e) {}
  try { if (window.StudioSfera) window.StudioSfera.voce({stream: new MediaStream()}); } catch (e) {}      /* la sfera crea qui il suo AudioContext: fuori dal tocco resterebbe sospeso e la bocca non seguirebbe la voce */
}
function suona() { let p; try { p = audio.play(); } catch (e) {} if (p && p.catch) p.catch(e => { if (e && e.name === "NotAllowedError") document.addEventListener("pointerdown", () => { audio.play().catch(() => {}); }, {once: true, capture: true}); }); }

async function parti({ripresa = false} = {}) {
  if (!vai("collego", {frase: "", scade: 60000, perche: ripresa ? "ripresa" : "tocco"})) return;      /* il primo minuto è per il permesso del microfono */
  chiudiVoce(); S.muta = false; const giro = V.giro, vivo = () => giro === V.giro; sblocca();
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.RTCPeerConnection) { S.scrivo = true; return cade("errore", "Questo browser non può ascoltare: scrivimi qui sotto.", "browser"); }
  const lascia = m => { if (m) m.getTracks().forEach(t => t.stop()); };
  try {
    /* microfono e chiave insieme: si aspetta il più lento, non la somma */
    const [m, s] = await Promise.allSettled([navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}}).then(m => { if (vivo()) vai("collego", {perche: "microfono"}); return m; }), api(J2 + "sessione", {vivavoce: true, ...(M.spenta ? {ascolta: true} : {})})]);
    if (!vivo()) return lascia(m.value);
    if (m.status === "rejected") { const n = (m.reason || {}).name;
      if (ripresa) return cade("riposo", "Tocca per riprendere.", "ripresa non permessa");
      return cade("errore", n === "NotAllowedError" ? "Mi serve il microfono: consentilo e riprova." : n === "NotFoundError" ? "Non trovo un microfono: scrivimi." : "Il microfono è occupato: riprova.", "microfono"); }
    if (s.status === "rejected" || !s.value.ok || !s.value.segreto) { lascia(m.value); const r = s.value || {};
      if (r.scritto) { S.scrivo = true; return cade("riposo", testo(r.motivo) || "La voce non è attiva: scrivimi.", "solo scritto"); }
      return cade("errore", s.reason ? s.reason.message : testo(r.motivo) || "La voce non parte: riprova.", "sessione"); }
    V.unico = s.value.tipo === "unico"; V.dalVivo = s.value.tipo === "viva"; const parla = V.unico || V.dalVivo; M.guasti = 0; M.stile = testo(s.value.stile); V.mic = m.value; V.traccia = V.mic.getAudioTracks()[0]; ascoltaLivello();
    V.traccia.onended = () => { if (vivo()) cade("riposo", "Il microfono si è spento: tocca per riprendere.", "microfono chiuso"); };
    V.traccia.onmute = () => { if (vivo()) { S.muto = true; disegna(); } };      /* una telefonata, Siri: il telefono lo ammutolisce senza chiuderlo */
    V.traccia.onunmute = () => { if (!vivo()) return; S.muto = false; sveglia(); if (S.stato === "ascolta") vai("ascolta", {perche: "microfono tornato"}); else disegna(); };
    const pc = V.pc = new RTCPeerConnection();
    pc.ontrack = ev => { if (!vivo() || !parla) return; const f = V.flusso = V.sfera = ev.streams[0] || new MediaStream([ev.track]); audio.removeAttribute("src"); audio.srcObject = f; suona(); if (window.StudioSfera) window.StudioSfera.voce({stream: f}); };
    pc.onconnectionstatechange = () => { if (!vivo()) return; clearTimeout(V.tRete);
      if (pc.connectionState === "failed" || pc.connectionState === "closed") cade("riposo", "La connessione è caduta: tocca per riprendere.", "rete " + pc.connectionState);
      else if (pc.connectionState === "disconnected") V.tRete = setTimeout(() => { if (vivo()) cade("riposo", "La connessione è caduta: tocca per riprendere.", "rete disconnected"); }, 6000); };      /* cambio di cella: spesso torna da sola */
    pc.addTrack(V.traccia, V.mic);
    const dc = V.dc = pc.createDataChannel("oai-events");
    dc.onmessage = ev => { if (!vivo()) return; let m; try { m = JSON.parse(ev.data); } catch (e) { return; } if (V.unico) eventoUnico(m); else if (!(parla && bocca(m))) sentito(m); };
    dc.onopen = () => { if (vivo()) vai("ascolta", {frase: testo(s.value.saluto), perche: "collegato"}); };
    dc.onclose = () => { if (vivo()) cade("riposo", "La conversazione si è chiusa: tocca per riprendere.", "canale chiuso"); };
    const o = await pc.createOffer(); await pc.setLocalDescription(o); if (!vivo()) return;
    const r = await fetch("https://api.openai.com/v1/realtime/calls" + (parla ? "?model=" + encodeURIComponent(s.value.modello || "gpt-realtime") : ""), {method: "POST", body: o.sdp, headers: {Authorization: "Bearer " + s.value.segreto, "Content-Type": "application/sdp"}});
    if (!vivo()) return; if (!r.ok) { if (senzaCredito({message: await r.text().catch(() => "")})) return creditoFinito(); if (V.dalVivo && !M.spenta) { M.spenta = true; return parti({ripresa}); } throw new Error("voce " + r.status); }      /* la bocca dal vivo non si apre: si riprova con le sole orecchie */
    const sdp = await r.text(); if (vivo()) await pc.setRemoteDescription({type: "answer", sdp});
  } catch (e) { if (vivo()) cade("errore", navigator.onLine === false ? "Sei senza connessione." : "La voce non parte: riprova o scrivimi.", "avvio " + (e && e.message)); }
}
function chiudiVoce() {
  zitta(); V.giro++; clearInterval(V.tSonda); clearTimeout(V.tRete); clearTimeout(V.tMic); S.muto = false;
  const {pc, dc, mic, orecchio} = V; Object.assign(V, VUOTA); V.turno = turno(); V.zitte.clear(); V.testi.clear(); V.fatte.clear();
  for (const m of [mic, orecchio]) if (m) m.getTracks().forEach(t => { t.onended = t.onmute = t.onunmute = null; t.stop(); });
  try { if (dc) dc.close(); } catch (e) {} try { if (pc) pc.close(); } catch (e) {}
  if (mic || pc) { try { audio.pause(); audio.srcObject = null; } catch (e) {} if (window.StudioSfera) window.StudioSfera.voce(null); try { if (navigator.audioSession) navigator.audioSession.type = "auto"; } catch (e) {} if (V.ctx && V.ctx.state === "running") V.ctx.suspend().catch(() => {}); }
  livello(0);
}

/* --- il microfono: aperto quando ascolta e quando pensa (si può aggiungere o correggere), chiuso mentre Jarvis parla: in vivavoce sentirebbe
   se stesso. Finito di parlare si riapre dopo la coda del suono nella stanza --- */
function microfono(coda) {
  clearTimeout(V.tMic); const t = V.traccia; if (!t) return; const su = S.stato === "ascolta" || S.stato === "pensa";
  if (su && coda) V.tMic = setTimeout(() => { t.enabled = S.stato === "ascolta" || S.stato === "pensa"; }, 250); else t.enabled = su;
}
/* una copia della traccia, sempre aperta, serve solo a misurare quanto è forte la voce: non esce dal telefono */
function ascoltaLivello() {
  try {
    const c = V.traccia.clone(); V.orecchio = new MediaStream([c]); const n = V.ctx.createMediaStreamSource(V.orecchio), a = V.ctx.createAnalyser(); a.fftSize = 1024; n.connect(a); V.an = a; V.nodo = n;
    const onde = new Uint8Array(a.fftSize); let prima = performance.now();
    V.tSonda = setInterval(() => { const ora = performance.now(), dt = Math.min(200, ora - prima); prima = ora; if (V.ctx.state !== "running") return;
      a.getByteTimeDomainData(onde); let e = 0; for (const z of onde) { const y = (z - 128) / 128; e += y * y; } sente(Math.sqrt(e / onde.length), dt); }, 50);
  } catch (e) {}      /* senza misura restano il tocco e l'ascolto normale */
}
const livello = x => { x = Math.max(0, Math.min(1, x)); radice.style.setProperty("--liv", x.toFixed(2)); window.ST3 = {liv: x}; };      /* ST3.liv: la sfera si increspa con la voce */
/* mentre parla: voce forte per 400 ms = interruzione. «Forte» è rispetto a quanto della sua stessa voce rientra (V.fondo, imparato subito) */
function sente(rms, dt) {
  if (S.stato === "ascolta") return livello(rms * 7); if (S.stato !== "parla") return;
  V.inizio += dt; const impara = V.inizio < 300, forte = !impara && rms > Math.max(.05, V.fondo * 2.5);
  if (!forte) V.fondo += (rms - V.fondo) * (impara ? .4 : .08);
  V.forte = Math.max(0, forte ? V.forte + dt : V.forte - dt * 1.5); if (V.forte >= 400) interrompi("voce");
}

/* --- fermare --- */
/* quella in corso si annulla e quello che ne arriva ancora non si ascolta né si legge */
function fermaRisposta(come = "segui") {
  fermaRichiesta(come); zitta(); V.daDire = null; if (!V.unico || !viva()) return;
  if (V.risp) { if (V.risp !== "chiesta") V.zitte.add(V.risp); else V.scarta = true; manda({type: "response.cancel"}); V.risp = ""; } else if (V.turno.fine && !V.turno.risposto) V.scarta = true;
  if (V.suona) { V.zitte.add(V.suona); V.suona = ""; audio.muted = true; manda({type: "output_audio_buffer.clear"}); }
}
function interrompi(perche) {
  if (S.stato !== "parla") return; const T = V.turno; tempo(T, true); fermaRisposta(); V.turno = turno();
  vai("ascolta", {frase: "", perche: "interrotto: " + perche});
}
/* tempi veri, una riga per turno, senza una parola di quello che si è detto: due orari (fine della sua frase, primo suono) e quanto ha parlato */
function tempo(T, interrotto) {
  if (!T.fine || !T.suono || T.contato) return; T.contato = true;
  api(J2 + "tempo", {fine_frase_ms: T.fine, primo_suono_ms: T.suono, parla_ms: Date.now() - T.suono, strumento: T.strumento, interrotto, ...(V.dalVivo || T.ripiego ? {bocca: T.ripiego ? "ripiego" : "viva", diversa: !!T.diversa} : {})}).catch(() => {});
}

/* il credito di OpenAI è finito: si dice, e si apre subito il campo per scrivere. «Ripeti» non servirebbe a niente */
const senzaCredito = e => /insufficient_quota|billing|exceeded your current quota/i.test([(e || {}).code, (e || {}).type, (e || {}).message].join(" "));
function creditoFinito() { S.scrivo = true; cade("riposo", "Il credito della voce è finito: scrivimi.", "credito"); }

/* --- quello che sente l'orecchio (OpenAI trascrive e basta) --- */
const RUMORE = /^\s*(?:grazie\s+(?:a\s+tutti\s+)?per\s+l'attenzione|sottotitoli\s+(?:creati|a\s+cura|e\s+revisione)(?![a-zàèéìòù]).*|.*amara\.org.*|grazie\s+(?:a\s+tutti\s+)?per\s+(?:la\s+visione|aver\s+guardato)(?:\s+il\s+video)?.*|buona\s+visione|iscriviti\s+al\s+canale.*|[\s.…,!?-]*)\s*[.!…]*\s*$/i;      /* con il silenzio o la radio la trascrizione inventa queste frasi */
/* Lui comincia a parlare: ci si mette in ascolto e si tengono ferme le frasi pronte, ma la richiesta in corso si annulla solo quando è arrivata una
   frase vera: un colpo di tosse non butta via la risposta che stava arrivando */
function sentito(m) {
  const T = V.turno, suo = !T.item || !m.item_id || m.item_id === T.item;
  switch (m.type) {
    case "input_audio_buffer.speech_started":
      if (S.stato !== "ascolta" && S.stato !== "pensa") break;
      /* ha ripreso a parlare subito, e non gli è ancora stato risposto niente: è la stessa frase con una pausa in mezzo */
      V.turno = {...turno(), prima: V.ult && V.ult.giro === S.scritto && !V.ult.detta && Date.now() - V.ult.T.fine < PAUSA ? V.ult : null, item: m.item_id}; vai("ascolta", {frase: "", luiParla: true, scade: 90000, perche: "parla lui"}); break;
    case "input_audio_buffer.speech_stopped": if (!suo || !S.luiParla) break; T.fine = Date.now(); vai("pensa", {frase: T.detto ? "«" + breve(T.detto, 200) + "»" : "", perche: "ha finito la frase"}); break;
    case "conversation.item.input_audio_transcription.delta": if (!suo) break; T.detto += m.delta || ""; if (S.luiParla || (S.stato === "pensa" && !S.scritto)) { S.frase = "«" + breve(T.detto, 200) + "»"; disegna(); } break;
    case "conversation.item.input_audio_transcription.completed": case "conversation.item.input_audio_transcription.failed": {
      if (senzaCredito(m.error)) return creditoFinito();
      const t = String(m.transcript || "").trim(); if (!["ascolta", "pensa", "parla"].includes(S.stato) || T.chiesto === m.item_id) break; T.chiesto = m.item_id || "si";
      if (!suo && S.luiParla) { if (!RUMORE.test(t)) V.prima = (V.prima + " " + t).trim(); break; }      /* ha fatto una pausa e sta continuando: è un pezzo della stessa frase */
      if ((!t || RUMORE.test(t)) && !V.prima) { const ancora = !!(S.scritto || B.attesa); if (S.stato === "parla" || !suo) break; vai(ancora ? "pensa" : "ascolta", {frase: m.type.endsWith("failed") && !ancora ? "Non ho sentito bene: ripeti." : "", scade: ancora ? 60000 : 0, perche: "rumore"}); break; }
      const tutta = [V.prima, RUMORE.test(t) ? "" : t].filter(Boolean).join(" "); V.prima = ""; T.fine = T.fine || Date.now(); T.detto = tutta; if (!suo || S.stato === "parla") V.turno = {...turno(), item: m.item_id, fine: Date.now(), detto: tutta}; const p = V.turno.prima && S.scritto === V.turno.prima.giro && !V.turno.prima.detta ? V.turno.prima : null; chiedi(p ? (p.frase + " " + tutta).slice(0, 2000) : tutta, V.turno, p); break; }
    case "error": if (senzaCredito(m.error)) return creditoFinito(); if (/session_expired/.test((m.error || {}).code || "")) cade("riposo", "La conversazione si è chiusa: tocca per riprendere.", "sessione scaduta"); break;
  }
}

/* ================= la voce tutto-in-uno, per confronto (sessione tipo «unico») ================= */
function eventoUnico(m) {
  const rid = m.response_id || (m.response && m.response.id) || "", zitta = rid && V.zitte.has(rid), T = V.turno;
  switch (m.type) {
    case "input_audio_buffer.speech_started":      /* frase nuova: quella vecchia si annulla */
      if (S.stato === "parla") tempo(T, true); { const chiesta = V.risp === "chiesta"; fermaRisposta(); V.scarta = chiesta; } V.turno = turno(); V.turno.item = m.item_id;
      vai("ascolta", {frase: "", luiParla: true, scade: 90000, perche: "parla lui"}); break;
    case "input_audio_buffer.speech_stopped":
      if (S.stato !== "ascolta") break; T.fine = Date.now(); vai("pensa", {frase: T.detto ? "«" + breve(T.detto, 200) + "»" : "", perche: "ha finito la frase"}); break;
    case "conversation.item.input_audio_transcription.delta": if (T.item && m.item_id !== T.item) break; T.detto += m.delta || ""; dettoSullo(T); break;
    case "conversation.item.input_audio_transcription.completed":
      if (T.item && m.item_id !== T.item) break; T.detto = String(m.transcript || "").trim(); T.ok();
      if (RUMORE.test(T.detto) && !T.strumento && S.stato === "pensa") { fermaRisposta(); V.turno = turno(); vai("ascolta", {frase: "", perche: "rumore"}); break; }
      dettoSullo(T); break;
    case "conversation.item.input_audio_transcription.failed": if (!T.item || m.item_id === T.item) T.ok(); break;
    case "response.created":
      if (V.scarta) { V.scarta = false; V.zitte.add(rid); manda({type: "response.cancel", response_id: rid}); break; }
      T.risposto = true; V.risp = rid || "chiesta"; break;
    case "response.output_item.done": if (!zitta && m.item && m.item.type === "function_call") strumento(m.item, T); break;
    case "response.output_audio_transcript.delta": if (zitta) break; V.testi.set(rid, (V.testi.get(rid) || "") + (m.delta || "")); if (V.suona === rid) leggi(rid); break;
    case "response.output_audio_transcript.done": if (zitta || !m.transcript) break; V.testi.set(rid, m.transcript); if (V.suona === rid) leggi(rid); break;
    case "output_audio_buffer.started":
      if (zitta || S.luiParla) { manda({type: "output_audio_buffer.clear"}); break; }
      V.suona = rid || "suono"; V.inizio = V.forte = 0; V.fondo = .02; audio.muted = false; if (audio.paused) suona(); sveglia();
      T.suono = T.suono || Date.now(); vai("parla", {frase: V.testi.get(rid) || S.frase, perche: "si sente"}); break;
    case "output_audio_buffer.stopped": case "output_audio_buffer.cleared":
      if (zitta || !V.suona || (rid && rid !== V.suona)) break; V.suona = "";
      if (S.stato === "parla") { const ancora = !!(T.chiamate || V.daDire); if (!ancora) tempo(T, false); vai(ancora ? "pensa" : "ascolta", {coda: true, perche: "ha finito di parlare"}); } avanti(); break;
    case "response.done": finita(m.response || {}, rid, zitta, T); break;
    case "error": guasto(m.error || {}); break;
  }
}
const dettoSullo = T => { if (S.stato === "pensa" && T.fine && T.detto && !T.dillo) { S.frase = "«" + breve(T.detto, 200) + "»"; disegna(); } };
const leggi = rid => { S.frase = breve(V.testi.get(rid), 400); disegna(); };
function finita(r, rid, zitta, T) {
  if (V.risp === rid || V.risp === "altra") V.risp = ""; if (zitta) return avanti();
  const uscite = r.output || []; if (r.status !== "cancelled") for (const o of uscite) if (o.type === "function_call") strumento(o, T);
  const pezzi = uscite.filter(o => o.type === "message").flatMap(o => o.content || []), parla = V.suona || pezzi.some(c => /audio/.test(c.type)), scritta = pezzi.map(c => c.text || "").join(" ").trim();
  if (r.status === "failed") { const e = (r.status_details || {}).error || {}, quota = /quota|billing/i.test(e.code + " " + e.type);
    if (S.stato === "pensa" && !T.chiamate) vai("ascolta", {frase: T.dillo || (quota ? "Il credito della voce è finito: scrivimi." : "Non sono riuscito a rispondere: ripeti."), perche: "risposta fallita"}); }
  else if (S.stato === "pensa" && !T.chiamate && !V.daDire && !parla) vai("ascolta", scritta ? {frase: breve(scritta, 400), perche: "risposta scritta"} : {perche: "niente da dire"});
  avanti();
}
function guasto(e) {
  if (e.code === "conversation_already_has_active_response") { if (V.ultima && !V.daDire && V.risp === "chiesta") V.daDire = V.ultima; if (V.risp === "chiesta") V.risp = "altra"; return; }
  if (/cancel_not_active/.test(e.code || "")) return;
  if (/session_expired/.test(e.code || "")) return cade("riposo", "La conversazione si è chiusa: tocca per riprendere.", "sessione scaduta");
  if (V.risp === "chiesta") { V.risp = ""; if (S.stato === "pensa" && !V.turno.chiamate) vai("ascolta", {perche: "richiesta rifiutata"}); }
}

/* --- uno strumento chiamato dal modello: al server, scheda subito, poi la frase --- */
async function strumento(o, T) {
  if (V.fatte.has(o.call_id)) return; V.fatte.add(o.call_id);
  const giro = V.giro; let arg = {}, r; try { arg = JSON.parse(o.arguments || "{}"); } catch (e) {}
  T.chiamate++; T.strumento = T.strumento || o.name; if (T === V.turno && S.stato === "ascolta" && !S.luiParla) vai("pensa", {perche: "strumento"});
  /* un sì vale solo se il server legge la frase vera: la trascrizione può arrivare un attimo dopo la chiamata */
  if (o.name === "conferma") await Promise.race([T.trascritta, new Promise(ok => setTimeout(ok, 1500))]);
  const richiesta = {nome: o.name, argomenti: arg, giro: o.call_id};
  try { r = await api(J2 + "azione", {...richiesta, detto: T.detto}); }
  catch (e) { r = {ok: false, dillo: e.message, carta: {tipo: "errore", titolo: "Non ci sono riuscito", righe: [{testo: e.message}], tasti: o.name === "conferma" ? [] : [{testo: "Riprova", nome: o.name, argomenti: arg}]}}; if (S.conferma && o.name === "conferma") r = {...r, carta: null, tieni: true}; }
  T.chiamate--; if (giro === V.giro) manda({type: "conversation.item.create", item: {type: "function_call_output", call_id: o.call_id, output: JSON.stringify({ok: r.ok !== false, dillo: testo(r.dillo), dati: r.dati, conferma: r.conferma, lavoro: r.lavoro})}});
  if (giro !== V.giro) {      /* la voce si è chiusa nel frattempo (altra app, rete): il risultato si vede lo stesso */
    if (!r.tieni && !S.scrivo && !S.luiParla && ["riposo", "collego", "ascolta"].includes(S.stato)) { mostra({...r, giro: o.call_id}); if (testo(r.dillo)) vai(S.stato, {frase: testo(r.dillo), perche: "risultato a voce chiusa"}); } return; }
  if (T !== V.turno) { if (r.lavoro && r.lavoro.id != null) segui(String(r.lavoro.id)); return; }      /* nel frattempo ha detto altro */
  if (testo(r.dillo)) T.dire.push(testo(r.dillo)); if (!r.tieni) mostra({...r, giro: o.call_id});
  if (T.chiamate) return;
  T.dillo = T.dire.join(" "); if (T.dillo && S.stato === "pensa") { S.frase = T.dillo; disegna(); }
  V.daDire = {testo: T.dillo}; avanti();
}
/* la prossima cosa da fare, se è il momento: la frase che aspetta, poi un lavoro finito. Mai sopra di lui, mai due risposte insieme, mai al posto di un sì da dare */
function avanti() {
  if (V.daDire && viva() && !V.risp && !V.suona && !S.luiParla) {
    const x = V.ultima = V.daDire; V.daDire = null; V.risp = "chiesta";
    manda({type: "response.create", ...(x.testo ? {response: {tool_choice: "none", instructions: "Parla in italiano, tono naturale e svelto. Di' solo questa frase, parola per parola, senza aggiungere niente prima o dopo: «" + x.testo + "»"}} : {})}); return;
  }
  if (!S.pronti.length || S.conferma || S.premuto || S.scritto || B.attesa || V.daDire || V.risp || V.suona || S.luiParla || !["riposo", "ascolta"].includes(S.stato)) return;
  const l = S.pronti.shift(), d = testo(l.dillo) || "Il lavoro è pronto."; mostra({...l, giro: "lavoro-" + l.id}); vai(S.stato, {frase: d, perche: "lavoro finito"});
  if (viva()) { if (V.unico) { V.daDire = {testo: d}; avanti(); } else pronuncia(d, {...turno(), dillo: d}); }
}

/* ================= il telefono ================= */
function sveglia() { if (V.ctx && V.ctx.state !== "running" && V.mic) V.ctx.resume().catch(() => {}); if (audio.srcObject && audio.paused) suona(); }
let lampada = null, chiedoLuce = false;      /* schermo acceso finché si parla */
async function veglia() {
  const serve = S.stato !== "riposo" && S.stato !== "errore" && !document.hidden;
  if (!serve) { const l = lampada; lampada = null; if (l) l.release().catch(() => {}); return; }
  if (lampada || chiedoLuce || !navigator.wakeLock) return; chiedoLuce = true;
  try { const l = await navigator.wakeLock.request("screen"); lampada = l; l.addEventListener("release", () => { if (lampada === l) lampada = null; }); } catch (e) {}
  chiedoLuce = false; if (["riposo", "errore"].includes(S.stato)) veglia();
}
/* altra app, telefonata, schermo spento: il microfono si chiude davvero. Tornando la conversazione che era aperta riprende da sola */
function via() { if (!["collego", "ascolta", "pensa", "parla"].includes(S.stato) || !(V.mic || V.pc || S.stato === "collego")) return; const pensava = S.stato === "pensa"; chiudiVoce(); S.riprendi = Date.now(); vai("riposo", {frase: pensava ? "Finisco e ti mostro qui il risultato." : "Tocca per riprendere.", perche: "fuori dalla pagina"}); }
function torna() { sonda(0); rinnovaDocumenti(); if (!S.riprendi) return; const da = Date.now() - S.riprendi; S.riprendi = 0; if (da < RIPRESA && S.stato === "riposo" && !S.scrivo) parti({ripresa: true}); }
document.addEventListener("visibilitychange", () => document.hidden ? via() : torna());
addEventListener("pagehide", via); addEventListener("pageshow", e => { if (e.persisted) torna(); });

/* la parte di schermo che si vede davvero: con la tastiera aperta iPhone copre la pagina senza accorciarla */
function misura() {
  const v = window.visualViewport, alt = v && v.scale < 1.05 ? v.height : innerHeight, su = v && v.scale < 1.05 ? v.offsetTop : 0, coperto = innerHeight - alt > 80 || su > 1;
  if (coperto) { radice.style.setProperty("--alt", Math.round(alt) + "px"); radice.style.setProperty("--su", Math.round(su) + "px"); } else { radice.style.removeProperty("--alt"); radice.style.removeProperty("--su"); }
  const b = alt < 480; if (b !== S.basso) { S.basso = b; disegna(); }
}
if (window.visualViewport) { visualViewport.addEventListener("resize", misura); visualViewport.addEventListener("scroll", misura); } addEventListener("resize", misura);

/* ================= si parte ================= */
$("j2-mic").addEventListener("click", tocca); $("j2-sfera").addEventListener("click", tocca);
$("j2-scrivi").addEventListener("click", apriScrivi); $("j2-voce").addEventListener("click", () => { chiudiScrivi(); if (S.stato !== "pensa") { S.tocco = -1e9; tocca(); } });
for (const id of ["j2-allega", "j2-allega2"]) $(id).addEventListener("click", () => $("j2-scegli").click());
$("j2-scegli").addEventListener("change", e => { allega(e.target.files); e.target.value = ""; });
$("j2-campo").addEventListener("submit", e => { e.preventDefault(); invia($("j2-testo").value); });
if (window.StudioSfera) { window.StudioSfera.aggiungi($("j2-tela"), SIM ? SIM.sfera : undefined); radice.dataset.sfera = "viva"; }      /* senza WebGL la sfera disegna da sé il viso semplice; senza il file resta quello della pagina */
if (/^#(?:scrivi|chat)$/.test(location.hash)) S.scrivo = true;      /* /studio/jarvis#scrivi: subito il campo */
misura(); disegna();
if (SIM) { window.Jarvis2 = {S, V, vai, storia, rifiutati, disegna, mostra, riga, el, svg, forma, euro, misura, CALMO}; return; }      /* il resto è del Jarvis vero: lavori aperti, frasi in arrivo, nome del salone */
try { for (const id of JSON.parse(localStorage.getItem("j2.lavori") || "[]")) S.lavori.add(String(id)); } catch (e) {} sonda(300);      /* i lavori lasciati aperti l'ultima volta */
/* la frase toccata nel gestionale (studio_jarvis2_porta.js): parte da sola, una volta, solo se è di adesso */
try { const p = JSON.parse(sessionStorage.getItem("j2.testo") || "null"); sessionStorage.removeItem("j2.testo"); if (p && p.testo && Date.now() - p.quando < 30000) invia(p.testo); } catch (e) {}
/* «Il punto di Jarvis» toccato con questa pagina aperta (studio_sw.js): lo dice qui. Le altre notifiche aprono il gestionale, lo fa studio_sw.js */
if (navigator.serviceWorker) navigator.serviceWorker.addEventListener("message", e => { const d = e.data || {}; if (d.studio === "apri" && /[?&]parla=1/.test(d.url)) invia("Cosa c'è oggi?"); });
if (gettone) api("/api/studio/info").then(d => { const n = breve(d.salone, 60); if (n) { S.nome = n; disegna(); } }).catch(() => {});
window.Jarvis2 = {S, V, B, vai, storia, rifiutati, PASSAGGI, tocca, invia, sente};
})();
