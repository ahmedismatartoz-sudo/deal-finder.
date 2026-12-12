/* Skovo Studio, ondata 3 "manuale": la scheda di lavoro nel browser (Playwright + Chromium, API finte del motore q8).
   Uso: node tests/studio_ondata3_manuale_sim.js <risultati.json> [cartella_screenshot]   (--elenco: solo i nomi)
   - barra fissa in basso con UNA azione principale secondo lo stato (Inizia, Pronta, Fattura, Consegna, Scarica) e
     «Altro» con il resto (telefono); sul PC tutto in fila;
   - fattura bloccata per i dati del cliente: mini-modulo con SOLO i campi che mancano, controllo del codice fiscale e
     della partita IVA, CAP, provincia; salvati i dati la fattura riparte da sola; errori del server sotto il campo;
   - permute con le date all'italiana; fattura veloce dalla lista (Passaggi) che apre il mini-modulo.
   Dopo ogni scenario: nessun errore JavaScript, nessuno scorrimento orizzontale, nessun HTML iniettato. */
"use strict";
const fs = require("fs");
const path = require("path");
const {chromium} = require("playwright");
const Q8 = require("./studio_q8_sim.js");
const {apri, tocca, tab, controlliFinali, reqs, vero, vero2, dialogAperto, testoToast} = Q8;

const OUT = process.argv[2] || "-";
const FOTO = process.argv[3] || "";
const SOLO = process.env.M3_SOLO || "";
const XSS = '<img src=x onerror="window.__xss=1"><script>window.__xss=1</script>';

function lavoro(stato, extra = {}) {
  return {json: {lavoro: {id: 1, numero: 101, descrizione: "Tagliando completo", stato, fattura_numero: null, fattura_anno: null, ...extra},
    veicolo: {marca: "Fiat", modello: "Panda", targa: "AB123CD"}, cliente: {nome: "Mario Rossi", telefono: "+393331112222"}, ore: [],
    righe: [{id: 31, tipo: "ricambio", descrizione: "Filtro olio", quantita: 1, prezzo_unit: 12.5, stato: "ok"}],
    imponibile: 12.5, aliquota_iva: 22, iva: 2.75, totale: 15.25}};
}
const bloccata = (campi, extra = {}) => ({json: {ok: false, motivo: "per la fattura mancano: codice fiscale o partita IVA", campi, cliente_id: 5,
                                                 cliente: "Mario Rossi", ...extra}});
const conModuli = (...m) => html => html.replace("</head>", m.map(x => `<script src="/static/scovo/${x}?v=q8" defer></script>`).join("") + "</head>");

async function scheda(h, id = 1) { await tab(h, "officina"); await tocca(h, `[data-lavoro="${id}"]`, {dopo: 300});
  await vero2(async () => (await dialogAperto(h)), async () => "scheda non aperta"); }
const barra = h => h.page.evaluate(() => {
  const b = document.querySelector("#st-dlg .st-lav-barra"); const p = document.querySelector("#st-dlg .st-lav-primo");
  const a = document.getElementById("st-lav-altro"); const ab = document.querySelector("#st-dlg [data-lav-altro]");
  const r = b && b.getBoundingClientRect();
  return {primo: p ? p.textContent.trim() : null, primoDs: p ? {...p.dataset} : null, basso: r ? Math.round(r.bottom) : -1, alto: innerHeight,
          altroVisibile: !!a && getComputedStyle(a).display !== "none", altroTasto: !!ab && getComputedStyle(ab).display !== "none",
          espanso: ab ? ab.getAttribute("aria-expanded") : null, opInBarra: !!(b && b.querySelector("#st-op")),
          altri: a ? [...a.querySelectorAll("button")].map(x => x.textContent.trim()) : []};
});
async function fattura(h, dalBasso = true) {
  if (dalBasso) await tocca(h, "#st-dlg .st-lav-primo[data-fattura]");
  else await tocca(h, "#st-dlg [data-fattura]");
  await tocca(h, "#st-lav-out [data-fattura-si]", {dopo: 350});
}

const SC = [];
const sc = (nome, opt, fn) => SC.push({nome, opt, fn});

/* ---------------------------------------------------------------- barra per stato (telefono) */
const PRIMI = {aperto: [/Inizia/, "ore"], in_lavorazione: [/Pronta/, "stato"], attesa_ricambi: [/Pronta/, "stato"], pronto: [/Fattura/, "fattura"],
               consegnato: [/Fattura/, "fattura"], fatturato: [/Consegna/, "stato"]};
for (const [st, [re, ds]] of Object.entries(PRIMI)) {
  sc(`barra-${st}-tel`, {vp: "tel", over: {"GET /api/studio/lavori/1": lavoro(st, st === "fatturato" ? {fattura_numero: 12, fattura_anno: 2026} : {})}}, async h => {
    await scheda(h);
    const b = await barra(h);
    vero(re.test(b.primo || ""), `${st}: azione principale «${b.primo}»`);
    vero(ds in b.primoDs, `${st}: il tasto principale fa la cosa giusta ${JSON.stringify(b.primoDs)}`);
    vero(b.basso > 0 && b.basso <= b.alto, `${st}: la barra è in fondo e dentro lo schermo (${b.basso}/${b.alto})`);
    vero(!b.altroVisibile && b.altroTasto && b.espanso === "false", `${st}: il resto sta chiuso in «Altro»`);
    vero(b.opInBarra === (st === "aperto"), `${st}: operatore accanto a Inizia solo quando serve`);
    await tocca(h, "#st-dlg [data-lav-altro]");
    const b2 = await barra(h);
    vero(b2.altroVisibile && b2.espanso === "true" && b2.altri.length >= 1, `${st}: «Altro» si apre`);
    vero(!b2.altri.some(t => re.test(t) && !/ore/.test(t)), `${st}: l'azione principale non è ripetuta in «Altro»: ${b2.altri.join(", ")}`);
    await tocca(h, "#st-dlg [data-lav-altro]");
    vero(!(await barra(h)).altroVisibile, `${st}: «Altro» si richiude`);
    if (FOTO && st === "pronto") await h.page.screenshot({path: path.join(FOTO, "manuale_scheda_tel.png")});
  });
}
sc("barra-fatturata-consegnata-tel", {vp: "tel", over: {"GET /api/studio/lavori/1": lavoro("consegnato", {fattura_numero: 12, fattura_anno: 2026})}}, async h => {
  await scheda(h);
  const b = await barra(h);
  vero(/Scarica fattura 12\/2026/.test(b.primo || ""), "consegnata e fatturata: si scarica la fattura, non se ne fa un'altra: " + b.primo);
  vero(await h.page.locator("#st-dlg [data-fattura]").count() === 0, "nessun tasto Fattura su una scheda già fatturata (prima c'era)");
  vero(await h.page.locator("#st-dlg [data-stato]").count() === 0 && await h.page.locator("#st-riga-form").count() === 0, "niente stati né righe dopo la fattura");
});
sc("barra-annullato-tel", {vp: "tel", over: {"GET /api/studio/lavori/1": lavoro("annullato")}}, async h => {
  await scheda(h);
  const b = await barra(h);
  vero(b.primo === null && b.altroTasto, "annullata: nessuna azione principale, solo «Altro»");
  vero(await h.page.locator("#st-dlg [data-fattura]").count() === 0 && await h.page.locator("#st-riga-form").count() === 0, "annullata: niente fattura né righe");
});
sc("barra-pc-tutto-in-fila", {vp: "pc"}, async h => {
  await scheda(h);
  const b = await barra(h);
  vero(/Pronta/.test(b.primo) && b.altroVisibile && !b.altroTasto, "PC: azioni tutte visibili, niente «Altro»");
  for (const s of ['[data-ore="inizia"]', '[data-ore="ferma"]', "[data-msg]", "[data-fattura]", '[data-stato="attesa_ricambi"]'])
    vero(await h.page.locator("#st-dlg " + s).first().isVisible(), "PC: visibile " + s);
  if (FOTO) await h.page.screenshot({path: path.join(FOTO, "manuale_scheda_pc.png")});
});
sc("barra-tel360-dentro", {vp: "tel360"}, async h => {
  await scheda(h);
  const r = await h.page.evaluate(() => { const p = document.querySelector("#st-dlg .st-lav-primo").getBoundingClientRect(); const a = document.querySelector("#st-dlg [data-lav-altro]").getBoundingClientRect();
    return {pl: p.left, pr: p.right, ph: p.height, ar: a.right, w: innerWidth, b: a.bottom, h: innerHeight}; });
  vero(r.pl >= 0 && r.ar <= r.w && r.ph >= 48 && r.b <= r.h, "360 px: tasto grande (>=48) e tutto dentro " + JSON.stringify(r));
});
sc("barra-scura-tel", {vp: "tel", tema: "dark", over: {"GET /api/studio/lavori/1": lavoro("pronto")}}, async h => {
  await scheda(h);
  const c = await h.page.evaluate(() => { const s = getComputedStyle(document.querySelector(".st-lav-primo")); return [s.color, s.backgroundColor]; });
  vero(c[0] !== c[1], "tema scuro: il tasto si legge " + c.join(" su "));
});
sc("inizia-con-operatore", {vp: "tel", over: {"GET /api/studio/lavori/1": lavoro("aperto")}}, async h => {
  await scheda(h);
  await h.page.selectOption("#st-dlg .st-lav-barra #st-op", "Marco");
  await tocca(h, "#st-dlg .st-lav-primo", {dopo: 300});
  await vero2(async () => (reqs(h, /\/lavori\/1\/ore\/inizia$/).some(r => r.corpo.operatore === "Marco")), async () => "Inizia non ha mandato l'operatore");
});
sc("consegna-dopo-fattura", {vp: "tel", over: {"GET /api/studio/lavori/1": lavoro("fatturato", {fattura_numero: 12, fattura_anno: 2026})}}, async h => {
  await scheda(h);
  await tocca(h, "#st-dlg .st-lav-primo", {dopo: 300});
  await vero2(async () => (reqs(h, /\/lavori\/1\/stato$/).some(r => r.corpo.stato === "consegnato")), async () => "Consegna non mandata");
});
sc("pronta-dal-basso", {vp: "tel"}, async h => {
  await scheda(h);
  await tocca(h, "#st-dlg .st-lav-primo", {dopo: 350});
  await vero2(async () => (reqs(h, /\/lavori\/1\/stato$/).some(r => r.corpo.stato === "pronto")), async () => "Pronta non mandata");
  await vero2(async () => (await h.page.locator('#st-lav-out a[href^="https://wa.me/"]').count() === 1), async () => "manca il WhatsApp pronto per il cliente");
});
sc("fattura-dal-basso-chiede-e-poi-emette", {vp: "tel", over: {"GET /api/studio/lavori/1": lavoro("pronto")}}, async h => {
  await scheda(h);
  await tocca(h, "#st-dlg .st-lav-primo[data-fattura]");
  vero(h.srv.fatture === 0, "il tasto Fattura da solo non emette");
  const r = await h.page.evaluate(() => document.querySelector("#st-lav-out [data-fattura-si]").getBoundingClientRect().bottom <= innerHeight);
  vero(r, "il «Sì, emetti» è in vista, sopra la barra");
  await tocca(h, "#st-lav-out [data-fattura-si]", {dopo: 400});
  await vero2(async () => (h.srv.fatture === 1 && /emessa/.test(await testoToast(h))), async () => "fattura non emessa");
});
sc("fattura-da-altro-chiude-il-menu", {vp: "tel"}, async h => {
  await scheda(h);
  await tocca(h, "#st-dlg [data-lav-altro]"); await tocca(h, "#st-lav-altro [data-fattura]");
  vero(!(await barra(h)).altroVisibile, "toccata Fattura in «Altro», il menu si chiude");
  vero(await h.page.locator("#st-lav-out [data-fattura-si]").isVisible(), "e si vede la domanda");
});

/* ---------------------------------------------------------------- mini-modulo dei dati fiscali */
const TUTTI = ["codice_fiscale", "indirizzo", "cap", "comune", "provincia"];
sc("fiscali-solo-i-campi-che-mancano", {vp: "tel", over: {"/api/studio/lavori/1/fattura": bloccata(TUTTI)}}, async h => {
  await scheda(h); await fattura(h, false);
  await vero2(async () => (await h.page.locator("#st-fisc-form").count() === 1), async () => "mini-modulo non comparso");
  const nomi = await h.page.$$eval("#st-fisc-form input", l => l.map(i => i.name));
  vero(JSON.stringify(nomi) === JSON.stringify(["cf_piva", "indirizzo", "cap", "comune", "provincia"]), "campi: " + nomi.join(","));
  vero(await h.page.evaluate(() => document.activeElement && document.activeElement.name === "cf_piva"), "il primo campo è pronto per scrivere");
  vero(/Mario Rossi/.test(await h.page.locator("#st-fisc-form").innerText()), "dice di chi sono i dati");
  if (FOTO) await h.page.screenshot({path: path.join(FOTO, "manuale_fiscali_tel.png")});
});
sc("fiscali-solo-cap", {vp: "tel", over: {"/api/studio/lavori/1/fattura": bloccata(["cap"])}}, async h => {
  await scheda(h); await fattura(h, false);
  await vero2(async () => (await h.page.$$eval("#st-fisc-form input", l => l.map(i => i.name).join(",")) === "cap"), async () => "doveva chiedere solo il CAP");
});
sc("fiscali-cf-sbagliato-non-parte", {vp: "tel", over: {"/api/studio/lavori/1/fattura": bloccata(["codice_fiscale"])}}, async h => {
  await scheda(h); await fattura(h, false);
  await h.page.fill('#st-fisc-form [name="cf_piva"]', "RSSMRA80A01F205A");
  await tocca(h, "#st-fisc-form button[type=submit]", {dopo: 250});
  vero(/non torna/.test(await h.page.locator("#st-fisc-e-cf_piva").innerText()), "errore sotto il campo");
  vero(await h.page.getAttribute('#st-fisc-form [name="cf_piva"]', "aria-invalid") === "true", "campo segnato");
  vero(reqs(h, /\/fiscali$/).length === 0 && reqs(h, /\/fattura$/).length === 1, "niente parte con un codice sbagliato");
});
sc("fiscali-cap-corto", {vp: "tel", over: {"/api/studio/lavori/1/fattura": bloccata(["cap", "provincia"])}}, async h => {
  await scheda(h); await fattura(h, false);
  await h.page.fill('#st-fisc-form [name="cap"]', "2009"); await h.page.fill('#st-fisc-form [name="provincia"]', "MI");
  await tocca(h, "#st-fisc-form button[type=submit]", {dopo: 250});
  vero(/5 cifre/.test(await h.page.locator("#st-fisc-e-cap").innerText()) && reqs(h, /\/fiscali$/).length === 0, "CAP corto fermato");
});
sc("fiscali-errore-all-uscita-dal-campo", {vp: "pc", over: {"/api/studio/lavori/1/fattura": bloccata(["codice_fiscale", "cap"])}}, async h => {
  await scheda(h); await fattura(h, false);
  await h.page.fill('#st-fisc-form [name="cap"]', "20O99"); await h.page.focus('#st-fisc-form [name="cf_piva"]');
  await vero2(async () => (/5 cifre/.test(await h.page.locator("#st-fisc-e-cap").innerText())), async () => "nessun avviso uscendo dal campo");
});
sc("fiscali-partita-iva", {vp: "tel", over: {"/api/studio/lavori/1/fattura": bloccata(["codice_fiscale"]),
                                             "/api/studio/clienti/5/fiscali": {json: {ok: true, cliente: {id: 5}, mancano: []}}}}, async h => {
  await scheda(h); await fattura(h, false);
  await h.page.fill('#st-fisc-form [name="cf_piva"]', "IT 123 456 789 03");
  await tocca(h, "#st-fisc-form button[type=submit]", {dopo: 400});
  await vero2(async () => (reqs(h, /\/clienti\/5\/fiscali$/).length === 1), async () => "dati non mandati");
  const c = reqs(h, /\/clienti\/5\/fiscali$/)[0].corpo;
  vero(c.piva === "IT 123 456 789 03" && !("codice_fiscale" in c), "11 cifre = partita IVA: " + JSON.stringify(c));
});
sc("fiscali-salva-e-la-fattura-riparte", {vp: "tel", over: {"/api/studio/clienti/5/fiscali": {json: {ok: true, cliente: {id: 5}, mancano: []}}}}, async h => {
  let n = 0;
  h.srv.over["/api/studio/lavori/1/fattura"] = () => (++n === 1 ? bloccata(TUTTI) : (h.srv.fatture++, h.srv.stati["1"] = "fatturato", {json: {ok: true, numero: "12/2026"}}));
  await scheda(h); await fattura(h, false);
  await h.page.fill('[name="cf_piva"]', "rss mra 80a01 f205x"); await h.page.fill('[name="indirizzo"]', "Via Verdi 1");
  await h.page.fill('[name="cap"]', "20099"); await h.page.fill('[name="comune"]', "Sesto San Giovanni"); await h.page.fill('[name="provincia"]', "Milano");
  await tocca(h, "#st-fisc-form button[type=submit]", {dopo: 500});
  await vero2(async () => (n === 2 && h.srv.fatture === 1), async () => `la fattura non è ripartita (chiamate ${n})`);
  const c = reqs(h, /\/fiscali$/)[0].corpo;
  vero(c.codice_fiscale === "rss mra 80a01 f205x" && c.provincia === "Milano" && c.cap === "20099", "dati mandati: " + JSON.stringify(c));
  await vero2(async () => (await h.page.locator("#st-dlg [data-scarica]").count() >= 1), async () => "dopo la fattura la scheda non mostra Scarica");
  vero(reqs(h, /\/fiscali$/).length === 1, "una sola richiesta di salvataggio");
});
sc("fiscali-errori-del-server-sotto-il-campo", {vp: "tel", over: {"/api/studio/lavori/1/fattura": bloccata(["codice_fiscale", "provincia"]),
    "/api/studio/clienti/5/fiscali": {json: {ok: false, errori: {provincia: "la provincia va con la sigla (es. MI)"}, motivo: "x"}}}}, async h => {
  await scheda(h); await fattura(h, false);
  await h.page.fill('[name="cf_piva"]', "RSSMRA80A01F205X"); await h.page.fill('[name="provincia"]', "Atlantide");
  await tocca(h, "#st-fisc-form button[type=submit]", {dopo: 400});
  await vero2(async () => (/sigla/.test(await h.page.locator("#st-fisc-e-provincia").innerText())), async () => "errore del server non mostrato");
  vero(reqs(h, /\/fattura$/).length === 1, "con l'errore la fattura non riparte");
});
sc("fiscali-server-giu", {vp: "tel", over: {"/api/studio/lavori/1/fattura": bloccata(["cap"]), "/api/studio/clienti/5/fiscali": {status: 500, body: "x"}}}, async h => {
  await scheda(h); await fattura(h, false);
  await h.page.fill('[name="cap"]', "20099");
  await tocca(h, "#st-fisc-form button[type=submit]", {dopo: 400});
  await vero2(async () => ((await testoToast(h)).length > 0), async () => "nessun avviso con il server giù");
  vero(await h.page.locator("#st-fisc-form").count() === 1 && await h.page.inputValue('[name="cap"]') === "20099", "il modulo resta con i dati scritti");
});
sc("fiscali-dati-sbagliati-dice-non-tornano", {vp: "tel", over: {"/api/studio/lavori/1/fattura": bloccata(["piva"], {sbagliati: true, motivo: "per la fattura non sono validi: partita IVA"})}}, async h => {
  await scheda(h); await fattura(h, false);
  await vero2(async () => (/non tornano/.test(await h.page.locator("#st-fisc-form").innerText())), async () => "non dice che i dati non tornano");
  vero(/Partita IVA/.test(await h.page.locator("#st-fisc-form").innerText()), "chiede la partita IVA");
});
sc("fiscali-senza-cliente-solo-motivo", {vp: "tel", over: {"/api/studio/lavori/1/fattura": {json: {ok: false, motivo: "per la fattura mancano: cliente", campi: [], cliente_id: null}}}}, async h => {
  await scheda(h); await fattura(h, false);
  await vero2(async () => (/mancano: cliente/.test(await h.page.locator("#st-lav-out").innerText())), async () => "motivo non mostrato");
  vero(await h.page.locator("#st-fisc-form").count() === 0, "niente modulo senza cliente");
});
sc("fiscali-nome-con-html", {vp: "tel", modo: "xss", over: {"/api/studio/lavori/1/fattura": bloccata(["cap"], {cliente: "Mario " + XSS, cliente_id: '5"><b>'})}}, async h => {
  await scheda(h); await fattura(h, false);
  await vero2(async () => (await h.page.locator("#st-fisc-form").count() === 1), async () => "mini-modulo non comparso");
  vero(/<img src=x/.test(await h.page.locator("#st-fisc-form").innerText()), "il nome si vede come testo");
});
sc("fiscali-doppio-tocco-una-richiesta", {vp: "tel", over: {"/api/studio/lavori/1/fattura": bloccata(["cap"])}}, async h => {
  h.srv.ritardo["/api/studio/clienti/5/fiscali"] = 500;
  h.srv.over["/api/studio/clienti/5/fiscali"] = {json: {ok: false, errori: {cap: "il CAP ha 5 cifre"}}};
  await scheda(h); await fattura(h, false);
  await h.page.fill('[name="cap"]', "20099");
  const b = h.page.locator("#st-fisc-form button[type=submit]");
  await b.click(); await b.click({force: true, timeout: 400}).catch(() => {}); await b.click({force: true, timeout: 400}).catch(() => {});
  await h.page.waitForTimeout(900);
  vero(reqs(h, /\/fiscali$/).length === 1, "tre tocchi, richieste: " + reqs(h, /\/fiscali$/).length);
});
sc("fiscali-tel360-comodo", {vp: "tel360", over: {"/api/studio/lavori/1/fattura": bloccata(TUTTI)}}, async h => {
  await scheda(h); await fattura(h, false);
  const r = await h.page.evaluate(() => [...document.querySelectorAll("#st-fisc-form input, #st-fisc-form button")].map(e => { const b = e.getBoundingClientRect(); return [b.left, b.right - innerWidth, b.height]; }));
  vero(r.length === 6 && r.every(([l, fuori, hh]) => l >= 0 && fuori <= 1 && hh >= 44), "campi grandi e dentro lo schermo " + JSON.stringify(r));
  vero(await h.page.evaluate(() => document.querySelector('[name="cap"]').inputMode === "numeric"), "il CAP apre la tastiera dei numeri");
});

/* ---------------------------------------------------------------- fattura veloce dalla lista (Passaggi) e permute */
sc("lista-fattura-bloccata-apre-il-modulo", {vp: "tel", html: conModuli("studio_passaggi.js"),
    over: {"/api/studio/lavori/2/fattura": {json: {ok: false, motivo: "per la fattura mancano: CAP", campi: ["cap"], cliente_id: 5, cliente: "Anna Bianchi"}}}}, async h => {
  await tab(h, "officina");
  await tocca(h, '[data-lavoro="2"] [data-pg-fattura]'); await tocca(h, "[data-pg-fattura-si]", {dopo: 600});
  await vero2(async () => (await dialogAperto(h) && await h.page.locator("#st-fisc-form [name=cap]").count() === 1), async () => "la scheda con il mini-modulo non si è aperta");
});
const PERMUTE = {json: {regole: {}, nomi_regole: {}, tabella: [], permute: [
  {id: 1, titolo: "VW Golf", km: 120000, cliente: "Mario Rossi", targa: "AB123CD", stato: "valutata", aggiornato: "2026-12-11T14:30+01:00", prezzo_max: 9000, offerta: 8000},
  {id: 2, titolo: "Fiat Panda", km: 90000, cliente: null, targa: null, stato: "bozza", aggiornato: "2025-03-02T08:00+01:00"}]}};
sc("permute-date-italiane", {vp: "tel", html: conModuli("studio_permuta.js"), over: {"/api/studio/permuta": PERMUTE}}, async h => {
  await tab(h, "permuta");
  const t = await h.page.locator("#st-pannello").innerText();
  vero(/11\/12\/2026|ieri|oggi/.test(t) && /02\/03\/2025/.test(t), "date all'italiana: " + t.slice(0, 300));
  vero(!/\d{4}-\d{2}-\d{2}/.test(t), "nessuna data a macchina (AAAA-MM-GG)");
});

/* ---------------------------------------------------------------- esecuzione */
if (process.argv[2] === "--elenco") { process.stdout.write(JSON.stringify(SC.map(s => s.nome))); process.exit(0); }
process.on("uncaughtException", e => process.stderr.write("eccezione playwright: " + String(e && e.message || e).split("\n")[0] + "\n"));
(async () => {
  let browser = await chromium.launch();
  const lista = SC.filter(s => !SOLO || s.nome.includes(SOLO));
  const risultati = [];
  for (const s of lista) {
    let h = null, err = [];
    for (let prova = 0; prova < 2; prova++) {
      h = null; err = [];
      try {
        if (!browser.isConnected()) browser = await chromium.launch();
        h = await apri(browser, s.opt); await s.fn(h); await h.page.waitForTimeout(80);
      } catch (e) { err.push(String(e && e.message || e).split("\n")[0]); }
      try { if (h) err.push(...await controlliFinali(h)); } catch (e) { err.push("controlli: " + e.message); }
      try { if (h) await h.ctx.close(); } catch (e) {}
      if (browser.isConnected() && !err.some(x => /crash|Timeout .*exceeded|closed/i.test(x))) break;
    }
    risultati.push({nome: s.nome, ok: !err.length, errori: [...new Set(err)]});
  }
  await browser.close();
  const testo = JSON.stringify({scenari: risultati}, null, 1);
  if (OUT === "-") process.stdout.write(testo); else fs.writeFileSync(OUT, testo);
  const ko = risultati.filter(r => !r.ok);
  process.stderr.write(`scenari ${risultati.length}, falliti ${ko.length}\n` + ko.map(r => ` - ${r.nome}: ${r.errori.join(" ; ")}`).join("\n") + "\n");
})().catch(e => { process.stderr.write("ERRORE " + (e.stack || e) + "\n"); process.exit(2); });
