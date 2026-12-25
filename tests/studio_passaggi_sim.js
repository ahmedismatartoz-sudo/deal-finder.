/* Skovo Studio, comodo-passaggi: i compiti di tutti i giorni nella pagina vera (Postgres vero, dati di
   tests/studio_passaggi_dati.py), con i tocchi contati. Uso: node tests/studio_passaggi_sim.js <porta> <risultati.json>
   Invio conta come un tocco; i link wa.me si contano ma non si aprono. Ogni compito ha il suo massimo di tocchi. */
"use strict";
const fs = require("fs");
const {chromium} = require("playwright");
const BASE = "http://127.0.0.1:" + process.argv[2];
const OUT = process.argv[3];
const compiti = [], errori = [];
const ok = (c, m) => { if (!c) throw new Error("controllo: " + m); };
(async () => {
  const br = await chromium.launch();
  const ctx = await br.newContext({viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true, deviceScaleFactor: 1});
  await ctx.route(/wa\.me/, r => r.abort());
  await ctx.addInitScript(() => { localStorage.setItem("scovo.token", JSON.stringify("x")); localStorage.setItem("scovo.studio.ascolto", JSON.stringify("tocco")); localStorage.setItem("scovo.studio.giornata", JSON.stringify((d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"))(new Date())));  /* unione 12/12: niente «Tocca ovunque» né giornata (jarvis-presente) in questo scenario */ localStorage.setItem("scovo.studio.tab", JSON.stringify("oggi"));
    localStorage.setItem("scovo.studio.briefing", JSON.stringify(new Date().toISOString().slice(0, 10))); });
  const p = await ctx.newPage();
  p.on("pageerror", e => errori.push(String(e)));
  let t = 0, f = 0;
  const tap = async sel => { t++; await p.locator(sel).first().click(); await p.waitForTimeout(250); };
  const invio = async () => { t++; await p.keyboard.press("Enter"); };
  const fill = async (sel, v) => { f++; await p.locator(sel).first().fill(v); };
  const asp = (fn, arg) => p.waitForFunction(fn, arg, {timeout: 20000});
  const casa = async () => { await p.goto(BASE + "/studio"); await p.waitForSelector(".pg-subito"); };
  const compito = async (nome, massimo, fn) => {
    t = 0; f = 0; let errore = "";
    try { await casa(); await fn(); } catch (e) { errore = String(e).slice(0, 300); }
    const w = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth).catch(() => 0);
    if (w > 1) errore += ` scorrimento orizzontale ${w}px`;
    compiti.push({nome, tocchi: t, campi: f, massimo, errore});
  };
  await compito("prezzo", 3, async () => {
    await tap(".pg-subito [data-tab=stock]"); await tap("[data-pg-nome*='Golf'] [data-pg-apri=prezzo]");
    ok(await p.evaluate(() => document.activeElement && document.activeElement.name === "v"), "campo pronto");
    await fill(".pg-form [name=v]", "15.900"); await invio();
    await asp(() => [...document.querySelectorAll("#st-pannello [data-pg-auto]")].some(r => /Golf/.test(r.textContent) && /15\.900/.test(r.textContent)));
  });
  await compito("venduta", 3, async () => {
    await tap(".pg-subito [data-tab=stock]"); await tap("[data-pg-nome*='Clio'] [data-pg-apri=venduta]");
    ok(await p.inputValue(".pg-form [name=v]") === "12900", "prezzo proposto"); await tap(".pg-form button[type=submit]");
    await asp(() => document.querySelector("#st-pannello [data-pg-auto]") && ![...document.querySelectorAll("#st-pannello [data-pg-auto]")].some(r => /Clio/.test(r.textContent)));
  });
  await compito("pronta e WhatsApp", 3, async () => {
    await tap("#st-tabs [data-tab=officina]"); await tap("[data-lavoro]:has-text('Corsa') [data-pg-pronta]");
    await p.waitForSelector("[data-lavoro]:has-text('Corsa') a.wa[href^='https://wa.me/']"); t++;
  });
  await compito("fattura dalla riga (una conferma)", 3, async () => {
    await tap("#st-tabs [data-tab=officina]"); await tap("[data-lavoro]:has-text('Polo') [data-pg-fattura]");
    ok(await p.locator("[data-pg-fattura-si]").count() === 1, "chiede il sì");
    ok(await p.evaluate(() => "pgFatturaSi" in document.activeElement.dataset), "il sì ha il fuoco");
    await tap("[data-pg-fattura-si]");
    await asp(() => /Fattura .* emessa/.test(document.getElementById("st-toast").textContent) || document.querySelector(".pg-riga-t small")
      || document.querySelector("#st-dlg[open] #st-fisc-form"));   /* ondata 3: dati del cliente mancanti -> mini-modulo */
  });
  await compito("scheda da targa nota", 3, async () => {
    await tap(".pg-subito [data-az=accetta]"); await fill("#st-acc-form [name=targa]", "AB123CD");
    await asp(() => document.querySelector("#st-acc-form [name=intestatario]").value === "Mario Rossi");
    await tap("[data-pg-lavoro='Cambio gomme']"); await tap("#st-acc-form button[type=submit]");
    await p.waitForSelector("#st-dlg h2:has-text('Scheda')");
  });
  await compito("promemoria", 2, async () => {
    await tap(".pg-subito [data-pg-prom]"); await fill("#pg-prom [name=testo]", "Chiamare il carrozziere"); await tap("[data-pg-quando='domani alle 9']");
    await asp(() => !document.getElementById("st-dlg").open && /Te lo ricordo/.test(document.getElementById("st-toast").textContent));
  });
  await compito("tutti visti", 1, async () => {
    await p.waitForSelector("[data-pg-tutti]"); await tap("[data-pg-tutti]"); await asp(() => !document.querySelector("[data-letto]"));
  });
  await compito("cerca cliente di officina", 1, async () => {
    await fill("#pg-q", "Bianchi"); await p.waitForSelector("#pg-esiti [data-crm-cliente]"); await tap("#pg-esiti [data-crm-cliente]"); await p.waitForSelector("#st-dlg[open]");
  });
  await compito("cerca per targa e nuova scheda", 2, async () => {
    await fill("#pg-q", "ef789gh"); await p.waitForSelector("#pg-esiti [data-pg-nuova]"); await tap("#pg-esiti [data-pg-nuova]");
    await asp(() => document.querySelector("#st-acc-form [name=targa]").value === "EF789GH");
    await asp(() => document.querySelector("#st-acc-form [name=intestatario]").value === "Luca Verdi");
    ok(await p.evaluate(() => document.activeElement.name === "descrizione"), "fuoco sul lavoro da fare");
  });
  await compito("da incassare", 1, async () => {
    /* ondata4-comodita-finale: «Da incassare» non è tra i 6 tasti di base di «Fai subito»: il titolare che lo usa ogni
       giorno lo sceglie una volta in Su misura (anteprima + sì, qui fuori dal conto dei tocchi), poi è a un tocco */
    await p.evaluate(async () => { const r = await window.Studio.api("/api/studio/su_misura/comando", {body: {azione: "subito",
      valore: "subito.nuova_scheda,subito.cliente,subito.promemoria,subito.prezzo,subito.incassare,subito.permuta"}});
      await window.Studio.api(`/api/studio/azioni/${r.azione_id}/conferma`, {method: "POST"}); });
    await casa();
    await tap(".pg-subito [data-pg-ffiltro]"); await p.waitForSelector("[data-crm-ffiltro=da_incassare][aria-pressed=true]");
    await p.evaluate(() => window.Studio.api("/api/studio/su_misura/annulla", {body: {}}));
  });
  await compito("consegne di oggi", 0, async () => { await p.waitForSelector(".pg-consegne"); });
  await compito("ultimi aperti", 1, async () => { await tap("#pg-q"); await p.waitForSelector("#pg-esiti .pg-es"); });
  /* PC: tastiera */
  await p.setViewportSize({width: 1366, height: 800});
  await compito("PC: / cerca, Invio apre", 1, async () => {
    await p.keyboard.press("/"); ok(await p.evaluate(() => document.activeElement.id === "pg-q"), "/ va alla ricerca");
    await p.keyboard.type("Rossi"); await p.waitForSelector("#pg-esiti [data-crm-cliente]"); await invio(); await p.waitForSelector("#st-dlg[open]");
  });
  await compito("PC: n scheda nuova", 1, async () => {
    await p.locator("body").click({position: {x: 3, y: 790}}); t++; await p.keyboard.press("n");
    await asp(() => document.getElementById("st-dlg").open && document.activeElement.name === "targa");
  });
  fs.writeFileSync(OUT, JSON.stringify({compiti, errori}, null, 1));
  await br.close();
})().catch(e => { fs.writeFileSync(OUT, JSON.stringify({compiti, errori: errori.concat(String(e))})); process.exit(1); });
