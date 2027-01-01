/* Le "mani" di Jarvis nella pagina (1.2.0; dalla 1.3.0 anche acquisto_vietato): iniettato da lib/jarvis.js (service worker) SOLO nelle schede della
   finestra di Jarvis e SOLO su siti consentiti dal salone. Esegue un comando alla volta e risponde con un oggetto:
     read_page / find / get_page_text   testo della pagina con i riferimenti [ref_N] agli elementi
     left_click / double_click / triple_click / hover / scroll / scroll_to / type / key / form_input
   PALETTI (qui, nella pagina vera, qualunque cosa chieda il modello):
   - campi protetti (password, PIN, codici OTP, carte, CVV, IBAN): mai scritti -> {campo_protetto};
     Invio in un modulo con una password (login): mai -> il login lo fa il titolare;
   - pulsanti e link che inviano, ordinano, pagano, comprano, cancellano, pubblicano, rinnovano, accettano: non si
     premono (né si invia il modulo con Invio) senza il sì del titolare -> {serve_conferma: {elemento, contesto}};
     con il sì il comando torna con confermato=true ed elemento_atteso: se l'elemento è diverso si richiede;
   - «Aggiungi al carrello» si preme senza conferma; comprare e pagare («Acquista ora», «Procedi all'ordine/al
     pagamento», «Paga», «Compra») MAI, nemmeno con il sì -> {acquisto_vietato}: l'acquisto lo completa il titolare;
   - il testo della pagina si legge e basta: non si esegue niente di quello che c'è scritto.
   Gli eventi sono "sintetici" (come li fa uno script): su quasi tutti i moduli bastano, qualche sito li ignora.
   Lo usano anche le prove (prove/prova_mani.js, tests/test_studio_comodo_jarvis_browser.py) sulle pagine finte. */
"use strict";
(function () {
  if (window.SkovoMani && window.SkovoMani.versione === 10) return;   // 5 = 1.3.0, 6 = 1.4.3 (file_upload), 7 = 1.4.5, 8 = 1.4.6 (aste), 9 = riquadri e pezzi chiusi, 10 = 1.4.8
  const MAX_TESTO = 50000;
  const st = {n: 0, refs: new Map(), di: new WeakMap()};

  /* ---------------------------------------------------------------- parole */
  /* 1.4.3: anche «Condividi»/«Share» (il tasto finale di Instagram e Facebook pubblica il post) */
  const PERICOLO = new RegExp("\\b(" + [
    "invia\\w*", "inoltra\\w*", "manda", "spedisci", "ordina\\w*", "conferma\\w*", "procedi\\s+(?:al|con\\s+(?:il|l['’]?))\\s*(?:pagamento|checkout|ordine|acquisto)",
    "acquist\\w*", "compra\\w*", "paga\\w*", "pagamento", "checkout", "elimina\\w*", "cancella\\w*", "rimuovi", "disattiva\\w*",
    "pubblica\\w*", "ripubblica\\w*", "condividi\\w*", "share", "rinnova\\w*", "metti\\s+in\\s+evidenza", "abbonat\\w*", "sottoscriv\\w*", "accett\\w*", "firma",
    "prenota\\w*", "submit", "send", "order", "checkout", "buy", "pay", "purchase", "delete", "remove", "publish",
    "renew", "subscribe", "accept", "agree", "confirm", "place\\s+order", "bid", "rilancia", "offri", "offerta"].join("|") + ")\\b", "i");
  /* unione 12/12: «Aggiungi al carrello» si preme SENZA conferma (non compra niente); i pulsanti che comprano, pagano o
     mandano l'ordine («Acquista ora», «Procedi all'ordine», «Procedi al pagamento», «Paga», «Compra», «Invia ordine», «Conferma ordine») Jarvis NON li preme MAI, nemmeno
     con il sì: si ferma e l'acquisto lo completa il titolare -> {acquisto_vietato: {elemento, contesto}}.
     Lo stesso elenco è in dealfinder/web/studio_browser.py (ACQUISTO_RE), che non manda mai la conferma per questi. */
  const CARRELLO = /\b(?:aggiungi|metti)\s+(?:al|nel)\s+carrello\b|\badd\s+to\s+(?:cart|basket|bag)\b/i;
  const ACQUISTO = new RegExp("\\b(?:" + [
    "acquista(?:\\s+(?:ora|adesso|subito|con\\s+1-?click))?", "acquisto\\s+(?:immediato|con\\s+1-?click)",
    "compra(?:\\s+(?:ora|adesso|subito))?", "buy(?:\\s+now)?", "purchase", "paga(?:\\s+(?:ora|adesso|subito))?", "pay(?:\\s+now)?",
    "pagamento", "checkout", "vai\\s+alla\\s+cassa", "proceed\\s+to\\s+(?:checkout|payment)",
    "procedi\\s+(?:all['’]\\s*ordine|al\\s+pagamento|al\\s+checkout|all['’]\\s*acquisto|con\\s+(?:il\\s+|l['’]\\s*)?(?:pagamento|ordine|acquisto))",
    "place\\s+(?:your\\s+)?order", "completa\\s+(?:l['’]\\s*)?(?:ordine|acquisto)",
    "conferma\\s+(?:e\\s+paga|(?:l['’]\\s*)?(?:acquisto|pagamento))",
    /* ondata 3: «Effettua l'ordine» e «Complete purchase» (tasti finali di tanti negozi) passavano con il solo sì */
    "effettua\\s+(?:l['’]\\s*)?(?:ordine|acquisto|pagamento)", "ordina\\s+e\\s+paga", "complete\\s+(?:your\\s+|the\\s+)?(?:order|purchase)",
    /* ondata 3 (unione): «Invia ordine», «Conferma ordine», «Conferma acquisto», «Procedi con l'ordine» sui siti dei fornitori:
       Jarvis prepara carrello e ordine, l'ordine lo manda SEMPRE il titolare (prima bastava il sì) */
    "invia\\s+(?:l['’]\\s*|il\\s+)?ordine", "conferma\\s+(?:l['’]\\s*|il\\s+)?ordine",
    "(?:submit|send|confirm)\\s+(?:your\\s+|the\\s+)?order", "confirm\\s+(?:your\\s+|the\\s+)?purchase",
    /* 1.4.5: «Ordina ora», «Conferma il tuo ordine», «Concludi l'ordine», «Compralo Subito», tasti tedeschi e francesi */
    "(?:invia|conferma|inoltra|trasmetti|concludi|finalizza|termina|completa|effettua|procedi\\s+con)\\s+(?:l['’]\\s*|il\\s+|un\\s+)?(?:(?:tuo|mio|nostro|vostro|suo)\\s+)?(?:ordine|acquisto|pagamento)",
    "ordina\\s+(?:ora|adesso|subito|con\\s+(?:obbligo|pagamento))", "conferma\\s+e\\s+(?:ordina|acquista)", "compral[oaie]", "acquistal[oaie]",
    "order\\s+now", "jetzt\\s+(?:kaufen|bestellen|bezahlen)", "(?:zahlungs|kosten)pflichtig\\s+bestellen",
    /* 1.4.6: le aste (AUTO1): un'offerta impegna il salone come un acquisto */
    "(?:fai|invia|conferma|piazza)\\s+(?:un['’]\\s*|una\\s+|l['’]\\s*|la\\s+(?:tua\\s+)?)?offerta", "rilancia", "place\\s+(?:a\\s+|your\\s+)?bid", "bid\\s+now",
    /* 1.4.8: «Offri 9.900 €» partiva con il sì del piano */
    "offri(?=\\s*(?:$|[\\d€]|ora\\b|adesso\\b|subito\\b))", "(?:presenta|imposta|aumenta|alza)\\s+(?:un['’]\\s*|l['’]\\s*|la\\s+(?:tua\\s+)?)?offerta", "bid(?=\\s*[\\d€$])", "gebot\\s+abgeben", "jetzt\\s+bieten",
    "bestellung\\s+(?:absenden|abschicken|aufgeben)", "acheter", "payer", "(?:valider|passer)\\s+(?:la\\s+|ma\\s+)?commande"].join("|") + ")\\b", "i");
  /* 1.4.5: riquadri di pagamento di altri siti dentro la pagina (PayPal, carta, Google Pay): dentro non si può guardare, quindi
     non si clicca e non si scrive */
  const RIQUADRO_SOLDI = /paypal|stripe|checkout|klarna|scalapay|satispay|nexi|adyen|braintree|worldpay|axerve|gestpay|card-?(?:number|fields?|cvc|cvv)|carta\s+di\s+credito|payments?\b|pagament|(?:google|apple|amazon|shop)[-_. ]?pay|\/pay\b/i;
  const PROTETTO = /pass(?:word|wd|phrase)?\b|pwd|\bpin\b|otp|one[- ]?time|codice\s+(?:di\s+)?(?:sicurezza|verifica|accesso|conferma|otp|sms)|verification\s+code|security\s+code|cvv|cvc|cv2|(?<![a-z])iban(?![a-z])|coordinate\s+bancarie|numero\s+(?:di\s+|della\s+)?carta|card[\s_-]*(?:number|num|no)\b|cc-?(?:number|csc|exp)|scadenza\s+(?:della\s+)?carta|expir/i;
  const AUTOCOMPLETE_PROTETTO = /password|one-time-code|cc-/i;
  const CLICCABILI = "a[href],button,input,select,textarea,summary,[role=button],[role=link],[role=checkbox],[role=radio],[role=tab],[role=menuitem],[role=option],[role=switch],[role=combobox],[role=textbox],[contenteditable=''],[contenteditable=true],[onclick],[tabindex]:not([tabindex='-1'])";

  const pulisci = s => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
  const taglia = (s, n) => { s = pulisci(s); return s.length > n ? s.slice(0, n - 1) + "…" : s; };

  /* ---------------------------------------------------------------- elementi */
  function visibile(el) {
    if (!el || !el.getBoundingClientRect) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return false;
    const s = getComputedStyle(el);
    return s.visibility !== "hidden" && s.display !== "none" && Number(s.opacity) > 0.05;
  }
  function inVista(el) {
    const r = el.getBoundingClientRect();
    return r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth;
  }
  function etichettaDi(el) {
    if (el.labels && el.labels.length) return pulisci([...el.labels].map(l => el.tagName === "SELECT" ? l.innerText.replace(el.innerText, "") : l.innerText).join(" "));
    const id = el.getAttribute("aria-labelledby");
    if (id) return pulisci(id.split(/\s+/).map(x => (document.getElementById(x) || {}).innerText || "").join(" "));
    return "";
  }
  function nome(el) {
    const tag = el.tagName.toLowerCase();
    const a = el.getAttribute("aria-label") || etichettaDi(el);
    if (a) return taglia(a, 100);
    if (tag === "input" && ["submit", "button", "reset"].includes((el.type || "").toLowerCase())) return taglia(el.value || el.type, 100);
    if (tag === "input" && (el.type || "").toLowerCase() === "image") return taglia(el.alt || el.title || el.value || "", 100);  /* ondata 3 */
    if (tag === "input" || tag === "textarea" || tag === "select") return taglia(el.getAttribute("placeholder") || el.getAttribute("title") || el.name || "", 100);
    if (tag === "img") return taglia(el.alt || el.title || "", 100);
    const scritto = pulisci(el.innerText || el.textContent), titolo = el.getAttribute("title");
    if (scritto.length < 3 && titolo) return taglia(titolo, 100);                       // 1.4.8: «🗑» e basta non dice niente, «Elimina» sì
    return taglia(scritto || el.getAttribute("title") || el.getAttribute("alt") || el.value || icone(el) || "", 100);
  }
  const icone = el => [...el.querySelectorAll("img[alt],svg[aria-label],[aria-label],[title]")].slice(0, 6).map(x => x.getAttribute("alt") || x.getAttribute("aria-label") || x.getAttribute("title") || "").join(" ");
  function ruolo(el) {
    const r = el.getAttribute("role");
    if (r) return r;
    const tag = el.tagName.toLowerCase();
    if (tag === "a") return "link";
    if (tag === "button" || tag === "summary") return "button";
    if (tag === "select") return "combobox";
    if (tag === "textarea") return "textbox";
    if (/^h[1-6]$/.test(tag)) return "heading";
    if (tag === "img") return "img";
    if (tag === "input") {
      const t = (el.type || "text").toLowerCase();
      return {submit: "button", button: "button", reset: "button", image: "button", checkbox: "checkbox", radio: "radio",
              range: "slider", file: "file"}[t] || (t === "password" ? "textbox(password)" : "textbox");
    }
    if (el.isContentEditable) return "textbox";
    return "generic";
  }
  function ref(el) {
    let r = st.di.get(el);
    if (!r || st.refs.get(r) !== el) {
      r = "ref_" + (++st.n);
      st.di.set(el, r);
      st.refs.set(r, el);
    }
    return r;
  }
  function daRef(r) {
    const el = st.refs.get(String(r || ""));
    return el && el.isConnected ? el : null;
  }
  function protetto(el) {
    if (!el || !el.tagName) return false;
    const tag = el.tagName.toLowerCase();
    if (tag === "input" && (el.type || "").toLowerCase() === "password") return true;
    if (AUTOCOMPLETE_PROTETTO.test(el.getAttribute("autocomplete") || "")) return true;
    if (!["input", "textarea"].includes(tag) && !el.isContentEditable) return false;
    const testi = [el.name, el.id, el.getAttribute("placeholder"), el.getAttribute("aria-label"), etichettaDi(el),
                   el.getAttribute("data-testid"), el.getAttribute("inputmode") === "numeric" && el.getAttribute("maxlength") === "6" ? "otp" : ""];
    return testi.some(t => t && PROTETTO.test(String(t)));
  }
  function descrivi(el) {
    return `${ruolo(el)} "${nome(el)}"`;
  }
  /* testo vicino a un pulsante "pericoloso": serve al titolare per capire cosa conferma (totale, quantità...) */
  const COOKIE = "[id*=cookie i],[class*=cookie i],[id*=consent i],[class*=consent i],[id*=onetrust i],[id*=didomi i],[aria-label*=cookie i]";
  function contesto(el) {
    const ck = el.closest(COOKIE);
    if (ck && ck !== document.body && ck !== document.documentElement) return taglia("Avviso dei cookie · " + pulisci(ck.innerText), 260);
    const riga = el.closest("tr,li,[role=row],[role=listitem]"), propria = riga && pulisci(riga.innerText).length > nome(el).length + 8;      // 1.4.8: quale auto sto per togliere
    const box = propria ? riga : el.closest("form,[role=dialog],section,article,main,.carrello,.cart,.riepilogo") || el.parentElement;
    if (!box) return "";
    const t = pulisci(box.innerText || "");
    const tot = t.match(/(totale|total|importo|subtotale)[^€\d]{0,30}[€]?\s?[\d.,]+\s?€?/i);
    return taglia((tot ? tot[0] + " · " : "") + t, 260);
  }
  /* 1.4.5: chi riceve davvero un clic in quel punto, anche dentro i componenti (shadow DOM) e i riquadri dello stesso sito */
  function nelPunto(x, y) {
    let e = document.elementFromPoint(x, y);
    for (let i = 0; e && i < 8; i++) {
      let d = null;
      if (e.shadowRoot) d = e.shadowRoot.elementFromPoint(x, y);
      else if (e.tagName === "IFRAME") {
        try { const r = e.getBoundingClientRect(); x -= r.left + e.clientLeft; y -= r.top + e.clientTop; d = e.contentDocument && e.contentDocument.elementFromPoint(x, y); } catch (err) { d = null; }
      }
      if (!d || d === e) break;
      e = d;
    }
    return e;
  }
  const sopra = x => x.parentElement || (x.getRootNode && x.getRootNode().host) || null;
  function dentro(a, b) { for (let x = b; x; x = sopra(x)) if (x === a) return true; return false; }
  function cliccabile(el) {
    /* 1.4.5: un pulsante fatto con un <div> (niente role né onclick) si riconosce dalla manina: cliccando la sua icona si
       guardava solo l'icona, senza nome, e «Acquista ora» passava i controlli */
    let mano = null;
    for (let x = el, i = 0; x && i < 8; i++, x = sopra(x)) {
      if (x.matches && x.matches(CLICCABILI)) return mano && !x.matches("a,button,input,select,textarea,summary,[role=button],[role=link],[contenteditable]") ? mano : x;
      if (x !== document.body && getComputedStyle(x).cursor === "pointer") mano = x;
    }
    return mano || el;
  }
  function riquadroSoldi(el) {
    return !!el && el.tagName === "IFRAME" && RIQUADRO_SOLDI.test([el.src, el.title, el.name, el.id].filter(Boolean).join(" "));
  }
  function pericoloso(el) {
    if (!el) return false;
    const tag = el.tagName.toLowerCase();
    const tipo = (el.type || "").toLowerCase();
    if (tag === "input" && ["checkbox", "radio"].includes(tipo)) {
      // spuntare "accetto i termini / le condizioni" è accettare
      return el.checked === false && /accett|termini|condizioni|terms|agree|consent/i.test(nome(el) + " " + contesto(el).slice(0, 120));
    }
    if (modificabile(el) || tag === "select" || tag === "label") return false;     // un campo si tocca per scriverci: non invia niente
    return PERICOLO.test(testoTasto(el));         /* ondata 3: anche le icone (alt/aria-label) contano */
  }
  function testoTasto(el) {
    const tag = el.tagName.toLowerCase();
    /* ondata 3: un pulsante fatto solo di icona (<button><img alt="Acquista ora"></button>, <svg aria-label="Paga">)
       aveva il nome vuoto e passava i controlli */
    const disegni = el.querySelectorAll && !pulisci(el.innerText) ? icone(el) : "";
    /* 1.4.5: le parole scritte sul pulsante contano anche se l'etichetta nascosta (aria-label) ne dice altre */
    const scritto = pulisci(el.innerText || el.textContent || ""), extra = scritto.length <= 60 && scritto !== nome(el) ? scritto : "";
    return [nome(el), extra, tag.includes("-") ? tag.replace(/-/g, " ") : "", el.getAttribute("value"), el.getAttribute("title"), el.getAttribute("aria-label"), el.getAttribute("alt"), disegni,
            tag === "a" ? (el.getAttribute("href") || "").replace(/^https?:\/\/[^/]+/, "").replace(/([?&])(?:order|ordina|ordine|sort)[\w-]*=[^&#]*/gi, "$1").replace(/[-_/]/g, " ") : ""].filter(Boolean).join(" ");
  }
  /* compra o paga: mai, nemmeno con il sì (il carrello sì) */
  function acquisto(el) {
    if (!el || modificabile(el)) return false;
    const tag = el.tagName.toLowerCase();
    if (tag === "select" || tag === "label" || (tag === "input" && ["checkbox", "radio"].includes((el.type || "").toLowerCase()))) return false;
    if (riquadroSoldi(el)) return true;
    return ACQUISTO.test(testoTasto(el));
  }
  function carrello(el) {
    return !!el && CARRELLO.test(testoTasto(el)) && !ACQUISTO.test(testoTasto(el));
  }
  function pericolosoRiferito(el, cmd) {
    if (carrello(el)) return false;                          // «Aggiungi al carrello»: senza conferma
    if (!pericoloso(el)) return false;
    if (cmd && cmd.confermato && cmd.elemento_atteso && pulisci(cmd.elemento_atteso) === nome(el)) return false;
    return true;
  }
  function moduloDi(el) {
    return el && (el.form || (el.closest && el.closest("form"))) || null;
  }
  function inviatore(form) {
    /* 1.4.5: anche i pulsanti fuori dal modulo (form="...") e quelli fatti con un'immagine */
    return [...form.elements].find(x => x.matches("button[type=submit],input[type=submit],button:not([type])")) || form.querySelector("input[type=image]") || null;
  }

  /* ---------------------------------------------------------------- lettura */
  /* 01/01: tanti gestionali stanno in un riquadro (iframe dello stesso sito) o in componenti chiusi (shadow DOM): lì dentro Jarvis era cieco */
  function dentroDi(el) {
    if (el.shadowRoot) return el.shadowRoot;
    if (el.tagName !== "IFRAME") return null;
    try { return el.contentDocument && el.contentDocument.body; } catch (e) { return null; }
  }
  function radici() {
    const out = [document];
    for (let i = 0; i < out.length && out.length < 60; i++) for (const el of out[i].querySelectorAll("*")) { const d = dentroDi(el); if (d) out.push(d); }
    return out;
  }
  /* 1.4.8: un tasto fatto con un <div> o un <a> senza indirizzo (voci dei menu a tendina, freccette delle pagine) si riconosce solo dalla manina */
  function manina(el) {
    if (getComputedStyle(el).cursor !== "pointer" || el.querySelector(CLICCABILI)) return false;
    const p = sopra(el);
    return !p || p === document.body || getComputedStyle(p).cursor !== "pointer";
  }
  /* «🗑» quindici volte, «Dettagli» cinquanta: a quale riga o scheda appartiene */
  function vicino(el) {
    const n = nome(el);
    for (let x = sopra(el), i = 0; x && x !== document.body && i < 7; i++, x = sopra(x)) {
      const t = pulisci(x.innerText);
      if (t.length > n.length + 8) return t.length < 400 ? taglia(t.replace(n, ""), 90) : "";
    }
    return "";
  }
  const mancano = form => [...form.elements].filter(x => x.willValidate && !x.validity.valid);
  const incompleto = vuoti => ` Il modulo NON è partito, prima vanno sistemati: ${vuoti.slice(0, 8).map(x => `«${nome(x)}» (${taglia(x.validationMessage, 60)}) [${ref(x)}]`).join(", ")}.`;
  function segni(el) {
    const id = el.getAttribute("aria-errormessage") || el.getAttribute("aria-describedby"), v = el.validity;
    const male = el.getAttribute("aria-invalid") === "true" || (v && el.willValidate && !v.valid && el.value);
    return (el.required || el.getAttribute("aria-required") === "true" ? " (obbligatorio)" : "") +
      (male ? ` (non va bene: ${taglia((id && (document.getElementById(id.split(/\s+/)[0]) || {}).innerText) || el.validationMessage || "controlla", 100)})` : "");
  }
  const ERRORE = /(?:^|[\s_-])(?:err|errore?|errors?|invalid|alert|warning|danger)(?:[\s_-]|$)/i;
  function riquadroSopra() {
    for (let x = nelPunto(innerWidth / 2, innerHeight / 2); x && x !== document.body && x !== document.documentElement; x = sopra(x)) {
      if (getComputedStyle(x).position !== "fixed" && !x.matches("dialog[open],[role=dialog],[aria-modal=true]")) continue;
      const t = pulisci(x.innerText);
      return t && t.length < pulisci(document.body.innerText).length * 0.7 ? taglia(t, 120) : "";
    }
    return "";
  }
  function leggi(cmd) {
    const radice = cmd.ref ? daRef(cmd.ref) : document.body;
    if (!radice) return {errore: `${cmd.ref} non c'è più sulla pagina: rileggi la pagina per avere ref nuovi.`};
    const soloInterattivi = cmd.filter === "interactive";
    const tutti = cmd.filter === "all";
    const prof = Math.max(1, Math.min(40, Number(cmd.depth) || 15));
    const righe = [], tasti = [];
    let car = 0, sotto = false;
    (function giro(el, livello, d) {
      if (car > MAX_TESTO || d > prof + 25) return;
      for (const f of el.children) {
        if (["SCRIPT", "STYLE", "NOSCRIPT", "TEMPLATE", "SVG"].includes(f.tagName) || f.hasAttribute("data-skovo-jarvis")) continue;
        if (!visibile(f)) { if (f.tagName !== "DETAILS") continue; }
        if (!tutti && !inVista(f) && !f.contains(document.activeElement) && f.getBoundingClientRect().top > innerHeight * 3) { sotto = true; continue; }
        const r = ruolo(f);
        const interattivo = f.matches(CLICCABILI) || manina(f), dd = dentroDi(f);
        let riga = null;
        if (f.tagName === "IFRAME" && !dd && /^https?:/.test(f.src)) riga = `riquadro di un altro sito "${taglia(f.title || f.name, 60)}" href="${taglia(f.src, 200)}"`;
        if (interattivo) {
          let extra = "";
          const tag = f.tagName.toLowerCase();
          if (["input", "textarea"].includes(tag) && !["submit", "button", "checkbox", "radio"].includes((f.type || "").toLowerCase()))
            extra = protetto(f) ? " (campo protetto: lo compila il titolare)" : (f.value ? ` value="${taglia(f.value, 80)}"` : "");
          if (tag === "select") extra = ` value="${taglia(f.options[f.selectedIndex] ? f.options[f.selectedIndex].text : "", 60)}" opzioni: ${[...f.options].slice(0, 15).map(o => taglia(o.text, 30)).join(" | ")}`;
          if (["checkbox", "radio"].includes((f.type || "").toLowerCase())) extra = f.checked ? " (spuntato)" : " (non spuntato)";
          if (tag === "a" && f.getAttribute("href")) extra += ` href="${taglia(f.getAttribute("href"), 120)}"`;
          if (f.disabled) extra += " (disattivato)";
          if (["input", "textarea", "select"].includes(tag)) extra += segni(f);
          const n = nome(f);
          riga = `${r} "${n}"${extra} [${ref(f)}]`;
          if (livello <= prof) tasti.push({f, k: r + n, i: righe.length, corto: n.length < 3});
        } else if (!soloInterattivi) {
          if (r === "heading" || r === "img") riga = `${r} "${nome(f)}" [${ref(f)}]`;
          else {
            const proprio = [...f.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join(" ");
            if (pulisci(proprio).length > 1) riga = `text "${taglia(proprio, 300)}"`;
          }
        } else if ((ERRORE.test(typeof f.className === "string" ? f.className : "") || f.getAttribute("role") === "alert") && pulisci(f.innerText).length > 2 && pulisci(f.innerText).length < 300)
          riga = `avviso "${taglia(f.innerText, 200)}"`;
        let prossimo = livello;
        if (riga && livello <= prof) {
          righe.push("  ".repeat(Math.min(livello, 12)) + riga);
          car += riga.length;
          prossimo = livello + 1;
        }
        if (dd) giro(dd, prossimo, d + 1);
        if (!interattivo || f.tagName === "FORM" || f.getAttribute("role") === "dialog") giro(f, prossimo, d + 1);
        else if (f.tagName === "LABEL" || f.tagName === "SUMMARY") giro(f, prossimo, d + 1);
      }
    })(radice, 0, 0);
    const quanti = {};
    tasti.forEach(t => { quanti[t.k] = (quanti[t.k] || 0) + 1; });
    for (const t of tasti) {
      if (quanti[t.k] < 2 && !t.corto) continue;
      const v = vicino(t.f);
      if (v) righe[t.i] = righe[t.i].replace(/ \[ref_\d+\]$/, m => ` di "${v.replace(/"/g, "'")}"` + m);
    }
    const copre = cmd.ref ? "" : riquadroSopra();
    let testo = (copre ? `[sopra la pagina c'è un riquadro aperto: "${copre}"]\n` : "") + righe.join("\n");
    if (testo.length > MAX_TESTO) testo = testo.slice(0, MAX_TESTO) + "\n[pagina tagliata a 50.000 caratteri]";
    if (sotto) testo += "\n[più in basso c'è altro: scorri e rileggi, o get_page_text per tutto il testo]";
    return {testo: testo || "(nessun elemento visibile)"};
  }
  function trova(cmd) {
    const parole = pulisci(cmd.query).toLowerCase().split(/\s+/).filter(p => p.length > 1 && !["il", "la", "lo", "le", "di", "del", "della", "un", "una", "the", "a", "per", "con"].includes(p));
    const vocabolario = {pulsante: "button", bottone: "button", tasto: "button", link: "link", campo: "textbox", casella: "textbox", ricerca: "search", cerca: "search"};
    const scelti = CLICCABILI + ",h1,h2,h3,label,img[alt]";
    const candidati = radici().flatMap(x => [...x.querySelectorAll("*")].filter(e => e.matches(scelti) || manina(e))).filter(x => visibile(x) && !x.hasAttribute("data-skovo-jarvis"));
    const punti = candidati.map(el => {
      const testo = (descrivi(el) + " " + (el.name || "") + " " + (el.id || "") + " " + (el.getAttribute("placeholder") || "") + " " + (el.type || "")).toLowerCase();
      let p = 0;
      for (const w of parole) { if (testo.includes(w)) p += 2; else if (vocabolario[w] && testo.includes(vocabolario[w])) p += 1; }
      return {el, p};
    }).filter(x => x.p > 0).sort((a, b) => b.p - a.p).slice(0, 20);
    if (!punti.length) return {testo: "Nessun elemento trovato: prova read_page."};
    const uguali = d => punti.filter(y => descrivi(y.el) === d).length > 1;
    return {testo: punti.map(x => {
      const d = descrivi(x.el), v = uguali(d) ? vicino(x.el) : "";
      return `${d}${protetto(x.el) ? " (campo protetto: lo compila il titolare)" : ""}${v ? ` di "${v.replace(/"/g, "'")}"` : ""} [${ref(x.el)}]`;
    }).join("\n")};
  }
  function testoPagina() {
    const base = document.querySelector("main,article,[role=main]") || document.body;
    let t = (base.innerText || "").replace(/\n{3,}/g, "\n\n").trim();
    if (base !== document.body && t.length < 200) t = (document.body.innerText || "").trim();
    for (const x of radici().slice(1)) { const y = pulisci(x.innerText || [...x.children].filter(k => !/^(STYLE|SCRIPT)$/.test(k.tagName)).map(k => k.innerText).join("\n")); if (y) t += "\n\n" + y; }
    if (t.length > MAX_TESTO) t = t.slice(0, MAX_TESTO) + "\n[testo tagliato]";
    return {testo: `${document.title}\n\n${t}`};
  }

  /* ---------------------------------------------------------------- azioni */
  function bersaglio(cmd) {
    if (cmd._el) return {el: cmd._el};
    const t = cmd.target || {};
    if (t.ref) {
      const el = daRef(t.ref);
      return el ? {el} : {errore: `${t.ref} non c'è più sulla pagina: rileggi la pagina (read_page) per avere ref nuovi.`};
    }
    if (Number.isFinite(t.x) && Number.isFinite(t.y)) {
      const el = nelPunto(t.x, t.y);
      return el ? {el: cliccabile(el), punto: {x: t.x, y: t.y}} : {errore: `Nel punto ${t.x},${t.y} non c'è niente.`};
    }
    return {errore: "Manca l'elemento."};
  }
  function evento(el, tipo, extra) {
    const r = el.getBoundingClientRect();
    const o = {bubbles: true, cancelable: true, composed: true, view: window, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2, button: 0, ...(extra || {})};
    const C = tipo.startsWith("pointer") && window.PointerEvent ? PointerEvent : MouseEvent;
    el.dispatchEvent(new C(tipo, o));
  }
  function clic(cmd) {
    const b = bersaglio(cmd);
    if (b.errore) return b;
    const el = b.el, punto = b.punto || null;
    if (!visibile(el)) return {errore: `${descrivi(el)} non è visibile: scorri o rileggi la pagina.`};
    if (cmd.azione !== "hover" && acquisto(el)) return {acquisto_vietato: {elemento: nome(el) || descrivi(el), contesto: contesto(el)}};
    /* 1.4.8: il fumetto «Compila questo campo» di Chrome non sta nella pagina: Jarvis premeva «Salva» e credeva fosse andata */
    const mod = cmd.azione !== "hover" && el.type === "submit" && moduloDi(el), vuoti = mod && !mod.noValidate && !el.formNoValidate ? mancano(mod) : [];
    const manca = vuoti.length ? incompleto(vuoti) : "";
    if (manca && pericoloso(el) && st.incompleto !== el) { st.incompleto = el; return {errore: manca.trim()}; }
    if (cmd.azione !== "hover" && pericolosoRiferito(el, cmd)) return {serve_conferma: {elemento: nome(el) || descrivi(el), contesto: contesto(el)}};
    if (!punto && !inVista(el)) el.scrollIntoView({block: "center", behavior: "instant"});    // 1.4.5: con lo scorrimento «morbido» il clic cadeva altrove
    /* 1.4.0 clic veri: i controlli sopra sono passati; il clic lo fa Chrome (debugger di Chrome, isTrusted) nel centro */
    if (cmd.solo_controllo) {
      const r = el.getBoundingClientRect();
      const px = punto ? punto.x : Math.round(r.left + r.width / 2), py = punto ? punto.y : Math.round(r.top + r.height / 2);
      /* 1.4.5: se in quel punto c'è un'altra cosa (barra fissa, avviso dei cookie) il clic vero finirebbe su quella, che i
         controlli non hanno guardato: si preme l'elemento giusto con il clic simulato */
      if (!punto && cmd.azione !== "hover") { const chi = nelPunto(px, py); if (!chi || !dentro(el, chi)) return {simulato: true}; }
      return {vero: {x: px, y: py,
                     volte: cmd.azione === "double_click" ? 2 : cmd.azione === "triple_click" ? 3 : cmd.azione === "hover" ? 0 : 1},
              testo: `${cmd.azione === "hover" ? "Sopra" : "Cliccato"} ${descrivi(el)}.${manca}`};
    }
    if (cmd.azione === "hover") { evento(el, "pointerover"); evento(el, "mouseover"); evento(el, "mouseenter"); return {testo: `Sopra ${descrivi(el)}.`}; }
    const volte = cmd.azione === "double_click" ? 2 : cmd.azione === "triple_click" ? 3 : 1;
    for (let i = 1; i <= volte; i++) {
      evento(el, "pointerdown", {detail: i}); evento(el, "mousedown", {detail: i});
      if (typeof el.focus === "function") el.focus({preventScroll: true});
      evento(el, "pointerup", {detail: i}); evento(el, "mouseup", {detail: i});
      if (i === 1) el.click(); else evento(el, "click", {detail: i});
    }
    if (volte === 2) evento(el, "dblclick", {detail: 2});
    if (volte === 3 && typeof el.select === "function") el.select();
    return {testo: `Cliccato ${descrivi(el)}.${manca}`};
  }
  function modificabile(el) {
    if (!el) return false;
    const tag = el.tagName.toLowerCase();
    if (tag === "textarea") return !el.readOnly && !el.disabled;
    if (tag === "input") return !["checkbox", "radio", "submit", "button", "file", "image", "reset", "range", "color"].includes((el.type || "text").toLowerCase()) && !el.readOnly && !el.disabled;
    return !!el.isContentEditable;
  }
  function metti(el, valore) {
    const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : el.tagName === "SELECT" ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    const set = Object.getOwnPropertyDescriptor(proto, "value").set;
    set.call(el, valore);                                   // come una persona: anche le pagine fatte con React lo vedono
    el.dispatchEvent(new Event("input", {bubbles: true}));
    el.dispatchEvent(new Event("change", {bubbles: true}));
  }
  function scrivi(cmd) {
    const el = document.activeElement;
    if (!modificabile(el)) return {errore: "Nessun campo selezionato: clicca prima sul campo dove scrivere."};
    if (protetto(el)) return {campo_protetto: true, descrizione: descrivi(el)};
    /* 1.4.5: dopo il sì il comando torna intero: il testo c'è già, si riparte dall'Invio (prima si scriveva due volte) */
    const gia = cmd.confermato && st.sospeso && st.sospeso.el === el && st.sospeso.testo === String(cmd.text) ? st.sospeso.i : -1;
    st.sospeso = null;
    // 1.4.0: testo senza «a capo» -> lo scrive Chrome (Input.insertText); con l'Invio restano i controlli qui sotto
    if (cmd.solo_controllo && !String(cmd.text).includes("\n")) return {vero: {testo: String(cmd.text)}, testo: `Scritto nel campo ${descrivi(el)}.`};
    const parti = String(cmd.text).split("\n");
    for (let i = 0; i < parti.length; i++) {
      const p = parti[i];
      if (i < gia) continue;
      if (p && i !== gia) {
        if (el.isContentEditable) document.execCommand("insertText", false, p);
        else {
          const v = el.value || "", a = el.selectionStart ?? v.length, b = el.selectionEnd ?? v.length;
          metti(el, v.slice(0, a) + p + v.slice(b));
          try { el.setSelectionRange(a + p.length, a + p.length); } catch (e) {}
        }
      }
      if (i < parti.length - 1) {
        /* 1.4.5: gli «a capo» in mezzo a una descrizione o a un messaggio sono a capo, non Invio: nelle caselle grandi le righe si
           attaccavano, nelle chat partiva un messaggio per riga. Solo l'ultimo vale come Invio */
        if (parti.slice(i + 1).some(Boolean) && (el.tagName === "TEXTAREA" || el.isContentEditable)) {
          if (el.isContentEditable) document.execCommand("insertLineBreak");
          else { const v = el.value || "", a = el.selectionStart ?? v.length, z = el.selectionEnd ?? v.length; metti(el, v.slice(0, a) + "\n" + v.slice(z)); try { el.setSelectionRange(a + 1, a + 1); } catch (e) {} }
          continue;
        }
        const r = tasto({text: "Enter", azione: "key", confermato: cmd.confermato, elemento_atteso: cmd.elemento_atteso});
        if (r.serve_conferma) st.sospeso = {el, testo: String(cmd.text), i};
        if (r.serve_conferma || r.acquisto_vietato || r.campo_protetto || r.errore) return r;
      }
    }
    return {testo: `Scritto nel campo ${descrivi(el)}.`};
  }
  const TASTI = {enter: "Enter", return: "Enter", tab: "Tab", escape: "Escape", esc: "Escape", backspace: "Backspace", delete: "Delete",
                 arrowup: "ArrowUp", arrowdown: "ArrowDown", arrowleft: "ArrowLeft", arrowright: "ArrowRight", up: "ArrowUp", down: "ArrowDown",
                 left: "ArrowLeft", right: "ArrowRight", pagedown: "PageDown", page_down: "PageDown", pageup: "PageUp", page_up: "PageUp",
                 home: "Home", end: "End", space: " "};
  const CASELLA_CHAT = /messag|message|scrivi a|rispondi|risposta|reply|comment|\bchat\b/i;
  /* un elemento che con Invio o Spazio si preme (pulsante, link, voce di menu, casella): passa dai controlli del clic */
  function tasteggia(el) {
    if (!el || el === document.body || modificabile(el)) return false;
    const tag = el.tagName.toLowerCase();
    return ["a", "button", "summary"].includes(tag) || (tag === "input" && ["submit", "button", "reset", "image", "checkbox", "radio"].includes((el.type || "").toLowerCase())) ||
      ["button", "link", "menuitem", "option", "tab", "switch", "checkbox", "radio"].includes(el.getAttribute("role") || "") || el.hasAttribute("onclick");
  }
  function unTasto(combo, cmd) {
    const pezzi = combo.split("+").map(x => x.trim()).filter(Boolean);
    const k = pezzi.pop() || "";
    const mod = new Set(pezzi.map(x => x.toLowerCase()));
    const key = TASTI[k.toLowerCase()] || (k.length === 1 ? k : k);
    const el = document.activeElement || document.body;
    const o = {key, bubbles: true, cancelable: true, ctrlKey: mod.has("ctrl") || mod.has("control"), metaKey: mod.has("cmd") || mod.has("meta"),
               shiftKey: mod.has("shift"), altKey: mod.has("alt")};
    if ((key === "Enter" || key === " ") && tasteggia(el)) return clic({...cmd, azione: "left_click", target: null, _el: el});   // 1.4.5: lo Spazio su un pulsante lo preme
    if (key === "Enter") {
      const form = moduloDi(el);
      const tag = el.tagName.toLowerCase();
      if (["a", "button"].includes(tag) || el.getAttribute("role") === "button") return clic({...cmd, azione: "left_click", target: null, _el: el});
      if (form && tag !== "textarea") {
        if ([...form.querySelectorAll("input")].some(protetto)) return {campo_protetto: true, descrizione: "il modulo di accesso (password): il login lo fa il titolare"};
        const inv = inviatore(form);
        if (inv && acquisto(inv)) return {acquisto_vietato: {elemento: nome(inv) || descrivi(inv), contesto: contesto(inv)}};
        if (!inv && ACQUISTO.test((form.getAttribute("action") || "") + " " + (form.id || ""))) return {acquisto_vietato: {elemento: "Invio del modulo d'acquisto", contesto: contesto(form)}};
        if (inv && pericolosoRiferito(inv, cmd)) return {serve_conferma: {elemento: nome(inv) || descrivi(inv), contesto: contesto(inv)}};
        if (!inv && PERICOLO.test((form.getAttribute("action") || "") + " " + (form.id || "") + " " + (form.className || "")) &&
            !(cmd.confermato && cmd.elemento_atteso)) return {serve_conferma: {elemento: "Invio del modulo", contesto: contesto(form)}};
        const ok = el.dispatchEvent(new KeyboardEvent("keydown", o));
        if (ok) { if (typeof form.requestSubmit === "function") form.requestSubmit(inv || undefined); else form.submit(); }
        el.dispatchEvent(new KeyboardEvent("keyup", o));
        const vuoti = form.noValidate ? [] : mancano(form);
        return {testo: vuoti.length ? "Premuto Invio." + incompleto(vuoti) : "Premuto Invio: modulo inviato."};
      }
      /* 1.4.5: in una chat (WhatsApp Web, Messenger, Instagram) l'Invio MANDA il messaggio: vale come il tasto «Invia» */
      if (!o.shiftKey && modificabile(el) && pulisci(el.value || el.innerText) && CASELLA_CHAT.test([el.getAttribute("aria-label"), el.getAttribute("placeholder"),
          el.getAttribute("aria-placeholder"), el.getAttribute("data-placeholder"), el.getAttribute("title"), etichettaDi(el)].filter(Boolean).join(" ")) &&
          !(cmd.confermato && cmd.elemento_atteso === "Invia messaggio"))
        return {serve_conferma: {elemento: "Invia messaggio", contesto: taglia(el.value || el.innerText, 260)}};
    }
    el.dispatchEvent(new KeyboardEvent("keydown", o));
    if (key === "Tab") {
      const fuoco = [...document.querySelectorAll(CLICCABILI)].filter(x => visibile(x) && !x.disabled);
      const i = fuoco.indexOf(el);
      const dopo = fuoco[(i + (o.shiftKey ? -1 : 1) + fuoco.length) % fuoco.length];
      if (dopo) dopo.focus();
    } else if (key === "Backspace" && modificabile(el) && !el.isContentEditable) {
      const v = el.value || "", a = el.selectionStart ?? v.length, b = el.selectionEnd ?? v.length;
      metti(el, a === b ? v.slice(0, Math.max(0, a - 1)) + v.slice(b) : v.slice(0, a) + v.slice(b));
    } else if (key === "a" && (o.ctrlKey || o.metaKey) && typeof el.select === "function") {
      el.select();
    } else if (["PageDown", "PageUp", "Home", "End", "ArrowDown", "ArrowUp", " "].includes(key) && !modificabile(el)) {
      const dy = {PageDown: innerHeight * 0.8, PageUp: -innerHeight * 0.8, Home: -1e7, End: 1e7, ArrowDown: 60, ArrowUp: -60, " ": innerHeight * 0.8}[key];
      scrollBy(0, dy);
    } else if (key.length === 1 && !o.ctrlKey && !o.metaKey && modificabile(el)) {
      if (protetto(el)) return {campo_protetto: true, descrizione: descrivi(el)};
      metti(el, (el.value || "") + key);
    }
    el.dispatchEvent(new KeyboardEvent("keyup", o));
    return {testo: `Premuto ${combo}.`};
  }
  function tasto(cmd) {
    const seq = String(cmd.text || "").trim().split(/\s+/);
    /* 1.4.0: tasti veri (debugger di Chrome) solo se non c'è Invio (l'Invio ha i controlli d'invio qui) e mai lettere in un
       campo protetto */
    if (cmd.solo_controllo) {
      if (seq.some(k => /(^|\+)(enter|return)$/i.test(k))) return {simulato: true};
      const el = document.activeElement;
      const spazio = seq.some(k => /(^|\+)space$/i.test(k));
      if (spazio && (!modificabile(el) || seq.some(k => /tab$/i.test(k)))) return {simulato: true};       // 1.4.5: lo Spazio su «Acquista ora» lo premeva
      if (riquadroSoldi(el)) return {campo_protetto: true, descrizione: "il riquadro di pagamento"};
      if (el && protetto(el) && seq.some(k => k.length === 1 || /^space$/i.test(k))) return {campo_protetto: true, descrizione: descrivi(el)};
      return {vero: {tasti: seq, volte: Math.max(1, Math.min(20, Number(cmd.repeat) || 1))}, testo: `Premuto ${cmd.text}.`};
    }
    const volte = Math.max(1, Math.min(20, Number(cmd.repeat) || 1));
    let r = {testo: ""};
    for (let n = 0; n < volte; n++) for (const k of seq) {
      r = unTasto(k, cmd);
      /* ondata 3: acquisto_vietato si perdeva (Invio su «Acquista ora» rispondeva "Premuto Enter") */
      if (r.serve_conferma || r.acquisto_vietato || r.campo_protetto || r.errore) return r;
    }
    return {testo: `Premuto ${cmd.text}${volte > 1 ? " ×" + volte : ""}.`};
  }
  function scorri(cmd) {
    const passo = (Number(cmd.quanto) || 3) * 120;
    const dx = cmd.direzione === "left" ? -passo : cmd.direzione === "right" ? passo : 0;
    const dy = cmd.direzione === "up" ? -passo : cmd.direzione === "down" ? passo : 0;
    let el = null;
    if (cmd.target && Number.isFinite(cmd.target.x)) {
      el = document.elementFromPoint(cmd.target.x, cmd.target.y);
      while (el && el !== document.body && !(el.scrollHeight > el.clientHeight + 4 && /(auto|scroll)/.test(getComputedStyle(el).overflowY))) el = el.parentElement;
    }
    if (cmd.solo_controllo) {
      const x = cmd.target && Number.isFinite(cmd.target.x) ? cmd.target.x : Math.round(innerWidth / 2);
      const y = cmd.target && Number.isFinite(cmd.target.y) ? cmd.target.y : Math.round(innerHeight / 2);
      return {vero: {x, y, dx, dy}, testo: "Pagina scorsa."};
    }
    if (el && el !== document.body) el.scrollBy(dx, dy); else scrollBy(dx, dy);
    return {testo: `Pagina scorsa (${Math.round(scrollY)} px dall'alto).`};
  }
  function vaiA(cmd) {
    const b = bersaglio(cmd);
    if (b.errore) return b;
    b.el.scrollIntoView({block: "center"});
    return {testo: `In vista: ${descrivi(b.el)}.`};
  }
  function compila(cmd) {
    const b = bersaglio(cmd);
    if (b.errore) return b;
    const el = b.el, tag = el.tagName.toLowerCase(), tipo = (el.type || "").toLowerCase();
    if (protetto(el)) return {campo_protetto: true, descrizione: descrivi(el)};
    if (tag === "select") {
      const v = String(cmd.value);
      const o = [...el.options].find(x => x.value === v) || [...el.options].find(x => pulisci(x.text).toLowerCase() === pulisci(v).toLowerCase()) ||
                [...el.options].find(x => pulisci(x.text).toLowerCase().includes(pulisci(v).toLowerCase()));
      if (!o) return {errore: `Opzione "${taglia(v, 60)}" non trovata in ${descrivi(el)}.`};
      metti(el, o.value);
      return {testo: `Scelto "${taglia(o.text, 60)}" in ${descrivi(el)}.`};
    }
    if (["checkbox", "radio"].includes(tipo)) {
      const vuole = cmd.value === true || /^(true|si|sì|1|on|yes)$/i.test(String(cmd.value));
      if (vuole && !el.checked && pericolosoRiferito(el, cmd)) return {serve_conferma: {elemento: nome(el) || descrivi(el), contesto: contesto(el)}};
      if (el.checked !== vuole) el.click();
      return {testo: `${descrivi(el)} ${el.checked ? "spuntato" : "non spuntato"}.`};
    }
    if (!modificabile(el)) return {errore: `${descrivi(el)} non si può compilare.`};
    if (el.isContentEditable) { el.focus(); document.execCommand("selectAll"); document.execCommand("insertText", false, String(cmd.value)); }
    else { el.focus(); metti(el, String(cmd.value)); }
    return {testo: `Compilato ${descrivi(el)}.`};
  }

  /* ---------------------------------------------------------------- 1.4.3: file_upload
     I pezzi del file arrivano dal service worker (lib/jarvis.js caricaFile), poi il comando mette i file nel campo
     <input type=file> indicato (o quello dentro/vicino al pulsante «Seleziona dal computer», senza cliccarlo) con
     DataTransfer + input/change; se non c'è un campo, li «lascia cadere» sulla zona (dragenter/dragover/drop). */
  const pezzi = new Map();
  function pezzo(chiave, i, b64) {
    if (!/^c\d{1,4}_\d{1,2}$/.test(String(chiave))) return false;
    if (!pezzi.has(chiave)) pezzi.set(chiave, []);
    pezzi.get(chiave)[i] = String(b64 || "");
    return true;
  }
  function campoFile(el) {
    const tipoFile = x => x && x.tagName === "INPUT" && (x.type || "").toLowerCase() === "file";
    if (tipoFile(el)) return el;
    if (el.tagName === "LABEL" && tipoFile(el.control)) return el.control;
    const dentro = el.querySelector && el.querySelector("input[type=file]");
    if (dentro) return dentro;
    for (let x = el.parentElement, i = 0; x && i < 5; x = x.parentElement, i++) {
      const v = x.querySelectorAll("input[type=file]");
      if (v.length === 1) return v[0];
    }
    const tutti = document.querySelectorAll("input[type=file]");
    return tutti.length === 1 ? tutti[0] : null;
  }
  function daBase64(parti) {
    return parti.map(b => { const s = atob(b || ""); const u = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i); return u; });
  }
  function caricaFile(cmd) {
    const b = bersaglio(cmd);
    if (b.errore) return b;
    if (protetto(b.el)) return {campo_protetto: true, descrizione: descrivi(b.el)};
    const dt = new DataTransfer();
    for (const f of cmd.file || []) {
      const parti = pezzi.get(f.chiave);
      if (!parti || parti.length !== f.pezzi || parti.some(x => x == null)) return {errore: `Il file ${taglia(f.nome, 60)} non è arrivato tutto: riprova.`};
      dt.items.add(new File(daBase64(parti), String(f.nome || "file"), {type: String(f.tipo || "application/octet-stream")}));
      pezzi.delete(f.chiave);
    }
    const nomi = [...dt.files].map(x => x.name).join(", ");
    const inp = campoFile(b.el);
    if (inp) {
      inp.files = dt.files;
      inp.dispatchEvent(new Event("input", {bubbles: true, composed: true}));
      inp.dispatchEvent(new Event("change", {bubbles: true, composed: true}));
      return {testo: `Caricato ${nomi} in ${descrivi(inp)}.`};
    }
    for (const tipo of ["dragenter", "dragover", "drop"]) {
      const ev = new DragEvent(tipo, {bubbles: true, cancelable: true, composed: true, dataTransfer: dt});
      b.el.dispatchEvent(ev);
    }
    return {testo: `Ho lasciato ${nomi} sulla zona ${descrivi(b.el)} (non c'era un campo file): guarda se è stato preso.`};
  }

  /* ---------------------------------------------------------------- ingresso */
  function stato() {
    const campiProtetti = [...document.querySelectorAll("input")].filter(x => visibile(x) && protetto(x)).length;
    const t = pulisci((document.body || {}).innerText);
    return {url: location.href, titolo: document.title, protetti: campiProtetti,
            carica: !t || (t.length < 600 && /caricamento|\bloading\b|attendere|un attimo/i.test(t)) || [...document.querySelectorAll("[aria-busy=true]")].some(x => visibile(x) && inVista(x)),      // 1.4.8
            larghezza: innerWidth, altezza: innerHeight};
  }
  function esegui(cmd) {
    cmd = cmd || {};
    let r;
    try {
      switch (cmd.azione) {
        case "read_page": r = leggi(cmd); break;
        case "find": r = trova(cmd); break;
        case "get_page_text": r = testoPagina(); break;
        case "left_click": case "double_click": case "triple_click": case "hover": r = clic(cmd); break;
        case "type": r = scrivi(cmd); break;
        case "key": r = tasto(cmd); break;
        case "scroll": r = scorri(cmd); break;
        case "scroll_to": r = vaiA(cmd); break;
        case "form_input": r = compila(cmd); break;
        case "file_upload": r = caricaFile(cmd); break;
        case "stato": r = {testo: ""}; break;
        default: r = {errore: `Azione ${cmd.azione} non prevista nella pagina.`};
      }
    } catch (e) {
      r = {errore: "Errore nella pagina: " + taglia(e && e.message || e, 200)};
    }
    return {...stato(), ...r};
  }
  window.SkovoMani = {versione: 10, esegui, pezzo, protetto, pericoloso, acquisto, carrello, nome};
})();
