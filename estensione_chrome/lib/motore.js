/* Motore di compilazione (content script iniettato SOLO nelle schede aperte dall'estensione per un portale).

   Per ogni campo dell'adattatore: 1) selettore imparato dal commerciante (modalità "Impara"), 2) etichetta visibile
   (label, aria-label, aria-labelledby, placeholder, testo vicino al campo), 3) selettori di riserva dell'adattatore.
   I valori si scrivono come li scriverebbe una persona, in modo che anche i moduli React se ne accorgano: setter nativo
   del valore, poi eventi input / change / blur. Le tendine (select) e le caselle con ricerca (combobox) si scelgono
   per testo; i campi che compaiono dopo (es. Modello dopo Marca) si aspettano con MutationObserver e un tempo massimo.

   Di base MAI un clic su "Pubblica": il motore rifiuta di cliccare bottoni con quelle parole (PULSANTI_VIETATI) e,
   mentre la compilazione è attiva, blocca ogni clic NON fatto da una persona (event.isTrusted falso) su quei bottoni.
   Il clic vero del commerciante passa sempre.
   1.4.3 (titolare 13/12: «gli dico pubblica e lui da solo apre i siti, compila e pubblica»): SOLO per un annuncio che
   Skovo manda con il sì del titolare a Jarvis (coda di Studio, pubblica_da_sola), clicPubblica() preme UNA volta il
   pulsante «Pubblica» / «Pubblica annuncio» / «Condividi» del modulo. Mai un pulsante con soldi (€, paga, acquista,
   vetrina, in evidenza, premium, sponsorizza...): acquisti e pagamenti restano MAI. */
"use strict";
(function () {
  if (window.SkovoMotore) return;

  const PULSANTI_VIETATI = /\b(pubblica\w*|inserisci|conferma\w*|invia|salva e pubblica|procedi|continua al pagamento|paga\w*|acquista|metti online|publish|post|submit|veröffentlichen|inserat aufgeben|weiter zur zahlung|absenden)\b/i;
  const CONTROLLI = "input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=reset]):not([type=image]), select, textarea, " +
                    "[role=combobox], [role=listbox], [aria-haspopup=listbox], [contenteditable=true], [role=textbox]";

  /* ---------- testo ---------- */
  const norm = s => String(s == null ? "" : s).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
    .replace(/[*:()\[\]€]/g, " ").replace(/\s+/g, " ").trim();
  const candidati = v => (Array.isArray(v) ? v : [v]).filter(x => x !== null && x !== undefined && x !== "").map(String);

  function visibile(el) {
    if (!el || !el.isConnected) return false;
    if (el.type === "file") return true;                         // spesso nascosto dietro una zona "trascina qui"
    const r = el.getBoundingClientRect(), st = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && st.visibility !== "hidden" && st.display !== "none";
  }
  const testoDi = el => norm(el.innerText || el.textContent || el.value || el.getAttribute("aria-label") || "");
  const vietato = el => {
    const b = el && el.closest && el.closest("button, input[type=submit], input[type=button], a, [role=button]");
    if (!b) return false;
    const t = [b.innerText, b.value, b.getAttribute("aria-label"), b.title].filter(Boolean).join(" ");
    return PULSANTI_VIETATI.test(t) || (b.type === "submit" && b.tagName !== "A");
  };

  /* ---------- attese ---------- */
  function attendi(fn, ms = 4000) {
    return new Promise(ok => {
      let fatto = false;
      const fine = v => { if (fatto) return; fatto = true; obs.disconnect(); clearTimeout(t); clearInterval(iv); ok(v); };
      const prova = () => { let v = null; try { v = fn(); } catch (e) {} if (v) fine(v); };
      const obs = new MutationObserver(prova);
      obs.observe(document.documentElement, {childList: true, subtree: true, attributes: true});
      const iv = setInterval(prova, 250);
      const t = setTimeout(() => fine(null), ms);
      prova();
    });
  }
  const pausa = ms => new Promise(ok => setTimeout(ok, ms));

  /* ---------- ricerca del campo ---------- */
  function controlloIn(box) {
    if (!box) return null;
    if (box.matches && box.matches(CONTROLLI)) return box;
    const tutti = [...box.querySelectorAll(CONTROLLI)].filter(visibile);
    if (tutti.length > 1 && tutti.every(x => x.type === "radio" && x.name && x.name === tutti[0].name)) return tutti[0];   // gruppo di radio
    return tutti.length === 1 ? tutti[0] : (tutti.find(x => x.type === "file") || null);
  }
  function punteggio(testo, etichetta) {
    const t = norm(testo), e = norm(etichetta);
    if (!t || !e) return 0;
    if (t === e) return 3;
    if (t.startsWith(e + " ") || t.startsWith(e)) return t.length - e.length < 25 ? 2 : 0;
    return 0;
  }
  /* il controllo che corrisponde meglio a una delle etichette */
  function perEtichetta(etichette) {
    let migliore = null, best = 0;
    const prendi = (el, s) => { if (el && s > best && visibile(el) && !vietato(el)) { migliore = el; best = s; } };
    for (const et of etichette) {
      for (const l of document.querySelectorAll("label")) {
        const s = punteggio(l.innerText || l.textContent, et);
        if (!s) continue;
        const c = l.control || (l.htmlFor && document.getElementById(l.htmlFor)) || controlloIn(l) || controlloIn(l.parentElement);
        prendi(c, s + 0.5);
      }
      for (const el of document.querySelectorAll("[aria-label], [placeholder], [title], [aria-labelledby], [data-placeholder]")) {
        if (!el.matches(CONTROLLI)) continue;
        const lab = el.getAttribute("aria-labelledby");
        const testi = [el.getAttribute("aria-label"), el.getAttribute("placeholder"), el.getAttribute("data-placeholder"), el.title,
                       lab && lab.split(/\s+/).map(id => (document.getElementById(id) || {}).textContent || "").join(" ")];
        for (const t of testi) prendi(el, punteggio(t, et));
      }
      // testo vicino al campo (div/span che fa da etichetta): si sale finché il contenitore ha un controllo solo
      if (best < 3) {
        for (const el of document.querySelectorAll("span, div, p, legend, dt, h3, h4, strong")) {
          if (el.children.length > 2) continue;
          const s = punteggio(el.textContent, et);
          if (!s) continue;
          let box = el.parentElement;
          for (let i = 0; i < 4 && box; i++, box = box.parentElement) {
            const c = controlloIn(box);
            if (c) { prendi(c, s); break; }
          }
        }
      }
    }
    return migliore;
  }
  function perSelettori(sel) {
    for (const s of sel || []) {
      try { const el = [...document.querySelectorAll(s)].find(visibile); if (el) return el; } catch (e) {}
    }
    return null;
  }
  function trova(campo, imparato) {
    if (imparato) { try { const el = document.querySelector(imparato); if (el && visibile(el)) return el; } catch (e) {} }
    if (campo.tipo === "foto") return perSelettori(campo.selettori) || perEtichetta(campo.etichette || []) ||
      [...document.querySelectorAll("input[type=file]")].find(x => !x.accept || /image/.test(x.accept)) || null;
    return perEtichetta(campo.etichette || []) || perSelettori(campo.selettori);
  }

  /* ---------- scrittura come una persona ---------- */
  function setNativo(el, v) {
    const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype :
                  el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    const d = Object.getOwnPropertyDescriptor(proto, "value");
    d.set.call(el, v);
  }
  const evento = (el, tipo, Classe = Event, extra = {}) => el.dispatchEvent(new Classe(tipo, {bubbles: true, cancelable: true, ...extra}));
  function clic(el) {
    if (!el || vietato(el)) return false;                          // MAI Pubblica / Conferma / Invia
    const o = {bubbles: true, cancelable: true, view: window};
    el.dispatchEvent(new PointerEvent("pointerdown", o)); el.dispatchEvent(new MouseEvent("mousedown", o));
    el.dispatchEvent(new PointerEvent("pointerup", o)); el.dispatchEvent(new MouseEvent("mouseup", o));
    el.click();
    return true;
  }
  function scriviTesto(el, v) {
    el.focus();
    evento(el, "focus", FocusEvent); evento(el, "focusin", FocusEvent);
    if (el.isContentEditable || el.getAttribute("role") === "textbox" && !("value" in el)) {
      el.textContent = v;
      evento(el, "input", InputEvent, {inputType: "insertText", data: v});
    } else {
      setNativo(el, v);
      evento(el, "input", InputEvent, {inputType: "insertText", data: v});
      evento(el, "change");
    }
    evento(el, "keyup", KeyboardEvent, {key: "Unidentified"});
    el.blur();
    evento(el, "blur", FocusEvent); evento(el, "focusout", FocusEvent);
    return true;
  }
  function opzioneMigliore(opzioni, valori, testo = o => o.textContent) {
    for (const modo of [0, 1, 2]) {
      for (const v of valori) {
        const n = norm(v);
        const o = opzioni.find(o => {
          const t = norm(testo(o));
          return modo === 0 ? t === n : modo === 1 ? (t.startsWith(n + " ") || n.startsWith(t + " ")) && t.length > 1 : (n.length > 2 && t.includes(n));
        });
        if (o) return o;
      }
    }
    return null;
  }
  async function scegliSelect(el, valori, attesa) {
    const o = await attendi(() => !el.disabled && opzioneMigliore([...el.options].filter(o => o.value !== ""), valori, o => o.textContent + "|" + o.value) ||
                                   opzioneMigliore([...el.options].filter(o => o.value !== ""), valori), attesa);
    if (!o) return false;
    el.focus();
    setNativo(el, o.value);
    o.selected = true;
    evento(el, "input"); evento(el, "change");
    el.blur(); evento(el, "focusout", FocusEvent);
    return true;
  }
  const OPZIONI = "[role=option], [role=listbox] li, [role=menu] [role=menuitem], ul[class*=option] li, ul[class*=list] li, [class*=option]:not(select):not(input)";
  async function scegliCombo(el, valori, attesa) {
    const input = el.matches("input") ? el : el.querySelector("input");
    clic(el);
    if (input) { input.focus(); scriviTesto2(input, valori[0]); }
    const o = await attendi(() => opzioneMigliore([...document.querySelectorAll(OPZIONI)].filter(x => visibile(x) && !x.contains(el)), valori), attesa);
    if (!o) { if (input) evento(input, "keydown", KeyboardEvent, {key: "Escape"}); return false; }
    clic(o);
    await pausa(150);
    return true;
  }
  /* come scriviTesto ma senza blur: la tendina con ricerca deve restare aperta */
  function scriviTesto2(el, v) {
    setNativo(el, ""); evento(el, "input", InputEvent);
    setNativo(el, v);
    evento(el, "input", InputEvent, {inputType: "insertText", data: v});
    evento(el, "keyup", KeyboardEvent, {key: String(v).slice(-1)});
  }
  async function scegliRadio(el, valori) {
    const gruppo = el.name ? [...document.querySelectorAll(`input[type=radio][name="${CSS.escape(el.name)}"]`)] : [el];
    const testoRadio = r => (r.labels && r.labels[0] ? r.labels[0].textContent : "") + " " + (r.value || "") + " " + (r.getAttribute("aria-label") || "");
    const r = opzioneMigliore(gruppo, valori, testoRadio);
    if (!r) return false;
    if (!r.checked) clic(r.labels && r.labels[0] ? r.labels[0] : r);
    if (!r.checked) { r.checked = true; evento(r, "change"); }
    return true;
  }
  /* gruppo di bottoni a scelta (es. "Manuale" / "Automatico"): si clicca quello col testo giusto */
  async function scegliBottoni(box, valori) {
    const b = opzioneMigliore([...box.querySelectorAll("button, [role=radio], [role=button], label")].filter(x => visibile(x) && !vietato(x)), valori);
    return b ? clic(b) : false;
  }

  /* ---------- foto ---------- */
  async function caricaFoto(el, fotoFile) {
    if (!fotoFile.length) return false;
    let input = el.type === "file" ? el : el.querySelector("input[type=file]");
    if (input) {
      const lotti = input.multiple ? [fotoFile] : fotoFile.map(f => [f]);
      for (const lotto of lotti) {
        const dt = new DataTransfer();
        lotto.forEach(f => dt.items.add(f));
        input.files = dt.files;
        evento(input, "input"); evento(input, "change");
        if (lotti.length > 1) {
          await pausa(600);
          input = [...document.querySelectorAll("input[type=file]")].find(x => !x.files || !x.files.length) || input;
        }
      }
      return true;
    }
    // zona "trascina qui le foto" senza campo file
    const dt = new DataTransfer();
    fotoFile.forEach(f => dt.items.add(f));
    for (const t of ["dragenter", "dragover", "drop"]) el.dispatchEvent(new DragEvent(t, {bubbles: true, cancelable: true, dataTransfer: dt}));
    return true;
  }

  /* ---------- un campo ---------- */
  async function compilaCampo(campo, el, valore, attesa) {
    const valori = candidati(valore);
    if (!valori.length) return false;
    if (campo.tipo === "foto") return caricaFoto(el, valore);
    const tag = el.tagName, tipo = (el.type || "").toLowerCase(), ruolo = el.getAttribute("role");
    if (tag === "SELECT") return scegliSelect(el, valori, attesa);
    if (tipo === "radio") return scegliRadio(el, valori);
    if (tipo === "checkbox") { const si = /^(si|sì|true|1|yes|ja)$/i.test(valori[0]); if (el.checked !== si) clic(el); return true; }
    if (ruolo === "combobox" || ruolo === "listbox" || el.getAttribute("aria-haspopup") === "listbox" || el.getAttribute("list") || campo.tipo === "scelta" && tag !== "TEXTAREA" && el.readOnly) {
      if (await scegliCombo(el, valori, attesa)) return true;
      if (tag === "INPUT" && !el.readOnly && campo.libero) return scriviTesto(el, valori[0]);
      return false;
    }
    if (tag === "DIV" || tag === "FIELDSET") return el.isContentEditable ? scriviTesto(el, valori[0]) : scegliBottoni(el, valori);
    return scriviTesto(el, valori[0]);
  }

  /* ---------- 1.4.3: «Pubblica» con il sì del titolare (solo per l'annuncio confermato) ---------- */
  const PULSANTE_PUBBLICA = /^(pubblica(\s+(l['’]\s?)?(annuncio|inserzione|ora|gratis|gratuitamente))?|condividi|pubblica e condividi|inserisci (l['’]\s?)?annuncio|metti online|publish( now| listing)?|post)$/;
  const MAI_SOLDI = /€|\$|\d+[.,]\d{2}|\b(pag\w*|paypal|acquist\w*|compra\w*|premium|evidenza|vetrina|in alto|boost\w*|sponsor\w*|promuov\w*|promo\w*|checkout|pay|buy|abbonament\w*|carta)\b/;
  let permesso = null;
  const testoPulsante = el => norm([el.innerText || el.textContent || "", el.value || ""].join(" "));
  const soldiVicino = el => MAI_SOLDI.test([el.getAttribute("aria-label") || "", el.getAttribute("title") || "", el.innerText || el.textContent || "",
                                             el.value || ""].join(" ").toLowerCase());          // testo vero: norm() toglierebbe «€»
  function pulsantePubblica() {
    const tutti = [...document.querySelectorAll("button, [role=button], input[type=submit], input[type=button]")]
      .filter(el => visibile(el) && !el.disabled && el.getAttribute("aria-disabled") !== "true" && !el.closest("skovo-pannello, skovo-impara"));
    const buoni = tutti.filter(el => PULSANTE_PUBBLICA.test(testoPulsante(el)) && !soldiVicino(el));
    return buoni.length ? buoni[buoni.length - 1] : null;          // il pulsante finale del modulo (di solito l'ultimo)
  }
  function clicPubblica(el) {
    if (!el || !PULSANTE_PUBBLICA.test(testoPulsante(el)) || soldiVicino(el)) return false;
    const o = {bubbles: true, cancelable: true, view: window};
    permesso = el;
    try {
      el.dispatchEvent(new PointerEvent("pointerdown", o)); el.dispatchEvent(new MouseEvent("mousedown", o));
      el.dispatchEvent(new PointerEvent("pointerup", o)); el.dispatchEvent(new MouseEvent("mouseup", o));
      el.click();
    } finally { permesso = null; }
    return true;
  }

  /* ---------- blocco dei clic sintetici su Pubblica (mentre l'estensione lavora nella scheda) ---------- */
  let bloccati = 0;
  function blocca(e) {
    if (e.isTrusted) return;                                       // il clic vero del commerciante passa sempre
    if (permesso && (e.target === permesso || (e.type === "submit" && e.submitter === permesso))) return;   // 1.4.3: il sì
    const t = e.type === "submit" ? e.submitter : e.target;
    if (e.type === "submit" ? !t || vietato(t) : vietato(t)) {
      e.preventDefault(); e.stopImmediatePropagation(); bloccati++;
    }
  }
  function attivaBlocco() {
    document.addEventListener("click", blocca, true);
    document.addEventListener("submit", blocca, true);
  }

  window.SkovoMotore = {norm, candidati, visibile, vietato, attendi, pausa, trova, compilaCampo, clic, attivaBlocco,
                        bloccati: () => bloccati, PULSANTI_VIETATI, CONTROLLI, pulsantePubblica, clicPubblica, PULSANTE_PUBBLICA, MAI_SOLDI};
})();
