# Analisi delle fondamenta di Skovo Studio / Jarvis (21/12/2026)

Ramo `analisi-codice`. Tutti i numeri di questo documento sono **misurati** sul codice di questo ramo (comandi in fondo,
sezione 7), non stimati. Dove una cosa non è stata verificata fino in fondo, è scritto.

---

## 0. In parole semplici (per il titolare)

**Perché ogni correzione crea un bug nuovo.** Non è un problema di una singola riga sbagliata. Sono cinque cose di
fondo, che si sommano:

1. **L'allarme è rotto e nessuno lo guarda più.** A ogni modifica dovrebbe partire un controllo automatico che dice
   "verde = puoi mettere online" o "rosso = hai rotto qualcosa". Quel controllo è **rosso fisso dal 29 novembre**
   (205 volte rosso sulle ultime 300). È rosso per un motivo tecnico suo (non sa leggere metà delle prove), quindi
   tutti hanno imparato a ignorarlo. Risultato: quando una modifica rompe davvero qualcosa, non se ne accorge nessuno
   finché non lo vedi tu sul telefono.
2. **Le prove provano un Jarvis diverso da quello che usi tu.** Le prove girano con impostazioni "di una volta"
   (modello veloce spento, conferme su tutto, bot vecchio). In produzione le impostazioni sono altre. Per questo il
   bug "le richieste a voce partivano col modello veloce e rispondeva «non riesco»" non è stato visto da nessuna prova.
3. **La schermata di Jarvis sul telefono è disegnata da 4 programmi e 3 fogli di stile che si pestano i piedi.**
   Ognuno accende e spegne pezzi della stessa schermata senza sapere cosa fanno gli altri. Sistemi una cosa in uno,
   un altro la rimette com'era. È il motivo dello schermo sfocato/bloccato, del tasto indietro che manca, delle schede
   accese e spente tre volte nella stessa sera.
4. **Ci sono due "voci" e due "cervelli".** La voce di prima (registra → trascrive → risponde) e la voce dal vivo
   sono due strade separate, con istruzioni scritte due volte. Quello che insegni a una non lo sa l'altra
   («non riesco a mandarti il preventivo in chat», «non ricordo di che preventivo parlavi»).
5. **Troppe mani sugli stessi file, tutti direttamente sul ramo principale.** 292 modifiche in 14 giorni; il file
   principale della pagina (`studio.js`) è stato cambiato 85 volte in 14 giorni, il cervello 69 volte. Con l'allarme
   rotto (punto 1) è inevitabile rompersi a vicenda.

**Cosa propongo.** Non riscrivere: mettere ordine a tappe da 1–2 giorni, ognuna utilizzabile da sola (sezione 5).
La prima tappa è rimettere in funzione l'allarme: senza quello ogni altro lavoro si rompe di nuovo.
**Cosa NON va toccato:** il motore che trova gli affari, le regole di prezzo e margine, i filtri anti-truffa, i
pagamenti (sezione 6). Funzionano e hanno già le loro protezioni.

**Cosa è già stato fatto in questo ramo** (sezione 8): tolti 5 pezzi di codice morto, riparate 8 prove superate,
recuperata una prova che nessuno lanciava, scritto l'elenco delle 50 prove rosse note (`tests/rosso_noto_studio.txt`),
aggiunto `scripts/controllo_prima_del_deploy.sh` (controllo veloce che stampa OK o NO: oggi dice OK).

---

## 1. Mappa dell'area Studio / Jarvis

### 1.1 Dimensioni (misurate)

| Cosa | Numero |
|---|---|
| Moduli Python in `dealfinder/web/` | 96 file, 81.052 righe |
| di cui `studio_*.py` | 57 file, 53.510 righe |
| `app.py` | 8.127 righe, 83 rotte, 101 thread avviati, 297 letture di variabili d'ambiente |
| `studio_cervello.py` | 3.208 righe, 110 funzioni |
| `studio_chat.py` | 3.245 righe, 129 funzioni |
| JavaScript di Studio (`static/scovo/studio*.js`) | 27 file; `studio.js` 2.514 righe |
| Fogli di stile caricati da `/studio` | 4 (`studio_base.css`, `studio.css`, `studio_argento.css`, `studio_scene.css`) + `studio_voce_live.css` |
| Prove (`tests/`) | 283 file, 103.308 righe |
| Commit negli ultimi 14 giorni | 292 (`studio.js` 85, `studio_cervello.py` 69, `studio.css` 50) |

### 1.2 Chi fa cosa (lato server)

| Responsabilità | Modulo proprietario | Note |
|---|---|---|
| **Cervello** (prompt, strumenti, giro col modello, conferme, memoria della conversazione, scelta del modello, giornata) | `studio_cervello.py` | Fa 8 mestieri in un file: prompt (`SYSTEM_FISSO` :43, `MANUALE` :57), elenco strumenti (`STRUMENTI` :87, `tools()` :403), esecuzione (`esegui` :503), piano con un solo sì (:842), memoria (:1234, :1303), scelta veloce/forte (:1876–2060), comandi diretti (:1945), domanda (`_chiedi` :2197, **387 righe**), briefing (:2633), giornata (`giornata` :2771, **390 righe**) |
| Carattere, «pensa a fondo» | `studio_carattere.py` (173 righe) | Qui vive anche l'interruttore `DA_VOCE_LIVE` (:19) usato dal cervello |
| Rotte `/api/studio/*` | `studio_api.py` (46 rotte) | Mette i ContextVar a ogni richiesta (:301–323) |
| **Chat** (file, Word/Excel/PDF, seguiti) | `studio_chat.py` | Ha un suo stato (`ATTUALE` :101, `PANNELLO` :2138) e chiama il cervello |
| **Voce di prima** (trascrizione e sintesi) | `voce.py` + rotte `/api/studio/voce`, `/api/studio/trascrivi` (`studio_api.py:651-652`) | |
| **Voce dal vivo** (OpenAI Realtime) | `studio_voce_live.py` | Ha le **sue** istruzioni (`ISTRUZIONI` :47) e i **suoi** strumenti (`STRUMENTI` :65); il lavoro lo passa a `/api/studio/chiedi` |
| **Bot clienti** | `studio_bot.py` + `studio_bot_email.py`, `studio_bot_preventivo.py`, `studio_bot_sapere.py`, `studio_bot_prova.py` | Ben separato dal resto; prove verdi |
| **Schede animate** (cosa può arrivare alla pagina) | `studio_scene.py` (82 righe) | Piccolo e pulito |
| Memoria lunga, diario | `studio_ricordi.py`, `studio_diario.py` | Vedi 1.5: la memoria sta in 4 posti |
| Dati (officina, agenda, stock, conti) | `studio_dati.py` (2.934 righe) | |
| Moduli di settore | `studio_officina`, `_crm`, `_conti`, `_prezzi`, `_portali`, `_social`, `_video*`, `_posta`, `_permuta`, `_b2b`, `_sito`, `_su_misura`, `_browser*`, `_notifiche`… | Ognuno ha il suo JS omonimo: questa parte è ordinata |
| Collegamenti esterni e chiavi | `studio_collegamenti.py`, `studio_segreti.py`, `studio_connect*.py`, `studio_unipile.py`, `studio_zernio.py`, `studio_whatsapp_*.py` | |

### 1.3 Chi fa cosa (pagina sul telefono) — **qui c'è il problema**

`studio.html` carica, nell'ordine (righe 19–26): `studio_base.css`, `studio.css`, `studio.js`, `studio_argento.css`,
`studio_argento.js`, `studio_scene.css`, `studio_scene.js`, `studio_voce_live.js`.

| File | Nato il | Cosa dice di essere | Cosa fa davvero sul pannello di Jarvis |
|---|---|---|---|
| `studio.js` (2.514 righe) | 11/12 | tutto Studio | Stato della voce (`statoVoce` :374 scrive `data-voce` su `#st`), origine della domanda (`data-da` :347), presenza (`data-presente` :754), registrazione, sintesi, risposta, conferme, schede. 28 ascoltatori globali, 13 `MutationObserver`, 34 timer |
| `studio_argento.js` (517 righe) | 13/12, altro autore | «presentation only» (:1) | Ricostruisce l'intestazione, la barra di navigazione (`.sx-nav`, `.sx-pop` :31), il tasto indietro (`back` :16, nato **nascosto**), decide quando aprire o chiudere la risposta **osservando** quello che `studio.js` scrive (:160, :328–345). 10 `MutationObserver`. Per aprire un lavoro crea un bottone finto e lo clicca (:174) |
| `studio_scene.js` (312 righe) | 20/12, altro autore | «presentazione non modale» | Aggiunge un pannello sopra tutto (`#studio-scena`), scrive `data-scena` su `#st` (:279). Acceso solo con `?jarvis=1` (:7) dopo essere stato acceso e spento 3 volte il 20/12 |
| `studio_voce_live.js` (263 righe) | 20/12 | «strada separata da studio.js» (:1) | Scrive anche lei `data-da` su `#st` (:40), apre e chiude le schede (:171, :201–229), ricopia la funzione `api()` di `studio.js` con le stesse intestazioni (:17–27 contro `studio.js:54`) |
| `studio_chat.js` (1.011 righe) | 13/12 | chat | Una **terza** registrazione vocale (:858–879) |

**Non esiste un proprietario dello stato del pannello.** Gli stati reali sono: casa, risposta, chat, ascolto, parlo,
penso, conferma, scena. Oggi sono sparsi in: `data-voce`, `data-da`, `data-presente`, `data-scena`, `data-mic` su `#st`;
classe `aperto` (messa e tolta da 4 file: `studio.js`, `studio_argento.js`, `studio_auto.js`,
`studio_browser.js`); `hidden` (55 scritture nei 5 file); classi su `body` (`ch-su`, `sj-inview`, `st-gio-su`,
`st-altro-su`, `st-guida-orb`, `stb-on`). I file si parlano **guardando il DOM degli altri** (23 `MutationObserver`
tra `studio.js` e `studio_argento.js`) invece di chiamarsi. È la ricetta esatta per «sistemo qui, si rompe là».

Ascoltatori globali sullo stesso elemento (`document`), tutti i file di Studio insieme:

| Evento | Quanti ascoltatori | In quanti file |
|---|---|---|
| `click` | 34 | 28 (5 solo in `studio.js`: righe 1762, 1922, 2029, 2304, 2505) |
| `submit` | 20 | 19 |
| `keydown` | 12 | 7 |
| `change` | 12 | 11 |
| `visibilitychange` | 9 | 6 |

Ogni tocco sul telefono passa da 34 funzioni. Basta che una chiami `preventDefault`/`stopPropagation` nel caso
sbagliato perché un tasto «non faccia niente».

### 1.4 Fogli di stile: tre strati sullo stesso telefono

| File | Regole | `!important` | `@media` | Soglie di larghezza usate |
|---|---|---|---|---|
| `studio.css` | 894 | 18 | 65 | 979, 980, 600, 420, 520, 620 px |
| `studio_argento.css` | 613 | 21 | 39 | 979, 980, 1280, 640, 1100, 420, 360 px |
| `studio_scene.css` | 69 | 2 | 6 | 979, 980, 1280 px |
| `studio_base.css` (generato da `app.css`, vedi `studio_stile.py`) | 461 | 23 | 32 | 359, 1000, 480, 700 px |
| `app.css` (sito) | 1.737 | 50 | 68 | 359, 480, 375, 700, 1000 px |
| `studio_wrc.css` | 153 | 27 | 2 | **file morto: non lo carica nessuno** |

- `studio_argento.css` non aggiunge: **sovrascrive**. 137 regole cominciano con `#st ` (per «vincere» su
  `studio.css`), 183 nominano `.st-main`, 112 `#st-jarvis`, 114 `#st-pannello`, 383 classi `.sj-*`.
  Esempio (riga 130): nasconde la barra delle schede di `studio.css` con
  `#st:has(.sx-nav) :is(.st-top-r,#st-tabs,#st-salone){display:none}`.
- Selettori ripetuti **nello stesso file** (stessa regola riscritta più in basso, vince l'ultima): `studio.css` 185
  (`.st-top`, `.st-tabs`, `.st-jarvis`, `.st-fab` 8 volte ciascuno), `studio_argento.css` 130, `app.css` 420.
- Selettori presenti in due o più file: 301 (257 sono `app.css` ↔ `studio_base.css`, che è generato: va bene;
  i 44 veri sono tra `studio.css`, `studio_argento.css`, `studio_wrc.css`).
- 13 soglie di larghezza diverse per decidere «è un telefono»: un iPhone da 390 px prende regole diverse a seconda
  del file.
- Totale `!important` nei fogli caricati da `/studio`: 64 (+27 nel file morto).

### 1.5 La stessa cosa fatta due (o più) volte

| Cosa | Dove | Effetto |
|---|---|---|
| **Voce** | (1) `studio.js` :504–571 registra → `/api/studio/trascrivi` → `/api/studio/chiedi` → `/api/studio/voce`; (2) riserva del telefono: `SpeechRecognition` :840 e `speechSynthesis` :474; (3) `studio_voce_live.js` :140–143 WebRTC con OpenAI | Tre strade per parlare. Il 20/12 il bug era proprio la differenza tra (1) e (3) |
| Registrazione dal microfono | Copiata in 4 file: `studio.js:530`, `studio_chat.js:867`, `studio_permuta.js:247`, `studio_video.js:176` | Un difetto del microfono su iPhone va corretto 4 volte |
| Istruzioni di Jarvis | `studio_cervello.py:43` (`SYSTEM_FISSO`), `:57` (`MANUALE`), `studio_carattere.py`, `studio_voce_live.py:47` (`ISTRUZIONI`) | «Sa creare file e passarli in chat» andava scritto in due posti (commit 88a4d93 e 3ee48ed, stessa notte) |
| Scelta del modello | `studio_cervello.py:2030` (`modello_veloce`), `:2327`, `:2363`; `studio_ricerca_web.py:104-105`; `studio_browser.py:413`; `studio_zernio.py:718`; `studio_collegamenti.py:121` | `STUDIO_MODEL` letto in 4 file, `STUDIO_MODEL_VELOCE` in 3 punti. Vedi causa n. 5 |
| Memoria | `studio_conversazioni` (cervello :1234), memoria di lavoro (:1303), `studio_ricordi.py`, `studio_diario.py`, storia della Chat (`studio_chat.py`), e dal 21/12 `ultimi_discorsi` in `studio_voce_live.py:192` | «È uscito e rientrato e non sapeva di che preventivo parlavo»: ogni strada leggeva una memoria diversa |
| Funzione `api()` del browser | `studio.js:54`, `studio_voce_live.js:17` | Intestazioni (`X-Voce-Live`, `X-Studio-Scene`) da tenere uguali a mano |
| Script «prima del deploy» | `prima_del_deploy.sh`, `scripts/prima_del_deploy.sh`, `scripts/test_a_lotti.sh`, `run_tests.py --deploy` | Quattro modi, nessuno verde |

### 1.6 Interruttori (variabili d'ambiente) e stato globale

- In `studio_*.py`: **202 letture** di `os.environ`/`getenv`, **98 variabili diverse**, di cui **59 `STUDIO_*`**.
  In tutto `dealfinder`: 1.155 nomi diversi di variabili lette.
- Documentate: 96 su 98 sono nominate in qualche `.md` (soprattutto elenchi in `studio_collegamenti.py:904-927` e nei
  documenti), ma **solo 8 su 98 stanno in `render.yaml`**: per le altre 90 il valore vero in produzione si sa solo
  aprendo Render. Senza documentazione: `STUDIO_RETE_NEI_TEST`, `PYTEST_CURRENT_TEST`.
- **`PYTEST_CURRENT_TEST` è letto 19 volte nel codice di produzione** (14 file: `studio_api.py`, `studio_chat.py`,
  `studio_social.py`, `studio_video.py`, `studio_notifiche.py`…): il programma si comporta in un modo quando è sotto
  prova e in un altro quando è online.
- Interruttori che cambiano il comportamento di Jarvis e hanno un valore nelle prove diverso dalla produzione
  (`tests/conftest.py:8-17`): `STUDIO_VELOCE` (prove `off`, codice `sempre`), `STUDIO_CONFERME` (prove `tutte`),
  `STUDIO_BOT_VECCHIO` (prove `1`), `STUDIO_SI_DOPO_FUORI` (prove `1`), `PORTALI_ORARIO` (prove `giorno`),
  `FOTO_AI` (prove `on`, produzione `off`).
- Stato «nascosto» passato tra moduli con `ContextVar`: 7 (`UTENTE` e `CHAT` in `studio_cervello.py:1874, 2183`;
  `DA_VOCE_LIVE` in `studio_carattere.py:19`; `attiva` in `studio_scene.py:4`; `ALLEGATI` in `studio_tutto.py:40`;
  `ATTUALE` e `PANNELLO` in `studio_chat.py:101, 2138`). Istruzioni `global`: solo 4 in tutto `web/` (bene).
  I `ContextVar` vanno bene in sé; il difetto è che decidono cose importanti (quale modello, se la voce è dal vivo)
  senza comparire nella firma delle funzioni: chi chiama `chiedi()` da un posto nuovo non sa di doverli mettere.

### 1.7 Codice morto (provato: il nome compare una sola volta in tutto il progetto)

| Dove | Cosa | Stato |
|---|---|---|
| `app.py` | `APP_FASCE` | **tolto** in questo ramo |
| `studio_chat.py` | `GENERI` | **tolto** |
| `studio_collegamenti.py` | `PER_CHIAVE` | **tolto** |
| `studio_crm.py` | `COLONNE_FATTURE_PESANTI` | **tolto** |
| `studio_su_misura.py` | `stima_mercato()` | **tolto** |
| `scovo.py:364, 373` | `di_riserva()`, `copri_fasce()` | **non toccato** (regole di prezzo: sezione 6) |
| `vetrina_supercar.py:769` | `svuota_cache()` | non toccato (fuori da Studio) |
| `static/scovo/studio.js:579` | `filtraParola()` | non toccato (cartella di un altro agente) |
| `static/scovo/studio_wrc.css` | l'intero file (188 righe, 27 `!important`) | non toccato: non è caricato da nessuna pagina (lo nomina solo un commento in `studio_argento.css:778`) |
| Classi CSS mai nominate in JS/HTML/Python | `tipo-occasione`, `tipo-rischio` (`studio.css`) | da togliere nella tappa 4 |

Usati **solo dalle prove** (11 nomi: codice tenuto vivo solo dai suoi test): `studio_cervello.system_per` (:1702),
`testo_system` (:1707), `studio_browser.avvia_automatico` (:2437), `studio_bot_sapere.bozza_preventivo` (:126),
`studio_germania._iva_esposta` (:280), `studio_collegamenti.NON_COLLEGAMENTI` (:904), `app.servizio_ricambi` (:995),
`abbonamento.abbonamento_in_corso` (:565), `impostazioni.usa_lettore` (:35), `vetrina_supercar.ATTESA_LOCK` e
`passa_controllo_veloce`. Da decidere uno per uno (non toccati).

Il codice morto **non è** il problema principale: su 5.541 nomi di primo livello solo 8 sono morti. Il problema è la
sovrapposizione, non l'abbandono.

---

## 2. Prove che falliscono oggi su questo ramo (la «base rossa»)

### 2.1 Cosa è stato lanciato

71 file di prova (quelli che toccano Studio, Jarvis, voce, chat, bot, telefoni, giornata) su 283, uno alla volta, con
pytest, 9 minuti al massimo per file. Gli altri 212 (motore degli affari, sito, gestionale) **non** sono stati lanciati.

| Esito (primo giro, prima delle riparazioni) | File | Prove |
|---|---|---|
| Verdi | 50 | 5.366 passate |
| Rossi | 17 | **58 fallite**, 3.200 circa passate negli stessi file |
| Non conclusi in 9 minuti (due tentativi) | 4 | `test_studio_q3` (arrivata oltre il 91% senza errori), `test_studio_q9` (oltre il 61% senza errori), `test_studio_q8`, `test_studio_comodo_telefono` (ferme nelle simulazioni col browser) |

In più, fuori dalla cartella delle prove: `dealfinder/web/test_studio_scene_browser.cjs` è **rossa** (cerca la parola
«Fissato» in una scheda che oggi non la scrive) e nessun controllo la lancia.

Attenzione sul metodo: la macchina era condivisa con altri lavori (carico tra 5 e 10 su 2 processori). I 4 file non
conclusi e i fallimenti «tempo scaduto» vanno riletti su una macchina libera prima di chiamarli bug.

### 2.2 Le 58 prove fallite, classificate

**A. Prove superate, certe — 8, tutte riparate in questo ramo** (il codice è cambiato apposta, la prova no):

| Prova | Perché era rossa | Commit che ha cambiato il codice |
|---|---|---|
| `test_jarvis_agente::test_prompt_corto_da_agente` | il testo fisso è 3.034 caratteri, il tetto era 2.600 | 88a4d93 (21/12) |
| `test_jarvis_agente::test_quattro_regole_fisse_e_basta` | dopo le 4 regole c'è la riga nuova degli strumenti | 88a4d93 |
| `test_studio_comodo_voce::test_js_voce_sicuro` | contava quante volte è scritto `/api/studio/azioni/`, non le chiamate | e8ea083 (20/12) |
| `test_ondata4_giornata::test_js_dopo_un_azione_si_rileggono_le_sezioni` | cercava `mostraRisposta(out)`, ora è `(out, token)` | e8ea083 |
| `test_studio_q7::test_pagina_versione_e_cache` | la versione della pagina ora copre anche `studio_scene.js/.css` | e8ea083 |
| `test_studio_comodo_passaggi::test_prepara_dal_tasto_una_conferma` | il secondo «Sì» ora risponde ok con `gia_decisa` (senza rifare) | 1b8de9d (14/12) |
| `test_studio_unipile::test_invio_dopo_il_si` | idem | 1b8de9d |
| `test_studio_comodo_b2b::test_controllo_del_mattino_e_buongiorno_propongono_l_auto_ferma` | data fissa 14/12: dal 19/12 l'auto «ferma da 64 giorni» risultava ferma da meno di 60 | (nessuno: è scaduta da sola) |

**B. Prove superate dal restyling «Argento» (13/12), molto probabile — 22, non riparate.**
Navigano con la barra di prima (`#st-tabs`, `[data-tab=…]`), che `studio_argento.css:130` nasconde; i file di queste
prove non sono più stati toccati dal 12–13/12. Rosse **uguali** anche al secondo giro.

| File | Fallite | Segno |
|---|---|---|
| `test_studio_comodo_aspetto` | 13 | la prima («la pagina non prende il riquadro .st») ferma la simulazione, le altre 12 sono «controllo non eseguito» |
| `test_studio_comodo_primo_uso` | 4 | `#st-tabs` non visibile, clic su `[data-tab=officina]` scaduto |
| `test_studio_comodo_permuta`, `_portali`, `_passaggi` (browser), `_conti` | 4 | stesso segno (`#st-tabs [data-tab=…]`, `.co-grande` mai visibile) |
| `test_studio_jarvis_stock::test_aggiungi_auto_con_pubblica_nello_stesso_si` | 1 | frase attesa «sui portali collegati da solo», il codice dal 13/12 (8faa164) dice «su tutti i portali collegati» |

Vanno riscritte sulla navigazione di oggi (meglio: dopo la tappa 3, sul modulo unico del pannello). Finché non lo
sono, **ogni schermata di sezione sul telefono è senza rete**.

**C. Da verificare: bug vero oppure prova superata — 27, non toccate.** Sono le prove del pannello di Jarvis, della
voce e dei telefoni; i loro file sono stati aggiornati il 20/12, quindi il rosso è nato **dopo**: è esattamente la zona
dei bug di questi giorni. Non sono state dichiarate «bug vero» perché non è stato possibile riprodurle a mano.

| File | Fallite | Cosa dice |
|---|---|---|
| `test_studio_comodo_jarvis` | 7 | «la giornata non parte da sola all'apertura», «manca la schermata d'ingresso» (2), «non spiega il microfono bloccato», tocco sul cerchio e sulla riserva «premi e parla» scaduti (2), «al primo tocco la giornata non parte» |
| `test_studio_comodo_voce` | 4 | tocchi scaduti: parziali mostrati subito, interrompi dal tasto in basso, microfono negato, conferma a voce |
| `test_ondata4_telefoni` | 4 | «service worker nuovo: resta in attesa» (`waiting:true`), «riconoscimento del telefono assente: non passa alla registrazione col server» (`noRic:false`), menu «Notifiche» non trovato, più il riepilogo |
| `test_ondata4_giornata` | 7 | 5 passi fermi (voci di menu «Oggi», «Conti», «Il tuo sito» non visibili in `.sx-pop`; tasto «Altro» della barra in basso **non toccabile**; targa mancante in Officina) e 2 conseguenze (frasi capite 19 su 20, conferme 6 su 8) |
| `test_studio_comodo_jarvis_modifica` | 1 | clic su `#sm-modifica-btn` scaduto |
| `test_studio_chat::test_pagina_scena[PC: stock in tabella]` | 1 | «lo stock non è in tabella» |
| `test_studio_jarvis_stock` | 3 | lo stato dell'azione è `errore`; nel registro c'è un tentativo di collegarsi a un database fuori da quello di prova (`127.0.0.1:5432`, rifiutato): il codice apre una connessione sua. Uguale anche rilanciata da sola |

Le più sospette di essere bug veri sul telefono: il tasto «Altro» della barra in basso che non si riesce a toccare
(qualcosa lo copre o lo sposta: è il sintomo «schermo bloccato»), la schermata d'ingresso che non compare, il
passaggio alla registrazione quando il riconoscimento del telefono manca.

**D. Instabile — 1.** `test_ondata4_giornata::test_tempi_di_risposta` (7,2 secondi contro un tetto di 6, a macchina carica).

**Totale: 58 = 8 superate certe (riparate) + 22 superate dal restyling + 27 da verificare + 1 instabile.**
Bug veri **dimostrati**: nessuno. Candidati seri: quelli del gruppo C.

### 2.2 bis Secondo giro dei file rossi (stessa macchina, ancora carica)

Rilanciati dopo le riparazioni 12 dei 13 file ancora rossi (`test_studio_comodo_portali`: 1 rossa, uguale;
`test_studio_jarvis_stock` rilanciato da solo: uguale).

- **Gruppo B: identico** (aspetto 13, primo uso 4, permuta 1, conti 1, passaggi 1). Non dipende dal carico: è rotto fisso.
- **Gruppo C: il nucleo si ripete** (pannello di Jarvis 7 su 7, voce 4 su 4, modifica 1 su 1, chat «stock in tabella»), ma
  intorno ci sono prove che cambiano esito da un giro all'altro: `test_studio_comodo_jarvis` 12 rosse invece di 7 (5 in
  più, tutte «la giornata non finisce»); `test_ondata4_telefoni` 5 invece di 4 («service worker» questa volta verde,
  «rete» e «versione» rosse); `test_studio_chat` 2 invece di 1; `test_ondata4_giornata` non conclusa in 9 minuti.
- Quindi le prove col browser hanno anche un problema di **stabilità** sotto carico (tempi massimi di 10–30 secondi,
  porta fissa): circa 8 prove hanno cambiato esito tra i due giri. È un motivo in più per cui nessuno si fida del rosso.

### 2.3 Perché la base rossa è essa stessa una causa

Con 50 prove rosse «note» in 13 file, una prova rossa in più non si nota: chi lancia la suite vede rosso prima e rosso
dopo. È quello che è successo dal 13/12 (restyling) al 20/12 (voce dal vivo): le prove del telefono erano già rosse,
quindi i guasti nuovi del telefono non hanno fatto scattare niente. Il rimedio è nella sezione 4.

---

## 3. Le 10 cause di fondo dei bug che tornano

Ordinate per quanto pesano. Ognuna: prova (file:riga) e rimedio concreto.

### 1. Il controllo automatico è rosso fisso: nessuna rete di sicurezza
- **Prova.** GitHub «controllo»: ultimo verde il **29/11/2026**; sulle ultime 300 esecuzioni 205 rosse, 27 annullate,
  68 verdi. Il passo che fallisce è sempre `python run_tests.py --deploy` (`.github/workflows/controllo.yml:66`).
  `run_tests.py` è un lanciatore fatto in casa (`run_tests.py:188-232`): chiama le funzioni `test_*` a mano, quindi
  **non capisce le prove scritte per pytest** (parametri, `tmp_path`, fixture): nell'ultima esecuzione su `main`
  almeno 107 errori sono `TypeError: test_x() missing N required positional arguments`. 151 file di prova su 283 usano
  quelle funzioni di pytest. In più non carica `tests/conftest.py`, quindi gira con impostazioni diverse da pytest.
- **Conseguenza.** `REGOLE_DEPLOY.md` dice «un ramo con il controllo rosso non va su main», ma essendo sempre rosso la
  regola è lettera morta: 292 commit in 14 giorni sono entrati col rosso.
- **Rimedio (tappa 1).** Un solo lanciatore: pytest. Il controllo su GitHub lancia
  `scripts/controllo_prima_del_deploy.sh` (veloce, verde oggi) come **obbligatorio**, e la suite lunga a lotti
  (`scripts/test_a_lotti.sh`) di notte. `run_tests.py` resta solo per `--impronta`.

### 2. Le prove non provano la configurazione di produzione
- **Prova.** `tests/conftest.py:12-17` forza `STUDIO_VELOCE=off`, `STUDIO_CONFERME=tutte`, `STUDIO_BOT_VECCHIO=1`,
  `STUDIO_SI_DOPO_FUORI=1`, `PORTALI_ORARIO=giorno` «perché le prove di prima recitano a copione». In produzione il
  default del codice è `STUDIO_VELOCE=sempre` (`studio_cervello.py:2036`). Il bug del 20/12 («dalla voce dal vivo
  partiva comunque il modello veloce», commit a407fb2) stava esattamente nel ramo che le prove tengono spento.
  In più 19 punti del codice di produzione chiedono «sono sotto prova?» (`PYTEST_CURRENT_TEST`).
- **Rimedio (tappa 2).** Un file `tests/produzione.env` con i valori veri di Render; una suite piccola
  «come in produzione» (routing, conferme, bot) che gira con quelli; divieto di nuovi `PYTEST_CURRENT_TEST`
  (i 19 esistenti si sostituiscono con un parametro esplicito, uno alla volta).

### 3. Il pannello di Jarvis non ha un proprietario: 4 script e 3 fogli di stile sullo stesso DOM
- **Prova.** Sezione 1.3 e 1.4. In particolare: `studio.js:374` scrive `data-voce`; `studio_argento.js:160` e `:515`
  lo osservano; `studio_argento.js:328-345` decide se mostrare la risposta guardando i nodi aggiunti alla chat e
  `data-da`/`data-scena` scritti da altri tre file (`studio.js:347`, `studio_voce_live.js:40`, `studio_scene.js:279`);
  `studio_argento.js:174` clicca un bottone finto per far partire una funzione di `studio.js`; la classe `aperto` è
  messa e tolta da 4 file; `studio_argento.css:130` nasconde con `:has()` la navigazione di `studio.css`.
  Il tasto indietro («perché non c'è il tasto indietro») è `back` in `studio_argento.js:16-17`: nasce `hidden`, e la
  sua visibilità è decisa in due soli punti: `showAnswer` (:298, `back.hidden = !home || !chat.children.length`:
  **fuori dalla vista «casa» è nascosto per costruzione**, quindi in Chat, nelle sezioni e con una scheda aperta non
  c'è) e un ramo dell'osservatore (:337). Chi apre una schermata per un'altra strada (`studio_scene.js`,
  `studio_voce_live.js`, `studio_chat.js`) non passa da lì: nessuno è responsabile di «da qui come si torna indietro».
- **Rimedio (tappa 3 e 4).** Un modulo solo (`studio_pannello.js`) con **una** variabile di stato
  (`casa | risposta | chat | ascolto | penso | parlo | conferma | scena`) e **una** funzione `vai(stato, perché)` che
  scrive un solo attributo `data-pannello` su `#st`. Gli altri script chiamano `Studio.pannello.vai(...)` e non
  toccano più classi, `hidden`, `data-*` del pannello. Il CSS del telefono legge solo `data-pannello`.
  Prova a tabella: per ogni coppia (stato, evento) lo stato dopo e cosa è visibile (tasto indietro compreso).

### 4. Due voci, due cervelli, quattro memorie
- **Prova.** Sezione 1.5. `studio_voce_live.py:47` e `:65` hanno istruzioni e strumenti propri; l'aggancio al
  cervello passa da un'intestazione HTTP (`X-Voce-Live`, `studio_voce_live.js:19`) che accende un `ContextVar`
  (`studio_api.py:303-309`) letto in `studio_cervello.py:2011` e `:2041`. Tre correzioni la stessa notte per la stessa
  radice: a407fb2 (modello), 88a4d93 (strumenti), f85b995 e 3ee48ed (memoria).
- **Rimedio (tappa 5).** Una sola strada: la voce (di prima o dal vivo) è solo «bocca e orecchie» e produce una
  chiamata `chiedi(testo, origine="voce_live")` con l'origine come **parametro**, non come intestazione+ContextVar.
  Le istruzioni della voce dal vivo si generano dal testo del cervello (una fonte). Una sola funzione
  `memoria_recente(conn, did)` usata da pannello, chat e voce. Registrazione dal microfono in un solo file JS.

### 5. La scelta veloce/forte è sparsa e dipende da interruttori
- **Prova.** `modello_veloce()` (`studio_cervello.py:2030-2052`) legge `STUDIO_VELOCE` (default `"sempre"`),
  `STUDIO_MODEL_VELOCE`, un `ContextVar`, uno stato di guasto (`_VELOCE_FUORI`); poi `_chiedi` rilegge
  `STUDIO_MODEL` (:2327), `STUDIO_MODEL_VELOCE` e `STUDIO_RISPOSTA_VELOCE` (:2363-2365), e cambia modello a metà
  frase (`_al_forte` :2351, `_da_forte` :2166, risposta «pigra» :2114). Gli stessi nomi sono riletti in
  `studio_ricerca_web.py:104-105`, `studio_browser.py:413`, `studio_zernio.py:718`, `studio_collegamenti.py:121`.
  Sette interruttori (`STUDIO_VELOCE`, `STUDIO_MODEL`, `STUDIO_MODEL_VELOCE`, `STUDIO_RISPOSTA_VELOCE`,
  `STUDIO_PARERE`, `STUDIO_DIRETTI`, `STUDIO_RIPROVA`) si combinano tra loro; le prove generali girano con una sola
  combinazione (veloce spento, `tests/conftest.py:12`); solo `tests/test_studio_velocita.py` lo accende.
- **Rimedio (tappa 2).** Una funzione pura `scegli_modello(frase, origine, ha_allegati, ha_foto, parere, chat, impostazioni)
  -> ("veloce"|"forte", motivo)` in un modulo `studio_modelli.py`, che è l'**unico** a leggere quelle variabili (una
  volta, in un oggetto `Impostazioni`). Prova a tabella con 30–40 righe prese dai casi veri («mandami il preventivo in
  chat» dalla voce → forte; «che ore sono» → veloce…). Il motivo finisce nei log: quando Jarvis risponde male si
  vede subito con quale modello e perché.

### 6. File e funzioni troppo grandi, toccati da tutti
- **Prova.** `app.py`: la funzione `_tempo_reale` va da riga 4127 a 7939 (**3.813 righe**, 94 funzioni annidate,
  92 thread). `studio_cervello._chiedi` 387 righe, `giornata` 390. `studio.js` 2.514 righe in un'unica chiusura.
  Sono anche i file più modificati (85, 69, 50 commit in 14 giorni): ogni modifica è un conflitto potenziale con
  quella di un altro.
- **Rimedio (tappa 6).** Spostamenti meccanici senza cambiare il comportamento, uno alla volta, con le prove
  esistenti verdi prima e dopo: `studio_cervello.py` → `studio_prompt.py`, `studio_strumenti.py`, `studio_conferme.py`,
  `studio_memoria.py`, `studio_modelli.py`, `studio_giornata.py` (il file vecchio re-esporta i nomi, così chi importa
  non si accorge). `app.py`: i 92 lavori di sottofondo in `web/sottofondo/*.py`, uno per file, con un registro.

### 7. Si lavora tutti su `main`, senza cancello
- **Prova.** 292 commit in 14 giorni; il 20/12 le schede animate sono state: accese con `?jarvis=1` (e8ea083) →
  «sempre accese» → di nuovo solo `?jarvis=1` (9e9078f) in poche ore, direttamente in produzione. Due stili di
  codice nello stesso pannello (italiano in `studio.js`, inglese compatto in `studio_argento.js`/`studio_scene.js`):
  segno di autori che non si leggono. Prove lasciate fuori dalla cartella delle prove
  (`dealfinder/web/test_studio_scene*.{py,cjs}`): nessun controllo le lanciava, e una (`…_browser.cjs`) è rossa.
- **Rimedio (tappa 1 e 8).** Ramo per ogni lavoro, unione su `main` solo col controllo veloce verde (protezione del
  ramo su GitHub), un file `CODEOWNERS`: `static/scovo/studio.js`, `studio_argento.*`, `studio_cervello.py` hanno un
  responsabile solo per volta. Le novità non provate stanno dietro `?jarvis=1` **finché** non passano il controllo
  sul telefono (causa 9), poi l'interruttore si toglie: niente interruttori permanenti.

### 8. Prove fragili: legate al testo del codice, alla data, all'orologio, a una porta fissa
- **Prova.** 30 file di prova leggono il sorgente come testo e fanno ~131 controlli del tipo «questa stringa c'è»:
  `tests/test_ondata4_giornata.py:141` fa `js.split("function mostraRisposta(out) {")` e crolla se si aggiunge un
  parametro; `tests/test_studio_comodo_voce.py:78` contava quante volte è scritto un indirizzo. Date fisse:
  `tests/test_studio_comodo_b2b.py:28` (`GIORNO = 14/12`) ha smesso di passare da sola il 19/12. Orologio:
  `test_ondata4_giornata.py::test_tempi_di_risposta` vuole ogni risposta sotto 6 secondi (su una macchina carica
  7,2). Porta fissa `localhost:8765` in `tests/studio_ondata4_telefoni_sim.js:13`: due prove insieme si scontrano.
  Una prova ha provato a uscire su internet (`generativelanguage.googleapis.com`, bloccata) durante il giro.
- **Rimedio (tappa 1, poi continuo).** Regola: una prova controlla **un comportamento** (apro la pagina, tocco, vedo),
  non il testo del codice. Le prove sul testo si convertono quando si tocca quel pezzo. Date sempre relative a oggi,
  porte libere scelte dal sistema, tempi misurati ma non «rossi» (avviso), rete chiusa per davvero nelle prove.

### 9. L'iPhone non viene mai provato davvero
- **Prova.** Le prove «telefono» usano Playwright; qui è installato **solo Chromium** (`/opt/pw-browsers`: niente
  WebKit), e su GitHub nemmeno quello (il controllo installa solo `requirements.txt` e `pytest`): lì tutte le prove
  nel browser sono **saltate** (`tests/test_ondata4_telefoni.py:335-339`). Safari su iPhone è WebKit: sfocature
  (`backdrop-filter`), `100vh`, tastiera, `:has()`, audio che parte solo dopo un tocco sono proprio le cose che
  Chromium non riproduce. Il commento in `studio_scene.js:5-6` lo dice: «tornano per tutti quando sono provate su uno
  schermo da iPhone».
- **Rimedio (tappa 7).** Una prova sola, corta, obbligatoria prima di ogni messa online: WebKit di Playwright,
  profilo iPhone 13 e iPhone SE, 8 passi (apro, tocco Jarvis, scrivo, arriva la risposta, **torno indietro**, apro
  la chat, confermo un'azione, ruoto). Per ogni passo: nessun elemento fuori dallo schermo, nessun velo che copre i
  tasti (`elementFromPoint` sul tasto = il tasto), il tasto indietro è visibile quando non sono a casa. Più una
  lista di 6 controlli a mano su un iPhone vero (in fondo allo script).

### 10. Si corregge aggiungendo righe al prompt e interruttori, non togliendo la causa
- **Prova.** `SYSTEM_FISSO` è cresciuto da <2.600 a 3.034 caratteri con frasi come «mai "non riesco"»
  (`studio_cervello.py:51`), e la prova che ne limitava la lunghezza è rimasta rossa. 59 interruttori `STUDIO_*`,
  quasi tutti nati come «lo spengo se dà problemi» e mai tolti (`STUDIO_BOT_VECCHIO`, `STUDIO_SI_DOPO_FUORI`,
  `STUDIO_CONFERME`: tengono vivo il comportamento **vecchio** solo perché le prove vecchie lo usano,
  `tests/conftest.py:13-17`).
- **Rimedio (tappa 2 e 6).** Ogni interruttore ha una data di scadenza scritta nel registro
  (`studio_collegamenti.NON_COLLEGAMENTI` esiste già: aggiungere «tolto entro»). I tre «vecchi» si tolgono
  insieme alle prove che li usano (convertite al comportamento di oggi). Il prompt ha un tetto provato, e ogni frase
  nuova deve sostituirne una o avere una prova di comportamento che la giustifica.

---

## 4. Come arrivare al verde (proposta per la base rossa)

1. **Oggi (fatto):** controllo veloce verde e separato (`scripts/controllo_prima_del_deploy.sh`).
2. **Congelare il rosso noto:** l'elenco della sezione 2 è già in `tests/rosso_noto_studio.txt` (50 righe: prova e
   classe); manca solo farlo leggere al controllo lungo. Il controllo lungo fallisce solo per un rosso **nuovo**; un rosso noto che torna verde va tolto dall'elenco
   (il meccanismo esiste già in `run_tests.py:171-183` per le regole: si riusa l'idea con pytest, `--deselect`).
3. **Svuotare l'elenco in ordine di classe:** prima le prove superate dal restyling (si riscrivono sulla navigazione
   di oggi, o meglio sul modulo unico del pannello della tappa 3), poi i bug veri (uno per commit, con la prova che
   torna verde), per ultime le instabili (porta fissa, tempi).
4. **Regola:** l'elenco può solo accorciarsi. Chi aggiunge una riga deve scrivere perché e fino a quando.

---

## 5. Piano di riordino a tappe (1–2 giorni l'una, ognuna utilizzabile da sola)

| # | Tappa | Giorni | Cosa si consegna | Rete di sicurezza |
|---|---|---|---|---|
| 1 | **Allarme che funziona** | 1 | GitHub lancia `scripts/controllo_prima_del_deploy.sh` come controllo obbligatorio; pytest unico lanciatore; elenco del rosso noto; protezione del ramo `main` (si entra solo da ramo col controllo verde) | Il controllo stesso; l'impronta delle regole resta com'è |
| 2 | **Scelta del modello in un punto solo** | 1–2 | `studio_modelli.py` con `scegli_modello()` pura + `Impostazioni` lette una volta; suite «come in produzione» | Prova a tabella (30–40 frasi vere → modello atteso e motivo); `test_studio_velocita.py`, `test_jarvis_carattere.py` verdi prima e dopo |
| 3 | **Un proprietario per il pannello di Jarvis** | 2 | `studio_pannello.js`: una variabile di stato, `vai()`, un attributo `data-pannello`; `studio_argento.js`, `studio_scene.js`, `studio_voce_live.js` smettono di toccare classi/`hidden`/`data-*` del pannello | Prova a tabella degli stati (senza browser, con node) + la prova iPhone della tappa 7 |
| 4 | **Un foglio di stile per il telefono** | 2 | Il telefono (≤ 979 px) ha le sue regole in **un** blocco/file che legge `data-pannello`; via le regole doppie di `studio.css` che `studio_argento.css` sovrascrive; una sola soglia di larghezza; via `studio_wrc.css` | Confronto delle schermate prima/dopo (Playwright, 6 schermate × 3 telefoni); contatore: `!important` e selettori doppi possono solo scendere |
| 5 | **Una voce sola** | 2 | Microfono in un file; `chiedi(testo, origine=…)` con l'origine come parametro; istruzioni della voce dal vivo generate da quelle del cervello; una funzione di memoria per pannello, chat e voce | `test_studio_voce_live.py`, `test_studio_comodo_voce.py` (riparata), prova nuova: «preventivo chiesto a voce → file in chat» e «esco e rientro → ricorda» |
| 6 | **Spezzare i file grandi** (solo spostamenti) | 2 + 2 | `studio_cervello.py` in 6 moduli con re-esportazione; poi i 92 lavori di sottofondo di `app.py` in `web/sottofondo/` | Nessun cambio di comportamento: stesse prove verdi prima e dopo ogni spostamento; un commit per spostamento |
| 7 | **Cancello iPhone prima di ogni messa online** | 1 | Prova WebKit di 8 passi su iPhone 13 e SE nello script di controllo; lista di 6 controlli a mano | È essa stessa la rete |
| 8 | **Regole per più mani** | 0,5 | `CODEOWNERS`, ramo per lavoro, interruttori con scadenza, prove solo in `tests/`, niente `PYTEST_CURRENT_TEST` nuovi; aggiornare `REGOLE_DEPLOY.md` | Controllo che rifiuta: file `test_*` fuori da `tests/`, nuovi `PYTEST_CURRENT_TEST`, nuovi `!important` |
| 9 | **Pulizia degli interruttori e delle prove sul testo** | 1–2 | Via `STUDIO_BOT_VECCHIO`, `STUDIO_SI_DOPO_FUORI`, `STUDIO_CONFERME=tutte` con le prove convertite; le prove sul testo del codice dei file toccati diventano prove di comportamento | Suite «come in produzione» della tappa 2 |

Ordine consigliato: **1 → 7 → 2 → 3 → 4 → 5 → 8 → 6 → 9**. Le prime due (2 giorni) fermano l'emorragia; 2–5 (7–8
giorni) tolgono le cause dei bug di questi giorni; 6, 8, 9 (5–6 giorni) rendono il lavoro di domani più sicuro.
Totale: circa 14–16 giorni di lavoro, ma dopo la tappa 1 ogni tappa si può mettere online da sola.

Durante il riordino: **niente funzioni nuove nel pannello di Jarvis** finché non sono fatte le tappe 3 e 4
(altrimenti si riordina una cosa che intanto cambia).

---

## 6. Cosa NON riscrivere

Funziona, è protetto da prove proprie, e un errore lì costa soldi veri:

- **Motore degli affari** (`dealfinder/pipeline/`, raccolta e tempo reale, worker): non spostare logica; al massimo,
  nella tappa 6, spostare i thread di `app.py` **senza cambiarne una riga**.
- **Regole di prezzo e margine** (`dealfinder/regole.py`, `web/scovo.py`, `web/sito_regole.py`, `pricing/policy_v2.py`): protette
  dall'impronta (`regole_impronta.json`, `run_tests.py --impronta`, commit `REGOLE:`). È l'unico pezzo con un
  cancello che funziona davvero: va preso a modello, non toccato. (Anche il codice morto trovato lì,
  `scovo.py:364-387`, resta dov'è finché non lo decide chi segue le regole.)
- **Filtri anti-truffa e controllo foto** (`controllo_foto.py`, filtri degli annunci, telefono/trattativa).
- **Pagamenti e abbonamenti** (`abbonamento.py`, Stripe, `tests/pg_vero_pagamenti.py`).
- **Bot clienti** (`studio_bot*.py`): separato bene, prove verdi: non unirlo al cervello di Jarvis.
- **Moduli di settore di Studio** (officina, CRM, conti, prezzi, posta, notifiche): le loro prove sono verdi
  (es. `test_studio_officina` 352, `test_studio_crm` 286, `test_studio_prezzi` 350, `test_studio_posta` 293,
  `test_studio_notifiche` 345). Il disordine è nel **pannello** e nel **cervello**, non lì.
- **`studio_scene.py`** e **`studio_stile.py`**: piccoli, chiari, con un compito solo.

---

## 7. Come sono stati misurati i numeri

- Righe e file: `wc -l`; commit: `git log --since='14 days ago' -- <file>`.
- Ascoltatori: `grep -oE "(document|window)\.addEventListener\(['\"][a-z]+"` su `static/scovo/studio*.js`.
- CSS: commenti tolti, regole contate con un piccolo script (selettore `{…}`), `!important` e `@media` contati sul
  testo; «stesso selettore» = stessa stringa dopo aver normalizzato gli spazi.
- Codice morto: per ogni nome di primo livello dei moduli di `dealfinder/web/` (funzioni, classi, variabili, 5.541
  nomi), quante volte la parola compare in tutti i `.py`, `.js`, `.html`, `.sh`, `.yaml` del progetto: 1 = morto.
- Variabili d'ambiente: `grep` di `environ.get(`/`getenv(` con il nome; documentate = il nome compare in `docs/*.md`,
  nei `.md` della radice o in `render*.yaml`.
- Controllo di GitHub: `gh run list --limit 300` e `gh run view <id> --log-failed`.
- Prove: `python -m pytest -p no:cacheprovider -q <file>` un file alla volta, 540 secondi al massimo per file,
  Postgres di prova locale, Playwright con Chromium. La macchina era condivisa con altri lavori (carico 5–9): i
  tempi sono indicativi.

---

## 8. Cosa è stato fatto in questo ramo (fase 2: solo pulizie sicure)

Nessun comportamento del programma è cambiato. Niente in `dealfinder/web/static/scovo/`, niente in
`studio_cervello.py` né in `studio_voce_live.py`.

1. **Codice morto tolto** (5 nomi, 10 righe; ognuno compariva una sola volta in tutto il progetto):
   `app.APP_FASCE`, `studio_chat.GENERI`, `studio_collegamenti.PER_CHIAVE`, `studio_crm.COLONNE_FATTURE_PESANTI`,
   `studio_su_misura.stima_mercato()`.
2. **Prove superate riparate** (8 prove in 7 file, elenco nella sezione 2.2 A). Nessun controllo vero è stato
   allentato: dove il comportamento è cambiato apposta la prova ora controlla il comportamento nuovo (es. il secondo
   «Sì» deve rispondere `gia_decisa` **e** non rifare l'azione); il tetto del testo fisso resta un tetto (3.100).
3. **Prova recuperata:** `dealfinder/web/test_studio_scene.py` (8 prove, verdi) stava dentro il programma, dove nessun
   controllo la raccoglieva; ora è `tests/test_studio_scene_contratto.py`.
4. **`scripts/controllo_prima_del_deploy.sh`** (nuovo): sintassi di tutto il Python, sintassi dei 36 JavaScript di
   `static/scovo` (`node --check`), prove delle schede animate (`node --test`), impronta delle regole di business,
   15 file di prove veloci di Jarvis/Studio. Stampa una riga per passo e alla fine **OK** o **NO**.
   Risultato del 21/12 su questo ramo: **OK** (5 passi su 5, circa 2 minuti).

Non fatto apposta (da decidere con chi segue quei pezzi): le 22 prove del gruppo B (vanno riscritte, non «sistemate»),
le 27 del gruppo C (prima va capito se è il codice a essere rotto), `filtraParola()` e `studio_wrc.css` (cartella di un
altro agente), il codice morto in `scovo.py` (regole di prezzo), gli 11 nomi usati solo dalle prove.
