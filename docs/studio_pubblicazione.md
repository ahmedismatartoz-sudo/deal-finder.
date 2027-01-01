# Messa online di Skovo Studio (runbook)

Scritto il 13/12/2026 (ondata 4, "pubblicazione"). Vale per la prima messa online di Studio per WRC Auto.
Si legge dall'alto in basso e si spunta. Regole generali: `REGOLE_DEPLOY.md` (finestre 13:00 e 20:00, canarino,
come si torna indietro).

Servizi Render interessati:

| Servizio | Id | Cosa fa per Studio |
|---|---|---|
| sito `scovo` (web) | `srv-db4k2q6i0phs73d00g80` | pagina `/studio`, Jarvis, migrazioni all'avvio (`init_db`), giro degli avvisi (ogni 5 min), notifiche (ogni 30 s) |
| worker `scovo-tempo-reale` | `srv-dbr53fl6e07s73ai0q20` | tempo reale come prima + filo `studio-video` (video con ffmpeg, pubblicazione dei post social programmati) |
| Postgres `dealfinder-db` | | 21 migrazioni nuove, `074`-`094`, solo aggiunte (`093_ondata4_indici.sql`: solo indici sulle tabelle `studio_*`; `094_studio_chat.sql`: 3 tabelle nuove della Chat di Jarvis) |

I cron non cambiano comportamento (non leggono niente di Studio).

## Cosa abbiamo verificato prima (13/12, in locale)

- **Migrazioni 074-092** su un Postgres 16 pulito con tutte le 90 migrazioni del progetto in ordine di nome (come
  `dealfinder/db.py`): nessun errore, rieseguibili (rifatte due volte sopra se stesse), nessuna estensione nuova
  (resta solo `pg_trgm`, che Render ha). Su una copia "di produzione" (100.000 annunci, 200.000 eventi di prezzo,
  6.000 auto del gestionale, 18.000 canali, 8.000 contatti dal sito, 30.000 invii, 164 MB): **0,3 secondi in tutto**,
  la più lenta 37 ms. Le tabelle esistenti non vengono riscritte (stesso file su disco, stesse righe). Toccano solo
  `gestionale_auto` (2 colonne + un trigger), `gestionale_canali` (5 colonne), `gestionale_richieste` (3 colonne):
  colonne vuote o con un valore fisso, quindi un lucchetto di pochi millisecondi; con il `lock_timeout` di 4 s di
  `db.migrate` una query lunga del cron non può bloccare il sito. `listings` e le altre tabelle grandi non si toccano.
- **Migrazione 093** (`093_ondata4_indici.sql`, aggiunta con l'unione dell'ondata 4): solo `CREATE INDEX IF NOT EXISTS`
  sulle tabelle `studio_*` (nuove, ancora piccole), nessun dato cambia; provata con le altre su database pulito
  (`tests/test_ondata4_pubblicazione.py`) e sui dati grandi di `tests/test_ondata4_velocita.py`.
- **Avvio senza le variabili nuove** (nessuna chiave di Studio, niente GEMINI, VAPID, Enable Banking, META): sito e
  worker partono senza `Traceback`, i 18 moduli di Studio si caricano (17 + `collegamenti`, unione ondata 4), le integrazioni si spengono con una frase
  ("manca la chiave AI", "il collegamento diretto alla banca non è attivo", "Voce non configurata"...). Di notte
  (22-8) il giro degli avvisi non fa niente, i post social si spostano alle 8, nessun invio.
- **`CONFIG_IMPRONTA` e canarino**: impronta identica a prima di Studio e identica con o senza le variabili di
  Studio (nessuna entra nelle regole); con le regole di produzione il canarino non trova regole diverse.
- **Sito dei clienti attuali**: tutte le 261 rotte del sito di prima (commit `cab5314`, l'ultimo di main prima di
  Studio) rispondono con la stessa funzione; home, gestionale, mini-siti `/salone/<slug>`, feed Google, robots,
  sitemap, login: stesse risposte, byte per byte. Uniche differenze volute: `/studio` esiste, `PUT /api/me` con
  dati sbagliati risponde 400 invece di 500, l'admin vede anche il permesso "studio".
- **Memoria del sito**: 81 MB a riposo, 86 MB dopo 200 richieste a Studio (109 rotte diverse); tutti i moduli
  caricati in memoria +7 MB rispetto a prima. Ben sotto i 2 GB (l'elenco delle auto resta la parte grande).
- **Memoria dei video (worker)**: un video di un'auto con 8 foto, 9:16 + 16:9 a 1080p arriva a **~1 GB** tra
  Python e ffmpeg (720p: ~680 MB). Vedi "Worker e video" qui sotto: su un worker da 512 MB i video si spengono da
  soli e il tempo reale non rischia.

## 1. Variabili

Dove: Render → servizio → **Environment**. Quando si salva, scegliere **"Save only"** (senza deploy): il deploy si
fa una volta sola al passo 3. Le variabili che servono **sia al sito sia al worker** vanno nel gruppo
**`dealfinder-secrets`** (Render → Env Groups): il worker lo legge già (`render-worker.yaml`), e anche i cron (che
le ignorano). Nessuna di queste variabili cambia `CONFIG_IMPRONTA` né il canarino (controllato dai test). **Non
creare variabili nuove che comincino con `SITO_`, `AI_`, `POLICY_`, `MARGINE_` e gli altri prefissi delle regole**:
finirebbero nelle regole.

### Obbligatorie per domani

| Variabile | Dove | Valore / dove si prende |
|---|---|---|
| `STUDIO_MODEL` | web | **`STUDIO_MODEL=claude-opus-5-5`** (il modello di Jarvis; senza, usa `AI_MODEL_DEEP`, che NON va toccato perché è una regola) |
| `ANTHROPIC_API_KEY` | gruppo (c'è già) | console.anthropic.com → API keys. Senza: Jarvis risponde "L'assistente non è attivo in questo momento (manca la chiave AI)" |

Il permesso: WRC Auto deve avere **"Studio (Jarvis + officina)"** in `/gestione` → commercianti → WRC → "Accesso a".
In alternativa in `ACCOUNT_CLIENTI` (o `ACCOUNT_NUOVI` / `ACCOUNT_AGG_*`) con `"permessi": ["auto", "studio"]` (da
questa ondata "studio" non viene più scartato, e un cambio dei permessi su Render non toglie più "studio" dato dal
pannello).

### Facoltative, da mettere prima di collegare le cose (si possono aggiungere dopo, una alla volta)

| Variabile | Dove | Dove si prende | Senza |
|---|---|---|---|
| `POSTA_CHIAVE` | **gruppo** | una frase lunga a caso, scelta UNA volta (cifra i token di Gmail e dei social). **Mai cambiarla** dopo aver collegato qualcosa | non si collegano Gmail né i social |
| `STUDIO_VAPID_PUBLIC`, `STUDIO_VAPID_PRIVATE` | web | `python3 scripts/studio_vapid_chiavi.py` (scrive un file privato; Render → Add from .env) | niente notifiche sul telefono (gli avvisi restano nella pagina) |
| `STUDIO_VAPID_SUB` | web | `mailto:` del titolare di Skovo (facoltativa: se no `PUBLIC_URL`) | |
| `STUDIO_PUSH_HOST` | web | solo per aggiungere servizi push diversi da quelli noti | |
| `CARTESIA_API_KEY` | **gruppo** (oggi è sul web: copiarla) | play.cartesia.ai → API keys | voce del telefono; video senza voce fuori campo |
| `STUDIO_VOCE` | web | `cartesia` / `openai` / `elevenlabs` (facoltativa) | sceglie da sola |
| `GEMINI_API_KEY` (o `GOOGLE_AI_KEY`) | **gruppo** | aistudio.google.com → API key | niente foto rifatte (Nano Banana) né video Google |
| `FOTO_AI_FORNITORE`, `FOTO_AI_KEY`, `NANOBANANA_MODELLO`, `NANOBANANA_MODELLO_COPERTINA`, `FOTO_CONTROLLORE_MODELLO`, `FOTO_CONTROLLO_SOGLIE`, `FOTO_RITENTATIVI`, `FOTO_AVVOCATO_SEMPRE` | gruppo | scelte delle foto (`FOTO_AI_FORNITORE=nanobanana`); predefiniti già giusti | |
| `VIDEO_GOOGLE_ATTIVO`, `VIDEO_GOOGLE_MODELLO` | gruppo | `VIDEO_GOOGLE_ATTIVO=1` + `GEMINI_API_KEY` | niente video Google (Veo) |
| `META_APP_ID`, `META_APP_SECRET`, `META_GRAPH_VERSION` | **gruppo** (il worker pubblica) | developers.facebook.com → app → Facebook Login for Business; URL di ritorno `https://scovo.onrender.com/api/studio/social/meta/ritorno` | Instagram/Facebook non collegabili |
| `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `TIKTOK_APPROVATA` | gruppo | developers.tiktok.com (Content Posting API); `TIKTOK_APPROVATA=1` solo ad app approvata | TikTok non collegabile |
| `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_APPROVATA` | gruppo | Google Cloud → OAuth (se mancano usa `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`, che oggi sono solo sul web: per il worker servono nel gruppo) | YouTube non collegabile |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | web (ci sono già) | Google Cloud; aggiungere l'URL di ritorno `https://scovo.onrender.com/api/studio/posta/gmail/ritorno` | Gmail non collegabile |
| `POSTA_GMAIL_OGNI_S`, `POSTA_GIORNI`, `STUDIO_POSTA_MODEL` | web | facoltative (120 s, 365 giorni, modello veloce) | |
| `BIRD_API_KEY`, `BIRD_WEBHOOK_SECRET`, `BIRD_REGION` | web | pannello Bird → API key e webhook verso `https://scovo.onrender.com/api/studio/posta/bird` | niente WhatsApp in Studio |
| `UNIPILE_API_KEY` (+ `UNIPILE_DSN`, `UNIPILE_WEBHOOK_SECRET` solo per i vecchi account v1) | archivio cifrato (Gestione → Collegamenti) | dashboardv2.unipile.com → app → API Keys → **Service Key** (non Account key); niente DSN nella v2; «Prova» registra da sola il webhook verso `https://scovo.onrender.com/api/studio/posta/unipile/webhook` e salva il suo segreto | niente «Collega email» (Gmail, Outlook, Aruba...) né «Invia» dalla casella del salone |
| `ZERNIO_API_KEY` | **gruppo** o archivio cifrato (Gestione → Collegamenti) | zernio.com/dashboard/api-keys (primi 2 account social gratis, poi circa 6 $/account); «Prova» legge i profili; il webhook (messaggi, commenti, post) `https://scovo.onrender.com/api/studio/zernio/webhook` (firmato `X-Zernio-Signature`) si registra da solo al primo «Collega» | senza app Meta/TikTok/YouTube nostre: niente «Collega» social, niente pubblicazione né messaggi Instagram/Facebook |
| `ENABLEBANKING_APP_ID`, `ENABLEBANKING_PRIVATE_KEY` | web | enablebanking.com → applicazione (chiave RSA); URL di ritorno `https://scovo.onrender.com/api/studio/conti/banca/ritorno` | "il collegamento diretto alla banca non è attivo" (gli estratti conto si caricano a mano) |
| `STUDIO_CONTI_RITORNO` | web | solo se l'URL di ritorno è diverso da `PUBLIC_URL` + `/api/studio/conti/banca/ritorno` | |
| `STUDIO_CONTI_BANCA_SALONE` | web | id del salone (WRC) legato all'applicazione Enable Banking in modalità ristretta | |
| `STUDIO_CONTI_MODEL` | web | facoltativa | |
| `FATTURA_API_KEY` | web (c'è già se usata dal gestionale) | Fatture in Cloud / fornitore SDI | fatture solo in XML da scaricare |
| `STUDIO_FATTURE_RICEVUTE_SALONE` | web | id del salone a cui appartiene la `FATTURA_API_KEY` (le fatture ricevute si scaricano solo per lui) | non si scaricano le ricevute |
| `FIRMA_API_KEY` | web (c'è già) | Yousign | firma su carta |
| `OPENAPI_TOKEN` | web (c'è già) | openapi.com / InfoTarga | visura targa a mano |
| `CREATOMATE_API_KEY`, `CREATOMATE_TEMPLATE_ID`, `HEYGEN_API_KEY`, `HEYGEN_AVATAR_ID`, `HEYGEN_VOICE_ID`, `SUBMAGIC_API_KEY`, `SUBMAGIC_TEMPLATE`, `STUDIO_SERVIZI_OGNI_S` | gruppo | servizi video a pagamento (facoltativi) | si usa ffmpeg nostro |
| `STUDIO_GITHUB_TOKEN` (o `GITHUB_TOKEN`), `STUDIO_RICHIESTE_REPO`, `STUDIO_RICHIESTE_AGENTE` | web | richieste "su misura" anche come issue su GitHub (facoltativo) | le richieste arrivano per email e nella pagina admin |
| `STUDIO_B2B_MODEL`, `STUDIO_VIDEO_MODEL`, `STUDIO_BROWSER_MODEL`, `STUDIO_RITORNO_MODEL`, `STUDIO_STRUMENTI_A_RICHIESTA` | web / gruppo | modelli dei moduli (predefinito il veloce; il browser usa `STUDIO_MODEL`) | |
| `STUDIO_RICERCA_MODEL`, `STUDIO_RICERCHE_WEB` | web | facoltative: modello delle ricerche web di Jarvis in background (predefinito `STUDIO_MODEL`) e ricerche massime per domanda (3); la ricerca usa prima il modello veloce | |
| `STUDIO_CREA_SFONDO_AI` | web | facoltativa: `on` accende gli sfondi generati SOLO per le locandine, mai per le foto delle auto (di serie seguono FOTO_AI, spento) |
| `STUDIO_MESTIERE_RICONTROLLI` | web | facoltativa: quante voci scadute del manuale del mestiere Jarvis ricontrolla da solo sul web al giorno per salone (di serie 10; 0 = mai, lo dice e basta) |
| `STUDIO_RICERCA_MODEL`, `STUDIO_RICERCHE_WEB` | web | facoltative: modello delle ricerche web di Jarvis in background (predefinito `STUDIO_MODEL`) e ricerche massime per domanda (5); la ricerca usa il modello forte, il veloce solo se il forte non risponde | |
| `STUDIO_RICERCHE_GIORNO`, `STUDIO_RICERCHE_FONDO_GIORNO`, `STUDIO_CODICE_GIORNO` | web | facoltative: tetti al giorno per salone di ricerche web (150), ricerche approfondite (15), conti col codice (60) | |
| `AI_WEB_FETCH_TOOL`, `AI_CODICE_TOOL` | web | facoltative: versione degli strumenti di Anthropic (`web_fetch_20250910`, `code_execution_20250825`) | |
| `STUDIO_COMMENTI_MODEL` | web | facoltativa: modello che legge i commenti social e riconosce i clienti (predefinito `STUDIO_MODEL`, lo stesso di Jarvis) | |
| `FOTO_INSEGNA_SALONE` | web | facoltativa (predefinito 1): lo showroom delle foto con l'insegna col nome del salone; 0 = senza insegna | |
| `FOTO_PROVA_DEALER`, `FOTO_PROVA_GIRO` | worker video | facoltative: prova vera dello studio foto per quel salone, una volta per giro (showroom + una foto, avviso coi link) | |
| `FOTO_SALONE` | worker video | facoltativa: id o parte del nome del salone: crea una volta le 8 inquadrature del suo showroom con l'insegna (restano per sempre) | |
| `FOTO_SALONE_COPIA` | worker video | facoltativa: `da:a` (id dei saloni): copia le 8 inquadrature già fatte su un altro account, senza rigenerarle | |
| `PORTALI_ORARIO` | web | facoltativa: `giorno` = l'estensione lavora sui portali solo 8-22 (predefinito dal 15/12: a qualsiasi ora) | |
| `FOTO_AI` | web, worker video | `on` riaccende le foto con l'AI (Nano Banana, Photoroom). Predefinito SPENTO dal 15/12 (scelta del titolare): pulsante del gestionale nascosto, strumenti di Jarvis tolti, nessuna chiamata a Google | |
| `STUDIO_VELOCE`, `STUDIO_MODEL_VELOCE` | web | velocità di Jarvis: le frasi semplici vanno al modello veloce (predefinito `AI_MODEL_FAST`), le azioni importanti le riprende `STUDIO_MODEL`. Dal 20/12 le cose da fare che diventano un file o escono dal salone (preventivi, documenti, messaggi ai clienti, pubblicare) e tutte le richieste della voce dal vivo partono direttamente dal modello forte. `STUDIO_VELOCE=off` = sempre il modello forte | |
| `STUDIO_DIRETTI` | web | `off` spegne i comandi diretti senza modello («apri lo stock», «cerca la Golf nello stock») | |
| `STUDIO_GERMANIA_TIMEOUT` | web | facoltativa: secondi di attesa di AutoScout24 quando Jarvis cerca in Germania (12); una prova sola, senza le attese della raccolta | |
| `STUDIO_SI_DOPO_FUORI` | web | facoltativa: `1` = rimette il sì in più dopo file, foto, messaggi e pagine (tolto dal 15/12 per scelta del titolare; le azioni importanti hanno sempre il loro sì) | |
| `STUDIO_CONFERME` | web | facoltativa: `tutte` = rimette il sì anche sulle azioni interne (aggiungere/modificare auto, foto, spese, pagate…) che dal 15/12 Jarvis fa da solo per scelta del titolare; messaggi, pubblicazioni, prezzi, vendite, eliminazioni e fatture hanno sempre il loro sì | |
| `STUDIO_SOCIAL_NEL_WORKER` | worker video | facoltativa: `1` = il worker dei video pubblica anche i post social (dal 15/12 li pubblica il sito, che ha le chiavi dei token; al worker servirebbero POSTA_CHIAVE e le chiavi delle piattaforme) | |
| `STUDIO_BOT_MODEL` | web | facoltativa: modello dell'assistente clienti (di base quello veloce) | |
| `STUDIO_RISPOSTA_VELOCE` | web | facoltativa: `0` = dopo le letture la risposta di Jarvis la scrive il modello forte (di base il veloce) | |
| `STUDIO_PARERE` | web | facoltativa: `off` spegne il «pensa a fondo» di Jarvis (domande da parere: modello forte, parere col perché, controllo dei numeri coi dati); di base acceso | |
| `STUDIO_RIPROVA` | web | facoltativa: `off` spegne il secondo tentativo di Jarvis (20/12: se risponde «non riesco», fa domande inutili o racconta le auto a memoria senza aver usato strumenti, la frase si rifà una volta col modello forte); di base acceso | |
| `STUDIO_MEMORIA`, `STUDIO_MEMORIA_MODEL` | web | facoltative (20/12, migrazione 110): `off` spegne la memoria che Jarvis impara parlando (clienti, decisioni, promesse; quella già imparata resta nel prompt); modello che la estrae (predefinito `AI_MODEL_FAST`, una chiamata solo quando la frase sembra contenere qualcosa da ricordare) | Jarvis ricorda solo i fatti detti con «ricordati che…» |
| `STUDIO_B2B_LINK_GIORNI` | web | giorni di validità del link della scheda mandata ai commercianti (predefinito 45, ondata 4 sicurezza) | |
| `GOOGLE_SITE_VERIFICATION` | web | Search Console → «Tag HTML»: solo il codice dentro `content="..."` (sito Skovo; i saloni lo mettono da Studio) | il sito Skovo non è verificato in Search Console |
| `STUDIO_BROWSER_SPESA_GIORNO`, `STUDIO_BROWSER_PASSI`, `STUDIO_BROWSER_STRUMENTI`, `STUDIO_BROWSER_LOCALE`, `STUDIO_PORTALI_PILOTA` | web | tetti dell'assistente nel browser (10 $ al giorno, 80 passi dal 13/12); `STUDIO_BROWSER_LOCALE` solo per prove | |
| `STUDIO_WA_WEB_MAX_GIORNO`, `STUDIO_WA_WEB_PAUSA`, `STUDIO_SOPPRESSI_FILE` | web | WhatsApp in serie dal WhatsApp Web del salone (13/12): messaggi al giorno per salone (40), pausa casuale tra due invii in secondi ("25-75"), file dei numeri da non ricontattare (di base `data/sup.txt`). Valgono anche per il WhatsApp collegato col QR tramite Unipile (14/12): stesso numero, stesso conteggio | |
| `ESTENSIONE_STORE_ID` | web | ID dell'estensione sul Chrome Web Store (externally_connectable): si mette una volta, quando lo Store la pubblica; senza, vale l'ID fisso dell'estensione installata a mano | |
| `BROWSER_CLOUD_KEY`, `BROWSER_CLOUD_FORNITORE`, `BROWSER_CLOUD_REGIONE`, `BROWSER_CLOUD_URL` | web | browser di Jarvis nel cloud (ondata 4, browser-cloud): chiave di Browserbase (piano Developer 20 $/mese, 100 ore); regione predefinita `eu-central-1` (Francoforte); `BROWSER_CLOUD_URL` solo con `BROWSER_CLOUD_FORNITORE=cdp`. Facoltative: `BROWSER_CLOUD_MINUTI` (10), `BROWSER_CLOUD_COSTO_ORA` (0,12), `BROWSER_CLOUD_PROGETTO`, `BROWSER_CLOUD_LOCALE` (solo prove: Chromium nel server, non basta il piano starter; `PLAYWRIGHT_BROWSERS_PATH` dice dove cercarlo) | Jarvis usa solo il Chrome del salone (estensione) |
| `STUDIO_LIMITE_GIORNO`, `STUDIO_VOCE_GIORNO`, `STUDIO_LIBRETTO_GIORNO`, `STUDIO_GERMANIA_GIORNO` | web | tetti al giorno (400 domande, 600 voci, 80 libretti, 120 ricerche in Germania) | |
| `STUDIO_CHAT_FILE_MB`, `STUDIO_CHAT_SALONE_MB`, `STUDIO_CHAT_FILE_GIORNO`, `STUDIO_CHAT_FILE_GIORNI` | web | Chat di Jarvis (migrazione 094): un file al massimo 10 MB, 500 MB di file per salone, 300 file caricati al giorno, i file scadono dopo 30 giorni (le conversazioni restano) | |
| `STUDIO_CACHE` | web | `off` spegne la cache del prompt (non serve) | |
| `STUDIO_SOTTOFONDO`, `STUDIO_SOTTOFONDO_S`, `STUDIO_NOTIFICHE`, `STUDIO_NOTIFICHE_S` | web | interruttori: `0` spegne il giro degli avvisi / delle notifiche; ogni quanti secondi (300 / 30). `STUDIO_SOTTOFONDO=0` toglie anche il messaggio «in corso» con la rotellina dei lavori lunghi di Jarvis (browser, foto) | |
| `STUDIO_VIDEO_WORKER` | worker | `0` spegne il filo dei video nel worker (predefinito `1`) | |
| `STUDIO_VIDEO_MEMORIA_MIN_MB` | worker | memoria minima del container per fare video (predefinito 1400; `0` toglie il controllo) | |
| `STUDIO_VIDEO_DOVE`, `STUDIO_VIDEO_GIRO_S`, `STUDIO_VIDEO_PEZZO_KB`, `STUDIO_VIDEO_PRESET`, `STUDIO_VIDEO_SCALA`, `STUDIO_VIDEO_LATO`, `STUDIO_VIDEO_THREADS`, `STUDIO_VIDEO_GIORNI`, `STUDIO_VIDEO_GIORNO`, `STUDIO_VIDEO_TEMPO_S`, `STUDIO_VIDEO_CLIP_MB`, `STUDIO_VIDEO_SPAZIO_MB` | worker | regolazioni dei video (predefiniti giusti; `STUDIO_VIDEO_DOVE=web` solo in locale) | |
| `OPENAI_API_KEY`, `ELEVENLABS_API_KEY`, `ELEVENLABS_MODEL`, `ELEVENLABS_VOICE_ID`, `VOCE_PROVIDER`, `VOCE_ID`, `VOCE_ISTRUZIONI`, `VOCE_OPENAI`, `VOCE_OPENAI_MODEL`, `VOCE_STT_MODEL`, `CARTESIA_MODEL`, `CARTESIA_STT_MODEL` | web (ci sono già o predefiniti) | voce del sito, invariate | |
| `JARVIS2_MODEL`, `JARVIS2_VOCE`, `JARVIS2_ORECCHIO` | web (facoltative) | Jarvis 2 (/studio/jarvis): modello di Claude per tutto (senza: `claude-sonnet-5-6` per le frasi, `claude-opus-5-6` per i lavori in sottofondo); `JARVIS2_VOCE=unico` riaccende la voce tutto-in-uno di OpenAI per confrontare i tempi; `JARVIS2_ORECCHIO` = quanto in fretta considera finita la frase: `low` (aspetta fino a 8 s), `medium` (4 s, senza la variabile), `high` (2 s) | |
| `JARVIS2_PORTA` | web (facoltativa) | `si`: la faccia di Jarvis e «Chiedi a Jarvis» aprono la pagina da sola /studio/jarvis; senza (dal 29/12), Jarvis risponde dentro il gestionale e quella pagina porta a Oggi |
| `TRATTATIVA_AUTO` | web (facoltativa) | `1` accende la trattativa di Jarvis col venditore su WhatsApp, solo per chi ha il permesso della voce dal vivo; senza, non parte niente |
| `VOCE_LIVE_MODEL`, `VOCE_LIVE_SALONI`, `VOCE_LIVE_GIORNO`, `STUDIO_BOT_PROVA`, `STUDIO_BOT_VECCHIO` | web (facoltative, predefinite) | voce dal vivo di Jarvis (/studio/voce: modello, saloni oltre l'admin, sessioni al giorno); prova del bot e frasi vecchie | |
| `RUNWAYML_API_SECRET`, `SKOVO_MEDIA_TOKEN`, `RUNWAY_GIORNO` | web (facoltative: senza gettone il ponte è spento) | ponte verso Runway per i video di Skovo (/api/studio/runway/*): chiave nel gruppo «skovo chiavi», gettone nostro per chi chiama, generazioni al giorno (60) | |
| `PUBLIC_URL`, `SITO_URL` | web (c'è già) | `https://scovo.onrender.com`; il worker usa lo stesso valore predefinito: se un giorno cambia, metterla anche nel gruppo | |

### Collegamenti (pagina admin, ondata 4)

Tutte le variabili qui sopra si controllano anche da **`/gestione` → Collegamenti** (solo amministratori di Skovo):
per ogni servizio dice se le variabili ci sono (solo sì/no, mai il valore), su quale servizio Render vanno, i passi
e un tasto **Prova** (una chiamata innocua: nessun invio, nessuna generazione a pagamento). Il catalogo è in
`dealfinder/web/studio_collegamenti.py` (variabili: `ANTHROPIC_API_KEY`, `STUDIO_MODEL`, `STUDIO_VAPID_PUBLIC`,
`STUDIO_VAPID_PRIVATE`, `STUDIO_VAPID_SUB`, `GEMINI_API_KEY`, `FOTO_AI_FORNITORE`, `NANOBANANA_MODELLO`, `PUBLIC_URL`,
`META_APP_ID`, `META_APP_SECRET`, `META_GRAPH_VERSION`, `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `TIKTOK_APPROVATA`,
`ENABLEBANKING_APP_ID`, `ENABLEBANKING_PRIVATE_KEY`, `STUDIO_CONTI_RITORNO`, `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`,
`YOUTUBE_APPROVATA`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `POSTA_CHIAVE`, `BIRD_API_KEY`, `BIRD_WEBHOOK_SECRET`,
`BIRD_REGION`, `CARTESIA_API_KEY`, `CREATOMATE_API_KEY`, `CREATOMATE_TEMPLATE_ID`, `SUBMAGIC_API_KEY`, `SUBMAGIC_TEMPLATE`,
`HEYGEN_API_KEY`, `HEYGEN_AVATAR_ID`, `HEYGEN_VOICE_ID`, `VIDEO_GOOGLE_ATTIVO`, `VIDEO_GOOGLE_MODELLO`, `FOTO_AI_KEY`,
`GITHUB_TOKEN`, `STUDIO_RICHIESTE_REPO`, `STUDIO_RICHIESTE_AGENTE`, `GOOGLE_SITE_VERIFICATION`, `OPENAI_API_KEY`,
`ELEVENLABS_API_KEY`, `STUDIO_VOCE`, `FATTURA_API_KEY`, `FIRMA_API_KEY`, `OPENAPI_TOKEN`, `BROWSER_CLOUD_KEY`,
`BROWSER_CLOUD_FORNITORE`, `BROWSER_CLOUD_REGIONE`, `BROWSER_CLOUD_URL`). Le chiavi di Meta, TikTok,
YouTube e `POSTA_CHIAVE` vanno nel gruppo `dealfinder-secrets` anche lì (il worker pubblica e rinnova i token).
L'esito delle prove sta in memoria: dopo il deploy si ripreme «Prova». La lista delle cose da fare domani, in ordine
(approvazioni lunghe da avviare subito), è in `docs/studio_collegamenti_domani.md`. Il salone vede i suoi
collegamenti in Studio → Oggi → «Da completare».

### Worker e video

Il worker in `render-worker.yaml` è "starter" (512 MB). Un video 1080p ha misurato ~1 GB: da questa ondata, se il
container ha meno di `STUDIO_VIDEO_MEMORIA_MIN_MB` (1400 MB) il filo dei video **non lancia ffmpeg**: ogni video
chiesto finisce subito in "non riuscito" con la frase "il server dei video è troppo piccolo" (il titolare riceve
l'avviso) e il tempo reale non viene mai ucciso. Nel log del worker all'avvio: `STUDIO_VIDEO spento: memoria del
worker ... MB`. Per avere i video: piano **Standard (2 GB)** per il worker. I post social programmati si pubblicano
comunque (sono leggeri).

## 2. Prima del deploy (10 minuti)

1. Su GitHub, main contiene il commit da mettere online e il controllo è verde.
2. `./prima_del_deploy.sh` (o almeno i test di Studio e `tests/test_ondata4_pubblicazione.py`).
3. Render → sito → **Logs**: copiare la riga `CONFIG_IMPRONTA <hash>` di adesso (serve al passo 4).
4. Render → Postgres → **Backups**: controllare che ci sia il backup di stanotte (o farne uno, "Export").
5. Mettere le variabili (sezione 1) con **"Save only"**.

## 3. Deploy, nell'ordine

I commit di Studio hanno `[skip render]`: Render non parte da solo. Si fa a mano.

1. **Sito** (`srv-db4k2q6i0phs73d00g80`) → Manual Deploy → **Deploy latest commit**. All'avvio `init_db` applica le
   migrazioni: nel log `Migrazioni applicate: ['074_studio.sql', ..., '092_studio_b2b.sql', '093_ondata4_indici.sql', '094_studio_chat.sql']` (21 file). Se invece
   compare `MIGRAZIONI ancora da fare (tabella occupata)`, non è un errore: il sito parte e le riprova da solo in
   sottofondo; aspettare la riga `Migrazioni applicate`.
2. Aspettare che `/health` risponda `"ok": true` e che Render segni il deploy **Live**.
3. **Worker** (`srv-dbr53fl6e07s73ai0q20`) → Manual Deploy → Deploy latest commit (dopo il sito: le tabelle dei video
   devono già esserci).
4. Dare il permesso "Studio" a WRC Auto (sezione 1) se non c'è già.

## 4. Controlli dopo (entro 15 minuti)

Nei log del **sito**:

- `CONFIG_IMPRONTA` con lo **stesso hash** copiato al passo 2.3 (cambia solo il commit nel JSON).
- Nessun `Traceback` (Render → Logs → cerca `Traceback`), nessun `STUDIO modulo ... non caricato`.
- `CANARINO ok` (il canarino gira ogni ora nel sito; subito: Render → Shell → `python -m dealfinder.canarino`).
- `SITO_FUNNEL` e `ELENCO ... auto` con un numero di auto simile a prima.

Nei log del **worker**: `CONFIG_IMPRONTA` con lo stesso hash del sito, `TR NUOVI (worker)` come prima, nessun
`Traceback`.

Dal browser:

- `https://scovo.onrender.com/health` → `"ok": true`.
- `https://scovo.onrender.com/studio` → si apre la pagina di Studio (200).
- `https://scovo.onrender.com/`, `/gestionale`, `/salone/<slug di un cliente>`, `/robots.txt`: come ieri.

### Prova a mano in 10 minuti (dal telefono del titolare, account WRC)

1. Entra in `/studio`: si vede il "buongiorno" (agenda, officina, avvisi).
2. Scrivi "che lavori ho oggi?": risponde con l'elenco dell'officina.
3. Premi il microfono e di' "quante auto ho in vendita?": trascrive e risponde (con la voce se c'è `CARTESIA_API_KEY`).
4. "Apri un lavoro per la Panda del signor Rossi, tagliando": compare **"Confermi?"**; rispondi "no" e controlla che
   NON sia stato creato; poi rifallo e di' "sì": il lavoro c'è nella scheda Officina.
5. Apri la scheda Magazzino e Agenda: si caricano.
6. Se ci sono le chiavi VAPID: "Attiva le notifiche" → "ricordami tra 2 minuti di chiamare il fornitore" → arriva la
   notifica.
7. Con un altro account (commerciante senza Studio): home, elenco auto, gestionale e mini-sito come sempre; `/studio`
   non dà accesso ai dati.

Se tutto va: fatto. Annotare nel registro: ora, commit, hash `CONFIG_IMPRONTA`, esito del canarino.

## 5. Se va male: come si torna indietro

In ordine di velocità (dettagli in `REGOLE_DEPLOY.md`, sezione 5):

1. **Render → servizio → Events → deploy precedente → Rollback**, prima il **sito**, poi il **worker**. Un minuto,
   non tocca GitHub. Il codice di prima funziona con il database nuovo: le migrazioni sono **solo aggiunte** (tabelle
   `studio_*` nuove, colonne nuove vuote o con un valore fisso). **Non cancellare niente nel database**: le tabelle di
   Studio restano e si riusano al prossimo tentativo. Il trigger della 075 su `gestionale_auto` svuota solo
   `venduta_a` (colonna che il codice di prima non legge): può restare.
2. Se serve tenere il codice nuovo ma spegnere Studio senza deploy: togliere il permesso "Studio" a WRC dal pannello,
   e/o `STUDIO_SOTTOFONDO=0`, `STUDIO_NOTIFICHE=0` sul sito, `STUDIO_VIDEO_WORKER=0` sul worker (Save, rebuild and
   deploy).
3. `git revert` del commit di unione su main (mai `push --force`), poi deploy.

Rimettere online dopo un rollback: si rifà dal passo 3 (le migrazioni sono già fatte: `nessuna (già aggiornato)`).

## Note

- **Cervello di Jarvis (riordino 21/12).** Le variabili lette dal cervello sono in un elenco solo, `MANOPOLE` in
  `dealfinder/web/studio_cervello.py` (dove si legge, valore se manca, a cosa serve): nessuna tolta, nessuna nuova. Il
  codice è diviso in `studio_cervello_percorso.py` (modello e strumenti), `_prompt.py`, `_strumenti.py`, `_conferme.py`,
  `_memoria.py`, `_giornata.py`; nel log `STUDIO_TEMPI` c'è anche `motivo=` (perché la frase ha preso quella strada).

- Lo spazio dei video sta nel database (`studio_video_pezzi`, al massimo `STUDIO_VIDEO_SPAZIO_MB` per salone, si
  cancellano dopo 30 giorni): guardare la dimensione del database nelle prime settimane.
- IndexNow (avviso a Bing delle pagine cambiate) parte solo per i saloni che hanno acceso il sito nuovo da Studio:
  i mini-siti di prima non mandano niente.
- Le prove di questo documento sono in `tests/test_ondata4_pubblicazione.py`.


## Semplice 13/12: archivio cifrato, limite di 300 variabili, estensione sullo Store

- Il servizio web «scovo» ha raggiunto il **limite di 300 variabili** di Render: le variabili nuove vanno
  nell'archivio cifrato di /gestione → Collegamenti (tabella `studio_segreti`, migrazione `094_semplice_segreti.sql`)
  o nel gruppo «dealfinder-secrets». Il sito e il worker leggono l'archivio all'avvio e ogni 5 minuti, **solo per i
  nomi che Render non ha** (la variabile di Render vince sempre).
- Variabili nuove: `SEGRETI_CHIAVE_MADRE` (facoltativa: chiave madre dedicata dell'archivio; se manca si usa una
  sottochiave HKDF di `SECRET_KEY`), `SEGRETI_CHIAVE_MADRE_VECCHIA` (solo durante la rotazione), `ESTENSIONE_STORE_URL`
  (link della scheda sul Chrome Web Store: la pagina /estensione mostra solo «Aggiungi a Chrome»).
- Avvisi dei collegamenti (chiave che smette di funzionare, consenso della banca in scadenza, social da ricollegare):
  una email al giorno, solo se c'è qualcosa di nuovo, a `ADMIN_EMAIL` (c'è già sul servizio web).
- Pagine pubbliche nuove: `/estensione`, `/privacy-estensione`. Guida allo Store: docs/estensione_chrome_store.md.
