---
name: siti-skovo
description: Da usare SEMPRE quando si crea, rifà, corregge o controlla un sito, una landing, un'anteprima per concessionarie o artigiani, o una pagina di Skovo. Unisce Emil Kowalski, Impeccable e Taste con i gusti del titolare.
---

# Siti Skovo

Un sito deve sembrare progettato da un bravo studio, mai generato. Tre raccolte di regole, in cartelle accanto a questo file: `emil/` (movimento), `impeccable/` (qualità e controllo), `taste/` (idea, impaginazione, testi). Sono di terzi: vedi le licenze nelle cartelle.

## Chi vince se le regole non vanno d'accordo
1. Quello che il titolare chiede in chat.
2. «Gusti e vincoli» qui sotto.
3. Impeccable per la qualità, Taste per l'idea e i testi, Emil per il movimento.

## Gusti e vincoli
- Stile di riferimento: il sito di Prima Srl (un solo oggetto gigante legato al nome, l'auto vera in 3D, tanto spazio, un colore) e Auto76. Pochi colori, niente strisce, niente Mini Cooper.
- Apertura animata in 3D sì, perché la vuole: breve, si salta con un tocco, poi resta ferma. Sotto, animazioni leggere.
- Ogni sito ha un'idea sua, presa dal nome, dal luogo o dal mestiere. Mai due uguali nello stesso comune.
- Sul telefono deve essere perfetto: la maggior parte lo apre da WhatsApp.
- Italiano semplice. Mai inventare recensioni, dati, garanzie, anni di attività o foto. Mai ricreare il logo di altri.
- Anteprime: avviso «Anteprima preparata da Skovo, non è il sito ufficiale», noindex, auto vere dalla vetrina quando ci sono.
- Poche righe di codice, pagina leggera, motore comune caricato una volta.

## Come si lavora
1. **Idea.** Leggi `taste/REGOLE.md` e `impeccable/mode-persuade.md`. Scrivi in tre righe: idea, colore, carattere, cosa resta in mente. Se andrebbe bene per qualunque salone, rifalla.
2. **Costruzione.** Leggi `impeccable/craft-floor.md` prima di toccare la grafica. Una sezione per volta. Testi con `taste/TESTI.md`.
3. **Movimento.** Leggi `emil/REGOLE.md`; ricette in `emil/RECIPES.md`. Solo transform e opacity, mai `transition: all`, tasti che rispondono al tocco, movimento ridotto rispettato.
4. **Controllo nel browser vero.** Schermate a 390, 768, 1024 e 1440 px, guardate davvero: niente che esce, si copre o va a capo male, tasti almeno 44 px, nessun errore in console, tasti e telefono che funzionano. Correggi e riguarda.
5. **Rifinitura.** `impeccable/audit.md`, poi `impeccable/polish.md`. Correggi prima i problemi gravi. Per un difetto preciso apri solo il file che serve (`typeset`, `layout`, `adapt`, `optimize`, `clarify`, `distill`, `bolder`, `quieter`).

## Cosa saltare nei testi delle raccolte
I programmi che citano (`scripts/impeccable`, `style.mjs`, `look.mjs`, `gate.mjs` e simili) non sono inclusi: il primo scarica un eseguibile e può mandare dati di utilizzo, il controllo di Taste parte da solo a ogni risposta. Dove li nominano, fai lo stesso passo a mano con Playwright. Salta anche le domande sull'uso dei dati, la pagina di scelta delle direzioni e i file PRODUCT.md e DESIGN.md, se il titolare non li chiede.
