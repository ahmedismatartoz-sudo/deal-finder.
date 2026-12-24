# Jarvis e il gestionale: cosa può fare (inventario del 13/12)

Richiesta del titolare: «Jarvis deve avere tutti gli strumenti per fare qualsiasi cosa dentro il gestionale: mettere
auto nello stock, fare appuntamenti, segnare cose, modificare le foto e una volta pronte caricarle in automatico».
Prima, a «mettila tu nello stock», Jarvis rispondeva «non ho uno strumento che crea un'auto nuova nello stock».

Confronto fatto tra le azioni a mano del gestionale (`static/scovo/gestionale*.js`, rotte `/api/gestionale/*` in
`gestionale*.py`), le rotte di Studio (`/api/studio/*`) e gli strumenti di Jarvis (`studio_cervello.STRUMENTI` + gli
`STRUMENTI` di tutti i moduli in `studio_moduli.MODULI`). Gli strumenti nuovi sono nel modulo `studio_stock.py` e
riusano le funzioni che già esistono (niente logica copiata).

## Buchi trovati e come sono stati chiusi

| Azione a mano | Dove | Prima | Adesso |
|---|---|---|---|
| Aggiungi auto (a mano) | `POST /api/gestionale/auto` | nessuno strumento | **aggiungi_auto** (dati detti) → `gestionale.crea_auto` |
| Aggiungi auto da foto con l'AI | `/api/gestionale/inserimento/*` | nessuno | **aggiungi_auto** con le foto della chat → `gestionale_inserimento.analizza_foto`, `foto_nello_stock` |
| Lettura targa (visura) | inserimento | solo `controlla_targa` (non crea niente) | **aggiungi_auto** con `targa` → `gestionale_inserimento._visura` (cache) |
| Elimina auto | `DELETE /api/gestionale/auto/{id}` | nessuno | **elimina_auto** (conferma; mai se è ancora sui portali) → `gestionale.elimina_auto` |
| Modifica prezzo d'acquisto, data d'ingresso, telaio, allestimento | `PUT /api/gestionale/auto/{id}` | `modifica_auto` non li aveva | **modifica_auto** ampliato (anche su auto venduta, solo i dati del salone) |
| Note interne dell'auto | nessuna (nuova colonna, migrazione 096) | nessuno | **nota** / **leggi_note** (`su=auto`) |
| Nota su un cliente | `POST /api/studio/crm/clienti/{id}/nota` | solo nella trattativa | **nota** (`su=cliente`) → `studio_crm.nota_cliente` |
| Nota su una scheda d'officina / appuntamento | colonne `note` già presenti | nessuno | **nota** (`su=lavoro` / `su=appuntamento`) |
| Spese sull'auto (costi di preparazione) | righe della scheda dell'auto del salone | solo aprendo una scheda a mano | **spesa_auto** (conferma) → `studio_dati.apri_lavoro` + `aggiungi_riga`; **spese_auto** legge costo e margine |
| Foto migliorate e poi pubblicazione «in automatico» | due passi a mano | due azioni separate | **prepara_e_pubblica**: un solo sì, poi in sottofondo `studio_tutto.migliora_foto` → `studio_portali.pubblica`, avviso «online» (anche quando l'estensione finisce ore dopo); **stato_preparazione** |
| Auto nuova + foto + portali in una frase | — | impossibile (l'auto non esisteva al momento del piano) | **aggiungi_auto** con `migliora_foto` / `pubblica` (stesso sì) |
| Chat: foto mandate → versioni migliorate | `modifica_foto` (solo ruota/raddrizza/luce in locale) | niente AI sulle foto della chat | **migliora_foto_chat** (versioni nuove, originali intatti, controllori «auto identica») |
| Chat: «pubblica» dopo le foto | — | le foto della chat non arrivavano allo stock | **aggiungi_auto** (`pubblica=true`) e **prepara_e_pubblica** usano da sole le foto della chat nella versione migliorata |
| Pratica di vendita: documenti | `/api/gestionale/auto/{id}/pratica` | nessuno | **documenti_auto** (cosa c'è, link per scaricare, cosa manca) |
| Scarica le foto (.zip) | `/api/gestionale/auto/{id}/foto.zip` | nessuno | link «Scarica le foto» in **foto_auto** |

Notifica «online»: nuovo tipo `online` nelle notifiche sul telefono (`studio_notifiche.TIPI`).

## Già coperti (verificati)

- Foto dell'auto: `foto_auto`, `aggiungi_foto` (foto della chat), `cambia_foto` (copertina, ordine, togli),
  `migliora_foto` (AI con i controllori: l'auto resta com'è).
- Stock: `stock`, `cambia_prezzo`, `vendi_auto`, `modifica_auto`, `genera_descrizione`, `in_vetrina`, `piano_prezzi`,
  `applica_piano`, `auto_comprata` (dal sito), `ritira_permuta`.
- Portali: `pubblica_auto`, `togli_auto`, `dove_e_pubblicata`, `stato_portali`.
- Appuntamenti: `agenda`, `crea_appuntamento`, `sposta_appuntamento` (sposta, annulla, fatto), `promemoria`,
  `promemoria_elenco`, `promemoria_togli`; prenotazioni dal sito: `sito_richieste`, `sito_conferma`, `sito_richiesta_fatta`.
- Clienti e trattative, officina, magazzino, ordini, fatture, conti, permute, b2b, social, sito, video: strumenti dei
  rispettivi moduli.

## Creare immagini, audio e video (23/12, `studio_crea.py` + `studio_crea_grafica.py`)

- `crea_immagine`: locandina, volantino (anche 2-6 auto), post, storia, cartello prezzo, PDF da stampare. Le scritte le stampa il
  server; prezzo e dati dallo stock. `crea_audio`: mp3 parlato. `trascrivi_audio`: vocali mandati in chat. `crea_video`: video
  non legati a un'auto (coda di `studio_video`). `ritocca_creazione`: cambia una cosa sola. `ritrova_creazione`: «rimandami quella di ieri».
- Prezzi, sconti, garanzie e telefoni che non risultano da nessuna parte vengono rifiutati (`controlla_fatti`).
- Sfondi con l'AI: seguono `FOTO_AI` (spento); solo per le locandine `STUDIO_CREA_SFONDO_AI=on`.

## Il caso della Chat (end-to-end, `tests/test_studio_jarvis_stock.py::test_chat_foto_migliorate_poi_pubblica_fino_all_avviso`)

1. Il salone manda le foto in chat. 2. «Sistemale» → `migliora_foto_chat`: versioni nuove (sfondo e luce), gli
originali restano. 3. «Pubblica» → se l'auto non è nello stock `aggiungi_auto` con `pubblica=true` (chiede solo i dati
che mancano: marca, modello, anno, km), se c'è già `prepara_e_pubblica`. 4. Un solo sì: l'auto entra nello stock con le
foto migliorate (targa coperta dove l'AI la vede), va in vendita, mini-sito e feed subito, API ufficiale dove c'è la
chiave (mobile.de), coda dell'estensione per gli altri portali (l'estensione apre il portale nella scheda «Jarvis» del
Chrome del salone e compila); quando l'estensione rimanda la ricevuta «pubblicato» arriva l'avviso «online» sul telefono.

## Buchi rimasti (scelti di lasciarli a mano)

- **L'ultimo clic «Pubblica» sui portali con l'estensione** (Subito, AutoScout24, Facebook, Automobile.it,
  Autosupermarket): l'estensione compila il modulo ma il clic finale resta del commerciante (regola ferma del 12/12 in
  `studio_portali` e nell'estensione; anche `usa_browser` chiede il sì prima di pubblicare). Il sì del piano di Jarvis
  potrebbe valere come quel clic, ma è una scelta del titolare e va cambiata nell'estensione: per ora non è toccata.
  Dove c'è la chiave ufficiale (mobile.de) o un feed (mini-sito, Google, Meta) la pubblicazione è già tutta automatica.

- **Fattura di vendita, firma elettronica, invio allo SDI** (`/pratica/fattura`, `/pratica/firma`, `/pratica/fattura/invia`):
  restano un tocco del titolare. Il **contratto** dal 23/12 lo prepara anche Jarvis (sotto): esce come «Contratto preparato
  da Jarvis» nei documenti dell'auto, senza numero progressivo e senza toccare la pratica né la firma elettronica.
- **Importazione dello stock** dalla pagina pubblica del salone (`/api/gestionale/import`) e **esportazioni** CSV/XML.
- **Impostazioni**: dati del salone e mini-sito (`/api/gestionale/salone`, in parte coperti da `sito_impostazioni`),
  logo, sfondo dello showroom, pubblicità (Google/Meta), simulatore della rata, chiavi dei portali e feed
  (`/api/studio/portali/chiave`, `/feed`): si collegano dalle loro sezioni (`collegamenti_guida` spiega come).
- **Segnare a mano lo stato di un portale** (`/api/gestionale/auto/{id}/canali`): lo fa l'estensione con la ricevuta
  firmata; Jarvis usa `pubblica_auto`/`togli_auto`.
- **Fattura manuale del CRM** (`POST /api/studio/crm/fatture`) e **collegamento della banca**: restano nelle pagine
  (soldi e dati fiscali).

## Regole che restano ferme

- Le azioni che creano, cambiano o cancellano dati, pubblicano o cambiano prezzi passano dal piano con UN solo sì
  (aggiungi_auto, modifica_auto, elimina_auto, spesa_auto, prepara_e_pubblica hanno la conferma; le note, come
  appuntamenti e righe di scheda, no, ma finiscono nel registro «cosa ho fatto»).
- Foto vere: l'AI sistema sfondo, luce, inquadratura; graffi, ammaccature e danni non si nascondono e non si ritoccano.
- Niente messaggi mandati da soli ai clienti (solo link pronti), niente pagamenti, tutto filtrato per `dealer_id`,
  la targa e i telefoni dei privati mai nei log.

## Il manuale del mestiere (23/12)

`manuale_mestiere` (`studio_mestiere.py`) è l'unico strumento per le domande «di mestiere»: passaggi e minivoltura, radiazioni,
IVA e margine, fatture, garanzia e recesso, pubblicità, finanziamenti, importazione dalla Germania, bollo, revisioni, targa
prova, blocchi Euro, controllo di un usato, difetti di motori e cambi, trattativa, foto, privacy. I testi stanno in
`dealfinder/web/sapere_mestiere/*.md` (come si scrive una voce: `LEGGIMI.md` lì dentro), con fonte, giorno di verifica e
scadenza. Nel prompt c'è solo una riga. Una voce scaduta viene ricontrollata sul web quando serve, al massimo
`STUDIO_MESTIERE_RICONTROLLI` volte al giorno per salone (di serie 10; 0 = mai). Elenco delle scadenze:
`python3 -m dealfinder.web.studio_mestiere`.
## Il web e i conti (23/12, `studio_ricerca_web.py` + `studio_web_leggi.py`)

| Strumento | Cosa fa | Come si sa che è vero |
|---|---|---|
| **cerca_web** | ricerca veloce (secondi), risultati e fonti come tasti sullo schermo | un link che non è uscito dalla ricerca si toglie; `trovato=false` se non c'è; se la ricerca non parte è un errore, non «non c'è» |
| **leggi_pagina** | apre una pagina o un PDF da un indirizzo, a pezzi o cercando parole dentro | il testo lo scarica il server, senza modello (solo le scansioni le legge il modello) |
| **ricerca_approfondita** | in sottofondo: più ricerche, pagine aperte, fonti a confronto, relazione e PDF; `vecchie=true` la ritrova | i numeri delle fonti nascono dalle citazioni dell'API, mai da indirizzi scritti dal modello |
| **calcola_con_codice** | totali, medie, analisi, grafici su dati del salone o Excel/CSV della Chat | senza almeno un'esecuzione riuscita del codice non esce nessun numero |

`leggi_pagina` si collega solo a indirizzi pubblici (controllo a ogni rinvio, collegamento all'IP controllato), con tetti di
peso e tempo, e non aggira accessi o captcha. I dati mandati al codice sono senza telefoni, email e IBAN; i file caricati si
cancellano subito dopo (e scadono comunque in un'ora). Tetti al giorno per salone: `STUDIO_RICERCHE_GIORNO`,
`STUDIO_RICERCHE_FONDO_GIORNO`, `STUDIO_CODICE_GIORNO`.
## 23/12: i documenti (`studio_carte.py`, `carte_modelli.py`, `carte_motore.py`, `carte_pptx.py`)

- **contratto_auto**: vendita dell'usato (garanzia legale, permuta), acquisto da privato, prenotazione con caparra, conto
  vendita, incarico, procura, ricevuta, sollecito, diffida, lettera. PDF o Word. I dati vengono da stock, pratica, clienti,
  permute, officina e fatture aperte; quello che manca resta in bianco ed è elencato in `in_bianco`.
- **correggi_documento**: il documento è salvato a pezzi (`studio_chat_file.estratto->'carta'`), quindi «correggi la clausola 3»
  cambia solo quella; `campi` cambia un dato e tiene le clausole già corrette a mano. Sempre una versione nuova.
- **ritrova_documento**, **crea_presentazione** (.pptx), **crea_excel** con `dati` (stock, vendute, magazzino, fatture, clienti).
- Le norme e la data in cui sono state rilette stanno in testa a `carte_modelli.py`: quando cambia una legge si cambia lì.
  Il contratto della pagina «Contratto e documenti» usa lo stesso testo.
- Che va fatto vedere a un professionista lo aggiunge il server in fondo alla risposta (`studio_carte.coda`), mai il documento.
