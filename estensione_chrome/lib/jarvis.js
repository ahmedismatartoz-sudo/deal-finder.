/* Jarvis usa il browser del salone (1.2.0): il "braccio" nel service worker (importScripts da background.js).

   Giro:
   1. acceso solo se il salone l'ha attivato dalle Impostazioni dell'estensione ("Jarvis può usare il browser", che
      chiede a Chrome il permesso facoltativo <all_urls>: serve a chrome.tabs.captureVisibleTab, cioè a fargli VEDERE
      la pagina; i siti su cui può agire li decide comunque il salone in Studio);
   2. chiede a Skovo se c'è un compito (GET /api/studio/browser/attendi, attesa lunga fino a 20 s) ogni 30 secondi
      (chrome.alarms) e subito quando Studio, aperto nello stesso Chrome, lo dice (ponte.js: "browser_via");
   3. apre una FINESTRA SUA (non tocca le schede del titolare) e da lì: POST /api/studio/browser/passo con l'esito
      dell'ultimo comando -> il prossimo comando (navigate, screenshot, clic, scrivi, ...) -> lo esegue -> e così via;
   4. "attesa" (conferma o login del titolare): aspetta e richiede ogni 2 secondi; "fine": si ferma, notifica, la
      finestra resta aperta per guardare il risultato.
   PALETTI anche qui (oltre a quelli del server e di lib/mani.js): solo http/https, solo i siti consentiti dal salone
   (rimandati da Skovo con il compito, ricontrollati dopo ogni reindirizzamento), mai banche e pagamenti, indirizzi
   "delicati" solo dopo il sì, STOP sempre: popup, riquadro "FERMA" in ogni pagina della finestra, Studio. I compiti
   automatici mai dalle 22 alle 8. */
"use strict";
var SkovoJarvis = (function () {
  const ATTESA_MS = 2000, NAV_MAX_MS = 30000, LARGHEZZA = 1280, ALTEZZA = 900, MINI_LATO = 360, REGISTRO_MAX = 30;
  const BLOCCATI = /(^|[.-])(banca|banche|bank|banking|banco|bancoposta|poste|postepay|paypal|nexi|satispay|stripe|klarna|scalapay|intesasanpaolo|isybank|unicredit|bnl|fineco|mediolanum|bper|credem|hype|n26|revolut|widiba|webank|chebanca|mps|bancobpm|bpm|creval|carige|sella|credit-agricole|creditagricole|deutsche-bank|bancaditalia|amex|americanexpress|mastercard|visa|spid|agenziaentrate|inps|pagopa|hbank|homebanking|ibanking|wise|pay|nexipay|ubibanca|bancaetica|bancagenerali|bancamediolanum|bancasella|bancaintesa|finecobank|posteitaliane|ilmiobanco|inbank)([.-]|$)|^ing\.[a-z]{2,3}$|(^|[.-])[a-z0-9]*(?:banca|bank|banking|postepay|paypal|homebank)[a-z0-9]*([.-]|$)/i;
  /* ondata 3 (come studio_browser.PERCORSI_ACQUISTO): indirizzi che comprano da soli, mai aperti */
  const ACQUISTO_URL = /(?:^|[/?&=._-])(?:buy-?now|buynow|1-?click|one-?click|place-?order|placeorder|acquista-?ora|compra-?ora|paga-?ora|pay-?now|submit-?order|confirm-?(?:order|payment)|conferma-?(?:pagamento|acquisto)|gp\/buy)(?:$|[/?&=._-])/i;
  const PAGINA = new Set(["read_page", "find", "get_page_text", "left_click", "double_click", "triple_click", "hover", "type", "key",
                          "scroll", "scroll_to", "form_input"]);
  const J = {lavoro: null, fermo: false, attendo: false, ultimaAttesa: ""};
  const dormi = ms => new Promise(r => setTimeout(r, ms));

  /* ---------------------------------------------------------------- memoria e stato per il popup */
  async function leggiL(k, vuoto) { try { const r = await chrome.storage.local.get(k); return r[k] ?? vuoto; } catch (e) { return vuoto; } }
  async function scriviL(o) { try { await chrome.storage.local.set(o); } catch (e) {} }
  async function nota(testo) {
    const reg = await leggiL("jarvis_registro", []);
    reg.unshift({t: Date.now(), testo: String(testo || "").slice(0, 200)});
    await scriviL({jarvis_registro: reg.slice(0, REGISTRO_MAX)});
  }
  async function statoPopup(o) { await scriviL({jarvis_stato: o ? {...o, quando: Date.now()} : null}); }
  function badge(t) {
    try { chrome.action.setBadgeText({text: t || ""}); if (t) chrome.action.setBadgeBackgroundColor({color: t === "?" ? "#c27c0e" : "#b3261e"}); } catch (e) {}
  }
  function avvisa(titolo, testo) {
    try { chrome.notifications.create("jarvis-" + Date.now(), {type: "basic", iconUrl: "icone/128.png", title: String(titolo).slice(0, 120),
                                                              message: String(testo || "").slice(0, 250), priority: 2}); } catch (e) {}
  }

  /* ---------------------------------------------------------------- regole */
  function host(u) {
    try { const x = new URL(String(u)); if (!["http:", "https:"].includes(x.protocol)) return null; return x.hostname.toLowerCase().replace(/^www\./, ""); }
    catch (e) { return null; }
  }
  function ammesso(u, siti) {
    const h = host(u);
    if (!h || BLOCCATI.test(h)) return false;
    return (siti || []).some(s => h === s || h.endsWith("." + s));
  }
  async function acceso() {
    if ((await leggiL("jarvis_acceso", false)) !== true) return false;
    try { return await chrome.permissions.contains({origins: ["<all_urls>"]}); } catch (e) { return false; }
  }

  /* ---------------------------------------------------------------- Skovo */
  async function chiama(url, corpo) {
    const res = await fetch(url, corpo ? {method: "POST", credentials: "omit", headers: {"Content-Type": "application/json"}, body: JSON.stringify(corpo)}
                                       : {credentials: "omit"});
    let dati = {};
    try { dati = await res.json(); } catch (e) {}
    return {ok: res.ok, status: res.status, dati};
  }

  /* attesa di un compito: dall'allarme (ogni 30 s) o subito da Studio aperto nello stesso Chrome */
  async function attendi(subito) {
    if (J.lavoro || J.attendo) return {ok: true, occupato: !!J.lavoro};
    if (!(await acceso())) return {ok: false, errore: "Jarvis non è acceso in questo browser (Impostazioni dell'estensione)"};
    const ch = await leggiL("chiave", null);
    if (!ch || !SKOVO.origineAmmessa(ch.origine)) return {ok: false, errore: "Apri Studio una volta in questo browser"};
    const ripresa = await leggiL("jarvis_lavoro", null);           // il service worker si era fermato a metà
    if (ripresa && ripresa.c && Date.now() - (ripresa.quando || 0) < 10 * 60e3) {
      lavora(ripresa.c, ripresa.origine, ripresa).catch(() => {});
      return {ok: true, ripreso: true};
    }
    if (ripresa) await scriviL({jarvis_lavoro: null});   /* ondata 3: un lavoro vecchio restava in memoria per sempre */
    J.attendo = true;
    try {
      const r = await chiama(`${ch.origine}/api/studio/browser/attendi?k=${encodeURIComponent(ch.k)}&v=${encodeURIComponent(SKOVO.versione)}&t=${subito ? 8 : 20}`);
      const c = r.ok && r.dati && r.dati.compito;
      if (c && /^[0-9a-f]{6,32}$/.test(String(c.id)) && typeof c.firma === "string" && Array.isArray(c.siti)) {
        J.attendo = false;
        lavora({id: String(c.id), firma: c.firma, obiettivo: String(c.obiettivo || "").slice(0, 600), siti: c.siti.map(String).slice(0, 60),
                automatico: !!c.automatico, ritorno: "/api/studio/browser/passo"}, ch.origine).catch(() => {});
        return {ok: true, preso: true};
      }
      return {ok: true, preso: false};
    } catch (e) {
      return {ok: false, errore: "Skovo non risponde"};
    } finally { J.attendo = false; }
  }

  /* ---------------------------------------------------------------- finestra e schede di Jarvis */
  function tabId(L, id) { return L.schede[id]; }
  function nomeTab(L, chromeId) { return Object.keys(L.schede).find(k => L.schede[k] === chromeId); }
  async function apriFinestra(L) {
    const w = await chrome.windows.create({url: chrome.runtime.getURL("jarvis.html"), focused: false, width: LARGHEZZA, height: ALTEZZA, type: "normal"});
    L.finestra = w.id;
    const t = (w.tabs && w.tabs[0]) || (await chrome.tabs.query({windowId: w.id}))[0];
    L.schede = {"tab-1": t.id};
    L.prossimo = 2;
    L.attiva = "tab-1";
  }
  async function finestraViva(L) {
    if (L.finestra == null) return false;
    try { await chrome.windows.get(L.finestra); return true; } catch (e) { return false; }
  }
  async function schede(L) {
    const out = [];
    for (const [k, id] of Object.entries(L.schede)) {
      try { const t = await chrome.tabs.get(id); out.push({tab_id: k, title: t.title || "", url: t.url || "", active: k === L.attiva}); }
      catch (e) { delete L.schede[k]; }
    }
    if (!L.schede[L.attiva]) L.attiva = Object.keys(L.schede)[0] || null;
    out.forEach(x => { x.active = x.tab_id === L.attiva; });
    return out;
  }
  function caricata(id, ms) {
    return new Promise(ok => {
      let finito = false;
      const fine = () => { if (finito) return; finito = true; chrome.tabs.onUpdated.removeListener(senti); clearTimeout(t); setTimeout(ok, 350); };
      const senti = (tid, info) => { if (tid === id && info.status === "complete") fine(); };
      const t = setTimeout(fine, ms || NAV_MAX_MS);
      chrome.tabs.onUpdated.addListener(senti);
      chrome.tabs.get(id).then(x => { if (x.status === "complete") setTimeout(() => { chrome.tabs.get(id).then(y => { if (y.status === "complete") fine(); }, fine); }, 250); }, fine);
    });
  }
  async function nellaPagina(id, cmd) {
    await chrome.scripting.executeScript({target: {tabId: id}, files: ["lib/mani.js"]});
    try {
      await chrome.scripting.executeScript({target: {tabId: id}, func: () => {
        if (document.getElementById("skovo-jarvis-ferma")) return;
        const b = document.createElement("button");
        b.id = "skovo-jarvis-ferma"; b.setAttribute("data-skovo-jarvis", "1"); b.type = "button";
        b.textContent = "■ FERMA JARVIS";
        b.style.cssText = "position:fixed;left:12px;bottom:12px;z-index:2147483647;background:#b3261e;color:#fff;border:0;border-radius:999px;" +
          "padding:10px 16px;font:700 14px/1 system-ui,sans-serif;box-shadow:0 2px 10px rgba(0,0,0,.3);cursor:pointer";
        b.addEventListener("click", e => { e.stopPropagation(); b.textContent = "Fermato"; try { chrome.runtime.sendMessage({tipo: "jarvis_stop", da: "pagina"}); } catch (x) {} });
        document.documentElement.appendChild(b);
      }});
    } catch (e) {}
    const [r] = await chrome.scripting.executeScript({target: {tabId: id}, func: c => window.SkovoMani ? window.SkovoMani.esegui(c) : {errore: "pagina non pronta"}, args: [cmd]});
    return (r && r.result) || {errore: "La pagina non ha risposto"};
  }

  /* schermata della scheda attiva, alla misura della pagina (pixel CSS: i clic del modello arrivano in quei pixel) */
  async function scatto(L, lato) {
    const id = tabId(L, L.attiva);
    const t = await chrome.tabs.get(id);
    if (!t.active) { await chrome.tabs.update(id, {active: true}); await dormi(150); }
    const url = await chrome.tabs.captureVisibleTab(L.finestra, {format: "jpeg", quality: 72});
    const bmp = await createImageBitmap(await (await fetch(url)).blob());
    let w = L.vista && L.vista.w || bmp.width, h = L.vista && L.vista.h || bmp.height;
    if (lato) { const k = Math.min(1, lato / Math.max(w, h)); w = Math.round(w * k); h = Math.round(h * k); }
    const k2 = Math.min(1, 1568 / Math.max(w, h)); w = Math.round(w * k2); h = Math.round(h * k2);
    const c = new OffscreenCanvas(w, h);
    c.getContext("2d").drawImage(bmp, 0, 0, w, h);
    const blob = await c.convertToBlob({type: "image/jpeg", quality: lato ? 0.6 : 0.75});
    return base64(await blob.arrayBuffer());
  }
  async function mini(L) { try { return await scatto(L, MINI_LATO); } catch (e) { return null; } }

  /* ---------------------------------------------------------------- un comando */
  async function esegui(L, cmd) {
    const a = cmd.azione;
    if (!(await finestraViva(L))) await apriFinestra(L);
    if (cmd.tab_id && L.schede[cmd.tab_id] && !["switch_tab", "close_tab"].includes(a)) L.attiva = cmd.tab_id;
    let id = tabId(L, L.attiva);
    let r = {};
    if (a === "navigate") {
      const u = String(cmd.url || "");
      if (u === "back") await chrome.tabs.goBack(id).catch(() => {});
      else if (u === "forward") await chrome.tabs.goForward(id).catch(() => {});
      else if (u === "reload") await chrome.tabs.reload(id);
      else if (!ammesso(u, L.c.siti)) r = {sito_vietato: true, url: u};
      else if (ACQUISTO_URL.test((() => { try { const x = new URL(u); return x.pathname + "?" + x.search; } catch (e) { return u; } })()))
        r = {acquisto_vietato: {elemento: u.slice(0, 120)}};
      else if (cmd.delicato && !cmd.confermato) r = {serve_conferma: {elemento: u}};
      else await chrome.tabs.update(id, {url: u});
      if (!r.sito_vietato && !r.serve_conferma && !r.acquisto_vietato) { await caricata(id); r.testo = "Pagina aperta."; }
    } else if (a === "new_tab") {
      const t = await chrome.tabs.create({windowId: L.finestra, url: chrome.runtime.getURL("jarvis.html"), active: true});
      const k = "tab-" + (L.prossimo++); L.schede[k] = t.id; L.attiva = k; r.testo = `Scheda nuova ${k}.`;
    } else if (a === "switch_tab") {
      if (!L.schede[cmd.tab_id]) r.errore = `La scheda ${cmd.tab_id} non c'è.`;
      else { L.attiva = cmd.tab_id; await chrome.tabs.update(L.schede[cmd.tab_id], {active: true}); r.testo = `Ora sono su ${cmd.tab_id}.`; }
    } else if (a === "close_tab") {
      if (!L.schede[cmd.tab_id]) r.errore = `La scheda ${cmd.tab_id} non c'è.`;
      else if (Object.keys(L.schede).length < 2) r.errore = "È l'ultima scheda della finestra: non la chiudo.";
      else { await chrome.tabs.remove(L.schede[cmd.tab_id]).catch(() => {}); delete L.schede[cmd.tab_id]; r.testo = `Chiusa ${cmd.tab_id}.`; }
    } else if (a === "list_tabs") {
      r.testo = "Schede della finestra di Jarvis.";
    } else if (a === "wait") {
      await dormi(Math.max(0, Math.min(10, Number(cmd.duration) || 1)) * 1000); r.testo = "Aspettato.";
    } else if (a === "screenshot" || PAGINA.has(a)) {
      const t = await chrome.tabs.get(id);
      if (!ammesso(t.url, L.c.siti)) {
        r = /^https?:/.test(t.url || "") ? {sito_vietato: true} : {errore: "La finestra è vuota: apri un sito consentito con navigate."};
      } else if (a === "screenshot") {
        const s = await nellaPagina(id, {azione: "stato"});
        L.vista = {w: s.larghezza, h: s.altezza};
        r.immagine = await scatto(L, 0);
        r.testo = `Schermata ${L.vista.w}x${L.vista.h}.`;
      } else {
        r = await nellaPagina(id, cmd);
        if (r.larghezza) L.vista = {w: r.larghezza, h: r.altezza};
        if (["left_click", "double_click", "triple_click", "key", "type", "form_input"].includes(a) && !r.serve_conferma && !r.acquisto_vietato && !r.campo_protetto) {
          await dormi(500);
          const t2 = await chrome.tabs.get(id);
          if (t2.status === "loading") await caricata(id);
        }
      }
    } else {
      r.errore = `Comando ${a} non previsto.`;
    }
    id = tabId(L, L.attiva);
    try { const t = await chrome.tabs.get(id); r.url = t.url; r.titolo = t.title; } catch (e) {}
    r.schede = await schede(L);
    if (r.url && /^https?:/.test(r.url) && ammesso(r.url, L.c.siti)) r.mini = await mini(L);
    return r;
  }

  /* ---------------------------------------------------------------- il lavoro */
  async function lavora(c, origine, ripresa) {
    if (J.lavoro) return;
    const L = {c, origine, finestra: null, schede: {}, prossimo: 1, attiva: null, vista: null};
    if (ripresa && ripresa.finestra != null) Object.assign(L, {finestra: ripresa.finestra, schede: ripresa.schede || {}, prossimo: ripresa.prossimo || 2, attiva: ripresa.attiva});
    J.lavoro = L; J.fermo = false; J.ultimaAttesa = "";
    badge("J");
    await statoPopup({id: c.id, obiettivo: c.obiettivo, adesso: "Comincio…"});
    if (!ripresa) await nota("Inizio: " + c.obiettivo);
    let invio = ripresa ? {ripreso: true} : {};
    let guasti = 0;
    try {
      if (!(await finestraViva(L))) await apriFinestra(L);
      for (;;) {
        if (J.fermo) invio = {fermato: true};
        if (c.automatico && !self.SkovoRitmo.oraAmmessa(new Date())) invio = {fermato: true};
        await scriviL({jarvis_lavoro: {c, origine, finestra: L.finestra, schede: L.schede, prossimo: L.prossimo, attiva: L.attiva, quando: Date.now()}});
        let r;
        try { r = await chiama(origine + c.ritorno, {id: c.id, firma: c.firma, ...invio}); }
        catch (e) { if (++guasti > 5) { await nota("Skovo non risponde: mi fermo"); break; } await dormi(2000 * guasti); continue; }
        guasti = 0;
        if (!r.ok) { await nota("Compito non più valido (" + r.status + ")"); break; }
        const d = r.dati || {};
        if (d.fine) {
          const f = d.fine;
          await nota((f.testo || "Fine") + (f.esito ? ": " + f.esito : f.motivo ? ": " + f.motivo : ""));
          avvisa("Jarvis: " + (f.testo || "finito"), f.esito || f.motivo || c.obiettivo);
          break;
        }
        if (d.attesa) {
          badge("?");
          const chiave = d.attesa + ":" + (d.riassunto || d.domanda || "");
          if (d.attesa !== "occupato" && chiave !== J.ultimaAttesa) {
            J.ultimaAttesa = chiave;
            await statoPopup({id: c.id, obiettivo: c.obiettivo, adesso: d.attesa === "conferma" ? "Aspetto il tuo sì in Studio: " + (d.riassunto || "") : "Serve te: " + (d.domanda || "")});
            avvisa(d.attesa === "conferma" ? "Jarvis aspetta il tuo sì" : "Jarvis ha bisogno di te", (d.riassunto || d.domanda || "") + " (rispondi in Studio)");
          }
          await dormi(ATTESA_MS);
          invio = {};
          continue;
        }
        if (d.comando) {
          badge("J");
          J.ultimaAttesa = "";
          await statoPopup({id: c.id, obiettivo: c.obiettivo, adesso: "Passo " + (d.comando.passo || "") + ": " + d.comando.azione});
          let ris;
          try { ris = await esegui(L, d.comando); }
          catch (e) { ris = {errore: "Non riuscito nel browser: " + String(e && e.message || e).slice(0, 200)}; }
          invio = {risultato: ris};
          continue;
        }
        await dormi(ATTESA_MS);
        invio = {};
      }
    } finally {
      J.lavoro = null;
      badge("");
      await scriviL({jarvis_lavoro: null});
      await statoPopup(null);
    }
  }

  /* STOP dal popup, dal riquadro FERMA nella pagina, da Studio nello stesso Chrome */
  async function ferma(da) {
    J.fermo = true;
    await nota("STOP premuto (" + (da || "estensione") + ")");
    const L = J.lavoro;
    const ch = await leggiL("chiave", null);
    try {
      if (L) await chiama(L.origine + "/api/studio/browser/stop", {id: L.c.id, firma: L.c.firma});
      else if (ch && SKOVO.origineAmmessa(ch.origine)) await chiama(ch.origine + "/api/studio/browser/stop", {k: ch.k});
    } catch (e) {}
    await scriviL({jarvis_lavoro: null});
    return {ok: true};
  }

  return {attendi, ferma, ammesso, host, ACQUISTO_URL, stato: () => ({lavoro: J.lavoro ? {id: J.lavoro.c.id, obiettivo: J.lavoro.c.obiettivo} : null}),
          _J: J, _esegui: esegui, _lavora: lavora};
})();
