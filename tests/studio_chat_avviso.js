/* 15/12 (titolare: «quando do un compito a Jarvis nella Chat non mi avvisa finché non gli scrivo io»): la pagina della
   Chat deve mostrare da sola la rotellina del lavoro partito col «Sì, fallo», poi l'esito, e poi smettere di chiedere.
   Pagina finta servita con page.route, studio_chat.js vero dai file statici, API finte tenute qui (in node), così
   sopravvivono al ricarico della pagina.  Si lancia con:  node tests/studio_chat_avviso.js */
const {chromium} = require("playwright"), assert = require("node:assert/strict"), fs = require("node:fs"), path = require("node:path");
const JS = path.join(__dirname, "..", "dealfinder", "web", "static", "scovo", "studio_chat.js");
const PAGINA = `<!doctype html><html><head><meta charset="utf-8"><title>Studio</title></head><body>
<div class="st-top-r"></div><main></main>
<script>
window.toasts = []; window.vibrazioni = 0;
try { navigator.vibrate = () => { window.vibrazioni++; return true; }; } catch (e) {}
try { Object.defineProperty(Navigator.prototype, "vibrate", {configurable: true, value: () => { window.vibrazioni++; return true; }}); } catch (e) {}
window.Studio = {registraTab() {}, S: {}, esc: s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c])),
  toast: (m, t) => window.toasts.push(String(m)),
  mem: {get(k) { try { return JSON.parse(localStorage.getItem("scovo." + k)); } catch (e) { return null; } },
        set(k, v) { localStorage.setItem("scovo." + k, JSON.stringify(v)); }},
  api: async (p, o) => {
    o = o || {};
    const r = await fetch(p, {method: o.method || (o.body ? "POST" : "GET"), headers: {"Content-Type": "application/json"}, body: o.body ? JSON.stringify(o.body) : undefined});
    if (!r.ok) throw Object.assign(new Error("Il server ha avuto un problema: riprova"), {status: r.status, umano: true});
    return r.json();
  }};
</script>
<script src="/static/scovo/studio_chat.js"></script></body></html>`;

const ROTELLINA = "pubblicazione su YouTube", ESITO = "Il video è online su YouTube";
function servizio() {
  /* il server finto: la conversazione 42 con un «Confermi?»; dopo il sì nasce IN PIÙ il messaggio con la rotellina
     (che NON è nella risposta del sì) e dopo `durata` ms lo stesso messaggio diventa l'esito con finito: true */
  const s = {letture: 0, conferme: 0, partito: 0, durata: 5000, rotto: 0, deciso: false};
  s.messaggi = () => {
    const m = [{id: 1, ruolo: "user", testo: "pubblica il video della Panda"},
               {id: 2, ruolo: "assistant", testo: "Pubblico il video su YouTube.", azione: {id: 7, riassunto: "Pubblico il video su YouTube: confermi?"}, ...(s.deciso ? {deciso: "chiusa"} : {})}];
    if (s.partito) {
      m.push({id: 3, ruolo: "assistant", testo: "Fatto: lo pubblico…"});
      m.push(Date.now() - s.partito < s.durata
        ? {id: 4, ruolo: "assistant", testo: "Sto lavorando: " + ROTELLINA + ". Appena finisce te lo scrivo qui.", in_corso: ROTELLINA}
        : {id: 4, ruolo: "assistant", testo: ESITO, finito: true});
    }
    return m;
  };
  s.rispondi = async route => {
    const u = new URL(route.request().url()), json = o => route.fulfill({contentType: "application/json", body: JSON.stringify(o)});
    if (u.pathname === "/") return route.fulfill({contentType: "text/html", body: PAGINA});
    if (u.pathname === "/static/scovo/studio_chat.js") return route.fulfill({contentType: "application/javascript", body: fs.readFileSync(JS, "utf8")});
    if (u.pathname.endsWith("/azione/7/conferma")) { s.conferme++; s.deciso = true; s.partito = Date.now(); return json({ok: true, messaggio: {id: 3, ruolo: "assistant", testo: "Fatto: lo pubblico…"}, aggiorna: []}); }
    if (u.pathname === "/api/studio/chat/42") {
      s.letture++;
      if (s.rotto > 0) { s.rotto--; return route.abort("internetdisconnected"); }             /* la rete che cade */
      return json({chat: {id: 42, titolo: "Video Panda"}, messaggi: s.messaggi()});
    }
    if (u.pathname === "/api/studio/chat") return json({chat: []});
    return route.fulfill({status: 404, contentType: "application/json", body: "{}"});
  };
  return s;
}
const pausa = ms => new Promise(r => setTimeout(r, ms));
async function apri(b, width, s, hash) {
  const page = await b.newPage({viewport: {width, height: 900}}); page.setDefaultTimeout(6000);
  page.errori = [];
  page.on("pageerror", e => { console.error(e.stack); page.errori.push(String(e)); });
  page.on("dialog", d => { page.errori.push("finestra del browser: " + d.message()); d.dismiss(); });    /* niente alert() */
  await page.route("http://studio.test/**", s.rispondi);
  await page.goto("http://studio.test/" + (hash || ""));
  return page;
}
const rotelline = page => page.locator(".ch-passo.gira").count();

(async () => {
  const b = await chromium.launch({executablePath: process.env.CHROME || undefined, args: ["--disable-gpu"]});
  try {
    /* 1) «Sì, fallo» -> la rotellina compare da sola -> l'esito compare da solo -> la sorveglianza si ferma */
    {
      const s = servizio(), page = await apri(b, 390, s);
      await page.evaluate(() => StudioChat.apri(42));
      await page.click('[data-ch="si"]');
      await page.waitForFunction(t => [...document.querySelectorAll(".ch-passo.gira")].some(e => e.textContent.includes(t)), ROTELLINA, {timeout: 4000});
      assert.equal(s.conferme, 1);
      assert(/Fatto: lo pubblico/.test(await page.innerText("#ch-col")), "la risposta del sì resta sullo schermo");
      assert(!(await page.innerText("#ch-col")).includes(ESITO));
      await page.waitForFunction(t => document.querySelector("#ch-col").innerText.includes(t), ESITO, {timeout: 12000});
      assert.equal(await rotelline(page), 0, "finito: niente più rotellina");
      assert.equal(await page.locator('.ch-m[data-mid="4"]').count(), 1, "è lo stesso messaggio, non un doppione");
      assert(await page.evaluate(() => vibrazioni) >= 1, "il segnale discreto (vibrazione) alla fine del lavoro");
      const m = await page.evaluate(() => { const x = document.querySelector("#ch-msgs"); return x.scrollHeight - x.scrollTop - x.clientHeight; });
      assert(m < 40, "era in fondo: resta in fondo sull'esito");
      await pausa(1200); const prima = s.letture;
      await pausa(7500);
      assert.equal(s.letture, prima, "lavoro finito: la pagina non chiede più");
      assert.deepEqual(page.errori, []); await page.close(); console.log("sì -> rotellina -> esito, da soli: ok (letture " + prima + ")");
    }
    /* 2) pagina ricaricata con un lavoro ancora in corso: la sorveglianza riparte da sola, anche dopo un errore di rete */
    {
      const s = servizio(); s.deciso = true; s.partito = Date.now(); s.durata = 9000;
      const page = await apri(b, 390, s);
      await page.evaluate(() => { localStorage.setItem("scovo.studio.chat.ultima", "42"); });
      await page.goto("http://studio.test/#chat"); await page.reload();
      await page.waitForFunction(t => [...document.querySelectorAll(".ch-passo.gira")].some(e => e.textContent.includes(t)), ROTELLINA);
      const alCarico = s.letture; s.rotto = 1;                                    /* la prossima lettura cade */
      await page.waitForFunction(t => document.querySelector("#ch-col").innerText.includes(t), ESITO, {timeout: 20000});
      assert(s.letture >= alCarico + 2, "ha riletto da sola, anche dopo la lettura caduta");
      assert.equal(s.rotto, 0); assert.equal(await rotelline(page), 0);
      await pausa(1200); const prima = s.letture; await pausa(7000);
      assert.equal(s.letture, prima, "finito: si ferma");
      assert.deepEqual(page.errori, []); await page.close(); console.log("ricarico con lavoro in corso: ok");
    }
    /* 3) chat chiusa mentre il lavoro gira (PC): avviso da solo (frase, titolo della scheda, puntino sul tasto Chat) */
    {
      const s = servizio(); s.deciso = true; s.partito = Date.now(); s.durata = 5000;
      const page = await apri(b, 1440, s);
      await page.evaluate(() => StudioChat.apri(42));
      await page.waitForSelector(".ch-passo.gira");
      await page.click('[data-ch="chiudi"]');
      await page.waitForFunction(t => toasts.some(x => x.includes(t)), ESITO, {timeout: 12000});
      assert(/^● Jarvis ha finito/.test(await page.title()), "titolo della scheda");
      assert.equal(await page.locator("#ch-tasto.ch-novita").count(), 1, "puntino sul tasto Chat");
      await page.click("#ch-tasto");
      await page.waitForFunction(t => document.querySelector("#ch-col").innerText.includes(t), ESITO);
      assert.equal(await page.title(), "Studio"); assert.equal(await page.locator("#ch-tasto.ch-novita").count(), 0);
      assert.deepEqual(page.errori, []); await page.close(); console.log("chat chiusa: avviso, titolo e puntino: ok");
    }
  } finally { await b.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
