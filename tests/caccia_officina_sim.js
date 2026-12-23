/* 23/12 caccia, area officina: «Nuovo appuntamento» senza data. Prima la richiesta partiva e tornava un avviso piccolo.
   Uso: node tests/caccia_officina_sim.js [cartella per le foto] */
"use strict";
const S = require("./studio_nuovo_sim.js");
const deve = (ok, cosa) => { if (!ok) throw new Error(cosa); };
(async () => {
  let male = 0;
  for (const vp of ["pc", "tel"]) {
    const x = await S.apri({vp, dati: (m, p) => m === "POST" && p === "/agenda" ? {ok: true, id: 9, titolo: "Tagliando", quando: "24/12 09:00"} : undefined}), {p, req, err} = x;
    try {
      const mandati = () => req.filter(r => r.startsWith("POST /agenda")).length;
      await S.vai(p, "agenda"); await p.click('#st-pannello [data-az="nuovo-app"]'); await p.waitForTimeout(400);
      await p.fill('#st-app-form [name="titolo"]', "Tagliando"); await p.click('#st-app-form button[type="submit"]'); await p.waitForTimeout(500);
      const s = await p.evaluate(() => { const m = document.getElementById("st-app-manca"), q = document.querySelector('#st-app-form [name="quando"]'), r = m && m.getBoundingClientRect();
        return {t: m && m.textContent, visto: !!r && r.height > 0 && r.top >= 0 && r.bottom <= innerHeight, nelCampo: !!m && q.closest(".st-campo").contains(m), inv: q.getAttribute("aria-invalid"), fuoco: document.activeElement === q, val: q.value, aperta: document.getElementById("st-dlg").open}; });
      if (process.argv[2]) await p.screenshot({path: `${process.argv[2]}/app_${vp}.png`});
      deve(mandati() === 0, "la richiesta parte senza data"); deve(/Manca la data/.test(s.t || "") && s.visto && s.nelCampo, "avviso non sul campo: " + JSON.stringify(s));
      deve(s.inv === "true" && s.fuoco && s.val === "" && s.aperta, "campo: " + JSON.stringify(s));
      await p.click("[data-nxc-quando]"); await p.waitForTimeout(200); deve(!(await p.$("#st-app-manca")), "scelta la data l'avviso resta");
      await p.click('#st-app-form button[type="submit"]'); await p.waitForTimeout(600); deve(mandati() === 1, "con la data non parte"); deve(!err.length, "errore JavaScript: " + err[0]);
      console.log("ok   senza data (" + vp + ")");
    } catch (e) { male++; console.log("NO   senza data (" + vp + ") → " + e.message.split("\n")[0]); }
    await x.c.close();
  }
  await S.chiudi(); process.exitCode = male ? 1 : 0;
})();
