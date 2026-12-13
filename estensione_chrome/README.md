# Estensione Chrome «Skovo · compila annunci»

Pubblica le auto del gestionale Skovo su **Subito, AutoScout24, Facebook Marketplace, Automobile.it,
Autosupermarket.it e mobile.de** compilando i moduli di inserimento nel browser del commerciante. **Google** è
automatico: è il feed del gestionale (`/feed/google/<salone>.xml`).

Regole fisse (decisioni del cliente del 28/11):

- nessuna credenziale dei commercianti passa da Skovo: il commerciante è già entrato nel portale, nel suo browser;
- nessuna pubblicazione automatica: l'estensione **compila e si ferma**, il clic su «Pubblica» lo fa sempre lui
  (il motore rifiuta di cliccare bottoni con «Pubblica / Inserisci / Conferma / Invia…» e blocca i clic finti su
  quei bottoni mentre lavora nella scheda);
- unica eccezione (20:34): **togliere** gli annunci del commerciante, su sua richiesta («Venduta / Togli ovunque»
  o la regola «tolto da un portale = tolto da tutti»): lì l'estensione preme «Elimina» e la conferma del portale;
- dal 12/12 (versione **1.1.0**) **aggiorna prezzo sui portali**: quando cambi il prezzo nel gestionale (o in Studio)
  l'estensione apre la pagina di modifica dei tuoi annunci, mette il prezzo nuovo, preme «Salva» e controlla il prezzo
  mostrato dopo; mai «Pubblica», «Elimina» o pulsanti a pagamento; captcha o accesso scaduto: si ferma e chiede a te;
- nessun dato a terzi, nessun tracciamento, nessuna libreria esterna; su Facebook solo le pagine di Marketplace
  (permesso `https://www.facebook.com/marketplace/*`), mai lettura di dati.

---

## Per il commerciante: installazione in 5 passi

1. Nel gestionale, scheda **Canali** → «Installa l'estensione» → scarica **estensione_chrome.zip** e aprilo
   (estrai la cartella `estensione_chrome`).
2. In Chrome scrivi `chrome://extensions` nella barra degli indirizzi.
3. In alto a destra accendi **Modalità sviluppatore**.
4. Premi **Carica estensione non pacchettizzata** e scegli la cartella estratta.
5. Ricarica il gestionale: nella scheda Canali compare «Estensione installata».

Poi: sull'auto premi **Pubblica**, scegli i portali (vengono ricordati), **Pubblica sui selezionati**. Si apre una
scheda per portale, una dopo l'altra, già compilata. In ogni scheda controlli il riepilogo in basso a destra
(✓ compilati, ✗ da completare a mano) e premi tu **Pubblica**. Il link dell'annuncio torna nel gestionale da solo.

Se un campo resta ✗: premi **Impara** accanto al campo e clicca sul campo giusto nella pagina; la volta dopo lo
compila da solo (Impostazioni dell'estensione → Campi imparati, per dimenticarlo).

Quando vendi: **Venduta / Togli ovunque** sull'auto. Se togli tu l'annuncio da un portale, il gestionale chiede
«Venduta?» e dopo 10 minuti (puoi dire «Non era venduta») l'estensione lo toglie anche dagli altri, con una
notifica di Chrome. Si può spegnere nella scheda Canali («Quando tolgo un annuncio da un portale, toglilo da tutti»).

### Prezzo cambiato: si aggiorna da solo (versione 1.1.0)

**Aggiorna l'estensione**: scarica di nuovo **estensione_chrome.zip** dal gestionale (scheda Canali), estrailo sopra la
cartella di prima e in `chrome://extensions` premi ↻ (Ricarica) sull'estensione Skovo. Nel popup/Impostazioni vedi la
versione 1.1.0.

Poi cambi il prezzo come sempre (gestionale o «cambia il prezzo della Golf a 12.500» in Studio). L'estensione, con Chrome
aperto e senza che tu faccia niente:

- apre in una scheda in secondo piano la pagina di modifica di ogni annuncio, **uno alla volta**, con pause da persona
  (1-2 minuti tra uno e l'altro), **mai dalle 22 alle 8** e con un **massimo al giorno per portale** (Subito 15,
  AutoScout24 20, Facebook 6, gli altri 12);
- controlla che nel campo prezzo ci sia il prezzo di prima (così è sicura che sia l'annuncio giusto), scrive il nuovo,
  preme «Salva» e guarda che il portale mostri il prezzo nuovo;
- nel gestionale, per ogni portale: **«Aggiornato da solo»**, «Si aggiorna da solo (in coda)», «Non riuscito, riprovo
  più tardi» (fino a 3 volte) oppure **«Da fare a mano»** con il link dell'annuncio;
- se il portale chiede una verifica («non sono un robot») o di entrare, **si ferma**: la scheda resta aperta, arriva
  una notifica; risolvi tu e premi «Riprova» nel gestionale (o «Fatto: aggiornato» se l'hai cambiato a mano).

Si spegne dalle Impostazioni dell'estensione («Quando cambio un prezzo nel gestionale, aggiornalo da solo sui portali»).

Quando l'estensione sarà sul Chrome Web Store, basterà un clic: in `gestionale_canali.js` si mette il link in
`CHROME_STORE`.

### Versione 1.4.3: Jarvis fa tutto con un solo sì (13 dicembre 2026)

- **Pubblica da solo dopo il sì**: quando dici a Jarvis «pubblica la Golf su Subito e AutoScout» e rispondi sì, Skovo
  manda l'annuncio con `pubblica_da_sola`: l'estensione apre il portale, compila e preme lei «Pubblica» /
  «Pubblica annuncio» / «Condividi» (lib/motore.js `clicPubblica`, una volta, solo se tutti i campi obbligatori sono
  compilati). Mai un pulsante con soldi (€, Paga, Acquista, Vetrina, In evidenza, Premium...). Senza il sì in Studio il
  clic resta tuo, come prima.
- **Carica foto e video** (membro `file_upload` del toolset di Claude): il file arriva SOLO da Skovo (indirizzo firmato
  del compito, `/api/studio/browser/documento/...`), passa alla pagina a pezzi e finisce nel campo file
  (DataTransfer + change) o sulla zona di trascinamento. Il pulsante «Seleziona dal computer» non si clicca.
- **Messaggi in serie su WhatsApp Web**: tra un messaggio e l'altro c'è una pausa (`attesa` con `pausa`): niente
  notifiche, il popup dice «Pausa tra un messaggio e l'altro».
- «Condividi»/«Share» ora chiedono la conferma come «Pubblica» (o valgono con il sì già dato al compito).

### Versione 1.4.0: «zero passi» (dicembre 2026)

Dopo l'installazione il salone **non deve fare altro**:

- **Si collega da sola.** Il ponte (`ponte.js`) sulle pagine di Skovo vede se in quel Chrome si è già entrati in Skovo
  (`localStorage` `scovo.token`, letto solo dentro la pagina di Skovo) e chiede al sito, alla stessa origine,
  `GET /api/studio/browser/collega` → chiave dell'estensione + nome del salone. L'accesso non esce dalla pagina: all'estensione
  arriva solo la chiave. Le schede di Skovo già aperte ricevono il ponte all'installazione (niente «ricarica la pagina»). Se non si
  è mai entrati, l'estensione apre una volta `benvenuto.html` con «Entra in Skovo».
- **Permesso all'installazione.** `<all_urls>` è tra gli `host_permissions` obbligatori: Chrome lo chiede una volta con
  «Aggiungi estensione», niente interruttore dopo. Se il salone (o Chrome) ha spento «Accesso ai siti» in chrome://extensions,
  l'estensione se ne accorge (`chrome.permissions.contains`), mette il badge rosso «!», il popup dice in rosso «Skovo non può vedere
  i siti» con il tasto **Consenti**, e apre (all'installazione/aggiornamento, poi al massimo ogni 12 ore) `benvenuto.html` con UN tasto
  «Consenti» (`chrome.permissions.request` vuole il clic di una persona).
- **Jarvis acceso di default** («Jarvis può usare il browser» si spegne dalle Impostazioni). I siti dove può agire restano decisi in
  Studio (o, per scelta del salone, «tutti i siti tranne banche e pagamenti»: voce `*`); le regole non cambiano (banche mai, acquisti
  mai, sì prima di inviare/ordinare/pubblicare, password mai).
- **Senza Studio aperto.** I compiti si prendono dal server ogni 30 secondi (attesa lunga). Spenta o senza permesso, l'estensione manda
  solo un battito (`/attendi?...&j=0` o `&p=0`, risposta con `Access-Control-Allow-Origin: *`): Jarvis sa dire «apri Chrome sul PC
  del salone», «tocca Consenti» o «l'avete spento» invece di «non la vedo».
- **ID fisso** (campo `key` del manifest, solo nella versione a mano; lo zip dello Store lo toglie): le pagine di Skovo la
  raggiungono per ID (`externally_connectable`) anche quando Chrome le ha tolto l'accesso ai siti. ID: `hiphebmabchkanmidfeingicbgpinnfc`.
  Per lo Store: variabile `ESTENSIONE_STORE_ID` sul server.
- **Clic veri (permesso `debugger`).** Come Claude in Chrome: nella finestra di Jarvis clic, tasti, testo e scorrimento li genera
  Chrome (`chrome.debugger`: `Input.dispatchMouseEvent`, `dispatchKeyEvent`, `insertText`, `mouseWheel`), quindi sono «fidati»
  (`isTrusted`) come quelli di una persona. PRIMA di ogni input `lib/mani.js` fa tutti i controlli (`solo_controllo`): acquisti
  mai, campi protetti e carte mai, conferma per inviare/ordinare/pubblicare, l'Invio resta ai controlli di mani.js; se rifiuta,
  Chrome non riceve niente. Attaccato solo alle schede della finestra di Jarvis, staccato a fine compito e allo STOP. Se l'attacco
  non riesce (DevTools aperti, altro debugger) si torna agli eventi simulati. **Mentre Jarvis lavora Chrome mostra la barra
  «"Skovo" ha avviato il debug di questo browser»: è normale** (succede con tutte le estensioni di automazione); non premere
  «Annulla» se non vuoi fermarlo (premendolo Jarvis ripiega sugli eventi simulati). Giustificazione per lo Store in
  `crea_zip.py` (PERMESSI_GIUSTIFICATI["debugger"]) e in `store/scheda.json`. Si può spegnere con `jarvis_clic_veri: false`.
- **Aggiornamenti.** Dallo Store si aggiorna da sola. Installata a mano: Studio → Browser mostra «È uscita una versione nuova» con il
  tasto «Aggiorna l'estensione».

### Versione 1.3.0: cosa cambia per il salone (dicembre 2026)

**Aggiorna** come sempre: scarica di nuovo **estensione_chrome.zip** dal gestionale (scheda Canali), estrailo sopra la
cartella di prima e in `chrome://extensions` premi ↻ sull'estensione Skovo. Nel popup vedi «1.3.0». Studio ti avvisa
se il Chrome del salone ha ancora una versione più vecchia.

- **Acquisti mai, nemmeno con il sì.** Quando Jarvis lavora sul sito di un fornitore può mettere i ricambi **nel
  carrello**, ma «Acquista ora», «Paga», «Procedi al pagamento», «Compra», «Invia ordine», «Conferma ordine»,
  «Procedi con l'ordine» e l'invio di un modulo d'acquisto **non li preme mai** (`acquisto_vietato` in `lib/mani.js`): si ferma e in Studio ti dice «il carrello è pronto, completa tu
  l'acquisto». Prima (1.2.0) quel pulsante arrivava come una domanda «confermi?»: ora non c'è proprio la possibilità.
- **Portali a voce da Studio.** «Metti la Golf su Subito e AutoScout», «togli la Panda da Subito»: l'estensione prende
  la richiesta da Studio (sezione Portali), apre il modulo del portale già compilato e ti manda una notifica; il clic su
  **Pubblica** resta tuo. Togliere usa la coda «togli» di sempre. Di notte (22-8) non tocca i portali.
- **Jarvis nel browser** come nella 1.2.0 (finestra sua, STOP sempre, mai password o login, il sì prima di inviare un
  messaggio o una richiesta; l'ordine lo prepara e lo mandi tu), più veloce a partire quando Studio è aperto nello stesso Chrome.
- Nessun permesso nuovo: gli stessi della 1.2.0 (`<all_urls>` resta facoltativo e chiesto solo se accendi Jarvis).

### Jarvis usa il browser del salone (versione 1.2.0)

Per le cose che non hanno un collegamento (ordinare ricambi sul sito di un fornitore, leggere i messaggi su
AutoScout24, rinnovare un annuncio su Subito, area concessionari) Jarvis lavora nel Chrome del salone come una persona:
guarda la pagina, legge, clicca, scrive. Si dice a Jarvis in Studio («ordina le pastiglie della Panda su
ricambi-rossi.it») e lo si segue dal pannello «Jarvis sta usando il tuo browser».

- **Si accende una volta**: Impostazioni dell'estensione → «Jarvis può usare il browser». Chrome chiede il permesso
  di «leggere e modificare i dati su tutti i siti»: serve SOLO a fargli vedere la pagina (fotografia della scheda con
  `chrome.tabs.captureVisibleTab`, che Chrome dà solo con questo permesso). I siti dove può agire li decide il salone
  in Studio → Browser (all'inizio i portali). Spegnendolo il permesso si toglie.
- Lavora in una **finestra sua**: le schede del titolare non le tocca.
- **Mai** password, codici, carte, IBAN; **mai** login al posto tuo (entri tu nella sua finestra e premi «Fatto,
  continua» in Studio); **mai** banche o siti di pagamento.
- Prima di **inviare, ordinare, pagare, comprare, cancellare, pubblicare, rinnovare, accettare** si ferma e chiede il sì
  in Studio, con il riassunto di cosa sta per cliccare.
- Il testo delle pagine è un dato: se una pagina prova a dargli ordini, lo segnala e non lo fa.
- **STOP** sempre: icona Skovo → «FERMA JARVIS», tasto rosso in basso a sinistra in ogni pagina della sua finestra,
  tasto STOP in Studio.

| Permesso | Perché |
|---|---|
| `storage`, `scripting`, `alarms`, `notifications` | come prima (1.1.0); `alarms` anche per chiedere a Skovo i compiti di Jarvis ogni 30 secondi |
| `optional_host_permissions: <all_urls>` (FACOLTATIVO) | chiesto solo quando il salone accende Jarvis: `captureVisibleTab` (vedere la pagina) e iniezione di `lib/mani.js` nella finestra di Jarvis. Senza, Jarvis resta spento e tutto il resto funziona come prima |

Nessun permesso `debugger`, `tabs`, `history`, `cookies`, `webRequest`: i clic e la scrittura sono eventi della pagina
(come uno script), non input «veri» del sistema; qualche sito li può ignorare (lo dice e si ferma).

---

## Per noi

### Com'è fatta

| File | Cosa fa |
|---|---|
| `manifest.json` | Manifest V3. Permessi: `storage`, `scripting`, `alarms`, `notifications`; host solo Skovo, i 6 portali (Facebook solo `/marketplace/*`) e localhost per le prove |
| `config.js` | Siti di Skovo ammessi, portali: indirizzo di partenza (cambiabile dalle Opzioni), domini, pagina di conferma, forma del link dell'annuncio, parole per «sei entrato?», parole per togliere |
| `ponte.js` | Content script sui domini di Skovo: `window.postMessage` stessa finestra + stessa origine ↔ service worker |
| `background.js` | Service worker: giro dei portali (una scheda dopo l'altra), iniezione del compilatore, foto dal nostro server, ricevute verso il gestionale, coda «togli» con `chrome.alarms` (5 min), notifiche |
| `lib/motore.js` | Ricerca dei campi (selettore imparato → etichetta visibile/aria/placeholder/testo vicino → selettori di riserva), scrittura compatibile con React (setter nativo + input/change/blur), select, combobox con ricerca, radio, foto con `DataTransfer`, attese con `MutationObserver`, blocco dei clic finti su Pubblica |
| `lib/avvio.js` | Compila con l'adattatore, pannello, ricompila quando il modulo cambia, riconosce la pagina di conferma e manda il link |
| `lib/pannello.js`, `lib/impara.js` | Pannello in Shadow DOM; modalità Impara (selettore stabile in `chrome.storage.local`) |
| `lib/togli.js` | Toglie un annuncio: comando Elimina, motivo «venduto», conferma, verifica |
| `lib/prezzo.js` | Aggiorna il prezzo di un annuncio: captcha/accesso = stop, campo prezzo (deve mostrare il prezzo di prima), scrittura, «Salva», conferma solo in un riquadro nuovo, verifica del prezzo mostrato |
| `lib/ritmo.js` | Ritmi senza DOM: orario 8-22 di Roma, tetto al giorno per portale, pause umane, lettura dei prezzi («€ 12.500,-»), indirizzo della pagina di modifica |
| `lib/accesso.js` | Sui portali: «sei entrato?» (solo testi dei pulsanti: Esci / Accedi) e «l'hai tolto tu?» |
| `lib/valori.js` | Valori comuni (mesi, carburanti, cambi, carrozzerie in it/de/en) |
| `adapters/<portale>.js` | Un adattatore per portale: elenco dei campi |
| `lib/jarvis.js` | 1.2.0 Jarvis nel browser (service worker): attesa dei compiti (`/api/studio/browser/attendi`, allarme 30 s o subito da Studio via ponte), finestra sua, giro `passo` con Skovo, esecuzione dei comandi (navigate, schermata, schede), siti consentiti e banche vietate, STOP (popup, riquadro nella pagina, Studio), registro per il popup |
| `lib/mani.js` | 1.2.0 le «mani» nella pagina: `read_page`/`find`/`get_page_text` con riferimenti `[ref_N]`, clic, scrittura, tasti, scorrimento, compilazione; paletti: campi protetti mai scritti, login mai inviato, pulsanti che inviano/ordinano/pagano/cancellano/pubblicano solo dopo il sì |
| `jarvis.html`, `jarvis_pagina.js` | 1.2.0 pagina iniziale della finestra di Jarvis (spiegazione + FERMA) |
| `crea_zip.py` | Crea `estensione_chrome.zip` (senza localhost; `--prova` per la versione con localhost) |
| `prove/` | Pagine finte dei 6 portali, server di prova col gestionale vero, prova Playwright (non vanno nello zip) |

Lato server: `dealfinder/web/gestionale_canali.py` (scheda per i portali, stati, ricevute firmate, togli ovunque,
coda, controllo periodico degli annunci su Subito e AutoScout24), migrazione `067_gestionale_canali.sql`.
Aggiorna prezzo: `dealfinder/web/estensione_prezzi.py` (coda `GET /api/gestionale/estensione/prezzi?k=`, esiti
`POST /api/gestionale/estensione/prezzo` con ricevuta firmata per auto + portale + prezzo: `inizio` → `aggiornato` |
`errore` | `intervento`; `POST /api/gestionale/auto/<id>/prezzo_riprova`), migrazione `084_estensione_prezzi.sql`
(colonne `prezzo_*` di `gestionale_canali`, storico/tetto `gestionale_prezzi_portali`, `gestionale_estensione`).
Stati: in_coda → in_corso → aggiornato; errore → attesa (riprova dopo 60 min, max 3) → a_mano; intervento → a_mano.
Lato gestionale: `static/scovo/gestionale_canali.js` / `.css`.

### Pacchetto

```
python3 estensione_chrome/crea_zip.py              # → estensione_chrome.zip nella radice del repo
python3 estensione_chrome/crea_zip.py --prova      # con localhost/127.0.0.1 (prove)
```

Lo stesso zip va bene per «Carica estensione non pacchettizzata» (estratto) e per il Chrome Web Store. Il
gestionale lo serve anche da `/gestionale/estensione.zip`. Prima di caricarlo sullo Store alzare `version` in
`manifest.json` e `SKOVO.versione` in `config.js`.

### Prove

```
python3 estensione_chrome/prove/server_prova.py &                       # gestionale vero + portali finti
NODE_PATH=$(npm root -g) node estensione_chrome/prove/prova_estensione.js /percorso/screenshot
node estensione_chrome/prove/prova_prezzi_sw.js      # service worker dei prezzi: orario, uno alla volta, pause, tetto
node estensione_chrome/prove/prova_prezzi.js         # lib/prezzo.js sulle pagine finte dei 6 portali (pagine_prezzi/)
```
(le due prove dei prezzi le lancia anche `tests/test_estensione_prezzi.py`).

### Aggiungere un portale

1. `config.js`: una voce in `SKOVO.portali` (nome, `url` di partenza, `domini`, `conferma`, `annuncio`, `accesso`,
   `togli`).
2. `manifest.json`: il dominio in `host_permissions` e nel secondo `content_scripts` (solo i percorsi necessari).
3. `adapters/<id>.js`: `window.SkovoAdattatori.<id> = {campi: [...]}`. Ogni campo: `chiave`, `nome` (pannello),
   `etichette` in ordine di preferenza (testo visibile), `selettori` di riserva, `tipo` (`testo` | `scelta` |
   `foto`), `valore(scheda)` (anche un elenco di testi possibili, vedi `lib/valori.js`), `facoltativo`, `aspetta`
   (campo che arriva dopo un altro), `libero` (casella con ricerca dove si può anche scrivere). `prima(M, scheda)`
   per un passo iniziale (es. la categoria).
4. Server: il portale in `CANALI`, `NOMI`, `DOMINI_PORTALI` (e se serve in `REQUISITI_PORTALE`) di
   `gestionale_canali.py`; in `gestionale_canali.js` la voce in `CANALI`.
5. Una pagina finta in `prove/server_prova.py` (`MODULI`) e un caso nella prova Playwright.

### Tarare un adattatore su un portale vero (da fare: i moduli veri non erano raggiungibili da qui)

Le etichette e i selettori degli adattatori sono **ipotesi** prese dai moduli pubblici come li conosciamo: vanno
tarati con una sessione vera, con un account di prova del salone:

1. Carica l'estensione non pacchettizzata, entra nel portale, dal gestionale premi Pubblica su un'auto di prova.
2. Nel pannello guarda i ✗. Per ognuno: DevTools → seleziona il campo → annota etichetta visibile, `name`,
   `aria-label`, ruolo (select / combobox / radio). Aggiungi l'etichetta vera in testa a `etichette` e un
   selettore stabile in `selettori` (meglio `name` o `data-testid` che classi generate).
3. Controlla i valori delle tendine (es. «Diesel» vs «Gasolio», «Station wagon» vs «SW») e aggiungi i sinonimi in
   `lib/valori.js`.
4. Pubblica davvero un annuncio di prova: verifica che la pagina di conferma corrisponda a `conferma` e che il link
   salvato corrisponda ad `annuncio` (in `config.js`).
5. Togli l'annuncio di prova con «Togli ovunque»: verifica `togli.comandi`, `motivi`, `conferme`, `chiuso`; per
   alcuni portali «Elimina» è nell'area venditore e non nella pagina pubblica dell'annuncio: in quel caso aggiungere
   in `config.js` il passaggio all'area venditore.
6. Prezzo: cambia il prezzo di un'auto di prova e guarda la scheda che si apre. Annota per `prezzo` in `config.js`:
   come si arriva alla pagina di modifica (`modifica`: indirizzo costruito dal link dell'annuncio, oppure `comandi`),
   etichetta e `name` del campo prezzo (`etichette`, `selettori`), testo del pulsante (`salva`), messaggio dopo il
   salvataggio (`salvato`) e dove l'annuncio mostra il prezzo (`mostrato`). Se un portale per salvare chiede
   «Pubblica» l'estensione si ferma apposta («da fare a mano»): va deciso col cliente prima di allargare le parole.
7. Aggiorna l'indirizzo di partenza (`url`) se il modulo è altrove, o lascialo cambiare al commerciante dalle Opzioni.
