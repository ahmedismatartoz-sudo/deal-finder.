# Estensione Skovo sul Chrome Web Store — guida passo passo

Perché: oggi l'estensione si installa scaricando uno zip e caricandolo "non pacchettizzato" (4 passi, la modalità
sviluppatore accesa). Sul Chrome Web Store diventa **un clic: «Aggiungi a Chrome»**, e si aggiorna da sola.

Fino a quando non c'è lo Store, la pagina **/estensione** del sito (es. https://scovo.onrender.com/estensione) guida
il salone con 4 passi grandi illustrati e dice da sola «Estensione installata ✓». Appena la scheda sullo Store è
pubblicata, si incolla il suo link come `ESTENSIONE_STORE_URL` (pagina /gestione → Collegamenti, oppure gruppo
«dealfinder-secrets» su Render) e la pagina mostra **solo** il grande tasto «Aggiungi a Chrome».

Tutto quello che serve è già pronto nel repository: tu crei l'account e carichi.

| Cosa | Dove |
|---|---|
| Zip pulito per lo Store (controllato) | `python3 estensione_chrome/crea_zip.py --store` → `estensione_chrome_store.zip` |
| Icona 128×128 | `estensione_chrome/icone/128.png` (già dentro lo zip) |
| 4 screenshot 1280×800 | `estensione_chrome/store/screenshot_1.png` … `screenshot_4.png` |
| Riquadro promozionale 440×280 | `estensione_chrome/store/promo_440x280.png` |
| Marquee 1400×560 (facoltativo) | `estensione_chrome/store/promo_1400x560.png` |
| Testi della scheda e giustificazioni | `estensione_chrome/store/scheda.json` (copiati qui sotto) |
| Informativa privacy pubblica | `/privacy-estensione` sul sito (es. https://scovo.onrender.com/privacy-estensione) |
| Rifare le immagini | `node estensione_chrome/store/genera_immagini.js` (Playwright, pagine vere dell'estensione) |

## 1. Account sviluppatore Google (una volta sola, ~15 minuti)

1. Usa un account Google **di Skovo** (non personale), con un'email che controlli spesso: **dopo non si può più
   cambiare** l'email dell'account sviluppatore.
2. Apri la [Developer Dashboard del Chrome Web Store](https://chrome.google.com/webstore/devconsole) ed entra.
3. Accetta l'accordo per gli sviluppatori e le norme.
4. Paga la **quota di registrazione una tantum** (si paga una volta sola; al momento in cui scriviamo sono 5 dollari
   USA: l'importo esatto lo mostra Google al pagamento). Fonte:
   [Register your developer account](https://developer.chrome.com/docs/webstore/register).
5. Nella scheda **Account** compila nome dello sviluppatore («Skovo») ed email di contatto, e verifica l'email.
6. Dichiarazione **commerciante / non commerciante** (Unione Europea, Digital Services Act): Skovo è un'attività, quindi
   **«commerciante» (trader)**: servono indirizzo, telefono ed email dell'azienda, che Google verifica e mostra nella
   scheda. Fonti: [Trader/Non-Trader](https://developer.chrome.com/docs/webstore/program-policies/trader-disclosure),
   [Trader FAQ](https://developer.chrome.com/docs/webstore/program-policies/trader-verification-faq).
7. Attiva la verifica in due passaggi sull'account Google (è comunque una buona idea per un account che pubblica codice).

**NON creare l'account per conto di qualcun altro**: lo fa il titolare di Skovo con i suoi dati.

## 2. Crea lo zip (1 minuto)

Dalla cartella del progetto:

```
python3 estensione_chrome/crea_zip.py --store
```

Lo script **controlla** il pacchetto prima di scriverlo (`verifica_store()`): Manifest V3, nome ≤ 75 caratteri,
descrizione ≤ 132, icone 16/48/128 delle misure giuste, solo i permessi giustificati qui sotto, `<all_urls>` solo
tra i permessi **facoltativi**, niente `localhost`, niente codice remoto (`eval`, `new Function`, script da internet),
nessun file di prova (`prove/`), niente `.py` o `.md`, e ogni file citato dal manifest presente. Se trova un problema
lo scrive e **non** crea lo zip. Per un aggiornamento: alza `version` in `estensione_chrome/manifest.json` e in
`config.js` (lo Store rifiuta la stessa versione due volte), poi rifai lo zip.

## 3. Carica e compila la scheda (~30 minuti)

Fonte: [Publish in the Chrome Web Store](https://developer.chrome.com/docs/webstore/publish).

1. Developer Dashboard → **Add new item** → scegli `estensione_chrome_store.zip` → **Upload**.
2. **Store listing** (scheda):
   - **Titolo** (dal manifest): `Skovo - compila annunci`
   - **Descrizione breve** (dal manifest, 129 caratteri): «Compila i moduli dei portali auto con i dati di Skovo e
     aggiorna i prezzi dei tuoi annunci. Il clic su Pubblica lo fai sempre tu.»
   - **Descrizione lunga**: copia il campo `lunga` di `estensione_chrome/store/scheda.json`.
   - **Categoria**: Produttività → Strumenti (o «Workflow & Planning»). **Lingua**: italiano.
   - **Immagini**: icona 128 (dallo zip), i 4 screenshot 1280×800, il riquadro 440×280 (e il marquee 1400×560 se
     vuoi). Obbligatori solo icona e almeno 1 screenshot. Fonte:
     [Supplying images](https://developer.chrome.com/docs/webstore/images).
   - **Sito**: https://scovo.onrender.com (o il dominio di Skovo).
3. **Privacy** (pratiche sulla privacy):
   - **Scopo unico**: «Compilare e tenere aggiornati, nel browser del salone, gli annunci delle auto del salone sui
     portali di annunci, con i dati del gestionale Skovo.»
   - **Giustificazione dei permessi** (copia e incolla):
     - `storage`: Salva sul computer le impostazioni dell'estensione (portali scelti, chiave del salone, Jarvis acceso sì/no).
     - `scripting`: Inserisce i dati dell'auto nei moduli dei portali (Subito, AutoScout24, ...) aperti dal commerciante.
     - `alarms`: Controlla ogni 30 secondi se ci sono annunci da aggiornare o togliere o un compito per Jarvis.
     - `notifications`: Avvisa il commerciante quando un annuncio è compilato o quando serve un suo clic.
     - **Autorizzazioni host**: I siti dei portali auto dove il commerciante pubblica (per compilare i moduli e
       aggiornare i prezzi dei SUOI annunci) e i siti di Skovo (per ricevere i dati dell'auto). Nessun altro sito.
     - **`<all_urls>` (facoltativo)**: si chiede solo se il commerciante accende «Jarvis può usare il browser» nelle
       opzioni, e Jarvis lavora solo nei siti che il commerciante elenca in Studio.
   - **Codice remoto**: «No, non uso codice remoto» (tutto è nel pacchetto; dal server arrivano solo dati JSON).
   - **Dati raccolti**: spunta solo **Contenuto del sito web** (i campi dei moduli dei portali; con Jarvis acceso il
     testo delle pagine dei siti scelti). NON spuntare autenticazione, dati personali, finanziari, posizione,
     cronologia, comunicazioni.
   - Spunta le **tre dichiarazioni** (non vendo i dati; non li uso per altro; non per il credito).
   - **URL dell'informativa privacy**: https://scovo.onrender.com/privacy-estensione
4. **Distribution** (distribuzione): gratis; paesi: Italia (e Germania se serve per mobile.de); **visibilità:
   «Non in elenco» (Unlisted)** consigliata: la installa solo chi ha il link (i saloni di Skovo), non compare nelle
   ricerche. Si può passare a «Pubblica» quando vuoi.
5. **Test instructions** (istruzioni per i revisori): «Serve un account Skovo. Account di prova: <email> / <password>
   (crealo apposta, solo per la revisione, con un salone finto). Apri https://scovo.onrender.com/gestionale, scheda
   Canali, premi Pubblica su un'auto: l'estensione apre i portali e compila; il clic su Pubblica non viene mai premuto.»
   **Non** dare l'account vero del salone.
6. **Submit for Review** → conferma. Se vuoi decidere tu il momento, togli la spunta della pubblicazione automatica
   («deferred publishing»): dopo l'approvazione hai **fino a 30 giorni** per premere Pubblica.

## 4. Revisione: quanto ci vuole

Fonte: [Chrome Web Store review process](https://developer.chrome.com/docs/webstore/review-process).

- **Di solito pochi giorni**, **a volte qualche settimana**. Se resta in revisione **più di 3 settimane**, scrivi al
  supporto sviluppatori.
- Può durare di più per: sviluppatore nuovo, estensione nuova, **permessi ampi** (`<all_urls>`, anche se facoltativo:
  è il caso nostro, per Jarvis nel browser), modifiche grandi. Conta 1–2 settimane la prima volta.
- Gli sviluppatori nuovi possono avere al massimo **due** estensioni pubblicate.
- Se arriva un rifiuto, l'email dice la norma: si corregge, si alza la versione, si rifà lo zip e si ricarica.

## 5. Dopo l'approvazione (5 minuti)

1. Copia il link della scheda (es. `https://chromewebstore.google.com/detail/skovo-compila-annunci/<id>`).
2. Incollalo come **`ESTENSIONE_STORE_URL`** in /gestione → Collegamenti («Tutti i dettagli» → estensione) oppure nel
   gruppo «dealfinder-secrets» su Render. **Mai sul servizio web «scovo»: ha raggiunto il limite di 300 variabili.**
3. La pagina /estensione mostra solo **«Aggiungi a Chrome»**.
4. Sui computer dove l'estensione era stata caricata a mano: togli quella vecchia (chrome://extensions → Rimuovi) e
   installa quella dello Store, così non ce ne sono due.
5. Gli aggiornamenti futuri: alza la versione, `crea_zip.py --store`, Dashboard → l'estensione → **Package → Upload
   new package** → Submit. Chrome li installa da solo sui computer dei saloni.

## Edge, Opera, Brave

Sono browser basati su Chromium: l'estensione funziona uguale (stesse API: storage, scripting, alarms,
notifications, Manifest V3).

- **Edge**: dal link del Chrome Web Store premi «Consenti estensioni da altri store», poi «Aggiungi a Chrome».
  A mano: `edge://extensions` → Modalità sviluppatore (a sinistra) → «Carica decompressa».
- **Opera**: installa prima «Install Chrome Extensions» dal negozio di Opera (addons.opera.com), poi apri il link
  dello Store. A mano: `opera://extensions` → Modalità sviluppatore → «Carica estensione non pacchettizzata».
- **Brave**: come Chrome (`brave://extensions`).
- Per comparire anche nel negozio di Edge (facoltativo) si usa lo stesso zip su Microsoft Partner Center.

La pagina /estensione spiega questi passi al salone.
