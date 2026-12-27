/* Simulatore di Jarvis: la partenza. Si apre il gestionale normale (la pagina vera, dati finti, in un riquadro) e si usa; quando lui preme la faccia
   Jarvis ascolta, e alla sua frase la faccia va al posto di quella della schermata di Jarvis e il resto se ne va. La regia sta in ?regia=1. */
(() => {
"use strict";
const Simu = window.Simu, M = Simu.motore, SOLO = window.J2SIM.solo, corpo = document.body, sfera = document.getElementById("j2-sfera"), CALMO = matchMedia("(prefers-reduced-motion: reduce)");
const nodo = (t, classe, testo) => { const e = document.createElement(t); if (classe) e.className = classe; if (testo) e.textContent = testo; return e; };
let quadro = null, aperto = false, t1 = 0, tSegna = 0, prima = null;
const vuole = () => !SOLO && M.c && M.c.partenza === "oggi" && M.c.formato === "schermo";
/* il riquadro si carica prima, invisibile ma a misura piena: così la faccia è già viva quando serve */
function carica() {
  if (quadro || !vuole()) return; quadro = nodo("iframe", "sim-oggi"); quadro.title = "Oggi"; quadro.src = "/studio/jarvis/simulatore/oggi"; corpo.append(quadro);
  quadro.addEventListener("load", () => { const d = quadro.contentDocument; if (!d) return; const s = d.createElement("style"); s.textContent = "html{overflow:hidden!important;scrollbar-width:none}body{--sim:cubic-bezier(.4,0,.2,1)}.sim-parte *{animation-play-state:running}.sim-parte :is(.nx-metrica,.nxj-mosse,.nxj-saluto,.nxj-frase,.nxj-campo,.nxj-dopo,.nxj-fili){transition:opacity .3s var(--sim),transform .5s var(--sim)!important;opacity:0!important}.sim-parte .nx-metrica.sim-sx{transform:translateX(-70px) scale(.94)!important}.sim-parte .nx-metrica.sim-dx{transform:translateX(70px) scale(.94)!important}"; d.head.append(s); });
}
const pronto = () => { try { const v = quadro.contentDocument.querySelector("#nxj-eroe:not([hidden]) .nxj-volto"); return v && v.getBoundingClientRect().width > 40 ? v : null; } catch (e) { return null; } };
function mostra() {      /* si parte (o si riparte) dalla schermata Oggi */
  if (!vuole()) return; carica(); clearTimeout(t1); segna(false); aperto = true; try { quadro.contentDocument.documentElement.classList.remove("sim-parte"); quadro.contentWindow.scrollTo(0, 0); } catch (e) {} quadro.style.transition = "none"; quadro.style.transform = "none"; quadro.style.opacity = "1"; quadro.classList.add("su");
}
/* la faccia grande di Oggi diventa quella di Jarvis: stessa posizione e stessa grandezza, poi una sfuma nell'altra */
function passa() {
  if (!aperto) return; aperto = false; clearInterval(tSegna); window.focus(); const v = pronto(); if (!v || CALMO.matches) { quadro.style.opacity = "0"; quadro.classList.remove("su"); return; }
  const d = quadro.contentDocument, tela = v.querySelector("canvas") || v, a = tela.getBoundingClientRect(), b = (sfera.querySelector("canvas") || sfera).getBoundingClientRect(), k = b.width / a.width, ax = a.left + a.width / 2, ay = a.top + a.height / 2;
  for (const m of d.querySelectorAll("#nxj-eroe .nx-metrica")) { const r = m.getBoundingClientRect(); m.classList.add(r.left + r.width / 2 < ax ? "sim-sx" : "sim-dx"); } d.documentElement.classList.add("sim-parte");
  quadro.style.transformOrigin = ax + "px " + ay + "px"; void quadro.offsetWidth; quadro.style.transition = "transform .62s cubic-bezier(.4,0,.2,1), opacity .34s ease .26s"; quadro.style.transform = `translate(${b.left + b.width / 2 - ax}px, ${b.top + b.height / 2 - ay}px) scale(${k})`; quadro.style.opacity = "0"; t1 = setTimeout(() => quadro.classList.remove("su"), 700);
}
function via() { aperto = false; clearTimeout(t1); segna(false); if (quadro) { quadro.style.opacity = "0"; quadro.classList.remove("su"); } }
const livello = x => { if (aperto) try { quadro.contentWindow.ST3 = {liv: x}; } catch (e) {} };

/* mentre ascolta, la pagina Oggi fa quello che fa la vera: «Ti ascolto…» al posto della frase, e la faccia che si muove con la voce */

function segna(su, testo = "Ti ascolto…") {
  clearInterval(tSegna); tSegna = 0; let d = null; try { d = quadro.contentDocument; } catch (e) {} const h = d && d.querySelector("#nxj-eroe .nxj-frase"); if (!h) return;
  if (!su) { if (prima != null) { h.textContent = prima; prima = null; delete d.body.dataset.nxj; } return; }
  if (prima == null) prima = h.textContent; const f = () => { if (d.body.dataset.nxj !== "ascolto") d.body.dataset.nxj = "ascolto"; if (h.textContent !== testo) h.textContent = testo; }; f(); tSegna = setInterval(f, 150);
}
const regia = /[?&]regia\b/.test(location.search);
async function tocca() {
  if (!aperto) return; if (M.viva) return M.smetti(); M.audio(); M.intero();      /* il suono e lo schermo intero si sbloccano solo qui, dentro il tocco */
  if (!pronta) { segna(true, "Un attimo…"); await (prepara || apparecchia()); if (!aperto) return; if (!pronta) { segna(true, guaio || "La voce non è pronta, riprova"); setTimeout(() => { if (!M.viva) segna(false); }, 5000); return; } }
  await M.comincia({piena: true, schermo: false}); if (aperto && M.viva) segna(true);
}
/* i tasti premuti dentro il riquadro: contano solo mentre si gira */
function tasto(k) { if (!M.viva || !/^(?: |Enter|Escape|Arrow(?:Left|Right|Up|Down)|Page(?:Up|Down)|[0-9])$/.test(k)) return false; dispatchEvent(new KeyboardEvent("keydown", {key: k})); return true; }
/* il gestionale normale a tutta finestra: qui si torna sempre, anche dopo Esc */
function casa() { if (!vuole() || regia) return false; corpo.classList.add("sim-ripresa"); Simu.scena.misura(); mostra(); return true; }
/* la voce vera si prepara appena si apre; finché non c'è non si parte: mai la voce del computer al posto della sua */
let pronta = false, prepara = null, guaio = "";
function apparecchia() {
  return prepara = (async () => { const c = M.c; if (c.voce !== "jarvis" || !M.voceVera) { pronta = true; return; }
    try { const v = await M.mancano(c); if (v.length) await M.preparaVoci(v); for (const b of c.battute) if ((b.dice || b.audio) && !await M.suoniDi(b)) throw new Error("La voce non si è caricata, riprova"); pronta = true; } catch (e) { guaio = String(e && e.message || "").slice(0, 90); } prepara = null; })();
}
function apre() { if (casa()) apparecchia(); }
Simu.inizio = {carica, mostra, passa, via, livello, tocca, tasto, benvenuto: apre, finita: casa, aperto: () => aperto};
})();
