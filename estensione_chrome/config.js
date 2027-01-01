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
   del portale e la sua conferma (lib/togli.js, parole in "togli"). Per pubblicare resta sempre il clic suo.

   Prezzo cambiato (12/12, "aggiorna prezzo sui portali"): l'estensione apre la pagina di modifica dell'annuncio del
   commerciante (o l'annuncio e poi il suo comando "Modifica"), controlla che il campo prezzo mostri il prezzo di prima
   (= annuncio giusto), scrive il nuovo, preme "Salva" e verifica il prezzo mostrato dopo (lib/prezzo.js, parole in
   "prezzo"). Mai "Pubblica", "Elimina" o pulsanti a pagamento; captcha o accesso: si ferma e chiede a lui.
   ATTENZIONE: etichette, selettori e indirizzi di modifica qui sotto sono IPOTESI (le pagine di modifica vere non
   erano raggiungibili): vanno tarati con un account di prova del salone (README, "Tarare un adattatore"). */
"use strict";

var SKOVO = {
  versione: "1.4.8",                 // 1.4.8: finestre dei siti (alert, confirm), menu a tendina fatti in casa, moduli incompleti, il prossimo lavoro parte subito; 1.4.7: mai offerte alle aste (AUTO1); 1.4.5: caccia ai difetti 23/12 (lib/jarvis.js, lib/mani.js); 1.4.3: file_upload (foto/video), pausa serie WhatsApp, «Pubblica» con il sì in Studio;
                                     // 1.4.0: zero passi (si collega da sola, Jarvis acceso, permesso all'installazione)
                                     // 1.3.0: acquisti mai (mani.js), portali da Studio, Jarvis nel browser
  // siti di Skovo (produzione). In prova anche http://localhost: vedi manifest.json.
  origini: ["https://scovo.onrender.com", "https://skovo.app", "https://www.skovo.app", "https://scovo.it", "https://www.scovo.it",
            "https://scovo.online", "https://www.scovo.online"],
  /* 1.4.0 zero passi: dove si collega da sola la prima volta (pagina «Entra in Skovo», una volta sola) e i permessi che
     servono (Chrome li chiede all'installazione; se il salone li ha tolti da «Accesso ai siti», benvenuto.html li richiede
     con un solo tasto «Consenti»). */
  casa: "https://scovo.onrender.com",
  permessi_skovo: ["https://scovo.onrender.com/*"],
  permessi_tutti: ["<all_urls>"],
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
      accesso: {fuori: ["accedi", "accedi o registrati"], dentro: ["esci", "il mio profilo", "i miei annunci", "area riservata"]},
      prezzo: {tetto: 15, modifica: [],
               comandi: ["modifica annuncio", "modifica"],
               etichette: ["Prezzo", "Prezzo (€)", "Prezzo in euro"], selettori: ['[name="price"]', "#price", '[data-testid="price"] input'],
               salva: ["salva modifiche", "salva", "aggiorna annuncio", "conferma modifiche"],
               conferme: ["conferma", "si, salva", "salva"],
               salvato: [/modifiche (sono state )?salvate/i, /annuncio (è stato )?(aggiornato|modificato)/i, /in fase di (revisione|verifica)/i],
               mostrato: ['[class*="price" i]', '[data-testid*="price" i]', '[itemprop="price"]']}
    },
    autoscout24: {
      nome: "AutoScout24", pronto: true,
      url: "https://www.autoscout24.it/",
      domini: ["autoscout24.it", "autoscout24.com"],
      conferma: {url: [/\/(?:listings?|annunci[oi])\/(?:success|created|pubblicato)(?:[/?#]|$)/i], testo: [/annuncio (?:è |è stato )?(?:online|pubblicato|attivo)\b/i]},
      annuncio: [/^https:\/\/www\.autoscout24\.(it|com)\/annunci\/[^?#]+/i],
      togli: {comandi: ["elimina annuncio", "elimina", "disattiva"], motivi: ["venduto", "auto venduta", "venduto tramite autoscout24"],
              conferme: ["elimina", "conferma", "si, elimina", "disattiva"], chiuso: [/annuncio (è stato )?(eliminato|disattivato|cancellato)/i, /non (è più )?disponibile/i]},
      accesso: {fuori: ["accedi", "registrati"], dentro: ["esci", "il mio autoscout24", "i miei annunci"]},
      prezzo: {tetto: 20, modifica: [],
               comandi: ["modifica annuncio", "modifica", "modifica veicolo"],
               etichette: ["Prezzo (€)", "Prezzo", "Prezzo di vendita", "Prezzo di vendita (€)"],
               selettori: ['[name="price"]', '[data-testid="price-input"]', '[data-testid="price"] input', "#price"],
               salva: ["salva modifiche", "salva", "salva e chiudi", "aggiorna annuncio"],
               conferme: ["conferma", "si, salva", "salva"],
               salvato: [/modifiche (sono state )?salvate/i, /annuncio (è stato )?(aggiornato|modificato|salvato)/i, /salvato con successo/i],
               mostrato: ['[data-testid*="price" i]', '[class*="Price" i]', '[itemprop="price"]']}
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
      accesso: {fuori: ["accedi", "log in", "crea nuovo account"], dentro: ["crea nuovo annuncio", "il tuo account", "vendi"]},
      // pagina di modifica di Marketplace dall'id dell'annuncio (forma nota, da verificare); altrimenti "Modifica annuncio"
      prezzo: {tetto: 6, modifica: [[/^(https:\/\/www\.facebook\.com)\/marketplace\/item\/(\d+).*$/i, "$1/marketplace/edit/?listing_id=$2"]],
               comandi: ["modifica annuncio", "modifica"],
               etichette: ["Prezzo", "Price"], selettori: ['input[aria-label="Prezzo"]', 'label[aria-label="Prezzo"] input', 'input[aria-label="Price"]'],
               salva: ["aggiorna", "salva", "salva modifiche", "update", "save"],
               conferme: ["aggiorna", "conferma", "update"],
               salvato: [/annuncio (è stato )?aggiornato/i, /modifiche salvate/i, /listing (has been )?updated/i],
               mostrato: ['[aria-label*="prezzo" i]', '[class*="price" i]']}
    },
    automobile: {
      nome: "Automobile.it", pronto: true,
      url: "https://www.automobile.it/",
      domini: ["automobile.it"],
      conferma: {url: [/(inserzione|annuncio).*(ok|success|pubblicat)/i], testo: [/annuncio (è stato )?(pubblicato|inserito)/i]},
      annuncio: [/^https:\/\/www\.automobile\.it\/[^?#]+/i],
      togli: {comandi: ["elimina annuncio", "elimina", "disattiva"], motivi: ["venduto"],
              conferme: ["elimina", "conferma", "si"], chiuso: [/annuncio (è stato )?(eliminato|disattivato|rimosso)/i, /non (è più )?disponibile/i]},
      accesso: {fuori: ["accedi"], dentro: ["esci", "i miei annunci"]},
      prezzo: {tetto: 12, modifica: [],
               comandi: ["modifica annuncio", "modifica"],
               etichette: ["Prezzo (€)", "Prezzo", "Prezzo di vendita"], selettori: ['[name="price"]', '[name="prezzo"]', "#prezzo", "#price"],
               salva: ["salva modifiche", "salva", "aggiorna annuncio", "aggiorna"],
               conferme: ["conferma", "si", "salva"],
               salvato: [/modifiche (sono state )?salvate/i, /annuncio (è stato )?(aggiornato|modificato)/i],
               mostrato: ['[class*="price" i]', '[class*="prezzo" i]', '[itemprop="price"]']}
    },
    autosupermarket: {
      nome: "Autosupermarket.it", pronto: true,
      url: "https://www.autosupermarket.it/",
      domini: ["autosupermarket.it"],
      conferma: {url: [/(inserzione|annuncio).*(ok|success|pubblicat)/i], testo: [/annuncio (è stato )?(pubblicato|inserito)/i]},
      annuncio: [/^https:\/\/www\.autosupermarket\.it\/[^?#]+/i],
      togli: {comandi: ["elimina annuncio", "elimina", "disattiva"], motivi: ["venduto"],
              conferme: ["elimina", "conferma", "si"], chiuso: [/annuncio (è stato )?(eliminato|disattivato|rimosso)/i, /non (è più )?disponibile/i]},
      accesso: {fuori: ["accedi"], dentro: ["esci", "i miei annunci", "area riservata"]},
      prezzo: {tetto: 12, modifica: [],
               comandi: ["modifica annuncio", "modifica"],
               etichette: ["Prezzo (€)", "Prezzo", "Prezzo richiesto"], selettori: ['[name="prezzo"]', '[name="price"]', "#prezzo"],
               salva: ["salva modifiche", "salva", "aggiorna annuncio", "aggiorna"],
               conferme: ["conferma", "si", "salva"],
               salvato: [/modifiche (sono state )?salvate/i, /annuncio (è stato )?(aggiornato|modificato)/i],
               mostrato: ['[class*="prezzo" i]', '[class*="price" i]', '[itemprop="price"]']}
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
      accesso: {fuori: ["anmelden", "einloggen", "log in"], dentro: ["abmelden", "mein mobile.de", "meine inserate"]},
      prezzo: {tetto: 12, modifica: [],
               comandi: ["inserat bearbeiten", "bearbeiten", "edit listing", "edit"],
               etichette: ["Preis (€)", "Preis", "Verkaufspreis", "Price"], selettori: ['[name="price"]', '[data-testid="price-input"]', "#price"],
               salva: ["änderungen speichern", "speichern", "save changes", "save"],
               conferme: ["bestätigen", "ja", "speichern", "confirm"],
               salvato: [/änderungen (wurden )?(erfolgreich )?gespeichert/i, /inserat (wurde )?aktualisiert/i, /changes (have been )?saved/i],
               mostrato: ['[data-testid*="price" i]', '[class*="price" i]', '[itemprop="price"]']}
    }
  },
  // aggiorna prezzo: parole comuni a tutti i portali (lib/prezzo.js)
  prezzo: {
    // verifiche anti-robot: l'estensione si ferma e chiede al commerciante (mai aggirarle)
    captcha: [/non sono un robot/i, /i'?m not a robot/i, /ich bin kein roboter/i, /verifica di sicurezza/i, /verifica che tu sia (un )?umano/i,
              /verify (that )?you are (a )?human/i, /checking your browser/i, /attivit[aà] insolita/i, /unusual (traffic|activity)/i,
              /troppe richieste/i, /too many requests/i, /sicherheits(prüfung|überprüfung)/i],
    errori: [/errore/i, /non (è stato )?possibile salvare/i, /riprova pi[uù] tardi/i, /campo obbligatorio/i, /valore non valido/i,
             /fehler/i, /something went wrong/i, /qualcosa è andato storto/i],
    accesso_url: /\/(login|signin|sign-in|accedi|anmelden|auth)(\/|\?|$)/i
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
