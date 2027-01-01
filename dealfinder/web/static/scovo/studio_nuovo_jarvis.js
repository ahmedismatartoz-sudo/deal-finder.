/* Skovo Studio, aspetto nuovo: Jarvis al centro: il capo del gestionale. Si carica dopo studio_nuovo.js.
   - su Oggi, in cima: la sua faccia, una frase sola coi dati veri, il campo per scrivergli, tre mosse; i numeri della giornata
     (la striscia .nx-strip disegnata da studio_nuovo.js) si spostano ai suoi lati, legati a lui da un filo;
   - nelle altre sezioni: la barra in basso (PC) o, sul telefono, una pillola solo quando sta facendo qualcosa.
   Le mosse usano i tasti di sempre (data-sugg, data-tab, li esegue studio.js); la voce parte da Voce; lo stato lo tiene Jarvis. */
(() => {
"use strict";
const St = window.Studio, Jv = window.Jarvis, Vo = window.Voce, Nx = window.StudioNuovo, $ = id => document.getElementById(id);
const pan = $("st-pannello"), root = $("st"), chat = $("st-chat");
if (!St || !Jv || !Vo || !Nx || !pan || !chat || !document.documentElement.classList.contains("nx")) return;
const {S, esc, num} = St, {ic} = Nx, L = x => Array.isArray(x) ? x.filter(y => y != null) : [], N = x => Number(x) || 0;
const fermo = matchMedia("(prefers-reduced-motion: reduce)"), tel = matchMedia("(max-width: 979px)"), corpo = document.body;
const parole = n => ["", "un", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove", "dieci"][n] || num(n);
const taglia = (s, n) => { s = String(s || "").replace(/\s+/g, " ").trim(); return s.length > n ? s.slice(0, n).replace(/\s+\S*$/, "") + "…" : s; };

/* ---------- i due posti dove sta: eroe (Oggi) e barra (altrove) ---------- */
const campo = id => `<form class="nxj-campo" autocomplete="off"><input id="${id}" type="text" maxlength="2000" enterkeyhint="send" placeholder="Chiedi a Jarvis" aria-label="Chiedi a Jarvis"><button type="button" class="nxj-allega" aria-label="Allega foto o file" title="Allega foto o file"></button><button type="submit" class="nxj-invia"></button></form>`;
const volto = '<button type="button" class="nxj-volto" aria-label="Parla con Jarvis: tocca, oppure tieni premuto mentre parli"><canvas aria-hidden="true"></canvas></button>';
const eroe = document.createElement("section"); eroe.id = "nxj-eroe"; eroe.className = "nxj-eroe"; eroe.setAttribute("aria-label", "Jarvis"); eroe.hidden = true;
eroe.innerHTML = `<div class="nxj-in"><svg class="nxj-fili" aria-hidden="true"></svg><div class="nxj-centro">${volto}<p class="nxj-saluto"></p><h1 class="nxj-frase" aria-live="polite"></h1>${campo("nxj-testo-oggi")}</div><div class="nxj-mosse" role="group" aria-label="Le mosse di Jarvis"></div></div>`;
pan.before(eroe);
const barra = document.createElement("div"); barra.id = "nxj-barra"; barra.className = "nxj-barra"; barra.setAttribute("role", "region"); barra.setAttribute("aria-label", "Jarvis"); barra.inert = true;
barra.innerHTML = `<div class="nxj-pillola">${volto}${campo("nxj-testo-barra")}<div class="nxj-mosse" role="group" aria-label="Proposte di Jarvis"></div><button type="button" class="nxj-dice"><span></span><small></small></button></div>`;
corpo.append(barra);
const frase = eroe.querySelector(".nxj-frase"), saluto = eroe.querySelector(".nxj-saluto"), dice = barra.querySelector(".nxj-dice");

/* ---------- parlargli: stessi gesti di #st-orb, un solo ingresso (Voce) ---------- */
for (const c of [eroe, barra]) {
  const v = c.querySelector(".nxj-volto");
  v.addEventListener("pointerdown", e => Vo.premi(e, false));
  for (const ev of ["pointerup", "pointercancel"]) v.addEventListener(ev, () => Vo.rilascia());
  v.addEventListener("contextmenu", e => e.preventDefault());
  v.addEventListener("click", () => Vo.tocca({clic: true, daFab: false}));
}

/* ---------- scrivergli: Invio manda (una volta sola), Esc esce dal campo ---------- */
let tornaQui = null;                                                    /* chiuso il pannello, il cursore torna nel campo da cui si era partiti */
function apri(conferma) {
  if (conferma) document.dispatchEvent(new CustomEvent("studio:conferma-visibile")); else if (window.StudioJarvis2 && window.StudioJarvis2.apri("")) return; else Jv.vai("chat", {foglio: true, perche: "barra di Jarvis"});
  if (!tel.matches) setTimeout(() => { const i = $("st-testo"), a = document.activeElement; if (Jv.foglio && i && (!a || a === corpo || eroe.contains(a) || barra.contains(a))) i.focus({preventScroll: true}); }, 280);
}
let mandata = -1e4;
const c_oggi = f => eroe.contains(f);
for (const f of [eroe, barra].map(c => c.querySelector("form"))) {
  const i = f.querySelector("input"), b = f.querySelector(".nxj-invia"), g = f.querySelector(".nxj-allega");
  /* 30/12, titolare: «non posso dargli 5 foto e dirgli caricamela su Subito»: graffetta, trascinando o incollando; continua nella Chat, che i file li legge */
  const coiFile = v => { const l = [...(v || [])], ch = window.StudioChat; if (!l.length || !ch || !ch.conFile) return; const t = i.value.trim(); i.value = ""; i.dispatchEvent(new Event("input", {bubbles: true})); ch.conFile(l, t); };
  g.innerHTML = ic("graffetta");
  g.addEventListener("click", () => { const x = document.createElement("input"); x.type = "file"; x.multiple = true; x.accept = (window.StudioChat || {}).accetta || "image/*"; x.hidden = true; x.className = "nxj-file"; x.addEventListener("change", () => { coiFile(x.files); x.remove(); }); x.addEventListener("cancel", () => x.remove()); f.querySelectorAll(".nxj-file").forEach(y => y.remove()); f.append(x); x.click(); });
  f.addEventListener("dragover", e => { if ([...((e.dataTransfer || {}).types || [])].includes("Files")) { e.preventDefault(); f.classList.add("sopra"); } });
  f.addEventListener("dragleave", () => f.classList.remove("sopra"));
  f.addEventListener("drop", e => { f.classList.remove("sopra"); const l = (e.dataTransfer || {}).files; if (l && l.length) { e.preventDefault(); e.stopPropagation(); coiFile(l); } });
  i.addEventListener("paste", e => { const l = (e.clipboardData || {}).files; if (l && l.length) { e.preventDefault(); coiFile(l); } });
  const tasto = () => { const c = !!i.value.trim(); f.classList.toggle("pieno", c); b.innerHTML = ic(c ? "invia" : "chat"); b.setAttribute("aria-label", c ? "Invia" : "Apri la conversazione"); b.title = c ? "Invia" : "Apri la conversazione"; };
  f.addEventListener("submit", e => {
    e.preventDefault(); e.stopPropagation();                            /* studio.js ascolta tutti i moduli: questo è già gestito */
    const t = i.value.trim(); tornaQui = i;
    if (!t && performance.now() - mandata < 900) return;               /* doppio tocco su «Invia»: il secondo apriva la conversazione sopra la risposta */
    if (t && !S.occupato) mandata = performance.now();
    if (t && S.occupato) return St.toast("Aspetta la risposta di prima");
    i.value = ""; i.dispatchEvent(new Event("input", {bubbles: true})); if (tel.matches) i.blur();
    if (t) St.chiedi(t, false, {campo: i}); else apri(false);      /* la risposta la mostra lui qui, sulla stessa pagina: la conversazione si apre solo col suo tasto */
  });
  i.addEventListener("input", () => { tasto(); if (i.value.trim()) St.mem.set("nxj.bozza", {v: i.value.slice(0, 2000), t: Date.now()}); else if (St.mem.get("nxj.bozza")) St.mem.set("nxj.bozza", null); });
  i.addEventListener("keydown", e => { if (e.key !== "Escape" || Jv.foglio) return; e.stopPropagation(); if (i.value) { i.value = ""; i.dispatchEvent(new Event("input", {bubbles: true})); } else i.blur(); });
  /* pagina ricaricata o accesso scaduto mentre si scriveva: la frase torna nel campo (un giorno al massimo) */
  const b0 = c_oggi(f) && St.mem.get("nxj.bozza"); if (b0 && b0.v && !i.value && Date.now() - Number(b0.t) < 864e5) i.value = b0.v;
  tasto();
}
dice.addEventListener("click", () => { tornaQui = null; apri(!!attesaSi()); });
eroe.addEventListener("click", e => { if (e.target.closest("[data-nxj-rivedi]")) apri(true); });

/* ---------- cosa sa: riepilogo, avvisi, schede (già caricati da Oggi; le schede valgono 30 secondi come in studio.js) ---------- */
let r = null, pronte = [], detto = null, dettoT = 0;
const haTab = k => { const b = document.querySelector(`#st-tabs [data-tab="${k}"]`); return !!b && !b.classList.contains("sm-via"); };
const auto = l => taglia(l.modello || l.marca || "auto", 28);
const primoNome = s => taglia(String(s || "").split(" ")[0], 18);
const attesaSi = () => S.azione && chat.querySelector(".st-azione") ? S.azione : null;
async function schede() {
  const c = S.dati.officina, fresco = c && Date.now() - ((S.datiAt || {}).officina || 0) < 30000;
  let d = c; if (!fresco) { try { d = (await St.api("/api/studio/lavori")) || {}; S.dati.officina = d; (S.datiAt = S.datiAt || {}).officina = Date.now(); } catch (e) { d = c || {}; } }
  pronte = L(d.lavori).filter(l => l.stato === "pronto").sort((a, b) => !!a.avvisato - !!b.avvisato);
}
addEventListener("studio:today", async e => { r = e.detail || {}; scrivi(); await schede(); scrivi(); });

function fraseOggi() {                                                  /* al massimo due fatti, il più urgente davanti */
  if (window.StudioRitorno && window.StudioRitorno.testo) return window.StudioRitorno.testo;      /* 01/01: cosa è successo mentre era via (studio_ritorno.js) */
  if (!r) return "Guardo la giornata…";
  if (S.oggiVuoto) return "Sono pronto. Da dove cominciamo?";
  const fatti = [], p = pronte[0], nP = pronte.length || L(r.lavori_pronti_da_avvisare).length, adesso = new Date().toTimeString().slice(0, 5);
  if (nP === 1 && p) fatti.push(`la ${auto(p)}${p.cliente ? " di " + taglia(p.cliente, 32) : ""} è pronta`);
  else if (nP) fatti.push(nP === 1 ? "un'auto è pronta" : `${parole(nP)} auto sono pronte`);
  const ora = a => a.ora || (/T(\d{2}:\d{2})/.exec(String(a.inizio || "")) || [])[1] || "";
  const app = L(r.appuntamenti_da_fare || r.appuntamenti_oggi).find(a => ora(a) >= adesso);
  if (app) fatti.push(`alle ${ora(app)} ${app.cliente ? "hai " + taglia(app.cliente, 32) : "hai un appuntamento"}`);
  const u = urgente(); if (fatti.length < 2 && u) { const x = taglia(u.titolo, 110).replace(/[.\s]+$/, ""); return x + (fatti.length && x.length + fatti[0].length < 82 ? ". E " + fatti[0] : "") + (/…$/.test(x) ? "" : "."); }   /* 01/01: due fatti solo se ci stanno: la frase usciva tagliata */
  if (fatti.length < 2 && N(r.auto_ferme_oltre_60)) fatti.push(N(r.auto_ferme_oltre_60) === 1 ? "un'auto è ferma da più di 60 giorni" : `${parole(N(r.auto_ferme_oltre_60))} auto sono ferme da più di 60 giorni`);
  if (fatti.length < 2 && N(r.ricambi_sotto_scorta)) fatti.push(N(r.ricambi_sotto_scorta) === 1 ? "un ricambio è sotto scorta" : `${parole(N(r.ricambi_sotto_scorta))} ricambi sono sotto scorta`);
  if (!fatti.length) return "È tutto a posto: niente di urgente.";
  const t = fatti.join(" e "); return t[0].toUpperCase() + t.slice(1) + ".";
}
const urgente = () => L(S.avvisi).find(a => a.urgente && !/^(officina|lavoro|agenda|ricambi)$/.test(a.tipo || ""));

/* le mosse: ognuna è un tasto di sempre. data-sugg = la chiede a Jarvis (che prepara e aspetta il sì); data-tab = apre la sezione */
const mossa = (icona, testo, attr) => ({icona, testo, attr});
const chiede = (icona, testo, domanda) => mossa(icona, testo, `data-sugg="${esc(domanda || testo)}"`);
const M = {
  pronta: () => { const p = pronte.find(x => !x.avvisato);   /* 23/12: chi è già stato avvisato non si ripropone */ return p && p.cliente ? chiede("chat", `Avvisa ${primoNome(p.cliente)}: la ${auto(p)} è pronta`, `Prepara il messaggio per ${taglia(p.cliente, 60)}: la ${taglia([p.marca, p.modello, p.targa].filter(Boolean).join(" "), 60)} è pronta`) : null; },
  urgente: () => { const u = urgente(); return u ? chiede("notifiche", taglia(u.titolo, 44), `Aiutami con questo avviso: ${taglia(u.titolo, 140)}`) : null; },
  ferme: () => { const n = N((r || {}).auto_ferme_oltre_60); return n && haTab("prezzi") ? mossa("prezzi", n === 1 ? "Rivedi il prezzo dell'auto ferma" : `Rivedi i prezzi di ${num(n)} auto ferme`, 'data-tab="prezzi"') : null; },
  scorta: () => { const n = N((r || {}).ricambi_sotto_scorta); return n ? chiede("magazzino", n === 1 ? "Ordina il ricambio sotto scorta" : `Ordina i ${num(n)} ricambi sotto scorta`, "Prepara l'ordine dei ricambi sotto scorta") : null; },
  attesa: () => { const n = L((r || {}).lavori_in_attesa_ricambi).length; return n ? chiede("magazzino", "Quali ricambi aspettiamo?") : null; }
};
const DOMANDE = {officina: ["Lavori aperti"], agenda: ["Cosa ho oggi?", "Che impegni ho domani?"], consegne: ["Cosa devo consegnare oggi?"], stock: ["Quali sono ferme da più tempo?"], prezzi: ["Quali auto sono fuori prezzo?"],
  crm: ["Chi devo richiamare?"], fatture: ["Chi mi deve pagare?"], conti: ["Come va questo mese?"], posta: ["Cosa c'è da gestire in posta?"], inbox: ["Chi aspetta una risposta?"], commercianti: ["Quali auto conviene proporre ai commercianti?"], magazzino: ["Cosa manca in magazzino?"]};
const DATI = {officina: ["pronta", "attesa"], stock: ["ferme"], magazzino: ["scorta"], consegne: ["pronta"], crm: ["urgente"]};
function mosse(tab) {
  const rit = tab === "oggi" && window.StudioRitorno || {}, v = rit.si ? [chiede("chat", "Sì: " + taglia(rit.si, 90), rit.si)] : rit.testo ? [] : (tab === "oggi" ? ["pronta", "urgente", "ferme", "scorta", "attesa"] : DATI[tab] || []).map(k => M[k]()).filter(Boolean);
  const max = tab === "oggi" ? 3 : 2, altre = tab === "oggi" ? ["Cosa ho oggi?", "Lavori aperti"] : DOMANDE[tab] || [];
  for (const d of altre) if (v.length < max && (tab !== "oggi" || r)) v.push(chiede(tab === "oggi" ? "chat" : "assistente", d));
  return v.slice(0, max);
}
const htmlMosse = v => v.map(m => `<button type="button" class="nxj-mossa" ${m.attr}>${ic(m.icona)}<span>${esc(m.testo)}</span></button>`).join("");
function metti(el, html) { if (el._nxj === html) return false; el._nxj = html; el.innerHTML = html; return true; }

/* ---------- lo stato: uno solo, uguale su eroe, barra, cerchio del telefono ---------- */
const NOMI = {ascolto: "Ti ascolto…", pensa: "Ci penso…", parla: "Sto parlando", conferma: "Mi serve il tuo sì"};
let stato = "", eroeInVista = true;
function scrivi() {
  if (S.fuori || !eroe.isConnected) { corpo.classList.remove("nxj-oggi", "nxj-c"); barra.classList.remove("su"); barra.inert = true; delete corpo.dataset.nxj; return; }
  const oggi = S.tab === "oggi", az = attesaSi(), voce = Jv.voce;
  stato = voce === "ascolto" || (voce === "pensa" && (S.occupato || !az)) ? voce : az ? "conferma" : voce;
  if (stato) corpo.dataset.nxj = stato; else delete corpo.dataset.nxj;
  eroe.hidden = !oggi; corpo.classList.toggle("nxj-oggi", oggi);
  const fatto = az ? taglia(az.riassunto || L(az.passi).join("; "), 180) : "";
  if (oggi) {
    const h = new Date().getHours(), chi = (S.info && S.info.nome) || "";
    saluto.textContent = (h < 5 || h >= 18 ? "Buonasera" : h < 13 ? "Buongiorno" : "Buon pomeriggio") + (chi ? ", " + chi : "") + " · " + new Date().toLocaleDateString("it-IT", {weekday: "long", day: "numeric", month: "long"});
    const sentito = $("st-sentito"), capito = sentito && !sentito.hidden ? sentito.textContent : "", ultimo = [...chat.querySelectorAll(".st-msg.lui")].map(x => x.textContent.trim()).filter(Boolean).pop();
    const t = stato === "conferma" ? NOMI.conferma + (fatto ? ": " + fatto : "") : stato === "ascolto" ? capito || (/^Ti ascolto/.test($("st-stato").textContent) ? $("st-stato").textContent : NOMI.ascolto) : stato === "pensa" ? NOMI.pensa
      : stato === "parla" ? taglia(ultimo, 170) || NOMI.parla : detto || fraseOggi();
    frase.classList.toggle("racconta", t.length > 85 || (!detto && !stato && !!(window.StudioRitorno || {}).testo));   /* lunga = più piccola e intera, mai tagliata */
    if (frase.textContent !== t) dilla(t);
    const spunta = metti(eroe.querySelector(".nxj-mosse"), stato === "conferma" ? '<button type="button" class="nxj-mossa si" data-nxj-rivedi><span>Rivedi e rispondi</span></button>' : htmlMosse(mosse("oggi")));
    if (spunta && !fermo.matches) [...eroe.querySelectorAll(".nxj-mosse>*")].forEach((b, i) => b.animate([{opacity: 0, transform: "translateY(18px) scale(.86)"}, {opacity: 1, transform: "none"}], {duration: 560, delay: 380 + i * 90, easing: "cubic-bezier(.32,1.28,.45,1)", fill: "backwards"}));
  } else metti(barra.querySelector(".nxj-mosse"), htmlMosse(mosse(S.tab)));
  if (oggi) metti(barra.querySelector(".nxj-mosse"), htmlMosse(mosse("oggi").slice(0, 2)));
  dice.firstChild.textContent = stato ? NOMI[stato] : ""; dice.lastChild.textContent = stato === "conferma" ? fatto : ""; dice.title = stato === "conferma" ? fatto : ""; dice.setAttribute("aria-label", stato === "conferma" ? `${NOMI.conferma}: ${fatto}. Rivedi e rispondi` : (NOMI[stato] || "") + " Apri la conversazione");
  posto(); if (fermo.matches) window.StudioSfera?.sveglia();
}
function dilla(t) {                                                     /* le parole arrivano una dopo l'altra, come se la dicesse */
  frase.textContent = t; if (fermo.matches || t.length > 160) return;
  frase.innerHTML = t.split(/(\s+)/).map(x => x.trim() ? `<span>${esc(x)}</span>` : " ").join("");
  [...frase.children].forEach((x, i) => x.animate([{opacity: 0, transform: "translateY(16px) scale(.94)"}, {opacity: 1, transform: "none"}], {duration: 520, delay: 160 + i * 55, easing: "cubic-bezier(.32,1.28,.45,1)", fill: "backwards"}));
  if (S.tab === "oggi") window.StudioSfera?.spinta(.55);
}
/* dove si vede: la barra c'è se non c'è l'eroe e niente le sta sopra (pannello, finestre, «Modifica la pagina», Chat grande, foglio Altro, giornata) */
function posto() {
  const oggi = S.tab === "oggi", dlg = $("st-dlg"), sopra = Jv.foglio || (dlg && dlg.open) || ["sm-modifica", "ch-su", "st-altro-su"].some(c => corpo.classList.contains(c)) || ["st-gio", "st-porta"].some(k => $(k) && !$(k).hidden);
  const eroeSi = oggi && eroeInVista, su = !S.fuori && !sopra && !eroeSi && S.tab !== "chat" && (!tel.matches || !!stato);
  const via = su && giu && !stato && !barra.contains(document.activeElement) && !barra.querySelector(".pieno");
  barra.classList.toggle("su", su && !via); barra.inert = !(su && !via);
  corpo.classList.toggle("nxj-c", !tel.matches && (eroeSi || (su && !via)));   /* c'è già lui: il tasto in alto non serve */
}
/* scorrendo in giù si fa da parte, tornando su (o in fondo alla pagina, dove ha il suo spazio) torna */
let giu = false, yP = scrollY;
addEventListener("scroll", () => { const y = Math.max(0, scrollY), d = y - yP; if (Math.abs(d) < 8) return; yP = y;
  const g = d > 0 && y > 60 && y + innerHeight < document.documentElement.scrollHeight - 40; if (g !== giu) { giu = g; posto(); } }, {passive: true});
if (window.IntersectionObserver) new IntersectionObserver(v => { eroeInVista = v[v.length - 1].isIntersecting; posto(); window.StudioSfera?.sveglia(); }, {rootMargin: "-90px 0px -80px"}).observe(eroe.querySelector(".nxj-centro"));

let attesaGiro = 0; const poi = () => { if (!attesaGiro) attesaGiro = requestAnimationFrame(() => { attesaGiro = 0; scrivi(); }); };
Jv.quando((ora, prima) => {
  if (prima.foglio && !ora.foglio && tornaQui && !tel.matches) { const c = tornaQui; tornaQui = null; setTimeout(() => { const a = document.activeElement; if (!Jv.foglio && (!a || a === corpo) && !c.closest("[hidden],[inert]")) c.focus({preventScroll: true}); }, 60); }
  poi();
});
new MutationObserver(rs => {                                            /* risposta a una domanda fatta a voce: la frase in cima è la sua risposta */
  for (const n of rs.flatMap(x => [...x.addedNodes])) if (n.nodeType === 1 && n.matches(".st-msg")) detto = n.matches(".lui") && Jv.da === "voce" && !S.occupato ? taglia(n.textContent, 170) : null;
  clearTimeout(dettoT); if (detto) dettoT = setTimeout(() => { detto = null; poi(); }, 30000);
  poi();
}).observe(chat, {childList: true});
document.addEventListener("studio-azioni-chiuse", poi);
for (const k of ["st-sentito", "st-stato"]) if ($(k)) new MutationObserver(poi).observe($(k), {childList: true, attributes: true, attributeFilter: ["hidden"]});
new MutationObserver(rs => { if (rs.some(x => x.target !== corpo || x.oldValue.replace(/\s*nxj-\w+/g, "").trim() !== corpo.className.replace(/\s*nxj-\w+/g, "").trim())) posto(); }).observe(corpo, {attributes: true, attributeFilter: ["class"], attributeOldValue: true});
for (const k of ["st-dlg", "st-gio", "st-porta"]) if ($(k)) new MutationObserver(posto).observe($(k), {attributes: true, attributeFilter: ["open", "hidden"]});
tel.addEventListener("change", poi);

/* ---------- i suoi sensi: la striscia dei numeri si sposta accanto a lui; un filo la lega alla faccia ---------- */
const fili = eroe.querySelector(".nxj-fili"); let entrata = false;
function sensi() {
  if (S.tab === "oggi") {
    const nuova = pan.querySelector(".nx-oggi > .nx-strip");
    if (nuova) {
      const prima = eroe.querySelector(".nx-strip"), soldi = prima && prima.querySelector("#nx-m-inc"), qui = nuova.querySelector("#nx-m-inc");
      if (soldi && qui && !soldi.querySelector(".nx-osso")) { qui.innerHTML = soldi.innerHTML; qui.hidden = soldi.hidden; }      /* aggiornando, niente scheletro: resta la cifra di prima finché arriva la nuova */
      if (prima) prima.remove(); eroe.firstChild.append(nuova); if (prima) nuova.querySelectorAll(".nx-cifra").forEach(b => { b.dataset.nxC = "1"; });
      tira(); if (!entrata) { entrata = true; eroe.classList.add("entra"); setTimeout(() => eroe.classList.remove("entra"), 1600); } }
    else if (S.oggiVuoto) eroe.querySelectorAll(".nx-strip").forEach(x => x.remove());
  } else { entrata = false; detto = null; }
  scrivi();
}
new MutationObserver(sensi).observe(pan, {childList: true});
new MutationObserver(sensi).observe(pan, {attributes: true, attributeFilter: ["data-tab"]});
function tira() {                                                       /* dal numero alla faccia: orizzontale, curva stretta nel corridoio, orizzontale */
  /* misure senza le animazioni in corso (offset, non rettangoli): i fili non si spostano mentre i riquadri entrano o si inclinano */
  const casa = eroe.firstChild, mis = e => { let l = 0, t = 0; const width = e.offsetWidth, height = e.offsetHeight; for (let x = e; x && x !== casa; x = x.offsetParent) { l += x.offsetLeft; t += x.offsetTop; } return {left: l, top: t, right: l + width, bottom: t + height, width, height}; };
  const q = {left: 0, top: 0, width: casa.offsetWidth}, f = mis(eroe.querySelector(".nxj-volto")), c = mis(eroe.querySelector(".nxj-centro"));
  if (!q.width || getComputedStyle(fili).display === "none") return metti(fili, "");
  const cy = f.top + f.height / 2 - q.top, R = 14;
  metti(fili, [...eroe.querySelectorAll(".nx-metrica")].map(m => { const k = mis(m); if (!k.width) return "";
    const sx = k.left < f.left, x0 = Math.round((sx ? k.right : k.left) - q.left), ym = k.top + k.height / 2 - q.top, y0 = Math.round(Math.abs(ym - cy) < k.height / 2 - 14 ? cy : ym), xg = Math.round((sx ? (k.right + c.left) / 2 : (c.right + k.left) / 2) - q.left), x1 = Math.round((sx ? f.left - 10 : f.right + 10) - q.left);
    const d = sx ? 1 : -1, dy = Math.round(cy) - y0, v = Math.sign(dy), rr = Math.min(R, Math.abs(dy) / 2);
    const p = `M${x0} ${y0}` + (rr < 1 ? `H${x1}` : `H${xg - d * rr}Q${xg} ${y0} ${xg} ${y0 + v * rr}V${Math.round(cy) - v * rr}Q${xg} ${Math.round(cy)} ${xg + d * rr} ${Math.round(cy)}H${x1}`);
    return `<path d="${p}"/><path class="corre" pathLength="1" d="${p}"/><circle cx="${x0}" cy="${y0}" r="3"/>`; }).join(""));
}
if (window.ResizeObserver) { const o = new ResizeObserver(() => requestAnimationFrame(tira)); o.observe(eroe); o.observe(eroe.querySelector(".nxj-centro")); }

/* ---------- la faccia: la sfera di studio_nuovo_sfera.js, qui in grande (Oggi) e piccola (barra) ---------- */
const Sf = window.StudioSfera || {aggiungi() {}, spinta() {}, guarda() {}, sveglia() {}};
Sf.aggiungi(eroe.querySelector("canvas"), {vivo: () => !eroe.hidden && eroeInVista}); Sf.aggiungi(barra.querySelector("canvas"), {piccolo: true, vivo: () => barra.classList.contains("su")});
sensi();

/* vivo anche da fermo (computer): segue il mouse, i riquadri si inclinano, ogni tanto un numero gli manda un impulso */
const tuttoFermo = () => fermo.matches || tel.matches || eroe.hidden || !eroeInVista || document.hidden;
eroe.addEventListener("pointermove", e => {
  if (e.pointerType !== "mouse" || tuttoFermo()) return; const r = eroe.getBoundingClientRect(); Sf.guarda((e.clientX - r.left) / r.width * 2 - 1, (e.clientY - r.top) / r.height * 2 - 1);
  const m = e.target.closest(".nx-metrica"); if (!m) return; const q = m.getBoundingClientRect(); m.style.setProperty("--rx", ((e.clientY - q.top) / q.height - .5) * -9 + "deg"); m.style.setProperty("--ry", ((e.clientX - q.left) / q.width - .5) * 9 + "deg");
}, {passive: true});
eroe.addEventListener("pointerleave", () => Sf.guarda(0, 0));
eroe.addEventListener("pointerout", e => { const m = e.target.closest(".nx-metrica"); if (m && !m.contains(e.relatedTarget)) { m.style.removeProperty("--rx"); m.style.removeProperty("--ry"); } });
eroe.querySelector(".nxj-volto").addEventListener("pointerdown", () => Sf.spinta(1));
function impulso(n) {
  const c = fili.querySelectorAll(".corre")[n], m = eroe.querySelectorAll(".nx-metrica")[n]; if (!c || !m || !c.animate) return;
  c.animate([{opacity: 1, strokeDashoffset: .13}, {opacity: 1, strokeDashoffset: -.95}, {opacity: 0, strokeDashoffset: -1.02}], {duration: 900, easing: "cubic-bezier(.4,0,.3,1)"});
  const b = m.querySelector("b"); if (b) b.animate([{transform: "none"}, {transform: "scale(1.07)"}, {transform: "none"}], {duration: 520, easing: "cubic-bezier(.32,1.28,.45,1)"}); setTimeout(() => { Sf.spinta(.42); }, 780);
}
eroe.addEventListener("pointerover", e => { const m = e.target.closest(".nx-metrica"); if (!m || (e.relatedTarget && m.contains(e.relatedTarget)) || tuttoFermo()) return; impulso([...eroe.querySelectorAll(".nx-metrica")].indexOf(m)); });
let turnoI = 0; setInterval(() => { if (!tuttoFermo() && !Jv.voce && scrollY < 40) impulso([0, 3, 1, 2][turnoI++ % 4]); }, 3600);
/* scendendo: lui rimpicciolisce e i riquadri si aprono ai lati */
let dentro = false;
addEventListener("scroll", () => { if (dentro || tel.matches || fermo.matches || eroe.hidden) return; dentro = true; requestAnimationFrame(() => { dentro = false; const k = Math.min(1, Math.max(0, scrollY / (innerHeight * .75))); eroe.style.setProperty("--k", k.toFixed(3)); eroe.classList.toggle("scende", k > .005); if (k < .005) tira(); }); }, {passive: true});

/* Oggi al computer: sotto Jarvis si scende una cosa per volta; ogni argomento compare quando ci arrivi (la prima volta) */
const scendi = document.createElement("button"); scendi.type = "button"; scendi.className = "nxj-giu"; scendi.innerHTML = `<span>La tua giornata</span>${ic("freccia")}`; eroe.append(scendi);
scendi.addEventListener("click", () => { const b = pan.querySelector(".nx-blocco"); if (b) scrollTo({top: b.getBoundingClientRect().top + scrollY - 96, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"}); });
let svelati = new Set();
const occhio = window.IntersectionObserver && new IntersectionObserver(v => v.forEach(x => { if (!x.isIntersecting) return; const e = x.target; occhio.unobserve(e); svelati.add(e.dataset.nxjK); e.classList.add("nxj-ecco"); e.classList.remove("nxj-dopo"); setTimeout(() => e.classList.remove("nxj-ecco"), 800); }), {rootMargin: "0px 0px -12% 0px"});
function svela() {
  if (S.tab !== "oggi") { svelati = new Set(); return; }
  if (!occhio || tel.matches || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  pan.querySelectorAll(".nx-blocco,.pg-subito,:scope>.st-card:not(.nx-vista)").forEach(e => { if (e.dataset.nxjK) return; e.dataset.nxjK = (e.querySelector("h2") || e).textContent.slice(0, 40); if (svelati.has(e.dataset.nxjK)) return; e.classList.add("nxj-dopo"); occhio.observe(e); });
}
new MutationObserver(svela).observe(pan, {childList: true}); svela();

/* colonna calma: di base si vedono i gruppi, aperto solo quello in cui sei; chi li apre a mano li ritrova aperti */
})();
