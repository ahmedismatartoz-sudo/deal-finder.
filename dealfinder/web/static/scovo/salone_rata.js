/* Scheda pubblica dell'auto del mini-sito (/salone/<slug>/auto/<id>): simulatore di rata e contatti al salone.
   Senza questo file la pagina funziona lo stesso (moduli normali). La rata arriva SEMPRE dal server insieme
   all'esempio rappresentativo completo (gestionale_rata.esempio): qui non si calcola niente. */
"use strict";
(() => {
  const sez = document.getElementById("rata");
  if (sez) {
    const f = sez.querySelector("form.rt-sim"), out = sez.querySelector(".rt-r"), url = sez.dataset.rata;
    const contatto = sez.querySelector("form.rt-c");
    let t = null, giro = 0;
    const calcola = async scrivi => {
      const mio = ++giro;
      try {
        const r = await fetch(url + "?" + new URLSearchParams(new FormData(f)), {headers: {Accept: "application/json"}});
        if (!r.ok || mio !== giro) return;
        const d = await r.json();
        out.innerHTML = d.html;                          /* testo già protetto dal server */
        contatto.elements.anticipo.value = d.anticipo; contatto.elements.durata.value = d.durata;
        if (scrivi) f.elements.anticipo.value = d.anticipo;
      } catch (e) { /* resta l'ultima simulazione, con il suo esempio */ }
    };
    f.addEventListener("submit", e => { e.preventDefault(); calcola(true); });
    f.addEventListener("change", () => calcola(true));
    f.elements.anticipo.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => calcola(false), 450); });
  }
  document.querySelectorAll("form.rt-c[data-json]").forEach(form => form.addEventListener("submit", async e => {
    e.preventDefault();
    const err = form.querySelector(".rt-err"), btn = form.querySelector('button[type="submit"]');
    const dati = Object.fromEntries(new FormData(form).entries());
    dati.consenso = form.elements.consenso.checked;
    err.hidden = true; btn.disabled = true;
    try {
      const r = await fetch(form.action, {method: "POST", headers: {"Content-Type": "application/json", Accept: "application/json"},
                                          body: JSON.stringify(dati)});
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.error || "Invio non riuscito: riprova");
      const ok = document.createElement("div");
      ok.className = "rt-ok"; ok.setAttribute("role", "status");
      const p = document.createElement("p"); p.style.margin = "0"; p.textContent = d.messaggio; ok.appendChild(p);
      if (d.caparra_link && /^https:\/\//.test(d.caparra_link)) {
        const q = document.createElement("p"); q.style.margin = "10px 0 0";
        const a = document.createElement("a");
        a.href = d.caparra_link; a.target = "_blank"; a.rel = "noopener nofollow"; a.className = "tel";
        a.style.background = "#22252a"; a.style.color = "#f4f2ee";
        a.textContent = "Lascia una caparra (pagamento sul sito del salone)";
        const n = document.createElement("small"); n.style.display = "block"; n.style.marginTop = "6px";
        n.textContent = "Facoltativa. Il pagamento avviene con il link del salone: Skovo non incassa nulla.";
        q.append(a, n); ok.appendChild(q);
      }
      form.replaceWith(ok);
    } catch (x) { err.textContent = x.message; err.hidden = false; btn.disabled = false; }
  }));
})();
