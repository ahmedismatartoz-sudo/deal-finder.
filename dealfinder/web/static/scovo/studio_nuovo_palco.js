/* Skovo Studio, aspetto nuovo: il PALCO. Quando Jarvis fa una cosa lo schermo la mostra mentre succede.
   Ogni strumento di Jarvis (out.passi) ha la sua scena: StudioPalco.registra("nome altro_nome", async c => {...}).
   Regole: si disegna solo ciò che il server ha risposto (mai «fatto» prima che lo sia); una scena che si rompe non ferma
   niente (si legge la risposta e basta); si chiude con ✕, Esc, un cambio di sezione o da sola; movimento ridotto = tutto fermo.
   c = {scena, dati, out, domanda, vivo(), el, muovi, aspetta, scrivi, conta, spinta, timbro, graffetta, ic, esc} */
(() => {
"use strict";
const St = window.Studio, Jv = window.Jarvis, Nx = window.StudioNuovo;
if (!St || !Jv || !Nx || !document.documentElement.classList.contains("nx")) return;
const {esc, num, eur, S} = St, {ic} = Nx, L = x => Array.isArray(x) ? x.filter(y => y != null) : [], $ = id => document.getElementById(id);
const fermo = matchMedia("(prefers-reduced-motion: reduce)"), tel = matchMedia("(max-width: 979px)");
const MOLLA = "cubic-bezier(.3,1.35,.45,1)", ESCE = "cubic-bezier(.2,.8,.2,1)", ENTRA = "cubic-bezier(.5,0,.75,.3)";
const SCENE = new Map();
const palco = document.createElement("section"); palco.id = "palco"; palco.className = "nxp"; palco.hidden = true; palco.setAttribute("aria-label", "Jarvis al lavoro");
palco.innerHTML = `<div class="nxp-lui"><div class="nxp-volto"><canvas aria-hidden="true"></canvas></div><div class="nxp-testi"><p class="nxp-dom"></p><h2 class="nxp-dice" aria-live="polite"></h2><div class="nxp-tasti"></div></div></div><div class="nxp-scena"></div><button type="button" class="nxp-x" aria-label="Chiudi">${ic("chiudi")}</button>`;
document.body.append(palco);
const lui = palco.querySelector(".nxp-lui"), scena = palco.querySelector(".nxp-scena"), dice = palco.querySelector(".nxp-dice"), dom = palco.querySelector(".nxp-dom"), tasti = palco.querySelector(".nxp-tasti");
if (window.StudioVolto) window.StudioVolto.aggiungi(palco.querySelector("canvas"), () => !palco.hidden);
let giro = 0, timer = 0;

/* ---------- attrezzi delle scene ---------- */
const spinta = n => window.StudioVolto && window.StudioVolto.spinta(n);
const aspetta = ms => new Promise(r => setTimeout(r, fermo.matches ? 0 : ms));
function el(html, casa) { const t = document.createElement("template"); t.innerHTML = html.trim(); const n = t.content.firstElementChild; if (casa) casa.append(n); return n; }
/* muovi(elemento, fotogrammi, durata, {ritardo, curva, resta}) -> promessa */
function muovi(e, k, ms = 500, o = {}) {
  if (!e) return Promise.resolve(); if (fermo.matches || !e.animate) return Promise.resolve();
  const a = e.animate(k, {duration: ms, delay: o.ritardo || 0, easing: o.curva || ESCE, fill: o.resta ? "both" : "backwards", iterations: o.volte || 1, direction: o.verso || "normal"});
  return a.finished.catch(() => {});
}
const entra = (e, ms = 520, o = {}) => muovi(e, [{opacity: 0, transform: o.da || "translateY(26px) scale(.94)"}, {opacity: 1, transform: "none"}], ms, {curva: MOLLA, ...o});
/* lettere una dopo l'altra, come scritte in quel momento */
function scrivi(e, testo, passo = 26, ritardo = 0) {
  testo = String(testo ?? ""); e.setAttribute("aria-label", testo); if (fermo.matches || testo.length > 140) { e.textContent = testo; return Promise.resolve(); }
  e.innerHTML = testo.split(/(\s+)/).map(p => p.trim() ? `<span class="nxp-p">${[...p].map(x => `<i>${esc(x)}</i>`).join("")}</span>` : " ").join("");
  const l = e.querySelectorAll("i"); l.forEach((x, i) => muovi(x, [{opacity: 0, transform: "translateY(.35em) rotate(6deg)"}, {opacity: 1, transform: "none"}], 260, {ritardo: ritardo + i * passo}));
  return aspetta(ritardo + l.length * passo + 120);
}
function conta(e, da, a, ms = 900, fmt = num) {
  if (fermo.matches || !isFinite(a)) { e.textContent = fmt(a); return Promise.resolve(); } const t0 = performance.now();
  return new Promise(r => { const f = t => { const k = Math.min(1, (t - t0) / ms), q = 1 - Math.pow(1 - k, 4); e.textContent = fmt(Math.round(da + (a - da) * q)); k < 1 && e.isConnected ? requestAnimationFrame(f) : (e.textContent = fmt(a), r()); }; requestAnimationFrame(f); });
}
/* cifra che gira come i tabelloni di una volta */
function tabellone(e, testo) {
  e.innerHTML = [...String(testo)].map(x => `<span class="nxp-cif">${esc(x)}</span>`).join(""); if (fermo.matches) return Promise.resolve();
  [...e.children].forEach((x, i) => { const v = x.textContent; if (!/\d/.test(v)) return entra(x, 300, {ritardo: i * 60}); const giri = 4 + i * 2; let n = 0;
    const f = () => { n++; x.textContent = n >= giri ? v : String((+v + giri - n) % 10); muovi(x, [{transform: "rotateX(80deg)", opacity: .2}, {transform: "none", opacity: 1}], 90); if (n < giri) setTimeout(f, 62); }; f(); });
  return aspetta(4 * 62 + e.children.length * 124 + 120);
}
/* timbro: cala, batte, il foglio sobbalza, onda e scintille */
async function timbro(casa, testo, cl = "") {
  const t = el(`<div class="nxp-timbro ${cl}"><svg viewBox="0 0 24 24" aria-hidden="true"><path pathLength="1" d="M4.500 12.800l4.800 4.700L19.500 6.800"/></svg><b>${esc(testo)}</b></div>`, casa);
  await muovi(t, [{opacity: 0, transform: "scale(2.6) rotate(8deg)"}, {opacity: 1, transform: "scale(.93) rotate(-4deg)", offset: .8}, {transform: "scale(1) rotate(-4deg)"}], 420, {curva: "cubic-bezier(.6,0,.4,1)"});
  spinta(1); muovi(casa, [{transform: "translateY(5px) scale(.992)"}, {transform: "none"}], 420, {curva: MOLLA});
  const r = t.getBoundingClientRect(), q = scena.getBoundingClientRect(); const k = misura(); scintille((r.left - q.left + r.width / 2) / k, (r.top - q.top + r.height / 2) / k);
}
/* le scene sono disegnate a grandezza piena e rimpicciolite accanto a Jarvis: le distanze lette sullo schermo vanno riportate */
const misura = () => scena.offsetWidth ? scena.getBoundingClientRect().width / scena.offsetWidth || 1 : 1;
function scintille(x, y, n = 18) {
  if (fermo.matches) return; const o = el(`<i class="nxp-onda" style="left:${x}px;top:${y}px"></i>`, scena); muovi(o, [{opacity: .55, transform: "scale(.3)"}, {opacity: 0, transform: "scale(3.4)"}], 720).then(() => o.remove());
  for (let i = 0; i < n; i++) { const a = i / n * 6.28 + (i % 3) * .2, d = 70 + (i * 47) % 80, p = el(`<i class="nxp-sc c${i % 4}" style="left:${x}px;top:${y}px"></i>`, scena);
    muovi(p, [{opacity: 1, transform: "translate(0,0) scale(1)"}, {opacity: 1, transform: `translate(${Math.cos(a) * d}px,${Math.sin(a) * d}px) scale(1)`, offset: .55}, {opacity: 0, transform: `translate(${Math.cos(a) * d * 1.15}px,${Math.sin(a) * d + 46}px) scale(.3)`}], 820 + (i % 5) * 60).then(() => p.remove()); }
}
/* la graffetta: un pezzo passa dietro il foglio, uno davanti; scivola giù, stringe, e il foglio risponde */
const CLIP = "M17 9v27a7 7 0 0 1-14 0V11a10 10 0 0 1 20 0v29a13 13 0 0 1-26 0V16";
function graffetta(foglio, lato = 34) {
  const mk = cl => `<svg class="nxp-clip ${cl}" viewBox="-5 -1 30 56" style="left:${lato}px" aria-hidden="true"><path d="${CLIP}"/></svg>`;
  const d = el(mk("dietro"), foglio), v = el(mk("davanti"), foglio); foglio.classList.add("con-clip");
  const k = [{opacity: 0, transform: "translate(60px,-190px) rotate(46deg)"}, {opacity: 1, transform: "translate(14px,-84px) rotate(-14deg)", offset: .5}, {opacity: 1, transform: "translate(0,-44px) rotate(-7deg)", offset: .68}, {opacity: 1, transform: "rotate(-7deg)"}];
  muovi(d, k, 760, {curva: "cubic-bezier(.4,0,.3,1)"}); return muovi(v, k, 760, {curva: "cubic-bezier(.4,0,.3,1)"}).then(() => { spinta(.6); return muovi(foglio, [{transform: "none"}, {transform: "rotate(-1.6deg) translateY(4px)"}, {transform: "none"}], 420, {curva: MOLLA}); });
}

/* ---------- apertura, risposta, chiusura ---------- */
const vivo = n => n === giro && !palco.hidden;
function parole(e, t) {
  e.textContent = t; if (fermo.matches || !t || t.length > 220) return; e.innerHTML = t.split(/(\s+)/).map(x => x.trim() ? `<span>${esc(x)}</span>` : " ").join("");
  [...e.children].forEach((x, i) => muovi(x, [{opacity: 0, transform: "translateY(14px)"}, {opacity: 1, transform: "none"}], 420, {ritardo: i * 42, curva: MOLLA}));
}
/* DOVE sta (21/12 notte: «non voglio che apri una pagina nuova»): mai una schermata sopra. Su Oggi vive dentro il riquadro di Jarvis: lui si sposta
   un po', accanto gli esce la scena in piccolo, sotto la frase; poi torna al suo posto. Nelle altre sezioni è un cartoncino in basso, la pagina resta lì. */
const casaJ = () => document.querySelector("#nxj-eroe .nxj-centro"), stile = (e, o) => { for (const k in o) e.style.setProperty(k, o[k]); };
let modo = "", nido = null, larga = false;
function inCasa() { const e = $("nxj-eroe"), c = casaJ(); if (S.tab !== "oggi" || !e || e.hidden || !c || !c.offsetWidth || document.body.classList.contains("ch-su")) return false; const q = c.querySelector(".nxj-volto").getBoundingClientRect(); return q.top > -q.height * .4 && q.bottom < innerHeight + 40; }
function apri(domanda) {
  if (S.fuori || (tel.matches && (Jv.foglio || document.body.classList.contains("ch-su"))) || document.querySelector("dialog[open]") || document.body.classList.contains("sm-modifica")) return false;
  giro++; clearTimeout(timer); pulisci(); modo = inCasa() ? "casa" : "angolo"; larga = false;
  palco.className = "nxp " + modo; palco.removeAttribute("style"); scena.innerHTML = ""; tasti.innerHTML = ""; dom.textContent = domanda ? "«" + domanda.slice(0, 140) + "»" : ""; dice.textContent = "";
  if (modo === "casa") {
    const c = casaJ(), v = c.querySelector(".nxj-volto"), f = c.querySelector(".nxj-campo");
    f.style.transition = "none"; f.style.marginTop = "";      /* 25/12: una risposta subito dopo l'altra: il campo stava ancora tornando su, la misura era sbagliata e la frase finiva sopra il resto */
    nido = {c, f, top: f.offsetTop, lato: v.offsetWidth, x: v.offsetLeft, y: v.offsetTop, testi: c.querySelector(".nxj-saluto").offsetTop};
    c.append(palco); c.classList.add("recita"); stile(palco, {"--d": nido.lato + "px", "--jx": nido.x + "px", "--jy": nido.y + "px", "--js": 1, "--ty": nido.testi + "px"});
  } else { nido = null; document.body.append(palco); }
  palco.hidden = false; document.body.classList.add("nxp-su"); if (window.StudioSfera) window.StudioSfera.sveglia(); spinta(1);
  return true;
}
/* mette Jarvis di lato, la scena accanto e la frase sotto, con le misure di adesso */
function disponi(conScena, grande) {
  const T = palco.querySelector(".nxp-testi"), picc = tel.matches, casa = modo === "casa", aria = picc ? 0 : 24;
  if (casa && !conScena) { stile(palco, {"--d": nido.lato + "px", "--jx": nido.x + "px", "--jy": nido.y + "px", "--js": 1, "--ty": nido.testi + "px"});      /* 26/12: senza scena la sfera torna grande al suo posto: il foglio d'attesa l'aveva messa di lato e copriva la frase */
    spazio(nido.testi + T.offsetHeight + 14); return; }
  if (casa && grande && !picc && !larga) { const g = document.querySelector("#nxj-eroe .nxj-in").getBoundingClientRect(), c = nido.c.getBoundingClientRect(); if (g.width > c.width + 60) { larga = true; stile(palco, {left: c.left - g.left > 0 ? g.left - c.left + "px" : "0px", right: c.right - g.right + "px"}); palco.classList.add("larga"); nido.dx = c.left - g.left; nido.W = g.width; } }
  const W = casa ? (larga ? nido.W : nido.c.clientWidth) : palco.clientWidth, sotto = grande && picc;
  if (larga) {      /* le auto: lui e la frase a sinistra, le auto a destra */
    const alt = nido.top - 34, k = Math.min(alt / 690, W * .6 / 720), col = W * .34, d = Math.min(200, col * .62); stile(palco, {"--tl": "24px", "--tw": col - 24 + "px"}); const h = T.offsetHeight, su = Math.max(10, (nido.top - d - 14 - h) / 2);
    stile(palco, {"--d": nido.lato + "px", "--jx": 24 + (col - 24 - d) / 2 + "px", "--jy": su + "px", "--js": d / nido.lato, "--sx": col + (W - col - 720 * k) / 2 + "px", "--sy": "17px", "--sk": k, "--vw": "720px", "--vh": "690px", "--ty": su + d + 14 + "px"}); return;
  }
  const vw = picc ? innerWidth - 32 : 620, vh = picc ? 430 : 640, h = T.offsetHeight;
  const d = sotto ? 74 : picc ? 92 : casa ? Math.min(210, W * .3) : 132, x0 = aria + (picc && !casa ? 14 : 0);
  const sx = sotto ? x0 : x0 + d + (picc ? 8 : 18), lw = W - sx - x0; let k = lw / vw, sy = sotto ? d + 6 : casa && !picc ? 18 : 12;
  if (casa && !picc) k = Math.min(k, (nido.top - sy - h - 22) / vh); else if (!casa && !picc) k = Math.min(k, .56); else if (sotto) k = Math.min(k, .82);
  const alta = vh * k, jx = sotto ? (W - d) / 2 : x0, jy = sotto ? 0 : sy + (alta - d) / 2, ty = sy + alta + (picc ? 8 : 12), base = casa ? nido.lato : 200;
  stile(palco, {"--d": base + "px", "--jx": jx + "px", "--jy": jy + "px", "--js": d / base, "--sx": sx + (lw - vw * k) / 2 + "px", "--sy": sy + "px", "--sk": k, "--vw": vw + "px", "--vh": vh + "px", "--ty": ty + "px"});
  if (casa) spazio(ty + h + 12); else palco.style.height = ty + h + (picc ? 18 : 24) + "px";
}
/* sul telefono il riquadro cresce quanto serve e poi torna com'era; sul computer c'è già posto */
function spazio(serve) { if (!nido) return; const x = Math.max(0, serve - nido.top); nido.f.style.transition = "margin-top .55s var(--esce)"; nido.f.style.marginTop = x ? `calc(${nido.margine || (nido.margine = getComputedStyle(nido.f).marginTop)} + ${x}px)` : ""; }
function pulisci() { document.querySelectorAll(".nxj-centro.recita").forEach(c => { c.classList.remove("recita"); const f = c.querySelector(".nxj-campo"); if (f) { f.style.marginTop = ""; } }); }
function chiudi(perche) {
  if (palco.hidden || palco.classList.contains("esce")) return; giro++; clearTimeout(timer); palco.classList.add("esce"); document.body.classList.remove("nxp-su");
  const mio = giro, via = () => { if (giro !== mio) return; pulisci(); palco.hidden = true; palco.classList.remove("esce", "mostra", "larga"); scena.innerHTML = ""; document.body.append(palco); if (window.StudioSfera) window.StudioSfera.sveglia(); };
  if (fermo.matches || perche === "sezione") return via();
  if (modo === "casa") {      /* la scena si ritira verso di lui e lui torna al centro */
    muovi(scena, [{opacity: 1}, {opacity: 0}], 240, {resta: true}).then(() => scena.getAnimations().forEach(a => a.cancel())); muovi(palco.querySelector(".nxp-testi"), [{opacity: 1}, {opacity: 0}], 200, {resta: true}).then(() => aspetta(420)).then(() => palco.querySelector(".nxp-testi").getAnimations().forEach(a => a.cancel()));
    if (larga) stile(palco, {left: "0px", right: "0px"}); stile(palco, {"--d": nido.lato + "px", "--jx": nido.x + "px", "--jy": nido.y + "px", "--js": 1}); nido.f.style.marginTop = ""; setTimeout(via, 560);
  } else muovi(palco, [{opacity: 1, transform: "none"}, {opacity: 0, transform: "translateY(40px) scale(.94)"}], 260, {resta: false}).then(via);
}
const daSola = ms => { clearTimeout(timer); if (!ms) return; palco.classList.add("finito"); const fine = () => { if (Jv.voce === "parla") { timer = setTimeout(fine, 900); return; } chiudi("finito"); }; timer = setTimeout(fine, ms); };
palco.addEventListener("pointermove", () => { if (palco.classList.contains("finito")) { palco.classList.remove("finito"); clearTimeout(timer); timer = setTimeout(() => chiudi("finito"), 5000); } }, {passive: true});
palco.querySelector(".nxp-x").addEventListener("click", () => chiudi("x"));
/* 22/12: durante una scena il volto di sempre è nascosto e Jarvis è questo: si tocca per parlare o fermarlo come l'altro */
{ const v = palco.querySelector(".nxp-volto"), Vo = window.Voce; v.addEventListener("pointerdown", e => Vo.premi(e, false)); for (const k of ["pointerup", "pointercancel"]) v.addEventListener(k, () => Vo.rilascia()); v.addEventListener("contextmenu", e => e.preventDefault()); v.addEventListener("click", () => Vo.tocca({clic: true, daFab: false})); }
addEventListener("keydown", e => { if (e.key === "Escape" && !palco.hidden && !document.querySelector("dialog[open]")) { e.stopPropagation(); chiudi("esc"); } }, true);
document.addEventListener("click", e => { if (!palco.hidden && !palco.contains(e.target) && e.target.closest && e.target.closest("[data-tab]")) chiudi("sezione"); }, true);
/* il sì e il no toccati qui: li raccoglie studio.js come sempre (data-conferma / data-annulla) */
palco.addEventListener("click", e => { if (e.target.closest("[data-st4-richiedi]")) return chiudi("sezione"); const b = e.target.closest("[data-conferma],[data-annulla]"); if (!b) return; tasti.querySelectorAll("button").forEach(x => { x.disabled = true; });
  if (b.dataset.annulla) return setTimeout(() => chiudi("deciso"), 200);
  const f = scena.querySelector(".nxp-foglio"); if (f) muovi(f, [{transform: "none"}, {transform: "translateY(-10px) scale(1.02)"}, {transform: "none"}], 460, {curva: MOLLA}); parole(dice, "Lo faccio…"); });

/* ---------- si muove SUBITO: appena capisce di cosa si parla si sposta e prepara il foglio, poi arriva la scena vera ---------- */
const TEMI = [["promemoria", "orologio", /\bpromemoria|ricorda(?:mi|rmi|ti)\b/i], ["targa", "stock", /\btarga\b/i], ["sociale", "social", /\b(?:post|instagram|tik ?tok|facebook|social|storia|reel)\b/i], ["messaggio", "chat", /\bwhats ?app|messaggi|\bscriv\w*|\b(?:manda|invia)(?:gli|le|lo|re)?\b|\bemail|\bmail\b/i],
  ["agenda", "agenda", /\bagenda|appuntament|impegn|\bvisit[ae]\b|cosa (?:ho|c.è|abbiamo)\b.*\b(?:oggi|domani|settimana)|\b(?:oggi|domani) cosa/i], ["preventivo", "fatture", /^(?!.*\b(?:non|senza|niente|nessun)\b.{0,30}\b(?:preventiv|document|pdf|fattur|contratt)).*(?:\bpreventiv[oi]\b|\bpdf\b|\bfattur(?:a|e|are|ala|ale)\b|\bdocument[oi]\b|\bcontratt[oi]\b)/is], ["officina", "officina", /officin|\blavor[io]\b|\bscheda\b|tagliand|meccanic|ricamb|riparaz/i],
  ["conti", "conti", /\bconti\b|incass|guadagn|\bmargin|spes[ae]|\bsoldi|fatturato/i], ["prezzo", "prezzi", /\bprezz|abbass|\balz[ao]|ribass|quanto (?:cost|chied|val)/i], ["auto", "stock", /\bauto\b|macchin|\bstock\b|occasion|\bvettur|\b(?:golf|polo|panda|punto|500|yaris|audi|bmw|mercedes|fiat|ford|renault|peugeot|opel|toyota|jeep|volkswagen|citro[eë]n|smart|alfa|lancia|dacia|nissan|kia|hyundai|skoda|seat|volvo|mini)\b/i], ["clienti", "crm", /\bclient|trattativ|contatt/i]];
const tema = t => TEMI.find(x => x[2].test(String(t || "")));
function anticipa(frase) {
  const t = tema(frase); spinta(1); if (!t || (Jv.foglio && tel.matches) || !apri(frase)) return false; const n = ++giro;
  const f = el(`<article class="nxp-foglio nxp-attesa"><header>${ic(t[1])}</header><i></i><i></i><i></i></article>`, scena); parole(dice, "Un attimo…"); disponi(true, false); void palco.offsetWidth; palco.classList.add("mostra");
  if (modo === "angolo") muovi(palco, [{opacity: 0, transform: "translateY(60px) scale(.92)"}, {opacity: 1, transform: "none"}], 420, {curva: MOLLA}); entra(f, 480, {da: "translateX(-90px) scale(.4) rotate(-12deg)", ritardo: 120});
  timer = setTimeout(() => { if (giro === n) chiudi("nessuna risposta"); }, 60000); return true;
}
/* domanda scritta: si parte subito anche qui */
/* la risposta di prima non resta lì sotto la domanda nuova; ma un sì in attesa sì: se la «frase» era rumore i tasti servono ancora (24/12) */
function pensa(domanda) { if (!anticipa(domanda) && !palco.hidden && !(S.azione && palco.querySelector("[data-conferma]"))) chiudi("sezione"); }
async function mostra(out, opz) {
  out = out || {}; if ((out.gia_decisa && !String(out.risposta || "").trim()) || (St.senzaNiente && St.senzaNiente(out))) { if (scena.querySelector(".nxp-attesa")) chiudi("sezione"); return; }      /* 23/12: rumore, niente da dire: niente riquadri */
  /* un sì con l'anteprima (il video del post, i commercianti a cui va la proposta): si vede prima di dire sì, nella conversazione; qui c'erano solo i tasti */
  const az = out.azione; if (az && (az.mostra || L(az.mostra_tutti).length)) { chiudi("sezione"); document.dispatchEvent(new CustomEvent("studio:conferma-visibile")); return; }
  const n0 = palco.hidden || palco.classList.contains("esce"); if (n0 && !apri(opz && opz.domanda)) return; const n = ++giro; clearTimeout(timer); tasti.innerHTML = "";      /* i tasti della risposta di prima (o il «Sì» già toccato) */
  if (opz && opz.domanda && !dom.textContent) { dom.textContent = "«" + String(opz.domanda).slice(0, 140) + "»"; entra(dom, 420); }
  const nomi = [...L(out.passi), out.strumento].filter(x => typeof x === "string"), esiti = L(out.scene).filter(x => x && x.tipo), auto = L(out.auto), testo = String(out.risposta || "").trim();
  const sch = out.schermo || {}; if (sch.tab) return chiudi("va alla sezione");                              /* «apri lo stock»: ci si va e basta */
  /* 23/12: le auto sono già nella pagina (Occasioni): il riquadro non le copre */
  const inPagina = !!(auto.length && sch.auto && S.tab === "auto"); if (inPagina && !out.azione) return chiudi("sezione");
  const coda = [];
  if (auto.length && !inPagina) coda.push([SCENE.get("@auto"), {auto, stock: !!(opz && opz.stock)}]);
  const tg = esiti.filter(x => x.tipo === "targa"); if (tg.length > 1) { const u = Object.assign({}, ...tg); esiti.splice(0, esiti.length, ...esiti.filter(x => x.tipo !== "targa"), u); }      /* targa + prezzo di mercato: una macchina sola */
  for (const s of esiti) { const f = SCENE.get(s.nome || s.tipo) || SCENE.get("@" + s.tipo); if (f) coda.push([f, s]); }
  if (!coda.length && !out.azione) for (const k of [...new Set(nomi)].reverse()) { const f = SCENE.get(k); if (f) { coda.push([f, {nome: k}]); break; } }
  if (!out.azione) for (const k of L(out.strumenti).filter(k => !esiti.some(x => (x.nome || x.tipo) === k)).slice(0, 3)) { const f = SCENE.get(k); if (f) coda.push([f, {nome: k}]); }      /* un piano appena confermato: una scena per cosa fatta */
  if (out.azione) coda.push([SCENE.get("@conferma"), out.azione]);
  if (!coda.length) { if (testo.length > 260 || L(sch.riquadri).length) { chiudi("testo lungo"); Jv.vai("chat", {foglio: true, perche: "risposta lunga"}); return; } coda.push([SCENE.get("@parola"), {testo}]); }
  const intera = coda.some(x => x[0] !== SCENE.get("@parola")), grande = !!auto.length && !inPagina;
  if (!intera && Jv.foglio) return chiudi("la risposta è già nella chat");
  palco.classList.toggle("lungo", testo.length > 150); parole(dice, testo); disponi(intera, grande); void palco.offsetWidth; palco.classList.toggle("mostra", intera); if (n0 && modo === "angolo") muovi(palco, [{opacity: 0, transform: "translateY(60px) scale(.92)"}, {opacity: 1, transform: "none"}], 480, {curva: MOLLA});
  await aspetta(intera ? 320 : 40); if (!vivo(n)) return; let ferma = !!out.azione || !!auto.length;
  for (const [f, dati] of coda.slice(0, 4)) {
    if (!f) continue; if (scena.children.length) { const prova0 = scena.querySelector(".nxp-attesa"); if (!prova0) await aspetta(700); if (!vivo(n)) return; await Promise.all([...scena.children].map(x => muovi(x, [{opacity: 1, transform: "none"}, {opacity: 0, transform: "translateX(-60px) scale(.9)"}], 300, {curva: ENTRA, resta: true}))); scena.innerHTML = ""; }
    try { const r = await f({scena, dati, out, domanda: opz && opz.domanda, vivo: () => vivo(n), el, muovi, entra, aspetta, scrivi, conta, tabellone, spinta, timbro, scintille, graffetta, ic, esc, num, eur, tasti, L, MOLLA, ESCE}); if (r === "ferma") ferma = true; }
    catch (e) { if (window.console) console.warn("palco", e); }
    if (!vivo(n)) return;
  }
  if (out.riprova && !tasti.children.length) { tasti.innerHTML = `<button type="button" class="st-btn" data-st4-richiedi="${esc(out.riprova)}">Riprova</button>`; ferma = true; }      /* rete o server: si riprova da qui */
  /* un documento fatto (PDF, preventivo) o un link: il tasto per aprirlo sta anche qui */
  const doc = [].concat(sch.file || []).filter(Boolean)[0], quadri = L(sch.riquadri).length, colleg = L(out.link).length && typeof linkHtml === "function" ? linkHtml(out.link) : "";
  if (!tasti.children.length && !out.azione && (doc || colleg || quadri)) {
    if (doc || quadri) { const b = el(`<button type="button" class="st-btn">${ic("chat")}${doc ? ({foto: "Guarda l'immagine", audio: "Ascolta l'audio"}[doc.genere] || "Apri il documento") : "Vedi i dettagli"}</button>`, tasti); b.addEventListener("click", () => { chiudi("documento"); Jv.vai("chat", {foglio: true, perche: "documento"}); }); } else tasti.innerHTML = colleg;
    [...tasti.children].forEach((x, i) => entra(x, 420, {ritardo: i * 60})); ferma = true;
  }
  if (tasti.children.length) disponi(intera, grande);
  if (!ferma) daSola(Math.min(6500, 2400 + testo.length * 26));
}

/* ---------- aggancio: domanda che parte, risposta che arriva (scritta, detta, o dopo un «sì») ---------- */
const mrPrima = window.mostraRisposta;
if (typeof mrPrima === "function") window.mostraRisposta = function (out, opz) { const occupata = document.querySelector("dialog[open]"), r = mrPrima.apply(this, arguments); if (occupata && occupata.open && dopoFinestra(occupata, out, opz)) return r; try { mostra(out, opz && typeof opz === "object" ? opz : {}); } catch (e) {} return r; };
if (typeof mrPrima === "function") St.mostraRisposta = window.mostraRisposta;      /* la voce dal vivo e i moduli chiamano Studio.mostraRisposta: stessa strada, stesse scene */
/* la risposta arrivata con una finestra già aperta (domanda fatta, poi aperta una scheda) non si vedeva da nessuna parte: si dice subito
   in un avviso e, chiusa la finestra, compare al suo posto (solo l'ultima, e un «Confermi?» solo se è ancora da decidere) */
let rimasta = null;
function dopoFinestra(d, out, opz) {
  const testo = String((out || {}).risposta || "").replace(/\s+/g, " ").trim(); if (!testo || (out.schermo || {}).tab) return false;
  St.toast("Jarvis: " + (testo.length > 110 ? testo.slice(0, 110) + "…" : testo)); const mia = rimasta = {};
  d.addEventListener("close", () => setTimeout(() => { if (rimasta !== mia || S.occupato || document.querySelector("dialog[open]") || (out.azione && !(S.azione && String(S.azione.id) === String(out.azione.id)))) return; rimasta = null; try { mostra(out, opz && typeof opz === "object" ? opz : {}); } catch (e) {} }, 260), {once: true});
  return true;
}
let ultimaVoce = "";
Jv.quando((ora, prima) => { if (ora.voce === "pensa" && prima.voce !== "pensa" && ora.perche === "domanda a voce") return palco.hidden ? spinta(1) : undefined;      /* voce dal vivo: la frase arriva con la risposta */
  if (ora.voce === "pensa" && prima.voce !== "pensa" && S.occupato) { const m = [...document.querySelectorAll("#st-chat .st-msg.io")].pop(); setTimeout(() => { const u = [...document.querySelectorAll("#st-chat .st-msg.io")].pop() || m; ultimaVoce = u ? u.textContent.trim() : ""; if (S.occupato) pensa(ultimaVoce); }, 0); } });
window.StudioPalco = {registra: (nomi, f) => nomi.trim().split(/\s+/).forEach(k => SCENE.set(k, f)), mostra, apri, chiudi, scene: SCENE, el, muovi, entra, aspetta, scrivi, conta, tabellone, timbro, graffetta, scintille, spinta, misura, anticipa, tema};
let largoS = innerWidth; addEventListener("resize", () => { if (innerWidth === largoS) return; largoS = innerWidth; if (!palco.hidden) chiudi("sezione"); }, {passive: true});

/* ========== SCENE ========== */
/* risposta semplice: le parole di Jarvis bastano */
SCENE.set("@parola", async () => {});

/* da confermare: il foglio arriva, le righe si scrivono, i due tasti aspettano */
SCENE.set("@conferma", async c => {
  const az = c.dati, passi = c.L(az.passi).length > 1 ? c.L(az.passi) : [az.riassunto];
  const f = c.el(`<article class="nxp-foglio nxp-da"><header>${c.ic("regola")}<span>Da confermare</span></header><ol></ol><div class="nxp-riga-firma"><i></i><small>il tuo sì</small></div></article>`, c.scena);
  await c.muovi(f, [{opacity: 0, transform: "translateY(120%) rotate(9deg)"}, {opacity: 1, transform: "none"}], 760, {curva: c.MOLLA}); if (!c.vivo()) return;
  c.graffetta(f); await c.aspetta(420);
  const ol = f.querySelector("ol");      /* 25/12: tutti i passi, anche oltre il sesto; l'elenco scorre dentro il foglio e alla fine torna in cima */
  for (const [n, p] of passi.entries()) { if (!c.vivo()) return; const li = c.el("<li></li>", ol); if (n < 6) await c.scrivi(li, p, passi.length > 2 ? 9 : 15); else li.textContent = p; ol.scrollTop = ol.scrollHeight; }
  const sotto = () => ol.classList.toggle("altro", ol.scrollHeight - ol.clientHeight - ol.scrollTop > 6); ol.scrollTop = 0; sotto(); ol.addEventListener("scroll", sotto, {passive: true});
  c.muovi(f.querySelector(".nxp-riga-firma i"), [{transform: "scaleX(0)"}, {transform: "none"}], 500);
  tasti.innerHTML = `<button type="button" class="st-btn" data-conferma="${esc(az.id)}">${ic("spunta")}Sì, ${passi.length > 1 ? "fai tutto" : "fallo"}</button><button type="button" class="st-btn leggero" data-annulla="${esc(az.id)}">No, lascia stare</button>`;
  [...tasti.children].forEach((b, i) => c.entra(b, 520, {ritardo: i * 90})); disponi(true, false); return "ferma";
});

/* appuntamento: calendario che si apre, il giorno si illumina, il foglietto esce da lì, si compila, graffetta e timbro */
const GIORNI = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"], MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"];
function leggiQuando(t) {
  t = String(t || ""); let m = /(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}:\d{2}))?/.exec(t), d, ora = "";
  if (m) { d = new Date(+m[1], +m[2] - 1, +m[3]); ora = m[4] || ""; }
  else if ((m = /(\d{1,2})\/(\d{1,2})(?:\/(\d{4}))?(?:\D+(\d{1,2}[:.]\d{2}))?/.exec(t))) { const o = new Date(); d = new Date(m[3] ? +m[3] : o.getFullYear(), +m[2] - 1, +m[1]); if (!m[3] && d < new Date(o.getFullYear(), o.getMonth(), o.getDate() - 60)) d.setFullYear(o.getFullYear() + 1); ora = (m[4] || "").replace(".", ":").padStart(m[4] ? 5 : 0, "0"); }
  return d && !isNaN(d) ? {d, ora} : null;
}
async function calendario(c, q) {
  const primo = new Date(q.d.getFullYear(), q.d.getMonth(), 1), vuoti = (primo.getDay() + 6) % 7, gg = new Date(q.d.getFullYear(), q.d.getMonth() + 1, 0).getDate(), oggi = new Date(), stesso = oggi.getMonth() === q.d.getMonth() && oggi.getFullYear() === q.d.getFullYear();
  const cal = c.el(`<div class="nxp-cal"><div class="nxp-anelli">${"<i></i>".repeat(8)}</div><header><b>${MESI[q.d.getMonth()]}</b><span>${q.d.getFullYear()}</span></header><div class="nxp-sett">${GIORNI.map(g => `<small>${g}</small>`).join("")}</div>
    <div class="nxp-gg">${"<span></span>".repeat(vuoti)}${[...Array(gg)].map((_, i) => `<span data-g="${i + 1}" class="${stesso && i + 1 === oggi.getDate() ? "oggi" : ""} ${stesso && i + 1 < oggi.getDate() ? "ieri" : ""}">${i + 1}</span>`).join("")}</div></div>`, c.scena);
  const cas = [...cal.querySelectorAll("[data-g]")];
  c.muovi(cal, [{opacity: 0, transform: "perspective(1200px) rotateX(-88deg)"}, {opacity: 1, transform: "perspective(1200px) rotateX(14deg)", offset: .7}, {transform: "none"}], 820, {curva: "cubic-bezier(.3,.7,.3,1)"});
  cal.querySelectorAll(".nxp-anelli i").forEach((a, i) => c.muovi(a, [{transform: "translateY(-30px)", opacity: 0}, {transform: "none", opacity: 1}], 380, {ritardo: 260 + i * 34, curva: c.MOLLA}));
  cas.forEach((x, i) => c.muovi(x, [{opacity: 0, transform: "scale(.3)"}, {opacity: x.classList.contains("ieri") ? .35 : 1, transform: "none"}], 340, {ritardo: 380 + i * 16, curva: c.MOLLA}));
  await c.aspetta(1050); if (!c.vivo()) return null;
  /* la luce salta di giorno in giorno fino a quello giusto */
  const fine = q.d.getDate(), da = stesso && oggi.getDate() < fine ? oggi.getDate() : 1, via = [...new Set([da, ...[...Array(5)].map((_, i) => Math.round(da + (fine - da) * (i + 1) / 6)), fine])], luce = c.el('<i class="nxp-luce"></i>', cal.querySelector(".nxp-gg"));
  let px = null; for (const g of via) { const x = cas[g - 1]; if (!x || !c.vivo()) return null; const n = `translate(${x.offsetLeft}px,${x.offsetTop}px)`; luce.style.width = x.offsetWidth + "px"; luce.style.height = x.offsetHeight + "px"; luce.style.transform = n; if (px) await c.muovi(luce, [{transform: px}, {transform: n}], g === fine ? 260 : 96, {curva: g === fine ? c.MOLLA : "linear"}); px = n; }
  const scelto = cas[fine - 1]; scelto.classList.add("scelto"); c.spinta(.7); cas.forEach(x => { if (x !== scelto) x.classList.add("via"); });
  await c.muovi(luce, [{transform: px + " scale(1)"}, {transform: px + " scale(1.5)"}, {transform: px + " scale(1.12)"}], 460, {curva: c.MOLLA}); return {cal, scelto};
}
function targaDi(t) { const m = /\b([A-Z]{2})\s?(\d{3})\s?([A-Z]{2})\b/.exec(String(t || "").toUpperCase()); return m ? m.slice(1).join(" ") : ""; }
async function appuntamento(c) {
  const d = c.dati, q = leggiQuando(d.nuovo_orario || d.quando || d.quando_frase), tolto = !!d.annullato, titolo = d.titolo || d.annullato || d.fatto || d.testo || d.frase || "Appuntamento";
  let r = null; if (q) { r = await calendario(c, q); if (!c.vivo()) return; }
  const veicolo = String(d.veicolo || ""), targa = targaDi(veicolo), auto = veicolo.replace(/\b[A-Z]{2}\s?\d{3}\s?[A-Z]{2}\b/i, "").trim();
  const f = c.el(`<article class="nxp-foglio nxp-app"><div class="nxp-quando"><b class="nxp-ora"></b><span></span></div><h3></h3><div class="nxp-righe"></div></article>`, c.scena);
  if (r) { /* il foglietto nasce dal giorno scelto; il calendario si fa da parte */
    r.cal.classList.add("dietro"); c.muovi(r.cal, [{transform: "none", opacity: 1}, {transform: "translate(-9%,-7%) scale(.8) rotate(-5deg)", opacity: .5}], 720, {resta: true});
    const a = r.scelto.getBoundingClientRect(), b = f.getBoundingClientRect(), k = misura(); await c.muovi(f, [{opacity: .2, transform: `translate(${(a.left + a.width / 2 - b.left - b.width / 2) / k}px,${(a.top + a.height / 2 - b.top - b.height / 2) / k}px) scale(.08) rotate(-24deg)`}, {opacity: 1, transform: "translateY(-34px) scale(1.04) rotate(3deg)", offset: .62}, {opacity: 1, transform: "none"}], 860, {curva: "cubic-bezier(.35,.1,.25,1)"}); }
  else await c.entra(f, 620, {da: "translateY(90px) rotate(6deg) scale(.9)"});
  if (!c.vivo()) return; const g = f.querySelector(".nxp-quando span"), o = f.querySelector(".nxp-ora");
  if (q) { g.textContent = q.d.toLocaleDateString("it-IT", {weekday: "long", day: "numeric", month: "long"}); c.entra(g, 420, {da: "translateX(-20px)"}); if (q.ora) await c.tabellone(o, q.ora); else o.remove(); }
  else { o.remove(); g.textContent = d.quando || d.quando_frase || ""; }
  if (!c.vivo()) return; await c.scrivi(f.querySelector("h3"), titolo, 22);
  const righe = f.querySelector(".nxp-righe"), agg = async (icona, html) => { if (!c.vivo()) return; const x = c.el(`<div>${c.ic(icona)}<span>${html}</span></div>`, righe); c.muovi(x.firstElementChild, [{transform: "scale(0) rotate(-90deg)"}, {transform: "none"}], 420, {curva: c.MOLLA}); await c.entra(x, 400, {da: "translateX(46px)"}); };
  if (d.cliente) await agg("crm", esc(d.cliente)); if (auto) await agg("stock", esc(auto));
  if (targa && c.vivo()) { const t = c.el(`<div class="nxp-targa"><i>I</i><b>${esc(targa)}</b><i></i></div>`, righe); await c.muovi(t, [{opacity: 0, transform: "translateY(-120px) rotate(-10deg)"}, {opacity: 1, transform: "translateY(0) rotate(2deg)", offset: .6}, {transform: "translateY(-9px) rotate(-1deg)", offset: .8}, {transform: "none"}], 640, {curva: "ease-in"}); }
  if (d.ripeti) await agg("orologio", esc(d.ripeti)); if (d.notifica) await agg("notifiche", esc(String(d.notifica))); if (d.attenzione) await agg("attenzione", esc(d.attenzione));
  if (!c.vivo()) return; await c.graffetta(f); if (!c.vivo()) return;
  await c.timbro(f, tolto ? "Annullato" : d.fatto ? "Completato" : /^promemoria/.test(d.tipo || "") ? "Te lo ricordo" : d.nuovo_orario ? "Spostato" : "Fissato", tolto ? "rosso" : "");
}
for (const k of ["crea_appuntamento", "sposta_appuntamento", "fissa_visita", "promemoria"]) SCENE.set("@" + k, appuntamento);

/* auto: Jarvis si sposta e le macchine gli scorrono accanto, una alla volta, con i numeri che si riempiono */
SCENE.set("@auto", async c => {
  const a = c.L(c.dati.auto).slice(0, 10), box = c.el(`<div class="nxp-auto"><div class="nxp-strada"><i></i></div><div class="nxp-pista"></div><div class="nxp-giu"><button type="button" aria-label="Precedente">${c.ic("freccia")}</button><div class="nxp-min"></div><button type="button" aria-label="Successiva">${c.ic("freccia")}</button></div></div>`, c.scena), pista = box.querySelector(".nxp-pista"), min = box.querySelector(".nxp-min");
  const okFoto = u => /^(https:\/\/|data:image\/|\/(?![\\/]))/i.test(String(u || "")), maxKm = 200000;
  const carte = a.map((x, i) => { const g = x.guadagno_da ?? x.gain, n = c.el(`<article class="nxp-carta" data-i="${i}" tabindex="0"><div class="nxp-foto">${okFoto(x.foto) ? `<img src="${esc(x.foto)}" alt="" referrerpolicy="no-referrer">` : c.ic("stock")}<u></u>${x.nuova ? "<em>Nuova</em>" : ""}</div>
      <div class="nxp-dati"><h3>${esc(x.nome || "Auto")}</h3><p>${esc([x.anno, x.zona].filter(Boolean).join(" · "))}</p><div class="nxp-num"><div><small>Prezzo</small><b data-v="${esc(x.prezzo ?? "")}">${eur(x.prezzo)}</b></div>${g != null && isFinite(g) ? `<div class="g"><small>Margine stimato</small><b data-v="${esc(g)}" data-piu>+${eur(g)}</b></div>` : ""}</div>
      ${x.km != null ? `<div class="nxp-km"><span>${num(x.km)} km</span><i><u style="--w:${Math.min(1, x.km / maxKm)}"></u></i></div>` : ""}</div></article>`, pista);
    const m = c.el(`<button type="button" data-i="${i}" aria-label="${esc(x.nome || "Auto")}"></button>`, min); return {n, m, x}; });
  let ora = -1, mano = false;
  const posa = (i, primo) => { if (i === ora || !carte[i]) return; const avanti = i > ora; ora = i;
    carte.forEach((k, j) => { const d = j - i, s = Math.sign(d), q = Math.abs(d); k.n.style.transform = d ? `translateX(${s < 0 ? -24 - (q - 1) * 8 : 58 + (q - 1) * 16}%) translateZ(${(s < 0 ? -300 : -180) * q}px) rotateY(${-s * 34}deg)` : "none"; k.n.style.opacity = q > 2 || d < -1 ? 0 : d < 0 ? .3 : d ? .5 : 1; k.n.style.zIndex = 20 - q; k.n.classList.toggle("qui", !d); k.m.classList.toggle("qui", !d); });
    const k = carte[i].n; c.muovi(box.querySelector(".nxp-strada i"), [{transform: "none"}, {transform: `translateX(${avanti ? -120 : 120}px)`}], 700); c.spinta(.55);
    const im = k.querySelector("img"); if (im) c.muovi(im, [{transform: `translateX(${avanti ? 16 : -16}%) scale(1.16)`}, {transform: "scale(1.02)"}], 1000); c.muovi(k.querySelector(".nxp-foto>u"), [{transform: "translateX(-130%) skewX(-18deg)"}, {transform: "translateX(330%) skewX(-18deg)"}], 900, {ritardo: 260});
    k.querySelectorAll("[data-v]").forEach((b, z) => { const v = Number(b.dataset.v); if (!b.dataset.v || !isFinite(v)) return; setTimeout(() => c.conta(b, 0, v, 800, y => ("piu" in b.dataset && y >= 0 ? "+" : "") + eur(y)), (primo ? 340 : 140) + z * 120); });
    c.muovi(k.querySelector(".nxp-km u"), [{transform: "scaleX(0)"}, {transform: "none"}], 900, {ritardo: 420}); const h = k.querySelector("h3"); c.muovi(h, [{opacity: 0, transform: "translateX(30px)"}, {opacity: 1, transform: "none"}], 420, {ritardo: 120}); };
  /* arrivano sfrecciando dalla strada */
  carte.forEach((k, i) => { k.n.style.opacity = 0; }); posa(0, true);
  carte.forEach((k, i) => c.muovi(k.n, [{opacity: 0, transform: `translateX(${170 + i * 40}%) translateZ(-60px) rotateY(-46deg) skewX(-7deg)`}, {opacity: +k.n.style.opacity, transform: k.n.style.transform === "none" ? "translateX(-5%) skewX(3deg)" : k.n.style.transform, offset: .78}, {opacity: +k.n.style.opacity, transform: k.n.style.transform}], 900 + i * 110, {ritardo: i * 90, curva: "cubic-bezier(.16,.8,.3,1)"}));
  const vai = (d, m) => { if (m) mano = true; posa((ora + d + carte.length) % carte.length); }, [p, s] = box.querySelectorAll(".nxp-giu>button"); p.onclick = () => vai(-1, true); s.onclick = () => vai(1, true); if (carte.length < 2) box.querySelector(".nxp-giu").hidden = true;
  min.addEventListener("click", e => { const b = e.target.closest("[data-i]"); if (b) { mano = true; posa(+b.dataset.i); } });
  const apriA = id => { chiudi("auto"); if (c.dati.stock) { const x = a.find(k => k.id === id); if (typeof vaiA === "function") vaiA("stock", x ? x.modello || x.nome : ""); return; } if (typeof mostraSchermo === "function") mostraSchermo({auto_aperta: id}); };
  pista.addEventListener("click", e => { const k = e.target.closest(".nxp-carta"); if (!k) return; if (+k.dataset.i !== ora) { mano = true; posa(+k.dataset.i); } else if (carte[ora].x.id != null) apriA(carte[ora].x.id); });
  let x0 = null; pista.addEventListener("pointerdown", e => { x0 = e.clientX; }); pista.addEventListener("pointerup", e => { if (x0 != null && Math.abs(e.clientX - x0) > 44) { vai(e.clientX < x0 ? 1 : -1, true); } x0 = null; });
  const chiave = e => { if (!c.vivo()) return removeEventListener("keydown", chiave); if (e.key === "ArrowRight") vai(1, true); if (e.key === "ArrowLeft") vai(-1, true); }; addEventListener("keydown", chiave);
  tasti.innerHTML = `<button type="button" class="st-btn">Apri questa</button>`; tasti.firstChild.onclick = () => apriA(carte[ora].x.id); c.entra(tasti.firstChild, 520, {ritardo: 900});
  (async () => { await c.aspetta(3400); while (c.vivo() && !mano && carte.length > 1 && !fermo.matches) { if (ora === carte.length - 1) { posa(0); break; } posa(ora + 1); await c.aspetta(3000); } })();
  return "ferma";
});

/* targa: cade la targa, una luce la legge, la macchina si disegna tratto per tratto secondo i dati, le etichette si agganciano, poi il prezzo di mercato */
const FORME = {
  compatta: ["M38 176 C36 150 44 138 74 130 L150 118 C186 82 226 66 300 66 L372 66 C416 66 440 88 462 122 L500 130 C520 136 526 150 526 176 L526 190 C526 198 520 202 512 202 L52 202 C44 202 38 198 38 190 Z", "M170 118 C200 92 232 80 292 80 L292 118 Z", "M306 80 L366 80 C398 80 416 92 434 118 L306 118 Z"],
  berlina: ["M22 178 C22 154 32 144 66 138 L160 122 C204 86 238 72 304 72 L356 72 C408 72 440 92 476 122 L552 132 C570 136 576 150 576 178 L576 190 C576 198 570 202 562 202 L36 202 C28 202 22 198 22 190 Z", "M182 122 C216 98 244 86 298 86 L298 122 Z", "M312 86 L354 86 C396 86 422 100 450 122 L312 122 Z"],
  sw: ["M22 178 C22 154 32 144 66 138 L160 122 C204 84 238 70 304 70 L476 70 C512 70 534 92 548 126 L566 134 C574 140 576 154 576 178 L576 190 C576 198 570 202 562 202 L36 202 C28 202 22 198 22 190 Z", "M182 122 C216 96 244 84 298 84 L298 122 Z", "M312 84 L410 84 L410 122 L312 122 Z M424 84 L470 84 C498 84 514 100 524 122 L424 122 Z"],
  suv: ["M28 168 C28 138 38 126 72 120 L150 108 C184 66 214 52 284 52 L446 52 C486 52 508 76 524 112 L544 120 C556 126 560 140 560 168 L560 184 C560 194 554 198 546 198 L42 198 C34 198 28 194 28 184 Z", "M172 108 C200 80 226 68 280 68 L280 108 Z", "M294 68 L390 68 L390 108 L294 108 Z M404 68 L440 68 C470 68 486 84 500 108 L404 108 Z"],
  coupe: ["M22 180 C22 158 34 150 70 144 L176 128 C226 94 262 82 326 82 C404 82 446 104 494 130 L554 138 C572 142 576 156 576 180 L576 190 C576 198 570 202 562 202 L36 202 C28 202 22 198 22 190 Z", "M200 128 C238 104 270 95 326 95 L330 128 Z", "M344 96 C396 99 430 112 462 130 L346 128 Z"],
  furgone: ["M22 170 C22 142 30 130 58 122 L110 104 C134 58 156 42 206 42 L540 42 C562 42 572 54 572 78 L572 184 C572 194 566 198 558 198 L36 198 C28 198 22 194 22 184 Z", "M134 104 C152 72 170 60 206 60 L232 60 L232 104 Z", "M248 60 L330 60 L330 104 L248 104 Z"]};
const formaDi = d => { const t = [d.carrozzeria, d.versione, d.modello, d.nome].join(" ").toLowerCase(); return /furgon|van\b|mpv|monovol|ducato|doblo|transit|kangoo|caddy/.test(t) ? "furgone" : /suv|crossover|fuoristrada|4x4|off.?road/.test(t) ? "suv" : /station|estate|wagon|touring|avant|variant|\bsw\b|break/.test(t) ? "sw" : /coup|cabrio|roadster|spider|convertible/.test(t) ? "coupe" : /berlina|sedan|saloon|3 volumi/.test(t) ? "berlina" : "compatta"; };
SCENE.set("@targa", async c => {
  const d = c.dati, k = formaDi(d), [corpo, v1, v2] = FORME[k], xr = {compatta: [130, 430], berlina: [136, 456], sw: [136, 456], suv: [134, 446], coupe: [136, 456], furgone: [126, 456]}[k], targa = targaDi(c.domanda) || targaDi(c.out.risposta), nome = d.nome || [d.marca, d.modello].filter(Boolean).join(" ");
  const box = c.el(`<div class="nxp-visura">${targa ? `<div class="nxp-targa grande"><i>I</i><b>${esc(targa)}</b><i></i></div>` : ""}<div class="nxp-disegno"><svg viewBox="0 0 600 240" aria-hidden="true"><ellipse class="om" cx="300" cy="226" rx="272" ry="7"/><path class="co" pathLength="1" d="${corpo}"/><path class="ve" pathLength="1" d="${v1}"/><path class="ve" pathLength="1" d="${v2}"/><path class="li" pathLength="1" d="M${k === "furgone" ? 240 : 300} 128 V196 M72 156 H${k === "compatta" ? 500 : 540}"/><path class="fa" d="M34 156 l26 -7 v13 l-25 2z"/><path class="fp" d="M${k === "compatta" ? 508 : k === "suv" ? 540 : 556} 150 l12 3 v17 l-12 -2z"/><path class="ra" d="M34 156 L-150 128 V206 L34 166z"/>${xr.map(x => `<g class="ru" style="transform-origin:${x}px 198px"><circle cx="${x}" cy="198" r="34"/><circle class="ce" cx="${x}" cy="198" r="21"/>${[0, 72, 144, 216, 288].map(a => `<line x1="${x}" y1="198" x2="${x + 19 * Math.cos(a / 57.3)}" y2="${198 + 19 * Math.sin(a / 57.3)}"/>`).join("")}</g>`).join("")}</svg><i class="nxp-lama"></i><div class="nxp-etic"></div></div><h3></h3><p class="nxp-vers"></p><div class="nxp-merc"></div></div>`, c.scena);
  const t = box.querySelector(".nxp-targa"), sv = box.querySelector("svg"), lama = box.querySelector(".nxp-lama");
  sv.style.opacity = 0; if (t) { await c.muovi(t, [{opacity: 0, transform: "translateY(-240px) rotate(-14deg) scale(1.5)"}, {opacity: 1, transform: "translateY(120px) rotate(3deg) scale(1.5)", offset: .62}, {transform: "translateY(96px) rotate(-1deg) scale(1.5)", offset: .8}, {transform: "translateY(104px) scale(1.5)"}], 640, {curva: "ease-in"}); if (!c.vivo()) return;
    const l = c.el('<u></u>', t); await c.muovi(l, [{transform: "translateX(-20%)"}, {transform: "translateX(420%)"}], 620, {curva: "ease-in-out"}); l.remove(); c.spinta(.7); c.muovi(t, [{transform: "translateY(104px) scale(1.5)"}, {transform: "none"}], 560, {curva: c.MOLLA}); }
  if (!c.vivo()) return; sv.style.opacity = 1;
  const traccia = (e, ms, r) => c.muovi(e, [{strokeDasharray: "1 1", strokeDashoffset: 1, fillOpacity: 0}, {strokeDasharray: "1 1", strokeDashoffset: 0, fillOpacity: 0, offset: .8}, {strokeDasharray: "1 1", strokeDashoffset: 0, fillOpacity: 1}], ms, {ritardo: r, curva: "cubic-bezier(.5,0,.2,1)"});
  c.muovi(lama, [{opacity: 0, transform: "translateX(0)"}, {opacity: 1, offset: .08}, {opacity: 1, offset: .9}, {opacity: 0, transform: "translateX(var(--w))"}], 1500, {curva: "cubic-bezier(.5,0,.3,1)"});
  traccia(sv.querySelector(".co"), 1500, 0); sv.querySelectorAll(".ve").forEach((e, i) => traccia(e, 700, 620 + i * 170)); traccia(sv.querySelector(".li"), 700, 980);
  sv.querySelectorAll(".ru").forEach((r, i) => c.muovi(r, [{opacity: 0, transform: `translateX(${i ? 240 : -240}px) rotate(${i ? 540 : -540}deg)`}, {opacity: 1, transform: "none"}], 900, {ritardo: 800 + i * 140, curva: "cubic-bezier(.2,.9,.3,1)"}));
  c.muovi(sv.querySelector(".om"), [{opacity: 0, transform: "scaleX(.2)"}, {opacity: 1, transform: "none"}], 700, {ritardo: 1100}); await c.aspetta(1500); if (!c.vivo()) return;
  for (const f of [".fa", ".fp"]) c.muovi(sv.querySelector(f), [{opacity: 0}, {opacity: 1}, {opacity: .2}, {opacity: 1}], 420); c.muovi(sv.querySelector(".ra"), [{opacity: 0}, {opacity: .9, offset: .4}, {opacity: .35}], 900); c.spinta(.8); c.muovi(sv, [{transform: "none"}, {transform: "translateY(4px)"}, {transform: "none"}], 380, {curva: c.MOLLA});
  await c.scrivi(box.querySelector("h3"), nome, 24); if (!c.vivo()) return; box.querySelector(".nxp-vers").textContent = d.nome ? "" : d.versione || ""; c.entra(box.querySelector(".nxp-vers"), 380);
  const dati = [[d.anno, "anno"], [d.km != null ? num(d.km) + " km" : "", "percorsi"], [d.potenza_kw ? Math.round(d.potenza_kw * 1.35962) + " CV" : "", "potenza"], [d.cilindrata ? num(d.cilindrata) + " cc" : "", "motore"], [d.carburante, "alimentazione"], [d.cambio, "cambio"], [d.porte, "porte"]].filter(x => x[0]).slice(0, 5), et = box.querySelector(".nxp-etic");
  for (const [v, n] of dati) { if (!c.vivo()) return; const e = c.el(`<span><small>${n}</small><b>${esc(String(v))}</b></span>`, et); if (e.offsetTop > et.firstElementChild.offsetTop + 4) { e.remove(); break; } c.entra(e, 460, {da: "translateY(-30px) scale(.7)"}); await c.aspetta(110); }
  if (!isFinite(d.prezzo) || !d.prezzo || !c.vivo()) return; await c.aspetta(260);
  const lo = d.veloce || d.prezzo * .94, hi = d.alto || d.prezzo * 1.05, q = Math.max(.08, Math.min(.92, (d.prezzo - lo) / Math.max(1, hi - lo))), m = box.querySelector(".nxp-merc");
  m.innerHTML = `<small>${d.debole ? "Prezzo di mercato, stima debole" : "Prezzo di mercato"}</small><b class="p"></b><div class="nxp-scala" style="--q:${q}"><i></i><u></u></div><div class="nxp-estremi"><span>${eur(lo)}<small>vendi subito</small></span><span>${eur(hi)}<small>con calma</small></span></div>${d.confronti ? `<p>${num(d.confronti)} auto simili in vendita${d.giorni ? " · circa " + num(d.giorni) + " giorni per venderla" : ""}</p>` : ""}`;
  c.entra(m, 520); c.muovi(m.querySelector("i"), [{transform: "scaleX(0)"}, {transform: "none"}], 900); const W = m.querySelector(".nxp-scala").offsetWidth; c.muovi(m.querySelector("u"), [{transform: `translateX(${-q * W}px)`}, {transform: `translateX(${(1 - q) * W * .8}px)`, offset: .5}, {transform: `translateX(${-(1 - q) * W * .25}px)`, offset: .78}, {transform: "none"}], 1500, {curva: "ease-in-out"});
  await c.conta(m.querySelector(".p"), 0, d.prezzo, 1400, eur); c.spinta(1);
});
})();
