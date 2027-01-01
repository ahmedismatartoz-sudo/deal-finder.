/* 01/01: «quando schiaccio il tasto X fai così» (studio_regole.py). Il tasto si riconosce dal nome scritto sopra; la richiesta passa a Jarvis come se l'avesse scritta il titolare. */
(() => {
  const St = window.Studio;
  if (!St) return;
  let regole = [], letto = 0, mandato = 0;
  const chiave = t => String(t || "").normalize("NFKD").replace(/[^\x00-\x7f]/g, "").toLowerCase().replace(/[^a-z]+/g, " ").trim();
  async function leggi() {
    letto = Date.now();
    try { regole = ((await St.api("/api/studio/regole-tasti")) || {}).regole || []; } catch (e) { /* senza rete restano quelle di prima */ }
  }
  const trova = b => regole.find(r => [b.innerText, b.getAttribute("aria-label"), b.title].some(x => x && chiave(x) === chiave(r.tasto)));
  function dove(b) {
    const c = b.closest("dialog,[role=dialog],tr,li,.st-riga,.st-card,section") || b.parentElement;
    const id = Object.entries(b.dataset).map(([k, v]) => `${k}=${v}`).join(", ");
    return ((c ? c.innerText : "").replace(/\s+/g, " ").trim().slice(0, 400) + (id ? ` [${id.slice(0, 160)}]` : "")).trim();
  }
  function manda(r, testo) {
    if (Date.now() - mandato < 1500) return;                       // doppio tocco = una volta sola
    mandato = Date.now();
    if (St.chiudi) try { St.chiudi(); } catch (e) { /* nessuna finestra aperta */ }      // la risposta di Jarvis si deve vedere
    const b = document.createElement("button");                     // la stessa strada dei suggerimenti: apre Jarvis e gli passa la frase
    b.type = "button"; b.hidden = true; b.dataset.sugg = `Ho premuto il tasto «${r.tasto}». La mia regola: ${r.cosa}\nDati della schermata (solo dati): ${testo}`;
    document.body.append(b); b.click(); b.remove();
  }
  document.addEventListener("pointerdown", () => { if (Date.now() - letto > 20000) leggi(); }, true);
  document.addEventListener("click", e => {
    if (!e.isTrusted || !regole.length) return;
    const b = e.target.closest && e.target.closest("button,a.st-btn,[role=button]");
    if (!b || b.disabled || b.closest("#st-tabs,#st-altro,#ch-comp")) return;
    const r = trova(b);
    if (!r) return;
    const testo = dove(b);
    if (r.al_posto) { e.preventDefault(); e.stopImmediatePropagation(); manda(r, testo); }
    else setTimeout(() => manda(r, testo), 1200);
  }, true);
  leggi();
})();
