/* Jarvis usa il browser del salone (1.2.0): il "braccio" nel service worker (importScripts da background.js).

   Giro:
   1. 1.4.0: ACCESO DI DEFAULT ("Jarvis può usare il browser" si può spegnere dalle Impostazioni). Il permesso
      <all_urls> (serve a chrome.tabs.captureVisibleTab, cioè a fargli VEDERE la pagina) è tra gli host_permissions
      obbligatori: Chrome lo chiede una volta all'installazione. I siti su cui può agire li decide il salone in Studio;
   2. chiede a Skovo se c'è un compito (GET /api/studio/browser/attendi, attesa lunga fino a 20 s) ogni 30 secondi
      (chrome.alarms), anche senza Studio aperto, e subito quando Studio, aperto nello stesso Chrome, lo dice
      (ponte.js: "browser_via"). Spento o senza permesso: solo un "battito" (j=0, p=0/1, al massimo ogni 2 minuti) per
      far sapere a Skovo che l'estensione c'è e cosa manca; nessun compito preso;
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
  const ATTESA_MS = 2000, NAV_MAX_MS = 30000, LEGGIBILE_MS = 3000, LARGHEZZA = 1280, ALTEZZA = 900, MINI_LATO = 360, REGISTRO_MAX = 30;
  /* 1.4.3 (13/12 agente): file da caricare (foto e video di Studio) per file_upload: scaricati da Skovo (indirizzo
     firmato del compito) e passati alla pagina a pezzi (executeScript ha un limite per messaggio) */
  const CARICO_MAX = 200 * 1024 * 1024, PEZZO = 6 * 1024 * 1024, DOCUMENTO_RE = /^\/api\/studio\/browser\/documento\/[0-9a-f]{6,32}\/doc_\d{1,2}\?f=[0-9a-f]{20,64}$/;
  const BLOCCATI = /(^|[.-])(banca|banche|bank|banking|banco|bancoposta|poste|postepay|paypal|nexi|satispay|stripe|klarna|scalapay|intesasanpaolo|isybank|unicredit|bnl|fineco|mediolanum|bper|credem|hype|n26|revolut|widiba|webank|chebanca|mps|bancobpm|bpm|creval|carige|sella|credit-agricole|creditagricole|deutsche-bank|bancaditalia|amex|americanexpress|mastercard|visa|spid|agenziaentrate|inps|pagopa|hbank|homebanking|ibanking|wise|pay|nexipay|bbva|illimity|iccrea|hsbc|barclays|sumup|skrill|moneygram|westernunion|cartasi|mooney|bcc[a-z]*|ubibanca|bancaetica|bancagenerali|bancamediolanum|bancasella|bancaintesa|finecobank|posteitaliane|ilmiobanco|inbank)([.-]|$)|^ing\.[a-z]{2,3}$|(^|[.-])[a-z0-9]*(?:banca|bank|banking|postepay|paypal|homebank)[a-z0-9]*([.-]|$)/i;
  /* ondata 3 (come studio_browser.PERCORSI_ACQUISTO): indirizzi che comprano da soli, mai aperti */
  const ACQUISTO_URL = /(?:^|[/?&=._-])(?:buy-?now|buynow|1-?click|one-?click|place-?order|placeorder|acquista-?ora|compra-?ora|paga-?ora|pay-?now|submit-?order|confirm-?(?:order|payment)|conferma-?(?:pagamento|acquisto)|gp\/buy)(?:$|[/?&=._-])/i;
  const PAGINA = new Set(["read_page", "find", "get_page_text", "left_click", "double_click", "triple_click", "hover", "type", "key",
                          "scroll", "scroll_to", "form_input"]);
  const J = {lavoro: null, fermo: false, attendo: false, ultimaAttesa: "", finestre: [], si: false};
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
    // 1.4.0: "*" = il salone ha scelto in Studio «tutti i siti tranne banche e pagamenti» (le conferme restano)
    return (siti || []).some(s => s === "*" ? !/^(localhost|127\.0\.0\.1)$/.test(h) : h === s || h.endsWith("." + s));
  }
  /* 1.4.0: acceso di default (solo un «no» esplicito dalle Impostazioni lo spegne), ma serve il permesso di Chrome */
  async function permesso() {
    try { return await chrome.permissions.contains({origins: ["<all_urls>"]}); } catch (e) { return false; }
  }
  async function voluto() { return (await leggiL("jarvis_acceso", true)) !== false; }
  async function acceso() { return (await voluto()) && (await permesso()); }
  /* battito da spento: Skovo sa che l'estensione c'è (e se manca il permesso o Jarvis è spento), niente compiti */
  const BATTITO_MS = 120000;
  async function battito(ch, vuole, perm) {
    if (Date.now() - (J.battito || 0) < BATTITO_MS) return;
    J.battito = Date.now();
    try { await chiama(`${ch.origine}/api/studio/browser/attendi?k=${encodeURIComponent(ch.k)}&v=${encodeURIComponent(SKOVO.versione)}&t=0&j=${vuole ? 1 : 0}&p=${perm ? 1 : 0}`); }
    catch (e) {}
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
    const ch = await leggiL("chiave", null);
    const vuole = await voluto(), perm = await permesso();
    if (!vuole || !perm) {
      if (ch && SKOVO.origineAmmessa(ch.origine)) await battito(ch, vuole, perm);
      return !vuole ? {ok: false, errore: "Jarvis non è acceso in questo browser (Impostazioni dell'estensione)", permesso: perm}
        : {ok: false, errore: "Chrome non dà all'estensione il permesso di vedere i siti: icona Skovo → Consenti", permesso: false};
    }
    if (!ch || !SKOVO.origineAmmessa(ch.origine)) return {ok: false, errore: "Entra in Skovo una volta in questo browser: si collega da sola"};
    const ripresa = await leggiL("jarvis_lavoro", null);           // il service worker si era fermato a metà
    if (ripresa && ripresa.c && Date.now() - (ripresa.quando || 0) < 10 * 60e3) {
      lavora(ripresa.c, ripresa.origine, ripresa).catch(() => {});
      return {ok: true, ripreso: true};
    }
    if (ripresa) await scriviL({jarvis_lavoro: null});   /* ondata 3: un lavoro vecchio restava in memoria per sempre */
    J.attendo = true;
    try {
      const r = await chiama(`${ch.origine}/api/studio/browser/attendi?k=${encodeURIComponent(ch.k)}&v=${encodeURIComponent(SKOVO.versione)}&t=${subito ? 8 : 20}&j=1&p=1`);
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
  /* 1.4.1 (titolare 13/12): come Claude in Chrome, Jarvis lavora in una SCHEDA NUOVA del Chrome già aperto (gruppo
     «Jarvis»), non in un'altra finestra. Solo se non c'è nessuna finestra aperta ne apre una. */
  async function nelGruppo(L, id) {
    try {
      const g = await chrome.tabs.group(L.gruppo != null ? {tabIds: [id], groupId: L.gruppo} : {tabIds: [id], createProperties: {windowId: L.finestra}});
      if (L.gruppo == null) { L.gruppo = g; try { await chrome.tabGroups.update(g, {title: "Jarvis", color: "blue"}); } catch (e) {} }
    } catch (e) { L.gruppo = null; }
  }
  async function apriFinestra(L) {
    let w = null;
    try { if (chrome.windows.getLastFocused) w = await chrome.windows.getLastFocused({windowTypes: ["normal"]}); } catch (e) { w = null; }
    if (w && w.id != null && !w.incognito) {
      L.finestra = w.id;
      const t = await chrome.tabs.create({windowId: w.id, url: chrome.runtime.getURL("jarvis.html"), active: false});   // 1.4.2: non ti porta via dalla tua pagina
      L.schede = {"tab-1": t.id};
      L.gruppo = null;
      await nelGruppo(L, t.id);
    } else {
      w = await chrome.windows.create({url: chrome.runtime.getURL("jarvis.html"), focused: false, width: LARGHEZZA, height: ALTEZZA, type: "normal"});
      L.finestra = w.id;
      const t = (w.tabs && w.tabs[0]) || (await chrome.tabs.query({windowId: w.id}))[0];
      L.schede = {"tab-1": t.id};
    }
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
  /* 1.4.5: la scheda di Jarvis su cui lavorare. Se il titolare l'ha chiusa se ne usa un'altra SUA o se ne apre una nuova:
     prima, senza scheda, chrome.tabs.update(undefined) cambiava la pagina che il titolare stava guardando */
  async function schedaMia(L) {
    await schede(L);
    if (L.attiva) return L.schede[L.attiva];
    const t = await chrome.tabs.create({windowId: L.finestra, url: chrome.runtime.getURL("jarvis.html"), active: false});
    const k = "tab-" + (L.prossimo++);
    L.schede[k] = t.id; L.attiva = k;
    await nelGruppo(L, t.id);
    return t.id;
  }
  /* 1.4.5: un clic su un link «in una scheda nuova» apre la pagina lì: si segue quella (prima Jarvis restava sulla vecchia e
     ricliccava lo stesso link) */
  async function seguiNuove(L, da) {
    try {
      const mie = new Set(Object.values(L.schede));
      for (const t of await chrome.tabs.query({})) {
        if (t.openerTabId !== da || mie.has(t.id)) continue;
        const k = "tab-" + (L.prossimo++);
        L.schede[k] = t.id; L.attiva = k;
        await nelGruppo(L, t.id);
        await caricata(t.id);
      }
    } catch (e) {}
  }
  function caricata(id, ms) {
    return new Promise(ok => {
      let finito = false;
      const fine = () => { if (finito) return; finito = true; chrome.tabs.onUpdated.removeListener(senti); clearTimeout(t); setTimeout(ok, 350); };
      const senti = (tid, info) => { if (tid === id && info.status === "complete") fine(); };
      const t = setTimeout(fine, ms || NAV_MAX_MS);
      chrome.tabs.onUpdated.addListener(senti);
      /* 01/01: una pubblicità o una foto che non finisce mai teneva fermo Jarvis 30 secondi: dal momento in cui la pagina si può leggere aspetta al massimo LEGGIBILE_MS */
      (async () => {
        for (let pronta = 0; !finito;) {
          await dormi(300);
          try {
            const y = await chrome.tabs.get(id);
            const [r] = y.pendingUrl ? [] : await chrome.scripting.executeScript({target: {tabId: id}, injectImmediately: true, func: () => document.readyState !== "loading"});
            pronta = r && r.result ? pronta || Date.now() : 0;
          } catch (e) { pronta = 0; }
          if (pronta && Date.now() - pronta > LEGGIBILE_MS) fine();
        }
      })();
      chrome.tabs.get(id).then(x => { if (x.status === "complete") setTimeout(() => { chrome.tabs.get(id).then(y => { if (y.status === "complete") fine(); }, fine); }, 250); }, fine);
    });
  }
  /* 1.4.8: una pagina piantata non deve piantare Jarvis */
  const entro = (p, ms) => { let t; return Promise.race([p, new Promise((_, no) => { t = setTimeout(() => no(new Error("la pagina non risponde")), ms || 30000); })]).finally(() => clearTimeout(t)); };
  async function nellaPagina(id, cmd) {
    try { await entro(chrome.scripting.executeScript({target: {tabId: id}, files: ["lib/mani.js"]})); }
    catch (e) {
      if (/error page/i.test(String(e && e.message))) return {errore: "Il sito non si apre: non risponde o l'indirizzo è sbagliato."};
      throw e;
    }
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
    const [r] = await entro(chrome.scripting.executeScript({target: {tabId: id}, func: c => window.SkovoMani ? window.SkovoMani.esegui(c) : {errore: "pagina non pronta"}, args: [cmd]}));
    return (r && r.result) || {errore: "La pagina non ha risposto"};
  }

  /* ---------------------------------------------------------------- 1.4.0: clic e tasti VERI (chrome.debugger)
     Come Claude in Chrome: gli eventi li genera Chrome (Input.dispatchMouseEvent / dispatchKeyEvent / insertText), quindi
     sono "fidati" (isTrusted) come quelli di una persona. Solo nelle schede della finestra di Jarvis, attaccati al primo
     comando e staccati a fine compito e allo STOP. PRIMA dell'input, lib/mani.js fa tutti i controlli (solo_controllo):
     acquisti mai, campi protetti e carte mai, conferme prima di inviare/ordinare/pubblicare; se rifiuta, Chrome non riceve
     niente. Se l'attacco non riesce (altro debugger aperto, pagina di Chrome) si torna agli eventi simulati di mani.js.
     Mentre lavora Chrome mostra la barra «Skovo ha avviato il debug di questo browser»: è normale. */
  const VERI = new Set(["left_click", "double_click", "triple_click", "hover", "type", "key", "scroll"]);
  const attaccate = new Set();
  async function attacca(id) {
    if (attaccate.has(id)) return true;
    if (!chrome.debugger || (await leggiL("jarvis_clic_veri", true)) === false) return false;
    try { await chrome.debugger.attach({tabId: id}, "1.3"); attaccate.add(id); } catch (e) { return false; }
    try { await CDP(id, "Page.enable", {}); } catch (e) {}
    return true;
  }
  /* 1.4.8: le finestrelle del sito (alert, confirm) fermavano la pagina e Jarvis restava lì per sempre. Gli avvisi si chiudono e si
     riferiscono; a una domanda si dice «OK» solo con il sì del titolare, e mai se parla di soldi */
  const SOLDI = /acquist|compra|\bordin[ei]\b|pagament|\bpaga|offert|\bbid|\bbuy|purchase|\bpay|\border\b/i;
  try {
    chrome.debugger.onEvent.addListener((src, m, p) => {
      if (m !== "Page.javascriptDialogOpening" || !attaccate.has(src.tabId)) return;
      const testo = String(p.message || "").slice(0, 200), si = p.type === "alert" || p.type === "beforeunload" || (p.type === "confirm" && J.si && !SOLDI.test(testo));
      J.finestre.push({tipo: p.type, testo, si});
      CDP(src.tabId, "Page.handleJavaScriptDialog", {accept: si}).catch(() => {});
    });
  } catch (e) {}
  function conFinestre(r) {
    for (const f of J.finestre.splice(0)) {
      if (f.tipo === "confirm" && !f.si) r = SOLDI.test(f.testo) ? {acquisto_vietato: {elemento: f.testo}} : {serve_conferma: {elemento: f.testo, contesto: "", finestra: true}};
      else if (f.tipo === "prompt") r = {errore: `La pagina ha chiesto di scrivere in una sua finestra («${f.testo}») e l'ho chiusa.`};
      else if (f.tipo !== "beforeunload") r.testo = `${r.testo || ""} La pagina ha ${f.tipo === "alert" ? "mostrato l'avviso" : "chiesto, e ho detto OK,"} «${f.testo}».`.trim();
    }
    return r;
  }
  async function stacca() {
    for (const id of [...attaccate]) { try { await chrome.debugger.detach({tabId: id}); } catch (e) {} attaccate.delete(id); }
  }
  try { chrome.debugger.onDetach.addListener(src => attaccate.delete(src.tabId)); } catch (e) {}
  const CDP = (id, m, p) => chrome.debugger.sendCommand({tabId: id}, m, p);
  const CODICI = {Enter: 13, Tab: 9, Escape: 27, Backspace: 8, Delete: 46, ArrowUp: 38, ArrowDown: 40, ArrowLeft: 37, ArrowRight: 39,
                  PageDown: 34, PageUp: 33, Home: 36, End: 35, " ": 32};
  const NOMI_TASTI = {enter: "Enter", return: "Enter", tab: "Tab", escape: "Escape", esc: "Escape", backspace: "Backspace", delete: "Delete",
                      arrowup: "ArrowUp", arrowdown: "ArrowDown", arrowleft: "ArrowLeft", arrowright: "ArrowRight", up: "ArrowUp", down: "ArrowDown",
                      left: "ArrowLeft", right: "ArrowRight", pagedown: "PageDown", page_down: "PageDown", pageup: "PageUp", page_up: "PageUp",
                      home: "Home", end: "End", space: " "};
  async function tastoVero(id, combo) {
    const pezzi = combo.split("+").filter(Boolean), k = pezzi.pop() || "";
    const mod = pezzi.reduce((m, x) => m | ({alt: 1, ctrl: 2, control: 2, meta: 4, cmd: 4, shift: 8}[x.toLowerCase()] || 0), 0);
    const key = NOMI_TASTI[k.toLowerCase()] || k;
    const vk = CODICI[key] || (key.length === 1 ? key.toUpperCase().charCodeAt(0) : 0);
    const testo = key.length === 1 && !(mod & 6) ? key : undefined;
    await CDP(id, "Input.dispatchKeyEvent", {type: testo ? "keyDown" : "rawKeyDown", key, windowsVirtualKeyCode: vk, modifiers: mod, text: testo});
    await CDP(id, "Input.dispatchKeyEvent", {type: "keyUp", key, windowsVirtualKeyCode: vk, modifiers: mod});
  }
  async function inputVero(id, v, cmd) {
    if (v.testo != null) { await CDP(id, "Input.insertText", {text: v.testo}); return; }
    if (v.tasti) { for (let n = 0; n < v.volte; n++) for (const k of v.tasti) await tastoVero(id, k); return; }
    if (v.dx != null) { await CDP(id, "Input.dispatchMouseEvent", {type: "mouseWheel", x: v.x, y: v.y, deltaX: v.dx, deltaY: v.dy}); return; }
    await CDP(id, "Input.dispatchMouseEvent", {type: "mouseMoved", x: v.x, y: v.y});
    for (let i = 1; i <= v.volte; i++) {
      await CDP(id, "Input.dispatchMouseEvent", {type: "mousePressed", x: v.x, y: v.y, button: "left", clickCount: i});
      await CDP(id, "Input.dispatchMouseEvent", {type: "mouseReleased", x: v.x, y: v.y, button: "left", clickCount: i});
    }
  }
  /* il comando nella pagina: con i clic veri se si può (controlli prima), se no come prima (mani.js) */
  async function agisci(id, cmd) {
    if (VERI.has(cmd.azione) && await attacca(id)) {
      const r = await nellaPagina(id, {...cmd, solo_controllo: true});
      if (!r || !r.vero) { if (r && r.simulato) return nellaPagina(id, cmd); return r; }      // rifiutato: Chrome non riceve niente
      try { await inputVero(id, r.vero, cmd); const {vero, ...resto} = r; return {...resto, clic_veri: true}; }
      catch (e) { attaccate.delete(id); }                         // staccato a metà: si ripiega
    }
    return nellaPagina(id, cmd);
  }

  /* schermata della scheda attiva, alla misura della pagina (pixel CSS: i clic del modello arrivano in quei pixel) */
  /* 1.4.2 (titolare 13/12): Jarvis lavora in una scheda IN SECONDO PIANO e non porta mai la sua scheda davanti: il
     salone continua a usare Chrome. La schermata la fa Chrome stesso dalla scheda di Jarvis (chrome.debugger,
     Page.captureScreenshot), anche se non è quella che stai guardando. Senza debugger si fotografa solo se la scheda è
     già davanti; se no niente immagine (il modello usa read_page). */
  async function fotoScheda(L, id) {
    if (await attacca(id)) {
      try {
        const r = await CDP(id, "Page.captureScreenshot", {format: "jpeg", quality: 72, fromSurface: true});
        if (r && r.data) return "data:image/jpeg;base64," + r.data;
      } catch (e) {}
    }
    const t = await chrome.tabs.get(id);
    if (t.active) { try { return await chrome.tabs.captureVisibleTab(t.windowId, {format: "jpeg", quality: 72}); } catch (e) {} }
    return null;
  }
  async function scatto(L, lato) {
    const id = tabId(L, L.attiva);
    const url = await fotoScheda(L, id);
    if (!url) throw new Error("schermata non disponibile");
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

  /* ---------------------------------------------------------------- 1.4.3: file_upload
     Il file arriva SOLO da Skovo (indirizzo firmato del compito, stessa origine della chiave), mai dal disco del PC.
     Si scarica qui nel service worker, si passa alla pagina a pezzi (base64) e lib/mani.js lo mette nel campo file
     (DataTransfer + input/change) o lo «lascia cadere» sulla zona di caricamento. Nessun clic sul pulsante che apre la
     finestra dei file. */
  async function caricaFile(L, id, cmd) {
    const file = Array.isArray(cmd.file) ? cmd.file.slice(0, 10) : [];
    if (!file.length) return {errore: "Nessun file da caricare."};
    await chrome.scripting.executeScript({target: {tabId: id}, files: ["lib/mani.js"]});
    const pronti = [];
    for (let k = 0; k < file.length; k++) {
      const f = file[k], u = String(f.url || "");
      if (!DOCUMENTO_RE.test(u)) return {errore: "Indirizzo del file non valido."};
      let res;
      try { res = await fetch(L.origine + u, {credentials: "omit"}); } catch (e) { return {errore: "Non riesco a scaricare il file da Skovo."}; }
      if (!res.ok) return {errore: `Skovo non mi dà il file (${res.status}).`};
      const buf = new Uint8Array(await res.arrayBuffer());
      if (buf.length > CARICO_MAX) return {errore: "Il file è troppo grande da caricare dal browser (oltre 200 MB)."};
      const chiave = `c${cmd.passo || 0}_${k}`;
      let n = 0;
      for (let i = 0; i === 0 || i < buf.length; i += PEZZO) {
        const b64 = base64(buf.subarray(i, i + PEZZO));
        await chrome.scripting.executeScript({target: {tabId: id}, func: (c, j, b) => window.SkovoMani && window.SkovoMani.pezzo(c, j, b), args: [chiave, n, b64]});
        n++;
        if (buf.length === 0) break;
      }
      pronti.push({chiave, pezzi: n, nome: String(f.nome || "file").slice(0, 120), tipo: String(f.tipo || "application/octet-stream").slice(0, 100), byte: buf.length});
    }
    return nellaPagina(id, {azione: "file_upload", target: cmd.target, file: pronti});
  }

  /* ---------------------------------------------------------------- 1.4.6: salva_file (fatture da Aruba, PDF da AUTO1)
     Il documento che il pulsante scarica entra in Skovo invece di restare solo sul PC. Tre strade, nell'ordine: il file già aperto nella
     scheda, il link diretto, il clic con l'ascolto della risposta (Fetch di chrome.debugger) e dei file creati dalla pagina (blob).
     Il clic passa dagli stessi controlli di tutti gli altri (agisci): acquisti, offerte e campi protetti restano vietati. */
  const SALVA_MAX = 30 * 1024 * 1024, SALVA_ATTESA_MS = 20000;
  const TIPO_FILE = /application\/(?:pdf|zip|x-zip|x-zip-compressed|octet-stream|pkcs7-mime|x-pkcs7-mime|force-download|x-download)|binary\/octet-stream/i;
  function nomeFile(disp, url) {
    const m = /filename\*=(?:UTF-8'')?([^;]+)/i.exec(disp || "") || /filename="?([^";]+)"?/i.exec(disp || "");
    let n = m ? m[1] : "";
    try { n = decodeURIComponent(n || new URL(url).pathname.split("/").pop() || ""); } catch (e) {}
    return n.replace(/[\\/:*?"<>|]/g, "_").slice(0, 150) || "documento";
  }
  const daBase64 = b => Uint8Array.from(atob(b), c => c.charCodeAt(0));
  /* nella pagina: un indirizzo -> {nome, b64}; le pagine web non sono documenti */
  async function prendi(id, url) {
    const [r] = await chrome.scripting.executeScript({target: {tabId: id}, args: [url, SALVA_MAX], func: async (u, max) => {
      try {
        const x = await fetch(u, {credentials: "include"});
        const tipo = x.headers.get("content-type") || "", disp = x.headers.get("content-disposition") || "";
        if (!x.ok || (/text\/html|javascript|text\/css|json/i.test(tipo))) return null;
        const b = await x.blob();
        if (!b.size || b.size > max) return null;
        const d = await new Promise((ok, no) => { const f = new FileReader(); f.onload = () => ok(f.result); f.onerror = no; f.readAsDataURL(b); });
        return {disp, b64: String(d).split(",")[1] || ""};
      } catch (e) { return null; }
    }});
    return r && r.result && r.result.b64 ? {nome: nomeFile(r.result.disp, url), dati: daBase64(r.result.b64)} : null;
  }
  async function clicEAscolta(id, cmd) {
    const presi = [];
    if (!(await attacca(id))) return {r: {errore: "Per salvare i file serve il permesso ai clic veri di Jarvis."}, presi};
    const senti = async (src, m, p) => {
      if (src.tabId !== id || m !== "Fetch.requestPaused") return;
      try {
        const h = {}; (p.responseHeaders || []).forEach(x => { h[x.name.toLowerCase()] = x.value; });
        const tipo = h["content-type"] || "", disp = h["content-disposition"] || "";
        const file = p.responseStatusCode === 200 && (/attachment/i.test(disp) || TIPO_FILE.test(tipo)) && !/text\/html|javascript|text\/css|^image\/|^font\//i.test(tipo) && Number(h["content-length"] || 0) <= SALVA_MAX;
        if (file) {
          const c = await CDP(id, "Fetch.getResponseBody", {requestId: p.requestId});
          const dati = c.base64Encoded ? daBase64(c.body) : new TextEncoder().encode(c.body);
          if (dati.length && dati.length <= SALVA_MAX) presi.push({nome: nomeFile(disp, p.request.url), dati});
        }
      } catch (e) {}
      try { await CDP(id, "Fetch.continueRequest", {requestId: p.requestId}); } catch (e) {}
    };
    chrome.debugger.onEvent.addListener(senti);
    let r;
    try {
      /* i file che la pagina si costruisce da sola (base64 dentro una risposta JSON): si prendono quando li crea */
      await chrome.scripting.executeScript({target: {tabId: id}, world: "MAIN", func: () => {
        window.__skovoFile = [];
        if (window.__skovoCrea) return;
        window.__skovoCrea = URL.createObjectURL;
        URL.createObjectURL = function (b) { const u = window.__skovoCrea.call(URL, b); try { if (b instanceof Blob && b.size && window.__skovoFile) window.__skovoFile.push(b); } catch (e) {} return u; };
      }});
      await CDP(id, "Fetch.enable", {patterns: [{urlPattern: "*", requestStage: "Response"}]});
      r = await agisci(id, {...cmd, azione: "left_click"});
      if (r && (r.serve_conferma || r.acquisto_vietato || r.campo_protetto || r.errore)) return {r, presi: []};
      for (let t = 0; t < SALVA_ATTESA_MS && !presi.length && !J.fermo; t += 500) {
        await dormi(500);
        const [b] = await chrome.scripting.executeScript({target: {tabId: id}, world: "MAIN", args: [SALVA_MAX], func: async max => {
          const f = (window.__skovoFile || []).find(x => x.size <= max && !/^(?:image|audio|video)\/|javascript|html|css/i.test(x.type)); if (!f) return null;
          window.__skovoFile = [];
          return await new Promise(ok => { const l = new FileReader(); l.onload = () => ok({tipo: f.type, b64: String(l.result).split(",")[1] || ""}); l.onerror = () => ok(null); l.readAsDataURL(f); });
        }}).catch(() => [null]);
        if (b && b.result && b.result.b64 && !presi.length) presi.push({nome: "documento", dati: daBase64(b.result.b64)});
      }
    } finally {
      try { await CDP(id, "Fetch.disable"); } catch (e) {}
      chrome.debugger.onEvent.removeListener(senti);
      try { await chrome.scripting.executeScript({target: {tabId: id}, world: "MAIN", func: () => { if (window.__skovoCrea) { URL.createObjectURL = window.__skovoCrea; delete window.__skovoCrea; } delete window.__skovoFile; }}); } catch (e) {}
    }
    return {r, presi};
  }
  async function salvaFile(L, id, cmd) {
    let presi = [], r = {};
    if (!cmd.target) {
      const t = await chrome.tabs.get(id), f = await prendi(id, t.url);
      if (f) presi = [f];
      else return {errore: "In questa scheda non c'è un documento: indicami il pulsante o il link che lo scarica."};
    } else {
      const v = await nellaPagina(id, {...cmd, azione: "left_click", solo_controllo: true});      // gli stessi divieti di un clic, prima di tutto
      if (v.serve_conferma || v.acquisto_vietato || v.campo_protetto || v.errore) return v;
      const [a] = v.vero ? await chrome.scripting.executeScript({target: {tabId: id}, args: [v.vero.x, v.vero.y], func: (x, y) => {
        const l = (document.elementFromPoint(x, y) || document.body).closest("a[href]"); return l && /^https?:/.test(l.href) && l.href.split("#")[0] !== location.href.split("#")[0] ? l.href : null; }}) : [];
      const f = a && a.result && ammesso(a.result, L.c.siti) ? await prendi(id, a.result) : null;
      if (f) presi = [f];
      else { const x = await clicEAscolta(id, cmd); r = x.r || {}; presi = x.presi; }
      if (r.serve_conferma || r.acquisto_vietato || r.campo_protetto || r.errore) return r;
      if (!presi.length) {                                       // il documento si è aperto in una scheda nuova
        const prima = L.attiva; await seguiNuove(L, id);
        const n = tabId(L, L.attiva), t = L.attiva !== prima && await chrome.tabs.get(n).catch(() => null);
        if (t && ammesso(t.url, L.c.siti)) {
          const f = await prendi(id, t.url).catch(() => null) || await prendi(n, t.url).catch(() => null);
          if (f) { presi = [f]; await chrome.tabs.remove(n).catch(() => {}); delete L.schede[L.attiva]; L.attiva = prima; }
        }
      }
      if (!presi.length) return {errore: "Ho premuto ma non è arrivato nessun file. Guarda la pagina: forse chiede prima il formato o apre un menu."};
    }
    const testi = [];
    for (const f of presi.slice(0, 10)) {
      const res = await fetch(L.origine + "/api/studio/browser/file?" + new URLSearchParams({id: L.c.id, firma: L.c.firma, nome: f.nome}), {method: "POST", credentials: "omit", headers: {"Content-Type": "application/octet-stream"}, body: f.dati});
      const d = await res.json().catch(() => ({}));
      if (!res.ok || !d.ok) return {errore: "Skovo non ha salvato il file: " + (d.errore || d.error || res.status)};
      testi.push(d.testo);
    }
    return {testo: testi.join("\n")};
  }

  /* ---------------------------------------------------------------- un comando */
  async function esegui(L, cmd) {
    const a = cmd.azione;
    J.finestre = []; J.si = !!cmd.confermato;
    if (!(await finestraViva(L))) await apriFinestra(L);
    if (cmd.tab_id && L.schede[cmd.tab_id] && !["switch_tab", "close_tab"].includes(a)) L.attiva = cmd.tab_id;
    let id = await schedaMia(L);
    let r = {};
    if (a === "navigate" || a === "screenshot" || PAGINA.has(a)) await attacca(id);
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
      if (!r.sito_vietato && !r.serve_conferma && !r.acquisto_vietato) {
        await caricata(id); r.testo = "Pagina aperta.";
        const t = await chrome.tabs.get(id), s = ammesso(t.url, L.c.siti) ? await nellaPagina(id, {azione: "stato"}).catch(() => ({})) : {};
        if (s.errore) r = {errore: s.errore};
      }
    } else if (a === "new_tab") {
      const t = await chrome.tabs.create({windowId: L.finestra, url: chrome.runtime.getURL("jarvis.html"), active: false});
      if (L.gruppo != null) await nelGruppo(L, t.id);
      const k = "tab-" + (L.prossimo++); L.schede[k] = t.id; L.attiva = k; r.testo = `Scheda nuova ${k}.`;
    } else if (a === "switch_tab") {
      if (!L.schede[cmd.tab_id]) r.errore = `La scheda ${cmd.tab_id} non c'è.`;
      else { L.attiva = cmd.tab_id; r.testo = `Ora sono su ${cmd.tab_id}.`; }      // 1.4.2: cambia scheda senza portarla davanti
    } else if (a === "close_tab") {
      if (!L.schede[cmd.tab_id]) r.errore = `La scheda ${cmd.tab_id} non c'è.`;
      else if (Object.keys(L.schede).length < 2) r.errore = "È l'ultima scheda della finestra: non la chiudo.";
      else { await chrome.tabs.remove(L.schede[cmd.tab_id]).catch(() => {}); delete L.schede[cmd.tab_id]; r.testo = `Chiusa ${cmd.tab_id}.`; }
    } else if (a === "list_tabs") {
      r.testo = "Schede della finestra di Jarvis.";
    } else if (a === "wait") {
      await dormi(Math.max(0, Math.min(10, Number(cmd.duration) || 1)) * 1000); r.testo = "Aspettato.";
    } else if (a === "file_upload") {                            // 1.4.3: carica i file del compito nella pagina
      const t = await chrome.tabs.get(id);
      if (!ammesso(t.url, L.c.siti)) r = /^https?:/.test(t.url || "") ? {sito_vietato: true} : {errore: "La finestra è vuota: apri il sito con navigate."};
      else r = await caricaFile(L, id, cmd);
    } else if (a === "salva_file") {                             // 1.4.6
      const t = await chrome.tabs.get(id);
      r = ammesso(t.url, L.c.siti) ? await salvaFile(L, id, cmd) : /^https?:/.test(t.url || "") ? {sito_vietato: true} : {errore: "La finestra è vuota: apri il sito con navigate."};
    } else if (a === "screenshot" || PAGINA.has(a)) {
      const t = await chrome.tabs.get(id);
      if (!ammesso(t.url, L.c.siti)) {
        r = /^https?:/.test(t.url || "") ? {sito_vietato: true} : {errore: "La finestra è vuota: apri un sito consentito con navigate."};
      } else if (a === "screenshot") {
        const s = await nellaPagina(id, {azione: "stato"});
        L.vista = {w: s.larghezza, h: s.altezza};
        try { r.immagine = await scatto(L, 0); r.testo = `Schermata ${L.vista.w}x${L.vista.h}.`; }
        catch (e) { r = {errore: "Schermata non disponibile adesso: usa read_page o get_page_text."}; }
      } else {
        /* 1.4.8: «Caricamento…»: si aspetta qui, invece di far leggere al modello una pagina vuota */
        if (["read_page", "find", "get_page_text"].includes(a)) for (let k = 0; k < 10 && !J.fermo && (await nellaPagina(id, {azione: "stato"})).carica; k++) await dormi(700);
        r = await agisci(id, cmd);
        if (r.larghezza) L.vista = {w: r.larghezza, h: r.altezza};
        if (["left_click", "double_click", "triple_click", "key", "type", "form_input"].includes(a) && !r.serve_conferma && !r.acquisto_vietato && !r.campo_protetto) {
          await dormi(500);
          const t2 = await chrome.tabs.get(id);
          if (t2.status === "loading") await caricata(id);
          await seguiNuove(L, id);
        }
      }
    } else {
      r.errore = `Comando ${a} non previsto.`;
    }
    r = conFinestre(r);
    id = tabId(L, L.attiva);
    try { const t = await chrome.tabs.get(id); r.url = t.url; r.titolo = t.title; } catch (e) {}
    r.schede = await schede(L);
    if (r.url && /^https?:/.test(r.url) && ammesso(r.url, L.c.siti)) r.mini = await mini(L);
    return r;
  }

  /* 01/01: il titolare è entrato? La pagina chiedeva una password (o un codice) e, per due guardate di fila, non la chiede più */
  async function entrato(L) {
    try {
      const id = tabId(L, L.attiva), t = await chrome.tabs.get(id);
      if (t.status !== "complete" || !ammesso(t.url, L.c.siti)) return false;
      const s = await nellaPagina(id, {azione: "stato"});
      if (s.protetti) { L.chiedeva = true; L.libera = 0; return false; }
      return !!L.chiedeva && ++L.libera >= 2;
    } catch (e) { return false; }
  }
  /* la notifica «Serve te» porta alla scheda di Jarvis: da soli non la si trova */
  try {
    chrome.notifications.onClicked.addListener(async k => {
      const L = J.lavoro;
      if (!/^jarvis-/.test(k) || !L || !L.schede[L.attiva]) return;
      try { await chrome.tabs.update(L.schede[L.attiva], {active: true}); await chrome.windows.update(L.finestra, {focused: true}); } catch (e) {}
    });
  } catch (e) {}

  /* ---------------------------------------------------------------- il lavoro */
  async function lavora(c, origine, ripresa) {
    if (J.lavoro) return;
    const L = {c, origine, finestra: null, gruppo: null, schede: {}, prossimo: 1, attiva: null, vista: null};
    if (ripresa && ripresa.finestra != null) Object.assign(L, {finestra: ripresa.finestra, schede: ripresa.schede || {}, prossimo: ripresa.prossimo || 2, attiva: ripresa.attiva, gruppo: ripresa.gruppo ?? null});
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
        await scriviL({jarvis_lavoro: {c, origine, finestra: L.finestra, schede: L.schede, prossimo: L.prossimo, attiva: L.attiva, gruppo: L.gruppo ?? null, quando: Date.now()}});
        let r;
        try { r = await chiama(origine + c.ritorno, {id: c.id, firma: c.firma, ...invio}); }
        catch (e) { r = {ok: false, status: 0}; }
        /* 1.4.5: anche 502/503 (Skovo in pubblicazione) si riprovano, per un paio di minuti: prima il lavoro moriva lì */
        if (!r.ok && (r.status === 0 || r.status === 429 || r.status >= 500)) {
          if (++guasti > 14) { await nota("Skovo non risponde: mi fermo"); avvisa("Jarvis si è fermato", "Skovo non risponde: " + c.obiettivo); break; }
          await dormi(Math.min(10000, 2000 * guasti));
          continue;
        }
        guasti = 0;
        if (!r.ok) {
          await nota("Compito non più valido (" + r.status + ")");
          if (!J.fermo) avvisa("Jarvis si è fermato", "Skovo si è riavviato mentre lavoravo: se stavo solo guardando ricomincio da solo, se no controlla com'è rimasto. " + c.obiettivo);
          break;
        }
        const d = r.dati || {};
        if (d.fine) {
          const f = d.fine;
          await nota((f.testo || "Fine") + (f.esito ? ": " + f.esito : f.motivo ? ": " + f.motivo : ""));
          avvisa("Jarvis: " + (f.testo || "finito"), f.esito || f.motivo || c.obiettivo);
          break;
        }
        if (d.attesa && d.pausa != null) {                 // 1.4.3: pausa tra due messaggi (niente notifiche, niente «?»)
          badge("J");
          await statoPopup({id: c.id, obiettivo: c.obiettivo, adesso: "Pausa tra un messaggio e l'altro (" + d.pausa + " s)"});
          await dormi(ATTESA_MS);
          invio = {};
          continue;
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
          invio = d.tipo === "login" && await entrato(L) ? {entrato: true} : {};
          if (invio.entrato) L.chiedeva = false;
          continue;
        }
        if (d.comando) {
          badge("J");
          J.ultimaAttesa = "";
          await statoPopup({id: c.id, obiettivo: c.obiettivo, adesso: "Passo " + (d.comando.passo || "") + ": " + d.comando.azione});
          let ris;
          try { ris = await esegui(L, d.comando); }
          catch (e) { ris = {errore: "Non riuscito nel browser: " + String(e && e.message || e).slice(0, 200)}; }
          if (Number.isInteger(d.comando.passo)) ris.passo = d.comando.passo;   // 1.4.5: di quale comando è l'esito
          invio = {risultato: ris};
          continue;
        }
        await dormi(ATTESA_MS);
        invio = {};
      }
    } finally {
      await stacca();                                     // 1.4.0: niente debug fuori dal compito
      J.lavoro = null;
      badge("");
      await scriviL({jarvis_lavoro: null});
      await statoPopup(null);
      if (!J.fermo) setTimeout(() => { attendi(true).catch(() => {}); }, 800);        // 1.4.8: il prossimo in fila parte subito, non al giro dei 30 secondi
    }
  }

  /* STOP dal popup, dal riquadro FERMA nella pagina, da Studio nello stesso Chrome */
  async function ferma(da) {
    J.fermo = true;
    await stacca();                                       // 1.4.0: STOP = mani giù subito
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

  return {attendi, ferma, ammesso, host, ACQUISTO_URL, acceso, permesso, stato: () => ({lavoro: J.lavoro ? {id: J.lavoro.c.id, obiettivo: J.lavoro.c.obiettivo} : null}),
          _J: J, _esegui: esegui, _lavora: lavora, _attaccate: attaccate};
})();
