/* Togliere un annuncio del commerciante (cliente, 28/11 20:34), nella scheda aperta dal service worker sul link
   dell'annuncio: comando di eliminazione/disattivazione del portale, motivo "venduto" se lo chiede, conferma, poi
   verifica che risulti chiuso. È l'UNICO punto in cui l'estensione preme dei pulsanti, e solo con le parole di
   SKOVO.portali[portale].togli: mai un bottone con "Pubblica", "Inserisci", "Paga" e simili. */
"use strict";
(async function () {
  if (window.__skovoTogli) return;
  window.__skovoTogli = true;
  const M = window.SkovoMotore;
  const MAI = /\b(pubblica\w*|inserisci|metti online|paga\w*|acquista|promuovi|rinnova|publish|veröffentlichen|bezahlen)\b/i;
  const chiedi = msg => new Promise(ok => { try { chrome.runtime.sendMessage(msg, r => ok(chrome.runtime.lastError ? null : r)); } catch (e) { ok(null); } });

  const lav = await chiedi({tipo: "lavoro"});
  if (!lav || !lav.ok || lav.tipo !== "togli") return;
  const T = SKOVO.portali[lav.portale] && SKOVO.portali[lav.portale].togli;
  if (!T) return chiedi({tipo: "togli_esito", ok: false, motivo: "portale senza istruzioni per togliere"});

  const testo = el => M.norm([el.innerText || el.textContent, el.value, el.getAttribute("aria-label"), el.title].filter(Boolean).join(" "));
  const chiuso = () => T.chiuso.some(re => re.test((document.body && document.body.innerText || "").slice(0, 30000)));
  /* il pulsante visibile il cui testo corrisponde meglio a una delle parole (in un riquadro di dialogo, se c'è) */
  function bottone(parole) {
    const dialogo = [...document.querySelectorAll("[role=dialog], [role=alertdialog], dialog[open], [aria-modal=true]")].filter(M.visibile).pop();
    const dove = dialogo || document;
    const tutti = [...dove.querySelectorAll("button, a, [role=button], [role=menuitem], input[type=button], input[type=submit], label")]
      .filter(el => M.visibile(el) && !MAI.test(testo(el)));
    for (const modo of [0, 1]) {
      for (const p of parole) {
        const n = M.norm(p);
        const b = tutti.find(el => modo === 0 ? testo(el) === n : testo(el).startsWith(n));
        if (b) return b;
      }
    }
    return null;
  }
  function premi(el) {
    if (!el || MAI.test(testo(el))) return false;
    const o = {bubbles: true, cancelable: true, view: window};
    el.dispatchEvent(new PointerEvent("pointerdown", o)); el.dispatchEvent(new MouseEvent("mousedown", o));
    el.dispatchEvent(new PointerEvent("pointerup", o)); el.dispatchEvent(new MouseEvent("mouseup", o));
    el.click();
    return true;
  }

  try {
    if (await M.attendi(chiuso, 2500)) return chiedi({tipo: "togli_esito", ok: true, motivo: "già chiuso"});
    const comando = await M.attendi(() => bottone(T.comandi), 12000);
    if (!comando) return chiedi({tipo: "togli_esito", ok: false, motivo: "comando Elimina non trovato (sei entrato nel portale?)"});
    premi(comando);
    // fino a 3 passi: motivo "venduto" (se chiesto) e conferma
    for (let passo = 0; passo < 3; passo++) {
      const cosa = await M.attendi(() => chiuso() ? "chiuso" : (bottone(T.motivi) ? "motivo" : (bottone(T.conferme) ? "conferma" : null)), 8000);
      if (!cosa || cosa === "chiuso") break;
      if (cosa === "motivo") {
        const m = bottone(T.motivi);
        premi(m.tagName === "LABEL" && m.control ? m.control : m);
        await M.pausa(300);
        const c = await M.attendi(() => bottone(T.conferme), 4000);
        if (c) premi(c);
      } else {
        premi(bottone(T.conferme));
      }
      await M.pausa(600);
    }
    const ok = !!(await M.attendi(chiuso, 10000));
    return chiedi({tipo: "togli_esito", ok, motivo: ok ? "" : "dopo la conferma l'annuncio non risulta chiuso"});
  } catch (e) {
    return chiedi({tipo: "togli_esito", ok: false, motivo: "errore nella pagina"});
  }
})();
