# Jarvis 2: una testa sola

## Perché (26/12, prova vera del titolare su iPhone, «parla troppo, non ascolta bene, il problema è nella struttura»)
Registri online 21-26/12: 16 turni a voce, mediana 11,6 s, massimo 16,8 s. Cause, tutte di struttura:
1. DUE teste: la voce (OpenAI Realtime) sente, riassume la richiesta e la gira a un secondo cervello (/api/studio/chiedi,
   2-3 giri del modello), poi la ridice con parole sue. Si perde un pezzo a ogni passaggio, parla prima («un attimo che controllo»),
   dopo, e ripete.
2. La strada veloce non è mai usata a voce (motivo=veloce_spento / voce_dal_vivo).
3. A ogni giro parte una richiesta che il modello rifiuta («thinking.type.disabled is not supported») e si rifà.
4. Pagina a strati: design vecchio + argento + nuovo + comodo, tenuti insieme da MutationObserver e timer. Sull'iPhone, con la
   voce aperta, la home resta vuota: spariscono sfera e testo.

## Come diventa
Il titolare parla -> UN modello solo sente, decide, chiama lo strumento giusto, dice una frase. Niente passaparola.
- Azioni di ogni giorno: strumenti diretti, il server risponde in meno di 1 s.
- Lavori lunghi (ricerche, PDF, foto, incarichi): strumento `lavoro`, parte in sottofondo col cervello di oggi, risponde subito
  «ci lavoro»; a fine lavoro arriva la scheda e una frase.
- Ogni strumento restituisce {"dillo": frase pronta max 14 parole, "carta": dati da mostrare, "dati": numeri essenziali}. La voce dice
  `dillo` e basta; il resto si vede.
- Pagina nuova, un file JS + un CSS, macchina a stati (riposo, ascolta, pensa, parla, errore). Nessun MutationObserver, niente eredità.
- Conferme e verità le decide il SERVER con le regole di oggi, mai la voce.

## Contratto fra server e pagina (non cambiarlo da soli)
Server: `dealfinder/web/jarvis2.py` (+ `jarvis2_strumenti.py`), rotte registrate come gli altri moduli Studio. Pagina: `static/scovo/jarvis2.html|js|css`.
- `GET /studio/jarvis` -> pagina (stesso accesso di /studio; permesso() come voce-live: titolare/amministratore).
- `POST /api/studio/j2/sessione` {} -> {ok, segreto, modello, scade, saluto} chiave usa-e-getta Realtime con istruzioni, strumenti, turni già dentro.
  Senza OPENAI_API_KEY: {ok:false, motivo, scritto:true} e la pagina funziona scrivendo.
- `POST /api/studio/j2/azione` {nome, argomenti, giro} -> {ok, dillo, carta, dati, conferma?, lavoro?} · mai oltre 1 s per gli strumenti diretti; `giro` =
  id unico, la stessa azione due volte col medesimo id non si ripete.
  carta = {tipo:"lista|auto|agenda|cliente|messaggio|numeri|documento|conferma|errore", titolo, righe:[{testo, sotto, valore, foto, link}], tasti:[{testo, nome, argomenti}]}
  conferma = {id, cosa}  -> la pagina mostra Sì/No; a voce il modello chiama `conferma` {id, si}; il server accetta solo se l'ultima frase
  trascritta (campo `detto` mandato dalla pagina) è un sì chiaro, con le funzioni di studio_cervello_conferme.
  lavoro = {id} -> la pagina chiede `GET /api/studio/j2/lavori?dopo=<id>` ogni 3 s SOLO finché c'è un lavoro aperto -> {lavori:[{id, stato, dillo, carta}]}.
- `POST /api/studio/j2/scrivi` {testo, giro} -> stesso formato di azione: per chi scrive invece di parlare (un modello solo, stessi strumenti, max 2 giri).
- `POST /api/studio/j2/tempo` {fine_frase_ms, primo_suono_ms, strumento, interrotto} -> registro `JARVIS2_TEMPI` (senza testo né dati personali).

## Aggiunta 26/12 11:45 (seconda lamentela: «risponde male, fa le cose in ritardo, gli ho chiesto di tenermi traccia delle auto per 7 giorni, cosa ha fatto?»)
Nei registri: incarico_nuovo eseguito alle 11:37:58, poi alla domanda dopo la voce ha parlato 26 secondi SENZA chiamare nessuno strumento.
- `incarichi` diventa uno strumento diretto: crea / elenca / com'è andata / pausa / togli. Quando nasce, `dillo` ripete in una riga COSA ha capito
  (che auto, quanti giorni, a che ora racconta, se scrive lui ai venditori) e la carta mostra gli stessi punti con «Cambia» e «Togli».
- «Cosa hai fatto?», «hai trovato qualcosa?» -> sempre lo strumento, mai a memoria: la voce non risponde MAI di dati, fatti o lavori senza aver chiamato uno
  strumento in quel turno. Il server segna nel registro i turni con risposta oltre 8 s senza strumento.
- Diario: `cosa_hai_fatto` legge le azioni vere del giorno con l'ora.

## Prova dal vivo 26/12 11:50-12:10 (circa 90 domande scritte + uso a mano su Chrome). Da qui i casi di prova OBBLIGATORI del nuovo Jarvis
Il cervello scritto capisce bene (richieste multiple, correzioni, errori di battitura). Si rompe la PAGINA e il passaggio fra le parti:
1. «Mostrami le Audi» -> salta in Occasioni: in cima c'è il riquadro degli incarichi (8 BMW incidentate), le Audi stanno due schermate sotto e nessuna risposta si vede.
   In più filtra Audi 2020 (filtro preso dall'incarico, mai chiesto). NUOVO: le auto si vedono nella scheda di Jarvis, prima cosa, con i soli filtri detti; «Apri in Occasioni» è un tasto.
2. Una risposta in chat con schermo cambia pagina da sola: la chat sparisce mentre si scrive, il messaggio dopo finisce in un altro pannello. NUOVO: mai cambiare pagina senza un tocco o «apri…».
3. Pannello di Jarvis aperto + freccia indietro -> la home torna col pannello ancora sopra, due sfere, risposta vecchia. NUOVO: indietro chiude una cosa sola, la più in alto.
4. «Un attimo…» coperto dal campo di testo; testo della risposta tagliato in un riquadro mezzo vuoto; foglio con le azioni illeggibile (carattere minuscolo).
5. Il clic su Stock blocca la pagina più di 10 secondi; altrove scatti da 1 a 3,5 secondi. Una scheda si è piantata del tutto. Ci sono circa 50 MutationObserver a catena.
6. `/studio#chat` non apre la chat (resta la sezione di prima). Lettere scritte fuori dal campo aprono «Nuovo appuntamento» (scorciatoie a una lettera).
VERITÀ (server):
7. «Fatto tutto» con 3 cose chieste e 2 fatte (scheda 3 mai annullata; nel foglio c'erano solo 2 voci). NUOVO: `dillo` si costruisce dagli esiti veri, voce per voce.
8. Ha detto che l'incarico Audi «scrive da solo ai venditori, massimo 10 al giorno»: falso, permessi vuoti (legge max_giorno come permesso). Il dato va tolto se il permesso non c'è.
9. 8 BMW «buone»: tutte già sparite. Prima di dire «ne ho trovate» si ricontrolla che l'annuncio sia vivo; un incarico finito non deve avere «Contattale tutte».
10. Sposta promemoria: il vecchio resta e ne nascono due. Cliente e spesa non si possono eliminare. Preventivo: sconto, garanzia e nome rifanno il file da capo (2-3 giri, 10-17 s).
11. «Quella di prima» (senza contesto) ha preparato l'annullamento di una scheda di un'ALTRA conversazione. Un'azione che cancella non parte mai da una frase vaga.
12. Auto senza foto finisce subito sul mini-sito pubblico.
TEMPI scritti: 4-26 s, mediana circa 7,5 s; 40-90 parole dove ne bastano 10.

## Livello da raggiungere (video mandato dal titolare 26/12 12:19)
Quattro comandi soli, ognuno: una richiesta -> una cosa fatta -> una frase -> una scheda grande. «Can you open Brave?» «Brave's open.» · «call my phone in one hour» ->
«I'll ring you today at 4:38 PM. Book it?» «Yes» «Booked.» Mai elenchi, mai consigli non chiesti, mai «vuoi che…» in coda.
Misura: conferma di un'azione 2-6 parole; risposta a una domanda max 14 parole; numeri grandi nella scheda; domanda in coda SOLO se senza non si può agire.
I 10 comandi che devono essere PERFETTI prima di tutto il resto (100 volte su 100, sotto 2 s, provati 20 volte ciascuno con frasi diverse):
1 cosa ho oggi · 2 mostrami <auto> da comprare · 3 fissa/sposta/togli appuntamento · 4 ricordami · 5 cambia prezzo · 6 com'è messa <auto in stock> ·
7 cosa mi hanno scritto / rispondi a <cliente> · 8 tienimi d'occhio <auto> per N giorni · 9 fammi un preventivo · 10 cosa hai fatto oggi.
Il resto passa da `lavoro` e non si pubblicizza finché non regge.

## CAMBIO DI ROTTA 26/12 12:40 (titolare): «voglio Claude al comando, con tutti gli strumenti, collegato a tutto il gestionale, senza tutto quel codice attorno»
La testa unica è **Claude**, non il modello vocale. I 10 comandi sono la prova di qualità, non il limite: deve fare TUTTO.
1. Un solo ciclo: messaggio -> Claude -> strumenti -> risultato -> Claude -> frase + scheda. Niente instradatori, espressioni regolari che indovinano l'intento,
   liste di frasi, secondi modelli che riscrivono, riassunti intermedi. Oggi attorno al modello ci sono circa 9.000 righe: il nuovo ciclo deve stare sotto 600.
2. Strumenti: i pochi di ogni giorno sempre caricati; gli altri (228 già scritti nei moduli) TUTTI raggiungibili con la ricerca strumenti dell'API (tool search,
   defer_loading) senza pagarli a ogni frase. In più quelli generali: `leggi_dati` (qualsiasi dato del salone, sola lettura, viste filtrate per dealer_id dal
   server, mai SQL libero sulle tabelle vere), `cerca_web` e lettura pagine, documenti/calcoli con l'esecuzione di codice dell'API, `memoria`, `programma` (lavori a
   orario e di più giorni), `mostra` (la scheda). Claude li combina da solo.
3. Istruzioni: una pagina (chi è, come parla, cosa non può fare). Le regole vere stanno nel SERVER dentro gli strumenti: soldi, invii a clienti, eliminazioni, orari 9-20,
   isolamento del salone, numeri dei privati, antifrode. Lo strumento rifiuta e spiega; Claude si regola.
4. Verifica: ogni strumento che scrive restituisce lo stato riletto dal database; la frase finale nasce da lì.
5. Cache: istruzioni + definizioni stabili come prefisso (1 h), dati del momento in fondo. Modello predefinito Sonnet 5.6, Opus 5.6 per i lavori difficili o a scelta
   (JARVIS2_MODEL), pensiero al minimo sulle frasi semplici. Listino vero dicembre 2026: Opus 5.5/5.6 4/20 $ per milione, cache riletta 0,20; Sonnet 5.6 2/10, cache 0,10.
   In ai/client.py i prezzi sono vecchi (5/25) e la cache riletta è contata 0,1 invece di 0,05: correggere.
6. Lavori lunghi (ore, web, file): stesso ciclo in sottofondo; predisporre Claude Managed Agents come opzione, spenta.
7. Voce: orecchie e bocca SENZA testa. Trascrizione dal vivo -> Claude (in streaming) -> voce che parte dalla prima frase pronta. La scheda compare appena lo strumento
   risponde. Il modello vocale tutto-in-uno resta come alternativa spenta (JARVIS2_VOCE=unico) per confrontare i tempi.
Obiettivi misurati: prima parola a voce sotto 3 s, azione semplice sotto 1 centesimo-2 centesimi.

## Contratto nuovo server-pagina (26/12 12:50, vale questo; il primo contratto resta solo per ciò che qui non è ridetto)
La pagina non pensa e non decide: manda la frase, mostra quello che arriva, legge le frasi ad alta voce.
- `POST /api/studio/j2/scrivi` {testo, giro} -> il CUORE, uguale per chi scrive e per la voce (frase trascritta). Risponde `text/event-stream`; ogni evento è
  `event: <tipo>` + `data: <JSON su una riga>` + riga vuota. Tipi, in quest'ordine possibile:
  - `strumento` {nome, testo} · Claude ha chiamato uno strumento; `testo` è cosa mostrare mentre lavora («Guardo l'agenda»). Mai da dire a voce.
  - `carta` {carta, conferma?, lavoro?} · lo strumento ha risposto: la scheda si mostra SUBITO, prima della frase. L'ultima arrivata è quella in primo piano.
    `foto` è sempre un indirizzo nostro (`/api/foto/…` o `/salone-foto/…`, firmati) oppure null: le foto di altri siti non escono.
  - `testo` {frase, n} · una frase intera, pronta da leggere (n = 0, 1, 2...). Si scrive e si manda a `/voce` appena arriva, senza aspettare le altre.
  - `fine` {ok, dillo, carta, dati, conferma?, lavoro?, domanda?, ripetuta?} · sempre l'ultimo, anche in errore. `dillo` = tutte le frasi insieme: se i `testo` sono
    già stati letti NON si rilegge. Se la connessione cade prima di `fine`: stesso `giro` di nuovo, la cosa non si ripete e arriva solo `fine`.
  Righe che cominciano con `:` = tenere viva la connessione, si ignorano. Con intestazione `Accept: application/json` risponde solo l'oggetto di `fine`.
  Se una frase nuova arriva mentre Claude lavora: si chiude la lettura (abort) e si manda la nuova; quello che era partito finisce lo stesso sul server.
- `POST /api/studio/j2/azione` {nome, argomenti, giro, tocco:true} -> SOLO i tasti delle schede (compresi Sì e No di `conferma`): nessun modello, meno di 1 s, risposta JSON.
  A voce il sì e il no sono frasi come le altre: passano da `scrivi`, il server riconosce il sì chiaro e fa.
- `POST /api/studio/j2/sessione` {vivavoce} -> {ok, tipo, segreto, modello, scade, saluto}.
  `tipo:"trascrizione"` (predefinito): chiave usa-e-getta OpenAI Realtime che SOLO trascrive (WebRTC, nessuna risposta, nessuno strumento). Arrivano
  `input_audio_buffer.speech_started` / `speech_stopped` e `conversation.item.input_audio_transcription.delta` / `.completed` (`transcript` = la frase da mandare a `scrivi`).
  `tipo:"unico"` solo con JARVIS2_VOCE=unico sul server: la voce tutto-in-uno di prima, con strumenti e `azione` {.., detto}.
  Senza chiave: {ok:false, motivo, scritto:true}.
  Fine della frase: `semantic_vad` con `JARVIS2_ORECCHIO` (low, medium, high; senza: medium).
  `tipo:"viva"` (predefinito dal 27/12): vedi «La voce dal vivo e i documenti» in fondo.
- `POST /api/studio/j2/voce` {testo} -> `audio/mpeg` in streaming, con la voce e il tono scelti nelle impostazioni. Una frase per richiesta (max 400 caratteri).
  I pezzi partono appena arrivano da OpenAI. Con la voce di riserva il tipo è `audio/wav` (un pezzo solo): guardare `Content-Type`.
  Errore = JSON con stato 4xx/5xx: la frase resta scritta e basta.
- `GET /api/studio/j2/lavori?dopo=<id>` e `POST /api/studio/j2/tempo` come prima (`lavori` comprende anche il lavoro con quell'id; `tempo` accetta `parla_ms`).

## Trattativa col venditore (26/12, `studio_trattativa.py`, migrazione 116) · SPENTA: `TRATTATIVA_AUTO=1` + permesso della voce dal vivo
Strumento `trattativa`: avvia, stato, istruzioni, ferma, riprendi, chiudi, approva, documenti, agenzia, libera. L'auto scelta + il prezzo massimo -> si legge il numero SOLO dalla
pagina di quell'annuncio -> primo messaggio davanti al titolare -> un sì = il mandato. Le risposte sul WhatsApp del salone arrivano da `studio_whatsapp_unipile.messaggio_nuovo`
e vanno alla trattativa, mai all'assistente clienti. Sonnet 5.6 scrive, il CODICE decide se parte:
- il modello non conosce il massimo, solo `tetto_ora` (90, 94, 97, 100% a ogni offerta); `controlla` blocca cifre oltre in ogni scrittura, somme, spese e IVA in più, sconti relativi («500 euro in meno», «5 %»),
  numeri a parole, impegni, «ok/va bene/gut» quando lui ha appena parlato di prezzo, visite senza indicazioni del titolare, soldi, contatti, guadagno; un'offerta senza riserva la riceve dal codice (`con_riserva`);
- `allarme` ferma prima del modello: soldi, IBAN, documenti, truffe (estero, spedizioniere, Treuhand), link, altro numero o altra app, altra auto; «stop» chiude (un no alla permuta non è uno stop);
- accordo = si ferma e aspetta il sì, al venditore nessun prezzo confermato; il sì vale per la cifra che il titolare ha visto; «netto» o costi in più non sono un accordo;
- 9-20 (ricontrollato a ogni passo), pausa, tetto del giorno (contano anche le risposte), un sollecito solo in tutta la trattativa, 25 messaggi e 0,60 $ per trattativa; messaggi a raffica = una risposta sola;
- tutto lo stato è nel database: dopo un riavvio riprende il giro delle automazioni; un messaggio che stava partendo resta «incerto» e non si rimanda; `lavora_da` è il gettone di un processo solo;
- il primo messaggio («KI-Assistent» / «assistente AI») parte sempre per primo; se glielo chiedono la risposta deve dire di sì, altrimenti non si ripete;
- le foto le guarda Claude (`_guarda_foto`, massimo 4 per risposta, rimpicciolite, mai salvate, `GET /v2/{acc}/chats/{chat}/messages/{id}/attachments/{id}`); vocali, video e file li apre il titolare su WhatsApp, e lo si avvisa.
Se il titolare scrive a mano al venditore, dal telefono o dall'Inbox, la trattativa va in pausa. «Contatta», serie e incarichi non scrivono a chi è in trattativa.
Chiusa la trattativa la chat resta del titolare; con `libera` («Torna una chat normale») la riprende l'assistente dei clienti. All'agenzia parte solo il primo messaggio, col suo sì; i documenti li manda sempre lui.
- il modello non conosce il massimo, solo `tetto_ora` (90, 94, 97, 100% a ogni offerta); `controlla` blocca cifre oltre, somme, IVA in più, numeri a parole, impegni, soldi, contatti;
- soldi, IBAN, documenti, truffe e «stop» si riconoscono all'arrivo, prima del modello; accordo = si ferma e aspetta il sì, al venditore nessun prezzo confermato;
- 9-20, pausa, tetto del giorno (contano anche le risposte), un sollecito solo in tutta la trattativa, 25 messaggi e 0,60 $ per trattativa;
- tutto lo stato è nel database: dopo un riavvio riprende il giro delle automazioni; un messaggio che stava partendo resta «incerto» e non si rimanda.
Se il titolare scrive a mano al venditore, la trattativa va in pausa. All'agenzia parte solo il primo messaggio, col suo sì; i documenti li manda sempre lui.

## Revisione del 26/12 sera (prove: `tests/test_jarvis2_revisione.py`, `tests/test_jarvis2_pagina_revisione.py`)
Aggiunte al contratto server-pagina:
- `scrivi` accetta anche `file` (id già caricati con `POST /api/studio/chat/file`, al massimo 5) e `unisci` (il giro della frase prima, se questa la contiene: ha fatto
  una pausa ed è ripartito). Con `unisci` il server ferma quella prima e dice a Claude cosa era già stato fatto. Senza, la frase nuova aspetta quella prima al massimo 3 s.
- Dopo 14 s (web, Germania, conti lunghi) `scrivi` chiude con «Ci lavoro, ti dico appena ho finito.» e `lavoro`: si parla d'altro e l'esito arriva da `lavori`.
  Se entro 8 s dalla fine nessuno lo chiede (telefono in tasca, pagina chiusa) parte una notifica che apre `/studio/jarvis`. Gli id aperti restano in `localStorage` (`j2.lavori`).
- `POST /api/studio/j2/ferma` {giro} -> stop vero: da lì non parte più nessuno strumento; `dillo` racconta cosa era già fatto. Con `segui:true` non ferma: la pagina è passata
  ad altro e chiede l'esito a `lavori`, che ora dice anche `fatto` (ha cambiato qualcosa); una lettura abbandonata non si mostra.
- Un giro senza segni di vita da 90 s (server riavviato) è «interrotto» subito, non dopo 25 minuti.
- `voce` accetta `pezzi:true` -> `audio/pcm` (16 bit, 24 kHz, un canale) che la pagina suona man mano. 402 {credito:true} = credito OpenAI finito: la pagina risponde per scritto.
- La stessa frase rimandata dopo un guasto di rete porta lo stesso `giro` (10 minuti): non si fa due volte.
Verità (`jarvis2_ciclo.Verita`): ogni esito che ha cambiato qualcosa porta `fatto`. «Fatto», «Segnato», «Mandato» passano solo se c'è; se no vale la frase dello strumento.
Senza nessuno strumento la frase non esce: si richiama Claude una volta sola a usarne uno. Se il modello cade a metà si dice cosa era già stato fatto.
Orecchio: `JARVIS2_ORECCHIO` senza valore è `high` (al massimo 2 s di attesa invece di 4): chi fa una pausa non viene tagliato, perché i due pezzi si ricuciono.

## Simulatore per i video (27/12, `/studio/jarvis/simulatore`, prove: `tests/test_jarvis2_simulatore.py`)
La schermata è quella vera (`jarvis2.html|css|js` + sfera): `jarvis2_simulatore.compone()` ci aggiunge i file `jarvis2_sim_*`. In `jarvis2.js` gli agganci dipendono da `SIM`
(= `window.J2SIM`, null nel Jarvis vero): niente richieste, niente cronologia, foto caricate a mano, un pezzo in più nella scheda (`carta.sim.corpo`).
- `_avvio` accende SIM e crea la scena a misura fissa; `_schede` i tipi di scheda; `_ascolto` il confronto delle frasi (nessun modello); `_memoria` copioni, foto, audio e voci in
  IndexedDB, esporta/importa; `_motore` la battuta (frase, passaggi, pausa, voce, schede), i tre modi, la ripresa; `_regia` il pannello; `_esempio` il copione inventato.
- Dice solo quello che c'è nel copione. Dal server usa due rotte: `GET /api/studio/j2/simulatore` (permesso, come Jarvis) e `POST /api/studio/j2/voce`, questa solo da
  «Prepara le voci». Le voci restano nel browser: cambiata la voce nelle impostazioni, si preme «Rifalle tutte».
- `_inizio` è la partenza: si apre `/studio/jarvis/simulatore/oggi` in un riquadro, cioè la pagina vera di Oggi con risposte finte (`_dati`, `_oggi`), e si usa; premuta la faccia Jarvis ascolta, alla frase la faccia va al posto di quella di Jarvis. Esc torna al gestionale. La regia (copioni) sta in `?regia=1`. Con `ordine: true` basta che lui parli e smetta, anche se il browser non riconosce le parole.
- Una scheda può comparire «Quando dice la parola…» (`quando: "parola"`, `parola`), con le righe una per volta (`passo`, secondi). `ordine: true` nel copione: si ascolta solo la battuta dopo. I copioni del titolare: `_cosafai` «Cosa sai fare», quello che si apre la prima volta, e `_marco` «Il preventivo di Marco». `?copione=marco` o `?copione=cosafai` apre quello, solo per quella volta; in `?regia=1` ci sono i due tasti. La voce è un file nostro (`Simu.AUDIO`), con `tempi` = inizio di ogni parola.
- Chi cambia `jarvis2.html|css|js` cambia anche il simulatore. File autonomo: `python scripts/simulatore_jarvis.py "Simulatore Jarvis.html" [copione esportato.json]`.

## La voce dal vivo e i documenti (27/12, prove: `tests/test_jarvis2_bocca.py`, `tests/test_jarvis2_documenti.py`)
Titolare: «non è la voce di una settimana fa, è più lento, più pigro, sembra un robot».
- Causa: dal 26/12 le frasi di Claude le leggeva `gpt-4o-mini-tts`, una per volta e senza la velocità scelta. Prima parlava `gpt-realtime`. In più `gpt-4o-mini-tts` si spegne il 6/1/2027.
- Adesso la testa resta Claude, la bocca torna il modello vocale: `sessione` dà `tipo:"viva"` + `stile`, una sessione Realtime sola che trascrive lui e dice le frasi. `create_response:false`, nessuno strumento:
  non risponde mai da sola. La pagina manda `response.create` {conversation:"none", input:[], instructions: stile + testo}: non rilegge la conversazione, si paga solo quello che dice.
- Modello: `gpt-realtime` fino al 18/1/2027 (si spegne il 20), poi `gpt-realtime-2.1`, stesse voci. `VOCE_LIVE_MODEL` lo cambia. `JARVIS2_VOCE=frasi` torna alla voce del 26/12, `unico` alla voce tutto-in-uno.
- La prima frase parte appena arriva; quelle che arrivano mentre parla si dicono insieme (400 lettere al massimo).
- Se per 2,5 s non parte o dà errore, la stessa frase la legge `/voce`; al secondo guasto resta `/voce`. La voce del computer (speechSynthesis) in questa pagina non c'è: ultima spiaggia, il testo scritto.
- Tetti: 80 sessioni e 1500 frasi al giorno per salone. `scrivi` {voce:true} conta le frasi; oltre, `testo` arriva con `zitta:true` e la sessione dopo è di sole orecchie.
- Registri: `JARVIS2_TEMPI ... bocca=viva|ripiego|frasi`, `DIVERSA` = ha detto cifre o una lunghezza diverse dal testo.
- Documenti: `/api/studio/chat/file/N` e simili vogliono l'accesso nell'intestazione, che un link toccato non porta mai. Le schede escono con `/documento/<gettone>/<nome>` (`jarvis2_documenti`):
  HMAC, 25-30 minuti, un solo indirizzo, salone e apparecchio; all'apertura si rifanno sessione, permessi e proprietà. `POST /api/studio/j2/documento` {link} lo rinnova: la pagina lo fa ogni 10 minuti e quando torna
  visibile. Un documento nuovo da far aprire si aggiunge a `APRE`. Errori 401/402/403 aperti dal browser: una paginetta con il tasto, mai JSON.
