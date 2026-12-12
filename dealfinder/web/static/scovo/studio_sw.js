/* Skovo Studio: service worker delle notifiche (servito come /studio-sw.js, scope /studio).
   - push: mostra la notifica (titolo, testo) cifrata dal server con Web Push (RFC 8291); su iPhone e Android ogni push
     deve diventare una notifica visibile, quindi anche un messaggio vuoto ne mostra una;
   - tocco: apre Studio sulla cosa giusta (/studio?vai=agenda&avviso=12), riusando la finestra già aperta;
   - iscrizione cambiata dal browser: la rinnova sul server (che la accetta solo se conosce già la vecchia).
   Niente cache e niente fetch: Studio va sempre in rete (i dati sono del salone, cambiano di continuo). */
"use strict";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

/* solo pagine di Studio: un messaggio non può aprire altri siti */
const sicuro = u => /^\/studio(\?[A-Za-z0-9_=&%.\-]*)?$/.test(String(u || "")) ? String(u) : "/studio";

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
    data: {url: sicuro(d.url), tipo: d.tipo || ""},
    lang: "it"
  };
  e.waitUntil(self.registration.showNotification(titolo, opzioni));
});

self.addEventListener("notificationclick", e => {
  e.notification.close();
  const url = sicuro(e.notification.data && e.notification.data.url);
  e.waitUntil((async () => {
    const finestre = await self.clients.matchAll({type: "window", includeUncontrolled: true});
    for (const c of finestre) {
      let p = "";
      try { p = new URL(c.url).pathname; } catch (err) {}
      if (p === "/studio" || p.startsWith("/studio/")) {
        try { await c.focus(); } catch (err) {}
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
