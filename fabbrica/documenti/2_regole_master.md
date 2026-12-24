# 2 · Regole master
REGOLE MASTER — SKOVO VIDEO LIBRARY
1. Architettura della libreria
Organizzare tutti i materiali in categorie indipendenti e facilmente accessibili.
SKOVO_VIDEO_LIBRARY/
│
├── 01_ENVIRONMENTS/
├── 02_CHARACTERS/
├── 03_CARS/
├── 04_DEVICES/
├── 05_JARVIS_AI/
├── 06_SKOVO_DASHBOARD/
├── 07_WHATSAPP/
├── 08_SOCIAL_MEDIA/
├── 09_DEAL_FINDER/
├── 10_WORKSHOP/
├── 11_SHIPPING/
├── 12_WEBSITES/
├── 13_DOCUMENTS/
├── 14_HOOKS/
├── 15_TRANSITIONS/
├── 16_CAMERA_MOVEMENTS/
├── 17_TYPOGRAPHY/
├── 18_SOUND_EFFECTS/
├── 19_LIGHTING/
├── 20_STORYTELLING/
├── 21_CTA/
├── 22_TEMPLATES/
├── 23_RENDERED_VIDEOS/
└── 24_PERFORMANCE_DATA/

Ogni categoria deve poter essere ampliata senza modificare il funzionamento delle altre.
2. Ogni animazione deve essere modificabile
Vietato conservare soltanto il video MP4 finale.

Ogni animazione deve contenere:
- Codice sorgente.
- Modello tridimensionale, se necessario.
- Materiali e texture.
- Parametri modificabili.
- Animazioni indipendenti.
- Posizioni della telecamera.
- Anteprima video.
- Copertina.
- Metadati.
- Versione e cronologia delle modifiche.
Esempio:
WHATSAPP_CONVERSATION_001/
├── scene.tsx
├── animation.ts
├── config.json
├── camera.json
├── lighting.json
├── metadata.json
├── preview.mp4
├── thumbnail.webp
└── assets/

3. Regola fondamentale del gestionale
Il gestionale deve essere protagonista della libreria.

Recuperare direttamente dal codice originale di Skovo Studio i componenti dell'interfaccia, mantenendo:
- Font originali.
- Icone originali.
- Pulsanti originali.
- Proporzioni originali.
- Sfera originale Jarvis.
- Comportamento delle finestre.
- Identità grafica originale.
Creare una copia dedicata alle animazioni con dati dimostrativi e senza collegamenti operativi ai clienti reali.

Ogni componente deve poter essere controllato individualmente attraverso codice.
4. Sistema parametrico obbligatorio
Ogni scena deve accettare parametri dinamici.

Esempio per il Deal Finder:
{
  "scene_id": "deal_finder_001",
  "duration": 6,
  "vehicle": {
    "brand": "Mercedes",
    "model": "Classe A",
    "year": 2022,
    "price": 17900,
    "market_value": 21500,
    "km": 72000
  },
  "environment": "office_night_03",
  "camera": "cinematic_zoom_04",
  "transition_in": "screen_dive",
  "transition_out": "match_cut",
  "lighting": "blue_ambient",
  "theme": "dark",
  "speed": 1.0,
  "demo_data": true
}

Lo stesso modello deve poter essere utilizzato per Mercedes, BMW, Audi, Porsche e qualsiasi altra automobile senza ricostruire la scena.
5. Ogni scena deve avere più livelli indipendenti
Ogni animazione deve essere composta da livelli separabili.
Livello	Contenuto
01	Ambiente
02	Illuminazione
03	Personaggi
04	Oggetti tridimensionali
05	Dispositivi
06	Interfaccia gestionale
07	Animazioni interne
08	Telecamera
09	Effetti visivi
10	Tipografia
11	Sottotitoli
12	Effetti sonori
13	Voce
14	Musica
L'agente deve poter sostituire qualsiasi livello mantenendo gli altri invariati.
6. Regole di animazione
Ogni scena deve essere estremamente fluida, professionale e dinamica.
Obbligatorio
- Accelerazioni e decelerazioni naturali.
- Curve Bézier personalizzate.
- Microanimazioni sui pulsanti.
- Movimento delle ombre.
- Riflessi dinamici.
- Profondità di campo.
- Parallasse tridimensionale.
- Motion blur controllato.
- Animazioni progressive delle scritte.
- Contatori numerici animati.
- Grafici che si costruiscono.
- Finestre che si aprono e si ridimensionano.
- Illuminazione sincronizzata alle azioni.
Da evitare
- Screenshot statici utilizzati come intere scene.
- Zoom artificiali continui.
- Movimenti lineari e robotici.
- Scritte che appaiono improvvisamente senza motivazione.
- Transizioni da PowerPoint.
- Interfacce inventate quando esiste quella originale.
- Animazioni inutilmente lente.
- Eccesso di elementi contemporaneamente in primo piano.
7. Libreria delle telecamere
Ogni scena deve supportare almeno cinque movimenti compatibili.

Creare una libreria centrale di almeno 30 movimenti, tra cui:
- Dolly-in.
- Dolly-out.
- Orbit 3D.
- Zoom macro.
- Whip pan.
- Camera attraverso un monitor.
- Camera attraverso uno smartphone.
- Rotazione intorno al personaggio.
- Inquadratura sopra la spalla.
- Prima persona.
- Vista dall'alto.
- Avvicinamento cinematografico.
- Movimento laterale.
- Cambio di messa a fuoco.
- Passaggio attraverso superfici riflettenti.
Ogni movimento deve avere durata, velocità, distanza, rotazione e intensità regolabili.
8. Sistema di transizioni intelligenti
Le scene devono essere progettate per collegarsi tra loro.

Esempi:
Scena iniziale	Transizione	Scena successiva
Smartphone	Attraversamento schermo	WhatsApp
WhatsApp	Espansione fotografia	Automobile reale
Automobile	Attraversamento faro	Deal Finder
Jarvis	Espansione della sfera	Gestionale
Gestionale	Uscita dal monitor	Ufficio
Officina	Scansione componente	Ricambio 3D
Ricambio	Trasformazione oggetto	Pacco
Pacco	Apertura	Prodotto
Sito web	Rotazione dispositivo	Smartphone
Personaggio	Gesto della mano	Ambiente digitale
Ogni scena deve dichiarare i propri punti di ingresso e di uscita, permettendo all'agente di scegliere transizioni compatibili.
9. Metadati obbligatori per ogni animazione
L'intelligenza artificiale deve sapere esattamente quando utilizzare ogni elemento.
{
  "id": "whatsapp_reply_001",
  "category": "messaging",
  "product": "jarvis",
  "description": "Jarvis prepara risposte ai clienti",
  "keywords": [
    "whatsapp",
    "clienti",
    "messaggi",
    "risposte",
    "automazione"
  ],
  "duration_min": 2,
  "duration_max": 9,
  "hook_compatible": true,
  "environments": [
    "office",
    "showroom",
    "digital",
    "home"
  ],
  "editable": true,
  "voice_embedded": false,
  "music_embedded": false,
  "usage_count": 0,
  "last_used": null,
  "version": "1.0"
}

Aggiungere anche ricerca semantica, così che l'agente possa trovare le animazioni in base al significato del parlato.
10. Regole per evitare video ripetitivi
Imposterei queste regole editoriali iniziali.
- Non ripetere lo stesso hook completo per 30 giorni.
- Non ripetere lo stesso montaggio.
- Non utilizzare la stessa sequenza iniziale per sette giorni sullo stesso account.
- Non riutilizzare consecutivamente lo stesso ambiente di apertura.
- Variare personaggi, automobili e situazioni.
- Cambiare le combinazioni dei movimenti di camera.
- Variare il tono narrativo.
- Alternare storytelling e dimostrazioni dirette.
- Scrivere un nuovo parlato per ogni video.
- Controllare la somiglianza con i video già pubblicati.
- Creare contenuti distinti per i diversi account.
Queste soglie dovranno essere adattate successivamente in base alle performance.
11. Sincronizzazione con ElevenLabs
La voce deve essere generata prima del montaggio definitivo.

L'agente deve:
1. Generare lo script.
2. Generare la voce con ElevenLabs.
3. Recuperare la durata effettiva del parlato.
4. Identificare i tempi delle singole parole e frasi.
5. Selezionare le animazioni compatibili.
6. Adattarne la durata.
7. Sincronizzare le azioni visive.
8. Inserire effetti sonori e sottotitoli.
9. Eseguire il rendering.
Quando Jarvis pronuncia «3.000 euro», il valore deve apparire esattamente in quel momento.

Quando pronuncia «WhatsApp», deve entrare la relativa interfaccia.
12. Vetrina visiva della libreria
Voglio che la libreria abbia anche una dashboard navigabile in stile Netflix, integrata nel nostro gestionale.

Ogni animazione deve avere una scheda con:
- Anteprima animata.
- Nome.
- Categoria.
- Durata.
- Numero di utilizzi.
- Varianti disponibili.
- Data dell'ultimo utilizzo.
- Performance medie.
- Pulsante modifica.
- Pulsante duplica.
- Pulsante genera variante.
- Pulsante aggiungi al video.
Devo poter cercare, ad esempio, «Mercedes di notte con Jarvis che risponde su WhatsApp» e trovare tutti gli elementi compatibili.
13. Controllo qualità automatico
Prima di approvare qualsiasi video, controllare:
- Errori grafici.
- Testi tagliati.
- Sovrapposizioni.
- Errori grammaticali.
- Prezzi incoerenti.
- Sincronizzazione audio.
- Fluidità delle animazioni.
- Leggibilità da smartphone.
- Presenza di dati personali.
- Funzionalità rappresentate correttamente.
- Somiglianza con contenuti precedenti.
- Rispetto delle aree occupate dalle interfacce social.
14. Infrastruttura consigliata
Tecnologia	Funzione
Blender	Ambienti e modelli 3D
Three.js	Scene tridimensionali dinamiche
GSAP	Animazioni delle interfacce
HyperFrames / Remotion	Composizione dei video
FFmpeg	Elaborazione ed esportazione
ElevenLabs	Voci
OpenAI API	Direzione creativa e script
Supabase	Metadati e memoria
Cloudflare R2	Archivio dei materiali
Render	Automazioni e orchestrazione
Worker GPU	Rendering tridimensionale pesante
15. Regola economica fondamentale
Non renderizzare nuovamente tutti gli ambienti 3D a ogni video.

Dividere la libreria in tre categorie:
Tipologia	Strategia
Ambienti e riprese complesse	Prerenderizzare e riutilizzare
Interfacce e dati dinamici	Generare a ogni video
Personaggi e scene speciali	Renderizzare quando necessario
Conservare comunque tutti i sorgenti modificabili.

Questo permetterà di ridurre sensibilmente i costi della produzione quotidiana.
Obiettivo finale
La libreria dovrà inizialmente contenere:
- 60 minuti di animazioni premium.
- 360 sequenze modificabili.
- 150 hook visivi.
- 100 transizioni.
- 60 ambientazioni.
- 30 automobili tridimensionali.
- 30 movimenti di camera.
- 15 personaggi animati.
- 200 effetti sonori.
- Tutte le interfacce originali di Skovo.
- Una dashboard di gestione centralizzata.
- Un sistema di memoria e miglioramento continuo.
La regola più importante è che l'agente deve costruire strumenti per generare animazioni, oltre alle animazioni stesse. Una volta costruito il sistema, potremo produrre ogni giorno 10 video originali cambiando automaticamente script, voce, dati, ambientazioni, regia e montaggio.