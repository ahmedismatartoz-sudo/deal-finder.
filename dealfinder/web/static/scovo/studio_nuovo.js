/* Skovo Studio, aspetto nuovo (21/12): stesso gestionale, stessi dati, stessi tasti; cambia come si vede e come si muove.
   Si carica AL POSTO di studio_argento.js (la pagina la sceglie studio_api.pagina). Qui:
     - icone disegnate al posto delle emoji, titolo grande della sezione, colonna delle sezioni con la pillola che scorre;
     - Jarvis in un pannello a destra (PC) o nel foglio (telefono), acceso e spento sempre con Jarvis.vai();
     - viste rifatte: Oggi, Officina (bacheca), Agenda (settimana). Le altre sezioni restano quelle dei moduli.
   Nessuna chiamata nuova al server: le stesse di prima. Tutto quello che arriva dal server passa da esc(). */
(() => {
"use strict";
const St = window.Studio, Jv = window.Jarvis, $ = id => document.getElementById(id);
if (!St || !Jv || !$("st") || !$("st-jarvis")) return;
const {api, esc, eur, eur2, num, toast, mem, S} = St, L = x => Array.isArray(x) ? x.filter(y => y != null) : [], N = x => Number(x) || 0;
const root = $("st"), jar = $("st-jarvis"), pan = $("st-pannello"), top = document.querySelector(".st-top");
document.documentElement.classList.add("nx");
const fermo = matchMedia("(prefers-reduced-motion: reduce)"), tel = matchMedia("(max-width: 979px)");
const MOLLA = "cubic-bezier(.32,1.28,.45,1)", ESCE = "cubic-bezier(.22,.8,.2,1)";

/* ---------- icone (tratto 1,7, stile Lucide: licenza in studio-fonts-LICENSE.txt) ---------- */
const P = {
  oggi: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M6.3 17.7l-1.4 1.4M19.1 4.9l-1.4 1.4",
  chat: "M21 12a8 8 0 0 1-8 8H4l2-3a8 8 0 1 1 15-5z", agenda: "M7 3v4M17 3v4M3 10h18M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2",
  notifiche: "M6 9a6 6 0 0 1 12 0c0 6 2.5 7 2.5 7h-17S6 15 6 9M10 20a2 2 0 0 0 4 0",
  officina: "M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.6-3.6a6 6 0 0 1-7.9 7.9L6.6 20.4a2.1 2.1 0 0 1-3-3l6.8-6.8a6 6 0 0 1 7.9-7.9z",
  consegne: "M4 20V5M4 5c5-3 8 3 16 0v9c-8 3-11-3-16 0", magazzino: "M21 8l-9-5-9 5 9 5 9-5zM3 8v8l9 5 9-5V8M12 13v8",
  stock: "M5 11l1.6-4.5A2 2 0 0 1 8.5 5h7a2 2 0 0 1 1.9 1.5L19 11M5 11h14a2 2 0 0 1 2 2v4H3v-4a2 2 0 0 1 2-2M5 17v2M19 17v2M7 14h.01M17 14h.01",
  auto: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14M20 20l-4-4M8.5 11.2l1.8 1.8 3.4-3.6", permuta: "M4 8h14l-3-3M20 16H6l3 3",
  prezzi: "M20.6 13.4l-7.2 7.2a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8zM7.5 7.5h.01", commercianti: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7M2.5 20a6.5 6.5 0 0 1 13 0M16 4.3a3.5 3.5 0 0 1 0 6.4M18 14.2a6.5 6.5 0 0 1 3.5 5.8",
  portali: "M12 3l9 5-9 5-9-5 9-5zM3 12.5l9 5 9-5M3 17l9 5 9-5", germania: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
  inbox: "M3 13h5l1.5 3h5L16 13h5M5.5 5h13L21 13v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-5z", assistente: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16v4M17 18h4",
  crm: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8M4.5 20.5a7.5 7.5 0 0 1 15 0", posta: "M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1M3.5 6.5L12 13l8.5-6.5",
  fatture: "M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6", conti: "M4 20h16M6 16v-4M11 16V6M16 16v-7", planner: "M7 3v4M17 3v4M3 10h18M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2M8 15h3",
  social: "M18 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6M6 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6M18 22a3 3 0 1 0 0-6 3 3 0 0 0 0 6M8.6 10.5l6.8-4M8.6 13.5l6.8 4", video: "M4 6h10a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2M16 10.5l6-3.5v10l-6-3.5",
  sito: "M3 5h18v14H3zM3 9h18M6 7h.01M8.5 7h.01", su_misura: "M4 7h9M17 7h3M4 17h3M11 17h9M13 5v4M7 15v4", memoria: "M6 3h12v18l-6-4-6 4z", browser: "M4 4l7 17 2.3-7.2L20.5 11z",
  piu: "M12 5v14M5 12h14", camera: "M4 8h3l2-3h6l2 3h3v11H4zM12 10a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7", orologio: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M12 7v5l3.5 2", voce: "M4 9v6h4l5 4V5L8 9zM16.5 9a4 4 0 0 1 0 6M19 6.5a8 8 0 0 1 0 11",
  mic: "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3", matita: "M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19z", banca: "M3 9l9-5 9 5zM5 9v8M10 9v8M14 9v8M19 9v8M3 20h18",
  graffetta: "M20 11.5l-8 8a5 5 0 0 1-7-7l8.5-8.5a3.3 3.3 0 0 1 4.7 4.7L9.8 17a1.7 1.7 0 0 1-2.4-2.4L15 7", altro: "M5 12h.01M12 12h.01M19 12h.01", cerca: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14M20 20l-4-4", freccia: "M9 6l6 6-6 6",
  spunta: "M5 12.5l4.5 4.5L19 7.5", chiudi: "M6 6l12 12M18 6L6 18", invia: "M12 19V5M6 11l6-6 6 6", euro: "M18 6.5A7 7 0 1 0 18 17.5M4 10.5h9M4 13.5h8", utente_piu: "M10 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8M3 20.5a7 7 0 0 1 14 0M19 8v6M16 11h6",
  telefono: "M6 3h3l2 5-2.500 1.500a11 11 0 0 0 6 6L16 13l5 2v3a3 3 0 0 1-3 3A15 15 0 0 1 3 6a3 3 0 0 1 3-3",
  attenzione: "M12 4l9 16H3zM12 10v4M12 17h.01", regola: "M4 7h9M17 7h3M4 17h3M11 17h9M13 5v4M7 15v4"};
const ic = (k, cl = "") => `<svg class="nx-ic ${cl}" viewBox="0 0 24 24" aria-hidden="true"><path d="${P[k] || P.altro}"/></svg>`;
const uri = k => `url("data:image/svg+xml,${encodeURIComponent(`<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='#000' stroke-width='1.7' stroke-linecap='round' stroke-linejoin='round'><path d='${P[k]}'/></svg>`)}")`;
/* nelle barre l'icona è solo stile: il testo dei tasti resta quello che scrivono studio.js e Su misura */
const foglio = document.createElement("style");
foglio.textContent = Object.keys(P).map(k => `.nx [data-tab="${k}"]{--ic:${uri(k)}}`).join("") + `.nx [data-altro]{--ic:${uri("altro")}}.nx{--ic-cerca:${uri("cerca")};--ic-giu:${uri("freccia")}}`;
document.head.append(foglio);

/* le emoji rimaste nei testi dei moduli: icona se ne esiste una, altrimenti via */
const EMO = {"🔧": "officina", "📅": "agenda", "🙋": "utente_piu", "🚘": "permuta", "🚗": "stock", "🏷": "prezzi", "⏰": "orologio", "📷": "camera", "🔊": "voce", "💬": "chat", "✏": "matita", "🔔": "notifiche", "📦": "magazzino", "💶": "euro",
  "🏦": "banca", "🎙": "mic", "🎤": "mic", "📣": "social", "🌐": "sito", "🤝": "commercianti", "📎": "graffetta", "📧": "posta", "✉": "posta", "⏱": "orologio", "📱": "video", "📞": "telefono", "☎": "telefono", "🧩": "portali", "🔍": "cerca", "🔎": "cerca", "📄": "fatture", "📊": "conti", "🎬": "video", "🛒": "magazzino", "🇩": "germania"};
const EMOJI = /^\s*((?:[\u{1F000}-\u{1FAFF}]|[⏰⏱⏳✅✏✉☀⚙⚠☎])\uFE0F?(?:\u200D[\u{1F000}-\u{1FAFF}]\uFE0F?)*)\s*/u;
function pulisci(da) {
  if (da.nodeType === 3) da = da.parentElement;
  if (!da || !da.isConnected || da.closest("#st-chat, #ch, input, textarea, script, style, svg")) return;
  const w = document.createTreeWalker(da, NodeFilter.SHOW_TEXT), nodi = [];
  while (w.nextNode()) if (EMOJI.test(w.currentNode.data)) nodi.push(w.currentNode);
  for (const t of nodi) {
    const casa = t.parentElement && t.parentElement.closest("button,a,h2,h3,h4,label,summary,.st-tag,.st-lista-ic,.st-guida-ic,.st-coll-perm,th,p,span,small");
    /* i nomi scelti dal salone (Su misura li riscriverebbe: giro senza fine) e le parole dei clienti restano come sono */
    if (!casa || casa.closest("[data-sm-orig],.ib-t,.ib-chi,.ib-bolla,pre,.crm-msg,.ss-testo")) continue;
    const e = EMOJI.exec(t.data)[1].replace(/\uFE0F/g, ""), k = EMO[[...e][0]];
    t.data = t.data.replace(EMOJI, "");
    if (k && casa.closest("button,a,label,summary,.st-lista-ic,.st-guida-ic,.pm-grande") && !casa.matches(".st-tag")) { const s = document.createElement("template"); s.innerHTML = ic(k); t.before(s.content); }
  }
}

/* ---------- movimento ---------- */
const anima = (el, da, a, o) => { if (fermo.matches || !el || !el.animate) return null; return el.animate([da, a], {duration: 420, easing: ESCE, fill: "backwards", ...o}); };
function conta(el) {                                                   /* i numeri salgono fino al valore, con le stesse cifre finali */
  if (fermo.matches || el.dataset.nxC || !el.firstChild || el.childNodes.length > 1 || el.firstChild.nodeType !== 3) return;
  const nodo = el.firstChild, fine = nodo.data, m = /-?\d[\d.]*(?:,\d+)?/.exec(fine); if (!m) return; el.dataset.nxC = "1";
  const v = Number(m[0].replace(/\./g, "").replace(",", ".")); if (!isFinite(v) || !v) return;
  const dec = (m[0].split(",")[1] || "").length, t0 = performance.now(), dur = 650;
  const scrivi = x => { const [i, d] = Math.abs(x).toFixed(dec).split("."); return i.replace(/\B(?=(\d{3})+(?!\d))/g, ".") + (d ? "," + d : ""); };
  let scritto = fine;                                                  /* si scrive nel nodo di testo: nessun modulo si rimette al lavoro a ogni cifra */
  const passo = t => { if (nodo.data !== scritto || nodo.parentNode !== el) return; const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 4);
    nodo.data = scritto = k < 1 ? fine.replace(m[0], (v < 0 ? "-" : "") + scrivi(v * e)) : fine; if (k < 1) requestAnimationFrame(passo); };
  requestAnimationFrame(passo);
}
let sezVista = "";
function entra() {                                                     /* la sezione nuova: blocchi uno dopo l'altro, poi i numeri */
  const nuova = sezVista !== S.tab; sezVista = S.tab;
  if (!nuova) return;
  const pezzi = [...pan.querySelectorAll(".nx-entra, :scope > .st-card:not(.nx-vista)")].slice(0, 14);
  pezzi.forEach((e, i) => anima(e, {opacity: 0, transform: "translateY(14px)"}, {opacity: 1, transform: "none"}, {delay: 30 + i * 38, duration: 520}));
  pan.querySelectorAll(".st-riga,.st-tab tr").forEach((e, i) => { if (i < 16) anima(e, {opacity: 0, transform: "translateY(8px)"}, {opacity: 1, transform: "none"}, {delay: 90 + i * 22, duration: 380}); });
  pan.querySelectorAll(".st-num b,.nx-cifra,.co-grande,.co-kpi b").forEach(conta);
}
/* pressione: una molla corta su ogni tasto, dal punto in cui si tocca */
document.addEventListener("pointerdown", e => {
  const b = e.target.closest && e.target.closest(".st-btn,.st-chip,.st-ico,.pg-g,.nx-metrica,.nx-tasto,.nx-sch,.nx-seg button,#st-tabs [data-tab]"); if (!b || fermo.matches) return;
  const grande = b.offsetWidth > 260, via = () => { b.style.removeProperty("scale"); removeEventListener("pointerup", via); removeEventListener("pointercancel", via); };
  b.style.scale = grande ? ".985" : ".95"; addEventListener("pointerup", via); addEventListener("pointercancel", via);
}, {passive: true});

/* ---------- colonna: la pillola scorre dalla sezione di prima a quella nuova ---------- */
const nav = $("st-tabs"); let yPrima = null, pillola = null;
function muoviPillola() {
  const b = nav.querySelector('button[data-tab][aria-current="true"]:not(.st-gr-via)'); if (tel.matches) { yPrima = null; return; }
  const y = b ? b.offsetTop : 0, h = b ? b.offsetHeight : 0; if (!h) { if (pillola) pillola.style.height = "0"; yPrima = null; return; }
  if (!pillola || pillola.parentNode !== nav) { pillola = document.createElement("i"); pillola.className = "nx-pillola"; pillola.setAttribute("aria-hidden", "true"); nav.prepend(pillola); }
  pillola.style.height = h + "px"; pillola.style.transform = `translateY(${y}px)`;
  if (yPrima != null && yPrima !== y) anima(pillola, {transform: `translateY(${yPrima}px)`}, {transform: `translateY(${y}px)`}, {duration: 480, easing: MOLLA});
  yPrima = y;
}
let giroP = 0;                                                         /* anche quando Su misura toglie o sposta una sezione e quando un gruppo si chiude */
new MutationObserver(rs => { if (rs.every(r => r.type === "childList" && [...r.addedNodes, ...r.removedNodes].every(n => n === pillola))) return; cancelAnimationFrame(giroP); giroP = requestAnimationFrame(muoviPillola); })
  .observe(nav, {childList: true, subtree: true, attributes: true, attributeFilter: ["class", "hidden", "aria-current"]});
addEventListener("resize", () => { yPrima = null; muoviPillola(); });
nav.addEventListener("click", () => requestAnimationFrame(muoviPillola));

/* ---------- titolo della sezione ---------- */
const testa = document.createElement("header"); testa.className = "nx-testa"; testa.innerHTML = '<div><p></p><h1></h1></div>'; pan.before(testa);
const maiusc = s => s ? s[0].toUpperCase() + s.slice(1) : s;
function titolo() {
  const b = nav.querySelector(`[data-tab="${CSS.escape(S.tab)}"]`), nome = b ? b.textContent.trim() : "Studio", h = new Date().getHours();
  const oggi = S.tab === "oggi", chi = (S.info && S.info.nome) || "";
  const t = oggi ? (h < 5 || h >= 18 ? "Buonasera" : h < 13 ? "Buongiorno" : "Buon pomeriggio") + (chi ? ", " + chi : "") : nome;
  const p = oggi ? maiusc(new Date().toLocaleDateString("it-IT", {weekday: "long", day: "numeric", month: "long"})) : "";
  const h1 = testa.querySelector("h1"), sotto = testa.querySelector("p");
  if (sotto.textContent !== p) sotto.textContent = p; sotto.hidden = !p;
  if (h1.textContent !== t) { h1.textContent = t; anima(testa, {opacity: 0, transform: "translateY(10px)"}, {opacity: 1, transform: "none"}, {duration: 460}); }
  /* il titolo grande c'è già: quello uguale dentro il primo riquadro non si ripete */
  const c = pan.querySelector(".st-card:not(.pg-subito) > h2");
  if (c && c.textContent.replace(EMOJI, "").trim().toLowerCase() === nome.toLowerCase()) c.classList.add("nx-doppio");
}

/* ---------- pezzi comuni ---------- */
const ora = s => { const m = /^\d{4}-\d{2}-\d{2}[T ](\d{2}:\d{2})/.exec(String(s || "")); return m ? m[1] : ""; };
const giorno = d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
const linkOk = u => /^(https?:\/\/|mailto:|tel:|\/(?![\/\\]))/i.test(String(u ?? "").trim()), sicuro = u => linkOk(u) ? esc(String(u).trim()) : "#";
const STATI = [["aperto", "Da iniziare"], ["in_lavorazione", "In lavorazione"], ["attesa_ricambi", "Attesa ricambi"], ["pronto", "Pronte"]];
const nomeStato = k => (STATI.find(x => x[0] === k) || [k, maiusc(String(k || "").replace(/_/g, " "))])[1];
const sottoApp = a => esc([a.cliente, [a.marca, a.modello, a.targa].filter(Boolean).join(" ")].filter(Boolean).join(" · "));
const veic = l => [l.marca, l.modello].filter(Boolean).join(" ") || l.veicolo || "Veicolo";
const vuoto = (t, b = "") => `<div class="nx-vuoto"><p>${esc(t)}</p>${b}</div>`;
const blocco = (cl, t, corpo, link, punto) => `<section class="st-card nx-blocco nx-entra ${cl}"${punto ? ` data-sm-punto="${punto}"` : ""}><div class="nx-bt"><h2>${esc(t)}</h2>${link || ""}</div>${corpo}</section>`;
const vai = (tab, t) => `<button type="button" class="nx-tasto" data-tab="${tab}">${esc(t)}${ic("freccia")}</button>`;
const metrica = (id, tab, et, v, sotto, tono, extra = "") => `<button type="button" class="nx-metrica" id="nx-m-${id}" data-tab="${tab}" ${extra}><small>${esc(et)}</small><b class="nx-cifra">${v}</b><span class="${tono || ""}">${sotto}</span></button>`;

/* ---------- Oggi ---------- */
async function vistaOggi() {
  const pre = S.pre; S.pre = null;
  const ok = x => { if (x instanceof Error) throw x; return x || {}; };
  const attesaLavori = api("/api/studio/lavori").catch(() => null);
  const [r, ag] = (await Promise.all(pre ? [pre.r, pre.ag] : [api("/api/studio/riepilogo"), api("/api/studio/agenda?giorno=oggi")])).map(ok);
  if (S.avvisiPronti) { const a = S.avvisiPronti; S.avvisiPronti = null; await a; }
  const av = L(S.avvisi), app = L(ag.appuntamenti), pronte = L(r.lavori_pronti_da_avvisare).length, attesa = L(r.lavori_in_attesa_ricambi).length;
  const niente = !N(r.lavori_aperti) && !N(r.auto_in_vendita) && !app.length && !L(r.appuntamenti_oggi).length && !av.length;
  if (niente) { S.pre = {r: Promise.resolve(r), ag: Promise.resolve(ag)}; return tabOggi(); }         /* primo giorno: resta l'accoglienza di sempre */
  S.oggiVuoto = false; const scorta = N(r.ricambi_sotto_scorta);
  const [lista, lavori] = await Promise.all([daCompletare(), attesaLavori]);
  dispatchEvent(new CustomEvent("studio:today", {detail: r}));
  const lav = L((lavori || {}).lavori), adesso = new Date().toTimeString().slice(0, 5);
  const prossimo = app.find(a => ora(a.inizio) >= adesso);
  const strip = `<div class="nx-strip nx-entra" data-sm-punto="oggi.numeri">
    ${metrica("app", "agenda", "Appuntamenti", num(app.length || L(r.appuntamenti_oggi).length), prossimo ? `Prossimo alle ${esc(ora(prossimo.inizio))}` : "Nessun altro oggi")}
    ${metrica("off", "officina", "In officina", num(r.lavori_aperti), pronte ? `${num(pronte)} ${pronte === 1 ? "pronta" : "pronte"} da consegnare` : attesa ? `${num(attesa)} in attesa di ricambi` : "Tutto in corso", pronte ? "verde" : "")}
    ${metrica("stk", "stock", "In vendita", num(r.auto_in_vendita), N(r.auto_ferme_oltre_60) ? `${num(r.auto_ferme_oltre_60)} ferme da 60 giorni` : "Nessuna ferma", N(r.auto_ferme_oltre_60) ? "arancio" : "")}
    ${metrica("inc", "fatture", "Da incassare", '<i class="nx-osso"></i>', "&nbsp;", "", 'data-pg-ffiltro="da_incassare"')}</div>`;
  const fare = av.map(a => { const x = a.dati || {}; return `<div class="st-riga nx-fare"><span class="nx-punto ${a.urgente ? "rosso" : ""}" aria-hidden="true"></span><div class="t"><b>${esc(a.titolo)}</b><small>${esc(a.testo || "")}</small></div>
      <div class="n">${linkOk(x.whatsapp) ? `<a class="st-btn pic" href="${sicuro(x.whatsapp)}" target="_blank" rel="noopener">WhatsApp</a>` : ""}
      ${linkOk(x.link) ? `<a class="st-btn pic leggero" href="${sicuro(x.link)}" target="_blank" rel="noopener">Apri</a>` : ""}
      ${x.ricerca_auto ? `<button class="st-btn pic leggero" data-pro-via="${esc(x.ricerca_auto)}" data-pro-avviso="${esc(a.id)}">Non mi serve</button>` : ""}
      <button class="nx-fatto" data-letto="${esc(a.id)}" aria-label="Segna come visto" title="Segna come visto">${ic("spunta")}</button></div></div>`; }).join("");
  const passati = app.filter(a => ora(a.inizio) && ora(a.inizio) < adesso).length;
  const linea = app.map((a, i) => `${i === passati && passati ? `<div class="nx-adesso" aria-hidden="true"><span>${esc(adesso)}</span></div>` : ""}<div class="st-riga nx-app ${i < passati ? "fatto" : ""}"><time>${esc(ora(a.inizio) || "–")}</time><i class="nx-tipo ${esc(a.tipo || "")}"></i><div class="t"><b>${esc(a.titolo)}</b>
      <small>${sottoApp(a)}</small></div><div class="n">${a.fonte === "studio" ? `<button class="nx-fatto" data-app-fatto="${esc(a.id)}" aria-label="Segna fatto" title="Segna fatto">${ic("spunta")}</button>` : ""}</div></div>`).join("");
  const n = Object.fromEntries(STATI.map(([k]) => [k, lav.filter(l => l.stato === k).length])), tot = Math.max(1, Object.values(n).reduce((a, b) => a + b, 0));
  const officina = `<div class="nx-stati">${STATI.map(([k, t]) => `<button type="button" data-tab="officina" style="--q:${n[k] / tot}"><i class="s-${k}"></i><span>${esc(t)}</span><b class="nx-cifra">${num(n[k])}</b></button>`).join("")}</div>${scorta ? `<button type="button" class="nx-scorta" data-tab="magazzino">${ic("magazzino")}<span>Ricambi sotto scorta</span><b>${num(scorta)}</b>${ic("freccia")}</button>` : ""}
    ${lav.filter(l => l.stato === "pronto").slice(0, 3).map(l => `<div class="st-riga st-click nx-pronta" data-lavoro="${esc(l.id)}"><div class="t"><b>${esc(veic(l))}</b><small>${esc([l.cliente, l.descrizione].filter(Boolean).join(" · "))}</small></div><div class="n"><span class="st-tag pronto" hidden>Pronto</span></div></div>`).join("")}`;
  setTimeout(riempiSoldi, 0);
  return `${subito || '<div class="nx-posto" aria-hidden="true"></div>'}${guidaHtml()}<div class="nx-vista nx-oggi">${strip}<div class="nx-due"><div>
      ${blocco("nx-dafare", "Da fare", fare || vuoto("Niente in sospeso. Promemoria, ricambi arrivati e clienti da richiamare compaiono qui."), av.length > 1 ? '<button type="button" class="nx-tasto" data-pg-tutti>Tutti visti</button>' : "", "oggi.avvisi")}
      ${blocco("", "Agenda di oggi", app.length ? `<div class="nx-linea">${linea}</div>` : vuoto("Niente in agenda oggi.", '<button class="st-btn leggero" data-az="nuovo-app">Nuovo appuntamento</button>'), `<div class="nx-due-t"><button type="button" class="nx-tasto nx-riep" data-az="briefing" data-sm-punto="oggi.riepilogo_voce" aria-label="Riepilogo a voce">${ic("voce")}<span>${tel.matches ? "Ascolta" : "Riepilogo a voce"}</span></button>${vai("agenda", "Settimana")}</div>`, "oggi.agenda")}
    </div><div>
      ${lavori || scorta ? blocco("", "Officina", lavori ? officina : officina.replace(/^<div class="nx-stati">[\s\S]*?<\/div>/, ""), vai("officina", "Bacheca")) : ""}
      <section class="st-card nx-blocco nx-entra nx-mese" id="nx-mese"><div class="nx-bt"><h2>Questo mese</h2>${vai("conti", "Conti")}</div><i class="nx-osso l"></i><i class="nx-osso"></i></section>
    </div></div></div>${lista}`;
}
let subito = "";                                                       /* «Fai subito» di prima: Oggi si ridisegna senza saltare (il modulo la rimette solo se manca) */
async function riempiSoldi() {
  const gia = [S.dati.nx_scadenze, S.dati.nx_mese].every(x => x) && Date.now() - ((S.datiAt || {}).nx_scadenze || 0) < 30000;
  const [sc, c] = gia ? [S.dati.nx_scadenze, S.dati.nx_mese] : await Promise.all([prendi("nx_scadenze", "/api/studio/crm/scadenze?periodo=settimana").catch(() => null), prendi("nx_mese", "/api/studio/conti/riepilogo?periodo=mese").catch(() => null)]);
  const m = $("nx-m-inc"), q = $("nx-mese");
  if (m) { const a = (sc || {}).da_incassare || {}, b = m.querySelector("b"), s = m.querySelector("span");
    if (a.totale == null) { m.hidden = true; m.parentElement.classList.add("tre"); }
    else { b.textContent = eur(a.totale); if (!gia) conta(b); s.textContent = N(a.scaduto) ? eur(a.scaduto) + " già scaduti" : "Questa settimana"; s.className = N(a.scaduto) ? "rosso" : ""; } }
  if (!q) return;
  if (!c || c.utile == null) { q.hidden = true; return; }
  const v = [["Auto", (c.salone || {}).margine], ["Officina", (c.officina || {}).margine], ["Spese", -N((c.spese || {}).totale || Object.values((c.spese || {}).per_categoria || {}).reduce((a, b) => a + N(b), 0))]], max = Math.max(1, ...v.map(x => Math.abs(N(x[1]))));
  q.innerHTML = `<div class="nx-bt"><h2>Questo mese</h2>${vai("conti", "Conti")}</div><div class="nx-utile"><b class="nx-cifra">${eur(c.utile)}</b>${Math.abs(N(c.differenza)) >= 1 ? `<span class="${N(c.differenza) > 0 ? "verde" : "rosso"}">${N(c.differenza) > 0 ? "+" : "−"}${eur(Math.abs(c.differenza))}</span>` : ""}<small>utile prima delle tasse</small></div>
    <div class="nx-barre">${v.map(([t, x], i) => `<div><span>${t}</span><i><u class="${N(x) < 0 ? "meno" : ""}" style="--w:${Math.abs(N(x)) / max};--d:${i * 90}ms"></u></i><b>${N(x) < 0 ? "−" : ""}${eur(Math.abs(N(x)))}</b></div>`).join("")}</div>`;
  if (gia) q.classList.add("nx-fermo"); else q.querySelectorAll(".nx-cifra").forEach(conta);
}

/* ---------- Officina: bacheca (si trascina da una colonna all'altra) o elenco ---------- */
const seg = (k, v, op) => `<div class="nx-seg" role="group" data-nx-seg="${k}">${op.map(([a, t, n]) => `<button type="button" data-v="${a}" aria-pressed="${a === v}">${esc(t)}${n != null ? `<i>${num(n)}</i>` : ""}</button>`).join("")}</div>`;
const scheda = l => `<article class="nx-sch" data-lavoro="${esc(l.id)}" draggable="true" tabindex="0"><div class="t"><b>${esc(veic(l))}</b><small>${esc([l.targa, l.cliente].filter(Boolean).join(" · "))}</small><p>${esc(l.descrizione || "")}</p></div>
  <div class="n"><span class="st-tag ${esc(l.stato)}">${esc(nomeStato(l.stato))}</span><span class="nx-num">#${esc(l.numero)}</span>${l.ore_in_corso ? `<span class="nx-ore" title="Ore in corso">${ic("orologio")}</span>` : ""}<b>${l.totale == null ? "" : eur(l.totale)}</b></div></article>`;
async function vistaOfficina() {
  const d = await prendi("officina", "/api/studio/lavori"), lav = L(d.lavori); if (!lav.length) return tabOfficina();
  const modo = mem.get("nx.officina") || "bacheca", fil = mem.get("nx.officina_stato") || "tutti";
  const n = k => lav.filter(l => l.stato === k).length, altri = lav.filter(l => !STATI.some(([k]) => k === l.stato));
  const testata = `<div class="nx-barra nx-entra"><div class="st-azioni"><button class="st-btn" data-az="accetta">${ic("camera")}Accetta da libretto</button><button class="st-btn leggero" data-az="nuovo-lavoro">${ic("piu")}Scheda</button></div>
    ${seg("officina", modo, [["bacheca", "Bacheca"], ["elenco", "Elenco"]])}</div>
    <div class="nx-solo-tel">${seg("officina_stato", fil, [["tutti", "Tutte", lav.length], ...STATI.map(([k, t]) => [k, t, n(k)])])}</div>`;
  const visti = tel.matches && fil !== "tutti" ? lav.filter(l => l.stato === fil) : lav;
  const corpo = modo === "elenco" || tel.matches ? `<section class="st-card nx-entra">${visti.map(l => rigaLavoro(l)).join("") || vuoto("Nessuna scheda qui.")}</section>`
    : `<div class="nx-bacheca">${STATI.map(([k, t]) => `<section class="nx-colonna nx-entra" data-stato="${k}"><h3><i class="s-${k}"></i>${esc(t)}<span>${num(n(k))}</span></h3><div>${lav.filter(l => l.stato === k).map(scheda).join("")}</div></section>`).join("")}</div>
      ${altri.length ? `<section class="st-card nx-entra"><h2>Altre schede</h2>${altri.map(l => rigaLavoro(l)).join("")}</section>` : ""}`;
  return `<div class="st-card nx-vista nx-officina">${testata}${corpo}</div>`;
}
/* trascinare: stesso cambio di stato del menu dentro la scheda; se il server dice di no la scheda torna indietro */
let presa = null;
document.addEventListener("dragstart", e => { const s = e.target.closest && e.target.closest(".nx-sch[draggable=true]"); if (!s || !s.dataset.lavoro || !e.dataTransfer) return; presa = s; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", s.dataset.lavoro); requestAnimationFrame(() => s.classList.add("presa")); });
document.addEventListener("dragend", () => { if (presa) presa.classList.remove("presa"); presa = null; document.querySelectorAll(".nx-colonna.sopra").forEach(c => c.classList.remove("sopra")); });
document.addEventListener("dragover", e => { const c = presa && e.target.closest && e.target.closest(".nx-colonna"); document.querySelectorAll(".nx-colonna.sopra").forEach(x => x !== c && x.classList.remove("sopra")); if (c) { e.preventDefault(); c.classList.add("sopra"); } });
document.addEventListener("drop", async e => {
  const c = presa && e.target.closest && e.target.closest(".nx-colonna"); if (!c) return; e.preventDefault();
  const s = presa, da = s.closest(".nx-colonna"), stato = c.dataset.stato; if (da === c) return;
  const posti = [...document.querySelectorAll(".nx-sch")].map(x => [x, x.getBoundingClientRect()]);
  const segna = k => { const t = s.querySelector(".n .st-tag"); t.className = "st-tag " + k; t.textContent = nomeStato(k); };
  const metti = col => { col.querySelector(":scope > div").prepend(s); segna(col.dataset.stato); document.querySelectorAll(".nx-colonna").forEach(k => { k.querySelector("h3 span").textContent = k.querySelectorAll(".nx-sch").length; });
    posti.forEach(([x, r]) => { if (x === s) return; const q = x.getBoundingClientRect(); if (r.top !== q.top) anima(x, {transform: `translateY(${r.top - q.top}px)`}, {transform: "none"}, {duration: 420, easing: MOLLA}); });
    anima(s, {transform: "scale(1.05)"}, {transform: "none"}, {duration: 420, easing: MOLLA}); };
  metti(c); s.draggable = false;                                       /* finché il server non risponde la scheda non si riprende */
  try { const o = (await api(`/api/studio/lavori/${encodeURIComponent(s.dataset.lavoro)}/stato`, {body: {stato}})) || {}; if (o.ok === false) throw new Error(o.motivo || "Non si può fare");
    delete S.dati.officina; s.querySelector(".pg-tasti")?.remove(); toast(`${s.querySelector(".t b").textContent}: ${nomeStato(stato).toLowerCase()}`, "ok"); }
  catch (x) { delete S.dati.officina; metti(da); toast(x.message, "errore"); }
  finally { s.draggable = true; }
});
/* il tasto «Pronta» sulla scheda cambia lo stato ma non la colonna: la scheda va dov'è giusto, con i suoi tasti */
function rimettiColonne() {
  let mosse = 0;
  pan.querySelectorAll(".nx-officina .nx-sch").forEach(s => { const t = s.querySelector(".n > .st-tag"), da = s.closest(".nx-colonna"), k = t && STATI.find(([x]) => t.classList.contains(x)), a = k && da && k[0] !== da.dataset.stato && pan.querySelector(`.nx-officina .nx-colonna[data-stato="${k[0]}"]`);
    if (!a) return; mosse++; a.querySelector(":scope > div").prepend(s); anima(s, {transform: "scale(1.05)"}, {transform: "none"}, {duration: 420, easing: MOLLA}); });
  if (mosse) pan.querySelectorAll(".nx-officina .nx-colonna").forEach(k => { k.querySelector("h3 span").textContent = k.querySelectorAll(".nx-sch").length; });
}
document.addEventListener("keydown", e => { if (e.key === "Enter" && !e.repeat && e.target.classList && e.target.classList.contains("nx-sch")) e.target.click(); });
document.addEventListener("click", e => {
  const b = e.target.closest && e.target.closest("[data-nx-seg] button"); if (!b) return;
  const s = b.parentElement, prima = s.querySelector('[aria-pressed="true"]'); if (prima === b) return;
  const k = s.dataset.nxSeg, da = prima && prima.getBoundingClientRect().left - s.getBoundingClientRect().left, w = prima && prima.offsetWidth;
  mem.set("nx." + k, b.dataset.v); segDa = {k, da, w}; sezVista = S.tab; St.rendiTab();
});
let segDa = null;
function muoviSeg() {
  pan.querySelectorAll(".nx-seg").forEach(s => { const a = s.querySelector('[aria-pressed="true"]'); if (!a) return; const x = a.offsetLeft, w = a.offsetWidth; let i = s.querySelector(":scope > u"); if (!i) { i = document.createElement("u"); s.prepend(i); }
    i.style.width = w + "px"; i.style.transform = `translateX(${x}px)`;
    if (segDa && segDa.k === s.dataset.nxSeg && segDa.w) anima(i, {transform: `translateX(${segDa.da}px)`, width: segDa.w + "px"}, {transform: `translateX(${x}px)`, width: w + "px"}, {duration: 440, easing: MOLLA}); });
  segDa = null;
}

/* ---------- Agenda: la settimana ---------- */
async function vistaAgenda() {
  const d = await prendi("agenda", "/api/studio/agenda?giorno=oggi&giorni=7"), app = L(d.appuntamenti);
  const oggi = new Date(), gg = [...Array(7)].map((_, i) => { const x = new Date(oggi); x.setDate(x.getDate() + i); return x; });
  const di = x => app.filter(a => String(a.inizio || "").slice(0, 10) === giorno(x)), chiavi = gg.map(giorno), senza = app.filter(a => !ora(a.inizio) || !chiavi.includes(String(a.inizio).slice(0, 10)));   /* senza ora o fuori dai 7 giorni: sotto, mai spariti */
  const bar = `<div class="nx-barra nx-entra"><div class="st-azioni"><button class="st-btn" data-az="nuovo-app">${ic("piu")}Appuntamento</button></div><p class="nx-nota">${app.length === 1 ? "1 appuntamento" : num(app.length) + " appuntamenti"} nei prossimi 7 giorni</p></div>`;
  const fatto = a => a.fonte === "studio" ? `<button class="nx-fatto" data-app-fatto="${esc(a.id)}" aria-label="Segna fatto" title="Segna fatto">${ic("spunta")}</button>` : "";
  const data = a => { const x = new Date(String(a.inizio || "").slice(0, 10) + "T12:00"); return isNaN(x) ? "" : maiusc(x.toLocaleDateString("it-IT", {weekday: "short", day: "numeric", month: "short"})); };
  const resto = senza.length ? blocco("", "Senza orario", senza.map(e => `<div class="st-riga"><div class="t"><b>${esc(e.titolo)}</b><small>${[data(e), ora(e.inizio)].filter(Boolean).join(" ") || "Data da fissare"}${sottoApp(e) ? " · " + sottoApp(e) : ""}</small></div><div class="n">${fatto(e)}</div></div>`).join("")) : "";
  if (tel.matches) return `<div class="st-card nx-vista nx-agenda">${bar}${gg.filter((x, i) => i === 0 || di(x).some(a => ora(a.inizio))).map(x => blocco("", maiusc(x.toLocaleDateString("it-IT", {weekday: "long", day: "numeric", month: "long"})),
    di(x).filter(a => ora(a.inizio)).map(a => `<div class="st-riga nx-app"><time>${esc(ora(a.inizio) || "–")}</time><i class="nx-tipo ${esc(a.tipo || "")}"></i><div class="t"><b>${esc(a.titolo)}</b><small>${sottoApp(a)}</small></div><div class="n">${fatto(a)}</div></div>`).join("") || vuoto("Libera."))).join("")}${resto}</div>`;
  const ore = app.map(a => parseInt(ora(a.inizio), 10)).filter(x => !isNaN(x)), da = Math.min(8, ...ore), a = Math.max(19, ...ore.map(x => x + 1)), H = 58;
  const pos = t => (N(t.slice(0, 2)) + N(t.slice(3, 5)) / 60 - da) * H, adesso = pos(oggi.toTimeString().slice(0, 5));
  const col = x => { const v = di(x).filter(e => ora(e.inizio)).sort((p, q) => ora(p.inizio) < ora(q.inizio) ? -1 : 1); let fine = -1, cor = 0;
    return v.map(e => { const y = pos(ora(e.inizio)), h = Math.max(40, (N(e.durata_min) || 60) / 60 * H - 4); cor = y < fine ? cor + 1 : 0; fine = Math.max(fine, y + h);
      return `<div class="nx-ev ${esc(e.tipo || "")}" style="top:${y}px;height:${h}px;${cor ? `left:${Math.min(cor, 2) * 28}%;` : ""}" title="${esc([ora(e.inizio), e.titolo, e.cliente, [e.marca, e.modello, e.targa].filter(Boolean).join(" ")].filter(Boolean).join(" · "))}"><time>${esc(ora(e.inizio))}</time><b>${esc(e.titolo)}</b><small>${sottoApp(e)}</small>${fatto(e)}</div>`; }).join(""); };
  return `<div class="st-card nx-vista nx-agenda">${bar}<section class="nx-sett nx-entra"><div class="nx-gg"><span></span>${gg.map((x, i) => `<div class="${i ? "" : "oggi"}"><small>${esc(x.toLocaleDateString("it-IT", {weekday: "short"}))}</small><b>${x.getDate()}</b></div>`).join("")}</div>
    <div class="nx-ore-g" style="--h:${H}px;height:${(a - da) * H}px"><div class="nx-ore-c">${[...Array(a - da)].map((_, i) => `<span style="top:${i * H}px">${i ? String(da + i).padStart(2, "0") + ":00" : ""}</span>`).join("")}</div>
      ${gg.map((x, i) => `<div class="nx-g">${col(x)}${!i && adesso > 0 && adesso < (a - da) * H ? `<i class="nx-ora" data-da="${da}" data-h="${H}" style="top:${adesso}px"></i>` : ""}</div>`).join("")}</div></section>
    ${resto}</div>`;
}
/* ---------- Stock: una riga per auto, tasti sulla riga ---------- */
async function vistaStock() {
  const d = await prendi("stock", "/api/studio/stock"), auto = L(d.auto); if (!auto.length) return tabStock();
  const ferme = auto.filter(a => N(a.giorni) > 60), bozze = auto.filter(a => a.stato === "bozza"), ord = mem.get("nx.stock_ordine") || "giorni";
  let fil = mem.get("nx.stock") || "tutte"; if (fil === "bozze" && !bozze.length) fil = "tutte";       /* l'ultima bozza è andata in vendita: niente elenco vuoto senza un tasto acceso */
  const v = (fil === "ferme" ? ferme : fil === "bozze" ? bozze : auto).slice().sort((a, b) => N(b[ord === "margine" ? "margine_previsto" : ord]) - N(a[ord === "margine" ? "margine_previsto" : ord]));
  const mg = auto.reduce((s, a) => s + N(a.margine_previsto), 0);
  const foto = a => L(a.foto).length && /^\/salone-foto\//.test(a.foto[0]) ? `<button type="button" class="nx-foto" data-stock-foto="${esc(a.id)}" title="Vedi le ${esc(L(a.foto).length)} foto"><img src="${sicuro(a.foto[0])}" alt="Foto di ${esc(veic(a))}" loading="lazy">${L(a.foto).length > 1 ? `<i>${num(L(a.foto).length)}</i>` : ""}</button>` : `<span class="nx-foto" title="Questa auto non ha ancora foto">${ic("stock")}</span>`;
  const riga = a => { const g = N(a.giorni), nome = veic(a);
    return `<div class="st-riga nx-auto" data-pg-auto="${esc(a.id)}" data-pg-prezzo="${esc(a.prezzo ?? "")}" data-pg-nome="${esc(nome)}" data-pg-targa="${esc(a.targa || "")}" data-nx-q="${esc((nome + " " + (a.targa || "")).toLowerCase())}">
      ${foto(a)}<div class="t"><b>${esc(nome)}</b><small>${esc([a.anno, a.km != null ? num(a.km) + " km" : "", a.targa].filter(Boolean).join(" · "))}</small>${portaliPrezzo(a.portali)}</div>
      <div class="nx-gio ${g > 60 ? "fermo" : g > 30 ? "medio" : ""}"><b>${num(a.giorni)}</b> giorni<i><u style="--w:${Math.min(1, g / 90)}"></u></i></div>
      <div class="nx-mar">${a.stato === "bozza" ? '<span class="st-tag urg">Bozza</span>' : `<small>margine</small>${eur(a.margine_previsto)}`}</div><div class="nx-pre">${eur(a.prezzo)}</div>
      <div class="nx-az"><button type="button" class="st-btn pic leggero" data-pg-apri="prezzo">Prezzo</button><button type="button" class="st-btn pic leggero" data-pg-apri="venduta">Venduta</button></div></div>`; };
  return `<div class="st-card nx-vista nx-stock"><div class="nx-strip tre nx-entra nx-ferma"><div class="nx-metrica"><small>In vendita</small><b class="nx-cifra">${num(d.totale ?? auto.length)}</b></div><div class="nx-metrica"><small>Valore a listino</small><b class="nx-cifra">${eur(d.valore_vendita)}</b></div><div class="nx-metrica"><small>Margine previsto</small><b class="nx-cifra">${eur(mg)}</b></div></div>
    <div class="nx-barra nx-entra">${seg("stock", fil, [["tutte", "Tutte", auto.length], ["ferme", "Ferme da 60 giorni", ferme.length], ...(bozze.length ? [["bozze", "Bozze", bozze.length]] : [])])}
      <div class="st-azioni"><label class="nx-cerca pg-stock-r"><input type="search" id="pg-stock-q" value="${esc(cercaStock)}" enterkeyhint="search" placeholder="Modello o targa" aria-label="Cerca nello stock"></label>${ferme.length ? '<button class="st-btn leggero" data-tab="prezzi">Rivedi prezzi</button>' : ""}<a class="st-btn" href="/gestionale#aggiungi">${ic("piu")}Auto nuova</a></div></div>
    <section class="st-card nx-entra nx-lista"><div class="nx-ord"><span>Ordina per</span>${seg("stock_ordine", ord, [["giorni", "Giorni"], ["prezzo", "Prezzo"], ["margine", "Margine"]])}</div>${v.map(riga).join("") || vuoto("Nessuna auto qui.")}<p class="nx-nota nx-niente" hidden>Nessuna auto con questo nome o targa.</p></section>
    <p class="nx-nota nx-gest">Foto, annunci e dati dell'auto si cambiano nel <a href="/gestionale">gestionale</a>.</p></div>`;
}
/* la ricerca si chiama come nella pagina classica (pg-stock-q): la riempie anche Jarvis con «cerca la Golf nello stock»; resta dopo un cambio di prezzo */
let cercaStock = "";
function filtraStock() {
  const q = cercaStock.toLowerCase().trim(), t = q.replace(/\s/g, ""), righe = [...pan.querySelectorAll(".nx-auto")];
  righe.forEach(r => { const via = !!q && !r.dataset.nxQ.includes(q) && !r.dataset.nxQ.replace(/\s/g, "").includes(t); r.hidden = via; const f = r.nextElementSibling; if (f && f.classList.contains("pg-form-box")) f.hidden = via; });
  const n = pan.querySelector(".nx-niente"); if (n) n.hidden = !q || !righe.length || righe.some(r => !r.hidden);
}
document.addEventListener("input", e => { if (e.target.id !== "pg-stock-q") return; cercaStock = e.target.value; filtraStock(); });

/* ---------- Clienti: le trattative, dal nuovo contatto alla vendita ---------- */
const TRAT = [["nuovo", "Nuove"], ["in_corso", "In corso"], ["preventivo", "Preventivo"], ["vinto", "Vinte"]];
const quando = s => { const x = new Date(s); if (!s || isNaN(x)) return ""; const o = giorno(new Date()), g = giorno(x), h = ora(s), dom = new Date(); dom.setDate(dom.getDate() + 1);
  return (g === o ? "oggi" : g === giorno(dom) ? "domani" : x.toLocaleDateString("it-IT", {day: "numeric", month: "short"})) + (h ? ", " + h : ""); };
async function vistaClienti() {
  const modo = mem.get("nx.clienti") || "bacheca", testo = mem.get("crm.testo") || "", f = mem.get("crm.filtro") || "aperte", bacheca = modo === "bacheca" && !tel.matches;
  const d = (await api(`/api/studio/crm/trattative?stato=${encodeURIComponent(bacheca ? "tutte" : f)}${testo ? "&testo=" + encodeURIComponent(testo) : ""}`)) || {};
  const c = d.conteggi || {}, tt = L(d.trattative), aperte = N(c.nuovo) + N(c.in_corso) + N(c.preventivo);
  if (!aperte && !c.vinto && !c.perso && !testo) return EXTRA.crm();
  const passo = t => t.prossimo_passo ? `<span class="nx-passo ${t.passo_scaduto ? "tardi" : ""}">${ic("orologio")}${esc(t.prossimo_passo)}${t.prossimo_il ? " · " + esc(quando(t.prossimo_il)) : ""}</span>` : t.richiamare_entro ? `<span class="nx-passo tardi">${ic("orologio")}Richiamare entro ${esc(quando(t.richiamare_entro))}</span>` : "";
  const carta = t => `<article class="nx-sch nx-tr" data-crm-cliente="${esc(t.cliente_id)}" tabindex="0"><div class="t"><b>${esc(t.cliente || "Cliente")}</b><small>${esc(t.fonte_nome || "")}</small><p>${esc(t.auto || t.interesse || "")}</p></div>${passo(t)}${t.valore ? `<div class="n"><b>${eur(t.valore)}</b></div>` : ""}</article>`;
  const riga = t => `<div class="st-riga st-click" data-crm-cliente="${esc(t.cliente_id)}"><div class="t"><b>${esc(t.cliente || "Cliente")}</b><small>${esc([t.auto || t.interesse, t.fonte_nome].filter(Boolean).join(" · "))}</small>${passo(t)}</div><div class="n"><span class="st-tag ${t.stato === "vinto" ? "verde" : ""}">${esc((TRAT.find(x => x[0] === t.stato) || ["", maiusc(t.stato)])[1])}</span><span>${t.valore ? eur(t.valore) : ""}</span></div></div>`;
  const filtri = [["aperte", "Aperte"], ["da_richiamare", "Da richiamare"], ["scadute", "In ritardo"], ["vinto", "Vinte"], ["perso", "Perse"], ["tutte", "Tutte"]];
  return `<div class="st-card nx-vista nx-clienti"><div class="nx-barra nx-entra"><div class="st-azioni"><button class="st-btn" data-crm-az="nuovo">${ic("utente_piu")}È arrivato un cliente</button>
      <form class="nx-cerca" id="crm-cerca" autocomplete="off"><input name="testo" type="search" value="${esc(testo)}" placeholder="Cliente o auto" aria-label="Cerca cliente o auto"></form></div>${tel.matches ? "" : seg("clienti", modo, [["bacheca", "Bacheca"], ["elenco", "Elenco"]])}</div>
    ${bacheca ? `<div class="nx-bacheca">${TRAT.map(([k, t]) => { const v = tt.filter(x => x.stato === k), tot = v.reduce((s, x) => s + N(x.valore), 0), quante = testo ? v.length : Math.max(v.length, N(c[k])); return `<section class="nx-colonna nx-entra"><h3><i class="t-${k}"></i>${t}<span>${num(quante)}</span></h3>${tot ? `<p class="nx-tot">${eur(tot)}</p>` : ""}<div>${v.slice(0, 30).map(carta).join("")}</div>${quante > Math.min(30, v.length) ? `<button type="button" class="nx-tasto" data-nx-tutte="${k === "vinto" ? "vinto" : "aperte"}">Vedi tutte in elenco</button>` : ""}</section>`; }).join("")}</div>`
      : `<div class="st-azioni nx-entra nx-scorre">${filtri.map(([k, t]) => `<button class="st-chip" data-crm-filtro="${k}" aria-pressed="${k === f}">${t}</button>`).join("")}</div><section class="st-card nx-entra">${tt.map(riga).join("") || vuoto("Nessuna trattativa qui.")}</section>`}</div>`;
}
document.addEventListener("click", e => { const b = e.target.closest && e.target.closest("[data-nx-tutte]"); if (!b) return; mem.set("crm.filtro", b.dataset.nxTutte); mem.set("nx.clienti", "elenco"); St.rendiTab(); });
St.viste = {oggi: vistaOggi, officina: vistaOfficina, agenda: vistaAgenda, stock: vistaStock, crm: vistaClienti};
tel.addEventListener("change", () => { statoJ(); muoviPillola(); if (St.viste[S.tab] && !S.fuori) St.rendiTab(); });

/* ---------- Jarvis: pannello a destra (PC) o foglio (telefono) ---------- */
const suoTasto = document.createElement("button"); suoTasto.type = "button"; suoTasto.id = "nx-jarvis"; suoTasto.innerHTML = '<span class="nx-orb"></span><b>Jarvis</b>'; suoTasto.setAttribute("aria-controls", "st-jarvis");
document.querySelector(".st-top-r").append(suoTasto);
const apriJ = su => { Jv.vai(su ? "chat" : "home", {foglio: su, perche: "tasto Jarvis"}); if (su && !tel.matches) setTimeout(() => $("st-testo") && $("st-testo").focus({preventScroll: true}), 260); };
suoTasto.addEventListener("click", () => apriJ(!Jv.foglio));
document.addEventListener("keydown", e => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "j") { e.preventDefault(); apriJ(!Jv.foglio); } });
const intest = document.createElement("div"); intest.className = "nx-jt"; intest.innerHTML = "<b>Jarvis</b>"; jar.prepend(intest);
const inv = $("st-scrivi").querySelector("button[type=submit]"), campo = $("st-testo");
inv.innerHTML = ic("invia"); inv.setAttribute("aria-label", "Invia"); campo.placeholder = "Chiedi a Jarvis";
$("st-jarvis-chiudi").innerHTML = ic("chiudi");
let riparti = () => {};
const statoJ = () => { const su = Jv.foglio && !S.fuori; document.body.classList.toggle("nx-j-su", su); document.body.classList.toggle("nx-fuori", !!S.fuori); suoTasto.setAttribute("aria-expanded", String(su)); if (!tel.matches) jar.inert = !su; else jar.inert = false; riparti(); };
Jv.quando(statoJ); new MutationObserver(statoJ).observe(jar, {attributes: true, attributeFilter: ["class"]}); statoJ();
/* una risposta arrivata col pannello chiuso (domanda dalla ricerca, dai suggerimenti, dalla voce): il pannello si apre */
new MutationObserver(rs => { if (tel.matches || Jv.foglio || S.fuori || window.StudioPalco) return; if (rs.some(r => [...r.addedNodes].some(n => n.nodeType === 1 && n.matches(".st-msg.io,.st-azione")))) Jv.vai("chat", {foglio: true, perche: "messaggio nuovo"}); }).observe($("st-chat"), {childList: true});

/* il volto di Jarvis (il disegno a nastro di sempre) su cerchio, tasto in basso, tasto in alto e giornata */
const tele = []; const {sin, cos, PI} = Math;
function volto(casa) {
  if (!casa || casa.querySelector("canvas")) return; const c = document.createElement("canvas"); c.setAttribute("aria-hidden", "true"); const g = c.getContext("2d"); if (!g) return;
  const lato = casa.matches("#st-orb,.st-porta-orb,.st-gio-orb") ? 420 : 168; c.width = c.height = lato; g.scale(lato / 600, lato / 600); g.translate(300, 300); casa.append(c); casa.classList.add("nx-volto"); tele.push({casa, g, lato});
}
function disegna(c, t, modo, e, piccolo) {
  c.clearRect(-300, -300, 600, 600); c.save();
  const giro = 2 * PI, su = modo === "parlo" || modo === "ascolto" ? Math.min(1, e) : 0, righe = piccolo ? 40 : 120, passi = piccolo ? 80 : 180, gira = .17 * sin(t * 1.57) + (modo === "penso" ? t * .83 : 0);
  c.rotate(gira);
  for (let i = 0; i < righe; i++) { const p = i / righe * giro + t * .43; c.beginPath();
    for (let j = 0; j < passi; j++) { const a = j / passi * giro, r = 191 + 17 * cos(a * 2 - t * 2) + (42 + 14 * su) * cos(3 * a + t + p) + 23 * sin(p * 2 - 2 * a + t * 2); c.lineTo(r * cos(a), r * sin(a) * .96); }
    c.closePath(); c.strokeStyle = `rgba(${piccolo ? "0,98,230" : "10,92,235"},${.3 + .26 * sin(p)})`; c.lineWidth = piccolo ? 6 : 1.9; c.stroke(); }
  c.restore();
}
[$("st-orb"), $("st-fab"), document.querySelector(".st-gio-orb"), document.querySelector(".st-porta-orb"), suoTasto.firstChild].forEach(volto);
const lento = /iP(hone|ad|od)|Android/i.test(navigator.userAgent) || (navigator.hardwareConcurrency || 8) <= 4; let ult = -999, en = 0, raf = 0;
/* un disegno alla volta e solo se si vede: a riposo un timer lento (niente giri a 60 al secondo per disegnarne 4), con la voce ogni fotogramma;
   pannello chiuso, pagina nascosta o uscita dall'account = fermo. Riparte da solo quando qualcosa torna in vista. */
let sveglia = 0;
const inVista = c => { if (!c.isConnected) return 0; const r = c.getBoundingClientRect(); return r.width && r.bottom > 0 && r.top < innerHeight && r.left < innerWidth && r.right > 0 && getComputedStyle(c).visibility !== "hidden" ? r.width : 0; };
function giro(ms) {
  raf = 0; if (document.hidden || S.fuori) return; const modo = root.dataset.voce || "", ogni = modo ? (lento ? 60 : 32) : (lento ? 250 : 66);
  if (fermo.matches || ms - ult >= ogni - 4) { ult = ms; const t = fermo.matches ? 0 : ms / 1000;
    const liv = modo === "ascolto" && typeof ST3 !== "undefined" && ST3.liv ? ST3.liv : modo ? .45 + .3 * sin(13 * t) : 0; en = en * .6 + .4 * liv; let visti = 0;
    for (const x of tele) { const w = inVista(x.casa); if (w) { visti++; disegna(x.g, t, modo, en, x.lato < 300 || w < 100); } }
    if (!visti || fermo.matches) return; }
  if (modo) raf = requestAnimationFrame(giro); else sveglia = setTimeout(() => { sveglia = 0; if (!raf) raf = requestAnimationFrame(giro); }, Math.max(0, ogni - 16));
}
riparti = () => { clearTimeout(sveglia); sveglia = 0; ult = -999; if (!raf && !document.hidden) raf = requestAnimationFrame(giro);
  if (fermo.matches) setTimeout(() => { if (!raf) raf = requestAnimationFrame(giro); }, 200); };   /* disegno fermo: un secondo passaggio, a pannello aperto davvero */
document.addEventListener("visibilitychange", riparti); addEventListener("pageshow", riparti); addEventListener("resize", riparti, {passive: true}); fermo.addEventListener("change", riparti);
addEventListener("scroll", () => { if (!raf && !sveglia) riparti(); }, {passive: true});
new MutationObserver(riparti).observe(root, {attributes: true, attributeFilter: ["data-voce"]});
document.querySelectorAll(".st-gio, .st-porta").forEach(x => new MutationObserver(riparti).observe(x, {attributes: true, attributeFilter: ["hidden"]}));
jar.addEventListener("transitionend", e => { if (e.target === jar) riparti(); }); riparti();

/* ---------- barra in alto ---------- */
document.querySelectorAll(".st-top-r .st-ico, #st-avvisi-btn").forEach(pulisci);
addEventListener("scroll", () => top.classList.toggle("nx-giu", scrollY > 12), {passive: true});
document.addEventListener("keydown", e => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { const q = $("pg-q"); if (q) { e.preventDefault(); q.focus(); q.select(); } } });

/* la campanella porta agli avvisi: qui il riquadro si chiama «Da fare» (il modulo cerca un titolo «Avvisi») */
let versoAvvisi = false;
const mostraAvvisi = () => { const a = pan.querySelector(".nx-dafare"); if (!a || !versoAvvisi || S.tab !== "oggi" || pan.dataset.tab !== "oggi") return; versoAvvisi = false; const y = a.getBoundingClientRect().top; if (y < 60 || y > innerHeight * .6) scrollTo({top: scrollY + y - 76, behavior: fermo.matches ? "auto" : "smooth"}); };
$("st-avvisi-btn").addEventListener("click", () => { versoAvvisi = true; setTimeout(mostraAvvisi, 60); });

/* pagina lasciata aperta: la riga dell'ora cammina; cambiato il giorno (o tornati dopo un po') Oggi e Agenda si rileggono,
   mai mentre si sta scrivendo, trascinando o con una finestra aperta */
let giornoVisto = giorno(new Date()), lasciata = 0;
const occupato = () => S.fuori || document.hidden || presa || ($("st-dlg") || {}).open || document.body.classList.contains("sm-modifica") || pan.querySelector(".pg-form-box") || (pan.contains(document.activeElement) && /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) || pan.hasAttribute("aria-busy");
function battito(tornato) {
  const d = new Date(), g = giorno(d), hm = d.toTimeString().slice(0, 5);
  if (S.fuori || document.hidden) return;
  if (g !== giornoVisto || tornato) {
    if (occupato()) return;
    if (g !== giornoVisto) { giornoVisto = g; Object.keys(S.dati).forEach(k => { if (k !== "germania") delete S.dati[k]; }); }
    if (St.viste[S.tab]) St.rendiTab(); titolo(); return;
  }
  const s = pan.querySelector(".nx-adesso span"), o = pan.querySelector(".nx-ora"); if (s) s.textContent = hm;
  if (o) o.style.top = (d.getHours() + d.getMinutes() / 60 - N(o.dataset.da)) * N(o.dataset.h) + "px";
  titolo();
}
setInterval(battito, 30000);
document.addEventListener("visibilitychange", () => { if (document.hidden) lasciata = Date.now(); else battito(!!lasciata && Date.now() - lasciata > 60000); });

/* le istruzioni del primo giorno parlano della pagina classica: qui il cerchio è in alto a destra (PC) o al centro in basso (telefono) */
function doveSono() {
  pan.querySelectorAll(".st-guida p, .st-benv > p").forEach(p => { const n = [...p.childNodes].find(x => x.nodeType === 3); if (!n) return;
    const t = n.data.replace(/il cerchio (?:in basso a destra|qui a sinistra|a sinistra)/g, tel.matches ? "il cerchio al centro, in basso" : "«Jarvis» in alto a destra")
      .replace("Nella barra in basso trovi Oggi, Officina, Stock e Occasioni; tutte le altre sono in «Altro»", "Nella barra in basso trovi Oggi, Officina e Stock; tutte le altre sono in «Altro»");
    if (t !== n.data) n.data = t; });
  /* «Occasioni» nella barra del telefono non c'è: si accende «Altro», come per le altre sezioni */
  const a = nav.querySelector("[data-altro]"); if (a && S.tab === "auto" && !a.classList.contains("qui")) { a.classList.add("qui"); a.setAttribute("aria-label", "Altro: " + ((nav.querySelector('[data-tab="auto"]') || {}).textContent || "Occasioni")); }
}

/* telefono: la matita non sta nella barra in alto; «Modifica la pagina» sta in fondo ad «Altro» */
document.addEventListener("click", e => {
  if (e.target.closest && e.target.closest("#st-tabs [data-altro]")) return void setTimeout(() => { const a = document.querySelector("#st-altro:not([hidden]) .st-altro-in"); if (a && $("sm-modifica-btn") && !a.querySelector(".nx-modp")) a.insertAdjacentHTML("beforeend", `<button type="button" class="st-btn leggero nx-modp">${ic("matita")}Modifica la pagina «${esc(((nav.querySelector(`[data-tab="${CSS.escape(S.tab)}"]`) || {}).textContent || "Oggi").trim().slice(0, 24))}»</button>`); }, 0);
  if (e.target.closest && e.target.closest(".nx-modp")) { chiudiAltro(); $("sm-modifica-btn").click(); }
});

/* Occasioni: in vista i filtri che si usano sempre, gli altri (e quelli già scelti) dietro un tasto */
function filtriOccasioni() {
  const r = pan.querySelector("#sa-filtri .sa-riga"); if (!r || r.querySelector(".nx-altri")) return;
  const sel = [...r.querySelectorAll("select")], base = ["ordina", "marca", "modello", "prezzo_max", "km_max"];
  const via = sel.filter((x, i) => !(base.includes(x.name) || (!sel.some(y => base.includes(y.name)) && i < 5)) && !x.classList.contains("on")); if (via.length < 2) return;
  via.forEach(x => x.classList.add("nx-extra"));
  const b = document.createElement("button"); b.type = "button"; b.className = "st-chip nx-altri";
  const scrivi = () => { const su = !!mem.get("nx.filtri"); r.classList.toggle("nx-tutti", su); b.setAttribute("aria-expanded", String(su)); b.innerHTML = ic("regola") + (su ? "Meno filtri" : "Altri filtri"); };
  b.addEventListener("click", () => { mem.set("nx.filtri", !mem.get("nx.filtri")); scrivi(); via.forEach((x, i) => anima(x, {opacity: 0, transform: "translateY(-6px)"}, {opacity: 1, transform: "none"}, {delay: i * 25, duration: 300})); });
  scrivi(); sel[sel.length - 1].after(b);
}

/* ---------- dopo ogni disegno ---------- */
const ricordaSubito = () => { const s = pan.querySelector(":scope > .pg-subito"); if (!s || document.body.classList.contains("sm-modifica")) return; const c = s.cloneNode(true); c.removeAttribute("style"); c.querySelectorAll("*").forEach(x => { x.removeAttribute("style"); x.removeAttribute("disabled"); }); subito = c.outerHTML; };
let in_corso = false;
function dopo(rs) {
  if (in_corso) return; in_corso = true;
  try { if (S.fuori && !document.body.classList.contains("nx-fuori")) statoJ();
    for (const r of rs) for (const n of r.addedNodes) pulisci(n); if (rs.some(r => r.target === pan)) { if (!pan.querySelector(".st-wait")) { titolo(); muoviSeg(); filtriOccasioni(); doveSono(); if (cercaStock && S.tab === "stock") filtraStock(); entra(); if (versoAvvisi) setTimeout(mostraAvvisi, 120); } }
    if (S.tab === "officina" && !presa && rs.some(r => r.target !== pan && pan.contains(r.target))) rimettiColonne();
    if (S.tab === "oggi" && rs.some(r => pan.contains(r.target))) ricordaSubito(); }
  finally { in_corso = false; }
}
new MutationObserver(dopo).observe(document.body, {childList: true, subtree: true});
new MutationObserver(() => { Jv.contesto({oggi: false}); if (S.tab !== "stock") cercaStock = ""; if (S.tab !== "oggi") { delete S.dati.nx_scadenze; delete S.dati.nx_mese; } titolo(); }).observe(pan, {attributes: true, attributeFilter: ["data-tab"]});
pulisci(document.body); titolo(); muoviPillola();
if (pan.dataset.tab === "oggi" && !pan.querySelector(".nx-vista") && !pan.hasAttribute("aria-busy")) St.rendiTab();
document.addEventListener("click", e => { if (e.target.closest && e.target.closest("[data-guida]")) setTimeout(doveSono, 0); });
doveSono();
window.StudioNuovo = {conta, pulisci, ic};
})();
