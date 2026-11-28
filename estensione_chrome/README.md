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

Quando l'estensione sarà sul Chrome Web Store, basterà un clic: in `gestionale_canali.js` si mette il link in
`CHROME_STORE`.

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
| `lib/accesso.js` | Sui portali: «sei entrato?» (solo testi dei pulsanti: Esci / Accedi) e «l'hai tolto tu?» |
| `lib/valori.js` | Valori comuni (mesi, carburanti, cambi, carrozzerie in it/de/en) |
| `adapters/<portale>.js` | Un adattatore per portale: elenco dei campi |
| `crea_zip.py` | Crea `estensione_chrome.zip` (senza localhost; `--prova` per la versione con localhost) |
| `prove/` | Pagine finte dei 6 portali, server di prova col gestionale vero, prova Playwright (non vanno nello zip) |

Lato server: `dealfinder/web/gestionale_canali.py` (scheda per i portali, stati, ricevute firmate, togli ovunque,
coda, controllo periodico degli annunci su Subito e AutoScout24), migrazione `067_gestionale_canali.sql`.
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
```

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
6. Aggiorna l'indirizzo di partenza (`url`) se il modulo è altrove, o lascialo cambiare al commerciante dalle Opzioni.
