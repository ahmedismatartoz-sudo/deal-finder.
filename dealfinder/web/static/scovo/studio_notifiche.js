/* Skovo Studio, modulo notifiche (studio_notifiche.py): sezione "Notifiche" della pagina.
   - registra il service worker /studio-sw.js (scope /studio) e iscrive QUESTO telefono alle notifiche (Web Push);
   - sceglie quali notifiche ricevere, mostra i telefoni iscritti e i promemoria in programma;
   - spiega come installare Studio (iPhone: serve la schermata Home; Android: Chrome);
   - tocco su una notifica: /studio?vai=agenda&avviso=12 apre la sezione giusta (anche con la pagina già aperta). */
"use strict";
(function () {
  const St = window.Studio;
  if (!St) return;
  const {api, esc, toast, mem, S, $} = St;
  const L = x => Array.isArray(x) ? x : [];
  const ua = navigator.userAgent || "";
  const iOS = /iPad|iPhone|iPod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const android = /Android/i.test(ua);
  const installata = () => (window.matchMedia && matchMedia("(display-mode: standalone)").matches) || navigator.standalone === true;
  const supporta = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  const N = {stato: null, sub: null, reg: null};

  function dispositivo() {
    if (/iPhone/.test(ua)) return "iPhone";
    if (/iPad/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1)) return "iPad";
    if (android) return "Android";
    if (/Macintosh/.test(ua)) return "Mac";
    if (/Windows/.test(ua)) return "Windows";
    return "Computer";
  }
  function chiaveByte(b64) {
    const s = String(b64 || "").replace(/-/g, "+").replace(/_/g, "/");
    const bin = atob(s + "=".repeat((4 - s.length % 4) % 4));
    return Uint8Array.from(bin, c => c.charCodeAt(0));
  }
  const uguali = (a, b) => { if (!a || !b) return false; const x = new Uint8Array(a), y = new Uint8Array(b);
    return x.length === y.length && x.every((v, i) => v === y[i]); };

  /* ---------- service worker ---------- */
  async function registra() {
    if (!("serviceWorker" in navigator)) return null;
    try { N.reg = await navigator.serviceWorker.register("/studio-sw.js", {scope: "/studio"}); }
    catch (e) { N.reg = null; }
    return N.reg;
  }
  async function iscrizione() {
    if (!supporta()) return null;
    const reg = N.reg || await registra();
    if (!reg) return null;
    try { N.sub = await reg.pushManager.getSubscription(); } catch (e) { N.sub = null; }
    return N.sub;
  }
  async function mandaIscrizione(sub) {
    const j = sub.toJSON();
    return api("/api/studio/notifiche/iscrivi", {body: {endpoint: j.endpoint, p256dh: j.keys && j.keys.p256dh,
                                                       auth: j.keys && j.keys.auth, dispositivo: dispositivo()}});
  }
  async function attiva() {
    if (!supporta()) return toast(iOS && !installata() ? "Su iPhone prima aggiungi Studio alla schermata Home" : "Questo browser non ha le notifiche");
    const st = N.stato || await leggiStato();
    /* ondata4-telefoni: chiave del server (VAPID) mancante: frase chiara, niente richiesta di permesso inutile */
    if (!st.configurate || !st.chiave_pubblica) return toast("Le notifiche sul telefono non sono ancora accese per il salone: i promemoria arrivano comunque qui nella pagina", "errore");
    let perm;
    try { perm = await Notification.requestPermission(); }              /* subito, dentro il tocco (iPhone lo vuole) */
    catch (e) { perm = Notification.permission; }
    if (perm !== "granted") { toast(perm === "denied" ? "Notifiche bloccate: riattivale dalle impostazioni del telefono (passi qui sotto)"
                                                      : "Non hai detto «Consenti»: tocca di nuovo quando vuoi", "errore"); return rendi(); }
    const reg = N.reg || await registra();
    if (!reg) return toast("Non riesco ad attivare le notifiche su questo browser", "errore");
    let sub;
    try {
      await navigator.serviceWorker.ready;
      sub = await reg.pushManager.getSubscription();
      const chiave = chiaveByte(st.chiave_pubblica);
      if (sub && !uguali(sub.options && sub.options.applicationServerKey, chiave)) { try { await sub.unsubscribe(); } catch (e) {} sub = null; }
      if (!sub) sub = await reg.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: chiave});
    } catch (e) {                                                       /* ondata4-telefoni: mai «AbortError: push service error» */
      return toast(navigator.onLine === false ? "Sei senza connessione: attiva le notifiche quando torna la rete"
        : "Il telefono non è riuscito ad attivare le notifiche: riprova tra poco", "errore");
    }
    await mandaIscrizione(sub);
    N.sub = sub;
    toast("Notifiche attive su questo telefono");
    return rendi(true);
  }
  async function disattiva() {
    const sub = N.sub || await iscrizione();
    if (sub) {
      try { await api("/api/studio/notifiche/disiscrivi", {body: {endpoint: sub.endpoint}}); } catch (e) {}
      try { await sub.unsubscribe(); } catch (e) {}
    }
    N.sub = null; toast("Notifiche spente su questo telefono"); return rendi(true);
  }
  /* all'apertura: se questo telefono è già iscritto, il server lo sa (e la chiave è quella giusta) */
  async function riallinea() {
    try {
      if (!supporta() || Notification.permission !== "granted") return;
      const sub = await iscrizione(); if (!sub) return;
      const st = await leggiStato(); if (!st.configurate || !st.chiave_pubblica) return;
      if (!uguali(sub.options && sub.options.applicationServerKey, chiaveByte(st.chiave_pubblica))) {
        await sub.unsubscribe(); N.sub = null;
        const reg = N.reg || await registra(); if (!reg) return;
        N.sub = await reg.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: chiaveByte(st.chiave_pubblica)});
      }
      await mandaIscrizione(N.sub);
    } catch (e) {}
  }

  /* ---------- tocco sulla notifica: la sezione giusta ---------- */
  function vai(url, subito) {
    let p;
    try { p = new URL(url, location.origin).searchParams; } catch (e) { return; }
    /* 26/12 «Il punto di Jarvis» toccato, o il suo tasto «Parla con Jarvis»: risponde il Jarvis nuovo, a chi ce l'ha */
    if (p.get("parla") === "1" && window.StudioJarvis2 && window.StudioJarvis2.apri(window.StudioJarvis2.OGGI)) return;
    const tab = p.get("vai"), avviso = Number(p.get("avviso"));
    if (tab && /^[a-z_]{1,30}$/.test(tab)) {
      if (subito) mem.set("studio.tab", tab);                            /* pagina che parte: la sezione la sceglie avvio() (studio.js) */
      else { try { if ($("st-dlg") && $("st-dlg").open) St.chiudi(); } catch (e) {}     /* 26/12: la sezione si apriva sotto la finestra o la chat */
        St.vaiA(tab); }
    }
    if (avviso) mostraAvviso(avviso, 0);
  }
  function mostraAvviso(id, giri) {
    const a = L(S.avvisi).find(x => x && Number(x.id) === id);
    if (a) return St.bolla("🔔 " + (a.titolo || "") + (a.testo ? " — " + a.testo : ""), "avviso");
    if (giri < 15) setTimeout(() => mostraAvviso(id, giri + 1), 700);
  }
  const qui = new URLSearchParams(location.search);
  if (qui.get("vai") || qui.get("avviso")) {
    const u = location.href;
    try { history.replaceState(history.state, "", "/studio"); } catch (e) {}
    vai(u, true);                                                      /* prima che la pagina scelga la sezione */
  }
  if ("serviceWorker" in navigator) navigator.serviceWorker.addEventListener("message", e => {
    if (e.data && e.data.studio === "apri") vai(e.data.url, false);
  });

  /* ---------- sezione Notifiche ---------- */
  async function leggiStato() {
    N.stato = (await api("/api/studio/notifiche")) || {};
    return N.stato;
  }
  function istruzioni() {
    return `<details class="st-det"${iOS && !installata() ? " open" : ""}><summary><b>iPhone</b> (iOS 16.4 o più nuovo)</summary><ol>
        <li>Apri questa pagina con <b>Safari</b>.</li>
        <li>Tocca <b>Condividi</b> (il quadrato con la freccia) e poi <b>Aggiungi alla schermata Home</b>.</li>
        <li>Apri <b>Studio</b> dall'icona nuova sulla schermata Home (non da Safari).</li>
        <li>Vai in <b>Notifiche</b> e tocca <b>Attiva notifiche su questo telefono</b>, poi <b>Consenti</b>.</li></ol></details>
      <details class="st-det"${android ? " open" : ""}><summary><b>Android</b></summary><ol>
        <li>Apri questa pagina con <b>Chrome</b>.</li>
        <li>Tocca <b>Attiva notifiche su questo telefono</b> e poi <b>Consenti</b>.</li>
        <li>Per averla come un'app: menu <b>⋮</b> → <b>Installa app</b> (o <b>Aggiungi a schermata Home</b>).</li></ol></details>
      <p class="st-vuoto">Se hai detto «Non consentire» per sbaglio: iPhone → Impostazioni → Notifiche → Studio; Android → tieni premuto
        sull'icona di Studio (o lucchetto nella barra di Chrome) → Notifiche → Consenti.</p>`;
  }
  function boxTelefono(st) {
    /* ondata4-telefoni: chiavi VAPID mancanti sul server: detto senza parole tecniche */
    if (!st.configurate) return `<p>Le notifiche sul telefono non sono ancora accese per il salone: le attiva chi ha installato Studio. Intanto i promemoria arrivano comunque qui nella pagina.</p>`;
    if (iOS && !installata()) return `<p>Su iPhone le notifiche arrivano solo se Studio è sulla <b>schermata Home</b>: segui i passi qui sotto.</p>`;
    if (!supporta()) return `<p>Questo browser non riceve notifiche: usa Chrome su Android o Safari (dalla schermata Home) su iPhone.</p>`;
    if (Notification.permission === "denied") return `<p>Le notifiche per Studio sono bloccate su questo telefono: riattivale dalle impostazioni (vedi sotto).</p>`;
    if (N.sub) return `<p class="st-ok">✓ Attive su questo telefono.</p><div class="st-azioni">
        <button class="st-btn leggero" data-notif="prova">Manda una prova</button>
        <button class="st-btn leggero" data-notif="spegni">Disattiva su questo telefono</button></div>`;
    return `<p>Ti avviso io sul telefono: promemoria all'ora esatta, appuntamenti tra poco, auto con buon margine, contatti da richiamare.</p>
      <div class="st-azioni"><button class="st-btn" data-notif="attiva">🔔 Attiva notifiche su questo telefono</button></div>`;
  }
  async function render() {
    const [st] = await Promise.all([leggiStato(), iscrizione()]);
    const tipi = st.tipi || {}, nomi = st.nomi_tipi || {};
    const tel = L(st.telefoni), pr = L((await api("/api/studio/notifiche/promemoria") || {}).promemoria);
    return `<div class="st-card"><h2>Notifiche su questo telefono</h2>${boxTelefono(st)}</div>
      <div class="st-card"><h2>Cosa ricevere</h2>
        ${Object.keys(nomi).map(k => `<label class="st-riga st-scelta"><span class="t"><b>${esc(nomi[k])}</b></span>
          <input type="checkbox" data-notif-tipo="${esc(k)}"${tipi[k] !== false ? " checked" : ""}></label>`).join("")}
        <label class="st-campo">Auto trovate: notifica da questo guadagno in su (€)
          <input type="number" min="0" step="500" inputmode="numeric" id="st-notif-margine" value="${esc(st.margine_min ?? 3000)}"></label>
        <p class="st-vuoto">Di notte, ${esc(st.silenzio || "dalle 22 alle 8")}.</p></div>
      <div class="st-card"><h2>Promemoria</h2>
        ${pr.length ? pr.map(p => `<div class="st-riga"><div class="t"><b>${esc(p.testo)}</b><small>${esc(p.ripeti || p.quando_frase || p.quando)}</small></div>
          <div class="n"><button class="st-btn pic leggero" data-notif-prom-via="${esc(p.id)}">Togli</button></div></div>`).join("")
          : '<p class="st-vuoto">Nessun promemoria. Di\' «ricordami alle 17 di chiamare Rossi».</p>'}
        <form class="st-form" id="st-notif-prom"><label class="st-campo largo">Cosa<input name="testo" required maxlength="500" placeholder="Chiamare il carrozziere"></label>
          <label class="st-campo largo">Quando<input name="quando" required maxlength="80" placeholder="alle 17 · tra 20 minuti · ogni lunedì alle 9"></label>
          <div class="st-campo st-tasti"><button class="st-btn" type="submit">Ricordamelo</button></div></form></div>
      <div class="st-card"><h2>Telefoni iscritti</h2>
        ${tel.length ? tel.map(t => `<div class="st-riga"><div class="t"><b>${esc(t.dispositivo || "Telefono")}</b>
          <small>${t.ultimo_ok ? "ultima notifica " + esc(String(t.ultimo_ok).slice(0, 16).replace("T", " ")) : "nessuna notifica ancora"}</small></div>
          <div class="n"><button class="st-btn pic leggero" data-notif-tel-via="${esc(t.id)}">Togli</button></div></div>`).join("")
          : '<p class="st-vuoto">Nessun telefono iscritto.</p>'}</div>
      <div class="st-card"><h2>Installa Studio sul telefono</h2>${istruzioni()}</div>`;
  }
  async function rendi(ricarica) { if (S.tab === "notifiche") return St.rendiTab(); if (ricarica) N.stato = null; }

  document.addEventListener("click", async e => {
    const t = e.target.closest("[data-notif], [data-notif-prom-via], [data-notif-tel-via]");
    if (!t) return;
    try {
      const d = t.dataset;
      if (d.notif === "attiva") return await attiva();
      if (d.notif === "spegni") return await disattiva();
      if (d.notif === "prova") { const o = (await api("/api/studio/notifiche/prova", {body: {}})) || {};
        return toast(o.inviate ? "Prova mandata: guarda il telefono" : "Il telefono non ha risposto: riattiva le notifiche"); }
      if (d.notifPromVia) { await api("/api/studio/notifiche/promemoria/" + encodeURIComponent(d.notifPromVia), {method: "DELETE"});
        toast("Promemoria tolto"); return rendi(); }
      if (d.notifTelVia) { await api("/api/studio/notifiche/disiscrivi", {body: {id: Number(d.notifTelVia)}});
        const sub = N.sub; if (sub) { const st = await leggiStato(); if (!L(st.telefoni).length) { try { await sub.unsubscribe(); } catch (x) {} N.sub = null; } }
        toast("Telefono tolto"); return rendi(); }
    } catch (err) { toast(err && err.umano ? err.message : "Qualcosa non ha funzionato: riprova", "errore"); }   /* ondata4-telefoni */
  });
  document.addEventListener("change", async e => {
    const t = e.target;
    try {
      if (t.dataset && t.dataset.notifTipo) {
        await api("/api/studio/notifiche/impostazioni", {body: {[t.dataset.notifTipo]: t.checked}}); toast("Salvato");
      } else if (t.id === "st-notif-margine") {
        await api("/api/studio/notifiche/impostazioni", {body: {margine_min: Number(t.value) || 0}}); toast("Salvato");
      }
    } catch (err) { toast(err.message); }
  });
  document.addEventListener("submit", async e => {
    if (e.target.id !== "st-notif-prom") return;
    e.preventDefault();
    const f = new FormData(e.target);
    try {
      const o = (await api("/api/studio/notifiche/promemoria", {body: {testo: f.get("testo"), quando: f.get("quando")}})) || {};
      toast(o.ok ? "Te lo ricordo " + (o.ripeti || o.quando_frase || o.quando) : (o.errore || "Non salvato"));
      rendi();
    } catch (err) { toast(err.message); }
  });

  const stile = document.createElement("style");
  stile.textContent = ".st-det{margin:8px 0}.st-det summary{cursor:pointer;padding:6px 0}.st-det ol{margin:6px 0 10px;padding-left:22px}"
    + ".st-det li{margin:4px 0}.st-ok{color:var(--good);font-weight:600}.st-scelta{cursor:pointer}"
    + ".st-scelta input{width:22px;height:22px;flex:none}";
  document.head.appendChild(stile);
  St.registraTab("notifiche", "Notifiche", render);
  registra().then(() => setTimeout(riallinea, 1500));
})();
