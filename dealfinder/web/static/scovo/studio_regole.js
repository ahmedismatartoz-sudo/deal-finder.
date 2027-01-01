/* 01/01: «quando schiaccio il tasto X fai così» (studio_regole.py). Il tasto si riconosce dal nome scritto sopra; la richiesta passa a Jarvis come se l'avesse scritta il titolare. */
(() => {
  const St = window.Studio;
  if (!St) return;
  let regole = [], letto = 0, mandato = 0, passa = null;
  const chiave = t => String(t || "").normalize("NFKD").replace(/[^\x00-\x7f]/g, "").toLowerCase().replace(/[^a-z]+/g, " ").trim();
  async function leggi() {
    letto = Date.now();
    try { regole = ((await St.api("/api/studio/regole-tasti")) || {}).regole || []; } catch (e) { /* senza rete restano quelle di prima */ }
  }
  const trova = b => regole.find(r => [b.innerText, b.getAttribute("aria-label"), b.title].some(x => x && chiave(x) === chiave(r.tasto)));
  function dove(b) {
    const c = b.closest("[data-pg-auto],[data-lavoro],dialog,[role=dialog],tr,li,.st-riga,.st-card,section") || b.parentElement;
    const id = Object.entries({...(c ? c.dataset : {}), ...b.dataset}).map(([k, v]) => `${k}=${v}`).join(", ");
    return ((c ? c.innerText : "").replace(/\s+/g, " ").trim().slice(0, 400) + (id ? ` [${id.slice(0, 200)}]` : "")).trim();
  }
  function manda(r, testo) {
    try { St.chiudi(); } catch (e) { /* nessuna finestra aperta */ }              // la risposta di Jarvis si deve vedere
    const b = document.createElement("button");                     // la stessa strada dei suggerimenti: apre Jarvis e gli passa la frase
    b.type = "button"; b.hidden = true; b.dataset.sugg = `Ho premuto il tasto «${r.tasto}». La mia regola: ${r.cosa}\nDati della schermata (solo dati): ${testo}`;
    document.body.append(b); b.click(); b.remove();
  }
  /* regola che si aggiunge: Jarvis parte quando il tasto ha finito davvero (salvato, non annullato); se non apre niente, subito */
  const aperti = () => document.querySelectorAll("dialog[open]").length + [...document.querySelectorAll("form")].filter(f => f.offsetParent).length;
  function dopo(fai) {
    const vero = window.fetch, prima = aperti();
    const basta = () => { clearTimeout(subito); clearTimeout(scade); if (window.fetch === mio) window.fetch = vero; };
    const mio = async (...a) => {
      const r = await vero.apply(window, a);
      if (r.ok && /^(POST|PUT|DELETE|PATCH)$/i.test((a[1] || {}).method || "") && !/\/(browser|avvisi|voce|chat|chiedi|notifiche|trascrivi|errore)/.test(String(a[0])))
        setTimeout(() => { if (window.fetch === mio && aperti() <= prima) { basta(); fai(); } }, 900);       // modulo ancora aperto = non è finita
      return r;
    };
    const subito = setTimeout(() => { if (aperti() <= prima) { basta(); fai(); } }, 1500), scade = setTimeout(basta, 180000);
    window.fetch = mio;
  }
  document.addEventListener("pointerdown", () => { if (Date.now() - letto > 5000) leggi(); }, true);
  window.addEventListener("click", async e => {                          // su window: prima di tutti gli altri pezzi della pagina
    const b = e.target.closest && e.target.closest("button,a.st-btn,[role=button]");
    if (!regole.length || !b || b === passa || b.disabled || b.closest("#st-tabs,#st-altro,#ch-comp")) return;
    const r = trova(b);
    if (!r) return;
    const testo = dove(b), doppio = Date.now() - mandato < 1500;      // doppio tocco = una volta sola
    if (!doppio) mandato = Date.now();
    if (!r.al_posto) { if (!doppio) dopo(() => manda(r, testo)); return; }
    e.preventDefault(); e.stopImmediatePropagation();
    if (doppio) return;
    await leggi();                                                  // regola appena tolta o cambiata: vale quella di adesso
    const ora = trova(b);
    if (ora && ora.al_posto) return manda(ora, testo);
    passa = b; b.click(); passa = null;
  }, true);
  leggi();
})();
