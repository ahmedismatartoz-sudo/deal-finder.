/* 02/01/2027: la finestra «Venduta», uguale nello Stock di Studio e nel gestionale (studio_venduta.py).
   A chi, a quanto, quanti anni di garanzia, opzioni: totale e saldo li rifà il server a ogni tocco. «Conferma vendita» segna venduta, prepara il
   contratto in bozza e fa partire Carmove; i passi si vedono con il loro stato vero. Qui dentro anche il listino del salone (una volta sola).
   Nessun conto qui: solo numeri arrivati dal server. Tutto quello che arriva passa da esc(). */
"use strict";
(() => {
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const eur = n => "€ " + Number(n || 0).toLocaleString("it-IT", {minimumFractionDigits: Number(n || 0) % 1 ? 2 : 0, maximumFractionDigits: 2, useGrouping: "always"});
const cifra = n => n == null || n === "" ? "" : Number(n).toLocaleString("it-IT", {maximumFractionDigits: 2, useGrouping: "always"});
const L = x => Array.isArray(x) ? x : [], enc = encodeURIComponent;
const IC = {fatto: "M5 12.5l4.5 4.5L19 7.5", errore: "M12 7v6M12 16.5h.01", attesa: "M12 7v5l3 2", spento: "M8 12h8", chiudi: "M6 6l12 12M18 6L6 18", su: "M6 15l6-6 6 6", giu: "M6 9l6 6 6-6", via: "M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12"};
const ic = k => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${IC[k]}"/></svg>`;
const CSS = `
.sv{border:0;padding:0;width:min(760px,calc(100vw - 32px));max-height:min(900px,calc(100dvh - 32px));border-radius:20px;background:var(--card,#fff);color:var(--ink,#1d1d1f);overflow:hidden;box-shadow:0 24px 60px -12px rgba(0,0,0,.32);font:400 16px/23px var(--body,system-ui,sans-serif);letter-spacing:-.008em}
.sv::backdrop{background:rgba(0,0,0,.32)}
.sv-in{display:flex;flex-direction:column;max-height:inherit}
.sv header{display:flex;align-items:center;gap:12px;padding:16px 12px 8px 24px}.sv header h2{flex:1;margin:0;font:600 21px/27px var(--disp,inherit);letter-spacing:-.018em;text-wrap:balance}
.sv button{font:inherit;color:inherit;cursor:pointer;touch-action:manipulation}.sv svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;flex:none}
.sv-x{border:0;background:none;width:44px;height:44px;border-radius:50%;display:grid;place-items:center;color:var(--muted,#626267)!important}.sv-x:hover{background:var(--fill,#eee)}
.sv-body{overflow-y:auto;overscroll-behavior:contain;padding:4px 24px 20px;display:flex;flex-direction:column;gap:26px}
.sv section{min-width:0}.sv h3{margin:0 0 10px;font:600 17px/23px var(--disp,inherit);letter-spacing:-.012em}.sv p{margin:0;max-width:66ch;text-wrap:pretty}.sv .sv-nota{color:var(--muted,#626267);font-size:14px;line-height:20px}
.sv label{display:flex;flex-direction:column;gap:6px;font:500 14px/19px var(--body,inherit);color:var(--ink,#1d1d1f);min-width:0}
.sv :is(input,select,textarea){width:100%;box-sizing:border-box;border:0;border-radius:11px;background:var(--card,#fff);color:inherit;box-shadow:inset 0 0 0 1px rgba(127,127,134,.42);min-height:48px;padding:10px 14px;font:400 17px/24px var(--body,inherit);font-variant-numeric:tabular-nums}
.sv :is(input,select,textarea):focus{outline:0;box-shadow:inset 0 0 0 2px var(--focus,#0071e3)}.sv :is(button,a):focus-visible{outline:3px solid var(--focus,#0071e3);outline-offset:2px}
.sv select{appearance:none;-webkit-appearance:none;padding-right:38px;background:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23777' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E") right 12px center/18px no-repeat}
.sv-euro{position:relative}.sv-euro input{padding-right:34px}.sv-euro::after{content:"€";position:absolute;right:14px;bottom:12px;color:var(--muted,#626267)}
.sv-due{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.sv-prezzo input{font-size:22px;font-weight:600;min-height:54px}.sv-prezzo.sv-euro::after{bottom:15px}
.sv-chi{display:flex;align-items:center;gap:12px;min-height:54px;padding:6px 6px 6px 16px;border-radius:13px;background:var(--fill,#f0f0f2)}.sv-chi b{flex:1;min-width:0;font-weight:600;overflow-wrap:anywhere}.sv-chi small{display:block;font-weight:400;color:var(--muted,#626267)}
.sv-lista{display:flex;flex-direction:column;margin-top:6px}.sv-lista button{border:0;background:none;text-align:left;min-height:50px;padding:8px 12px;border-radius:11px}.sv-lista button:hover{background:var(--fill,#f0f0f2)}.sv-lista small{display:block;color:var(--muted,#626267)}
.sv-gar{display:grid;grid-template-columns:repeat(auto-fill,minmax(146px,1fr));gap:10px}
.sv-t{border:0;border-radius:14px;background:var(--card,#fff);box-shadow:inset 0 0 0 1px rgba(127,127,134,.42);text-align:left;padding:13px 15px;min-height:92px;display:flex;flex-direction:column;gap:2px;transition:background-color .16s,box-shadow .16s}
.sv-t b{font:600 20px/26px var(--disp,inherit);letter-spacing:-.018em}.sv-t small{color:var(--muted,#626267);font-size:13.500px;line-height:18px;overflow-wrap:anywhere}.sv-t span{margin-top:auto;font-weight:500;font-variant-numeric:tabular-nums}
.sv-no{grid-column:1/-1;min-height:60px;flex-flow:row wrap;align-items:baseline;gap:2px 12px}.sv-no b{font-size:17px;line-height:24px}
.sv-opz{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.sv-o{border:0;border-radius:13px;background:var(--card,#fff);box-shadow:inset 0 0 0 1px rgba(127,127,134,.42);min-height:54px;padding:8px 15px;display:flex;align-items:center;gap:11px;text-align:left;transition:background-color .16s,box-shadow .16s}
.sv-o b{flex:1;font-weight:500;min-width:0;overflow-wrap:anywhere}.sv-o span{font-weight:500;font-variant-numeric:tabular-nums;white-space:nowrap}.sv-o i{width:24px;height:24px;border-radius:50%;flex:none;display:grid;place-items:center;box-shadow:inset 0 0 0 1.500px rgba(127,127,134,.7);color:transparent}.sv-o i svg{width:15px;height:15px;stroke-width:3}
.sv [aria-checked="true"]:is(.sv-t,.sv-o){background:var(--tip,#eaf3fe);box-shadow:inset 0 0 0 2px var(--cta,#0071e3)}.sv .sv-o[aria-checked="true"] i{background:var(--cta,#0071e3);box-shadow:none;color:var(--cta-ink,#fff)}
.sv-t:active,.sv-o:active,.sv-b:active{transform:scale(.985)}
.sv footer{border-top:1px solid var(--line,rgba(0,0,0,.1));padding:14px 24px 18px;display:grid;grid-template-columns:1fr auto;gap:4px 20px;align-items:center;background:var(--card,#fff)}
.sv-tot{display:flex;gap:28px;flex-wrap:wrap}.sv-tot div{min-width:0}.sv-tot small{display:block;color:var(--muted,#626267);font-size:14px;line-height:19px}.sv-tot b{font:600 27px/33px var(--disp,inherit);letter-spacing:-.024em;font-variant-numeric:tabular-nums;white-space:nowrap;transition:opacity .15s}.sv-tot div+div b{font-size:21px}
.sv-conta b{opacity:.45}
.sv-b{border:0;border-radius:999px;min-height:50px;padding:12px 24px;background:var(--cta,#0071e3);color:var(--cta-ink,#fff)!important;font:600 17px/24px var(--body,inherit)!important;white-space:nowrap;text-decoration:none;display:inline-flex;align-items:center;justify-content:center;gap:8px}
.sv-b.due{background:var(--fill,#eee);color:var(--ink,#1d1d1f)!important;font-weight:500!important}.sv-b.pic{min-height:44px;padding:9px 18px;font:500 15px/21px var(--body,inherit)!important}.sv-b[disabled]{opacity:.5;cursor:default}
.sv-l{border:0;background:none;min-height:44px;padding:8px 4px;color:var(--link,var(--ink,#06c))!important;font:500 15px/21px var(--body,inherit)!important;text-decoration:underline;text-underline-offset:3px;text-decoration-thickness:1px}
.sv-male{grid-column:1/-1;color:var(--bad,#d70015);font-weight:500;padding-bottom:6px}.sv-male:empty,.sv [hidden]{display:none!important}
.sv-senza{grid-column:1/-1;justify-self:center}
.sv-passi{list-style:none;margin:0;padding:0;display:flex;flex-direction:column}.sv-passi li{display:flex;gap:13px;align-items:flex-start;padding:12px 0;border-top:1px solid var(--line,rgba(0,0,0,.1))}.sv-passi li:first-child{border-top:0}
.sv-passi i{width:28px;height:28px;border-radius:50%;flex:none;display:grid;place-items:center;background:var(--fill,#eee);color:var(--muted,#626267)}.sv-passi i svg{width:17px;height:17px;stroke-width:2.400}.sv-passi .fatto i{background:var(--good,#1a7f37);color:#fff}.sv-passi .errore i{background:var(--bad,#d70015);color:#fff}
.sv-passi .in_corso i{background:none;box-shadow:inset 0 0 0 3px var(--fill,#ddd);position:relative}.sv-passi .in_corso i::after{content:"";position:absolute;inset:0;border-radius:50%;border:3px solid transparent;border-top-color:var(--cta,#0071e3);animation:sv-gira .9s linear infinite}@keyframes sv-gira{to{transform:rotate(1turn)}}
.sv-passi div{flex:1;min-width:0;padding-top:2px;overflow-wrap:anywhere}.sv-passi .sv-b{margin-top:10px}
.sv-foglio{border-radius:14px;box-shadow:inset 0 0 0 1px rgba(127,127,134,.3);padding:22px 24px;font-size:15px;line-height:22px}.sv-foglio h4{margin:18px 0 5px;font:600 15px/21px var(--body,inherit)}.sv-foglio h4:first-of-type{margin-top:8px}.sv-foglio p+p{margin-top:6px}.sv-foglio table{width:100%;border-collapse:collapse;margin:8px 0;font-variant-numeric:tabular-nums}.sv-foglio td{padding:6px 0;border-top:1px solid var(--line,rgba(0,0,0,.1));vertical-align:top;overflow-wrap:anywhere}.sv-foglio td+td{text-align:right;padding-left:16px}
.sv-manca{border-radius:13px;background:var(--warn-soft,#fff2e5);color:var(--warn,#8a3f00);padding:13px 16px;font-size:15px;line-height:22px}
.sv-riga{display:grid;grid-template-columns:minmax(0,1fr) 116px auto auto;gap:8px;align-items:center;padding:8px 0;border-top:1px solid var(--line,rgba(0,0,0,.1))}.sv-riga:first-child{border-top:0}.sv-riga .sv-x{width:44px}.sv-tasti{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.sv-sempre{border:0;border-radius:999px;min-height:44px;padding:8px 14px;background:var(--fill,#eee);font:500 14px/20px var(--body,inherit)!important;white-space:nowrap}.sv-sempre[aria-pressed="true"]{background:var(--ink,#1d1d1f);color:var(--card,#fff)!important}
@media (max-width:640px){
  .sv{width:100%;max-width:100%;margin:auto 0 0;max-height:calc(100dvh - 20px);border-radius:20px 20px 0 0}.sv header{padding:10px 6px 4px 18px}.sv-body{padding:4px 18px 18px;gap:24px}
  .sv footer{grid-template-columns:1fr;padding:12px 18px max(10px,env(safe-area-inset-bottom));gap:8px}.sv footer .sv-b{width:100%}.sv-tot{justify-content:space-between;gap:12px}.sv-tot div+div{text-align:right}.sv-male{padding:0}.sv-senza{min-height:44px;margin:-4px 0}
  .sv-gar{grid-template-columns:repeat(2,minmax(0,1fr))}.sv-opz{grid-template-columns:minmax(0,1fr)}.sv-foglio{padding:16px}
  .sv-riga{grid-template-columns:minmax(0,1fr) 104px;padding:12px 0}.sv-riga .sv-fine{grid-column:1/-1;display:flex;justify-content:space-between}.sv-foglio td{display:table-cell}}
@media (min-width:641px){.sv-riga .sv-fine{grid-column:3/-1;display:flex;align-items:center}}
@media (prefers-reduced-motion:no-preference){.sv[open]{animation:sv-su .26s cubic-bezier(.22,.8,.2,1)}@keyframes sv-su{from{opacity:0;transform:translateY(16px)}}}
@media (prefers-reduced-motion:reduce){.sv-passi .in_corso i::after{animation-duration:3s}}`;

let dlg = null, S = null;
function monta() {
  if (dlg) return;
  const st = document.createElement("style"); st.textContent = CSS; document.head.append(st);
  dlg = document.createElement("dialog"); dlg.className = "sv"; dlg.setAttribute("aria-labelledby", "sv-t"); document.body.append(dlg);
  /* i tocchi restano qui: la pagina sotto ha i suoi ascoltatori su tutto il documento */
  dlg.addEventListener("click", e => { e.stopPropagation(); if (e.target === dlg) return S.sporco ? 0 : chiudi(); const b = e.target.closest("[data-sv]"); if (b && !b.disabled) tocco(b).catch(x => male(x.message)); });
  for (const t of ["input", "change", "keydown"]) dlg.addEventListener(t, e => { e.stopPropagation(); if (t === "input") scritto(e.target); if (t === "change") cambiato(e.target); if (t === "keydown" && e.key === "Enter" && e.target.matches("input")) { e.preventDefault(); e.target.blur(); } });
  dlg.addEventListener("close", () => { const s = S; clearTimeout((s || {}).giro); if (s && s.fatto && s.dopo) s.dopo(); S = null; });
}
const $ = q => dlg.querySelector(q);
const chiudi = () => { if (dlg && dlg.open) dlg.close(); };
const male = t => { const m = dlg && $(".sv-male"); if (m) m.textContent = t ? String(t).replace(/^./, c => c.toUpperCase()) : ""; };
const manda = (coda, body) => S.chiama(`/api/studio/venduta/${S.id}${coda}`, body);
function foglio(titolo, corpo, piede = "") { dlg.innerHTML = `<div class="sv-in"><header><h2 id="sv-t">${esc(titolo)}</h2><button type="button" class="sv-x" data-sv="chiudi" aria-label="Chiudi">${ic("chiudi")}</button></header><div class="sv-body">${corpo}</div>${piede ? `<footer>${piede}</footer>` : ""}</div>`; if (!dlg.open) dlg.showModal(); }

/* ---------- la finestra ---------- */
/* chiama(percorso, corpo): la richiesta della pagina che ospita (con il suo accesso). Torna false se questo utente non ha Studio: si fa come prima */
async function apri({id, nome, chiama, scarica, dopo}) {
  monta(); S = {id: Number(id), nome: nome || "l'auto", chiama, scarica, dopo, campi: {}, opzioni: {}, n: 0};
  const mio = S; let d;
  try { d = await manda(""); } catch (e) { if (/non ha accesso|permess|non trovat[ao]$|Errore 40[34]/i.test(e.message)) { S = null; return false; } throw e; }
  if (S !== mio) return true;
  if (d.gia_venduta) { S.fatto = true; passi(await manda("/stato")); return true; }
  S.d = d; S.nome = d.vendita.auto.nome || S.nome; disegna(); return true;
}
const soldi = (k, et, v, cl = "") => `<label class="sv-euro ${cl}">${et}<input data-campo="${k}" inputmode="decimal" autocomplete="off" value="${esc(cifra(v))}" placeholder="0"></label>`;
const garanzia = (nome, grande, sotto, prezzo, si) => `<button type="button" role="radio" class="sv-t${nome ? "" : " sv-no"}" data-sv="garanzia" data-nome="${esc(nome)}" aria-checked="${si}"><b>${esc(grande)}</b>${sotto ? `<small>${esc(sotto)}</small>` : ""}${prezzo == null ? "" : `<span>${eur(prezzo)}</span>`}</button>`;
function garanzie(v) {
  const g = L(v.garanzie), n = x => String(x.nome).replace(/^garanzia\s*/i, ""), semplice = x => new RegExp(`^${parseInt(x.anni, 10) * 12} mesi$|^${x.anni}$`, "i").test(n(x));
  return `<div class="sv-gar" role="radiogroup" aria-label="Garanzia">${g.map(x => garanzia(x.nome, x.anni || n(x) || x.nome, x.anni && !semplice(x) ? n(x) : "", x.prezzo, x.accesa)).join("")}${garanzia("", "Nessuna", "Solo la garanzia di legge", null, !g.some(x => x.accesa))}</div>`;
}
const opzione = x => `<button type="button" role="checkbox" class="sv-o" data-sv="opzione" data-nome="${esc(x.nome)}" aria-checked="${x.accesa}"><i>${ic("fatto")}</i><b>${esc(x.nome)}</b><span>${eur(x.prezzo)}</span></button>`;
function disegna() {
  const v = S.d.vendita, c = v.campi, chiuso = (S.d.gia || {}).chiuso;
  foglio("Vendi la " + S.nome, `
    ${S.d.gia ? `<p class="sv-nota">${chiuso ? `Il contratto è già ${esc(S.d.gia.stato.toLowerCase())}: la vendo con quello.` : "C'è già un contratto per quest'auto: continuo quello."}</p>` : ""}
    <section id="sv-chi"><h3>A chi</h3>${chi(v)}</section>
    <section><h3>A quanto</h3>${soldi("prezzo", "Prezzo dell'auto", c.prezzo, "sv-prezzo")}</section>
    <section><h3>Quanti anni di garanzia</h3>${v.listino_vuoto ? `<p class="sv-nota" style="margin-bottom:12px">Non hai ancora scritto le tue garanzie e le altre voci con i prezzi. Si fa una volta sola.</p><button type="button" class="sv-b due pic" data-sv="listino">Scrivi il listino</button>` : `<div id="sv-gar">${garanzie(v)}</div>`}</section>
    ${v.opzioni.length ? `<section><h3>Altre voci</h3><div class="sv-opz" id="sv-opz">${v.opzioni.map(opzione).join("")}</div></section>` : ""}
    <section><h3>Sconto, passaggio e pagamento</h3><div class="sv-due">
      ${soldi("sconto", "Sconto", c.sconto)}${soldi("passaggio", "Passaggio di proprietà", c.passaggio)}
      ${soldi("caparra", "Caparra", c.caparra)}${soldi("finanziato", "Finanziamento", c.finanziato)}
      <label>Metodo di pagamento<select data-campo="pagamento"><option value="">Da scegliere</option>${[["bonifico", "Bonifico"], ["assegno_circolare", "Assegno circolare"], ["assegno", "Assegno"], ["carta", "Carta"], ["contanti", "Contanti"], ["finanziamento", "Finanziamento"]].map(([k, t]) => `<option value="${k}" ${c.pagamento === k ? "selected" : ""}>${t}</option>`).join("")}${c.pagamento && !/^(bonifico|assegno_circolare|assegno|carta|contanti|finanziamento)$/.test(c.pagamento) ? `<option selected value="${esc(c.pagamento)}">${esc(c.pagamento)}</option>` : ""}</select></label>
      <label>Finanziaria<input data-campo="finanziaria" autocomplete="off" maxlength="80" value="${esc(c.finanziaria || "")}"></label></div>
      ${v.proposte.passaggio ? `<button type="button" class="sv-l" data-sv="passaggio">Metti il passaggio calcolato: ${eur(v.proposte.passaggio)}</button>` : ""}</section>
    <section id="sv-carmove">${carmove(S.d.carmove)}</section>
    ${v.listino_vuoto ? "" : `<div><button type="button" class="sv-l" data-sv="listino">Cambia garanzie, voci e prezzi del listino</button></div>`}`,
  `<p class="sv-male" role="alert"></p><div class="sv-tot" aria-live="polite"><div><small>Totale pattuito</small><b id="sv-totale"></b></div><div><small>Saldo</small><b id="sv-saldo"></b></div></div>
    <button type="button" class="sv-b" data-sv="conferma">Conferma vendita</button><button type="button" class="sv-l sv-senza" data-sv="senza">Segna venduta senza contratto</button>`);
  if (chiuso) dlg.querySelectorAll(".sv-body :is(input,select,button)").forEach(x => { x.disabled = true; });
  numeri();
}
/* Carmove non collegato si vede e si collega PRIMA di confermare */
const carmove = c => `<h3>Carmove</h3><p class="${c && c.chiedi ? "sv-manca" : "sv-nota"}">${esc((c || {}).testo || "")}</p>${c && !c.collegato ? `<div class="sv-tasti" style="margin-top:12px"><button type="button" class="sv-b pic" data-sv="c-collega">Collega Carmove</button>${c.chiedi ? `<button type="button" class="sv-l" data-sv="c-no">Non uso Carmove</button>` : ""}</div>` : ""}`;
function chi(v) {
  if (v.cliente.nome && !S.cerca) return `<div class="sv-chi"><b>${esc(v.cliente.nome)}${v.cliente.telefono ? `<small>${esc(v.cliente.telefono)}</small>` : ""}</b><button type="button" class="sv-b due pic" data-sv="altro">Cambia</button></div>
    ${v.cliente.id || S.cliente_id ? "" : `<label style="margin-top:12px">Il suo telefono, per salvarlo tra i clienti<input data-tel inputmode="tel" autocomplete="off" value="${esc(S.cliente_telefono || "")}"></label>`}`;
  return `<label>Nome, telefono o targa del cliente<input id="sv-q" data-cerca autocomplete="off" maxlength="120" enterkeyhint="search"></label><div class="sv-lista" id="sv-trovati">${L(S.d.suggeriti).map(riga).join("")}</div>`;
}
const riga = c => `<button type="button" data-sv="cliente" data-id="${esc(c.id)}"><b>${esc(c.nome)}</b><small>${esc([c.telefono, c.veicoli].filter(Boolean).join(" · "))}</small></button>`;
function numeri() {
  const v = S.d.vendita, c = v.conti, tot = $("#sv-totale"); if (!tot) return;
  tot.textContent = eur(c.totale); $("#sv-saldo").textContent = eur(c.saldo); $(".sv-tot").classList.remove("sv-conta");
  male(v.problema || ""); $('[data-sv="conferma"]').disabled = !!v.problema;
  dlg.querySelectorAll("[data-campo]").forEach(i => { if (i === document.activeElement || i.tagName === "SELECT") return; const x = v.campi[i.dataset.campo]; i.value = i.dataset.campo === "finanziaria" ? x || "" : cifra(x); });
  const g = $("#sv-gar"), o = $("#sv-opz"), f = document.activeElement, nome = f && dlg.contains(f) && f.dataset.nome != null ? [f.dataset.sv, f.dataset.nome] : null;
  if (g) g.innerHTML = garanzie(v); if (o) o.innerHTML = v.opzioni.map(opzione).join("");
  if (nome) { const r = [...dlg.querySelectorAll(`[data-sv="${nome[0]}"]`)].find(b => b.dataset.nome === nome[1]); if (r) r.focus({preventScroll: true}); }
}
const corpo = () => ({ct_campi: S.campi, ct_opzioni: S.opzioni, ...(S.garanzia == null ? {} : {garanzia: S.garanzia}), ...(S.cliente_id ? {cliente_id: S.cliente_id} : S.cliente ? {cliente: S.cliente} : {})});
/* ogni tocco rifà i conti sul server; risposta vecchia = buttata */
function conta(ms = 0) {
  S.sporco = true; clearTimeout(S.attesa); const s = S; $(".sv-tot").classList.add("sv-conta");
  return new Promise(ok => { s.attesa = setTimeout(async () => { const n = ++s.n; try { const d = await manda("/calcola", corpo()); if (S !== s || n !== s.n) return ok(); s.d = {...s.d, ...d, suggeriti: s.d.suggeriti}; numeri(); } catch (e) { if (S === s && n === s.n) { $(".sv-tot").classList.remove("sv-conta"); male(e.message); } } ok(); }, ms); });
}
let tCerca = 0;
function scritto(i) {
  if (!S) return;
  if (i.dataset.campo && i.tagName !== "SELECT") { S.campi[i.dataset.campo] = i.value.trim(); return void conta(i.dataset.campo === "finanziaria" ? 700 : 320); }
  if ("tel" in i.dataset) { S.cliente_telefono = i.value.trim(); return; }
  if ("cerca" in i.dataset) { clearTimeout(tCerca); const q = i.value.trim(), s = S; tCerca = setTimeout(async () => {
    const d = q.length < 2 ? {clienti: s.d.suggeriti} : await s.chiama("/api/studio/clienti?testo=" + enc(q)).catch(() => ({})); const t = S === s && $("#sv-trovati"); if (!t || i.value.trim() !== q) return;
    t.innerHTML = L(d.clienti).slice(0, 6).map(riga).join("") + (q.length > 1 && /[a-zà-ù]/i.test(q) ? `<button type="button" data-sv="nuovo" data-nome="${esc(q)}"><b>Nuovo cliente: ${esc(q)}</b></button>` : ""); }, 220); }
}
function cambiato(i) { if (S && i.dataset.campo && i.tagName === "SELECT") { S.campi[i.dataset.campo] = i.value; conta(); } }
async function ridisegna() { await conta(); if (S && S.d) { const y = $(".sv-body").scrollTop, p = S.d.vendita.problema; disegna(); $(".sv-body").scrollTop = y; if (p) male(p); } }

async function tocco(b) {
  const k = b.dataset.sv, s = S; male("");
  if (k === "chiudi") return chiudi();
  if (k === "garanzia") { S.garanzia = b.dataset.nome; dlg.querySelectorAll('[data-sv="garanzia"]').forEach(x => x.setAttribute("aria-checked", String(x === b))); return conta(); }
  if (k === "opzione") { const si = b.getAttribute("aria-checked") !== "true"; b.setAttribute("aria-checked", String(si)); S.opzioni[b.dataset.nome] = si; return conta(); }
  if (k === "passaggio") { S.campi.passaggio = S.d.vendita.proposte.passaggio; return conta(); }
  if (k === "cliente") { S.cliente_id = Number(b.dataset.id); S.cliente = null; S.cerca = false; return ridisegna(); }
  if (k === "nuovo") { S.cliente = b.dataset.nome; S.cliente_id = null; S.cerca = false; return ridisegna(); }
  if (k === "altro") { S.cerca = true; $("#sv-chi").innerHTML = "<h3>A chi</h3>" + chi(S.d.vendita); return $("#sv-q").focus(); }
  if (k === "conferma" || k === "senza") return conferma(b, k === "senza");
  if (k === "listino") return listino();
  if (k === "indietro") { const d = await manda("/calcola", corpo()); if (S === s) { S.d = {...S.d, ...d}; disegna(); } return; }
  if (k.startsWith("l-")) return toccoListino(k.slice(2), b);
  return toccoPassi(k, b);
}
async function conferma(b, senza) {
  const s = S; clearTimeout(S.attesa); S.n++;
  if (!senza && !S.d.vendita.cliente.nome) { male("Scegli a chi la vendi. Se non lo sai ancora, segnala venduta senza contratto."); const q = $("#sv-q"); if (q) { q.scrollIntoView({block: "center"}); q.focus(); } return; }
  const scritta = b.textContent; dlg.querySelectorAll("footer button").forEach(x => { x.disabled = true; }); b.textContent = "Un attimo…";
  try { const d = await manda("/conferma", {...corpo(), ...(senza ? {senza_contratto: true} : {}), ...(S.cliente && S.cliente_telefono ? {cliente_telefono: S.cliente_telefono} : {})}); if (S !== s) return;
    S.fatto = true; S.sporco = false; S.prima = d.stato_prima; passi(d); }
  catch (e) { if (S === s) { b.textContent = scritta; dlg.querySelectorAll("footer button").forEach(x => { x.disabled = false; }); male(e.message); } }
}

/* ---------- dopo la conferma: i passi, e il contratto già aperto ---------- */
const AZ = {riprova: "Riprova", rimetti: "Rimettila in vendita su Carmove", collega: "Collega Carmove", controlla: "Ho aperto Chrome"};
const elencoPassi = d => `<ul class="sv-passi" aria-live="polite">${L(d.passi).map(p => `<li class="${esc(p.stato)}"><i>${p.stato === "in_corso" ? "" : ic(p.stato)}</i><div>${esc(p.testo)}${AZ[p.azione] ? `<br><button type="button" class="sv-b due pic" data-sv="c-${esc(p.azione)}">${AZ[p.azione]}</button>${p.anche ? ` <button type="button" class="sv-l" data-sv="c-${esc(p.anche)}">Non uso Carmove</button>` : ""}` : ""}</div></li>`).join("")}</ul>`;
function passi(d) {
  S.stato = d; const cid = d.contratto_id, t = d.venduta ? `${d.auto.nome}: venduta` : d.auto.nome;
  foglio(t, `<section id="sv-passi">${d.frase ? `<p style="margin-bottom:10px">${esc(d.frase)}</p>` : ""}${elencoPassi(d)}</section>${cid ? `<section><h3>Il contratto, in bozza</h3><div id="sv-contratto"><p class="sv-nota">Lo apro…</p></div></section>` : ""}`,
    `<p class="sv-male" role="alert"></p><div class="sv-tasti">${d.venduta ? `<button type="button" class="sv-l" data-sv="sbagliato">Ho sbagliato, non è venduta</button>` : ""}</div>${cid ? `<button type="button" class="sv-b" data-sv="pdf">Scarica il contratto</button>` : `<button type="button" class="sv-b due" data-sv="chiudi">Chiudi</button>`}`);
  if (cid) contratto(cid); segui();
}
function segui() { clearTimeout(S.giro); const s = S; if (!S.stato || (S.stato.finito && !S.ancora)) return; s.giro = setTimeout(async () => { const d = await s.chiama(s.via || `/api/studio/venduta/${s.id}/stato`).catch(() => null); if (S !== s) return; if (d) { s.stato = d; const q = $("#sv-passi .sv-passi"); if (q && q.outerHTML !== elencoPassi(d)) q.outerHTML = elencoPassi(d); } segui(); }, document.hidden ? 10000 : 2500); }
async function contratto(cid) {
  const s = S; let a; try { a = await S.chiama(`/api/studio/contratti/${cid}/anteprima`); } catch (e) { const q = S === s && $("#sv-contratto"); if (q) q.innerHTML = `<p class="sv-nota">${esc(e.message)}</p>`; return; }
  const q = S === s && $("#sv-contratto"); if (!q) return; const m = L(a.mancano), pp = t => L(t).map(x => `<p>${esc(x)}</p>`).join("");
  q.innerHTML = `${m.length ? `<div class="sv-manca" style="margin-bottom:14px"><p><b>Da completare prima della firma:</b> ${esc(m.join(", "))}. Dillo a Jarvis, per esempio «nel contratto metti la consegna il 15».</p></div>` : ""}
    <article class="sv-foglio"><h3>${esc(a.titolo)}</h3><p class="sv-nota">${esc(a.sottotitolo || "")}</p>${L(a.parti).map(p => `<h4>${esc(p.ruolo.charAt(0) + p.ruolo.slice(1).toLowerCase())}</h4><p>${p.righe.map(esc).join("<br>")}</p>`).join("")}
    ${L(a.clausole).map(c => `<h4>${esc(c.titolo)}</h4>${pp(c.testo)}${L(c.tabella).length ? `<table>${c.tabella.map(r => `<tr>${r.map(x => `<td>${esc(x)}</td>`).join("")}</tr>`).join("")}</table>` : ""}${pp(c.dopo)}`).join("")}
    <p class="sv-nota" style="margin-top:18px">${esc(a.luogo_data || "")}</p></article>
    <p class="sv-nota" style="margin-top:12px">Resta una bozza: non l'ho mandata a nessuno. Prima della firma falla vedere a un professionista.</p>`;
}
async function toccoPassi(k, b) {
  const s = S, d0 = S.stato || {}; b.disabled = true; const aggiorna = d => { if (S === s) passi(d); };
  try {
    if (k === "pdf") { const t = b.textContent; b.textContent = "Lo preparo…"; try { const r = await S.chiama(`/api/studio/contratti/${d0.contratto_id}/pdf`, {}); await S.scarica(r.url, r.nome); } finally { if (S === s) b.textContent = t; } }
    else if (k === "sbagliato") { const ok = $("[data-conferma-sbaglio]"); if (!ok) { b.insertAdjacentHTML("beforebegin", `<button type="button" class="sv-b due pic" data-sv="sbagliato" data-conferma-sbaglio>Sì, annulla la vendita</button>`); b.remove(); return; }
      aggiorna(await manda("/annulla", S.prima ? {stato_prima: S.prima} : {})); }
    else if (k.startsWith("c-")) { if (S.via) { S.stato = await S.chiama(S.via, {azione: k.slice(2)}); if (S !== s) return; if (!L(S.stato.passi).length) return chiudi(); prezzoPassi(S.stato); } else { const d = await manda("/carmove", {azione: k.slice(2), ...(k === "c-collega" ? {anche_questa: true} : {})}); if (S === s && $("#sv-carmove")) { S.d.carmove = d.carmove; $("#sv-carmove").innerHTML = carmove(d.carmove); } else if (S === s) { S.stato = d; const q = $("#sv-passi .sv-passi"); if (q) q.outerHTML = elencoPassi(d); segui(); } } }
  } finally { if (b.isConnected) b.disabled = false; }
}

/* ---------- «Cambia prezzo»: gli stessi passi, se Carmove è collegato ---------- */
function prezzoPassi(d) { foglio(`${d.auto.nome}: prezzo cambiato`, `<section id="sv-passi">${elencoPassi(d)}</section>`, `<p class="sv-male" role="alert"></p><p class="sv-nota">Puoi chiudere: vado avanti da solo e ti avviso.</p><button type="button" class="sv-b due" data-sv="chiudi">Chiudi</button>`); segui(); }
async function dopoPrezzo({id, chiama}) {
  const via = `/api/studio/prezzo/${Number(id)}/stato`, d = await chiama(via).catch(() => null); if (!d || !L(d.passi).length) return false;
  monta(); if (dlg.open) return false; S = {id: Number(id), chiama, via, stato: d, campi: {}, opzioni: {}, n: 0}; prezzoPassi(d); return true;
}

/* ---------- il listino del salone ---------- */
const LU = "/api/studio/contratti/listino";
async function listino(d) {
  const s = S; d = d || await S.chiama(LU); if (S !== s) return; S.lis = d.voci; const v = L(d.voci);
  foglio("Il tuo listino", `<section><p class="sv-nota">Garanzie e voci che si sommano al prezzo dell'auto. «Sempre» vuol dire già accesa in ogni vendita.</p></section>
    <section id="sv-voci">${v.map((x, i) => `<div class="sv-riga" data-i="${i}"><input data-l="nome" aria-label="Nome" maxlength="80" value="${esc(x.nome)}"><span class="sv-euro"><input data-l="prezzo" aria-label="Prezzo di ${esc(x.nome)}" inputmode="decimal" value="${esc(cifra(x.prezzo))}"></span><span class="sv-fine"><button type="button" class="sv-sempre" data-sv="l-sempre" aria-pressed="${!!x.sempre}">Sempre</button><span style="display:flex"><button type="button" class="sv-x" data-sv="l-su" aria-label="Sposta su ${esc(x.nome)}" ${i ? "" : "disabled style='opacity:.3'"}>${ic("su")}</button><button type="button" class="sv-x" data-sv="l-giu" aria-label="Sposta giù ${esc(x.nome)}" ${i < v.length - 1 ? "" : "disabled style='opacity:.3'"}>${ic("giu")}</button><button type="button" class="sv-x" data-sv="l-via" aria-label="Togli ${esc(x.nome)}">${ic("via")}</button></span></span></div>`).join("")}</section>
    <section><h3>Aggiungi una voce</h3><div class="sv-due"><label>Nome<input id="sv-ln" maxlength="80" autocomplete="off" placeholder="Garanzia 24 mesi"></label><label class="sv-euro">Prezzo<input id="sv-lp" inputmode="decimal" autocomplete="off"></label></div>
      <div class="sv-tasti" style="margin-top:12px"><button type="button" class="sv-sempre" id="sv-ls" data-sv="l-nuovasempre" aria-pressed="false">Sempre accesa</button><button type="button" class="sv-b due pic" data-sv="l-aggiungi">Aggiungi</button></div></section>
    <section><h3>Incolla il listino</h3><label>Una voce per riga, con il prezzo in fondo<textarea id="sv-inc" rows="4" maxlength="4500"></textarea></label><div class="sv-tasti" style="margin-top:12px"><button type="button" class="sv-b due pic" data-sv="l-leggi">Leggi le righe</button></div><div id="sv-letto"></div></section>`,
  `<p class="sv-male" role="alert"></p><span></span><button type="button" class="sv-b" data-sv="indietro">${v.length ? "Fatto" : "Indietro"}</button>`);
}
async function toccoListino(k, b) {
  const y = $(".sv-body").scrollTop, torna = async d => { await listino(d); if (S) $(".sv-body").scrollTop = y; }, r = b.closest("[data-i]"), x = r && S.lis[Number(r.dataset.i)], salva = (az, voci) => S.chiama(LU, {azione: az, ct_voci: voci});
  if (k === "nuovasempre") return b.setAttribute("aria-pressed", String(b.getAttribute("aria-pressed") !== "true"));
  if (k === "sempre") return torna(await salva("aggiungi", [{nome: x.nome, sempre: !x.sempre}]));
  if (k === "via") { if (!b.dataset.si) { b.dataset.si = "1"; b.style.color = "var(--bad,#d70015)"; b.setAttribute("aria-label", "Tocca ancora per togliere " + x.nome); return male(`Tocca ancora il cestino per togliere «${x.nome}»`); } return torna(await salva("togli", [{nome: x.nome}])); }
  if (k === "su" || k === "giu") { const n = S.lis.map(v => v.nome), i = Number(r.dataset.i), j = i + (k === "su" ? -1 : 1); [n[i], n[j]] = [n[j], n[i]]; return torna(await salva("ordina", n.map(nome => ({nome})))); }
  if (k === "aggiungi") { const nome = $("#sv-ln").value.trim(), prezzo = $("#sv-lp").value.trim(); if (!nome || !prezzo) return male("Scrivi il nome e il prezzo"); return torna(await salva("aggiungi", [{nome, prezzo, sempre: $("#sv-ls").getAttribute("aria-pressed") === "true"}])); }
  if (k === "leggi") { const d = await S.chiama(LU, {azione: "incolla", testo: $("#sv-inc").value}); S.letto = d.voci; const v = L(d.voci), no = L(d.non_capite);
    $("#sv-letto").innerHTML = `${v.length ? `<div style="margin-top:14px">${v.map((t, i) => `<div class="sv-riga" style="grid-template-columns:minmax(0,1fr) auto auto"><b style="font-weight:500">${esc(t.nome)}${t.prima != null && t.prima !== t.prezzo ? `<small class="sv-nota" style="display:block">adesso ${eur(t.prima)}</small>` : ""}</b><span>${eur(t.prezzo)}</span><button type="button" class="sv-sempre" data-sv="l-lettosempre" data-k="${i}" aria-pressed="${!!t.sempre}">Sempre</button></div>`).join("")}</div>` : ""}
      ${no.length ? `<p class="sv-manca" style="margin-top:12px">Non ho capito: ${no.map(t => `«${esc(t)}»`).join(", ")}. Scrivi il prezzo in fondo alla riga.</p>` : ""}${v.length ? `<button type="button" class="sv-b" style="margin-top:14px" data-sv="l-salva">Salva ${v.length === 1 ? "questa voce" : `queste ${v.length} voci`}</button>` : ""}`; $("#sv-letto").scrollIntoView({block: "nearest"}); return; }
  if (k === "lettosempre") { const t = S.letto[Number(b.dataset.k)]; t.sempre = !t.sempre; return b.setAttribute("aria-pressed", String(t.sempre)); }
  if (k === "salva") return torna(await salva("aggiungi", S.letto.map(t => ({nome: t.nome, prezzo: t.prezzo, sempre: !!t.sempre}))));
}
/* nome e prezzo di una voce si salvano uscendo dal campo */
document.addEventListener("focusout", async e => { const i = e.target; if (!S || !dlg || !dlg.contains(i) || !i.dataset || !i.dataset.l) return; const x = S.lis[Number(i.closest("[data-i]").dataset.i)], v = i.value.trim(), era = i.dataset.l === "nome" ? x.nome : cifra(x.prezzo); if (v === era || !v) { i.value = era; return; }
  try { const d = await S.chiama(LU, {azione: "aggiungi", ct_voci: [i.dataset.l === "nome" ? {nome: x.nome, nuovo_nome: v} : {nome: x.nome, prezzo: v}]}); if (!S) return; S.lis = d.voci; const n = S.lis[Number(i.closest("[data-i]").dataset.i)]; if (n) i.value = i.dataset.l === "nome" ? n.nome : cifra(n.prezzo); male(""); } catch (x2) { i.value = era; male(x2.message); } });

window.SkovoVenduta = {apri, dopoPrezzo, chiudi};
/* in Studio: la richiesta e lo scarico sono i suoi */
const St = window.Studio;
if (St) window.SkovoVenduta.studio = {chiama: (p, body) => St.api(p, body ? {body} : {}), scarica: (u, n) => St.scarica(u, n), dopo: () => { delete St.S.dati.stock; delete St.S.dati.prezzi; if (["stock", "oggi", "prezzi"].includes(St.S.tab)) St.rendiTab(); }};
})();
