/* 01/01: appena il titolare entra (o torna dopo mezz'ora) Jarvis racconta cosa è successo (studio_ritorno.py). Il testo compare subito al posto della frase di Oggi;
   la voce parte subito se il browser lo permette, se no al primo tocco. «Sì» manda a Jarvis la sua proposta. */
(() => {
  const St = window.Studio;
  if (!St) return;
  const R = window.StudioRitorno = {testo: "", si: ""};
  let via = Date.now(), chiede = false;
  const ridisegna = () => document.dispatchEvent(new Event("studio-azioni-chiuse"));
  const togli = () => { if (R.testo) { R.testo = R.si = ""; ridisegna(); } };
  const SCRIVE = "input, textarea, select, dialog, #st-scrivi, .nxj-campo, .nxj-mosse";
  function dilla(t) {
    if (St.S.silenzio || (typeof Voce !== "undefined" && Voce.live)) return;           /* di notte zitto; con la voce dal vivo si legge */
    const parla = () => { try { St.parla(t, {intero: true}); } catch (e) { /* senza voce resta il testo */ } };
    if (!navigator.userActivation || navigator.userActivation.hasBeenActive) return parla();
    const primo = e => {
      for (const k of ["click", "keydown"]) document.removeEventListener(k, primo, true);
      if (!(e.target && e.target.closest && e.target.closest(SCRIVE))) setTimeout(parla, 60);
    };
    for (const k of ["click", "keydown"]) document.addEventListener(k, primo, true);
  }
  async function entra() {
    if (chiede || St.S.fuori || document.visibilityState !== "visible") return;
    chiede = true;
    try {
      const d = (await St.api("/api/studio/ritorno", {body: {}})) || {};
      if (d.racconto) {
        R.testo = d.racconto; R.si = d.si || "";
        if (d.si && typeof G !== "undefined") G.proposta = {frase: d.racconto, si: d.si};        /* vale anche il «sì» detto a voce */
        St.bolla(d.racconto, "lui"); ridisegna();
        if (St.S.tab !== "oggi") St.toast(d.racconto);
      }
      if (d.racconto || d.saluto) dilla(d.racconto || d.saluto);
    } catch (e) { /* senza rete Oggi resta com'è */ } finally { chiede = false; }
  }
  document.addEventListener("visibilitychange", () => { if (document.hidden) via = Date.now(); else if (Date.now() - via > 30 * 60000) entra(); });
  document.addEventListener("submit", togli, true);
  document.addEventListener("click", e => { if (e.target.closest && e.target.closest("[data-sugg]")) setTimeout(togli, 300); });
  setTimeout(entra, 400);
})();
