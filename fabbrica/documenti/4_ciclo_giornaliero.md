# 4 · Il ciclo di ogni giorno (titolare, 24/12/2026)

**1. Direttore creativo — OpenAI.** Ogni giorno analizza i risultati precedenti, studia le tendenze disponibili e genera 10 idee, hook, script, storyboard e istruzioni di regia differenti.

**2. Libreria cinematografica.** Contiene i 60 minuti di animazioni modificabili, ambienti 3D, personaggi, automobili, interfacce originali del gestionale, transizioni ed effetti.

**3. Produzione video — l'agente.** Riceve le istruzioni creative, ricostruisce le scene, genera le voci con ElevenLabs, sincronizza il parlato e monta autonomamente i video.

**4. Controllo qualità.** Verifica grafica, errori, fluidità, audio, originalità, efficacia dell'hook e coerenza del messaggio. Se un video non supera i controlli, lo rielabora.

**5. Pubblicazione automatica.** Gestisce i 10 account, il calendario, le descrizioni, le copertine e le pubblicazioni sulle piattaforme collegate.

**6. Analisi e miglioramento continuo.** Studia visualizzazioni, retention, condivisioni, contatti e vendite per migliorare le produzioni successive.

| Fase | Dove sta nel programma | Comando |
|---|---|---|
| 1 | `fab/regia.py`: tendenze, idee, scrivi | `fabbrica.py idee` |
| 2 | `fab/libreria.py`, `gestionale/`, `gira/`, `siti/` | `fabbrica.py stato`, `cerca`, `vetrina` |
| 3 | `fab/voce.py`, `fab/regia.py` (scaletta), `fab/montatore.py` | `fabbrica.py fai` |
| 4 | `fab/controllo.py`, rielabora in `fabbrica.py` | dentro `fai` |
| 5 | `fab/invio.py`, `fab/giornata.py` (uscite) | coda in `23_READY_TO_PUBLISH` |
| 6 | `fab/memoria.py` (rendimento), `fab/invio.py` (risultati) | `fabbrica.py analisi` |

Tutto insieme: `fabbrica.py giorno`.
