/* 23/12: la pagina Inbox senza browser (DOM finto): testo che resta se l'invio è rifiutato, un invio alla volta anche se
   la pagina si ridisegna, due conversazioni toccate in fretta. Uso: node tests/caccia_messaggi_sim.js */
"use strict";
const fs = require("fs"), vm = require("vm"), path = require("path"), assert = require("assert");
const el = {}, ascolta = {}, inviati = [], attese = {};
let esito = {ok: false, frase: "Instagram ha rifiutato"}, blocca = null, disegna;
const chat = id => ({id, nome: "C" + id, canale: "Instagram", messaggi: [], richieste: [], puo_rispondere: true});
el["ib-lista"] = {innerHTML: ""};
el["ib-chat"] = {set innerHTML(h) {
  const m = /<textarea[^>]*>([\s\S]*?)<\/textarea>/.exec(h);
  el["ib-testo"] = m ? {id: "ib-testo", value: m[1], focus() {}} : null;
  el.invia = m ? {disabled: /class="st-btn" disabled/.test(h)} : null;
  el.nome = (/<b>(C\d)<\/b>/.exec(h) || [])[1];
}};
const documento = {getElementById: i => el[i] || null, createElement: () => ({}), head: {appendChild() {}},
  querySelector: s => s === ".ib" ? {classList: {toggle() {}}} : s.includes("submit") ? el.invia : null,
  addEventListener: (t, f) => (ascolta[t] = ascolta[t] || []).push(f)};
const Studio = {S: {tab: "inbox"}, esc: x => String(x == null ? "" : x), toast() {}, rendiTab() {}, registraTab: (a, b, r) => { disegna = r; },
  async api(u, o) {
    if (o) { inviati.push([u, o.body.testo]); if (blocca) await blocca; return esito; }
    const m = /inbox\/(\d)$/.exec(u);
    if (m) { if (attese[m[1]]) await attese[m[1]]; return chat(Number(m[1])); }
    return {conversazioni: [chat(1), chat(2)], conta: {}, canali: []};
  }};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../dealfinder/web/static/scovo/studio_inbox.js"), "utf8"),
  {window: {Studio}, document: documento, setTimeout: () => 0, clearTimeout() {}, URLSearchParams, encodeURIComponent, console});
const apri = id => ascolta.click[0]({target: {closest: () => ({dataset: {ibApri: String(id)}})}});
const manda = () => { const b = el.invia; return ascolta.submit[0]({preventDefault() {}, target: {id: "ib-form", querySelector: () => b}}); };
const vai = () => new Promise(r => setImmediate(r));

(async () => {
  await disegna(); await apri(1);
  el["ib-testo"].value = "Passa alle 15"; await manda();
  assert.strictEqual(el["ib-testo"].value, "Passa alle 15", "rifiutato: il testo resta scritto");
  assert.strictEqual(el.invia.disabled, false);
  console.log("ok: il testo rifiutato resta");
  let libera; blocca = new Promise(r => { libera = r; }); esito = {ok: true}; inviati.length = 0;
  const p = manda(); await vai();
  await apri(1);                                                   /* la pagina si ridisegna durante l'invio */
  assert.strictEqual(el.invia.disabled, true, "mentre manda il tasto resta spento");
  const p2 = manda(); await vai(); libera(); await p; await p2;
  assert.strictEqual(inviati.length, 1, "un invio solo"); assert.strictEqual(el["ib-testo"].value, "");
  console.log("ok: un invio solo");
  let lento; attese[1] = new Promise(r => { lento = r; });
  const a = apri(1), b = apri(2); await b; lento(); await a;
  assert.strictEqual(el.nome, "C2", "resta aperta l'ultima toccata");
  console.log("ok: vale l'ultima conversazione toccata");
})().catch(e => { console.error("ROTTO:", e.message); process.exit(1); });
