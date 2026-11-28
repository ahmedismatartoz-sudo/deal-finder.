/* Configurazione dell'estensione Skovo: siti di Skovo che possono chiedere una compilazione e portali che
   l'estensione sa compilare. Lo usano il service worker (importScripts), il popup, le opzioni e i content script.

   Regole fisse (decisione del cliente, 28/11):
   - nessuna credenziale dei commercianti passa da Skovo: il commerciante è già entrato nel suo account sul portale;
   - l'estensione COMPILA il modulo e si ferma: il clic su "Pubblica" lo fa sempre il commerciante;
   - nessun dato va a terzi, nessun tracciamento; su Facebook solo la pagina per creare l'annuncio su Marketplace.

   L'indirizzo della pagina di inserimento di ogni portale si può cambiare dalle Opzioni (i portali cambiano spesso):
   i valori qui sotto sono i punti di partenza pubblici. Se la pagina non è il modulo, il commerciante ci arriva con
   un clic nella stessa scheda e l'estensione compila appena il modulo compare.

   Eccezione esplicita (cliente, 28/11 20:34): per TOGLIERE un annuncio del commerciante, su sua richiesta ("Venduta /
   Togli ovunque", o la regola "tolto da un portale = tolto da tutti"), l'estensione preme il comando di eliminazione
   del portale e la sua conferma (lib/togli.js, parole in "togli"). Per pubblicare resta sempre il clic suo. */
"use strict";

var SKOVO = {
  versione: "1.0.0",
  // siti di Skovo (produzione). In prova anche http://localhost: vedi manifest.json.
  origini: ["https://scovo.onrender.com", "https://skovo.app", "https://www.skovo.app", "https://scovo.it", "https://www.scovo.it"],
  origini_prova: ["localhost", "127.0.0.1"],
  guida: "guida.html",
  // ordine = ordine con cui si aprono le schede in "Pubblica sui selezionati"
  portali: {
    subito: {
      nome: "Subito", pronto: true,
      url: "https://www.subito.it/inserisci",
      domini: ["subito.it"],
      // pagina di conferma dopo il clic del commerciante e forma del link dell'annuncio pubblicato
      conferma: {url: [/inserimento.*(ok|conferma|success)/i, /\/annuncio-inserito/i], testo: [/annuncio (è stato )?(inserito|pubblicato)/i, /in fase di revisione/i]},
      annuncio: [/^https:\/\/www\.subito\.it\/[a-z-]+\/[^?#]+-\d+\.htm/i],
      togli: {comandi: ["elimina annuncio", "elimina", "cancella annuncio"], motivi: ["venduto su subito", "venduto", "ho venduto"],
              conferme: ["elimina", "conferma", "si, elimina"], chiuso: [/annuncio (è stato )?(eliminato|cancellato|rimosso)/i, /annuncio non (è più )?disponibile/i]},
      accesso: {fuori: ["accedi", "accedi o registrati"], dentro: ["esci", "il mio profilo", "i miei annunci", "area riservata"]}
    },
    autoscout24: {
      nome: "AutoScout24", pronto: true,
      url: "https://www.autoscout24.it/",
      domini: ["autoscout24.it", "autoscout24.com"],
      conferma: {url: [/(listing|annuncio).*(success|creat|pubblicat)/i], testo: [/annuncio (è )?(online|pubblicato|attivo)/i, /congratulazioni/i]},
      annuncio: [/^https:\/\/www\.autoscout24\.(it|com)\/annunci\/[^?#]+/i],
      togli: {comandi: ["elimina annuncio", "elimina", "disattiva"], motivi: ["venduto", "auto venduta", "venduto tramite autoscout24"],
              conferme: ["elimina", "conferma", "si, elimina", "disattiva"], chiuso: [/annuncio (è stato )?(eliminato|disattivato|cancellato)/i, /non (è più )?disponibile/i]},
      accesso: {fuori: ["accedi", "registrati"], dentro: ["esci", "il mio autoscout24", "i miei annunci"]}
    },
    facebook: {
      nome: "Facebook Marketplace", pronto: true,
      url: "https://www.facebook.com/marketplace/create/vehicle",
      domini: ["facebook.com"],
      percorso: /^\/marketplace\//,          // solo le pagine di Marketplace: nient'altro di Facebook
      conferma: {url: [/\/marketplace\/item\/\d+/i, /\/marketplace\/you\/selling/i], testo: []},
      annuncio: [/^https:\/\/www\.facebook\.com\/marketplace\/item\/\d+/i],
      togli: {comandi: ["segna come venduto", "elimina annuncio", "elimina"], motivi: ["venduto su facebook", "venduto altrove", "venduto"],
              conferme: ["elimina", "conferma", "segna come venduto"], chiuso: [/annuncio (è stato )?eliminato/i, /segnato come venduto/i, /non (è più )?disponibile/i]},
      accesso: {fuori: ["accedi", "log in", "crea nuovo account"], dentro: ["crea nuovo annuncio", "il tuo account", "vendi"]}
    },
    automobile: {
      nome: "Automobile.it", pronto: true,
      url: "https://www.automobile.it/",
      domini: ["automobile.it"],
      conferma: {url: [/(inserzione|annuncio).*(ok|success|pubblicat)/i], testo: [/annuncio (è stato )?(pubblicato|inserito)/i]},
      annuncio: [/^https:\/\/www\.automobile\.it\/[^?#]+/i],
      togli: {comandi: ["elimina annuncio", "elimina", "disattiva"], motivi: ["venduto"],
              conferme: ["elimina", "conferma", "si"], chiuso: [/annuncio (è stato )?(eliminato|disattivato|rimosso)/i, /non (è più )?disponibile/i]},
      accesso: {fuori: ["accedi"], dentro: ["esci", "i miei annunci"]}
    },
    autosupermarket: {
      nome: "Autosupermarket.it", pronto: true,
      url: "https://www.autosupermarket.it/",
      domini: ["autosupermarket.it"],
      conferma: {url: [/(inserzione|annuncio).*(ok|success|pubblicat)/i], testo: [/annuncio (è stato )?(pubblicato|inserito)/i]},
      annuncio: [/^https:\/\/www\.autosupermarket\.it\/[^?#]+/i],
      togli: {comandi: ["elimina annuncio", "elimina", "disattiva"], motivi: ["venduto"],
              conferme: ["elimina", "conferma", "si"], chiuso: [/annuncio (è stato )?(eliminato|disattivato|rimosso)/i, /non (è più )?disponibile/i]},
      accesso: {fuori: ["accedi"], dentro: ["esci", "i miei annunci", "area riservata"]}
    },
    mobilede: {
      nome: "mobile.de", pronto: true,
      url: "https://www.mobile.de/",
      domini: ["mobile.de"],
      lingua: "de",                           // testi in tedesco (inglese di riserva) dal gestionale
      conferma: {url: [/(inserat|listing).*(erfolg|success|online)/i], testo: [/inserat (ist )?(jetzt )?online/i, /erfolgreich (ver[öo]ffentlicht|eingestellt)/i, /ad is (now )?live/i]},
      annuncio: [/^https:\/\/suchen\.mobile\.de\/[^?#]*details[^#]*/i, /^https:\/\/www\.mobile\.de\/[^?#]*(details|inserat)[^#]*/i],
      togli: {comandi: ["inserat löschen", "löschen", "delete listing", "delete"], motivi: ["verkauft", "fahrzeug verkauft", "sold"],
              conferme: ["löschen", "ja, löschen", "bestätigen", "delete", "confirm"], chiuso: [/inserat (wurde )?gel[öo]scht/i, /listing (has been )?deleted/i, /nicht mehr verf[üu]gbar/i]},
      accesso: {fuori: ["anmelden", "einloggen", "log in"], dentro: ["abmelden", "mein mobile.de", "meine inserate"]}
    }
  },
  // Google non ha un modulo: è il feed del gestionale (/feed/google/<salone>.xml), si aggiorna da solo.
  canale_automatico: {id: "google", nome: "Google"}
};

/* Il portale di un indirizzo (null se non è un portale, o se su Facebook non è una pagina di Marketplace). */
SKOVO.portaleDi = function (indirizzo) {
  let u;
  try { u = new URL(indirizzo); } catch (e) { return null; }
  const host = u.hostname.toLowerCase();
  // pagine finte delle prove (solo nella versione di prova): /finto/<portale>/...
  if (SKOVO.origini_prova.includes(host)) {
    const m = u.pathname.match(/^\/finto\/([a-z0-9]+)\//);
    return m && SKOVO.portali[m[1]] ? m[1] : null;
  }
  for (const [id, p] of Object.entries(SKOVO.portali)) {
    if (p.domini.some(d => host === d || host.endsWith("." + d))) {
      if (p.percorso && !p.percorso.test(u.pathname)) return null;
      return id;
    }
  }
  return null;
};

/* Origine di Skovo ammessa (produzione, o localhost/127.0.0.1 nella versione di prova). */
SKOVO.origineAmmessa = function (origine) {
  if (SKOVO.origini.includes(origine)) return true;
  try { return SKOVO.origini_prova.includes(new URL(origine).hostname); } catch (e) { return false; }
};

if (typeof self !== "undefined") self.SKOVO = SKOVO;
