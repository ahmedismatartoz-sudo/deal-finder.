"""Pagine del 31/12/2026, giro delle 21:42. Si chiama da genera.main(): G sono le funzioni di genera.py."""
from genera_2912 import VG, GR
from genera_3012 import tabw, area

LEG = "<p class='sx-agg'>Aggiornato il 31 dicembre 2026. Informazioni generali, non un parere legale.</p>"
PUNTI = '.toString().replace(/\\B(?=(\\d{3})+$)/g,".")'


def genera(G):
    windows(G)
    cambio(G)
    eurotax(G)


def windows(G):
    import genera_cyber as C
    P = "cybersicurezza/windows-10-azienda-aggiornamenti"
    js = "<script>(function(){var g=" + VG + ",f=function(x){return Math.round(x)" + PUNTI + """},v=function(i){var x=parseFloat(g(i).value);return x>0?x:0};function c(){var n=Math.floor(v("k")),a=n*(g("y").value=="s"?122:183),b=a+n*244;g("tot").textContent=f(a)+" $";g("b").textContent=f(b)+" $";g("p").textContent=f(n*v("e"))+" €"}g("c").addEventListener("input",c);c()})()</script>"""
    G["pagina"](P, "Windows 10 in azienda: aggiornamenti e costi 2027 · Scovo", "Windows 10 in azienda: chi riceve ancora gli aggiornamenti",
        "Il programma gratuito per Windows 10 non vale per le aziende. Controlla i tuoi PC in 5 minuti e calcola quanto costa restare protetti fino al 2027.",
        "<p>Un PC con Windows 10 in azienda riceve ancora gli aggiornamenti di sicurezza <b>solo se hai comprato la licenza ESU</b>. Il programma gratuito prolungato fino al 12 ottobre 2027 è per i privati: Microsoft scrive che non si può usare in scenari commerciali.</p><p>Il computer si accende e funziona come prima. È questo l'inganno: niente ti avvisa che le falle nuove restano aperte.</p>"
        "<h2>Controlla i tuoi PC in 5 minuti</h2><ol><li>Premi il tasto Windows e R, scrivi <b>winver</b> e premi Invio</li><li>Leggi la versione. Se è Windows 10, deve essere la <b>22H2</b>: le altre non possono entrare nel programma ESU</li><li>Apri Impostazioni, Windows Update, Cronologia aggiornamenti</li><li>Guarda la data dell'ultimo aggiornamento di sicurezza. Se è ferma a <b>ottobre 2025</b>, quel PC è scoperto da più di un anno</li><li>Segna nome del PC, chi lo usa e cosa contiene</li></ol><p>Conta anche quelli che nessuno guarda: il PC dell'officina, la cassa, quello che comanda la stampante.</p>"
        "<h2>Quanto costa tenerli protetti</h2><form class='sx-calc' id='c' onsubmit='return false'><div class='sx-due'><label>PC da coprire<input id='k' type='number' inputmode='numeric' min='1' value='5'></label><label>Primo anno di ESU già pagato?<select id='y'><option value='n'>No</option><option value='s'>Sì</option></select></label><label>Prezzo di un PC nuovo (€)<input id='e' type='number' inputmode='numeric' min='0' value='700'></label></div>"
        f"<div class='sx-out' aria-live='polite'><span>ESU fino al 12 ottobre 2027</span><b class='sx-tot' id='tot' {GR}>915 $</b><dl><dt>ESU fino a ottobre 2028</dt><dd id='b'>2.135 $</dd><dt>Sostituire i PC</dt><dd id='p'>3.500 €</dd></dl></div><noscript><p>Senza JavaScript: 183 $ per PC fino a ottobre 2027, 427 $ fino a ottobre 2028.</p></noscript></form>" + js
        + "<p class='sx-agg'>Prezzi di listino Microsoft in dollari, senza IVA: il rivenditore può farti un prezzo diverso. I 700 € sono un esempio.</p>"
        + G["tab"](["Anno ESU", "Copre fino a", "Per PC"], [("Primo", "13 ottobre 2026", "61 $"), ("Secondo", "12 ottobre 2027", "122 $"), ("Terzo", "10 ottobre 2028", "244 $")])
        + "<p>Il prezzo raddoppia ogni anno e <b>si paga anche il passato</b>: chi entra adesso paga primo e secondo anno insieme, 183 $. Si compra anche una sola licenza, da un rivenditore Microsoft, e solo per anni interi.</p>"
        "<h2>Le quattro strade</h2>" + tabw(["Situazione", "Cosa fare"], [
            ("Il PC regge Windows 11", "aggiorna. È la scelta più semplice: prima fai una copia dei dati"),
            ("Non lo regge, ma serve ancora per pochi mesi", "ESU, con una data scritta per cambiarlo"),
            ("Non lo regge e lo usi tutti i giorni", "sostituiscilo: la licenza ESU non lo rende più nuovo"),
            ("Comanda una macchina o un programma vecchio", "isolalo dalla rete, come spiegato sotto")])
        + "<p>Per Windows 11 servono un processore tra quelli supportati, TPM 2.0, UEFI con avvio protetto, 4 GB di memoria e 64 GB di spazio. A volte il TPM c'è ma è spento: chi ti segue i computer lo controlla in un minuto.</p>"
        "<h2>Il trucco che non vale</h2><p>Online trovi guide per iscrivere il PC dell'ufficio al programma gratuito con un account personale. Le condizioni lo escludono: niente uso commerciale, niente PC in un dominio aziendale o gestiti a distanza. Se Microsoft se ne accorge sospende l'iscrizione, e tu credevi di essere coperto. Vale anche per il portatile di casa di un professionista, se lo usa per lavorare.</p>"
        "<h2>\"Ho l'antivirus, basta quello\"</h2><p>No. Microsoft stessa scrive che da solo non basta senza gli aggiornamenti del sistema. L'antivirus cerca programmi pericolosi, non chiude le falle di Windows.</p><p>Attenzione anche a Office:</p><ul><li><b>Microsoft 365</b> su Windows 10 riceve aggiornamenti di sicurezza fino al 10 ottobre 2028, ma riguardano Office, non Windows</li><li><b>Office 2016, 2019 e 2021</b> su Windows 10 non hanno più supporto</li></ul>"
        "<h2>Se un PC deve restare com'è</h2><p>Capita con la diagnosi in officina o con un macchinario. Allora riduci quello che può fare:</p><ol><li>Mettilo su una rete separata, o staccalo del tutto da internet</li><li>Niente posta, banca, navigazione o gestionale da lì</li><li>Usa un utente senza diritti di amministratore</li><li>Chiudi il controllo remoto e le cartelle condivise</li><li>Passa i file con una chiavetta controllata, usata solo per quello</li><li>Tieni una <a href='/cybersicurezza/backup-aziendale-regola-3-2-1'>copia scollegata</a> di programma e dati</li></ol><p>Non diventa sicuro: diventa meno utile a chi attacca. Alcuni macchinari usano edizioni LTSC, con scadenze proprie: chiedi al fornitore quale hai.</p>"
        "<h2>Il piano per una piccola azienda</h2>" + tabw(["Quando", "Cosa"], [
            ("Oggi", "conta i PC e guarda la data dell'ultimo aggiornamento"),
            ("Questa settimana", "sposta banca, posta e PEC sui PC aggiornati"),
            ("Entro un mese", "aggiorna a Windows 11 quelli che lo reggono"),
            ("Entro tre mesi", "sostituisci gli altri, partendo da chi tratta dati di clienti")])
        + "<p>Prima di dare via un PC cancella il disco, o fallo fare con una ricevuta. Devi comprare anche firewall, antivirus o backup? Guarda il <a href='/cybersicurezza/voucher-cloud-cybersecurity'>voucher che ne paga metà</a>, con domande entro il 20 gennaio 2027.</p>"
        "<h2>Cosa rischi con i dati</h2><p>Il GDPR chiede misure adeguate al rischio, non un sistema preciso. Ma se i dati dei clienti escono da un PC senza aggiornamenti da un anno, spiegare che era adeguato è difficile. Se è già successo, <a href='/cybersicurezza/data-breach-72-ore'>calcola le 72 ore</a>.</p>"
        "<h2>Il PC si comporta in modo strano?</h2><p>Finestre che si aprono, file che cambiano nome, accessi non tuoi: staccalo dalla rete, lascialo acceso e chiama.</p>" + C.TEL
        + G["fonti"]([("Microsoft: programma ESU per aziende, novembre 2026 (in inglese)", "https://learn.microsoft.com/en-us/windows/whats-new/extended-security-updates"),
                      ("Microsoft: programma ESU per privati e casi esclusi (in inglese)", "https://www.microsoft.com/en-us/windows/extended-security-updates?r=1"),
                      ("Microsoft: fine del supporto, Office e antivirus (in inglese)", "https://www.microsoft.com/en-us/windows/end-of-support"),
                      ("TSplus: date e prezzi dei tre anni, dicembre 2026", "https://tsplus.net/it/windows-10-esu/"),
                      ("Origami: Windows 10 e PC aziendali", "https://origami.sa/it/blog/windows-10-end-of-support-business-pcs/"),
                      ("TrustIGT: secondo anno di ESU, dicembre 2026 (in inglese)", "https://www.trustigt.com/blog/windows-10-esu-deadline-business")])
        + "<p class='sx-agg'>Aggiornato il 31 dicembre 2026. Le date di fine dei singoli anni vengono da TSplus e Origami: la pagina Microsoft per le aziende dà il prezzo del primo anno e la regola del raddoppio.</p>",
        [("Windows 10 smette di funzionare?", "No. Il PC si accende e i programmi si aprono. Finiscono gli aggiornamenti di sicurezza, l'assistenza e le correzioni."),
         ("Posso comprare solo il secondo anno di ESU?", "No. Per le aziende il programma è cumulativo: chi entra nel secondo anno paga anche il primo."),
         ("Un libero professionista può usare il programma gratuito?", "Se usa quel PC per lavorare no: Microsoft esclude gli scenari commerciali. Può comprare anche una sola licenza ESU aziendale.")],
        G["app"]("Costo aggiornamenti Windows 10 in azienda", P), su=C.SU)


def cambio(G):
    P = "guide/cambiare-gestionale-assistente-ai-data-act"
    testo = ("Oggetto: richiesta di passaggio ad altro fornitore, articoli 23-31 del Regolamento (UE) 2023/2854\n\nBuongiorno,\nsiamo clienti del servizio [nome del servizio], contratto n. [numero] del [data].\n\nComunichiamo che vogliamo passare a [un altro fornitore / una gestione interna].\nIl preavviso parte da oggi, nel termine previsto dal contratto e comunque entro il massimo di due mesi.\n\nVi chiediamo di:\n1. confermare per iscritto le date di fine preavviso, passaggio e recupero dei dati\n2. indicare l'elenco dei dati esportabili e il formato\n3. consegnarci anche conversazioni, contatti, documenti e registri collegati al nostro account\n4. mantenere attivo il servizio fino alla fine del passaggio\n5. indicare con quale base contrattuale applicate eventuali importi\n6. confermare la cancellazione dei dati dopo il periodo di recupero\n\nSe ritenete che il vostro servizio non rientri in queste regole, scriveteci il motivo.\n\n[azienda, nome, ruolo, contatti]")
    js = "<script>(function(){var g=" + VG + """,M="gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split(" "),s=function(d){return d.getUTCDate()+" "+M[d.getUTCMonth()]+" "+d.getUTCFullYear()},p=function(d,n){return new Date(d.getTime()+n*864e5)},m=function(d,n){var y=d.getUTCFullYear(),k=d.getUTCMonth()+n,u=new Date(Date.UTC(y,k+1,0)).getUTCDate();return new Date(Date.UTC(y,k,Math.min(d.getUTCDate(),u)))};function c(){var x=g("d").value.split("-"),a,b,r;if(x.length!=3||+x[0]<2025){g("tot").textContent="Scrivi la data";g("b").textContent=g("r").textContent="–";g("k").textContent="";return}a=m(new Date(Date.UTC(+x[0],x[1]-1,+x[2])),+g("w").value);b=p(a,30);r=p(b,30);g("tot").textContent=s(b);g("b").textContent=s(a);g("r").textContent=s(r);g("k").textContent=b.getTime()>=Date.UTC(2027,0,12)?"Il passaggio può finire dopo il 12 gennaio 2027: da quel giorno niente tariffe di passaggio.":"Prima del 12 gennaio 2027 il fornitore può chiedere solo i costi diretti del passaggio."}g("c").addEventListener("input",c);""" + G["COPIA"] + "c()})()</script>"
    G["pagina"](P, "Cambiare gestionale o assistente AI: regole dal 2027 · Scovo", "Cambiare gestionale o assistente AI: cosa puoi pretendere",
        "Dal 12 gennaio 2027 niente tariffe per passare a un altro fornitore cloud. Calcola le date, copia la lettera e controlla cosa puoi portare via.",
        "<p>Dal <b>12 gennaio 2027</b> un fornitore di servizi cloud non può più farti pagare il <b>passaggio a un altro fornitore</b>, nemmeno l'uscita dei dati. Lo dice il Data Act europeo, e vale anche per i contratti già firmati. Restano dovuti i canoni fino alla fine, e un'eventuale penale va letta nel contratto.</p>"
        "<h2>Quando sei fuori: calcola le date</h2><form class='sx-calc' id='c' onsubmit='return false'><div class='sx-due'><label>Giorno in cui mandi la richiesta<input id='d' type='date' value='2027-01-15'></label><label>Preavviso nel contratto<select id='w'><option value='2'>2 mesi, il massimo</option><option value='1'>1 mese</option><option value='0'>Nessuno</option></select></label></div>"
        f"<div class='sx-out' aria-live='polite'><span>Passaggio chiuso entro</span><b class='sx-tot' id='tot' {GR}>14 aprile 2027</b><dl><dt>Fine del preavviso</dt><dd id='b'>15 marzo 2027</dd><dt>Dati recuperabili almeno fino al</dt><dd id='r'>14 maggio 2027</dd></dl><p id='k' style='margin:10px 0 0'></p></div>"
        + area(G, 16, "La richiesta da mandare", testo) + "<noscript><p>Senza JavaScript: preavviso, più 30 giorni per il passaggio, più almeno 30 giorni per recuperare i dati.</p></noscript></form>" + js
        + "<p class='sx-agg'>Schema di Scovo, da far leggere a chi ti segue i contratti. Mandalo via PEC. Quello che scrivi resta sul tuo dispositivo.</p>"
        "<h2>Le regole in una tabella</h2>" + tabw(["Passo", "Cosa prevede il Data Act"], [
            ("Preavviso", "al massimo 2 mesi"),
            ("Passaggio", "entro 30 giorni di calendario, con il servizio ancora attivo"),
            ("Se è impossibile in 30 giorni", "il fornitore lo motiva entro 14 giorni lavorativi e propone un altro termine, fino a 7 mesi"),
            ("Se serve più tempo a te", "puoi allungarlo una volta"),
            ("Recupero dei dati", "almeno 30 giorni dopo il passaggio"),
            ("Dopo", "cancellazione completa dei tuoi dati"),
            ("Tariffe di passaggio", "vietate dal 12 gennaio 2027; prima, solo i costi diretti")])
        + "<h2>Il tuo servizio rientra?</h2>" + tabw(["Servizio", "Rientra?"], [
            ("Gestionale o CRM in abbonamento, usato dal browser", "di solito sì, ma dipende da come è fatto"),
            ("Assistente AI in abbonamento, uguale per tutti", "di solito sì, con la stessa cautela"),
            ("Programma costruito quasi solo per te", "in parte: preavviso e recupero restano, il divieto di tariffe no"),
            ("Programma installato sul tuo PC", "no"),
            ("Periodo di prova", "no")])
        + "<p>Le guide legali che abbiamo letto non sono tutte d'accordo sui programmi in abbonamento. Per questo la lettera chiede una risposta scritta.</p>"
        "<h2>La penale: il punto da leggere bene</h2><p>Il divieto riguarda i costi del passaggio, <b>non le penali per chi esce prima</b> da un contratto a durata fissa. Quelle possono restare, e il fornitore deve dirtele prima della firma. Quindi:</p><ul><li>cerca nel contratto \"recesso\", \"rinnovo automatico\" e \"canoni residui\"</li><li>segna la data entro cui disdire, con un mese di anticipo</li><li>se la penale vale quanto tutti i canoni rimasti, falla vedere a un avvocato</li></ul>"
        "<h2>Cosa portarti via da un gestionale</h2><ul><li>Auto in vendita e vendute, con foto e costi</li><li>Clienti, con i consensi alla privacy e la data</li><li>Contratti, fatture e <a href='/guide/registro-auto-usate-commercianti'>registro dell'usato</a></li><li>Scadenze: garanzie, revisioni, richiami</li></ul><h2>E da un assistente AI</h2><ul><li>Tutte le conversazioni, con data e numero</li><li>Le risposte che hai corretto o approvato</li><li>Le istruzioni che gli hai dato: regole, orari, tono</li><li>Il <b>numero WhatsApp</b> e l'account collegato: controlla che siano intestati a te, non al fornitore</li></ul><p>Le istruzioni scritte da te sono tue. Il programma e i modelli del fornitore no: i suoi segreti commerciali restano fuori.</p>"
        "<h2>Come cambiare senza perdere clienti</h2><ol><li>Chiedi una <b>prova di esportazione</b> adesso, anche se non vuoi cambiare</li><li>Apri il file: si legge? Ci sono le foto? Le date sono giuste?</li><li>Carica dieci auto nel nuovo programma e confrontale una per una</li><li>Tieni i due servizi accesi per una settimana, con un solo assistente che risponde ai clienti</li><li>Sposta il numero in un giorno tranquillo</li><li>Chiudi gli <a href='/cybersicurezza/accessi-ex-dipendente'>accessi del vecchio fornitore</a></li><li>Chiedi la conferma scritta della cancellazione</li></ol>"
        "<h2>Otto domande prima di firmare con chiunque</h2><ol><li>In che formato esporto i dati, e posso farlo da solo?</li><li>Le chat sono comprese?</li><li>Quanto dura il preavviso?</li><li>C'è una penale? Scrivetemi la cifra</li><li>Il contratto si rinnova da solo? Quando devo disdire?</li><li>A chi è intestato il numero WhatsApp?</li><li>Usate i miei dati per addestrare l'AI?</li><li>Dopo quanti giorni cancellate tutto?</li></ol><p>Falle anche a noi, prima di scegliere l'assistente di Scovo.</p><p><a class='seo-cta' href='/assistente-ai-concessionarie'>Guarda l'assistente AI</a></p>"
        "<h2>Cosa può ancora cambiare</h2><p>A Bruxelles si discute una riforma, il Digital Omnibus, con regole più leggere per i piccoli fornitori e per i servizi su misura. A metà dicembre 2026 non era approvata, e chi l'ha analizzata scrive che non tocca il divieto di tariffe. In Italia, a novembre 2026, non risultavano ancora scelte l'autorità di controllo né le sanzioni: per ora la leva è il contratto.</p>"
        + G["fonti"]([("Agenda Digitale: il Data Act per studi e imprese dal 2027, dicembre 2026", "https://www.agendadigitale.eu/documenti/data-act-le-regole-per-studi-e-imprese-dal-2027/"),
                      ("Studio D'Agostino: clausole per il cambio di fornitore", "https://www.dagostinolex.com/data-act-e-contratti-cloud-fornitore-clausole/"),
                      ("PMI.it: spese vietate dal 2027", "https://www.pmi.it/impresa/normativa/502071/cambio-fornitore-cloud-data-act.html"),
                      ("AvvocatiTech: gli obblighi per SaaS e IaaS, settembre 2026", "https://www.avvocatitech.com/switching-tra-fornitori-cloud-gli-obblighi-del-data-act-per-chi-usa-servizi-saas-e-iaas/"),
                      ("CIVAC: articoli 25 e 29 commentati (in inglese)", "https://civac.de/en/news/articles-25-29-data-act-switching-clauses-saas-contract-fees-12-january-2027"),
                      ("Regolamento (UE) 2023/2854, testo ufficiale", "https://eur-lex.europa.eu/eli/reg/2023/2854/oj")])
        + "<p class='sx-agg'>Le regole vengono dai commenti di legali e riviste: il testo ufficiale è collegato per chi vuole controllare.</p>" + LEG,
        [("Il fornitore può tenersi i miei dati se non pago una fattura?", "Le guide lette non trattano questo caso. Non aspettare la lite: esporta una copia ogni mese, così il problema non si pone."),
         ("Vale anche per una ditta individuale?", "Sì, come cliente. Le regole proteggono chi ha un contratto di servizio, grande o piccolo."),
         ("Posso disdire subito senza preavviso?", "Il contratto può prevedere un preavviso, ma non più lungo di due mesi per avviare il passaggio.")],
        G["app"]("Date per cambiare fornitore cloud", P), su=("Assistente AI", "/assistente-ai-concessionarie"))


def eurotax(G):
    P = "guide/eurotax-blu-giallo-differenza"
    js = "<script>(function(){var g=" + VG + ",f=function(x){x=Math.round(x);return(x<0?\"−\":\"\")+Math.abs(x)" + PUNTI + """+" €"},v=function(i){var x=parseFloat(g(i).value);return x>0?x:0};function c(){var m=v("v")-v("o")-v("l"),i=m>0?m*22/122:0,r=m-i-v("s");g("tot").textContent=f(r);g("m").textContent=f(m);g("i").textContent=f(i);g("n").textContent=r<=0?"A questi numeri il commerciante non guadagna: la cifra di vendita è troppo alta, o l'offerta non reggerà fino alla firma.":"Da qui paga ancora tasse e costi fissi del salone. Se ti sembra tanto, chiedi un'altra offerta."}g("c").addEventListener("input",c);c()})()</script>"""
    G["pagina"](P, "Eurotax blu e giallo: differenza e quanto ti offrono · Scovo", "Eurotax blu e giallo: cosa cambia per chi vende",
        "Blu è il ritiro, giallo è la vendita in salone. Calcola quanto resta al commerciante sulla tua auto e capisci se la sua offerta è onesta.",
        "<p><b>Eurotax Blu</b> è il valore a cui un commerciante <b>ritira</b> l'auto. <b>Eurotax Giallo</b> è quello a cui la <b>rivende</b>. Se vendi a un salone la cifra di partenza è il blu; il giallo ti serve per capire quanto margine c'è.</p>"
        "<h2>L'offerta è onesta? Fai il conto dalla sua parte</h2><form class='sx-calc' id='c' onsubmit='return false'><div class='sx-due'><label>A quanto la rivenderà (€)<input id='v' type='number' inputmode='numeric' min='0' value='8900'></label><label>Quanto ti offre (€)<input id='o' type='number' inputmode='numeric' min='0' value='7000'></label><label>Lavori da fare (€)<input id='l' type='number' inputmode='numeric' min='0' value='500'></label><label>Pratiche, garanzia, piazzale (€)<input id='s' type='number' inputmode='numeric' min='0' value='300'></label></div>"
        f"<div class='sx-out' aria-live='polite'><span>Resta al commerciante</span><b class='sx-tot' id='tot' {GR}>848 €</b><dl><dt>Differenza, tolti i lavori</dt><dd id='m'>1.400 €</dd><dt>IVA sul margine</dt><dd id='i'>252 €</dd></dl><p id='n' style='margin:10px 0 0'>Da qui paga ancora tasse e costi fissi del salone. Se ti sembra tanto, chiedi un'altra offerta.</p></div><noscript><p>Senza JavaScript: vendita meno offerta meno lavori; togli l'IVA (il 22/122 della differenza) e le altre spese.</p></noscript></form>" + js
        + "<p class='sx-agg'>Esempio con numeri inventati, per un'auto comprata da un privato con il <a href='/guide/regime-del-margine-auto-usate'>regime del margine</a>. Come prezzo di rivendita usa il giallo o la media degli annunci dei saloni.</p>"
        "<h2>Cinque cifre per la stessa auto</h2>" + tabw(["Cifra", "Cosa dice", "A cosa ti serve"], [
            ("<b>Eurotax Blu</b>", "valore medio di ritiro", "partenza per la trattativa con un salone"),
            ("<b>Eurotax Giallo</b>", "valore medio di vendita in salone, con margine e costi dentro", "capire quanto spazio c'è"),
            ("<b>Annunci</b>", "quanto chiedono gli altri", "decidere il prezzo se vendi a un privato"),
            ("<b>Prezzi al PRA</b>", "quanto è stato dichiarato negli ultimi 6 mesi", "vedere vendite vere, non richieste"),
            ("<b>Offerta scritta</b>", "quanto incassi", "l'unica cifra che conta alla fine")])
        + "<h2>Quanta differenza c'è tra blu e giallo?</h2><p>Dipende dall'auto. Nelle fonti che abbiamo letto non c'è una percentuale ufficiale, e chi te ne dà una uguale per tutte sta semplificando. Il giallo è più alto perché comprende gestione, preparazione e guadagno del venditore.</p>"
        "<h2>Quando ti dicono \"l'Eurotax dice questo\"</h2><p>Il listino è un valore medio. Non vede la tua auto. Prima di accettare fai quattro domande:</p><ol><li>\"È il blu o il giallo?\"</li><li>\"Di quale mese?\" Il listino cambia nel tempo</li><li>\"Per quale versione?\" Un allestimento sbagliato sposta la cifra</li><li>\"Quanto ha tolto o aggiunto per i chilometri e per lo stato?\"</li></ol><p>Se la cifra scende, chiedi per quale voce. Un difetto vero ha un prezzo: confrontalo con i <a href='/dati/costo-ricambi-auto-usate'>costi medi dei ricambi</a>.</p>"
        "<h2>Cosa fa salire e scendere</h2>" + tabw(["Sale", "Scende"], [
            ("Chilometri sotto la media per l'età", "Chilometri sopra la media"),
            ("Tagliandi con fatture", "Lavori in arrivo: cinghia, frizione, gomme"),
            ("Optional richiesti in quel modello", "Carrozzeria da rifare"),
            ("Modello che si vende in fretta", "Diesel vecchi dove la circolazione è limitata")])
        + "<h2>Dove vedere le quotazioni</h2><ul><li><b>Eurotax:</b> è a pagamento anche per i privati. Una guida di ottobre 2025 indica 3 € per la quotazione standard su Motornet e 4 € per quella personalizzata</li><li><b>ACI:</b> l'<a href='https://www.aci.it/servizi/osservatorio-prezzi-pra/' rel='noopener'>Osservatorio Prezzi PRA</a> mostra i prezzi dichiarati nelle vendite di auto usate degli ultimi 6 mesi, solo per acquisti fatti da privati</li><li><b>Annunci:</b> il <a href='/guide/quanto-vale-la-mia-auto'>metodo in 5 passi</a>, senza spendere niente</li></ul><p>I prezzi al PRA sono quelli <b>dichiarati</b>: possono non coincidere con quanto è stato pagato davvero.</p>"
        "<h2>Il giallo non è il prezzo per un privato</h2><p>Chi compra in un salone paga anche la <b>garanzia legale</b>, la preparazione e la possibilità di dare indietro l'usato. Tu, da privato, non le offri. Se metti l'auto al prezzo del giallo, resta online. Di solito la cifra giusta sta tra i due valori: più vicina al giallo se è in ordine e hai tempo, più vicina al blu se hai fretta.</p>"
        "<h2>Come usarli nella trattativa</h2><ol><li>Prendi blu, giallo e media degli annunci, tutti nello stesso giorno</li><li>Fai la lista dei lavori, con un preventivo</li><li>Chiedi <b>tre offerte</b> scritte a commercianti diversi</li><li>Per ognuna usa il calcolo qui sopra</li><li>Chiedi chi paga il passaggio e quando arrivano i soldi</li></ol><p>Con la <a href='/calcolo-permuta-auto'>permuta</a> attenzione: una valutazione alta può nascondere uno sconto più basso sull'altra auto.</p>"
        "<h2>Se sei un commerciante</h2><p>Il blu è un valore medio, non il prezzo a cui <b>tu</b> puoi comprare. Parti dalla rivendita vera nella tua zona e torna indietro: lavori, IVA, giorni in piazzale, guadagno. Il <a href='/calcolo-margine-auto-usata'>calcolo del margine</a> ti dà l'offerta massima. Mostrare quel conto a chi vende, voce per voce, chiude più trattative di un listino.</p><p><a class='seo-cta' href='/auto-per-commercianti'>Trova auto da privati con Scovo</a></p>"
        + G["fonti"]([("Fleet Magazine: Eurotax, come funziona il listino, ottobre 2025", "https://www.fleetmagazine.com/eurotax-cose-e-come-funziona-il-listino-per-la-valutazione-auto-usata/"),
                      ("automobile.it: valutazione Eurotax", "https://www.automobile.it/magazine/acquisto-auto/valutazione-auto-eurotax-28381"),
                      ("Automoto.it: libro blu e libro giallo", "https://www.automoto.it/news/eurotax-auto-le-quotazioni-usato-di-macchine-e-suv-su-libro-blu-o-giallo.html"),
                      ("ACI: Osservatorio Prezzi PRA", "https://www.aci.it/servizi/osservatorio-prezzi-pra/"),
                      ("Cargratis: listini e quotazioni, dicembre 2026", "https://cargratis.com/p/guide/listini-quotazioni-auto-usate/"),
                      ("Euroconference: beni usati e regime del margine", "https://www.ecnews.it/fiscale/fisco-e-patrimonio/iva/commercio-beni-usati-regime-del-margine/")])
        + "<p class='sx-agg'>Aggiornato il 31 dicembre 2026. Scovo non è collegata a Eurotax e non pubblica le sue quotazioni.</p>",
        [("L'Eurotax è obbligatorio per il commerciante?", "No, è un riferimento. Il prezzo lo decidete voi, e nelle fonti lette niente obbliga a rispettarlo."),
         ("L'Eurotax tiene conto dei miei lavori recenti?", "Il listino parte da un valore medio. Tagliandi e gomme nuove vanno fatti pesare da te, con le fatture in mano."),
         ("Posso vendere sopra l'Eurotax Giallo?", "Sì, se trovi chi paga. Succede con auto rare, molto richieste o con pochissimi chilometri.")],
        G["app"]("Quanto resta al commerciante sull'auto usata", P), su=("Guide", "/guide"))
