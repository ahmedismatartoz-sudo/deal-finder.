# Il manuale del mestiere di Jarvis

Qui sta quello che Jarvis sa del commercio d'auto. Lo legge `studio_mestiere.py` (strumento `manuale_mestiere`): il
prompt non contiene questi testi, solo una riga che dice quando consultarli.

Come è fatta una voce (nei file `.md`, uno per argomento):

    ## nome-unico | Titolo della voce
    cerca: altre parole con cui un commerciante la chiederebbe
    verificata: 2026-12-23      giorno in cui è stata controllata sul web
    scade: 2027-01-31           da questo giorno Jarvis la ricontrolla sul web prima di usarla
    grado: ufficiale            ufficiale (legge, ministero, ACI, Regione) | autorevole (stampa o studi di settore) | indicativo
    fonte: sigla, sigla         sigle di FONTI.txt
    Testo breve e chiaro.

Regole: nessun importo o articolo di legge scritto a memoria; quello che non si riesce a confermare non entra; quando
si ricontrolla una voce si cambiano testo, `verificata` e `scade`. I test (`tests/test_studio_mestiere.py`) controllano
che ogni voce abbia fonte, date e lunghezza giusta, e che 60 e più domande vere trovino la voce giusta.
Elenco delle voci in ordine di scadenza: `python3 -m dealfinder.web.studio_mestiere`.
