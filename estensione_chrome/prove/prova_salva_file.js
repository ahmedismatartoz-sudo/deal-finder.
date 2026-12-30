/* Prova di salva_file (1.4.6) con l'estensione vera in Chromium: sito finto con i modi in cui i portali fanno scaricare un documento, Skovo finto
   che riceve i file. Uso: NODE_PATH=$(npm root -g) node estensione_chrome/prove/prova_salva_file.js   (esce con 1 se qualcosa non torna) */
"use strict";
const {chromium} = require("playwright"), http = require("http"), path = require("path"), os = require("os");
const EXT = path.resolve(__dirname, "..");
const PDF = Buffer.from("%PDF-1.4\n%finto\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"), ricevuti = [];
let male = 0; const ok = (c, m, extra) => { console.log((c ? "OK  " : "NO  ") + m + (c ? "" : " " + JSON.stringify(extra))); if (!c) male++; };
const PAGINA = `<!doctype html><title>Fatture</title><h1>Fatture ricevute</h1>
<a href="/doc?cookie=1">Scarica allegato</a><button id=b>Scarica da JSON</button><form method=post action="/zip"><button>Scarica zip</button></form>
<a href="/aperto" target=_blank>Apri in scheda</a><button>Fai un'offerta</button><button>Apri menu</button>
<script>b.onclick=async()=>{const d=await(await fetch('/api/doc')).json();const u=URL.createObjectURL(new Blob([Uint8Array.from(atob(d.file),c=>c.charCodeAt(0))],{type:'application/pdf'}));const a=document.createElement('a');a.href=u;a.download='IT01_000A1.pdf';a.click();URL.revokeObjectURL(u)}</script>`;
const srv = http.createServer((q, r) => {
  const u = new URL(q.url, "http://x"), manda = (st, h, b) => { r.writeHead(st, h); r.end(b); };
  if (u.pathname === "/api/studio/browser/file") { const p = []; q.on("data", x => p.push(x)); return q.on("end", () => { ricevuti.push({nome: u.searchParams.get("nome"), firma: u.searchParams.get("firma"), b: Buffer.concat(p)}); manda(200, {"content-type": "application/json"}, JSON.stringify({ok: true, testo: "Salvato in Skovo."})); }); }
  if (u.pathname === "/doc") return /sess=1/.test(q.headers.cookie || "") ? manda(200, {"content-type": "application/pdf", "content-disposition": 'attachment; filename="fattura 7.pdf"'}, PDF) : manda(401, {}, "no");
  if (u.pathname === "/api/doc") return manda(200, {"content-type": "application/json"}, JSON.stringify({file: PDF.toString("base64")}));
  if (u.pathname === "/zip") return manda(200, {"content-type": "application/zip", "content-disposition": "attachment; filename=fatture.zip"}, Buffer.from("PK\x03\x04finto"));
  if (u.pathname === "/aperto") return manda(200, {"content-type": "application/pdf"}, PDF);
  manda(200, {"content-type": "text/html; charset=utf-8", "set-cookie": "sess=1"}, PAGINA);
});
(async () => {
  await new Promise(r => srv.listen(8833, "127.0.0.1", r));
  const O = "http://127.0.0.1:8833";
  const ctx = await chromium.launchPersistentContext(path.join(os.tmpdir(), "skovo-salva-" + Date.now()), {headless: true, channel: "chromium",
    args: [`--disable-extensions-except=${EXT}`, `--load-extension=${EXT}`, "--no-proxy-server"]});
  const sw = ctx.serviceWorkers()[0] || await ctx.waitForEvent("serviceworker");
  const nome = await sw.evaluate(() => Object.keys(self).find(k => self[k] && self[k]._esegui) || (typeof SkovoJarvis !== "undefined" ? "SkovoJarvis" : ""));
  await sw.evaluate(([o, n]) => { self.__J = n ? self[n] || SkovoJarvis : SkovoJarvis; self.__L = {c: {id: "abc", firma: "f1", siti: ["127.0.0.1"]}, origine: o, finestra: null, gruppo: null, schede: {}, prossimo: 1, attiva: null, vista: null}; }, [O, nome]);
  const fai = c => sw.evaluate(x => self.__J._esegui(self.__L, x).catch(e => ({errore: String(e)})), c);
  await fai({azione: "navigate", url: O + "/"});
  const rif = async t => { const m = [...String((await fai({azione: "read_page", filter: "interactive"})).testo).split("\n")].find(r => r.includes(t)); return {ref: /ref_\d+/.exec(m || "")?.[0]}; };
  const salva = async t => { const n = ricevuti.length, r = await fai({azione: "salva_file", target: await rif(t)}); return [r, ricevuti.slice(n)]; };
  let [r, f] = await salva("Scarica allegato");
  ok(f.length === 1 && f[0].b.equals(PDF) && f[0].nome === "fattura 7.pdf" && f[0].firma === "f1" && /Salvato/.test(r.testo), "link che scarica un allegato, con l'accesso del salone", [r.errore, f.length, f[0]?.nome]);
  [r, f] = await salva("Scarica da JSON"); ok(f.length === 1 && f[0].b.equals(PDF), "file costruito dalla pagina (base64 in una risposta JSON)", [r.errore, f.length]);
  [r, f] = await salva("Scarica zip"); ok(f.length === 1 && f[0].nome === "fatture.zip" && f[0].b.toString("latin1").startsWith("PK"), "zip scaricato da un modulo", [r.errore, f.length, f[0]?.nome]);
  [r, f] = await salva("Apri in scheda"); ok(f.length === 1 && f[0].b.equals(PDF), "PDF aperto in una scheda nuova", [r.errore, f.length]);
  [r, f] = await salva("Fai un'offerta"); ok(!f.length && r.acquisto_vietato, "«Fai un'offerta»: mai premuto", r);
  [r, f] = await salva("Apri menu"); ok(!f.length && /non è arrivato nessun file/.test(r.errore || ""), "un pulsante che non scarica: lo dice, non inventa", r);
  r = await fai({azione: "salva_file"}); ok(/non c'è un documento/.test(r.errore || ""), "senza target su una pagina normale: niente", r);
  await ctx.close(); srv.close(); process.exit(male ? 1 : 0);
})().catch(e => { console.error("NO  " + e.stack); process.exit(1); });
