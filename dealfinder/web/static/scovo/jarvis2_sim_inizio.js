/* Simulatore di Jarvis: la partenza. Un tasto solo («Inizia»), poi la schermata Oggi vera (dati finti, in un riquadro); quando lui parla la faccia
   va al suo posto nella schermata di Jarvis e il resto se ne va. */
(() => {
"use strict";
const Simu = window.Simu, M = Simu.motore, SOLO = window.J2SIM.solo, corpo = document.body, sfera = document.getElementById("j2-sfera"), CALMO = matchMedia("(prefers-reduced-motion: reduce)");
const nodo = (t, classe, testo) => { const e = document.createElement(t); if (classe) e.className = classe; if (testo) e.textContent = testo; return e; };
let quadro = null, aperto = false, t1 = 0;
const vuole = () => !SOLO && M.c && M.c.partenza === "oggi" && M.c.formato === "schermo";
/* il riquadro si carica prima, invisibile ma a misura piena: così la faccia è già viva quando serve */
function carica() {
  if (quadro || !vuole()) return; quadro = nodo("iframe", "sim-oggi"); quadro.title = "Oggi"; quadro.tabIndex = -1; quadro.setAttribute("inert", ""); quadro.src = "/studio/jarvis/simulatore/oggi"; corpo.append(quadro);
  quadro.addEventListener("load", () => { const d = quadro.contentDocument; if (!d) return; const s = d.createElement("style"); s.textContent = "html{overflow:hidden!important;scrollbar-width:none}body{--sim:cubic-bezier(.4,0,.2,1)}.sim-parte *{animation-play-state:running}.sim-parte :is(.nx-metrica,.nxj-mosse,.nxj-saluto,.nxj-frase,.nxj-campo,.nxj-dopo,.nxj-fili){transition:opacity .3s var(--sim),transform .5s var(--sim)!important;opacity:0!important}.sim-parte .nx-metrica.sim-sx{transform:translateX(-70px) scale(.94)!important}.sim-parte .nx-metrica.sim-dx{transform:translateX(70px) scale(.94)!important}"; d.head.append(s); });
}
const pronto = () => { try { const v = quadro.contentDocument.querySelector("#nxj-eroe:not([hidden]) .nxj-volto"); return v && v.getBoundingClientRect().width > 40 ? v : null; } catch (e) { return null; } };
function mostra() {      /* si parte (o si riparte) dalla schermata Oggi */
  if (!vuole()) return; carica(); clearTimeout(t1); aperto = true; try { quadro.contentDocument.documentElement.classList.remove("sim-parte"); quadro.contentWindow.scrollTo(0, 0); } catch (e) {} quadro.style.transition = "none"; quadro.style.transform = "none"; quadro.style.opacity = "1"; quadro.classList.add("su");
}
/* la faccia grande di Oggi diventa quella di Jarvis: stessa posizione e stessa grandezza, poi una sfuma nell'altra */
function passa() {
  if (!aperto) return; aperto = false; const v = pronto(); if (!v || CALMO.matches) { quadro.style.opacity = "0"; quadro.classList.remove("su"); return; }
  const d = quadro.contentDocument, tela = v.querySelector("canvas") || v, a = tela.getBoundingClientRect(), b = (sfera.querySelector("canvas") || sfera).getBoundingClientRect(), k = b.width / a.width, ax = a.left + a.width / 2, ay = a.top + a.height / 2;
  for (const m of d.querySelectorAll("#nxj-eroe .nx-metrica")) { const r = m.getBoundingClientRect(); m.classList.add(r.left + r.width / 2 < ax ? "sim-sx" : "sim-dx"); } d.documentElement.classList.add("sim-parte");
  quadro.style.transformOrigin = ax + "px " + ay + "px"; void quadro.offsetWidth; quadro.style.transition = "transform .62s cubic-bezier(.4,0,.2,1), opacity .34s ease .26s"; quadro.style.transform = `translate(${b.left + b.width / 2 - ax}px, ${b.top + b.height / 2 - ay}px) scale(${k})`; quadro.style.opacity = "0"; t1 = setTimeout(() => quadro.classList.remove("su"), 700);
}
function via() { aperto = false; clearTimeout(t1); if (quadro) { quadro.style.opacity = "0"; quadro.classList.remove("su"); } }
const livello = x => { if (aperto) try { quadro.contentWindow.ST3 = {liv: x}; } catch (e) {} };

/* ---------- la porta: un tasto solo ---------- */
const porta = nodo("section", "sim-porta"), titolo = nodo("h1"), dire = nodo("p", "sim-p-dire"), tasto = nodo("button", "simr-t nero sim-p-via", "Inizia"), stato = nodo("p", "sim-p-stato"), altro = nodo("button", "simr-via", "Cambia il copione"); porta.hidden = true; tasto.type = altro.type = "button"; stato.setAttribute("role", "status");
porta.append(titolo, dire, tasto, stato, altro); corpo.append(porta);
let giro = 0; const aiuto = "Se non parte da solo, premi la barra spaziatrice. Per uscire premi Esc.";
async function benvenuto() {
  if (!M.c || !M.c.battute.length || M.viva) return; const g = ++giro, c = M.c; carica(); titolo.textContent = c.nome; const f = (c.battute[0].frasi || []).find(x => x.trim()); dire.textContent = f && c.modo !== "mano" ? "Premi Inizia e poi di': «" + f + "»" : "Premi Inizia per partire"; porta.hidden = false; tasto.disabled = false; tasto.textContent = "Inizia"; stato.textContent = aiuto;
  if (SOLO || c.voce !== "jarvis" || !M.voceVera) { if (!SOLO && c.voce === "jarvis") stato.textContent = "Sul server la voce di Jarvis è spenta: parla la voce del computer. " + aiuto; return; }
  let v = []; try { v = await M.mancano(c); } catch (e) {} if (g !== giro || !v.length) return; tasto.disabled = true; tasto.textContent = "Preparo la voce…"; stato.textContent = `Preparo la voce di Jarvis: 0 di ${v.length}. Succede una volta sola.`;
  try { await M.preparaVoci(v, n => { if (g === giro) stato.textContent = `Preparo la voce di Jarvis: ${n} di ${v.length}. Succede una volta sola.`; }); if (g === giro) stato.textContent = aiuto; }
  catch (e) { if (g === giro) stato.textContent = (e && e.message || "La voce non ha risposto.") + " Intanto puoi iniziare con la voce del computer."; } if (g === giro) { tasto.disabled = false; tasto.textContent = "Inizia"; }
}
tasto.addEventListener("click", () => { giro++; porta.hidden = true; M.comincia({piena: true}); });
altro.addEventListener("click", () => { giro++; porta.hidden = true; });
Simu.inizio = {carica, mostra, passa, via, livello, benvenuto, finita: () => { if (porta.dataset.usata === "si") benvenuto(); }, aperto: () => aperto};
tasto.addEventListener("click", () => { porta.dataset.usata = "si"; }, true); altro.addEventListener("click", () => { porta.dataset.usata = "no"; }, true);
})();
