/* Skovo Studio: service worker delle notifiche (servito come /studio-sw.js, scope /studio).
   - push: mostra la notifica (titolo, testo) cifrata dal server con Web Push (RFC 8291); su iPhone e Android ogni push
     deve diventare una notifica visibile, quindi anche un messaggio vuoto ne mostra una;
   - tocco: apre Studio sulla cosa giusta (/studio?vai=agenda&avviso=12), riusando la finestra già aperta;
   - iscrizione cambiata dal browser: la rinnova sul server (che la accetta solo se conosce già la vecchia).
   Niente cache: Studio va sempre in rete (i dati sono del salone, cambiano di continuo). Unica eccezione (ondata4-telefoni):
   se si apre Studio dall'icona SENZA rete, invece della pagina d'errore del telefono arriva una pagina scritta qui sotto
   («Sei senza connessione», riprova da sola quando torna la rete). Niente viene salvato: una versione nuova del server
   arriva sempre alla prima apertura con la rete, mai bloccati su quella vecchia. */
"use strict";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil((async () => {
  /* la pagina parte insieme al service worker (niente attesa in più all'apertura dall'icona) */
  try { if (self.registration.navigationPreload) await self.registration.navigationPreload.enable(); } catch (err) {}
  await self.clients.claim();
})()));

/* ondata4-telefoni: pagina senza rete (nessuna cache, scritta qui) */
const SENZA_RETE = `<!doctype html><html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#16181b"><title>Studio · senza connessione</title>
<style>:root{color-scheme:light dark}body{margin:0;min-height:100vh;min-height:100dvh;display:grid;place-items:center;
font:17px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:#eeece7;color:#1b1d20;
padding:max(24px,env(safe-area-inset-top)) max(24px,env(safe-area-inset-right)) max(24px,env(safe-area-inset-bottom)) max(24px,env(safe-area-inset-left));box-sizing:border-box}
@media (prefers-color-scheme:dark){body{background:#16181b;color:#ebe9e4}.b{background:#e8e6e0!important;color:#1b1d20!important}}
main{max-width:420px;text-align:center}h1{font-size:26px;margin:12px 0 8px}p{margin:0 0 18px}
.b{display:inline-flex;align-items:center;justify-content:center;min-height:52px;padding:12px 26px;border:0;border-radius:16px;
background:#2b2e33;color:#f6f4ef;font-family:inherit;font-weight:600;font-size:18px;line-height:1;cursor:pointer}</style></head>
<body><main><div style="font-size:56px" aria-hidden="true">📵</div><h1>Sei senza connessione</h1>
<p>Studio ha bisogno della rete. Appena torna riparto da solo; quello che avevi scritto è salvato nel telefono.</p>
<button class="b" onclick="location.reload()">Riprova</button></main>
<script>addEventListener("online",function(){location.reload()});setInterval(function(){if(navigator.onLine)fetch("/studio-sw.js",{cache:"no-store"}).then(function(){location.reload()},function(){})},5000)</script>
</body></html>`;

self.addEventListener("fetch", e => {
  const r = e.request;
  if (r.mode !== "navigate" || r.method !== "GET") return;        /* solo l'apertura delle pagine; tutto il resto va da sé */
  e.respondWith((async () => {
    try { const pre = await e.preloadResponse; if (pre) return pre; } catch (err) { /* partita prima che tornasse la rete: si riprova */ }
    try {
      return await fetch(r);
    } catch (err) {
      return new Response(SENZA_RETE, {status: 503, headers: {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"}});
    }
  })());
});

/* solo pagine di Studio: un messaggio non può aprire altri siti */
const SQUADRA = /\/squadra$/.test((self.registration || {}).scope || ""), CASA = SQUADRA ? "/squadra" : "/studio";   /* 01/01: il telefono di un collega apre solo la sua pagina */
const sicuro = u => (SQUADRA ? /^\/squadra$/ : /^\/studio(?:\/jarvis)?(\?[A-Za-z0-9_=&%.\-]*)?$/).test(String(u || "")) ? String(u) : CASA;

self.addEventListener("push", e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (err) { try { d = {testo: e.data.text()}; } catch (x) {} }
  const titolo = String(d.titolo || "Studio").slice(0, 120);
  const opzioni = {
    body: String(d.testo || "").slice(0, 1500),
    icon: "/static/scovo/icon-192.png",
    badge: "/static/scovo/icon-192.png",
    tag: d.tag ? String(d.tag).slice(0, 80) : undefined,
    renotify: !!d.tag,
    data: {url: sicuro(d.url), parla: Array.isArray(d.azioni) && d.azioni.includes("parla"), tipo: d.tipo || ""},
    lang: "it"
  };
  /* 25/12 il punto della mattina: due tasti (dove il telefono li mostra; su iPhone si tocca la notifica) */
  if (Array.isArray(d.azioni) && d.azioni.length) opzioni.actions = d.azioni.map(a => a === "dopo" ? {action: "dopo", title: "Tra 10 minuti"} : {action: "parla", title: "Parla con Jarvis"});
  e.waitUntil(self.registration.showNotification(titolo, opzioni));
});

self.addEventListener("notificationclick", e => {
  e.notification.close();
  if (e.action === "dopo") {
    e.waitUntil(fetch("/api/studio/direzione/tra_poco", {method: "POST", credentials: "same-origin", headers: {"Content-Type": "application/json"}, body: "{}"}).catch(() => {}));
    return;
  }
  const dati = e.notification.data || {};
  let url = sicuro(dati.url);
  if (dati.parla) url += (url.includes("?") ? "&" : "?") + "parla=1";      /* 26/12: chi ha il Jarvis nuovo va da lui (studio_notifiche.js); agli altri non cambia niente */
  e.waitUntil((async () => {
    const finestre = await self.clients.matchAll({type: "window", includeUncontrolled: true});
    for (const c of finestre) {
      let p = "";
      try { p = new URL(c.url).pathname; } catch (err) {}
      if (p === CASA || p.startsWith(CASA + "/")) {
        try { await c.focus(); } catch (err) {}
        /* 26/12: la pagina del Jarvis nuovo non ha le sezioni: una notifica che non è per lui porta quella finestra nel gestionale */
        if (p === "/studio/jarvis" && url === "/studio/jarvis") return;      /* un lavoro finito: il risultato è già lì */
        if ((p === "/studio/jarvis" && !dati.parla) || url === "/studio/jarvis") { try { await c.navigate(url); } catch (err) { if (self.clients.openWindow) await self.clients.openWindow(url); } return; }
        c.postMessage({studio: "apri", url});
        return;
      }
    }
    if (self.clients.openWindow) await self.clients.openWindow(url);
  })());
});

self.addEventListener("pushsubscriptionchange", e => {
  e.waitUntil((async () => {
    const vecchia = e.oldSubscription;
    let nuova = e.newSubscription;
    if (!nuova && vecchia && vecchia.options) {
      try { nuova = await self.registration.pushManager.subscribe(vecchia.options); } catch (err) { return; }
    }
    if (!vecchia || !nuova) return;
    const j = nuova.toJSON();
    await fetch("/api/studio/notifiche/rinnova", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({vecchio: vecchia.endpoint, endpoint: j.endpoint, p256dh: j.keys && j.keys.p256dh, auth: j.keys && j.keys.auth})})
      .catch(() => {});
  })());
});
