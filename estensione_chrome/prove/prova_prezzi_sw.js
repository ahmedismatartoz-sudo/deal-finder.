/* Prova del service worker (background.js) per "aggiorna prezzo sui portali" (12/12), in Node con un chrome finto,
   un orologio finto e un gestionale finto (fetch): ritmi e passaggi, senza browser e senza rete.
   - dalle 22 alle 8 (ora di Roma) non si chiede la coda e non si apre niente;
   - un annuncio alla volta; dopo un esito la pausa "umana" (45-120 s) prima del prossimo;
   - prima di aprire si chiede "inizio" al gestionale; se dice di no (prezzo cambiato, tetto) non si apre la scheda;
   - tetto al giorno per portale anche nell'estensione;
   - aggiornato: esito al gestionale e scheda chiusa; intervento: scheda lasciata aperta e notifica;
   - Facebook: si apre direttamente la pagina di modifica; pagina fuori dal portale = intervento; tempo scaduto = errore.
   Uso: node estensione_chrome/prove/prova_prezzi_sw.js */
"use strict";
const vm = require("vm");
const fs = require("fs");
const path = require("path");
const EXT = path.resolve(__dirname, "..");

let passi = 0, falliti = 0;
function ok(cond, msg) { if (cond) { passi++; console.log("OK  " + msg); } else { falliti++; console.error("NO  " + msg); } }
const giro = () => new Promise(r => setImmediate(r));
async function calma() { for (let i = 0; i < 30; i++) await giro(); }

function nuovoMondo(opz) {
  const orologio = {t: Date.parse(opz.ora || "2026-12-12T10:00:00Z")};
  const timer = [];
  const negozio = {session: {}, local: {...(opz.local || {})}};
  const schede = {}, chiuse = [], iniettati = [], notifiche = [], richieste = [];
  const ascolto = {onMessage: [], onUpdated: [], onAlarm: [], onRemoved: []};
  let prossimaScheda = 100;
  const area = nome => ({
    async get(k) { return {[k]: JSON.parse(JSON.stringify(negozio[nome][k] ?? null)) ?? undefined}; },
    async set(o) { Object.assign(negozio[nome], JSON.parse(JSON.stringify(o))); }
  });
  const chrome = {
    storage: {session: area("session"), local: area("local")},
    tabs: {
      async create({url}) { const id = prossimaScheda++; schede[id] = url; return {id, url}; },
      async remove(id) { chiuse.push(id); delete schede[id]; },
      onUpdated: {addListener: f => ascolto.onUpdated.push(f)}, onRemoved: {addListener: f => ascolto.onRemoved.push(f)}
    },
    scripting: {async executeScript(x) { iniettati.push(x); }},
    alarms: {create() {}, onAlarm: {addListener: f => ascolto.onAlarm.push(f)}},
    notifications: {create(id, o) { notifiche.push(o); }},
    runtime: {id: "skovo", onMessage: {addListener: f => ascolto.onMessage.push(f)}, onMessageExternal: {addListener() {}},
              onStartup: {addListener() {}}}
  };
  const VeroDate = Date;
  class DataFinta extends VeroDate {
    constructor(...a) { if (a.length) super(...a); else super(orologio.t); }
    static now() { return orologio.t; }
  }
  const gestionale = opz.gestionale;
  const ctx = {
    chrome, console, URL, URLSearchParams, Intl, JSON, Math, Number, String, Array, Object, Promise, Error, RegExp, Set,
    encodeURIComponent, btoa: s => Buffer.from(s, "binary").toString("base64"), Uint8Array,
    Date: DataFinta,
    setTimeout: (fn, ms) => { timer.push({fn, at: orologio.t + (ms || 0)}); return timer.length; },
    clearTimeout() {},
    async fetch(url, o) {
      const corpo = o && o.body ? JSON.parse(o.body) : null;
      richieste.push({url, corpo});
      const r = await gestionale(url, corpo);
      return {ok: r.status === 200, status: r.status, headers: {get: () => "application/json"}, json: async () => r.dati || {}};
    }
  };
  ctx.self = ctx;
  ctx.importScripts = (...f) => f.forEach(n => vm.runInContext(fs.readFileSync(path.join(EXT, n), "utf8"), ctx, {filename: n}));
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(EXT, "background.js"), "utf8"), ctx, {filename: "background.js"});
  const mondo = {
    ctx, orologio, negozio, schede, chiuse, iniettati, notifiche, richieste,
    async avanti(ms) {                                  // il tempo passa: partono i timer scaduti
      orologio.t += ms;
      for (;;) {
        const i = timer.findIndex(x => x.at <= orologio.t);
        if (i < 0) break;
        const [x] = timer.splice(i, 1);
        x.fn();
        await calma();
      }
      await calma();
    },
    async allarme(nome) { ascolto.onAlarm.forEach(f => f({name: nome})); await calma(); },
    async caricata(id, url) { ascolto.onUpdated.forEach(f => f(id, {status: "complete"}, {id, url})); await calma(); },
    pagina(id, msg) {                                   // un messaggio da lib/prezzo.js nella scheda id
      return new Promise(r => ascolto.onMessage[0](msg, {id: "skovo", tab: {id}, url: schede[id] || "https://x"}, r));
    },
    inizi: () => richieste.filter(x => x.corpo && x.corpo.esito === "inizio"),
    esiti: () => richieste.filter(x => x.corpo && x.corpo.esito && x.corpo.esito !== "inizio")
  };
  return mondo;
}

const ORIGINE = "https://scovo.onrender.com";
const CHIAVE = {origine: ORIGINE, k: "1.1999999999." + "a".repeat(32)};
function voce(auto_id, portale, url, prezzo = 12500) {
  return {auto_id, portale, url, titolo: "Volkswagen Golf 2019", prezzo, prezzo_prima: 14000, firma: "b".repeat(32), scade: 1999999999,
          ritorno: "/api/gestionale/estensione/prezzo"};
}
function gestionaleFinto(annunci, rifiuta = {}) {
  return async (url, corpo) => {
    if (url.includes("/api/gestionale/estensione/prezzi")) return {status: 200, dati: {annunci}};
    if (url.endsWith("/api/gestionale/estensione/prezzo")) {
      const k = corpo.auto_id + ":" + corpo.portale;
      if (corpo.esito === "inizio" && rifiuta[k]) return {status: rifiuta[k], dati: {error: "no"}};
      return {status: 200, dati: corpo.esito === "inizio" ? {ok: true, prezzo_prima: 14000, tentativo: 1} : {ok: true}};
    }
    return {status: 404, dati: {}};
  };
}

(async () => {
  /* 1. di notte niente: né coda né schede */
  {
    const m = nuovoMondo({ora: "2026-12-12T22:30:00Z", local: {chiave: CHIAVE},
                          gestionale: gestionaleFinto([voce(1, "subito", "https://www.subito.it/auto/golf-1.htm")])});
    await m.allarme("skovo-coda"); await m.allarme("skovo-prezzi");
    ok(!m.richieste.some(r => r.url.includes("/estensione/prezzi")), "23:30 a Roma: la coda dei prezzi non si chiede");
    ok(!Object.keys(m.schede).length, "23:30 a Roma: nessuna scheda aperta");
  }
  /* 2. di giorno: un annuncio alla volta, pausa umana, esiti */
  const lista = [voce(1, "subito", "https://www.subito.it/auto/golf-1.htm"), voce(1, "autoscout24", "https://www.autoscout24.it/annunci/golf-1"),
                 voce(2, "facebook", "https://www.facebook.com/marketplace/item/777/")];
  const m = nuovoMondo({local: {chiave: CHIAVE}, gestionale: gestionaleFinto(lista)});
  await m.allarme("skovo-coda");
  ok(m.richieste.some(r => r.url.startsWith(ORIGINE + "/api/gestionale/estensione/prezzi?k=") && r.url.includes("&v=" + m.ctx.SKOVO.versione)), "coda letta con la chiave e la versione");
  ok(m.inizi().length === 1 && m.inizi()[0].corpo.portale === "subito" && m.inizi()[0].corpo.prezzo === 12500, "«inizio» chiesto al gestionale per il primo annuncio");
  let ids = Object.keys(m.schede).map(Number);
  ok(ids.length === 1 && m.schede[ids[0]] === "https://www.subito.it/auto/golf-1.htm", "una scheda sola, sull'annuncio di Subito");
  await m.caricata(ids[0], "https://www.subito.it/auto/golf-1.htm");
  ok(m.iniettati.length === 1 && m.iniettati[0].files.join(",") === "config.js,lib/ritmo.js,lib/motore.js,lib/prezzo.js", "iniettato lib/prezzo.js nella scheda");
  const lav = await m.pagina(ids[0], {tipo: "lavoro"});
  ok(lav.tipo === "prezzo" && lav.prezzo === 12500 && lav.prezzo_prima === 14000 && lav.fase === "apri", "la pagina riceve prezzo nuovo e di prima");
  await m.pagina(ids[0], {tipo: "prezzo_passo", fase: "modifica"});
  await m.pagina(ids[0], {tipo: "prezzo_passo", fase: "salvato"});
  const lav2 = await m.pagina(ids[0], {tipo: "lavoro"});
  ok(lav2.fase === "salvato" && lav2.passi === 1, "il passo resta tra una pagina e l'altra");
  await m.allarme("skovo-prezzi");
  ok(Object.keys(m.schede).length === 1, "mentre uno è in corso non se ne apre un altro");
  await m.pagina(ids[0], {tipo: "prezzo_esito", esito: "aggiornato", visto: 12500});
  await calma();
  ok(m.esiti().length === 1 && m.esiti()[0].corpo.esito === "aggiornato" && m.esiti()[0].corpo.visto === 12500, "esito «aggiornato» al gestionale con il prezzo visto");
  ok(m.chiuse.includes(ids[0]), "aggiornato: scheda chiusa");
  await m.allarme("skovo-prezzi");
  ok(Object.keys(m.schede).length === 0, "subito dopo: pausa, niente di nuovo");
  await m.avanti(44000);
  ok(Object.keys(m.schede).length === 0, "dopo 44 secondi ancora pausa");
  await m.avanti(77000);
  ids = Object.keys(m.schede).map(Number);
  ok(ids.length === 1 && m.schede[ids[0]].includes("autoscout24"), "dopo la pausa umana il secondo annuncio (AutoScout24)");
  await m.pagina(ids[0], {tipo: "prezzo_esito", esito: "intervento", motivo: "captcha"});
  await calma();
  ok(!m.chiuse.includes(ids[0]) && m.notifiche.length === 1 && /a mano/.test(m.notifiche[0].title), "intervento: scheda lasciata aperta e notifica");
  ok(m.esiti().slice(-1)[0].corpo.esito === "intervento" && m.esiti().slice(-1)[0].corpo.motivo === "captcha", "intervento: motivo al gestionale");
  await m.avanti(121000);
  ids = Object.keys(m.schede).map(Number).filter(i => m.schede[i].includes("facebook"));
  ok(ids.length === 1 && m.schede[ids[0]] === "https://www.facebook.com/marketplace/edit/?listing_id=777", "Facebook: si apre la pagina di modifica");
  await m.caricata(ids[0], "https://www.facebook.com/login/?next=x");
  ok(m.esiti().slice(-1)[0].corpo.esito === "intervento", "Facebook: pagina fuori da Marketplace (accesso) = intervento");
  const st = (m.negozio.local.storico || []).map(x => x.stato);
  ok(st.includes("prezzo_aggiornato") && st.includes("prezzo_a_mano"), "storico del popup aggiornato");
  ok(m.negozio.local.prezzi_oggi.n.subito === 1 && m.negozio.local.prezzi_oggi.n.autoscout24 === 1, "conti del giorno per portale");

  /* 3. tempo scaduto = errore, scheda chiusa */
  {
    const w = nuovoMondo({local: {chiave: CHIAVE}, gestionale: gestionaleFinto([voce(3, "mobilede", "https://suchen.mobile.de/fahrzeuge/details.html?id=3")])});
    await w.allarme("skovo-coda");
    const id = Number(Object.keys(w.schede)[0]);
    await w.avanti(151000);
    ok(w.esiti().length === 1 && w.esiti()[0].corpo.esito === "errore" && /tempo/.test(w.esiti()[0].corpo.motivo), "il portale non risponde: errore «tempo»");
    ok(w.chiuse.includes(id), "errore: scheda chiusa (si riprova più tardi)");
  }
  /* 4. il gestionale dice di no a «inizio»: nessuna scheda; 429 = tetto anche qui */
  {
    const w = nuovoMondo({local: {chiave: CHIAVE}, gestionale: gestionaleFinto([voce(4, "subito", "https://www.subito.it/auto/a-4.htm"),
                                                                              voce(5, "subito", "https://www.subito.it/auto/b-5.htm")],
                                                                             {"4:subito": 409, "5:subito": 429})});
    await w.allarme("skovo-coda");
    await w.avanti(4000); await w.avanti(4000);
    ok(w.inizi().length === 2 && !Object.keys(w.schede).length, "rifiutati dal gestionale: nessuna scheda aperta");
    ok(w.negozio.local.prezzi_oggi.n.subito >= 15, "429: tetto di Subito segnato anche nell'estensione");
  }
  /* 5. tetto del giorno già pieno nell'estensione: non si chiede nemmeno «inizio» */
  {
    const w = nuovoMondo({local: {chiave: CHIAVE, prezzi_oggi: {giorno: "2026-12-12", n: {facebook: 6}}},
                          gestionale: gestionaleFinto([voce(6, "facebook", "https://www.facebook.com/marketplace/item/6/")])});
    await w.allarme("skovo-coda");
    ok(w.inizi().length === 0 && !Object.keys(w.schede).length, "Facebook al tetto (6): niente per oggi");
  }
  /* 6. spento dalle Opzioni */
  {
    const w = nuovoMondo({local: {chiave: CHIAVE, prezzi_auto: false}, gestionale: gestionaleFinto([voce(7, "subito", "https://www.subito.it/auto/c-7.htm")])});
    await w.allarme("skovo-coda");
    ok(!w.richieste.some(r => r.url.includes("/estensione/prezzi")) && !Object.keys(w.schede).length, "spento dalle Opzioni: niente");
  }
  /* 7. voci non valide dal gestionale (link di un altro sito, firma mancante) scartate */
  {
    const cattive = [{...voce(8, "subito", "https://evil.example/x")}, {...voce(9, "subito", "https://www.subito.it/auto/d-9.htm"), firma: "x"},
                     {...voce(10, "subito", "https://www.subito.it/auto/e-10.htm"), portale: "ebay"},
                     {...voce(11, "subito", "https://www.subito.it/auto/f-11.htm"), ritorno: "https://evil.example/api"}];
    const w = nuovoMondo({local: {chiave: CHIAVE}, gestionale: gestionaleFinto(cattive)});
    await w.allarme("skovo-coda");
    ok(w.inizi().length === 0 && !Object.keys(w.schede).length, "voci non valide scartate (dominio, firma, portale, ritorno)");
  }
  console.log(`\n${passi} controlli ok, ${falliti} non tornano`);
  process.exit(falliti ? 1 : 0);
})();
