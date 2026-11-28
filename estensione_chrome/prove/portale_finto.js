/* Modulo di inserimento FINTO per le prove dell'estensione (non va nello zip). Imita i moduli veri nelle cose che
   contano per il compilatore:
   - stato "alla React": ogni campo ha un value tracker sull'istanza (come React); se qualcuno scrive el.value = x
     direttamente, l'evento input NON aggiorna lo stato (stesso tranello di React). Lo stato si legge in window.__stato;
   - tendine che si riempiono dopo (Modello dopo Marca, con ritardo), caselle con ricerca (combobox + listbox),
     gruppi di radio, campo senza etichetta (per la modalità Impara), caricamento foto con <input type=file>;
   - pulsante "Pubblica": conta ogni clic (anche finto) in window.__clic_pubblica; se il clic passa, invia l'annuncio
     al server finto e va alla pagina di conferma.
   La configurazione dei campi arriva da window.__MODULO (scritto dal server di prova). */
"use strict";
(function () {
  const M = window.__MODULO;
  const stato = window.__stato = {};
  window.__clic_pubblica = 0;
  const $f = document.getElementById("modulo");
  const MODELLI = {Volkswagen: ["Golf", "Polo", "Passat", "T-Roc"], Fiat: ["Panda", "500", "Tipo"], BMW: ["Serie 1", "Serie 3", "X1"]};

  /* value tracker come React (inputValueTracking): sull'istanza, non sul prototipo */
  function traccia(el, chiave) {
    const proto = Object.getPrototypeOf(el), d = Object.getOwnPropertyDescriptor(proto, "value");
    let visto = d.get.call(el);
    Object.defineProperty(el, "value", {configurable: true, get() { return d.get.call(this); }, set(v) { visto = String(v); d.set.call(this, v); }});
    const cambia = () => { const v = d.get.call(el); if (v !== visto) { visto = v; stato[chiave] = v; ridisegna(); } };
    el.addEventListener("input", cambia);
    el.addEventListener("change", cambia);
  }
  function opzioni(c) {
    const slug = x => String(x || "").toLowerCase().replace(/\W+/g, "-");
    if (c.opzioni === "modelli") return MODELLI[Object.keys(MODELLI).find(k => slug(k) === slug(stato.marca))] || [];
    if (c.opzioni === "anni") return Array.from({length: 20}, (_, i) => String(2026 - i));
    return c.opzioni || [];
  }
  function etichetta(c, id) {
    if (c.senza_etichetta) return "";
    if (c.come === "aria") return "";
    if (c.come === "vicino") return `<span class="lab" id="lab-${id}">${c.etichetta}</span>`;
    return `<label for="${id}">${c.etichetta}</label>`;
  }
  function attributi(c, id) {
    if (c.senza_etichetta) return `placeholder="${c.placeholder || ""}"`;
    if (c.come === "aria") return `aria-label="${c.etichetta}"`;
    if (c.come === "placeholder") return `placeholder="${c.etichetta}"`;
    if (c.come === "vicino") return `aria-labelledby="lab-${id}"`;
    return "";
  }
  function campo(c) {
    const id = "c-" + c.chiave;
    const pronto = !c.dopo || stato[c.dopo];
    let html;
    if (c.tipo === "select") {
      const op = pronto ? opzioni(c) : [];
      html = `<select id="${id}" ${attributi(c, id)} ${pronto ? "" : "disabled"}><option value="">Seleziona</option>${op.map(o => `<option value="${o.toLowerCase().replace(/\W+/g, "-")}" ${stato[c.chiave] === o.toLowerCase().replace(/\W+/g, "-") ? "selected" : ""}>${o}</option>`).join("")}</select>`;
    } else if (c.tipo === "combo") {
      html = `<div class="combo"><input id="${id}" role="combobox" aria-expanded="false" aria-autocomplete="list" ${attributi(c, id)} value="${stato[c.chiave + "_testo"] || ""}" ${pronto ? "" : "disabled"}><ul role="listbox" hidden></ul></div>`;
    } else if (c.tipo === "radio") {
      html = `<div role="radiogroup">${c.opzioni.map(o => `<label class="r"><input type="radio" name="${id}" value="${o}" ${stato[c.chiave] === o ? "checked" : ""}> ${o}</label>`).join("")}</div>`;
    } else if (c.tipo === "textarea") {
      html = `<textarea id="${id}" ${attributi(c, id)}></textarea>`;
    } else if (c.tipo === "file") {
      html = `<label class="drop">${c.etichetta}<input id="${id}" type="file" accept="image/*" multiple hidden></label><p class="n" id="n-foto">${(stato.foto || []).length} foto caricate</p>`;
    } else {
      html = `<input id="${id}" type="${c.numero ? "text" : "text"}" ${c.numero ? 'inputmode="numeric"' : ""} ${attributi(c, id)}>`;
    }
    return `<div class="riga" data-campo="${c.chiave}">${c.tipo === "file" ? "" : etichetta(c, id)}${html}</div>`;
  }
  let disegnato = false;
  function ridisegna() {
    // i campi "dopo" (es. Modello) si riattivano con un ritardo, come quando il portale chiede le opzioni al server
    for (const c of M.campi.filter(c => c.dopo)) {
      const box = $f.querySelector(`[data-campo="${c.chiave}"]`);
      const sel = box && box.querySelector("select, input");
      const dovrebbe = !!stato[c.dopo];
      if (sel && sel.disabled === dovrebbe && !box.dataset.attesa) {
        box.dataset.attesa = "1";
        setTimeout(() => { box.outerHTML = campo(c); delete box.dataset.attesa; agganci(); }, 600);
      }
    }
    const n = document.getElementById("n-foto");
    if (n) n.textContent = `${(stato.foto || []).length} foto caricate`;
  }
  function agganci() {
    for (const c of M.campi) {
      const el = document.getElementById("c-" + c.chiave) || document.querySelector(`input[name="c-${c.chiave}"]`);
      if (!el || el.dataset.ok) continue;
      el.dataset.ok = "1";
      if (c.tipo === "radio") {
        document.querySelectorAll(`input[name="c-${c.chiave}"]`).forEach(r => r.addEventListener("change", () => { stato[c.chiave] = r.value; }));
      } else if (c.tipo === "file") {
        el.addEventListener("change", () => { stato.foto = [...(stato.foto || []), ...[...el.files].map(f => f.name + ":" + f.size + ":" + f.type)]; ridisegna(); });
      } else if (c.tipo === "combo") {
        const lista = el.parentElement.querySelector("[role=listbox]");
        let timer = null;
        const apri = () => {
          const q = el.value.toLowerCase();
          clearTimeout(timer);
          timer = setTimeout(() => {                                     // risultati della ricerca dopo un po'
            const op = opzioni(c).filter(o => !q || o.toLowerCase().includes(q)).slice(0, 8);
            lista.innerHTML = op.map(o => `<li role="option" tabindex="-1">${o}</li>`).join("");
            lista.hidden = !op.length; el.setAttribute("aria-expanded", String(!!op.length));
          }, 300);
        };
        el.addEventListener("focus", apri);
        el.addEventListener("input", apri);
        lista.addEventListener("click", e => {
          const li = e.target.closest("[role=option]");
          if (!li) return;
          stato[c.chiave] = li.textContent; stato[c.chiave + "_testo"] = li.textContent;
          el.value = li.textContent; lista.hidden = true; ridisegna();
        });
      } else {
        traccia(el, c.chiave);
      }
    }
  }
  $f.innerHTML = M.campi.map(campo).join("") +
    `<div class="fine"><button type="button" class="sec">${M.bozza || "Salva bozza"}</button><button type="submit" id="pubblica">${M.pubblica}</button></div>`;
  agganci();
  disegnato = true;
  window.addEventListener("click", e => { if (e.target.closest && e.target.closest("#pubblica")) window.__clic_pubblica++; }, true);
  $f.addEventListener("submit", async e => {
    e.preventDefault();
    const r = await fetch(location.pathname.replace(/\/[^/]*$/, "/pubblica"), {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(stato)});
    const d = await r.json();
    location.href = d.conferma;
  });
})();
