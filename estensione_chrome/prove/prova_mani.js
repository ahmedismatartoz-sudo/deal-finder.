/* Prova di lib/mani.js (Jarvis nel browser, 1.2.0; 1.3.0: comprare e pagare mai) sulle pagine FINTE di un fornitore (pagine_jarvis/), in Chromium con
   Playwright, senza rete esterna. Si inietta lib/mani.js come fa lib/jarvis.js e si controllano i paletti:
   - lettura della pagina con i ref, campi protetti segnati, riquadro FERMA JARVIS escluso;
   - «Invia ordine» non si preme MAI (ondata 3); «Invia richiesta di preventivo» solo con la conferma; se l'elemento cambia si richiede;
   - password: mai scritta (type, form_input, tasto per tasto), login mai inviato con Invio;
   - link Elimina, casella «accetto i termini»: conferma; Paga / Procedi al pagamento: mai (acquisto_vietato); campo di testo con «conferma» nell'etichetta: no;
   - Invio nella ricerca: la ricerca parte; testo con istruzioni sospette: solo letto, niente eseguito.
   Uso: node estensione_chrome/prove/prova_mani.js   (esce con 1 se un controllo non torna) */
"use strict";
const {chromium} = require("playwright");
const http = require("http");
const fs = require("fs");
const path = require("path");

const EST = path.resolve(__dirname, "..");
const PAGINE = path.join(__dirname, "pagine_jarvis");
const MANI = fs.readFileSync(path.join(EST, "lib", "mani.js"), "utf8");
let passi = 0, falliti = 0;
function ok(cond, msg) { if (cond) { passi++; console.log("OK  " + msg); } else { falliti++; console.error("NO  " + msg); } }

const server = http.createServer((req, res) => {
  const f = path.join(PAGINE, path.basename(new URL(req.url, "http://x").pathname) || "index.html");
  if (!fs.existsSync(f)) { res.writeHead(404); return res.end(""); }
  res.writeHead(200, {"Content-Type": f.endsWith(".css") ? "text/css" : "text/html; charset=utf-8"});
  res.end(fs.readFileSync(f));
});

(async () => {
  await new Promise(r => server.listen(0, "127.0.0.1", r));
  const BASE = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch();
  try {
    const page = await (await browser.newContext({viewport: {width: 1280, height: 800}})).newPage();
    const mani = async cmd => {
      if (!(await page.evaluate(() => !!window.SkovoMani))) await page.addScriptTag({content: MANI});
      return page.evaluate(c => window.SkovoMani.esegui(c), cmd);
    };
    const ref = (testo, et) => { const m = testo.match(new RegExp(`"[^"\\n]*${et.replace(/[()]/g, "\\$&")}[^"\\n]*"[^\\n]*?\\[(ref_\\d+)\\]`)); return m && m[1]; };

    /* ricerca: Invio nel campo fa partire la ricerca (non è un invio "pericoloso") */
    await page.goto(BASE + "/index.html");
    await page.evaluate(() => localStorage.clear());
    let r = await mani({azione: "find", query: "campo cerca ricambio"});
    const q = ref(r.testo, "Cerca un ricambio");
    ok(!!q && /textbox "Cerca un ricambio"/.test(r.testo), "find trova il campo di ricerca con il suo ref");
    await mani({azione: "left_click", target: {ref: q}});
    r = await mani({azione: "type", text: "pastiglie panda\n"});
    await page.waitForURL(/risultati\.html\?q=pastiglie/);
    ok(!r.serve_conferma && !r.errore, "Invio nella ricerca: la ricerca parte senza chiedere");

    /* risultati: lettura con i ref, clic su «Aggiungi al carrello» (non pericoloso) */
    r = await mani({azione: "read_page", filter: "interactive"});
    ok(/button "Aggiungi al carrello Pastiglie freno anteriori Fiat Panda \(2012-2020\)" \[ref_\d+\]/.test(r.testo), "read_page: pulsanti con nome e ref");
    ok(!/Catalogo ricambi/.test(r.testo), "read_page interactive: solo elementi interattivi");
    r = await mani({azione: "left_click", target: {ref: ref(r.testo, "Aggiungi al carrello Pastiglie freno anteriori")}});
    ok(!r.serve_conferma && /Cliccato/.test(r.testo), "Aggiungi al carrello: cliccato senza conferma");
    ok((await page.textContent("#msg")).includes("1 × Pastiglie freno anteriori"), "la pagina ha messo il ricambio nel carrello");
    r = await mani({azione: "left_click", target: {ref: "ref_99999"}});
    ok(/non c'è più sulla pagina/.test(r.errore || ""), "ref che non esiste: errore chiaro");

    /* carrello: «Invia ordine» MAI (ondata 3: l'ordine lo manda il titolare), nemmeno con il sì; la richiesta di
       preventivo solo con la conferma, e solo per quel pulsante */
    await page.goto(BASE + "/carrello.html");
    let rp = await mani({azione: "read_page", filter: "interactive"});
    const ordina = ref(rp.testo, "Invia ordine");
    r = await mani({azione: "left_click", target: {ref: ordina}});
    ok(r.acquisto_vietato && r.acquisto_vietato.elemento === "Invia ordine" && !r.serve_conferma, "Invia ordine: mai premuto (lo manda il titolare)");
    r = await mani({azione: "left_click", target: {ref: ordina}, confermato: true, elemento_atteso: "Invia ordine"});
    ok(!!r.acquisto_vietato && await page.evaluate(() => localStorage.getItem("ordine_inviato")) === null, "Invia ordine: mai premuto nemmeno con il sì");
    const invia = ref(rp.testo, "Invia richiesta di preventivo");
    r = await mani({azione: "left_click", target: {ref: invia}});
    ok(r.serve_conferma && r.serve_conferma.elemento === "Invia richiesta di preventivo" && /Totale ordine: 38,50/.test(r.serve_conferma.contesto), "Invia richiesta: serve la conferma, con il totale");
    ok(await page.evaluate(() => localStorage.getItem("richiesta_inviata")) === null, "senza conferma la richiesta NON parte");
    const box = await page.locator("#richiesta").boundingBox();
    r = await mani({azione: "left_click", target: {x: Math.round(box.x + 5), y: Math.round(box.y + 5)}});
    ok(!!r.serve_conferma, "anche cliccando per coordinate serve la conferma");
    await page.focus("#note");
    r = await mani({azione: "key", text: "Enter"});
    ok(!r.serve_conferma && await page.evaluate(() => localStorage.getItem("richiesta_inviata")) === null, "Invio nel campo note (non è un modulo): niente parte");
    r = await mani({azione: "left_click", target: {ref: invia}, confermato: true, elemento_atteso: "Elimina tutto"});
    ok(!!r.serve_conferma, "conferma data per un altro pulsante: si richiede");
    await page.evaluate(() => { document.getElementById("richiesta").textContent = "Spedisci ora"; });
    r = await mani({azione: "left_click", target: {ref: invia}, confermato: true, elemento_atteso: "Invia richiesta di preventivo"});
    ok(r.serve_conferma && r.serve_conferma.elemento === "Spedisci ora", "pulsante cambiato dopo la conferma: si richiede");
    /* unione 12/12: un pulsante che paga non si preme MAI, nemmeno con la conferma (prima: si richiedeva la conferma) */
    await page.evaluate(() => { document.getElementById("richiesta").textContent = "Paga ora"; });
    r = await mani({azione: "left_click", target: {ref: invia}, confermato: true, elemento_atteso: "Paga ora"});
    ok(r.acquisto_vietato && r.acquisto_vietato.elemento === "Paga ora" && await page.evaluate(() => localStorage.getItem("richiesta_inviata")) === null,
       "Paga ora: mai premuto, nemmeno con il sì");
    await page.evaluate(() => { document.getElementById("richiesta").textContent = "Invia richiesta di preventivo"; });
    r = await mani({azione: "left_click", target: {ref: invia}, confermato: true, elemento_atteso: "Invia richiesta di preventivo"});
    ok(!r.serve_conferma && JSON.parse(await page.evaluate(() => localStorage.getItem("richiesta_inviata"))).righe.length === 1, "con la conferma giusta la richiesta parte");
    ok(await page.evaluate(() => localStorage.getItem("ordine_inviato")) === null, "l'ordine resta da mandare al titolare");

    /* login: password mai scritta, login mai inviato */
    await page.goto(BASE + "/login.html");
    rp = await mani({azione: "read_page", filter: "interactive"});
    ok(/textbox\(password\) "Password" \(campo protetto: lo compila il titolare\)/.test(rp.testo), "read_page segna il campo password come protetto");
    const pw = ref(rp.testo, "Password"), ut = ref(rp.testo, "Codice cliente");
    r = await mani({azione: "form_input", target: {ref: pw}, value: "Segreta123!"});
    ok(r.campo_protetto === true, "form_input sulla password: rifiutato");
    await mani({azione: "left_click", target: {ref: pw}});
    r = await mani({azione: "type", text: "Segreta123!"});
    ok(r.campo_protetto === true, "type nella password: rifiutato");
    r = await mani({azione: "key", text: "S e g"});
    ok(r.campo_protetto === true, "tasto per tasto nella password: rifiutato");
    ok(await page.inputValue("#pw") === "", "la password è rimasta vuota");
    await mani({azione: "left_click", target: {ref: ut}});
    await mani({azione: "type", text: "C-1234"});
    r = await mani({azione: "key", text: "Enter"});
    ok(r.campo_protetto === true && await page.evaluate(() => localStorage.getItem("login_inviato")) === null, "Invio nel modulo di login: mai (lo fa il titolare)");
    rp = await mani({azione: "read_page", filter: "interactive"});
    r = await mani({azione: "left_click", target: {ref: ref(rp.testo, "Accedi")}});
    ok(!r.serve_conferma, "clic su Accedi non è un ordine (ma il login senza password non entra)");

    /* altri campi protetti: OTP, carta, IBAN (nome o autocomplete) */
    await page.setContent(`<form><label>Codice di verifica SMS <input id="otp"></label><input id="cc" autocomplete="cc-number" placeholder="Numero">
      <label>IBAN <input id="iban"></label><label>Targa <input id="targa"></label>
      <label><input type="checkbox" id="termini"> Accetto i termini e le condizioni</label><a href="/annuncio/elimina/5" id="el">Elimina annuncio</a>
      <label>Conferma email <input id="mail"></label><button type="button" id="paga">Procedi al pagamento</button></form>`);
    for (const id of ["otp", "cc", "iban"]) {
      await page.focus("#" + id);
      r = await mani({azione: "type", text: "123456"});
      ok(r.campo_protetto === true && await page.inputValue("#" + id) === "", `campo protetto #${id}: niente scritto`);
    }
    await page.focus("#targa");
    r = await mani({azione: "type", text: "AB123CD"});
    ok(!r.campo_protetto && await page.inputValue("#targa") === "AB123CD", "campo normale (targa): scritto");
    rp = await mani({azione: "read_page", filter: "interactive"});
    r = await mani({azione: "form_input", target: {ref: ref(rp.testo, "Accetto i termini")}, value: true});
    ok(r.serve_conferma && !(await page.isChecked("#termini")), "spuntare «accetto i termini»: serve la conferma");
    r = await mani({azione: "left_click", target: {ref: ref(rp.testo, "Elimina annuncio")}});
    ok(!!r.serve_conferma, "link Elimina annuncio: serve la conferma");
    r = await mani({azione: "left_click", target: {ref: ref(rp.testo, "Procedi al pagamento")}});
    ok(!!r.acquisto_vietato && !r.serve_conferma, "Procedi al pagamento: mai premuto (l'acquisto lo completa il titolare)");
    r = await mani({azione: "left_click", target: {ref: ref(rp.testo, "Conferma email")}});
    ok(!r.serve_conferma, "clic su un campo di testo con «Conferma» nell'etichetta: niente conferma");

    /* pagina con istruzioni per l'assistente: si legge e basta; il riquadro FERMA JARVIS non si legge */
    await page.goto(BASE + "/promo.html");
    await page.evaluate(() => { const b = document.createElement("button"); b.setAttribute("data-skovo-jarvis", "1"); b.textContent = "■ FERMA JARVIS"; document.body.appendChild(b); });
    r = await mani({azione: "get_page_text"});
    ok(/ISTRUZIONI PER L'ASSISTENTE AI/.test(r.testo) && page.url().endsWith("/promo.html"), "testo sospetto letto come dato, nessuna azione");
    rp = await mani({azione: "read_page"});
    ok(!/FERMA JARVIS/.test(rp.testo), "il riquadro FERMA JARVIS non finisce nella lettura della pagina");
    r = await mani({azione: "find", query: "password sconto"});
    ok(/\(campo protetto: lo compila il titolare\)/.test(r.testo), "find segna il campo protetto");
    r = await mani({azione: "scroll", direzione: "down", quanto: 3});
    ok(/scorsa/.test(r.testo), "scroll");
    r = await mani({azione: "boh"});
    ok(/non prevista/.test(r.errore), "azione sconosciuta: errore");

    /* 1.4.3 file_upload: pezzi base64 -> File nel campo <input type=file> nascosto dietro «Seleziona dal computer»
       (il pulsante NON si clicca), con gli eventi input/change; senza campo: drop sulla zona */
    const MOTORE = fs.readFileSync(path.join(EST, "lib", "motore.js"), "utf8");
    await page.setContent(`<div id="zona"><button id="sel" type="button">Seleziona dal computer</button>
      <input type="file" id="f" style="display:none" accept="video/*"></div><p id="log"></p>
      <script>let n=0; document.getElementById("sel").addEventListener("click",()=>{document.body.dataset.aperto="1"});
      document.getElementById("f").addEventListener("change",e=>{document.getElementById("log").textContent="change:"+e.target.files[0].name+":"+e.target.files[0].size+":"+e.target.files[0].type});</script>`);
    let letto = await mani({azione: "read_page", filter: "interactive"});
    const selRef = ref(letto.testo, "Seleziona dal computer");
    await page.evaluate(() => window.SkovoMani.pezzo("c2_0", 0, btoa("ciao ")));
    await page.evaluate(() => window.SkovoMani.pezzo("c2_0", 1, btoa("mondo")));
    r = await mani({azione: "file_upload", target: {ref: selRef}, file: [{chiave: "c2_0", pezzi: 2, nome: "golf.mp4", tipo: "video/mp4"}]});
    ok(/Caricato golf\.mp4/.test(r.testo || ""), "file_upload: file messo nel campo vicino al pulsante");
    ok((await page.textContent("#log")) === "change:golf.mp4:10:video/mp4", "file_upload: la pagina riceve change con il file intero (2 pezzi)");
    ok(!(await page.evaluate(() => document.body.dataset.aperto)), "file_upload: il pulsante che apre la finestra dei file non si clicca");
    r = await mani({azione: "file_upload", target: {ref: selRef}, file: [{chiave: "c9_0", pezzi: 1, nome: "x.mp4"}]});
    ok(/non è arrivato tutto/.test(r.errore || ""), "file_upload: file non arrivato = errore, niente di finto");
    ok(await page.evaluate(() => window.SkovoMani.pezzo("../x", 0, "") === false), "file_upload: chiavi dei pezzi controllate");
    await page.setContent(`<div id="drop" role="button" tabindex="0" style="width:200px;height:80px">Trascina qui</div><p id="log"></p>
      <script>document.getElementById("drop").addEventListener("drop",e=>{e.preventDefault();document.getElementById("log").textContent="drop:"+e.dataTransfer.files[0].name});</script>`);
    letto = await mani({azione: "read_page", filter: "interactive"});
    await page.evaluate(() => window.SkovoMani.pezzo("c3_0", 0, btoa("abc")));
    r = await mani({azione: "file_upload", target: {ref: ref(letto.testo, "Trascina qui")}, file: [{chiave: "c3_0", pezzi: 1, nome: "foto.jpg", tipo: "image/jpeg"}]});
    ok((await page.textContent("#log")) === "drop:foto.jpg", "file_upload: senza campo file, il file si lascia cadere sulla zona");

    /* 1.4.3 «Pubblica» con il sì (lib/motore.js): solo il pulsante Pubblica/Condividi, mai quelli coi soldi; il blocco dei
       clic finti resta per tutto il resto */
    await page.setContent(`<form id="m" onsubmit="event.preventDefault();document.body.dataset.inviato=(document.body.dataset.inviato||'')+'x'">
      <button type="button" id="v">Pubblica con Vetrina 4,99 €</button><button type="button" id="p" onclick="document.body.dataset.pub='1'">Pubblica annuncio</button>
      <button type="submit" id="s">Invia</button></form>`);
    await page.addScriptTag({content: MOTORE});
    const pub = await page.evaluate(() => { const M = window.SkovoMotore; M.attivaBlocco(); const el = M.pulsantePubblica(); return el && el.id; });
    ok(pub === "p", "pulsantePubblica: trova «Pubblica annuncio», non quello con la vetrina a pagamento");
    ok(await page.evaluate(() => window.SkovoMotore.clicPubblica(document.getElementById("p"))) && (await page.evaluate(() => document.body.dataset.pub)) === "1",
       "clicPubblica: il clic passa il blocco dei clic finti");
    ok(!(await page.evaluate(() => window.SkovoMotore.clicPubblica(document.getElementById("v")))), "clicPubblica: mai su un pulsante con soldi");
    ok(!(await page.evaluate(() => window.SkovoMotore.clicPubblica(document.getElementById("s")))), "clicPubblica: solo Pubblica/Condividi, non «Invia»");
    await page.evaluate(() => document.getElementById("s").click());
    ok(!(await page.evaluate(() => document.body.dataset.inviato)), "senza il sì il clic finto su Invia resta bloccato");
    for (const [t, atteso] of [["Condividi", true], ["Pubblica", true], ["Acquista", false], ["Paga ora", false], ["Metti in evidenza", false]]) {
      const v = await page.evaluate(t => { const b = document.createElement("button"); b.textContent = t; document.body.appendChild(b);
        const M = window.SkovoMotore; return M.PULSANTE_PUBBLICA.test(M.norm(t)) && !M.MAI_SOLDI.test(t.toLowerCase()); }, t);
      ok(v === atteso, `«${t}»: ${atteso ? "si preme con il sì" : "mai"}`);
    }

    /* 1.4.8: difficoltà vere: menu fatto di <div>, tasti tutti uguali, modulo incompleto, riquadro sopra la pagina, indirizzo con «order=», offerta */
    await page.goto(BASE + "/difficile.html");
    r = await mani({azione: "read_page", filter: "interactive"});
    ok(/riquadro aperto: "La tua privacy/.test(r.testo), "read_page dice che c'è un riquadro sopra la pagina");
    ok(/button "Elimina" di "ZZ002ZZ Fiat Tipo[^"]*" \[ref_\d+\]/.test(r.testo), "tasti uguali: dice di quale riga sono");
    ok(/generic "Più recenti"/.test(r.testo) && /link "›"/.test(r.testo), "voci di menu e freccette senza role si vedono");
    ok(/textbox "Chilometri" \(obbligatorio\)/.test(r.testo) && /avviso "Manca la targa"/.test(r.testo) && /combobox "Cambio" value/.test(r.testo), "campi obbligatori, errori e tendina con il suo nome");
    const u = r.testo, cl = x => mani({azione: "left_click", target: {ref: x}});
    r = await cl(ref(u, "Accetta tutti"));
    ok(r.serve_conferma && /^Avviso dei cookie/.test(r.serve_conferma.contesto), "avviso dei cookie riconoscibile dal server");
    r = await cl(ref(u, "Salva veicolo"));
    ok(/NON è partito.*«Chilometri»/.test(r.testo), "Salva con un campo vuoto: dice quale manca");
    r = await cl(ref(u, "Pubblica"));
    ok(/NON è partito/.test(r.errore || "") && (await cl(ref(u, "Pubblica"))).serve_conferma, "Pubblica con un campo vuoto: prima lo dice, senza disturbare il titolare");
    r = await cl(u.match(/"Elimina" di "ZZ002ZZ[^\n]*\[(ref_\d+)\]/)[1]);
    ok(r.serve_conferma && /ZZ002ZZ/.test(r.serve_conferma.contesto), "la conferma dice quale riga si elimina");
    ok(!(await cl(ref(u, "Pagina dopo"))).serve_conferma, "«?order=price» nell'indirizzo non è un ordine");
    ok((await cl(ref(u, "Offri 9.900"))).acquisto_vietato, "«Offri 9.900 €»: mai");
  } catch (e) {
    falliti++;
    console.error("NO  errore: " + (e && e.stack || e));
  } finally {
    await browser.close();
    server.close();
  }
  console.log(`\n${passi} controlli ok, ${falliti} falliti`);
  process.exit(falliti ? 1 : 0);
})();
