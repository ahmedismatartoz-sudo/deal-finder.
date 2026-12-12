/* Aggiorna il prezzo di un annuncio del commerciante (12/12), nella scheda aperta dal service worker sulla pagina di
   modifica (o sull'annuncio: allora si preme il suo comando "Modifica"). Si inietta a ogni caricamento della scheda;
   il passo a cui si è (apri / salvato) lo tiene il service worker, perché "Modifica" e "Salva" spesso cambiano pagina.

   1. Captcha, verifica anti-robot o pagina di accesso: STOP, "serve il tuo intervento" (mai aggirarli, mai credenziali).
   2. Campo prezzo (etichette e selettori di SKOVO.portali[p].prezzo, poi quello imparato dal commerciante): deve
      mostrare il prezzo di PRIMA (= annuncio giusto). Se mostra altro: STOP, intervento.
   3. Scrive il prezzo nuovo come una persona (motore.js), controlla che il campo l'abbia preso, preme "Salva" (solo le
      parole di "salva"; mai Pubblica, Elimina, pulsanti con prezzi o a pagamento).
   4. Verifica: messaggio di salvataggio e/o prezzo mostrato dal portale = prezzo nuovo. Se il portale mostra ancora il
      prezzo vecchio o un errore: esito "errore" (il gestionale riprova più tardi, poi "da fare a mano").
   Al service worker arriva solo: passo fatto, esito, motivo, prezzo visto. Nient'altro della pagina. */
"use strict";
(async function () {
  if (window.__skovoPrezzo) return;
  window.__skovoPrezzo = true;
  const M = window.SkovoMotore, R = window.SkovoRitmo;
  // MAI: pubblicare, togliere, pagare, promuovere (anche se il testo contiene "salva": "Salva e metti in evidenza")
  const MAI = /\b(pubblica\w*|inserisci|paga\w*|acquista|compra|promuovi|evidenza|evidenzia|sponsorizza|rinnova|elimina\w*|cancella\w*|disattiva|venduto|venduta|boost\w*|publish|delete|remove|veröffentlichen|löschen|bezahlen|kaufen|hervorheben|buy|pay)\b|€|\beur\b/i;
  const chiedi = msg => new Promise(ok => { try { chrome.runtime.sendMessage(msg, r => ok(chrome.runtime.lastError ? null : r)); } catch (e) { ok(null); } });

  const lav = await chiedi({tipo: "lavoro"});
  if (!lav || !lav.ok || lav.tipo !== "prezzo") { window.__skovoPrezzo = false; return; }
  const conf = SKOVO.portali[lav.portale] || {};
  const C = conf.prezzo, COMUNE = SKOVO.prezzo || {};
  let finito = false;
  const esito = (e, motivo, visto) => {
    if (finito) return null;
    finito = true;
    return chiedi({tipo: "prezzo_esito", esito: e, motivo: motivo || "", visto: visto == null ? null : visto});
  };
  if (!C) return esito("intervento", "portale senza istruzioni per il prezzo");
  const nuovo = Number(lav.prezzo), prima = lav.prezzo_prima == null ? null : Number(lav.prezzo_prima);
  const euro = n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ".") + " €";

  /* ---------- cosa c'è nella pagina ---------- */
  const testoEl = el => M.norm([el.innerText || el.textContent, el.value, el.getAttribute && el.getAttribute("aria-label"), el.title].filter(Boolean).join(" "));
  const corpo = () => (document.body && document.body.innerText || "").slice(0, 40000);
  function ostacolo() {
    const iframe = [...document.querySelectorAll("iframe")].some(f => /recaptcha|hcaptcha|captcha|challenges\.cloudflare|turnstile|arkoselabs|funcaptcha|datadome/i.test(f.src || ""));
    const box = [...document.querySelectorAll('.g-recaptcha, .h-captcha, [data-sitekey], [id*="captcha" i], [class*="captcha" i]')].some(M.visibile);
    if (iframe || box || (COMUNE.captcha || []).some(re => re.test(corpo()))) {
      return "il portale chiede una verifica anti-robot (captcha): risolvila tu nella scheda aperta, poi premi Riprova nel gestionale";
    }
    if (COMUNE.accesso_url && COMUNE.accesso_url.test(location.pathname)) return "non sei entrato nel portale: entra e poi premi Riprova nel gestionale";
    return null;
  }
  function fuori() {                    // pulsanti "Accedi" visibili e nessun segno di essere dentro
    const A = conf.accesso;
    if (!A) return false;
    const testi = [...document.querySelectorAll("a, button, [role=button], [role=menuitem]")].slice(0, 1500)
      .filter(M.visibile).map(el => M.norm(el.getAttribute("aria-label") || el.innerText || el.textContent)).filter(t => t && t.length < 40);
    const dentro = A.dentro.some(d => testi.some(t => t === d || t.startsWith(d)));
    return !dentro && A.fuori.some(f => testi.some(t => t === f || t.startsWith(f)));
  }
  function campoBuono(el) {
    if (!el || el.disabled || el.readOnly) return false;
    if (el.tagName === "INPUT") return ["", "text", "number", "tel", "search"].includes((el.getAttribute("type") || "").toLowerCase());
    return el.getAttribute("role") === "textbox" || el.isContentEditable;
  }
  function trovaCampo() {
    const el = M.trova({chiave: "prezzo", tipo: "testo", etichette: C.etichette, selettori: []}, null);
    if (campoBuono(el)) return el;
    for (const s of C.selettori || []) {
      try { const x = [...document.querySelectorAll(s)].find(y => M.visibile(y) && campoBuono(y)); if (x) return x; } catch (e) {}
    }
    if (lav.imparato) { try { const x = document.querySelector(lav.imparato); if (x && M.visibile(x) && campoBuono(x)) return x; } catch (e) {} }
    return null;
  }
  const valoreCampo = el => R.numeroDa(el.isContentEditable ? el.textContent : el.value);
  /* il pulsante visibile col testo giusto (prima nel riquadro di dialogo, poi nel modulo del campo, poi ovunque) */
  function bottone(parole, vicino) {
    const dialogo = [...document.querySelectorAll("[role=dialog], [role=alertdialog], dialog[open], [aria-modal=true]")].filter(M.visibile).pop();
    const zone = [dialogo, vicino && vicino.closest("form"), document].filter(Boolean);
    for (const dove of zone) {
      const tutti = [...dove.querySelectorAll("button, a, [role=button], input[type=button], input[type=submit]")]
        .filter(el => M.visibile(el) && !el.disabled && el.getAttribute("aria-disabled") !== "true" && !MAI.test(testoEl(el)));
      for (const modo of [0, 1]) {
        for (const p of parole || []) {
          const n = M.norm(p);
          const b = tutti.find(el => modo === 0 ? testoEl(el) === n : testoEl(el).startsWith(n + " "));
          if (b) return b;
        }
      }
    }
    return null;
  }
  function premi(el) {
    if (!el || MAI.test(testoEl(el))) return false;
    const o = {bubbles: true, cancelable: true, view: window};
    el.dispatchEvent(new PointerEvent("pointerdown", o)); el.dispatchEvent(new MouseEvent("mousedown", o));
    el.dispatchEvent(new PointerEvent("pointerup", o)); el.dispatchEvent(new MouseEvent("mouseup", o));
    el.click();
    return true;
  }
  /* prezzi mostrati dal portale (fuori dai campi del modulo) */
  function prezziMostrati() {
    const sel = [...(C.mostrato || []), '[itemprop="price"]'];
    const out = [];
    for (const s of sel) {
      let els = [];
      try { els = [...document.querySelectorAll(s)]; } catch (e) {}
      for (const el of els) {
        if (el.matches("input, select, textarea, label, button") || el.closest("form, label, button") || !M.visibile(el) && el.tagName !== "META") continue;
        const t = el.tagName === "META" ? el.getAttribute("content") : (el.innerText || el.textContent || "");
        if (!t || t.length > 200) continue;
        const tutti = R.prezziIn(t);
        if (tutti.length) out.push(...tutti);
        else if (/^\s*[\d.,\s]+\s*$/.test(t)) { const n = R.numeroDa(t); if (n !== null && n >= 100) out.push(n); }
      }
    }
    if (out.length) return out;
    // classi offuscate (es. Facebook): testi brevi che sono SOLO un prezzo in euro ("12.500 €", "€ 12.500,-")
    for (const el of document.querySelectorAll("span, strong, b, p, div, h2, h3")) {
      if (el.children.length || el.closest("form, label, button, [role=dialog]") || !M.visibile(el)) continue;
      const t = (el.textContent || "").trim();
      if (t.length < 30 && /^(€\s*)?\d[\d.\s]*(,\d{2}|,-)?\s*(€|eur)?$/i.test(t) && /€|eur/i.test(t)) out.push(...R.prezziIn(t));
    }
    return out;
  }
  function messaggi() {
    return [...document.querySelectorAll('[role=alert], [role=status], [aria-live], [class*="toast" i], [class*="alert" i], [class*="error" i], [class*="errore" i], [class*="success" i], [class*="notifica" i]')]
      .filter(M.visibile).map(el => (el.innerText || el.textContent || "").trim()).filter(Boolean).join(" \n ").slice(0, 3000);
  }
  /* dopo "Salva": {esito, motivo, visto} oppure null (non ancora deciso) */
  function verifica() {
    const o = ostacolo();
    if (o) return {esito: "intervento", motivo: o};
    const msg = messaggi();
    const successo = (C.salvato || []).some(re => re.test(msg) || re.test(corpo()));
    const campo = trovaCampo();
    const mostrati = prezziMostrati();
    if ((successo || !campo) && mostrati.includes(nuovo)) return {esito: "aggiornato", visto: nuovo};
    if (campo && successo && valoreCampo(campo) === nuovo) return {esito: "aggiornato", visto: nuovo};
    if (!campo && prima !== null && mostrati.includes(prima) && !mostrati.includes(nuovo)) {
      return {esito: "errore", motivo: `dopo il salvataggio il portale mostra ancora ${euro(prima)}`, visto: prima};
    }
    if (!successo && msg && (COMUNE.errori || []).some(re => re.test(msg))) {
      return {esito: "errore", motivo: "il portale ha risposto con un errore: " + msg.replace(/\s+/g, " ").slice(0, 120)};
    }
    return null;
  }
  async function verificaFinale() {
    const v = await M.attendi(verifica, 15000);
    if (v) return esito(v.esito, v.motivo, v.visto);
    const campo = trovaCampo();
    if (campo && valoreCampo(campo) === nuovo) return esito("errore", "il portale non ha confermato il salvataggio");
    return esito("errore", "dopo il salvataggio non vedo il prezzo nuovo: controlla l'annuncio");
  }

  try {
    await M.pausa(R.pausaBreve());
    if (lav.fase === "salvato") return await verificaFinale();     // la pagina è cambiata dopo "Salva"

    let o = ostacolo();
    if (o) return esito("intervento", o);
    let campo = await M.attendi(trovaCampo, 5000);
    if (!campo) {
      o = ostacolo();
      if (o) return esito("intervento", o);
      if (fuori()) return esito("intervento", "non sei entrato nel portale (vedo «Accedi»): entra e poi premi Riprova nel gestionale");
      if ((lav.passi || 0) >= 2) return esito("intervento", "non trovo il campo prezzo nella pagina di modifica: pagina diversa da quella attesa");
      const cmd = await M.attendi(() => bottone(C.comandi), 8000);
      if (!cmd) return esito("intervento", "non trovo «Modifica» nell'annuncio: pagina diversa da quella attesa");
      await chiedi({tipo: "prezzo_passo", fase: "modifica"});
      await M.pausa(R.pausaBreve());
      premi(cmd);
      campo = await M.attendi(trovaCampo, 12000);           // stessa pagina (riquadro) o, se cambia pagina, ci si riprova là
      if (!campo) {
        o = ostacolo();
        return esito("intervento", o || "dopo «Modifica» non compare il campo prezzo: pagina diversa da quella attesa");
      }
    }
    const attuale = valoreCampo(campo);
    if (attuale === null) return esito("intervento", "il campo prezzo è vuoto: controlla che sia l'annuncio giusto");
    if (attuale !== nuovo && prima !== null && attuale !== prima) {
      return esito("intervento", `il campo prezzo mostra ${euro(attuale)}, mi aspettavo ${euro(prima)}: controlla che sia l'annuncio giusto`);
    }
    await M.pausa(R.pausaBreve());
    if (attuale !== nuovo) {
      await M.compilaCampo({tipo: "testo"}, campo, String(nuovo), 3000);
      await M.pausa(300);
      if (valoreCampo(campo) !== nuovo) return esito("errore", "il campo prezzo non ha preso il valore nuovo");
    }
    await M.pausa(R.pausaBreve());
    const salva = bottone(C.salva, campo);
    if (!salva) return esito("intervento", "non trovo il pulsante «Salva» (forse il portale chiede di ripubblicare: fallo tu)");
    await chiedi({tipo: "prezzo_passo", fase: "salvato"});
    const dialoghi = () => [...document.querySelectorAll("[role=dialog], [role=alertdialog], dialog[open], [aria-modal=true]")].filter(M.visibile);
    const giaAperti = dialoghi();
    premi(salva);
    // eventuale conferma del portale ("Confermi le modifiche?") in un riquadro NUOVO, una volta sola (mai di nuovo "Salva")
    const conferma = await M.attendi(() => {
      const d = dialoghi().filter(x => !giaAperti.includes(x)).pop();
      if (!d) return null;
      const b = bottone(C.conferme);
      return b && b !== salva && d.contains(b) ? b : null;
    }, 2500);
    if (conferma) { await M.pausa(R.pausaBreve()); premi(conferma); }
    return await verificaFinale();
  } catch (e) {
    return esito("errore", "errore nella pagina");
  }
})();
