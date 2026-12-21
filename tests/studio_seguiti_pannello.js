/* 15/12 (titolare: «se sta lavorando ci deve essere la rotellina e quando finisce mi deve avvisare completamente da
   solo»): il pannello piccolo di Jarvis e la voce. La pagina vera (studio.html + studio.js) con le API finte:
   - la risposta di /api/studio/chiedi porta `seguiti` -> subito la riga «Sto lavorando: …» con la rotellina;
   - /api/studio/seguiti si rilegge da solo (3 s nel primo minuto, poi 6), riprova dopo un errore di rete e si ferma
     quando non c'è più niente in corso;
   - all'esito la riga diventa il testo finale con i link, un avviso solo, «visto» al server, nessun alert;
   - a voce solo se la voce è attiva e Jarvis è libero; al ricaricamento l'esito compare senza parlare.
   Uso: node tests/studio_seguiti_pannello.js */
const {chromium} = require("playwright"), assert = require("node:assert/strict");
const FILE = ["studio", "studio.js", "studio_jarvis_stato.js", "studio_voce_classica.js", "studio_argento.js", "studio.css", "studio_base.css", "studio_argento.css"];
const S5 = {id: 5, titolo: "pubblico il video su YouTube", stato: "in_corso", avanzamento: "", testo: "", link: []};
const FINE = {...S5, stato: "finito", testo: "Il video Golf è online su YouTube.",
              link: [{tipo: "link", url: "https://www.youtube.com/shorts/abc", testo: "Apri su YouTube"},
                     {tipo: "foto", url: "/api/studio/video/file/1", testo: "Anteprima"}]};

async function apri(b, copione) {
  /* copione.seguiti: le risposte di GET /api/studio/seguiti, una per lettura ("rete" = errore di rete); finite = l'ultima */
  const p = await b.newPage();
  p.visti = []; p.letture = 0; p.errori = []; p.dialoghi = 0;
  p.on("pageerror", e => p.errori.push(String(e.message || e)));
  p.on("dialog", d => { p.dialoghi++; d.dismiss().catch(() => {}); });
  await p.route("http://studio.test/**", r => {
    const u = new URL(r.request().url()), nome = u.pathname.split("/").pop();
    if (FILE.includes(nome) && !u.pathname.startsWith("/api/")) return r.fulfill({path: "dealfinder/web/static/scovo/" + (nome === "studio" ? "studio.html" : nome)});
    if (u.pathname === "/api/studio/seguiti") {
      const x = copione.seguiti[Math.min(p.letture++, copione.seguiti.length - 1)];
      return x === "rete" ? r.abort("failed") : r.fulfill({json: {seguiti: x}});
    }
    if (u.pathname === "/api/studio/seguiti/visto") { p.visti.push(JSON.parse(r.request().postData() || "{}")); return r.fulfill({json: {ok: true}}); }
    if (u.pathname === "/api/studio/chiedi") return r.fulfill({json: copione.chiedi || {risposta: "Va bene."}});
    return r.fulfill({json: {}});
  });
  await p.addInitScript(() => {
    localStorage.setItem("scovo.token", JSON.stringify("test"));
    /* i tempi del giro (2,5 s all'apertura, 3 s, 6 s, 0,3 s al ritorno) corrono in fretta e si ricordano */
    const vero = window.setTimeout; window.__attese = [];
    window.setTimeout = (f, ms, ...a) => { if ([2500, 3000, 6000, 300].includes(ms)) { window.__attese.push(ms); ms = 40; } return vero(f, ms, ...a); };
  });
  await p.goto("http://studio.test/studio");
  await p.waitForFunction(() => window.__attese.includes(2500));       /* la pagina è partita e ha chiesto i seguiti */
  await p.evaluate(() => {
    window.__detto = []; window.__toast = []; window.__vibra = 0;
    /* solo qui nel test (la funzione vera non si tocca): ricorda la frase e, come la vera, a fine frase torna libera */
    parla = async t => { window.__detto.push(t); statoVoce("", ""); return true; };
    const t0 = toast; toast = (m, tipo) => { window.__toast.push(m); return t0(m, tipo); };
    navigator.vibrate = () => { window.__vibra++; return true; };
    S.fuori = false; S.libere = false; S.silenzio = false;
  });
  return p;
}
const riga = p => p.evaluate(() => { const d = document.querySelector("#st-chat .st-msg.st-seguito"); return d ? d.textContent : null; });
const fermo = async p => { const n = p.letture; await p.waitForTimeout(400); return p.letture === n; };

(async () => {
  const b = await chromium.launch();
  try {
    /* 1) dal pannello, scritto: rotellina subito, avanzamento, errore di rete, esito con il link, visto, poi silenzio */
    let p = await apri(b, {chiedi: {risposta: "Fatto: lo pubblico subito su YouTube. Qui sotto vedi come va.", seguiti: [S5]},
                           seguiti: [[], [{...S5, avanzamento: "pubblicazione · carico su YouTube"}], "rete", [FINE], []]});
    await p.waitForFunction(() => window.__attese.length >= 1);
    assert.ok(await fermo(p), "senza lavori in corso non si rilegge");
    assert.equal(p.letture, 1); assert.equal(await riga(p), null);
    await p.evaluate(() => { window.__attese.length = 0; chiedi("pubblica il video della Golf su YouTube"); });
    await p.waitForSelector("#st-chat .st-msg.st-seguito");
    const ordine = await p.evaluate(() => [...document.querySelectorAll("#st-chat .st-msg")].map(d => d.className.replace("st-msg ", "")));
    assert.deepEqual(ordine.slice(-3), ["io", "lui", "lui st-seguito"], "la riga con la rotellina sta dopo la risposta");
    assert.equal(await p.evaluate(() => getComputedStyle(document.querySelector(".st-seguito"), "::before").animationName), "st-gira");
    await p.waitForFunction(() => /carico su YouTube/.test((document.querySelector(".st-seguito") || {}).textContent || ""));
    assert.equal(await riga(p), "Sto lavorando: pubblico il video su YouTube · pubblicazione · carico su YouTube…");
    await p.waitForFunction(() => !document.querySelector(".st-seguito"));          /* l'esito è arrivato DA SOLO (dopo l'errore di rete) */
    const fine = await p.evaluate(() => { const d = [...document.querySelectorAll("#st-chat .st-msg.lui")].pop();
      return {testo: d.firstChild.textContent, link: [...d.querySelectorAll("a")].map(a => [a.textContent, a.getAttribute("href"), a.target]),
              toast: window.__toast, detto: window.__detto, vibra: window.__vibra, attese: window.__attese}; });
    assert.equal(fine.testo, "Il video Golf è online su YouTube.");
    assert.deepEqual(fine.link, [["Apri su YouTube", "https://www.youtube.com/shorts/abc", "_blank"]]);       /* la foto no */
    assert.deepEqual(fine.toast, ["Jarvis: Il video Golf è online su YouTube."]);     /* un avviso solo */
    assert.deepEqual(fine.detto.filter(t => /online/.test(t)), []);                   /* voce non attiva: non parla da solo */
    assert.ok(fine.vibra >= 0);
    assert.ok(fine.attese.includes(3000) && fine.attese.includes(6000), "3 s nel giro normale, 6 s dopo l'errore di rete: " + fine.attese);
    await p.waitForFunction(() => true); await p.waitForTimeout(150);
    assert.deepEqual(p.visti, [{letti: [5]}]);
    assert.ok(await fermo(p), "a lavoro finito ci si ferma");
    assert.equal(p.letture, 4); assert.equal(p.dialoghi, 0); assert.deepEqual(p.errori, []);
    /* una lettura vecchia non riaccende la rotellina e non avvisa due volte */
    await p.evaluate(s => seguitiMostra([s]), S5);
    await p.evaluate(s => seguitiMostra([s], true), FINE);
    assert.equal(await riga(p), null); assert.equal((await p.evaluate(() => window.__toast)).length, 1);
    /* dopo il primo minuto si rilegge ogni 6 secondi */
    await p.evaluate(s => { window.__attese.length = 0; SG.da = Date.now() - 61000; seguitiMostra([{...s, id: 6}]); }, S5);
    assert.deepEqual((await p.evaluate(() => window.__attese)).slice(0, 1), [6000]);
    /* i messaggi della Chat grande (altra forma, senza `stato`) non diventano righe del pannello */
    const prima = await p.evaluate(() => document.querySelectorAll("#st-chat .st-msg").length);
    await p.evaluate(() => mostraRisposta({risposta: "", seguiti: [{id: 99, ruolo: "assistant", testo: "Sto lavorando", in_corso: "x"}]}));
    assert.equal(await p.evaluate(() => document.querySelectorAll("#st-chat .st-msg").length), prima + 1);
    await p.close();

    /* 2) voce attiva e Jarvis libero: l'esito lo dice a voce; se sta già parlando no (segnale discreto) */
    p = await apri(b, {chiedi: {risposta: "Fatto.", seguiti: [S5]}, seguiti: [[], [FINE], []]});
    await p.evaluate(() => { S.libere = true; $("st").dataset.voce = ""; chiedi("pubblica il video", true); });
    await p.waitForFunction(() => window.__toast.length === 1);
    assert.deepEqual(await p.evaluate(() => window.__detto), ["Fatto.", "Il video Golf è online su YouTube."]);
    await p.evaluate(s => { window.__detto.length = 0; S.audio = {pause() {}}; seguitiMostra([{...s, id: 7}]); seguitiMostra([{...s, id: 7, stato: "finito", testo: "Il video Panda non è riuscito: manca la musica."}]); }, S5);
    assert.deepEqual(await p.evaluate(() => window.__detto), []);
    assert.equal(await p.evaluate(() => [...document.querySelectorAll("#st-chat .st-msg.lui")].pop().textContent), "Il video Panda non è riuscito: manca la musica.");
    assert.deepEqual(p.errori, []); assert.equal(p.dialoghi, 0);
    await p.close();

    /* 3) pagina ricaricata a lavoro finito: l'esito non visto compare da solo, senza voce, e si segna visto */
    p = await apri(b, {seguiti: [[FINE], []]});
    await p.evaluate(() => { S.libere = true; });
    await p.waitForFunction(() => /online su YouTube/.test(document.getElementById("st-chat").textContent));
    await p.waitForTimeout(150);
    assert.deepEqual(p.visti, [{letti: [5]}]);
    assert.deepEqual(await p.evaluate(() => window.__detto), []);
    assert.ok(await fermo(p)); assert.equal(p.letture, 1); assert.deepEqual(p.errori, []);
    await p.close();

    /* 4) pagina ricaricata a lavoro ancora in corso: la rotellina torna e il giro riparte da solo */
    p = await apri(b, {seguiti: [[S5], [S5], [FINE], []]});
    await p.waitForFunction(() => /online su YouTube/.test(document.getElementById("st-chat").textContent));
    assert.ok(p.letture >= 3); assert.equal(await riga(p), null); assert.deepEqual(p.errori, []);
    await p.close();
    console.log("OK studio_seguiti_pannello: rotellina subito, esito da solo, un avviso, visto, voce solo se libera");
  } finally { await b.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
