/* Skovo Studio, modulo "proattivo" (studio_proattivo.py, 13/12): Jarvis legge tra le righe.
   1. «Non mi serve» sull'avviso «Ho visto che cerchi spesso <auto>: l'ho salvata»: toglie la ricerca che Jarvis aveva
      salvato da solo (per 30 giorni non la ripropone).
   2. Fatiche: se una finestra (appuntamento, scheda, ricambi…) si apre e si chiude senza salvare due volte in dieci
      minuti, o si comincia a scrivere in una sezione e la si lascia due volte senza mandare, la pagina lo dice al server
      con il SOLO argomento (mai quello che è stato scritto). Il giorno dopo Jarvis spiega come si fa. */
"use strict";
(function () {
  const ST = () => window.Studio;
  const DIECI_MIN = 10 * 60 * 1000;
  /* finestre aperte dai tasti della pagina e sezioni con un modulo da riempire -> argomento */
  const AZ = {"nuovo-app": "appuntamento", accetta: "scheda", "nuovo-lavoro": "scheda", carica: "ordine", "ordine-scorta": "ordine", "ordine-schede": "ordine"};
  const TAB = {notifiche: "promemoria", agenda: "appuntamento", portali: "pubblicazione", social: "social", posta: "posta", crm: "cliente"};
  const F = {finestra: null, modulo: null, lasciate: {}, dette: {}};

  document.addEventListener("click", async e => {
    const t = e.target.closest && e.target.closest("[data-pro-via]");
    if (!t || !ST()) return;
    t.disabled = true;
    try {
      const r = (await ST().api("/api/studio/proattivo/non_mi_serve", {body: {id: Number(t.dataset.proVia)}})) || {};
      ST().toast(r.frase || "Tolta");
      const S = ST().S, id = String(t.dataset.proAvviso || "");
      if (Array.isArray(S.avvisi)) S.avvisi = S.avvisi.filter(a => String(a.id) !== id);
      t.remove();
      if (S.tab === "oggi") ST().rendiTab();
    } catch (err) { t.disabled = false; ST().toast(err.message); }
  });

  function lasciata(arg) {
    if (!arg || !ST() || ST().S.fuori) return;
    const ora = Date.now();
    const v = F.lasciate[arg] = (F.lasciate[arg] || []).filter(t => ora - t < DIECI_MIN);
    v.push(ora);
    if (v.length < 2 || ora - (F.dette[arg] || 0) < DIECI_MIN) return;
    F.dette[arg] = ora; F.lasciate[arg] = [];
    ST().api("/api/studio/proattivo/segnale", {body: {argomento: arg}}).catch(() => {});
  }
  function conFinestra() {
    const d = document.getElementById("st-dlg");
    if (!d || d.dataset.pro) return;
    d.dataset.pro = "1";
    d.addEventListener("close", () => { const f = F.finestra; F.finestra = null; if (f && !f.fatto) lasciata(f.arg); });
  }
  document.addEventListener("click", e => {
    const t = e.target.closest && e.target.closest("[data-az]");
    if (!t) return;
    conFinestra();
    F.finestra = AZ[t.dataset.az] ? {arg: AZ[t.dataset.az], fatto: false} : null;
  }, true);
  document.addEventListener("submit", e => {
    const f = e.target;
    if (!f || !f.closest) return;
    if (f.closest("#st-dlg") && F.finestra) F.finestra.fatto = true;
    if (f.closest("#st-pannello")) F.modulo = null;
  }, true);
  /* ha cominciato a scrivere in un modulo della sezione e poi ha cambiato sezione senza mandarlo */
  document.addEventListener("input", e => {
    const f = e.target && e.target.form;
    if (!f || !f.closest || !f.closest("#st-pannello") || !ST()) return;
    const tab = ST().S.tab;
    if (TAB[tab] && String(e.target.value || "").trim()) F.modulo = {arg: TAB[tab], tab};
  }, true);
  function osserva() {
    const p = document.getElementById("st-pannello");
    if (!p || typeof MutationObserver !== "function") return;
    new MutationObserver(() => { const m = F.modulo; if (m && p.dataset.tab !== m.tab) { F.modulo = null; lasciata(m.arg); } })
      .observe(p, {attributes: true, attributeFilter: ["data-tab"]});
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", osserva); else osserva();
  window.StudioProattivo = {stato: F, lasciata};
})();
