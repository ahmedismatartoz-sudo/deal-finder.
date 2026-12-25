/* 25/12: la pagina di Studio come la vede il titolare. Stessa trasformazione di studio_api.aspetto_nuovo: il design vecchio (studio_argento)
   non lo apre più nessuno dal 23/12, quindi le prove nel browser usano questa. */
"use strict";
const fs = require("fs"), path = require("path");
const NUOVI = /NUOVI = \(([^)]*)\)/.exec(fs.readFileSync(path.join(__dirname, "..", "dealfinder", "web", "studio_api.py"), "utf8"))[1].match(/studio_\w+/g);
const nuova = html => html.replace("<html ", '<html class="nx" ')
  .replace(/<link[^>]*studio_argento\.css[^>]*>/, m => NUOVI.map(n => m.replace("studio_argento", n)).join(""))
  .replace(/<script[^>]*studio_argento\.js[^>]*><\/script>/, m => NUOVI.map(n => m.replace("studio_argento", n)).join(""));
/* si va in una sezione come fa la pagina (il menu cambia tra computer e telefono) */
const vai = async (page, tab) => {
  await page.waitForFunction(k => document.querySelector(`#st-tabs [data-tab="${k}"]`), tab, {timeout: 10000});
  await page.evaluate(k => document.querySelector(`#st-tabs [data-tab="${k}"]`).click(), tab);
};
module.exports = {nuova, vai, NUOVI};
