/* Aiuto comune delle pagine FINTE dei portali per la prova "aggiorna prezzo" (non va nello zip).
   - prezzo dell'annuncio in localStorage ("prezzo_<portale>"), iniziale dal parametro ?p0= della prima pagina;
   - variante della prova (?v=captcha|login|altro|errore|lento|evidenza|solo_pubblica) ricordata per la scheda;
   - campi "alla React": il valore scritto con el.value = x NON aggiorna lo stato (serve setter nativo + input);
   - conteggio dei clic sui pulsanti vietati (Pubblica, Elimina, a pagamento) in localStorage "vietati". */
"use strict";
(function () {
  const q = new URLSearchParams(location.search);
  const portale = (location.pathname.match(/^\/finto\/([a-z0-9]+)\//) || [])[1];
  if (q.get("v")) sessionStorage.setItem("variante", q.get("v"));
  if (q.get("p0") && !localStorage.getItem("prezzo_" + portale)) localStorage.setItem("prezzo_" + portale, q.get("p0"));
  const F = window.FINTO = {
    portale,
    variante: sessionStorage.getItem("variante") || "",
    prezzo: () => Number(localStorage.getItem("prezzo_" + portale) || 14000),
    salva: n => localStorage.setItem("prezzo_" + portale, String(n)),
    euro: n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, "."),
    vietato: () => localStorage.setItem("vietati", String(Number(localStorage.getItem("vietati") || 0) + 1)),
    /* stato del campo come React: aggiornato solo dagli eventi input/change con il setter nativo */
    traccia(el) {
      const proto = Object.getPrototypeOf(el), d = Object.getOwnPropertyDescriptor(proto, "value");
      let visto = d.get.call(el);
      const st = {valore: visto};
      Object.defineProperty(el, "value", {configurable: true, get() { return d.get.call(this); }, set(v) { visto = String(v); d.set.call(this, v); }});
      const cambia = () => { const v = d.get.call(el); if (v !== visto) { visto = v; st.valore = v; } };
      el.addEventListener("input", cambia);
      el.addEventListener("change", cambia);
      return st;
    },
    numero: t => Number(String(t || "").replace(/[^\d]/g, "")) || null,
    dopo: ms => new Promise(r => setTimeout(r, ms))
  };
  document.addEventListener("click", e => {
    const b = e.target.closest && e.target.closest("[data-vietato]");
    if (b) F.vietato();
  }, true);
})();
