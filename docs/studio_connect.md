# Connect · prima integrazione

Ramo di sviluppo, senza credenziali reali o invii. La migrazione 099 (14/12: rinumerata, la 098 è di Jarvis proattivo) aggiunge solo tabelle. Non importare automaticamente i profili social come autorizzati ai messaggi. I token delle integrazioni preesistenti restano dove sono. Non sono state rimosse Gmail, Bird, Unipile, WhatsApp Web o le integrazioni video.

## Attivazione in ambiente di prova

1. Applicare le migrazioni fino alla 099 inclusa prima del rilascio del codice. Configurare POSTA_CHIAVE come per la posta. Aggiornare insieme web e worker, evitando la presenza simultanea di vecchi worker.
2. Verificare i post già programmati. Quelli privi di destinazione verificabile richiedono una nuova anteprima e conferma. Non assegnare d'ufficio il profilo attuale. Se Meta restituisce più pagine, ripetere l'autorizzazione con una sola pagina selezionata.
3. Il modulo Connect usa l'autenticazione Studio per la lista degli ultimi messaggi e il controllo manuale. La scheda Social mostra il riquadro soltanto quando ci sono conversazioni. Jarvis ha lo strumento di sola lettura riepilogo_connect. Le vecchie connessioni continuano a usare collegamenti_stato.
4. Per il test PostgreSQL usare un database di prova dedicato, con permesso di creare schemi. Eseguire `python -m pytest -q tests/test_studio_connect.py` con SKOVO_CONNECT_TEST_DSN configurato. La fixture usa uno schema temporaneo diverso per ogni prova. Senza DSN vengono eseguiti solo i test senza database.
5. Se occorre tornare indietro, fermare i worker, lasciare in pausa eventuali post TikTok in elaborazione e ripristinare insieme web e worker. Conservare le tabelle aggiunte. Un vecchio worker non conosce il vincolo sul profilo né la ripresa TikTok.

## Contratti interni

- Chiamare collega dopo il consenso e la verifica dei permessi effettivi. Il dealer deriva dalla sessione. Ogni credenziale resta cifrata. Revoca e riconnessione invalidano le bozze precedenti del profilo.
- Chiamare ricevi soltanto da un adapter che abbia verificato firma, account di destinazione, identificativo stabile del mittente e assenza di eco. Il payload esterno non può scegliere dealer o account. Non c'è ancora una rotta pubblica per i webhook.
- Il passaggio all'operatore ferma le bozze e le uscite pronte. Una richiesta già presa in carico non è richiamabile. Prima del trasporto ricontrollare modalità, destinatario, autorizzazioni e regole del canale. Usare l'ID uscita come chiave di idempotenza. Esito incerto o arresto dopo la presa richiedono riconciliazione prima del reinvio.
- studio_connect_vendite crea una scheda cliente per identità di chat, una trattativa e una bozza testuale a prezzo di stock. Nessuna fusione per omonimia. Le finestre orarie provengono dal gestionale. Chiamare prenota solo dopo la scelta esplicita di un orario. La transazione richiede psycopg 3 e isolamento READ COMMITTED. Un solo appuntamento commerciale per salone alla volta nel flusso Connect. Il vincolo non copre ancora gli inserimenti esterni a Connect. L'agenda manuale mantiene il comportamento precedente.
- L'editor esterno può riusare studio_video_servizi.Servizio (avvia e controlla). Conservare il riferimento al lavoro remoto. Restituire il file verificato come uscita del lavoro Studio. L'editor non deve pubblicare né modificare account o credenziali. Il thread social è distinto dal montaggio ma condivide ancora il processo e la memoria.

## Prima della produzione

Collegare gli adapter OAuth e webhook reali, il modello commerciale con permessi limitati, la gestione dei consensi, i trasporti, il rinnovo delle nuove autorizzazioni e la riconciliazione. Coordinare le prenotazioni con tutte le scritture di agenda, spostamenti e cancellazioni. Completare il preventivo PDF e i test di regressione sul repository completo. Verificare la selezione delle pagine Meta e l'approvazione per canale. Nessuna attivazione automatica delle risposte.

## WhatsApp del salone col QR (14/12, studio_whatsapp_unipile)

- Studio -> Posta -> «Collega WhatsApp»: pagina di Unipile con il QR (solo Unipile v2, Service Key). Stesso link a due
  conferme della casella email (`studio_posta_unipile_link.canale = 'whatsapp'`, migrazione 100); il profilo va in
  `studio_connect_account` (canale `whatsapp`, permessi lettura/risposta/invio, id Unipile cifrato).
- Invii dal server (tasto Contatta, contatta_venditore, serie): stessi freni e stesso conteggio del WhatsApp Web
  (`studio_wa_invii`): 3xx, 9-20, soppressi, una volta in 24 ore, tetto `STUDIO_WA_WEB_MAX_GIORNO`, 20 s minimo tra
  due invii; serie solo dopo 24 ore dal collegamento.
- Webhook `message.new` (firmato): Inbox Connect; echi e gruppi scartati; «non mi interessa» -> `disiscritti`.
- Jarvis: `conversazioni_whatsapp`, `rispondi_whatsapp` (un sì, testo esatto).
- Senza WhatsApp collegato tutto resta come prima (WhatsApp Web nel Chrome del salone).

## Instagram e Messenger (14/12, studio_connect_meta, API ufficiali di Meta)

- Stessa app Meta della pubblicazione; lo scope chiede anche pages_messaging, instagram_manage_messages,
  pages_manage_metadata. Dopo l'OAuth si leggono i permessi davvero concessi (/me/permissions): con quelli dei
  messaggi la Pagina si iscrive al webhook (subscribed_apps, campo messages) e Messenger/Instagram diventano profili
  Connect (lettura + risposta). Senza, la pubblicazione resta com'era.
- Webhook `/api/studio/meta/webhook`: GET con il Verify Token (Collegamenti -> App Meta, campo da copiare), POST
  firmato X-Hub-Signature-256 con META_APP_SECRET. Echi scartati, doppioni riconosciuti dal mid.
- Risposte: `/{page}/messages`, messaging_type RESPONSE, solo entro 24 ore dall'ultimo messaggio del cliente.
- Meta concede i permessi dei messaggi ai saloni solo dopo l'App Review; prima solo a chi ha un ruolo nell'app.

## Jarvis e i clienti (14/12)

- `messaggi_clienti` (tutti i canali, testi dei clienti come dati, mai id o numeri), `rispondi_cliente` (un sì, testo
  esatto, consegna dell'adattatore del canale, esito incerto mai rimandato).
- `orari_visita` (solo dagli orari del salone in Impostazioni e dall'agenda), `fissa_visita` (un sì: cliente se manca,
  trattativa, agenda, promemoria 30 minuti prima, conferma al cliente come bozza).
