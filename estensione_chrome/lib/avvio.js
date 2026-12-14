/* Avvio del compilatore nella scheda di un portale: chiede al service worker il lavoro di questa scheda (scheda
   dell'auto, selettori imparati), compila con l'adattatore del portale, mostra il pannello, poi resta in ascolto:
   - se il modulo cambia (passo successivo, campi che arrivano dopo) ricompila i campi che mancano;
   - dopo il clic del commerciante su "Pubblica" riconosce la pagina di conferma e manda al gestionale il link
     dell'annuncio. Non legge nient'altro della pagina. */
"use strict";
(async function () {
  if (window.__skovoAvviato) return;
  window.__skovoAvviato = true;
  const M = window.SkovoMotore, P = window.SkovoPannello, I = window.SkovoImpara;

  const chiedi = msg => new Promise(ok => {
    try { chrome.runtime.sendMessage(msg, r => ok(chrome.runtime.lastError ? null : r)); } catch (e) { ok(null); }
  });
  const lav = await chiedi({tipo: "lavoro"});
  if (!lav || !lav.ok) { window.__skovoAvviato = false; return; }
  const portale = lav.portale, conf = SKOVO.portali[portale], A = (window.SkovoAdattatori || {})[portale];
  if (!A) return;
  // Se non è stato configurato un indirizzo personale, segui solo il link di vendita del portale.
  if (portale === "autoscout24" && location.pathname === "/" && !document.querySelector('[name="make"]')) {
    const link = [...document.querySelectorAll("a[href]")].find(a => {
      const u = new URL(a.href, location.href);
      return u.protocol === "https:" && /^(?:[a-z0-9-]+\.)*autoscout24\.(it|com)$/.test(u.hostname) &&
        u.pathname !== "/" && /^(?:inserisci (?:un )?annuncio|crea (?:un )?annuncio|vendi (?:la tua )?auto)$/i.test(a.innerText.trim());
    });
    if (link) {
      const key = "skovo.ins." + lav.scheda.auto_id;
      if (Date.now() - Number(sessionStorage.getItem(key) || 0) > 60000) {
        sessionStorage.setItem(key, String(Date.now()));
        location.assign(link.href); return;
      }
    }
    P.aggiorna({titolo: conf.nome, righe: [], avviso: "Apri Inserisci annuncio nella stessa scheda. Se richiesto, accedi al tuo account."});
    return;
  }
  const scheda = lav.scheda, imparati = {...lav.imparati};
  const fatti = {};                 // chiave -> elemento compilato
  let righe = [], inCorso = false, chiuso = false, pubblicato = !!lav.pubblicato;
  // Un solo clic per modulo completo, con il consenso già ricevuto in Studio.
  const daSola = lav.pubblica_da_sola === true;
  let premuto = false, inAttesa = false;
  async function pubblicaDaSola() {
    if (!daSola || pubblicato || chiuso || premuto || inAttesa || inCorso) return false;
    if (!righe.length || righe.some(r => r.esito !== "ok")) return false;
    inAttesa = true;
    await M.pausa(1200);
    inAttesa = false;
    if (pubblicato || chiuso || premuto || inCorso || righe.some(r => r.esito !== "ok")) return false;
    if (Object.values(fatti).some(el => !el.isConnected || (el.validity && !el.validity.valid))) return false;
    if (document.querySelector('[aria-busy="true"], [role=progressbar]:not([aria-valuenow="100"])')) return false;
    const el = M.pulsantePubblica();
    if (!el) return false;
    if (el.form && !el.form.checkValidity()) return false;
    premuto = true;
    P.aggiorna({titolo: conf.nome, righe, avviso: "Premo io «Pubblica»: hai già detto sì in Studio."});
    const ok = M.clicPubblica(el);
    if (!ok) premuto = false;
    return ok;
  }

  M.attivaBlocco();

  /* foto: scaricate dal service worker (dal server di Skovo) e trasformate in File, una volta sola */
  let fotoFile = null;
  async function foto() {
    if (fotoFile) return fotoFile;
    const complete = [];
    async function scarica(i) {
      for (let tentativo = 0; tentativo < 2; tentativo++) {
        const r = await chiedi({tipo: "foto", indice: i});
        if (!r || !r.ok || !r.dati) continue;
        try {
          const bin = atob(r.dati), b = new Uint8Array(bin.length);
          for (let j = 0; j < bin.length; j++) b[j] = bin.charCodeAt(j);
          if (b.length) return new File([b], r.nome || (i + 1) + ".jpg", {type: r.tipo || "image/jpeg"});
        } catch (_) {}
      }
      return null;
    }
    for (let i = 0; i < scheda.foto.length; i += 2) {
      const lotto = await Promise.all(scheda.foto.slice(i, i + 2).map((_, j) => scarica(i + j)));
      if (lotto.some(f => !f)) return [];
      complete.push(...lotto);
    }
    fotoFile = complete;
    return fotoFile;
  }

  async function valore(campo) {
    if (campo.tipo === "foto") return (scheda.foto || []).length ? foto() : null;
    try { return campo.valore(scheda); } catch (e) { return null; }
  }

  async function compila(attesa) {
    if (inCorso || chiuso || pubblicato) return;
    inCorso = true;
    try {
      if (A.prima) { try { await A.prima(M, scheda); } catch (e) {} }
      const nuove = [];
      for (const campo of A.campi) {
        const v = await valore(campo);
        const vuoto = v == null || v === "" || (Array.isArray(v) && !v.length) || (Array.isArray(v) && v.every(x => x == null || x === ""));
        if (vuoto) {
          if (!campo.facoltativo) nuove.push({chiave: campo.chiave, nome: campo.nome, esito: "vuoto", nota: "manca nella scheda del gestionale"});
          continue;
        }
        if (fatti[campo.chiave] && fatti[campo.chiave].isConnected) { nuove.push({chiave: campo.chiave, nome: campo.nome, esito: "ok"}); continue; }
        // i campi che arrivano dopo (es. Modello dopo Marca) si aspettano finché sono attivi
        const cerca = () => { const e = M.trova(campo, imparati[campo.chiave]); return e && !(campo.aspetta && e.disabled) ? e : null; };
        const el = campo.facoltativo && !campo.aspetta ? cerca() : campo.aspetta || attesa ? await M.attendi(cerca, campo.aspetta ? Math.max(attesa, 6000) : attesa) : cerca();
        let ok = false;
        if (el) { try { ok = await M.compilaCampo(campo, el, v, campo.aspetta ? 8000 : Math.max(attesa, 1500)); } catch (e) { ok = false; } }
        if (ok && el.validity && !el.validity.valid) ok = false;
        if (ok) fatti[campo.chiave] = el;
        if (ok || !campo.facoltativo) nuove.push({chiave: campo.chiave, nome: campo.nome, esito: ok ? "ok" : "no",
          nota: ok ? "" : el ? "trovato ma non compilato: controllalo" : "non trovato nella pagina"});
      }
      if (portale === "autoscout24" && fatti.immatricolazione && !M.trova(A.campi.find(c => c.chiave === "anno"), imparati.anno)) {
        const i = nuove.findIndex(r => r.chiave === "anno" && r.esito === "no");
        if (i !== -1) nuove.splice(i, 1);
      }
      righe = nuove;
      const mancanti = righe.filter(r => r.esito !== "ok").map(r => r.nome);
      P.aggiorna({titolo: conf.nome, righe});
      chiedi({tipo: "esito", conteggi: {compilati: righe.filter(r => r.esito === "ok").length, totale: righe.length}, mancanti});
    } finally { inCorso = false; }
  }

  /* ---------- pagina di conferma: dopo il clic del commerciante ---------- */
  function linkAnnuncio() {
    const buono = u => conf.annuncio.some(re => re.test(u)) ||
      SKOVO.origini_prova.includes(new URL(u, location.href).hostname) && /\/(annuncio|item|details)\/\d+/i.test(u);   // pagine finte delle prove
    if (buono(location.href)) return location.href;
    const a = [...document.querySelectorAll("a[href]")].map(a => a.href).find(buono);
    return a || null;
  }
  function confermata() {
    if (conf.conferma.url.some(re => re.test(location.href))) return true;
    const t = (document.body && document.body.innerText || "").slice(0, 20000);
    return conf.conferma.testo.some(re => re.test(t));
  }
  async function controllaConferma() {
    if (pubblicato || chiuso || !confermata()) return false;
    const url = linkAnnuncio();
    const r = await chiedi({tipo: "pubblicato", url});
    pubblicato = !!(r && r.ok);
    P.aggiorna({titolo: conf.nome, righe, classe: pubblicato ? "fatto" : "err",
      avviso: pubblicato ? `Pubblicato ✓ ${url ? "Il link dell'annuncio è salvato nel gestionale." : "Segnato nel gestionale (link non trovato: aggiungilo dal gestionale)."}`
                         : `Annuncio pubblicato, ma non sono riuscito a dirlo al gestionale (${(r && r.errore) || "errore"}): segnalo tu dal gestionale.`});
    return true;
  }

  /* ---------- accesso al portale: solo sì/no ---------- */
  if (window.SkovoAccesso) window.SkovoAccesso.controlla(portale);

  /* ---------- pannello ---------- */
  P.su("chiudi", () => { chiuso = true; P.togli(); chiedi({tipo: "fine"}); });
  P.su("ricompila", () => { for (const k in fatti) delete fatti[k]; compila(1500); });
  P.su("impara", async chiave => {
    const campo = A.campi.find(c => c.chiave === chiave);
    if (!campo) return;
    const scelto = await I.scegli(campo.nome);
    if (!scelto) return;
    imparati[chiave] = scelto.selettore;
    await chiedi({tipo: "impara", portale, chiave, selettore: scelto.selettore});
    delete fatti[chiave];
    compila(1500);
  });

  if (await controllaConferma()) return;
  P.aggiorna({titolo: conf.nome, righe: [], avviso: "Compilo il modulo…"});
  await compila(A.attesa || 2500);
  P.aggiorna({avviso: "", classe: ""});
  await pubblicaDaSola();
  if (await controllaConferma()) return;

  /* il modulo cambia (passi successivi, campi che arrivano dopo): si ricompila quello che manca, per 15 minuti */
  let t = null;
  const fineAscolto = Date.now() + 15 * 60e3;
  const obs = new MutationObserver(muta => {
    if (Date.now() > fineAscolto) { obs.disconnect(); return; }
    if (muta.every(m => m.target.closest && m.target.closest("skovo-pannello, skovo-impara"))) return;
    clearTimeout(t);
    t = setTimeout(async () => {
      if (await controllaConferma()) return;
      if (!premuto && (righe.some(r => r.esito === "no") || Object.values(fatti).some(el => !el.isConnected))) await compila(0);
      await pubblicaDaSola();
    }, 900);
  });
  obs.observe(document.body || document.documentElement, {childList: true, subtree: true});
  // le app a pagina unica cambiano indirizzo senza ricaricare
  let ultimo = location.href;
  setInterval(() => { if (location.href !== ultimo) { ultimo = location.href; controllaConferma(); } }, 1000);
})();
