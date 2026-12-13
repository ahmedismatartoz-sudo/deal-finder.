/* Skovo Studio, "Jarvis su misura": la modalità modifica nella pagina vera (Postgres vero, dati di
   tests/studio_passaggi_dati.py). Uso: node tests/studio_su_misura_sim.js <porta> <risultati.json> [cartella_foto]
   Passi: tocco ✏️ → tocco «Promemoria» → «toglilo» → anteprima → Sì → sparisce → «annulla» → torna; rinomina e
   sposta un tasto di "Fai subito"; sezione Su misura; telefono e computer; nessun errore, niente scorrimento. */
"use strict";
const fs = require("fs");
const path = require("path");
const {chromium} = require("playwright");
const BASE = "http://127.0.0.1:" + process.argv[2];
const OUT = process.argv[3];
const FOTO = process.argv[4] || "";
const errori = [], passi = [];
const attesi = ["modifica", "scelto", "anteprima", "tolto", "sparito", "annullato", "rinominato", "spostato", "pannello", "pc"];
const ok = (c, m) => { if (!c) throw new Error("controllo: " + m); };
(async () => {
  const br = await chromium.launch();
  const foto = async (p, nome) => { if (FOTO) await p.screenshot({path: path.join(FOTO, "jarvis-modifica_" + nome + ".png")}); };
  const apri = async vp => {
    const ctx = await br.newContext(vp);
    await ctx.route(/wa\.me/, r => r.abort());
    await ctx.addInitScript(() => { localStorage.setItem("scovo.token", JSON.stringify("x")); localStorage.setItem("scovo.studio.tab", JSON.stringify("oggi"));
      localStorage.setItem("scovo.studio.briefing", JSON.stringify(new Date().toISOString().slice(0, 10)));
      localStorage.setItem("scovo.studio.benvenuto", "1");
      /* unione 12/12 (jarvis-presente): giornata già vista oggi e premi-e-parla, così niente «Tocca ovunque» sopra la pagina */
      const d = new Date(); localStorage.setItem("scovo.studio.ascolto", JSON.stringify("tocco"));
      localStorage.setItem("scovo.studio.giornata", JSON.stringify(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`)); });
    const p = await ctx.newPage();
    p.on("pageerror", e => errori.push(String(e)));
    p.on("console", m => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errori.push("console: " + m.text()); });
    await p.goto(BASE + "/studio");
    await p.waitForSelector(".pg-subito [data-pg-prom][data-su-misura='subito.promemoria']");
    return {ctx, p};
  };
  const asp = (p, fn, arg) => p.waitForFunction(fn, arg, {timeout: 15000});
  const scorre = async p => p.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  const scrivi = async (p, testo) => { await p.fill("#sm-b-testo", testo); await p.keyboard.press("Enter"); };
  try {
    const {ctx, p} = await apri({viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true, deviceScaleFactor: 2});
    await p.click("#sm-modifica-btn");
    await p.waitForSelector("#sm-barra");
    ok(await p.evaluate(() => document.body.classList.contains("sm-modifica")), "modalità modifica"); passi.push("modifica");
    await p.click(".pg-subito [data-pg-prom]");
    await p.waitForSelector("#sm-b-testo");
    ok(await p.evaluate(() => !document.getElementById("st-dlg").open), "il tocco sceglie, non apre il promemoria");
    ok(/Promemoria/.test(await p.textContent("#sm-barra")), "barra col nome"); passi.push("scelto");
    await scrivi(p, "toglilo");
    await p.waitForSelector("#sm-barra [data-sm=si]");
    ok(await p.evaluate(() => document.querySelector(".pg-subito [data-pg-prom]").classList.contains("sm-sparisce")), "anteprima: sta per sparire");
    ok(/Promemoria/.test(await p.textContent("#sm-barra")), "anteprima col riassunto"); passi.push("anteprima");
    await foto(p, "anteprima_tel");
    await p.click("#sm-barra [data-sm=si]");
    await asp(p, () => { const b = document.querySelector(".pg-subito [data-pg-prom]"); return b && b.classList.contains("sm-tolto") && !b.classList.contains("sm-sparisce"); });
    passi.push("tolto");
    await p.click("#sm-barra [data-sm=fine]");
    ok(await p.evaluate(() => { const b = document.querySelector(".pg-subito [data-pg-prom]"); return !b || getComputedStyle(b).display === "none"; }), "sparito fuori dalla modifica");
    /* ondata4-comodita-finale: «Da incassare» non è più tra i 6 tasti di base di «Fai subito» (c'è, nascosto): si aspetta «Nuova scheda» */
    await p.reload(); await p.waitForSelector(".pg-subito .pg-g[data-az=accetta]");
    await asp(p, () => { const b = document.querySelector(".pg-subito [data-pg-prom]"); return !b || getComputedStyle(b).display === "none"; });
    passi.push("sparito");
    await foto(p, "tolto_tel");
    /* annulla: modifica, tocco il tasto sbiadito, «annulla» */
    await p.click("#sm-modifica-btn");
    await p.click(".pg-subito [data-pg-prom]");
    await scrivi(p, "annulla");
    await asp(p, () => { const b = document.querySelector(".pg-subito [data-pg-prom]"); return b && !b.classList.contains("sm-tolto") && !b.classList.contains("sm-via"); });
    await p.click("#sm-barra [data-sm=fine]");
    ok(await p.evaluate(() => getComputedStyle(document.querySelector(".pg-subito [data-pg-prom]")).display !== "none"), "tornato");
    passi.push("annullato");
    /* rinomina con il tasto della barra e la frase; sposta in cima col tasto ▲ */
    await p.click("#sm-modifica-btn");
    await p.click(".pg-subito .pg-g[data-az=accetta]");
    await scrivi(p, "chiamalo Scheda officina");
    await p.click("#sm-barra [data-sm=si]");
    await asp(p, () => document.querySelector(".pg-subito .pg-g[data-az=accetta] b").textContent === "Scheda officina");
    passi.push("rinominato");
    await p.click(".pg-subito [data-tab=stock]");
    await p.click("#sm-barra [data-sm-az=su]");
    await p.click("#sm-barra [data-sm=si]");
    await asp(p, () => { const g = [...document.querySelectorAll(".pg-subito .pg-griglia > *")]; return g.findIndex(x => x.dataset.tab === "stock") < g.findIndex(x => "pgProm" in x.dataset); });
    await p.click("#sm-barra [data-sm=fine]");
    passi.push("spostato");
    await foto(p, "fai_subito_tel");
    const w1 = await scorre(p); if (w1 > 1) errori.push("scorrimento orizzontale telefono " + w1);
    /* sezione Su misura: storico, parametri, richieste */
    await p.evaluate(() => { const b = document.querySelector('#st-tabs [data-tab="su_misura"]'); b.scrollIntoView(); b.click(); });
    await p.waitForSelector("#sm-par");
    ok(/Scheda officina/.test(await p.textContent("#st-pannello")), "storico");
    await p.click("[data-sm-prud='5']");
    await p.click("#sm-par button[type=submit]");
    await p.waitForSelector("[data-sm-prop=si]");
    ok(/5% più basse/.test(await p.textContent("#sm-par-esito")), "anteprima prudenza");
    await foto(p, "pannello_tel");
    await p.click("[data-sm-prop=si]");
    await asp(p, () => document.querySelector("[data-sm-prud='5'][aria-pressed=true]"));
    passi.push("pannello");
    const w2 = await scorre(p); if (w2 > 1) errori.push("scorrimento orizzontale pannello " + w2);
    await ctx.close();
    /* computer: si apre con le scelte del salone, testo grande senza scorrimento */
    const pc = await apri({viewport: {width: 1366, height: 800}});
    ok(await pc.p.evaluate(() => document.querySelector(".pg-subito .pg-g[data-az=accetta] b").textContent === "Scheda officina"), "nome nuovo al computer");
    await pc.p.click("#sm-modifica-btn");
    await pc.p.click(".pg-subito [data-pg-prom]");
    await foto(pc.p, "modifica_pc");
    await pc.p.click("#sm-barra [data-sm=fine]");
    await pc.p.evaluate(() => document.body.classList.add("sm-testo-molto"));
    const w3 = await scorre(pc.p); if (w3 > 1) errori.push("scorrimento orizzontale testo grande " + w3);
    passi.push("pc");
    await pc.ctx.close();
  } catch (e) { errori.push(String(e).slice(0, 400)); }
  await br.close();
  fs.writeFileSync(OUT, JSON.stringify({errori, passi, attesi}, null, 1));
})();
