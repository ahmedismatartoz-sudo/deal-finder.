"""Pagine del 2/1/2027, giro delle 8:42. Si chiama da genera.main(): G sono le funzioni di genera.py."""
import json
from genera_2912 import VG, GR
from genera_3012 import tabw, area
from genera_0101_pom import EUR

AGG = "<p class='sx-agg'>Aggiornato il 2 gennaio 2027. Informazioni generali, non un parere legale.</p>"


def genera(G):
    tecnico(G)
    messaggi(G)
    incentivi(G)
    contanti(G)


def tecnico(G):
    import genera_cyber as C
    P = "cybersicurezza/falso-tecnico-accesso-remoto"
    S = {"a": ["Stacca subito il computer dalla rete: cavo e Wi-Fi. Non basta chiudere la finestra.", "Non spegnerlo e non cancellare nulla: le tracce servono.", "Chiudi la telefonata. Se richiama, non rispondere.", "Da un altro dispositivo cambia la password della posta ed esci da tutte le sessioni.", "Avvisa chi segue i computer dell'azienda: bisogna controllare anche gli altri."],
         "b": ["Stacca il computer dalla rete, anche se la sessione è chiusa: può essere rimasto un programma.", "Scrivi ora di inizio e fine, nome usato, numero o profilo, programmi installati.", "Da un altro dispositivo cambia le password usate o salvate su quel computer, posta per prima.", "Fai esaminare il computer. Poi si tolgono i programmi e, nel dubbio, si reinstalla.", "Controlla la rete e gli accessi dei giorni dopo, non solo quel computer."],
         "c": ["Chiama la banca al numero che hai sul contratto o sulla carta. Mai a quello dato dal tecnico.", "Chiedi di bloccare carte e accesso online, e di fermare i bonifici in uscita.", "Stacca il computer dalla rete.", "Salva ricevute, numero di telefono, email e chat.", "Fai denuncia e chiedi alla banca come contestare il pagamento."],
         "d": ["Se non hai installato nulla e non hai dato codici, di solito non c'è danno.", "Blocca il contatto e salva una schermata.", "Avvisa i colleghi: spesso provano con più persone della stessa azienda.", "Se hai detto una password a voce, cambiala adesso.", "Se prima ti era arrivata una pioggia di email, dillo a chi segue i computer."]}
    js = ("<script>(function(){var g=" + VG + ",S=" + json.dumps(S, ensure_ascii=False) + """;function c(){var l=g("l");l.textContent="";S[g("s").value].forEach(function(t){var i=document.createElement("li");i.textContent=t;l.appendChild(i)})}g("s").addEventListener("change",c);""" + G["COPIA"] + "c()})()</script>")
    regola = """ASSISTENZA A DISTANZA: LA NOSTRA REGOLA

1. L'assistenza la chiamiamo noi. Chi ci chiama per primo non entra nei computer.
2. Numero da chiamare: [numero del tecnico o del fornitore]
3. Referente interno: [nome e telefono]
4. Il programma che usiamo per l'assistenza è: [nome]. Altri programmi non si installano.
5. Chi riceve una richiesta chiude, poi richiama il numero del punto 2 e chiede se è vera.
6. Nessun tecnico ha bisogno di password, codici SMS o accesso alla banca.
7. Durante l'assistenza si resta davanti allo schermo e si chiudono posta e home banking.
8. Hai già detto di sì? Stacca la rete e avvisa [nome]. Nessuno verrà rimproverato.

Data: [data]     Responsabile: [nome]"""
    G["pagina"](P, "Falso tecnico al telefono: gli hai dato accesso al PC? · Scovo", "Falso tecnico al computer: cosa fare se gli hai dato accesso",
        "Un finto tecnico Microsoft o del tuo fornitore è entrato nel computer? Scegli il tuo caso, segui i passi giusti e copia la regola da dare ai colleghi.",
        "<p>Se un finto tecnico è collegato adesso, <b>stacca cavo di rete e Wi-Fi</b>. Poi, da un altro dispositivo, cambia la password della posta e chiama la banca se era aperta. Chiudere la telefonata non basta: può aver lasciato un programma per rientrare.</p>" + C.TEL
        + "<h2>A che punto sei?</h2><form class='sx-calc' id='c' onsubmit='return false'><label>Scegli il tuo caso<select id='s'><option value='a'>È collegato in questo momento</option><option value='b'>È entrato, ora ha chiuso</option><option value='c'>Ho pagato o aperto la banca</option><option value='d'>Ho solo parlato o risposto in chat</option></select></label><div class='sx-out' aria-live='polite'><span>Fai questo, in ordine</span><ol id='l' style='margin:10px 0 0'>" + "".join(f"<li>{x}</li>" for x in S["a"]) + "</ol></div></form>"
        + "<h2>Come riconoscerlo in dieci secondi</h2>" + tabw(["Ti dice", "La realtà"], [
            ("\"Sono di Microsoft, il PC ha un virus\"", "Microsoft scrive che non fa chiamate non richieste per offrire assistenza"),
            ("Una finestra blocca lo schermo e dà un numero", "gli avvisi di Microsoft non contengono <b>mai</b> un numero di telefono"),
            ("\"Paghi con buoni regalo o criptovaluta\"", "Microsoft non lo chiede mai"),
            ("\"Sono dell'IT, ti scrivo su Teams\"", "guarda se il profilo è segnato come esterno"),
            ("\"Installi questo, ci metto un minuto\"", "richiama tu il tuo tecnico, al numero che hai già")])
        + "<p>Se una finestra blocca il browser non chiamare il numero. Chiudila con Alt+F4 o riavvia il computer: di solito è solo una pagina web.</p>"
        "<h2>La versione fatta per le aziende</h2><p>Oggi il falso tecnico arriva anche nelle chat di lavoro. I ricercatori di Arctic Wolf hanno contato <b>più di 400 incidenti</b> con falsi tecnici su Microsoft Teams. Lo schema che raccontano è questo:</p><ol><li>La tua casella si riempie di centinaia di iscrizioni e newsletter mai chieste</li><li>Poco dopo ti scrive o ti chiama \"il supporto\", che sa già del problema</li><li>Ti chiede di aprire un programma di assistenza a distanza</li></ol><p>La pioggia di email non è un guasto: è la scusa. <b>Se succede, aspettati la telefonata</b> e avvisa subito i colleghi.</p>"
        "<h2>Il programma usato può essere legittimo</h2><p>Assistenza rapida di Windows, AnyDesk, TeamViewer e simili sono programmi veri, usati ogni giorno da tecnici veri. Per questo l'antivirus può non dire niente. Il problema non è il programma: è <b>chi c'è dall'altra parte</b>.</p>"
        "<h2>Perché non basta disinstallare</h2><p>Chi è entrato può aver copiato file, letto le password salvate o aggiunto un secondo programma. In azienda il nostro ordine è: isola, annota, fai esaminare, poi pulisci. Se cancelli prima, nessuno saprà dirti cosa è uscito. Microsoft consiglia di valutare il ripristino completo del computer se il truffatore ha avuto accesso.</p>"
        "<p>Password salvate nel browser? Segui <a href='/cybersicurezza/password-aziendali-rubate-infostealer'>l'ordine per chiudere gli accessi</a>. È partito un bonifico? Contano le <a href='/cybersicurezza/iban-cambiato-truffa-bonifico'>prime 24 ore</a>.</p>"
        "<h2>La regola da dare ai colleghi</h2><p>Basta un foglio. Compila le parti tra parentesi, stampalo e mettilo vicino ai telefoni.</p><form class='sx-calc' onsubmit='return false'>" + area(G, 20, "Regola pronta", regola) + "</form>" + js
        + "<h2>Cosa far impostare a chi segue i computer</h2><ul><li><b>Teams:</b> chat esterne solo con i domini delle aziende con cui lavori</li><li><b>Assistenza rapida:</b> solo a chi deve usarla, tolta dagli altri computer</li><li><b>Programmi remoti:</b> uno solo autorizzato, gli altri bloccati</li><li><b>Utenti normali</b> senza diritti di amministratore</li><li><b>Backup staccato dalla rete:</b> ecco la <a href='/cybersicurezza/backup-aziendale-regola-3-2-1'>regola 3-2-1</a></li></ul>"
        "<h2>Denuncia e Garante</h2><p>Per la denuncia prepara numero, orari, schermate e ricevute: c'è un <a href='/cybersicurezza/denuncia-polizia-postale-azienda'>testo pronto</a>. Se sul computer c'erano dati di clienti o dipendenti, valuta la notifica al Garante: di norma entro <a href='/cybersicurezza/data-breach-72-ore'>72 ore</a> da quando lo sai, salvo rischio improbabile per le persone.</p>"
        "<p>Attento alla seconda truffa: qualcuno può richiamarti e offrirsi di recuperare i soldi, in cambio di un anticipo. Non pagare.</p>"
        + G["fonti"]([("Microsoft: proteggersi dalle truffe del supporto tecnico", "https://support.microsoft.com/it-it/office/protect-yourself-from-tech-support-scams"),
                      ("Microsoft Learn: truffe di supporto tecnico", "https://learn.microsoft.com/it-it/defender-endpoint/malware/support-scams?view=o365-worldwide"),
                      ("Cybersecurity360: i falsi tecnici su Teams, ottobre 2026", "https://www.cybersecurity360.it/nuove-minacce/microsoft-teams-sotto-attacco-falsi-tecnici-it-sfruttano-le-chat-esterne-per-violare-le-aziende/"),
                      ("Libero Tecnologia: l'avviso della Polizia Postale sui falsi centri assistenza", "https://www.libero.it/tecnologia/allarme-della-polizia-attenzione-alla-truffa-dei-falsi-centri-assiste-25946"),
                      C.F_GAR]) + AGG,
        [("Microsoft può chiamarmi per un virus?", "No. Microsoft scrive che non effettua chiamate non richieste per offrire supporto tecnico o chiedere dati personali o finanziari."),
         ("Ho chiuso la sessione: sono al sicuro?", "Non è detto. Può essere rimasto un programma per rientrare. Stacca il computer dalla rete e fallo controllare prima di usarlo ancora."),
         ("Devo disinstallare AnyDesk o TeamViewer?", "Se non li usi, sì, ma in azienda prima fai esaminare il computer. Se li usi con il tuo tecnico, restano programmi validi: conta chi si collega.")],
        G["app"]("Falso tecnico: i passi da fare", P), su=C.SU)


def messaggi(G):
    P = "calcolo-costo-messaggi-whatsapp"
    js = ("<script>(function(){var g=" + VG + """,v=function(i){var x=parseFloat(g(i).value);return x>0?Math.floor(x):0},f=function(c){var s=(c/100).toFixed(2).split(".");return s[0].replace(/\\B(?=(\\d{3})+$)/g,".")+","+s[1]+" €"};function c(){var r=Math.max(0,v("r")-1000),a=Math.round(r*2.48),u=Math.round(v("u")*2.48),m=Math.round(v("m")*6.58);g("a").textContent=f(a);g("b").textContent=f(u);g("d").textContent=f(m);g("tot").textContent=f(a+u+m);g("n").textContent=r?"Risposte oltre la soglia gratuita: "+r+".":"Le risposte stanno tutte nelle 1.000 gratuite."}["r","u","m"].forEach(function(i){g(i).addEventListener("input",c)});c()})()</script>""")
    G["pagina"](P, "Quanto costano i messaggi WhatsApp: calcolo 2027 · Scovo", "Quanto costano i messaggi WhatsApp per un'azienda",
        "Calcola la spesa per i messaggi WhatsApp con API: risposte ai clienti, avvisi e promozioni. Tariffe Italia e 1.000 risposte gratuite al mese comprese.",
        "<p>Con l'<b>app</b> WhatsApp Business scrivere ai clienti è gratis. Con l'<b>API</b>, che serve per collegare un gestionale o un assistente AI, le prime <b>1.000 risposte al mese</b> sono gratuite. Poi ogni risposta costa circa 2,5 centesimi e ogni promozione circa 6,6, IVA esclusa.</p>"
        "<h2>Calcola la tua spesa</h2><form class='sx-calc' id='c' onsubmit='return false'><div class='sx-due'><label>Risposte ai clienti al mese<input id='r' type='number' min='0' step='50' value='1500' inputmode='numeric'></label><label>Avvisi e promemoria al mese<input id='u' type='number' min='0' step='10' value='200' inputmode='numeric'></label><label>Messaggi promozionali al mese<input id='m' type='number' min='0' step='10' value='300' inputmode='numeric'></label></div>"
        f"<div class='sx-out' aria-live='polite'><span>Costo dei messaggi al mese, IVA esclusa</span><b class='sx-tot' id='tot' {GR}>37,10 €</b><dl><dt>Risposte</dt><dd id='a'>12,40 €</dd><dt>Avvisi e promemoria</dt><dd id='b'>4,96 €</dd><dt>Promozioni</dt><dd id='d'>19,74 €</dd></dl><p id='n' style='margin:10px 0 0'>Risposte oltre la soglia gratuita: 500.</p></div><noscript><p>Senza JavaScript: (risposte − 1.000) × 0,0248 + avvisi × 0,0248 + promozioni × 0,0658.</p></noscript></form>" + js
        + "<p class='sx-agg'>Vale per un solo numero aziendale, verso numeri italiani. È il costo dei soli messaggi: il canone del programma si aggiunge. Conta i messaggi che mandi tu: quelli dei clienti non si pagano.</p>"
        "<h2>Le tariffe per l'Italia</h2>" + tabw(["Tipo", "A messaggio", "Esempio"], [
            ("<b>Risposta</b>", "gratis fino a 1.000 al mese, poi 0,0248 €", "\"Sì, è disponibile. Passa domani?\""),
            ("<b>Avviso</b>", "0,0248 €", "\"Le ricordiamo la visita di domani\""),
            ("<b>Codice di accesso</b>", "0,0248 €", "\"Il tuo codice è…\""),
            ("<b>Promozione</b>", "0,0658 €", "\"Sono arrivate tre station wagon\"")])
        + "<p class='sx-agg'>Listino Meta riportato da quattro guide diverse, che coincidono. L'ultima verifica è del 16 dicembre 2026 e per l'Italia non indica cambi da gennaio 2027. Non abbiamo letto il listino sul sito di Meta: controllalo prima di decidere.</p>"
        "<h2>Cosa è cambiato a ottobre 2026</h2><ul><li>Le risposte oltre le 1.000 al mese <b>si pagano</b>: fino a settembre erano gratis</li><li>Gli avvisi mandati mentre la conversazione è aperta si pagano dal primo. Prima erano gratis</li><li>La finestra delle 24 ore è rimasta: dopo l'ultimo messaggio del cliente hai un giorno per scrivere liberamente</li></ul><p>Molte guide online sono ferme a prima. Se leggi \"risposte sempre gratis\", è una guida vecchia.</p>"
        "<h2>Quanto consuma un autosalone</h2><p>Fai il conto sui messaggi, non sui clienti. Una chat con cinque risposte vale cinque messaggi.</p>" + tabw(["Chat al mese", "Risposte (5 per chat)", "Costo"], [
            ("100", "500", "0 €"), ("200", "1.000", "0 €"), ("400", "2.000", "24,80 €"), ("800", "4.000", "74,40 €")])
        + "<p>Cinque risposte per chat è un'ipotesi nostra: apri dieci conversazioni e conta le tue. Un assistente che spezza ogni frase in tre messaggi ti fa pagare il triplo. Chiedi che scriva <b>un messaggio solo, completo</b>.</p>"
        "<h2>Le promozioni: il conto vero</h2><p>Mandare un'offerta a 500 contatti costa 32,90 €. Sembra poco, ma serve il consenso di ognuno, e chi si sente disturbato ti blocca. Meglio scrivere ai 20 che cercavano proprio quel modello: 1,32 €.</p>"
        "<h2>Quando è tutto gratis</h2><ul><li>Usi l'app dal telefono e rispondi a mano</li><li>Il cliente arriva da un'inserzione che apre WhatsApp: per un periodo i messaggi non si pagano. Le guide indicano 72 ore o fino a 7 giorni. Fai i conti su 72 ore</li><li>Resti sotto le 1.000 risposte</li></ul>"
        "<h2>Le altre voci in bolletta</h2><ol><li><b>Il canone</b> di chi ti dà il programma</li><li><b>Un rincaro sui messaggi.</b> Alcuni rivenditori lo applicano: una guida ha trovato un listino del 10% più alto di quello di Meta</li><li><b>L'AI.</b> Le risposte scritte da un assistente di terze parti contano come risposte normali. L'agente AI di Meta ha invece un prezzo suo</li></ol>"
        "<h2>Cinque domande al fornitore</h2><ol><li>I messaggi li pago a Meta o a voi?</li><li>Aggiungete qualcosa al prezzo di Meta? Scrivetemi quanto</li><li>Vedo ogni mese quanti messaggi ho usato, divisi per tipo?</li><li>Posso mettere un tetto di spesa?</li><li>Senza carta collegata, cosa succede dopo la risposta numero 1.000?</li></ol><p>Sull'ultima: due guide scrivono che senza un metodo di pagamento Meta <b>smette di consegnare</b> le risposte oltre la soglia. Il cliente non riceve nulla. Collegalo prima.</p>"
        "<h2>App o API?</h2><p>Rispondi da solo e hai poche chat al giorno? Resta sull'app e usa i <a href='/guide/whatsapp-autosalone'>messaggi pronti</a>. L'API ha senso se perdi clienti la sera o se rispondete in più persone. Il conto completo, telefono compreso, è in <a href='/calcolo-costo-assistente-ai-autosalone'>quanto costa un assistente AI</a>. Cosa è permesso fare lo trovi nelle <a href='/guide/chatbot-ai-whatsapp-regole'>regole di WhatsApp per i chatbot</a>.</p><p><a class='seo-cta' href='/assistente-ai-concessionarie'>Guarda l'assistente AI per autosaloni</a></p>"
        + G["fonti"]([("Velto: costi e fatturazione di WhatsApp API, dicembre 2026", "https://www.velto.it/blog/pricing-fatturazione-whatsapp-business-api"),
                      ("MessageMind: prezzi API, dicembre 2026", "https://messagemind.ai/it/blog/whatsapp-business-api-pricing"),
                      ("Webnovation: quanto costa WhatsApp Business, novembre 2026", "https://www.webnovation.it/blog/quanto-costa-whatsapp-business"),
                      ("Humassistant: tariffe Meta, ottobre 2026", "https://humassistant.com/it/blog/quanto-costa-inviare-messaggi-whatsapp-automatici-meta/")])
        + "<p class='sx-agg'>Aggiornato il 2 gennaio 2027.</p>",
        [("WhatsApp Business è gratis?", "L'app sì. L'API no: sono gratuite le prime 1.000 risposte al mese per numero, poi si paga a messaggio."),
         ("I messaggi che ricevo si pagano?", "No, quelli scritti dai clienti non hanno costo. Si pagano alcuni di quelli che mandi tu."),
         ("Le risposte di un assistente AI costano di più?", "Con un assistente di terze parti no: contano come risposte normali. Si aggiunge il canone del servizio.")],
        G["app"]("Calcolo costo messaggi WhatsApp", P), su=("Assistente AI", "/assistente-ai-concessionarie"))


def incentivi(G):
    P = "guide/incentivi-auto-2027-vendere-o-aspettare"
    js = ("<script>(function(){var g=" + VG + ",f=" + EUR + """,v=function(i){var x=parseFloat(g(i).value);return x>0?x:0};function c(){var q=["i","k","w","z"],ok=q.every(function(x){return g(x).value=="s"}),s=v("p")*v("d")/100*v("t")/12+v("s")*v("t")/12;g("r").textContent=f(s);g("tot").textContent=ok?"Fermati: puoi avere i requisiti":"Non c'è un bonus da aspettare";g("n").textContent=ok?"Il noleggio sociale chiede di rottamare l'auto. Se la vendi prima, rischi di perdere il requisito.":"Per il noleggio sociale servono tutti e quattro i sì. Se vuoi vendere, ogni mese in più ha un costo."}["i","k","w","z","p","d","s","t"].forEach(function(i){g(i).addEventListener("input",c);g(i).addEventListener("change",c)});c()})()</script>""")
    sn = lambda i, t, no=True: f"<label>{t}<select id='{i}'><option value='n'{' selected' if no else ''}>No</option><option value='s'{'' if no else ' selected'}>Sì</option></select></label>"
    G["pagina"](P, "Incentivi auto 2027: vendere ora o aspettare? · Scovo", "Incentivi auto 2027: vendo adesso o aspetto?",
        "Nel 2027 non c'è un bonus statale per i privati che comprano un'auto. Controlla se hai i requisiti per il noleggio a 100 € e quanto ti costa aspettare.",
        "<p>Al 2 gennaio 2027 <b>non esiste un incentivo statale per i privati che comprano un'auto</b>, né nuova né usata. Se volevi vendere la tua, non c'è un bonus da aspettare. L'eccezione è il noleggio sociale a 100 € al mese: se puoi averlo, non vendere prima di aver letto qui.</p>"
        "<h2>Vendere o aspettare: controlla il tuo caso</h2><form class='sx-calc' id='c' onsubmit='return false'><div class='sx-due'>" + sn("i", "Il tuo ISEE è sotto 30.000 €?") + sn("k", "La tua auto è Euro 4 o più vecchia?") + sn("w", "È tua da almeno 12 mesi?", False) + sn("z", "Accetti un'auto a noleggio per 3 anni?")
        + "<label>Quanto vale oggi la tua auto (€)<input id='p' type='number' min='0' step='100' value='5000' inputmode='numeric'></label><label>Quanto perde in un anno (%)<input id='d' type='number' min='0' max='100' step='1' value='12' inputmode='decimal'></label><label>Assicurazione e bollo in un anno (€)<input id='s' type='number' min='0' step='50' value='600' inputmode='numeric'></label><label>Mesi che aspetteresti<input id='t' type='number' min='0' max='60' step='1' value='6' inputmode='numeric'></label></div>"
        f"<div class='sx-out' aria-live='polite'><span>Risultato</span><b class='sx-tot' id='tot' {GR}>Non c'è un bonus da aspettare</b><dl><dt>Quanto ti costa aspettare</dt><dd id='r'>600 €</dd></dl><p id='n' style='margin:10px 0 0'>Per il noleggio sociale servono tutti e quattro i sì. Se vuoi vendere, ogni mese in più ha un costo.</p></div><noscript><p>Senza JavaScript: (valore × perdita annua + spese annue) ÷ 12 × mesi.</p></noscript></form>" + js
        + "<p class='sx-agg'>I numeri iniziali sono un esempio. Il costo conta solo se l'auto resta ferma o puoi farne a meno: se la usi ogni giorno, l'assicurazione la pagheresti comunque. Per la perdita di valore usa il <a href='/calcolo-svalutazione-auto'>calcolo della svalutazione</a>.</p>"
        "<h2>Cosa c'è davvero nel 2027</h2>" + tabw(["Misura", "Per un privato", "Stato al 2 gennaio"], [
            ("Bonus statale per comprare un'auto", "no", "non previsto dalla legge di bilancio"),
            ("Noleggio sociale a 100 €", "sì, con ISEE sotto 30.000 €", "domande <b>non ancora aperte</b>"),
            ("Bando Lombardia per le auto", "no: imprese e terzo settore", "dal 2 marzo al 31 agosto"),
            ("Bando Lombardia moto elettriche", "sì, ma solo due ruote ed e-cargo", "aperto dal 10 dicembre 2026"),
            ("Bando Piemonte", "no: solo imprese", "fino al 30 aprile"),
            ("Bollo", "esenzione per molte auto fino a 80 kW", "<a href='/guide/esenzione-bollo-auto-2027'>controlla la tua</a>")])
        + "<p>In Lombardia il bonus per la moto elettrica sale a <b>2.500 €</b> se rottami un'auto fino a Euro 5. Serve solo a chi vuole davvero passare alle due ruote.</p>"
        "<h2>Il 22 gennaio cambia qualcosa?</h2><p>Quel giorno al Ministero si riunisce il tavolo dell'auto. Secondo BusinessOnline si parla di aiuti alle <b>aziende</b>, del piano di Stellantis e delle richieste all'Europa. Nessun bonus per chi compra è all'ordine del giorno. SicurAuto scrive che le premesse \"non fanno pensare a un ritorno dei bonus\". Se cambia qualcosa, aggiorniamo questa pagina.</p>"
        "<h2>Noleggio sociale: le regole finora</h2><ul><li><b>Canone:</b> 100 € al mese, IVA inclusa, per 36 mesi. In tutto 3.600 €</li><li><b>Chilometri:</b> 12.000 l'anno</li><li><b>Requisiti:</b> ISEE sotto 30.000 € e rottamazione di un'auto fino a Euro 4, tua da almeno 12 mesi. Può essere anche di un familiare convivente, secondo Fisco e Tasse</li><li><b>Auto:</b> nuova, almeno Euro 6</li><li><b>Quante:</b> circa 3.000. La stima più recente è di 3.250</li><li><b>Chi arriva prima:</b> conta l'ordine della domanda, non l'ISEE più basso</li></ul>"
        "<p>La rivista dell'ACI consiglia di preparare documenti dell'auto e identità digitale. Nessuna fonte dice se l'auto va demolita prima o dopo la domanda: <b>non demolirla in anticipo</b>, aspetta le istruzioni ufficiali.</p>"
        "<h2>Conviene rottamarla per avere il noleggio?</h2><p>Dipende da quanto vale. Se la tua Euro 4 si vende a 800 €, rottamarla costa quegli 800 €, più la demolizione. Se ne vale 4.000, il conto cambia molto: aggiungi 4.000 ai 3.600 di canoni e dopo tre anni non hai un'auto tua. Parti da <a href='/guide/quanto-vale-la-mia-auto'>quanto vale davvero</a>.</p>"
        "<h2>\"Bonus rottamazione\" in concessionaria</h2><p>Spesso non è un aiuto dello Stato ma uno <b>sconto della casa</b>. Può essere buono, ma si confronta come una permuta: chiedi il prezzo dell'auto nuova con e senza rottamazione. La differenza è quanto ti pagano la tua. Se un commerciante te ne offre di più, vendila a lui. Il conto è nel <a href='/calcolo-permuta-auto'>calcolo permuta</a>.</p>"
        "<h2>Tre casi pratici</h2>" + tabw(["La tua situazione", "Cosa fare"], [
            ("Auto Euro 5 o 6, qualunque ISEE", "vendila quando vuoi: nessuna misura per privati la riguarda"),
            ("Euro 4 o meno, ISEE sopra 30.000 €", "vendi, e controlla i <a href='/guide/area-b-milano-auto-diesel'>blocchi del traffico</a> che abbassano il prezzo"),
            ("Euro 4 o meno, ISEE sotto 30.000 €", "se vale poco e ti va bene il noleggio, tienila e aspetta il bando")])
        + "<p>Se hai deciso di vendere, parti dalla guida <a href='/guide/vendere-auto-subito'>vendere l'auto subito</a>. Se non parte più, leggi <a href='/guide/vendere-o-demolire-auto'>vendere o demolire</a>.</p>"
        + G["fonti"]([("SicurAuto: incentivi 2027, 29 dicembre 2026", "https://www.sicurauto.it/news/attualita-e-curiosita/incentivi-auto-2027-in-italia-cosa-dobbiamo-aspettarci/"),
                      ("BusinessOnline: il tavolo del 22 gennaio, 30 dicembre 2026", "https://www.businessonline.it/news/incentivi-auto-2027-ancora-in-forse-14-miliardi-alle-aziende-e-non-a-chi-compra-e-cosa-si-decide-il-22-gennaio_n90130.html"),
                      ("Incentivi.it: cosa c'è davvero, 31 dicembre 2026", "https://www.incentivi.it/incentivi-auto/"),
                      ("L'Automobile (ACI): noleggio sociale, ottobre 2026", "https://www.lautomobile.aci.it/attualita/noleggio-sociale-auto-quando-parte-e-cosa-serve-per-fare-domanda/"),
                      ("Fisco e Tasse: auto a 100 € al mese, dicembre 2026", "https://www.fiscoetasse.com/new-rassegna-stampa/4355-noleggio-sociale-100-euro-al-mese-facciamo-il-punto-in-attesa-delle-domande.html"),
                      ("Segugio: i bandi regionali, dicembre 2026", "https://www.segugio.it/news-assicurazioni/incentivi-auto-regionali-2026-2027-dove-sono-disponibili-quanto-valgono-e-cosa-si-puo-acquistare-00049015.asp")])
        + "<p class='sx-agg'>Aggiornato il 2 gennaio 2027. Le regole possono cambiare: prima di decidere controlla i siti di Ministero e Regione.</p>",
        [("Ci sono incentivi per comprare un'auto usata nel 2027?", "Nessuno statale per i privati, al 2 gennaio 2027. Anche i bandi per auto di Lombardia e Piemonte sono riservati a imprese o enti."),
         ("Quando aprono le domande per l'auto a 100 euro al mese?", "Non c'è ancora una data ufficiale. Le fonti parlano del 2027."),
         ("Se vendo l'auto posso chiedere il noleggio sociale?", "Serve un'auto da rottamare, tua da almeno 12 mesi. Se l'hai già venduta, di regola quel requisito manca.")],
        G["app"]("Incentivi 2027: vendere o aspettare", P), su=G["SU"])


def contanti(G):
    P = "guide/contanti-autosalone-limite"
    js = ("<script>(function(){var g=" + VG + """,v=function(i){var x=parseFloat(g(i).value);return x>0?Math.round(x*100):0},f=function(c){var s=(c/100).toFixed(2).split(".");return s[0].replace(/\\B(?=(\\d{3})+$)/g,".")+(s[1]=="00"?"":","+s[1])+" €"};function c(){var p=v("p"),a=v("a"),b=v("b"),t=a+b,M=499999;g("x").textContent=f(t);g("y").textContent=f(Math.max(0,p-Math.min(t,M)));if(t>p){g("tot").textContent="Controlla i numeri";g("n").textContent="I contanti superano il prezzo dell'auto.";return}g("tot").textContent=t>M?"No, rifiuta":"Sotto il limite";g("n").textContent=t>M?(a>M?"Hai già incassato oltre il limite: parlane subito con il commercialista.":"Puoi prendere al massimo altri "+f(Math.min(M-a,p-a))+" in contanti. Il resto con bonifico."):"Scrivi in fattura quanto è stato pagato in contanti e quanto con bonifico."}["p","a","b"].forEach(function(i){g(i).addEventListener("input",c)});""" + G["COPIA"] + "c()})()</script>")
    frase = """MODALITÀ DI PAGAMENTO

Prezzo totale del veicolo targa [targa]: € [importo]
- Già versati il [data] con [bonifico / carta / contanti]: € [importo]
- Saldo da versare entro il [data]: € [importo]

Il pagamento avviene con bonifico sul conto intestato a [ragione sociale], IBAN [IBAN].
I contanti sono accettati solo se la somma di tutti i versamenti in contanti per questa vendita, acconto e caparra compresi, resta inferiore a € 5.000.
Il veicolo viene consegnato dopo l'accredito del saldo.

Data e firme"""
    G["pagina"](P, "Contanti in autosalone: limite 2027 e sanzioni · Scovo", "Contanti in autosalone: quanto puoi incassare nel 2027",
        "Il limite è 4.999,99 € per tutta la vendita, acconto compreso. Controlla l'incasso, copia la clausola per la proposta e guarda cosa cambia a luglio 2027.",
        "<p>Per ogni auto puoi incassare in contanti <b>al massimo 4.999,99 €</b>, sommando caparra, acconto e saldo. La stessa regola vale quando sei tu a comprare da un privato. Il tetto europeo di 10.000 € che arriva a luglio <b>non alza</b> quello italiano.</p>"
        "<h2>Posso prendere questi contanti?</h2><form class='sx-calc' id='c' onsubmit='return false'><div class='sx-due'><label>Prezzo dell'auto (€)<input id='p' type='number' min='0' step='100' value='9000' inputmode='decimal'></label><label>Già presi in contanti (€)<input id='a' type='number' min='0' step='100' value='1000' inputmode='decimal'></label><label>Altri contanti che ti offre (€)<input id='b' type='number' min='0' step='100' value='4500' inputmode='decimal'></label></div>"
        f"<div class='sx-out' aria-live='polite'><span>Risposta</span><b class='sx-tot' id='tot' {GR}>No, rifiuta</b><dl><dt>Contanti in tutto</dt><dd id='x'>5.500 €</dd><dt>Da pagare con bonifico, almeno</dt><dd id='y'>4.000,01 €</dd></dl><p id='n' style='margin:10px 0 0'>Puoi prendere al massimo altri 3.999,99 € in contanti. Il resto con bonifico.</p></div><noscript><p>Senza JavaScript: somma tutti i contanti della stessa vendita. Devono restare sotto 5.000 €.</p></noscript></form>"
        + "<p class='sx-agg'>Il controllo riguarda solo il limite ai contanti. Conta la vendita intera, non la singola consegna di denaro.</p>"
        "<h2>I casi che capitano in salone</h2>" + tabw(["Caso", "Si può?"], [
            ("Auto da 4.500 €, tutto in contanti", "sì"),
            ("Auto da 5.000 €, tutto in contanti", "no: il divieto parte da 5.000 € esatti"),
            ("Auto da 8.000 €: 4.000 oggi, 4.000 tra una settimana", "no: è un pagamento diviso per aggirare il limite"),
            ("Auto da 7.000 €: 4.500 in contanti, 2.500 con bonifico", "sì, secondo Fiscomania: la parte in contanti resta sotto"),
            ("Compri da un privato a 6.000 €", "sì, ma non tutto in contanti"),
            ("Caparra di 500 € e saldo di 4.800 € in contanti", "no: insieme fanno 5.300 €")])
        + "<p>La regola dei \"7 giorni\" che gira tra i commercianti <b>non è uno scudo</b>. Serve a riconoscere i pagamenti divisi, ma anche oltre i sette giorni possono contestarti la divisione se l'affare è uno solo.</p>"
        "<h2>E le rate?</h2><p>Le guide ammettono rate in contanti, ognuna sotto il limite, quando la dilazione è <b>vera</b> e scritta nel contratto prima dei pagamenti. Su come contare il totale non sono tutte d'accordo. Per un'auto la scelta prudente è una sola: rate con bonifico o addebito. Se vendi a rate a un privato leggi anche <a href='/guide/vendere-auto-a-rate'>come proteggerti</a>.</p>"
        "<h2>Quanto rischi</h2><p>La sanzione va <b>da 1.000 a 50.000 €</b> per operazioni fino a 250.000 €. Colpisce chi paga <b>e</b> chi incassa, ognuno per conto suo. Il cliente che insiste mette a rischio anche te.</p>"
        "<p>C'è poi la banca. Quando in un mese i movimenti in contanti arrivano a 10.000 €, contando quelli da 1.000 € in su, la banca manda una comunicazione all'Unità di informazione finanziaria. Non è un'accusa, ma ogni versamento deve avere la sua fattura.</p>"
        "<h2>La clausola per la proposta d'acquisto</h2><p>Scritta prima, evita la discussione il giorno della consegna.</p><form class='sx-calc' onsubmit='return false'>" + area(G, 15, "Testo da adattare", frase) + "</form>" + js
        + "<h2>Cosa dire al cliente che insiste</h2><p>\"Sopra i 5.000 euro la legge lo vieta a tutti e due, e la multa la prendiamo entrambi. Con un bonifico istantaneo facciamo in un minuto e le do le chiavi subito.\"</p><p>Controlla prima che il suo limite giornaliero basti: i passi sono in <a href='/guide/pagamento-auto-usata'>come farsi pagare un'auto usata</a>.</p>"
        "<h2>Cosa cambia il 10 luglio 2027</h2>" + tabw(["Novità europea", "Effetto per te"], [
            ("Tetto di 10.000 € per chi vende beni o servizi", "in Italia resta il limite più basso, 5.000 €"),
            ("Operazioni collegate sommate", "acconto e saldo contano insieme, come oggi"),
            ("Auto vendute sopra i 250.000 €", "chi le tratta entra tra i soggetti con obblighi antiriciclaggio"),
            ("Auto da almeno 250.000 € per uso privato", "la vendita va comunicata, anche senza sospetti")])
        + "<p>Se vendi utilitarie e familiari, in pratica non cambia nulla. Se tratti supercar, parlane adesso con il commercialista: servono verifica del cliente, procedure e formazione. Queste regole vengono dal regolamento europeo 2024/1624, letto nelle guide citate sotto.</p>"
        "<p>E la notizia dei controlli da 3.000 €? Secondo Confimi Vicenza e Fiscomania riguarda solo chi ha già obblighi antiriciclaggio. Sky TG24 la racconta invece per tutti gli esercenti. È un punto da verificare prima di luglio.</p>"
        "<h2>Quattro abitudini che ti proteggono</h2><ol><li>In fattura scrivi come è stata pagata ogni parte: ecco la <a href='/guide/fattura-auto-usata-regime-margine'>fattura dell'auto usata</a></li><li>Per ogni acconto in contanti fai subito una ricevuta con data e targa</li><li>Quando compri paga con bonifico e scrivi la targa nella causale</li><li>Non dividere mai la somma tra marito e moglie: l'auto è una, l'affare anche</li></ol>"
        + G["fonti"]([("Fiscomania: limite ai pagamenti in contanti, marzo 2026", "https://fiscomania.com/limite-utilizzo-denaro-contante"),
                      ("Fiscomania: versamenti, sanzioni e comunicazioni della banca, 2026", "https://fiscomania.com/limite-prelievo-versamento-contanti/"),
                      ("Brocardi: pagamenti frazionati e rate", "https://brocardi.it/notizie-giuridiche/aggirare-limite-utilizzo-contanti-ecco-trucco-pagamenti-frazionati/3475.html"),
                      ("Qonto: la definizione dei sette giorni, 2026", "https://qonto.com/it/blog/strumenti-consigli/newsroom/nuovo-limite-contante-a-5-000-legge-bilancio-2023"),
                      ("Omnetic: il limite europeo per chi vende auto, 2026", "https://www.omnetic.com/it/risorse/articoli/limite-contante"),
                      ("Confimi Vicenza: antiriciclaggio dal 2027, luglio 2026", "https://www.apindustria.vi.it/servizi/legale/596-legale-in-evidenza/12275-antiriciclaggio-cosa-cambia-dal-2027-per-le-imprese-con-il-nuovo-aml-package-europeo"),
                      ("Sky TG24: contanti e nuove regole UE, aprile 2026", "https://tg24.sky.it/economia/2026/04/15/pagamento-contanti-limite-nuove-regole-ue")]) + AGG,
        [("Un cliente può pagare 5.000 euro esatti in contanti?", "No. Il divieto vale per importi pari o superiori a 5.000 euro: il massimo è 4.999,99."),
         ("L'acconto in contanti conta nel limite?", "Sì. Acconto, caparra e saldo in contanti della stessa vendita vanno sommati."),
         ("Da luglio 2027 potrò incassare 10.000 euro in contanti?", "No, se l'Italia mantiene il suo limite. Il regolamento europeo lascia in vigore i tetti nazionali più bassi.")],
        G["app"]("Contanti per la vendita di un'auto in salone", P), su=G["SU"])
