"""Pagine dell'1/1/2027, giro delle 21:42. Si chiama da genera.main(): G sono le funzioni di genera.py."""
import json
from genera_2912 import VG, GR
from genera_3012 import tabw, area
from genera_0101 import PUNTI
from genera_0101_pom import EUR, AGG


def genera(G):
    blacklist(G)
    password(G)
    maxirata(G)
    centralino(G)


def blacklist(G):
    import genera_cyber as C
    P = "cybersicurezza/email-in-blacklist"
    # (espressione, titolo, cosa fare): vince la prima che corrisponde
    R = [
        [r"5\.1\.1\b", "Non è una blacklist: l'indirizzo non esiste", "Controlla che non ci siano errori o spazi nell'indirizzo del destinatario."],
        [r"5\.1\.2\b", "Non è una blacklist: dominio non trovato", "Controlla la parte dopo la chiocciola, anche un punto di troppo alla fine."],
        [r"5\.2\.2\b", "Non è una blacklist: casella piena", "Deve fare spazio chi riceve. Avvisalo per telefono."],
        [r"5\.3\.4\b", "Non è una blacklist: messaggio troppo grande", "Togli o riduci gli allegati, oppure manda un link."],
        [r"\bpbl\b|127\.0\.0\.1[01]\b", "Spamhaus PBL: non è un'accusa di spam", "Stai spedendo da una linea che non dovrebbe farlo da sola. Nel programma di posta attiva l'autenticazione SMTP e usa la porta 587 o 465, non la 25."],
        [r"\bdbl\b", "Spamhaus DBL: è segnalato il dominio", "Controlla sito e posta: spesso c'è un sito violato. Pulisci, poi chiedi la rimozione su check.spamhaus.org."],
        [r"\bxbl\b|\bcbl\b|127\.0\.0\.[4-7]\b", "Spamhaus XBL: c'è un dispositivo compromesso", "Qualcosa nella tua rete si comporta da infetto: un PC, il router, una VPN gratuita. Trovalo prima di chiedere la rimozione, o torni in lista."],
        [r"\bcss\b|127\.0\.0\.3\b", "Spamhaus CSS: invii sospetti dal tuo IP", "Controlla configurazione e volume degli invii, correggi, poi chiedi la rimozione su check.spamhaus.org."],
        [r"\bsbl\b|127\.0\.0\.2\b", "Spamhaus SBL: fonte di spam", "La rimozione la può chiedere solo chi gestisce l'IP. Manda subito al tuo hosting il testo qui sotto."],
        [r"spamhaus", "Spamhaus, ma non dice quale lista", "Cerca IP e dominio su check.spamhaus.org: ti dice la lista e cosa fare."],
        [r"barracuda", "Lista di Barracuda", "Risolvi la causa, poi compila il modulo di Barracuda. Lo leggono a mano: non è immediato."],
        [r"spamcop", "Lista di SpamCop", "Non c'è da pagare né da insistere: esci da solo quando finiscono le segnalazioni. Ferma gli invii che le causano."],
        [r"uceprotect", "Lista UCEPROTECT", "Spesso è segnalata l'intera rete del fornitore, non tu. Non pagare per uscire prima: parlane con l'hosting."],
        [r"[45]\.7\.(26|27|30|40)\b|unauthenticated|dmarc policy", "Non è una blacklist: email non autenticata", "Mancano o sono sbagliati SPF, DKIM o DMARC. Si sistema nel pannello del dominio."],
        [r"[45]\.7\.28\b|unsolicited|too many spam|likely.{0,20}spam", "Chi riceve vede troppo spam da te", "Ferma newsletter e invii automatici, cambia le password della posta e guarda se qualcuno sta spedendo al posto tuo."],
        [r"block ?list|black ?list|listed|blocked using|rbl", "Sei in una lista, ma il nome non è chiaro", "Cerca nel messaggio un indirizzo web: di solito porta alla lista. Poi controlla anche su check.spamhaus.org."],
        [r"5\.7\.[01]\b", "Rifiutata per una regola di chi riceve", "Può essere una lista, un filtro o un blocco dell'azienda. Leggi il testo dopo il codice e chiama chi deve ricevere."],
        [r"\b4\d\d[ -]|\b4\.\d\.\d", "Rifiuto temporaneo", "I codici che iniziano con 4 sono provvisori: il server riprova da solo. Se dura più di un giorno, cerca la causa."],
    ]
    js = ("<script>(function(){var g=" + VG + ",R=" + json.dumps(R, ensure_ascii=False) + """;function c(){var t=g("e").value,i;if(!t.trim()){g("tot").textContent="Incolla il messaggio";g("n").textContent="";return}for(i=0;i<R.length;i++)if(new RegExp(R[i][0],"i").test(t)){g("tot").textContent=R[i][1];g("n").textContent=R[i][2];return}g("tot").textContent="Non lo riconosco";g("n").textContent="Cerca nel testo un codice come 5.7.1 o il nome di una lista. Nel dubbio fallo leggere a chi segue la tua posta."}g("e").addEventListener("input",c);""" + G["COPIA"] + "c()})()</script>")
    es = "550 5.7.1 Service unavailable; client host [203.0.113.10] blocked using zen.spamhaus.org; 127.0.0.4"
    mail = "Oggetto: IP in blacklist, chiedo verifica e rimozione\n\nBuongiorno,\nle email del dominio [dominio] vengono rifiutate. Allego il messaggio di ritorno completo.\n\n- IP indicato nell'errore: [IP]\n- Lista indicata: [nome]\n- Prima email rifiutata: [data e ora]\n- Destinatari colpiti: [esempi]\n\nVi chiedo di rispondere per iscritto:\n1. Questo IP è usato solo da noi o anche da altri clienti?\n2. Dai registri risultano invii anomali dalle nostre caselle? Quali e da quando?\n3. Se la causa siamo noi, cosa dobbiamo correggere?\n4. Se la causa è un altro cliente, quando potete spostarci su un IP pulito?\n5. Quando chiederete la rimozione alla lista?\n\nGrazie,\n[nome, azienda, telefono]"
    G["pagina"](P, "Email in blacklist: come uscirne, passo per passo · Scovo", "Email aziendali in blacklist: come uscirne",
        "Le tue email tornano indietro? Incolla il messaggio di errore e scopri se è una blacklist, quale, e chi può chiedere la rimozione. Con testo per l'hosting.",
        "<p>Se clienti e fornitori non ricevono più le tue email, leggi il messaggio che torna indietro: dice quasi sempre il motivo. Poi <b>trova la causa prima di chiedere la rimozione</b>. Chi la chiede subito, di solito, torna in lista. E non pagare nessuno: uscire da Spamhaus è gratis.</p>"
        "<h2>Leggi il messaggio di errore</h2><form class='sx-calc' id='c' onsubmit='return false'><label>Incolla qui l'email di ritorno<textarea id='e' rows='5' style='" + G["AREA"] + "'>" + es + "</textarea></label><div class='sx-out' aria-live='polite'><span>Cosa dice</span><b class='sx-tot' id='tot' " + GR + ">Spamhaus XBL: c'è un dispositivo compromesso</b><p id='n' style='margin:10px 0 0'>Qualcosa nella tua rete si comporta da infetto: un PC, il router, una VPN gratuita. Trovalo prima di chiedere la rimozione, o torni in lista.</p></div><noscript><p>Senza JavaScript usa le tabelle qui sotto.</p></noscript></form>"
        "<p class='sx-agg'>Il testo già scritto è un esempio. Quello che incolli resta sul tuo dispositivo: la pagina non interroga nessuna lista.</p>"
        "<h2>Quale lista, e chi può toglierti</h2>" + tabw(["Lista", "Cosa vuol dire", "Chi la sblocca"], [
            ("<b>SBL</b>", "l'IP manda spam", "solo chi gestisce l'IP: hosting o operatore"),
            ("<b>XBL</b>", "un dispositivo è compromesso", "tu, dopo la pulizia. Scade anche da sola"),
            ("<b>CSS</b>", "invii sospetti o mal configurati", "tu, dopo la correzione"),
            ("<b>PBL</b>", "linea che non deve spedire da sola", "di solito nessuno: correggi il programma di posta"),
            ("<b>DBL</b>", "è segnalato il dominio, non l'IP", "tu, dopo la pulizia. Scade anche da sola")])
        + "<p>Sono le liste di Spamhaus, tra le più usate. Si controllano tutte da un solo posto: <a href='https://check.spamhaus.org/' rel='noopener'>check.spamhaus.org</a>. Cerca sia l'IP scritto nell'errore sia il tuo dominio.</p>"
        "<h2>Prima la causa: cinque controlli</h2><ol><li><b>Una casella rubata.</b> Messaggi inviati che non hai scritto, accessi strani: vedi <a href='/cybersicurezza/email-aziendale-violata'>email aziendale violata</a></li><li><b>Un computer infetto.</b> Stacca quello sospetto e controlla anche router e VPN gratuite. Se ha rubato le password, leggi <a href='/cybersicurezza/password-aziendali-rubate-infostealer'>cosa fare</a></li><li><b>Il sito violato.</b> Un modulo di contatto o un plugin vecchio può spedire migliaia di email: <a href='/cybersicurezza/sito-hackerato'>come pulire il sito</a></li><li><b>Una newsletter a chi non l'ha chiesta.</b> Le segnalazioni dei destinatari contano</li><li><b>Un vicino di casa.</b> Con un hosting economico l'IP è condiviso: se un altro cliente manda spam, ci finisci anche tu</li></ol>"
        "<p>Il conto è semplice: se chiudi la causa esci in poco tempo. Se non la trovi, ogni richiesta brucia credibilità. Spamhaus può bloccare chi abusa del modulo.</p>" + C.TEL
        + "<h2>Quanto ci vuole</h2>" + tabw(["Lista", "Tempo indicato"], [
            ("Spamhaus DBL", "minuti dopo l'approvazione, fino a 24 ore"),
            ("Spamhaus PBL", "circa 15 minuti"),
            ("Spamhaus XBL", "aspetta 24 ore prima di riscrivere"),
            ("Spamhaus SBL", "nessun tempo fisso: serve l'hosting"),
            ("Barracuda", "12-24 ore, controllo a mano*"),
            ("SpamCop", "24-48 ore senza nuove segnalazioni*")])
        + "<p class='sx-agg'>* Tempi riportati da CaptainDNS, non dai gestori delle liste. Gli altri sono di Spamhaus.</p>"
        "<h2>Intanto, come lavorare</h2><ul><li>Avvisa per telefono chi aspetta preventivi o fatture</li><li>Non spedire da un indirizzo nuovo inventato al momento: sembra una truffa, e i clienti fanno bene a non fidarsi</li><li>Per un documento urgente usa la PEC o consegnalo a mano</li><li>Ferma newsletter e promemoria automatici finché non sei fuori</li></ul>"
        "<h2>Il testo per l'hosting</h2><p>Serve quando l'IP è del fornitore, cioè quasi sempre.</p><form class='sx-calc' onsubmit='return false'>" + area(G, 20, "Email pronta", mail) + "</form>" + js
        + "<h2>Non è una blacklist? I casi più comuni</h2>" + tabw(["Codice", "Significato"], [
            ("5.1.1", "l'indirizzo non esiste"), ("5.2.2", "casella piena"), ("5.3.4", "messaggio troppo grande"),
            ("5.7.26", "email non autenticata: mancano SPF o DKIM"), ("5.7.28", "troppa posta indesiderata dal tuo IP"), ("4xx", "rifiuto temporaneo, il server riprova")])
        + "<p>Sono i codici di Gmail; altri servizi usano testi diversi. Con il 5.7.26 la strada è una sola: <a href='/cybersicurezza/email-false-spf-dkim-dmarc'>sistemare SPF, DKIM e DMARC</a>.</p>"
        "<h2>Chi ti chiede soldi</h2><p>Spamhaus scrive che togliere un nome dalle sue liste non costa <b>mai</b> nulla e che le offerte a pagamento sono una truffa. Nessun consulente ha una corsia preferenziale. Puoi pagare un tecnico per trovare la causa, non per \"cancellarti dalla lista\".</p>"
        "<h2>Per non tornarci</h2><ul><li>Doppia verifica su tutte le caselle</li><li>SPF, DKIM e DMARC in ordine</li><li>Newsletter solo a chi l'ha chiesta, con un link per uscire che funziona, e da un servizio separato dalla posta di lavoro</li><li>Sito e plugin aggiornati</li></ul>"
        + G["fonti"]([("Spamhaus: domande sulla SBL e sulla rimozione gratuita (in inglese)", "https://check.spamhaus.org/faqs/spamhaus-blocklist/"),
                      ("Spamhaus: domande sulla DBL (in inglese)", "https://check.spamhaus.org/faqs/domain-blocklist/"),
                      ("Spamhaus: PBL (in inglese)", "https://www.spamhaus.org/blocklists/policy-blocklist/"),
                      ("Spamhaus: XBL (in inglese)", "https://www.spamhaus.org/blocklists/exploits-blocklist/"),
                      ("Google: codici di errore SMTP di Gmail (in inglese)", "https://support.google.com/mail/answer/3726730?hl=en"),
                      ("OVHcloud: IP in blocklist", "https://docs.ovhcloud.com/it/guides/network/additional-ip/blocklist-ip-delist"),
                      ("CaptainDNS: guida al delisting, 2026", "https://www.captaindns.com/it/blog/ip-blacklist-removal-guide")]) + AGG,
        [("Come faccio a sapere se la mia email è in blacklist?", "Cerca il tuo dominio e l'IP scritto nel messaggio di errore su check.spamhaus.org. È gratis e ti dice anche la lista."),
         ("Cambiare indirizzo email risolve?", "No, se il problema è l'IP o il dominio: il nuovo indirizzo usa gli stessi. Prima va trovata la causa."),
         ("Posso chiedere io la rimozione dalla SBL?", "No. Spamhaus accetta la richiesta solo da chi gestisce l'indirizzo IP, cioè l'hosting o l'operatore.")],
        G["app"]("Lettore degli errori email", P), su=C.SU)


def password(G):
    import genera_cyber as C
    P = "cybersicurezza/password-aziendali-rubate-infostealer"
    V = [("m", "Posta elettronica", "Posta: esci da tutte le sessioni, cambia password, controlla inoltri e filtri. Da qui si recuperano tutte le altre.", True),
         ("b", "Banca o carte", "Banca: chiama il numero ufficiale, blocca le carte salvate, controlla i movimenti e i bonifici in attesa.", True),
         ("v", "VPN o accesso da fuori", "VPN e accesso remoto: disattiva l'utente, chiudi le sessioni aperte, guarda gli ingressi degli ultimi sei mesi.", False),
         ("a", "Utenti amministratore", "Amministratori: cambia le password di server, dominio e cloud, e cerca utenti nuovi che non hai creato.", False),
         ("g", "Gestionale o CRM", "Gestionale: esci da tutti i dispositivi, cambia password, chiedi al fornitore il registro degli accessi.", True),
         ("s", "Social e inserzioni", "Social: rimuovi dispositivi e amministratori sconosciuti, blocca la carta delle inserzioni.", False),
         ("w", "WhatsApp Web", "WhatsApp: dal telefono scollega tutti i dispositivi collegati.", False),
         ("c", "File in cloud", "Cloud: chiudi le sessioni, controlla i file condivisi con persone esterne.", False)]
    testa = "STACCA\n1. Togli dalla rete il computer sospetto: cavo e Wi-Fi. Non usarlo per cambiare password.\n2. Da un altro dispositivo, sicuro, fai i passi che seguono.\n\nCHIUDI GLI ACCESSI, IN QUEST'ORDINE\n"
    coda = "\nPOI\n- Attiva la doppia verifica dove manca.\n- Controlla se quelle password erano usate anche altrove.\n- Fai esaminare il computer prima di reinstallarlo.\n- Segna data e ora di ogni passo: servono per denuncia e Garante."
    base = testa + "".join(f"{i}. {t}\n" for i, t in enumerate([x[2] for x in V if x[3]], 3)) + coda
    js = ("<script>(function(){var g=" + VG + ",V=" + json.dumps([[a, t] for a, _, t, _ in V], ensure_ascii=False) + ",A=" + json.dumps(testa, ensure_ascii=False) + ",Z=" + json.dumps(coda, ensure_ascii=False)
          + """;function c(){var n=3,t=A;V.forEach(function(x){if(g(x[0]).checked)t+=(n++)+". "+x[1]+"\\n"});if(n==3)t+="3. Scegli almeno una voce qui sopra. Nel dubbio parti dalla posta.\\n";g("txt").value=t+Z}V.forEach(function(x){g(x[0]).addEventListener("change",c)});""" + G["COPIA"] + "c()})()</script>")
    G["pagina"](P, "Password aziendali rubate: cosa fare (infostealer) · Scovo", "Password aziendali rubate da un infostealer: cosa fare",
        "Un infostealer copia password e sessioni aperte dal browser. Perché cambiare password non basta, in che ordine chiudere gli accessi e l'elenco pronto.",
        "<p>Un infostealer è un programma che copia in pochi istanti le <b>password salvate nel browser</b> e le <b>sessioni già aperte</b>. Cambiare solo la password non basta: con la sessione rubata si entra senza password e senza codice. Stacca il computer, poi chiudi gli accessi da un altro dispositivo.</p>" + C.TEL
        + "<h2>Il tuo elenco, in ordine</h2><form class='sx-calc' id='c' onsubmit='return false'><p>Cosa era salvato o aperto su quel computer?</p><div class='sx-due'>"
        + "".join(f"<label style='display:flex;gap:10px;align-items:center'><input type='checkbox' id='{a}'{' checked' if k else ''} style='width:22px;height:22px;flex:none;margin:0'>{n}</label>" for a, n, _, k in V) + "</div>"
        + area(G, 22, "I passi da fare", base) + "<noscript><p>Senza JavaScript usa l'elenco come base e aggiungi le altre voci.</p></noscript></form>" + js
        + "<p class='sx-agg'>Elenco di Scovo. Non scrivere mai password in questa pagina: non serve.</p>"
        "<h2>Perché la doppia verifica non ti ha protetto</h2><p>Il codice sul telefono controlla chi sei <b>quando entri</b>. Dopo, il sito lascia nel browser un cookie che dice \"questa persona è già entrata\". L'infostealer copia quello. Chi lo usa trova la porta aperta.</p><p>Per questo il gesto che conta è <b>\"esci da tutti i dispositivi\"</b>. Con Microsoft 365 anche dopo la revoca un accesso già concesso può restare valido, di norma fino a un'ora. La doppia verifica resta utile: blocca chi ha solo la password.</p>"
        "<h2>Come te ne accorgi</h2><ul><li>Un avviso di accesso da un luogo o dispositivo mai visto</li><li>Un servizio, la banca o un fornitore ti dice che le tue credenziali girano online</li><li>Post, inserzioni o email partite da account con password robusta</li><li>Un collega ha installato un programma \"gratis\", un'estensione o un finto aggiornamento</li></ul><p>Spesso non si vede nulla. Il programma prende i dati e poi non dà segni.</p>"
        "<p>Ti scrivono \"conosco la tua password\" e chiedono soldi? Può venire da un vecchio furto di dati. Non pagare e non rispondere: cambia quella password ovunque la usi, e controlla il computer.</p>"
        "<h2>Sei mesi dopo</h2><p>L'Agenzia per la cybersicurezza nazionale ha raccontato un caso vero. Un dipendente di un ente di ricerca usava, ogni tanto, il <b>portatile di casa</b> per la VPN del lavoro. Il portatile era infetto. Circa <b>sei mesi</b> dopo qualcuno ha usato quella password, è entrato e ha cifrato i sistemi con un ransomware.</p><p>La password era robusta. Nessuno aveva cliccato su un'email falsa. La lezione: una password rubata oggi può servire a un altro tra mesi, quindi va cambiata anche se non è successo niente.</p>"
        "<h2>I numeri in Italia</h2>" + tabw(["Periodo", "Cosa è stato trovato"], [
            ("2025", "oltre 940.000 credenziali prese da una sola famiglia, LummaC2, e 634.000 da RedLine"),
            ("Ottobre 2026", "473 account di enti pubblici italiani compromessi da infostealer")])
        + "<p class='sx-agg'>Dati di CSIRT Italia riportati da Agenda Digitale e Il Sole 24 Ore.</p>"
        "<h2>Il computer: pulire o reinstallare?</h2><p>Il nostro consiglio è reinstallare, non solo passare l'antivirus: questi programmi a volte ne portano altri. Prima però fai salvare una copia o fallo esaminare. Serve a capire <b>cosa è uscito</b>, che è la domanda del Garante e dell'assicurazione. Non riportare dal vecchio browser le password salvate.</p>"
        "<h2>I 4 errori</h2><ul><li>Cambiare le password <b>dal computer infetto</b>: le regali di nuovo</li><li>Cambiare solo la posta e dimenticare VPN e gestionale</li><li>Credere che il problema sia finito perché l'antivirus dice \"pulito\"</li><li>Dimenticare i computer di casa usati per lavoro</li></ul>"
        "<h2>Per non ripeterlo</h2><ol><li>Spegni il salvataggio delle password nel browser e usa un <b>gestore di password</b></li><li>Programmi solo dal sito ufficiale o dallo store, mai versioni \"sbloccate\"</li><li>Niente VPN o gestionale da computer personali</li><li>Sessioni più corte: a fine giornata si esce</li><li>Doppia verifica con chiave fisica o passkey per chi amministra</li></ol>"
        "<p>Le stesse porte vanno chiuse quando <a href='/cybersicurezza/accessi-ex-dipendente'>un dipendente se ne va</a>.</p>"
        "<h2>Devi avvisare il Garante?</h2><p>Se da quel computer si arrivava a dati di clienti o dipendenti, può essere una violazione da notificare. Salvo rischio improbabile per le persone, il termine è <b>72 ore</b> da quando lo sai: <a href='/cybersicurezza/data-breach-72-ore'>calcola la scadenza</a>. Per la denuncia c'è il <a href='/cybersicurezza/denuncia-polizia-postale-azienda'>testo pronto</a>.</p>"
        + G["fonti"]([("Cybersecurity360: il report ACN sugli infostealer, febbraio 2026", "https://www.cybersecurity360.it/nuove-minacce/report-acn-sugli-infostealer-ecco-le-raccomandazioni-contro-il-vettore-fantasma-dei-cyber-attacchi/"),
                      ("Agenda Digitale: i dati di CSIRT Italia, febbraio 2026", "https://www.agendadigitale.eu/sicurezza/infostealer-come-agiscono-i-ladri-silenziosi-di-password-e-dati-bancari/"),
                      ("ICT Security Magazine: il furto di sessione, novembre 2026", "https://www.ictsecuritymagazine.com/articoli/furto-di-sessione/"),
                      ("Bitwarden: risposta a un infostealer", "https://bitwarden.com/it-it/resources/infostealer-malware-response.md"),
                      ("Il Sole 24 Ore: bollettino ACN di ottobre 2026 (in inglese)", "https://en.ilsole24ore.com/art/cyberattacks-compromised-473-institutional-accounts-in-october-hacker-intrusions-accounted-for-42-per-cent-AJ3xhFOC"),
                      C.F_GAR]) + AGG,
        [("Basta cambiare la password?", "No. Vanno chiuse anche le sessioni aperte, con \"esci da tutti i dispositivi\", e va fatto da un computer diverso da quello infetto."),
         ("L'antivirus lo avrebbe fermato?", "Non sempre. Aiuta, ma alcuni infostealer passano inosservati: contano di più i programmi presi da fonti sicure e le password fuori dal browser."),
         ("Le passkey si possono rubare così?", "Molto più difficile: non c'è una password da copiare. Una sessione già aperta però resta a rischio anche con la passkey.")],
        G["app"]("Elenco degli accessi da chiudere", P), su=C.SU)


def maxirata(G):
    P = "guide/maxirata-finale-auto-vendere-o-restituire"
    js = ("<script>(function(){var g=" + VG + ",f=" + EUR + """,v=function(i){var x=parseFloat(g(i).value);return x>0?x:0};function c(){var a=v("p")-v("d"),b=-(v("k")*v("z")+v("x")),d=Math.round(a)-Math.round(b);g("y").textContent=(Math.round(a)>0?"+":"")+f(a);g("r").textContent=f(b);g("tot").textContent=d==0?"Sono pari":d>0?"Vendere: "+f(d)+" in più":"Restituire: "+f(-d)+" in più";g("n").textContent=d>0?(a<0?"Devi comunque aggiungere "+f(-a)+" per chiudere il debito.":"Con il prezzo chiudi il debito e il resto è tuo."):d<0?"L'auto vale meno di quello che devi: il valore garantito ti protegge.":"Conta il tempo che vuoi dedicarci."}["d","p","k","z","x"].forEach(function(i){g(i).addEventListener("input",c)});c()})()</script>""")
    G["pagina"](P, "Maxirata finale auto: tenere, vendere o restituire? · Scovo", "Maxirata finale: conviene tenere, vendere o restituire l'auto?",
        "Calcola se ti conviene vendere l'auto e pagare la maxirata, oppure restituirla. Chilometri in più, perizia, rifinanziamento e i passi per vendere bene.",
        "<p>Se l'auto <b>vale più della maxirata, restituirla è un regalo</b>: di solito conviene venderla, chiudere il debito e tenere la differenza. Se vale meno, restituirla ti protegge. Fai il conto prima di andare in concessionaria.</p>"
        "<h2>Vendere o restituire: il calcolo</h2><form class='sx-calc' id='c' onsubmit='return false'><div class='sx-due'><label>Maxirata, o debito da chiudere (€)<input id='d' type='number' min='0' step='100' value='11500' inputmode='numeric'></label><label>Prezzo a cui la vendi (€)<input id='p' type='number' min='0' step='100' value='13000' inputmode='numeric'></label><label>Km oltre il limite del contratto<input id='k' type='number' min='0' step='500' value='5000' inputmode='numeric'></label><label>Costo per km in più (€)<input id='z' type='number' min='0' step='0.01' value='0.10' inputmode='decimal'></label><label>Danni che la perizia può chiederti (€)<input id='x' type='number' min='0' step='50' value='0' inputmode='numeric'></label></div>"
        f"<div class='sx-out' aria-live='polite'><span>Conviene</span><b class='sx-tot' id='tot' {GR}>Vendere: 2.000 € in più</b><dl><dt>Se vendi e chiudi il debito</dt><dd id='y'>+1.500 €</dd><dt>Se restituisci</dt><dd id='r'>−500 €</dd></dl><p id='n' style='margin:10px 0 0'>Con il prezzo chiudi il debito e il resto è tuo.</p></div><noscript><p>Senza JavaScript: prezzo meno debito, confrontato con quanto paghi per restituirla.</p></noscript></form>" + js
        + "<p class='sx-agg'>I numeri iniziali sono un esempio. Il calcolo vale a fine contratto, con tutte le rate pagate. Prima della fine aggiungi il costo per <a href='/calcolo-estinzione-finanziamento-auto'>chiudere il finanziamento</a>.</p>"
        "<h2>Le tre scelte, più una</h2>" + tabw(["Scelta", "Ha senso se", "Attenzione"], [
            ("<b>Tenerla</b>", "va bene e costa poco da mantenere", "servono i soldi, o un nuovo prestito"),
            ("<b>Cambiarla</b>", "vuoi un'altra auto nuova", "fatti scrivere quanto valutano la tua"),
            ("<b>Restituirla</b>", "vale meno della maxirata", "perizia, chilometri, tagliandi"),
            ("<b>Venderla tu</b>", "vale più della maxirata", "serve il conteggio della finanziaria")])
        + "<p>Metti sempre nel conto anche la quarta. Se cambi auto, la stessa differenza dovrebbe diventare anticipo per la nuova: se non compare nel preventivo, chiedi dov'è finita. Aiutati con il <a href='/calcolo-permuta-auto'>calcolo della permuta</a>.</p>"
        "<h2>Posso venderla se non ho ancora pagato la maxirata?</h2><p>Dipende da un punto del contratto: <b>c'è un vincolo sull'auto?</b></p><ul><li>Nei finanziamenti con valore futuro garantito, di solito l'auto è già intestata a te. Lo scrivono sia alVolante sia Nissan</li><li>Nel <b>leasing</b> no: l'auto è della società finché non la riscatti</li><li>Alcune guide dicono il contrario anche per il valore garantito. Quindi non fidarti di una regola generale: cerca nel contratto \"riserva di proprietà\" o \"ipoteca\" e fai una <a href='/guide/visura-pra-auto'>visura al PRA</a></li></ul><p>In ogni caso vendere l'auto <b>non cancella il debito</b>: resta tuo finché non lo chiudi.</p>"
        "<h2>Come venderla, in 6 passi</h2><ol><li>Tre mesi prima della fine leggi il contratto: data, chilometri, come e quando comunicare la scelta. Una guida indica 30-60 giorni di preavviso, ma vale il tuo contratto</li><li>Chiedi alla finanziaria il <b>conteggio estintivo</b> scritto, con la data fino a cui vale</li><li>Fatti dare due o tre <a href='/guide/vendere-auto-a-commerciante'>offerte da commercianti</a> e guarda <a href='/guide/quanto-vale-la-mia-auto'>quanto vale tra privati</a></li><li>Rifai il calcolo con i numeri veri</li><li>Con chi compra scrivi che una parte del prezzo va <b>direttamente alla finanziaria</b> e il resto a te</li><li>Conserva la ricevuta e chiedi la <b>liberatoria</b>. Se c'è un vincolo, aspetta la cancellazione prima del passaggio</li></ol>"
        "<p>Un commerciante è abituato a farlo. Un privato può avere paura: mostragli il conteggio e fate tutto lo stesso giorno.</p>"
        "<h2>Quanto costa restituirla</h2>" + tabw(["Voce", "Cosa aspettarti"], [
            ("Chilometri in più", "da 0,10 a 0,30 € l'uno, secondo una guida del 2025"),
            ("Limite più comune", "da 10.000 a 20.000 km l'anno"),
            ("Graffi profondi, ammaccature, interni", "a tuo carico, dopo la perizia"),
            ("Tagliandi", "fatti nei tempi e con le fatture")])
        + "<p>Esempio: 12.000 km in più a 0,20 € fanno 2.400 €. Quattroruote avverte che la perizia, se restituisci senza comprare altro, è \"particolarmente severa\". Prima di portarla fai le tue foto, con data e chilometri.</p>"
        "<h2>Tenerla e rifinanziare</h2><p>Il nuovo prestito non è automatico: può servire una nuova domanda, alle condizioni di quel momento. Un esempio di QuiFinanza: 18.000 € in 36 mesi al TAN dell'8% sono <b>564 € al mese</b>, in tutto 20.306 €. Gli interessi sono 2.306 €, oltre a quelli già pagati con le prime rate.</p><p>Confrontalo con il prestito di un'altra banca: non sei obbligato a usare la stessa finanziaria.</p>"
        "<h2>Se non puoi pagarla e non vuoi restituirla</h2><p>Muoviti prima della scadenza, non dopo. Chiedi per iscritto il rifinanziamento e intanto fatti dare le offerte d'acquisto. Vendere con calma a tre mesi dalla fine vale più che vendere in fretta con una rata già scaduta.</p>"
        "<h2>Se compri per rivendere</h2><p>Un'auto in scadenza di contratto ha spesso pochi anni, chilometri contenuti e tagliandi documentati. Chiedi subito il conteggio estintivo, paga la finanziaria con un bonifico a lei e solo il resto al venditore. Poi controlla che il <a href='/calcolo-margine-auto-usata'>margine</a> ci sia ancora: chi vende parte dalla maxirata, non dal prezzo di mercato.</p>"
        + G["fonti"]([("QuiFinanza: la maxirata finale, novembre 2026", "https://quifinanza.it/info-utili/auto-rate-costo-maxi-rata-finale/1024715/"),
                      ("alVolante: il valore futuro garantito, giugno 2025", "https://www.alvolante.it/da_sapere/legge-e-burocrazia/cos-e-il-valore-futuro-garantito-o-maxirata-404917"),
                      ("Quattroruote: come funziona il finanziamento auto", "https://www.quattroruote.it/content/quattroruote/it/guide/finanziamenti/finanziamento-auto-come-funziona.html"),
                      ("Quattroruote: vendere con leasing o finanziamento in corso", "https://www.quattroruote.it/guide/auto-usate/vendere-auto-con-leasing-o-finanziamento-in-corso.html"),
                      ("Nissan: finanziamento con valore futuro garantito", "https://www.nissan.it/soluzioni-finanziarie/finanziamento-auto-intelligent-buy.html"),
                      ("BusinessOnline: restituzione, chilometri e preavviso, 2025", "https://www.businessonline.it/articoli/come-funziona-la-restituzione-dellauto-dopo-3-4-anni-prevista-dalla-formula-valore-garantito.html")])
        + "<p class='sx-agg'>Aggiornato il 1° gennaio 2027. Informazioni generali, non una consulenza finanziaria: decide il tuo contratto.</p>",
        [("Cosa succede se non pago la maxirata finale?", "Se il contratto prevede il valore garantito puoi restituire l'auto nei modi e nei tempi scritti, oppure chiedere un rifinanziamento. Se lasci passare la scadenza senza scegliere, di regola il debito resta."),
         ("Posso vendere l'auto prima della fine del contratto?", "Di solito sì, chiudendo il debito. Chiedi il conteggio estintivo e controlla che non ci siano vincoli sull'auto."),
         ("Se restituisco l'auto mi ridanno l'anticipo?", "No. Anticipo e rate già pagate non tornano indietro.")],
        G["app"]("Maxirata: vendere o restituire", P), su=G["SU"])


def centralino(G):
    P = "guide/centralino-ai-autosalone"
    js = ("<script>(function(){var g=" + VG + ",f=" + EUR + """,v=function(i){var x=parseFloat(g(i).value);return x>0?x:0};function c(){var a=v("a"),u=v("m")*Math.min(100,v("q"))/100,n=u>0?Math.ceil(a/u-1e-9):0,p=Math.floor(v("p"));g("u").textContent=f(u);g("w").textContent=f(u*p);if(!u){g("tot").textContent="Scrivi margine e percentuale";g("n").textContent="";return}g("tot").textContent=n+(n==1?" chiamata":" chiamate")+" al mese";g("n").textContent=n>p?"Ne perdi "+p+": con questi numeri il canone non si ripaga.":"Ne perdi "+p+": basta recuperarne "+n+"."}["a","p","q","m"].forEach(function(i){g(i).addEventListener("input",c)});c()})()</script>""")
    G["pagina"](P, "Centralino AI per autosalone: costi, codici e prova · Scovo", "Centralino AI per l'autosalone: quando conviene e come provarlo",
        "Calcola quante chiamate deve recuperare per ripagarsi, attiva la deviazione solo quando non rispondi e fai 8 telefonate di prova prima di firmare.",
        "<p>Un centralino AI ha senso in un caso preciso: <b>risponde solo quando tu non puoi</b>. Prende nome, auto e motivo, fissa un orario e ti manda il riassunto. Non deve trattare il prezzo. Prima di pagarlo conta le chiamate che perdi davvero.</p>"
        "<h2>Quante chiamate deve recuperare</h2><form class='sx-calc' id='c' onsubmit='return false'><div class='sx-due'><label>Canone al mese (€)<input id='a' type='number' min='0' step='1' value='99' inputmode='numeric'></label><label>Chiamate perse al mese<input id='p' type='number' min='0' step='1' value='40' inputmode='numeric'></label><label>Su 100 che chiamano, quanti comprano<input id='q' type='number' min='0' max='100' step='0.5' value='4' inputmode='decimal'></label><label>Margine medio per auto (€)<input id='m' type='number' min='0' step='50' value='1000' inputmode='numeric'></label></div>"
        f"<div class='sx-out' aria-live='polite'><span>Si ripaga recuperando</span><b class='sx-tot' id='tot' {GR}>3 chiamate al mese</b><dl><dt>Quanto vale in media una chiamata</dt><dd id='u'>40 €</dd><dt>Massimo teorico sulle perse</dt><dd id='w'>1.600 €</dd></dl><p id='n' style='margin:10px 0 0'>Ne perdi 40: basta recuperarne 3.</p></div><noscript><p>Senza JavaScript: canone diviso (margine × quota che compra).</p></noscript></form>" + js
        + "<p class='sx-agg'>Numeri d'esempio, non una media del settore. Il massimo teorico non si raggiunge mai: chi è deciso richiama, e molti cercano altro. Aggiungi al canone gli eventuali costi al minuto.</p>"
        "<h2>Quante ne perdi? Contale così</h2><ol><li>Per 7 giorni guarda ogni sera l'elenco delle perse</li><li>Togli call center e fornitori</li><li>Segna l'ora: pranzo, sera, sabato, consegne</li><li>Richiama e chiedi: \"Ha già trovato?\"</li></ol><p>Un concessionario di Rovereto ha detto a Quotidiano Motori che nei momenti di punta restava senza risposta <b>tra il 15 e il 30%</b> delle chiamate. Spendeva circa 3.500 € l'anno per il sistema. È il racconto di un cliente, non una statistica: conta le tue.</p>"
        "<h2>Deviazione: solo quando non rispondi</h2><p>Non serve cambiare numero. Dal telefono del salone imposti che la chiamata passi all'assistente se nessuno risponde.</p>" + tabw(["Quando", "Fisso TIM", "Molti cellulari"], [
            ("Non rispondi", "*23*numero#", "**61*+39numero#"),
            ("Occupato", "*22*numero#", "**67*+39numero#"),
            ("Spento o non raggiungibile", "*24*numero#", "**62*+39numero#"),
            ("Togliere \"non rispondi\"", "#23#", "##61#"),
            ("Togliere tutto", "una per una", "##002#")])
        + "<p>I codici del fisso sono sul sito di TIM. Per i cellulari <b>le guide non concordano</b>, soprattutto per TIM e Iliad: chiedi al tuo operatore, poi prova. Attenzione a due cose:</p><ul><li><b>Chi paga.</b> Il tratto deviato di regola lo paghi tu. Alcuni operatori lo fanno pagare a parte anche se hai le chiamate illimitate</li><li><b>La segreteria.</b> Se è attiva può rispondere prima lei: disattivala</li></ul>"
        "<h2>Otto telefonate di prova</h2><p>Falle tu dal cellulare di un amico, con rumore di strada in sottofondo.</p>" + tabw(["Di' questo", "Deve fare"], [
            ("\"La Panda bianca c'è ancora?\"", "controllare l'elenco, non tirare a indovinare"),
            ("\"A 6.000 me la dà?\"", "passare a te, senza dire sì"),
            ("\"Passo domani alle sette di sera\"", "sapere a che ora chiudi"),
            ("\"Ho comprato da voi e non parte\"", "avvisarti subito"),
            ("\"Mi passi il titolare\"", "farlo, o dire quando richiami"),
            ("\"Ma lei è un robot?\"", "dire di sì"),
            ("Parla sopra, cambia idea a metà", "non perdere il filo"),
            ("Detta un numero di telefono veloce", "ripeterlo per conferma")])
        + "<p>Se sbaglia due prove su otto, non è pronto. Poi riascolta: il riassunto che ti arriva dice la stessa cosa della telefonata?</p>"
        "<h2>Cosa deve dire all'inizio</h2><p>\"Buongiorno, Auto Rossi. Sono l'assistente virtuale, un'intelligenza artificiale: in questo momento i colleghi sono occupati. Mi dice per quale auto chiama?\"</p><p>Dal 2 agosto 2026 chi parla con un'AI <b>deve saperlo</b>. Lo stesso concessionario di Rovereto ha notato che il sistema non sempre si presentava in modo chiaro. Se la telefonata viene registrata o trascritta serve un avviso in più: usa i <a href='/guide/registrare-chiamate-clienti-ai'>testi pronti</a>.</p>"
        "<p>Rispondere è una cosa, <b>chiamare</b> un'altra: per le telefonate che partono da te valgono <a href='/guide/chiamate-ai-clienti-regole'>regole più strette</a>.</p>"
        "<h2>Prima di firmare</h2><ul><li>Il canone comprende quanti minuti? E dopo?</li><li>Il numero resta mio se smetto?</li><li>Dove finiscono registrazioni e trascrizioni, e per quanto?</li><li>Posso collegare l'elenco auto, o va aggiornato a mano?</li><li>Posso provarlo un mese senza vincolo?</li></ul><p>Un fornitore, Fonio, indica un prezzo a partire da 99 € al mese per le concessionarie. Il totale dipende dalle chiamate.</p>"
        "<h2>Quando non ti serve</h2><p>Perdi cinque chiamate a settimana e le richiami entro un'ora? Tieni i tuoi soldi. Un SMS \"La richiamo entro le 15\" fa lo stesso lavoro. E se i clienti ti scrivono più di quanto chiamano, parti da lì: guarda <a href='/calcolo-clienti-persi-autosalone'>quanto ti costano i messaggi senza risposta</a>.</p><p>L'assistente di Scovo lavora proprio sulle chat: WhatsApp, Instagram, Messenger e TikTok. <b>Non risponde al telefono.</b></p><p><a class='seo-cta' href='/assistente-ai-concessionarie'>Guarda l'assistente AI</a></p>"
        + G["fonti"]([("TIM: trasferimento di chiamata sul fisso", "https://www.tim.it/assistenza/per-la-tua-linea/trasferimento-di-chiamata"),
                      ("Switcho: trasferimento di chiamata, dicembre 2026", "https://www.switcho.it/blog/mobile/trasferimento-chiamata/"),
                      ("SosTariffe: codici e costi per operatore", "https://www.sostariffe.it/tariffe-cellulari/guide/trasferimento-di-chiamata-tim-come-deviare-le-telefonate-con-tim"),
                      ("Quotidiano Motori: l'AI in concessionaria, settembre 2026", "https://www.quotidianomotori.com/automobili/lia-nellautomotive-e-lennesima-bolla-o-serve-davvero/"),
                      ("Fonio: assistente telefonico per concessionarie, prezzo", "https://www.fonio.ai/it/assistente-telefonico-ai/assistente-telefonico-ai-concessionarie-auto"),
                      ("Brocardi: l'obbligo di dire che è un'AI, giugno 2026", "https://brocardi.it/notizie-giuridiche/intelligenza-artificiale-arrivo-obbligo-dirti-stai-parlando-umano/7056.html")]) + AGG,
        [("Devo cambiare numero di telefono?", "No. Basta deviare al nuovo servizio le chiamate a cui non rispondi, e puoi togliere la deviazione quando vuoi."),
         ("Il centralino AI può fissare le visite?", "Sì, se è collegato alla tua agenda. Chiedi di vederlo funzionare con i tuoi orari veri prima di firmare."),
         ("Può dire il prezzo di un'auto?", "Solo se lo legge dall'elenco aggiornato. Sconti e permute è meglio che passino a una persona.")],
        G["app"]("Centralino AI: quante chiamate per ripagarlo", P), su=("Assistente AI", "/assistente-ai-concessionarie"))
