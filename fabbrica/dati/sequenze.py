"""Le 120 sequenze della libreria (piano del titolare, 24/12). Ogni riga e' una ripresa del gestionale VERO con dati dimostrativi.
J(...) = conversazione con Jarvis: la scena sul palco la disegna il gestionale leggendo la risposta, quindi numeri e nomi stanno SOLO nella risposta.
S(...) = una sezione del gestionale usata a mano (tocchi, scorrimenti, scritture).   W(...) = un sito 3D dimostrativo.
Campi: (categoria, titolo, descrizione, parole per la ricerca, dove si vede meglio, durata)"""
CAT={1:"Jarvis — Intelligenza artificiale",2:"Deal Finder",3:"Analisi di mercato",4:"WhatsApp e messaggistica",5:"Telefonate e assistente vocale",6:"Gestione dello stock",7:"Social Media Manager",8:"Editing fotografico e video",9:"Agenda e organizzazione",10:"Officina",11:"Analisi danni e ricambi",12:"Pacchi, spedizioni e magazzino",13:"Documenti e amministrazione",14:"CRM e gestione commerciale",15:"Creazione di siti web",16:"Trasformazioni prima e dopo",17:"Siti automotive tridimensionali",18:"SEO e acquisizione clienti",19:"Automazioni dei siti web",20:"Siti web per attività differenti"}
Q=[]
NOMI={"Classe G":"g","TT":"tt","Mercedes SL":"sl","Tesla":"tesla","Q7":"q7","Tucson":"tucson","X1":"x1","Corolla":"corolla"}
VEDI="cerca_affari novita_ricerche auto_per_me dettaglio_auto".split()   # qui sotto la risposta compaiono le schede delle auto nominate, con foto
def J(cat,titolo,dom,risp,passi,chiavi,f="telefono",dur=9,sezione="oggi",**k):
    if passi in VEDI: k["auto"]=[v for n,v in sorted(NOMI.items(),key=lambda x:risp.find(x[0])) if n in risp]
    Q.append(dict(cat=cat,titolo=titolo,formato=f,durata=dur,chiavi=chiavi,tipo="jarvis",g=dict(formato=f,sezione=sezione,azioni=[dict(t=.6,jarvis=dict(domanda=dom,risposta=risp,passi=passi.split(),**k))])))
def S(cat,titolo,sezione,azioni,chiavi,f="telefono",dur=8,**k): Q.append(dict(cat=cat,titolo=titolo,formato=f,durata=dur,chiavi=chiavi,tipo="sezione",g=dict(formato=f,sezione=sezione,azioni=azioni,**k)))
def W(cat,titolo,sito,azioni,chiavi,f="computer",dur=8): Q.append(dict(cat=cat,titolo=titolo,formato=f,durata=dur,chiavi=chiavi,tipo="sito",sito=sito,g=dict(formato=f,azioni=azioni)))
sc=lambda t,px,d=1.6:dict(t=t,scorri=px,d=d)
# 01 Jarvis
J(1,"Attivazione della sfera Jarvis","Jarvis, ci sei?","Buongiorno Marco. Sono qui: dimmi cosa ti serve.","riepilogo","sfera accende sveglia inizio")
J(1,"Conversazione con la voce","Com'è messa la giornata?","Oggi hai 4 appuntamenti, 2 auto pronte da consegnare e 3 ricambi da ordinare.","riepilogo","voce parla conversazione")
J(1,"Ascolta, ragiona ed esegue","Abbassa la V60 a 21.900","Fatto: Volvo V60 da 22.900 € a 21.900 €, aggiornata su tutti i portali.","cambia_prezzo","ascolta pensa esegue prezzo",ascolta=1.4,pensa=1.1)
J(1,"Apre più strumenti insieme","Cosa mi sono perso stanotte?","Stanotte: 3 richieste nuove, 2 risposte dai commercianti e 1 ricambio arrivato.","cosa_mi_sono_perso","strumenti notte riepilogo","computer")
J(1,"Presenta i risultati sullo schermo","Come sta andando dicembre?","A dicembre hai venduto 6 auto: ricavi 97.400 €, margine 11.850 €.","riepilogo","risultati numeri schermo","computer")
J(1,"Tutto il gestionale con la voce","Pubblica la Corolla e avvisa chi la cercava","Fatto: Toyota Corolla Hybrid pubblicata su AutoScout24, Subito, Automobile.it e mini-sito.","pubblica_auto","voce gestionale pubblica","computer")
# 02 Deal Finder
J(2,"Scansione di migliaia di annunci","Cerca una Tucson sotto i 15.000","Ho controllato gli annunci: 3 occasioni. La migliore è una Hyundai Tucson a Monza a 14.500 €, 1.900 € sotto la stima.","cerca_affari","annunci scansione tucson")
J(2,"Ricerca di auto su richiesta","Cercami una Classe G entro 45.000","Trovata: Mercedes Classe G 500 a 41.990 €, 118.000 km, 3.000 € sotto la stima.","cerca_affari","ricerca richiesta classe g","computer")
J(2,"Nuove opportunità","Novità dalle mie ricerche?","2 novità: Tesla Model 3 a 21.900 € e Audi TT a 14.900 €, tutte e due sotto la stima.","novita_ricerche","novita opportunita ricerche")
J(2,"Apertura della scheda auto","Fammi vedere la Audi TT","Audi TT Roadster del 2015, 96.000 km, 14.900 €. Margine stimato 2.100 €.","dettaglio_auto","scheda dettaglio tt")
J(2,"Filtri automatici","Solo privati, sotto i 100.000 km","Salvata: privati, meno di 100.000 km, entro 50 km. Ti avviso appena esce qualcosa.","salva_caccia","filtri privati km")
J(2,"Avviso immediato di un affare","Avvisami se esce una Q7","Fatto: appena esce una Audi Q7 sotto la stima ti avviso subito.","avvisami_auto","avviso notifica affare q7")
# 03 Mercato
J(3,"Confronto tra auto simili","Quanto vale la mia BMW X1?","BMW X1: 38 annunci uguali in zona, prezzo medio 20.300 €. La tua è a 19.800 €.","dettaglio_auto","confronto simili prezzo","computer")
S(3,"Andamento dei prezzi","prezzi",[sc(1.2,320),sc(4.2,360)],"grafici andamento prezzi zona")
J(3,"Margine potenziale","Quanto guadagno sulla Tucson?","Hyundai Tucson: acquisto 14.500 €, spese 600 €, vendita 16.900 €. Margine stimato 1.800 €.","dettaglio_auto","margine guadagno calcolo")
S(3,"Mercato in Germania","germania",[sc(1.4,360),sc(4.4,340)],"germania estero mappa","computer")
J(3,"Auto sotto prezzo","Le migliori occasioni di oggi?","3 occasioni oggi: Mercedes SL a 19.900 €, Audi TT a 14.900 € e Tesla Model 3 a 21.900 €.","auto_per_me","sotto prezzo occasioni")
J(3,"Prezzo di rivendita consigliato","A quanto rivendo la Mini?","Mini Countryman: è ferma da 74 giorni. Ti consiglio di passare da 16.900 € a 15.900 €.","piano_prezzi","prezzo consigliato rivendita")
# 04 Messaggi
S(4,"Tanti messaggi insieme","inbox",[sc(1.6,300),sc(4.2,-300,1.2)],"messaggi arrivano inbox")
J(4,"Risposta personalizzata al cliente","Rispondi a Giulia sulla Corolla","Mandato a Giulia: «Ciao Giulia, la Corolla è disponibile. Ti va di provarla domani alle 11?»","serie_whatsapp","risposta cliente whatsapp")
J(4,"Messaggio al venditore privato","Scrivi al proprietario della Tucson","Mandato: «Buongiorno, la Tucson è ancora disponibile? Posso vederla domani mattina.»","contatta_venditore","privato venditore primo messaggio")
J(4,"Trattativa sul prezzo","Proponi 13.900","Mandata la proposta: «Se la prendo subito, le andrebbe bene 13.900 €?»","proposta_acquisto","trattativa proposta prezzo")
J(4,"Foto e scheda dell'auto","Manda le foto della V60 a Marco Villa","Mandate a Marco Villa le 12 foto e la scheda della Volvo V60.","serie_whatsapp","foto scheda invio","computer")
J(4,"Appuntamento confermato","Fissa la visita per la Tucson","Appuntamento con il proprietario della Tucson: domani alle 15:00 a Monza. Te lo ricordo un'ora prima.","appuntamento_privato","conferma appuntamento privato")
# 05 Voce
J(5,"Jarvis ti chiama","Dimmi","Marco, è appena uscita una Mercedes SL a 19.900 €, 2.400 € sotto la stima. La contatto?","dettaglio_auto","chiamata jarvis avviso",ascolta=.8,pensa=.5)
S(5,"Il telefono si accende sulla scrivania","notifiche",[sc(2.2,220,1.8)],"telefono accende notifica scrivania")
J(5,"Conversazione in tempo reale","Chi mi ha chiamato oggi?","Oggi hanno chiamato in 3: Giulia Marini per la Corolla, Davide Sala per la BMW e Marco Villa per la V60.","cosa_mi_sono_perso","tempo reale voce chiamate")
J(5,"Una nuova opportunità a voce","Trovato qualcosa stanotte?","Sì: Audi Q7 a Bergamo a 21.500 €, 2.800 € sotto la stima. È di un privato.","novita_ricerche","notte opportunita voce")
S(5,"La telefonata diventa testo","assistente",[sc(1.6,320),sc(4.4,320)],"trascrizione telefonata testo")
J(5,"Dalla telefonata all'attività","Ricordami di richiamare Davide","Promemoria salvato: richiamare Davide Sala oggi alle 16:30.","promemoria_elenco","promemoria attivita richiamo")
# 06 Stock
J(6,"Una nuova auto in stock","Ho comprato la Tucson di Monza","Hyundai Tucson in stock: 14.500 € di acquisto, prezzo di vendita 16.900 €.","auto_comprata","inserimento nuova auto comprata")
S(6,"Tutto il parco auto","stock",[sc(1.0,420,2.),sc(4.2,460,2.)],"parco auto elenco stock")
J(6,"Auto ferme da troppo tempo","Quali auto sono ferme?","3 auto ferme da più di 60 giorni: la Mini Countryman è la più vecchia, 74 giorni.","controlla_stock","ferme giorni vecchie","computer")
S(6,"Prezzo cambiato con un tocco","stock",[sc(.5,260,1.),dict(t=2.,clic=".nx-auto [data-pg-apri=prezzo]"),dict(t=3.2,scrivi=[".pg-form input","14.400",.8])],"prezzo cambia tocco modifica")
J(6,"Portali aggiornati insieme","Dov'è pubblicata la V60?","La Volvo V60 è online su AutoScout24, Subito, Automobile.it, Autosupermarket e mini-sito.","dove_e_pubblicata","portali aggiornati insieme","computer")
J(6,"Venduta: tolta da ogni portale","Ho venduto la Corolla","Complimenti! Toyota Corolla Hybrid venduta a 17.800 €: tolta da tutti i portali.","vendi_auto","venduta rimozione portali")
# 07 Social
S(7,"La sezione Social di Skovo","social",[sc(1.4,320),sc(4.2,340)],"social sezione apertura")
S(7,"Gli account collegati","collegamenti",[sc(1.4,340),sc(4.4,320)],"account collega instagram tiktok","computer")
J(7,"Descrizioni scritte da sole","Scrivi l'annuncio della BMW","Ecco la descrizione: «BMW X1 del 2016, unico proprietario, tagliandi certificati, 98.000 km. Pronta per la prova.»","genera_descrizione","descrizione testo annuncio")
S(7,"Programmazione dei contenuti","planner",[sc(1.4,320),sc(4.2,320)],"planner programma contenuti","computer")
J(7,"Pubblicazione su più canali","Pubblica la Duster dappertutto","Pubblicata la Dacia Duster su AutoScout24, Subito, Facebook Marketplace, Automobile.it e Google.","prepara_e_pubblica","multicanale pubblica canali")
S(7,"Come vanno i post","social",[sc(1.0,620,2.4),sc(4.6,300)],"analisi performance post","computer")
# 08 Foto e video
J(8,"Foto prima e dopo","Migliora le foto della Tesla","Foto della Tesla Model 3 migliorate: 8 foto con luce e colori a posto.","migliora_foto","foto prima dopo luce")
J(8,"Sfondo tolto","Togli lo sfondo alla foto","Sfondo tolto: la foto della Audi TT è pronta.","migliora_foto_chat","sfondo rimosso ritaglio")
J(8,"L'auto nello showroom virtuale","Mettila in uno showroom","Fatto: Volvo V60 dentro lo showroom.","cambia_foto","showroom virtuale sfondo","computer")
J(8,"Luci e colori corretti","Sistema la foto della BMW","Foto della BMW X1 sistemata: più luce e colori veri.","migliora_foto","luci colori correzione","computer")
S(8,"Un Reel montato da solo","video",[sc(1.4,320),sc(4.2,320)],"reel montaggio video")
S(8,"Copertina e sottotitoli","video",[sc(.8,560,2.2),sc(4.6,240)],"sottotitoli copertina video","computer")
# 09 Agenda
J(9,"L'agenda si compila da sola","Metti Anna domani alle 9:30","Anna Bianchi in agenda: domani alle 09:30, freni anteriori.","pianifica_scheda","calendario compila")
S(9,"Gli appuntamenti in ordine","agenda",[sc(1.4,300),sc(4.2,320)],"appuntamenti ordine agenda")
J(9,"Un imprevisto, tutto si sposta","Marco è malato, sposta i lavori","I meccanici: Luca prende 2 lavori oggi, gli altri 2 passano a domani mattina.","agenda_meccanici","imprevisto sposta lavori","computer")
J(9,"Promemoria ai clienti","Chi ha la revisione in scadenza?","2 clienti con la scadenza vicina: Mario Rossi per la revisione e Anna Bianchi per il tagliando.","scadenze_clienti","promemoria revisione scadenza")
J(9,"La giornata pianificata","Quando sono libero domani?","I primi orari liberi: domani alle 10:30, alle 14:00 e alle 16:30.","primi_orari_liberi","pianifica orari liberi")
J(9,"Il riepilogo del mattino","Buongiorno Jarvis","Buongiorno Marco: 4 appuntamenti, 2 auto pronte, 3 occasioni nuove trovate stanotte.","riepilogo","mattino riepilogo buongiorno")
# 10 Officina
J(10,"Accettazione di un'auto","È arrivata la Panda di Mario Rossi","Aperta la scheda per la Fiat Panda di Mario Rossi: tagliando e filtro abitacolo.","apri_lavoro","accettazione arrivo auto")
S(10,"La scheda di lavorazione","officina",[sc(1.2,320),sc(4.2,340)],"scheda lavoro officina")
J(10,"I meccanici organizzati","Quanto lavoro c'è questa settimana?","L'officina: Marco ha 1 ora libera oggi, Luca è pieno fino a mercoledì.","carico_officina","meccanici carico ore","computer")
J(10,"Gli interventi in corso","A che punto sono i lavori?","7 lavori aperti: 2 pronti da consegnare, 1 aspetta i ricambi.","lavori","interventi stato lavori","computer")
J(10,"Lo stato della riparazione","La Golf è pronta","Volkswagen Golf di Anna Bianchi: lavoro pronto per la consegna.","cambia_stato_lavoro","stato pronto riparazione")
J(10,"Il cliente avvisato","Avvisa Anna che è pronta","Mandato ad Anna Bianchi: «La tua Golf è pronta, puoi ritirarla oggi dopo le 17.»","serie_whatsapp","avviso cliente pronta")
# 11 Danni e ricambi
J(11,"La foto del danno","Guarda questa foto","Dalla foto vedo il paraurti anteriore da sostituire e il faro sinistro rotto.","permuta_da_foto","foto danno paraurti")
J(11,"Il danno letto in 3D","Quanto costa sistemarla?","Preventivo per la Audi Q7: paraurti 320 €, faro 280 €, manodopera 180 €. Totale 780 €.","preventivo","scansione danno tre d","computer")
S(11,"I componenti separati","magazzino",[sc(1.2,340),sc(4.4,320)],"componenti esploso pezzi","computer")
J(11,"Ricambi compatibili","Che pastiglie monta la Golf?","Trovate in magazzino 2 pastiglie freno anteriori per la Golf, 52 € l'una.","magazzino","compatibili ricambi pastiglie")
J(11,"Fornitori e prezzi a confronto","Prepara l'ordine per la Golf","Ordine pronto per Ricambi Lombardi: 2 pastiglie freno anteriori e 6 filtri olio. Totale 131 €.","prepara_ordine","fornitori confronto ordine")
J(11,"Ordine confermato","Mandalo","Ordine mandato a Ricambi Lombardi: 2 pastiglie freno e 6 filtri olio.","invia_ordine","conferma invio ordine")
# 12 Magazzino
J(12,"Il pacco si apre","È arrivato il pacco di Frizioni Srl","Arrivato l'ordine di Frizioni Srl: 1 kit frizione Clio, già caricato in magazzino.","ordine_arrivato","pacco apre arrivo")
J(12,"Una spedizione in arrivo","Cosa arriva domani?","Domani arriva 1 kit frizione Clio da Frizioni Srl.","ricambi_in_arrivo","spedizione arrivo domani")
J(12,"I pezzi etichettati","Carica 4 filtri olio","Caricati 4 filtri olio, scaffale A1: adesso sono 5.","carica_ricambio","etichetta scaffale carico")
J(12,"Il corriere seguito passo passo","Dov'è il kit della Clio?","Il kit frizione della Clio arriva domani mattina.","data_arrivo_ricambi","corriere tracciamento","computer")
J(12,"Il ricambio arriva in officina","È arrivato tutto?","Arrivati 2 pezzi: le pastiglie della Golf ci sono, il kit frizione arriva domani.","ricambi_arrivati","ricambio officina arrivo")
S(12,"Le giacenze si aggiornano","magazzino",[sc(1.0,280),sc(3.8,360)],"giacenze scorte aggiornate")
# 13 Documenti
J(13,"Un preventivo in dieci secondi","Fai un preventivo per la Corsa di Sara","Preventivo per la Opel Corsa di Sara Conti: tagliando 210 €, freni 200 €. Totale 410 €.","preventivo","preventivo corsa")
J(13,"La fattura è fatta","Fattura il lavoro di Anna","Fattura 119/2026 per Anna Bianchi: 380 €. Mandata.","fattura_lavoro","fattura crea","computer")
J(13,"Il contratto compilato","Prepara i documenti della Corolla","Documenti della Toyota Corolla Hybrid pronti: contratto, passaggio e garanzia.","documenti_auto","contratto documenti passaggio")
S(13,"I documenti letti da soli","fatture",[sc(1.4,320),sc(4.4,320)],"scansione documenti lettura")
S(13,"Tutto nella scheda cliente","crm",[sc(1.4,320),sc(4.4,320)],"archivio scheda cliente","computer")
S(13,"Pagamenti e scadenze","conti",[sc(1.2,340),sc(4.2,360)],"pagamenti scadenze conti")
# 14 CRM
S(14,"Un nuovo contatto","crm",[sc(1.4,280),sc(4.2,300)],"contatto nuovo cliente")
S(14,"La scheda del cliente","crm",[sc(.8,520,2.2),sc(4.4,280)],"scheda cliente creazione")
J(14,"L'auto giusta per il cliente","Marini cerca un'ibrida entro 18.000","Per Giulia Marini c'è la Toyota Corolla Hybrid a 17.800 €, 42.000 km. È in salone.","dettaglio_auto","auto ideale cliente abbinamento")
J(14,"Clienti da richiamare","Chi devo richiamare?","3 clienti da richiamare: Davide Sala, Marco Villa e Sara Conti.","promemoria_elenco","ricontatto clienti")
J(14,"La permuta valutata","Mi danno una Panda in permuta","Fiat Panda 1.2 del 2017: ti propongo 5.200 € di permuta.","valuta_permuta","permuta trattativa valutazione")
J(14,"Vendita chiusa e chiavi consegnate","Consegna la Duster a Elena Riva","Dacia Duster venduta a Elena Riva a 13.900 €. Consegna domani alle 17:30.","vendi_auto","vendita chiavi consegna")
# 15-20 siti: demo con attivita' inventate (dati/siti.json)
T=[("auto","concessionaria"),("ristorante","ristorante"),("casa","agenzia immobiliare"),("edile","impresa edile"),("estetica","centro estetico"),("hotel","hotel")]
su=lambda a=700,b=900,c=800:[sc(.8,a,2.0),sc(3.2,b,2.0),sc(5.6,c,1.8)]
W(15,"Il sito nasce dalla pagina bianca","auto",su(500,700,700),"nasce bianca costruzione");W(15,"La homepage costruita in 3D","edile",su(),"homepage tre d costruisce");W(15,"Un design fatto su misura","estetica",su(),"design personalizzato stile");W(15,"Foto e testi al loro posto","ristorante",su(),"foto contenuti testi");W(15,"Le pagine interne","casa",su(1200,900,900),"sezioni interne pagine");W(15,"Il sito è online","hotel",su(400,600,600),"online pubblicato","telefono")
W(16,"Il vecchio sito va in frantumi","edile",su(300,500,900),"vecchio frantuma");W(16,"Le sezioni ricostruite","casa",su(900,900,900),"ricostruzione sezioni");W(16,"Prima e dopo a confronto","estetica",su(600,600,600),"confronto slider");W(16,"Cambia con un gesto","hotel",su(800,700,700),"gesto mano","telefono");W(16,"Da sito economico a sito premium","ristorante",su(700,1000,900),"premium economico");W(16,"Il proprietario lo vede la prima volta","auto",su(500,900,900),"reazione proprietario","telefono")
W(17,"L'auto esce dal monitor","auto",su(300,500,700),"esce monitor");W(17,"L'auto gira mentre scorri","auto",su(900,900,900),"ruota scroll","telefono");W(17,"L'auto attraversa la homepage","auto",su(1100,700,700),"attraversa homepage");W(17,"Il configuratore 3D","auto",su(1600,300,300),"configuratore");W(17,"La vernice cambia colore","auto",su(1700,200,200),"vernice colore cambio","telefono");W(17,"Lo showroom si visita dal sito","auto",su(2000,500,500),"showroom virtuale")
W(18,"Ti cercano su Google","casa",su(400,500,500),"google ricerca","telefono");W(18,"Il sito compare nei risultati","ristorante",su(400,500,500),"risultati google");W(18,"Le parole che portano clienti","estetica",su(700,700,700),"parole chiave");W(18,"Le visite crescono","hotel",su(900,700,700),"visite crescita");W(18,"Il modulo compilato","edile",su(2400,900,500),"modulo contatto","telefono");W(18,"Arriva la richiesta","auto",su(2600,700,400),"richiesta commerciale","telefono")
W(19,"Prenotazione automatica","ristorante",su(2000,700,500),"prenotazione tavolo","telefono");W(19,"Dal sito a WhatsApp","estetica",su(1800,700,500),"whatsapp collegamento","telefono");W(19,"L'assistente dentro il sito","casa",su(1500,700,500),"assistente ai sito");W(19,"Il catalogo si aggiorna da solo","auto",su(1300,900,500),"catalogo aggiorna");W(19,"Sito e gestionale insieme","auto",su(1500,900,500),"sincronizza gestionale","telefono");W(19,"Ordini e richieste gestiti","hotel",su(1700,700,500),"ordini richieste")
for i,(s,n) in enumerate(T):
    W(20,f"Il sito per {'la' if s in('auto','casa','edile') else 'il' if s in('ristorante','estetica') else 'l’'}{' ' if s!='hotel' else ''}{n}",s,su(700+60*i,900,900),"sito "+n,"computer" if i%2==0 else "telefono")
# azioni particolari dei siti
def _az(cat,n,az,prima=None,sito=None):
    q=[q for q in Q if q['cat']==cat][n-1];q['g']['azioni']=az
    if prima: q['g']['prima']=prima
    if sito: q['sito']=sito
_giu=lambda k:f"scrollTo(0,innerHeight*{k})"
_col=lambda t0:[dict(t=t0+i*1.35,clic=f'.col button:nth-child({c})') for i,c in enumerate((2,3,4,1))]
_mod=lambda a,b,c:[dict(t=.5,scrivi=['#n',a,.9]),dict(t=2.0,scrivi=['#a',b,.9]),dict(t=3.5,scrivi=['#q',c,.8]),dict(t=5.0,clic='#ok')]
_m="document.querySelector('.m').scrollIntoView()"
_l="document.querySelector('.l').scrollIntoView()"
_az(16,1,[dict(t=1.7,js='frantuma()'),sc(4.6,520,2.2)],None,'edile+vecchio');_az(16,2,[dict(t=1.1,js='frantuma()'),sc(3.6,630,1.8),sc(5.8,630,1.6)],None,'casa+vecchio');_az(16,3,[dict(t=1.2,js='cursore()'),sc(5.4,500,1.8)],None,'estetica+vecchio');_az(16,4,[dict(t=1.4,js='cursore()'),sc(5.2,700,1.8)],None,'hotel+vecchio');_az(16,5,[dict(t=1.3,js='frantuma()'),sc(3.8,630,1.6),sc(5.9,630,1.6)],None,'ristorante+vecchio');_az(16,6,[dict(t=1.6,js='cursore()'),sc(5.4,844,1.8)],None,'auto+vecchio')
_az(17,1,[sc(.6,630,2.6),sc(3.8,630,2.6)]);_az(17,2,[sc(.5,844,3.),sc(4.2,844,2.6)]);_az(17,3,[sc(.3,1260,4.6),sc(5.4,-630,2.)]);_az(17,4,_col(.8),_giu(2));_az(17,5,_col(.6),_giu(2));_az(17,6,[sc(.8,500,2.),sc(3.4,420,2.)],_giu(2.6))
_az(18,5,_mod('Mario Rossi','Ristrutturare il bagno','Monza'),_m);_az(18,6,_mod('Giulia Marini','Audi TT Roadster','Sabato mattina'),_m);_az(19,1,_mod('Elena Riva','4 persone','Venerdì sera'),_m);_az(19,2,_mod('Anna Bianchi','Viso luminoso','Giovedì alle 11'),_m);_az(19,3,_mod('Paolo Greco','Villa con piscina','Domenica'),_m);_az(19,4,[sc(1.,300,1.8),sc(3.6,260,1.8)],_l);_az(19,5,[sc(.8,420,2.),sc(3.4,460,2.)],_l);_az(19,6,_mod('Sara Conti','12 gennaio','2 persone'),_m)
import re,unicodedata
def sigla(t): return re.sub(r'[^a-z0-9]+','_',unicodedata.normalize('NFKD',t.lower()).encode('ascii','ignore').decode()).strip('_')[:44].strip('_')
_n={}
for q in Q: _n[q['cat']]=_n.get(q['cat'],0)+1;q['id']=f"{q['cat']:02d}_{_n[q['cat']]}_{sigla(q['titolo'])}"
assert len(Q)==120 and all(v==6 for v in _n.values()),(len(Q),_n)
# varianti fatte dalla vetrina (modifica, duplica, genera variante): stesso formato, si aggiungono o sostituiscono
import os as _o,json as _j
_f=_o.path.join(_o.path.dirname(_o.path.abspath(__file__)),'varianti.json')
if _o.path.exists(_f):
    for v in _j.load(open(_f)): Q[:]=[q for q in Q if q['id']!=v['id']]+[v]
