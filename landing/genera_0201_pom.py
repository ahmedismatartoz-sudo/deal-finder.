"""Pagine del 2/1/2027, giro delle 14:42. Si chiama da genera.main(): G sono le funzioni di genera.py."""
import re
from genera_2912 import VG, GR
from genera_3012 import tabw, area
from genera_0201 import AGG


def genera(G):
    incidente(G)
    silenzio(G)
    chilometri(G)
    chiave(G)


def incidente(G):
    import genera_cyber as C
    P = "cybersicurezza/notifica-incidente-nis2-24-72-ore"
    js = ("<script>(function(){var g=" + VG + """,H=36e5,Z=function(n){return(n<10?"0":"")+n},f=function(d){return isNaN(d)?"–":["dom","lun","mar","mer","gio","ven","sab"][d.getDay()]+" "+d.getDate()+"/"+(d.getMonth()+1)+"/"+d.getFullYear()+", "+Z(d.getHours())+":"+Z(d.getMinutes())},m=function(d){var x=new Date(d),q=x.getDate();x.setDate(1);x.setMonth(x.getMonth()+1);x.setDate(Math.min(q,new Date(x.getFullYear(),x.getMonth()+1,0).getDate()));return x};function c(){var t=new Date(g("t").value),u=new Date(g("u").value);if(isNaN(t)){["tot","b","d"].forEach(function(i){g(i).textContent="–"});g("n").textContent="Scrivi giorno e ora.";return}var a=new Date(+t+24*H),b=new Date(+t+72*H),r=a-new Date();g("tot").textContent=f(a);g("b").textContent=f(b);g("d").textContent=f(m(isNaN(u)?b:u))+(isNaN(u)?" (se notifichi all'ultimo)":"");g("n").textContent=r>0?"Per la prima segnalazione restano circa "+Math.floor(r/H)+" ore e "+Math.floor(r%H/6e4)+" minuti.":"Le 24 ore sono già passate: invia subito quello che sai."}var w=new Date();g("t").value=w.getFullYear()+"-"+Z(w.getMonth()+1)+"-"+Z(w.getDate())+"T"+Z(w.getHours())+":"+Z(w.getMinutes());["t","u"].forEach(function(i){g(i).addEventListener("input",c)});""" + G["COPIA"] + "c()})()</script>")
    scheda = """SCHEDA INCIDENTE - una per evento

1. Primo segnale: [data, ora, chi se n'è accorto]
2. Ora in cui abbiamo avuto elementi concreti: [data, ora]  <- da qui partono 24 e 72 ore
3. Cosa vediamo: [file illeggibili / dati usciti / servizio fermo / accesso non autorizzato]
4. Sistemi e servizi coinvolti: [elenco]
5. Può essere un atto doloso? [sì / no / non si sa ancora]
6. Può toccare altri Paesi? [sì / no / non si sa ancora]
7. Ci sono dati di persone? [sì / no / da verificare]  Avvisato chi segue la privacy alle: [ora]
8. Gravità e impatto, prima stima: [clienti fermi, ore di fermo, dati]
9. Tracce raccolte: [indirizzi, file, registri, schermate]
10. Cosa abbiamo già fatto: [isolato / bloccato / ripristinato, con ora]

Prima segnalazione inviata: [data, ora, numero pratica]
Notifica inviata: [data, ora]
Relazione finale da inviare entro: [data]
Chi decide: [nome]     Chi invia: [referente CSIRT o sostituto]"""
    G["pagina"](P, "Notifica incidente NIS2: 24 e 72 ore, calcolo · Scovo", "Notifica incidente NIS2: calcola le 24 e le 72 ore",
        "Dal 1° gennaio 2027 l'obbligo vale anche per chi è entrato in elenco nel 2026. Calcola le scadenze, guarda quali incidenti contano e copia la scheda.",
        "<p>Se la tua azienda è nell'elenco NIS2, un incidente significativo va segnalato a CSIRT Italia entro <b>24 ore</b>, con una notifica più completa entro <b>72 ore</b> e una relazione finale entro <b>un mese</b>. Dal 1° gennaio 2027 vale anche per chi è stato inserito nel 2026.</p>"
        "<h2>Calcola le tue scadenze</h2><form class='sx-calc' id='c' onsubmit='return false'><div class='sx-due'><label>Quando hai avuto elementi concreti<input id='t' type='datetime-local'></label><label>Notifica già inviata? Quando (facoltativo)<input id='u' type='datetime-local'></label></div>"
        "<div class='sx-out' aria-live='polite'><span>Prima segnalazione entro</span><b class='sx-tot' id='tot' style='font-size:clamp(22px,5vw,32px)'>–</b><dl><dt>Notifica entro</dt><dd id='b'>–</dd><dt>Relazione finale entro</dt><dd id='d'>–</dd></dl><p id='n' style='margin:10px 0 0'></p></div><noscript><p>Senza JavaScript: aggiungi 24 e 72 ore esatte all'ora in cui hai avuto elementi concreti. La relazione va entro un mese dalla notifica.</p></noscript></form>"
        "<p class='sx-agg'>Si contano ore di orologio, anche di notte e nei festivi. Le 72 ore partono dallo stesso momento delle 24, non dall'invio della prima segnalazione.</p>"
        "<p>Attacco in corso? Prima si ferma il danno, mentre un'altra persona prepara la segnalazione.</p>" + C.TEL
        + "<h2>Da quando vale per te</h2>" + tabw(["Sei in elenco", "Obbligo di segnalare", "Misure di base"], [
            ("Per la prima volta dal 2026", "dal <b>1° gennaio 2027</b>", "entro il 31 luglio 2027"),
            ("Dal 2025", "9 mesi dopo la comunicazione di ACN: di solito da gennaio 2026", "18 mesi dopo la comunicazione"),
            ("Non sei in elenco", "nessun obbligo NIS2", "restano Garante, denuncia e contratti")])
        + "<p>La data del 1° gennaio è scritta nella determinazione ACN 127434 del 13 aprile 2026. Non sai se rientri? Fai il <a href='/cybersicurezza/nis2-chi-e-obbligato'>controllo NIS2</a>.</p>"
        "<h2>Quando parte il tempo</h2><p>Parte quando hai <b>elementi oggettivi</b> che l'incidente c'è stato, anche dopo un'analisi sommaria. Non quando hai capito la causa. Aspettare il rapporto del tecnico per \"essere sicuri\" è il modo più facile di arrivare in ritardo.</p><p>Esempio: lunedì alle 9:00 trovi i file illeggibili. Prima segnalazione entro martedì alle 9:00, notifica entro giovedì alle 9:00.</p>"
        "<h2>Quali incidenti contano</h2>" + tabw(["Tipo", "Cosa è successo", "Chi lo segnala"], [
            ("<b>IS-1</b>", "dati usciti dall'azienda, anche solo in parte", "tutti"),
            ("<b>IS-2</b>", "dati modificati o corrotti, con effetti all'esterno", "tutti"),
            ("<b>IS-3</b>", "servizio sotto il livello che avevi fissato", "tutti"),
            ("<b>IS-4</b>", "qualcuno è entrato nei dati senza permesso, o abusando del suo", "solo i soggetti essenziali")])
        + "<p>La causa non conta: secondo le risposte di ACN riportate da Legiscope, anche un guasto o un errore umano può rientrare. Per l'IS-3 serve quindi aver scritto <b>prima</b> quante ore di fermo sono accettabili. Se non l'hai fatto, non saprai dire se devi segnalare.</p>"
        "<h2>Cosa scrivere in ogni passaggio</h2>" + tabw(["Quando", "Contenuto"], [
            ("<b>24 ore</b>", "se può essere un atto doloso e se può toccare altri Paesi"),
            ("<b>72 ore</b>", "aggiornamento, prima stima di gravità e impatto, tracce tecniche se ci sono"),
            ("<b>Su richiesta</b>", "relazione intermedia, se la chiede CSIRT Italia"),
            ("<b>1 mese</b>", "descrizione, causa o tipo di minaccia, rimedi fatti e in corso, effetti in altri Paesi")])
        + "<p>Dopo un mese l'incidente è ancora aperto? Mandi una relazione sui progressi ogni mese e quella finale entro un mese dalla chiusura.</p>"
        "<h2>Chi la invia</h2><p>Il <b>referente CSIRT</b> o un suo sostituto, dal portale di ACN. Chi è entrato in elenco nel 2026 doveva nominarlo entro il 31 dicembre 2026. Non l'hai fatto? Sistemalo prima che serva: durante un attacco non è il momento di cercare le credenziali. Può essere anche un esterno.</p>"
        "<h2>La scheda da tenere pronta</h2><p>Stampala. Con i computer bloccati un file sul server non si apre.</p><form class='sx-calc' onsubmit='return false'>" + area(G, 24, "Scheda incidente", scheda) + "</form>" + js
        + "<p class='sx-agg'>Schema di Scovo per raccogliere le informazioni. Fa fede il modulo sul portale ACN. Quello che scrivi resta sul tuo dispositivo.</p>"
        "<h2>CSIRT, Garante, clienti: sono cose diverse</h2><ul><li><b>Garante privacy:</b> se ci sono dati di persone, notifica a parte entro <a href='/cybersicurezza/data-breach-72-ore'>72 ore</a>, salvo rischio improbabile. Una non sostituisce l'altra</li><li><b>Clienti:</b> chi riceve il tuo servizio va informato, se opportuno e possibile, dopo aver sentito CSIRT Italia</li><li><b>Fornitore colpito:</b> se l'attacco è da lui ma ferma i tuoi servizi, può toccare anche a te. Ecco <a href='/cybersicurezza/fornitore-hackerato'>chi avvisa chi</a></li><li><b>Polizia Postale:</b> la <a href='/cybersicurezza/denuncia-polizia-postale-azienda'>denuncia</a> è un passo in più, non un sostituto</li><li><b>Banche e finanza:</b> seguono le regole DORA</li></ul>"
        "<h2>Quanto si rischia</h2><p>I massimi sono 10 milioni di euro o il 2% del fatturato mondiale per i soggetti essenziali, 7 milioni o l'1,4% per gli importanti: vale la cifra più alta. Sono tetti, non la multa tipica.</p>"
        "<h2>Prova in 20 minuti</h2><ol><li>È domenica alle 22 e il gestionale chiede un riscatto. Chi se ne accorge?</li><li>Chi decide che è un incidente da segnalare, se il titolare è in viaggio?</li><li>Il referente riesce a entrare nel portale dal telefono, senza i computer dell'ufficio?</li><li>Dove sono stampati questa scheda e il numero di chi vi aiuta?</li></ol><p>Ogni risposta che manca sono ore perse. Per il lato tecnico parti dalla <a href='/cybersicurezza/ransomware-cosa-fare'>prima ora di un ransomware</a>.</p>"
        + G["fonti"]([("ACN: determinazione 127434 del 13 aprile 2026 (PDF)", "https://www.dirittobancario.it/wp-content/uploads/2026/04/Determina-ACN-13-aprile-2026-n.-127434.pdf"),
                      ("CMS: le nuove determinazioni ACN, 2026", "https://cms.law/it/ita/publication/pubblicate-le-nuove-determinazioni-acn-127434-2026-e-127437-2026"),
                      ("ICT Security Magazine: gli incidenti significativi, settembre 2026", "https://www.ictsecuritymagazine.com/notizie/incidenti-significativi-nis2-is4-soggetti-essenziali-importanti/"),
                      ("Legiscope: notifica ad ACN, dicembre 2026", "https://www.legiscope.com/blog/nis2-notifica-incidenti-acn.html"),
                      ("Factorial: notifica incidenti NIS2, ottobre 2026", "https://factorial.it/blog/notifica-incidenti-nis2/"),
                      ("PMI.it: adempimenti e scadenze, aprile 2026", "https://www.pmi.it/impresa/normativa/492125/nis2-nuovi-adempimenti-scadenze.html"), C.F_ACN]) + AGG,
        [("Le 24 ore valgono anche di domenica?", "Sì. Si contano ore di orologio da quando hai elementi concreti, festivi compresi."),
         ("Devo conoscere la causa prima di segnalare?", "No. Nella prima segnalazione bastano le informazioni che hai. La causa va nella relazione finale."),
         ("Un'azienda fuori dalla NIS2 può segnalare lo stesso?", "Esiste la notifica volontaria. Secondo Cybersecurity360 possono usarla anche le aziende fuori elenco, altre guide parlano solo dei soggetti NIS: chiedi ad ACN.")],
        G["app"]("Calcolo scadenze notifica incidente NIS2", P), su=C.SU)


def silenzio(G):
    import json
    P = "guide/cliente-non-risponde-preventivo"
    T = {"p": ["Ciao {n}, ti avevo mandato il prezzo della {a}. Ti manca qualche informazione per decidere? Se vuoi vederla, domani alle 11 o alle 17 sono qui.", "Ciao {n}, la {a} è ancora disponibile. Ti interessa ancora o hai già risolto? Basta un sì o un no.", "Ciao {n}, chiudo la tua richiesta per la {a}, così non ti disturbo. Se cambi idea scrivimi qui."],
         "v": ["Ciao {n}, grazie per la visita. Hai visto la {a}: c'è qualcosa che non ti ha convinto? Dimmelo pure, magari si risolve.", "Ciao {n}, per la {a} posso prepararti un conto unico con passaggio e garanzia. Te lo mando?", "Ciao {n}, immagino che tu abbia scelto altro, nessun problema. Chiudo la richiesta per la {a}. Buona strada."],
         "s": ["Ciao {n}, oggi ti aspettavo per la {a} e non ci siamo visti. Tutto bene? Ti va domani alle 11 o sabato alle 10?", "Ciao {n}, se l'orario era scomodo dimmi tu quando puoi passare per la {a}.", "Ciao {n}, tolgo l'appuntamento per la {a}. Se ti serve ancora scrivimi e lo rimettiamo."],
         "f": ["Ciao {n}, per la {a} ti manca la risposta della finanziaria o la rata? Se vuoi rifacciamo il conto con un anticipo diverso.", "Ciao {n}, se la rata della {a} era troppo alta, dimmi la cifra giusta per te: ti dico subito se ci si arriva.", "Ciao {n}, chiudo la pratica per la {a}. Se vuoi riprenderla, scrivimi qui."],
         "t": ["Ciao {n}, per la permuta con la {a} mi servono targa, chilometri e quattro foto della tua, difetti compresi. Ti rispondo oggi.", "Ciao {n}, la valutazione della tua auto per la {a} ti torna? Se hai un'altra offerta, dimmela e la guardiamo insieme.", "Ciao {n}, chiudo la valutazione per la {a}. Se vuoi rifarla tra un po', scrivimi."]}
    js = ("<script>(function(){var g=" + VG + ",T=" + json.dumps(T, ensure_ascii=False) + """;function c(){var n=g("n").value.trim(),a=g("a").value.trim();g("txt").value=T[g("s").value].map(function(x,i){x=a?x.replace("{a}",function(){return a}):x.replace("la {a}","l'auto");x=n?x.replace("{n}",function(){return n}):x.replace("Ciao {n}","Ciao");return["GIORNO 1","GIORNO 3","GIORNO 7, ultimo messaggio"][i]+"\\n"+x}).join("\\n\\n")}["s","n","a"].forEach(function(i){g(i).addEventListener("input",c);g(i).addEventListener("change",c)});""" + G["COPIA"] + "c()})()</script>")
    ini = "\n\n".join(f"{g}\n{x.replace('{n}', 'Marco').replace('{a}', 'Golf grigia')}" for g, x in zip(("GIORNO 1", "GIORNO 3", "GIORNO 7, ultimo messaggio"), T["p"]))
    G["pagina"](P, "Il cliente non risponde al preventivo: messaggi pronti · Scovo", "Il cliente non risponde più: tre messaggi e poi basta",
        "Ha chiesto il prezzo e poi silenzio? Scegli il caso e copia tre messaggi pronti per WhatsApp, con i giorni giusti e cosa non scrivere per non fare spam.",
        "<p>Scrivi <b>tre volte</b>: il giorno dopo, al terzo giorno e al settimo. Ogni messaggio fa una domanda sola, sull'auto che il cliente ha chiesto. Poi chiudi tu la conversazione, con gentilezza.</p>"
        "<h2>Crea i tre messaggi</h2><form class='sx-calc' id='c' onsubmit='return false'><label>Cosa è successo<select id='s'><option value='p'>Ha avuto il prezzo, poi silenzio</option><option value='v'>È venuto a vedere l'auto</option><option value='s'>Non si è presentato all'appuntamento</option><option value='f'>Si è fermato sul finanziamento</option><option value='t'>Si è fermato sulla permuta</option></select></label><div class='sx-due'><label>Nome del cliente<input id='n' type='text' value='Marco' maxlength='40' autocomplete='off'></label><label>Auto<input id='a' type='text' value='Golf grigia' maxlength='60' autocomplete='off'></label></div>"
        + area(G, 12, "Testi da copiare", ini) + "<noscript><p>Senza JavaScript: cambia a mano nome e auto.</p></noscript></form>" + js
        + "<p class='sx-agg'>Nome e auto restano sul tuo dispositivo. I giorni 1, 3 e 7 sono una nostra proposta, non una statistica: provali un mese e cambiali se serve.</p>"
        "<h2>Perché ha smesso di rispondere</h2>" + tabw(["Motivo probabile", "Cosa fare"], [
            ("Ha scritto a cinque venditori insieme", "rispondi prima degli altri e proponi un orario"),
            ("Hai mandato solo una cifra", "aggiungi cosa comprende: passaggio, garanzia, tagliando"),
            ("Il totale era più alto dell'annuncio", "dai subito il prezzo finito, mai a sorpresa"),
            ("Aspetta qualcuno: moglie, banca, chi compra la sua", "chiedi \"cosa ti manca per decidere?\""),
            ("Ha comprato altrove", "saluta bene: un giorno cambierà ancora auto")])
        + "<h2>Cosa non scrivere</h2><ul><li><b>\"Allora?\"</b> o un punto interrogativo da solo</li><li><b>\"Ho altri tre interessati\"</b> se non è vero</li><li><b>\"Ultimo giorno per lo sconto\"</b> e poi lo sconto resta lì</li><li>Tre domande nello stesso messaggio</li><li>Un vocale di due minuti</li></ul>"
        "<p>Una bugia sulla disponibilità si scopre in salone, davanti all'auto. E lì hai perso il cliente davvero.</p>"
        "<h2>Messaggio di servizio o pubblicità?</h2><p>È il confine che conta per la legge.</p>" + tabw(["Messaggio", "Come trattarlo"], [
            ("\"La Golf che hai chiesto è ancora qui\"", "risposta alla sua richiesta"),
            ("\"Confermi la visita di sabato?\"", "servizio"),
            ("\"Non ti piaceva la Golf? Ho una Focus in offerta\"", "pubblicità: <b>serve il consenso</b>"),
            ("\"Sconti di fine mese\" a tutti i vecchi contatti", "pubblicità: <b>serve il consenso</b>")])
        + "<p>La divisione è una nostra lettura pratica della norma. Chi ha chiesto solo un preventivo <b>non è ancora un cliente</b>: l'eccezione del \"soft spam\" parla di dati raccolti durante una vendita e di posta elettronica, quindi non contarci per WhatsApp e SMS. La tabella completa, telefono compreso, è in <a href='/guide/chiamate-ai-clienti-regole'>quando serve il consenso</a>.</p>"
        "<h2>La domanda che risolve tutto</h2><p>Falla mentre il cliente ti sta ancora rispondendo:</p><p>\"Se arriva un'auto simile, vuoi che ti avvisi qui su WhatsApp? Posso scriverti finché non mi dici basta.\"</p><p>Se risponde sì, salva la chat con la data: è la tua prova. In un provvedimento del 2025 il Garante ha ammonito una società che inviava email promozionali con liste comprate, senza riuscire a dimostrare il consenso. Chi dice basta va tolto <b>subito e da tutte le liste</b>.</p>"
        "<h2>Con WhatsApp API il tempo conta doppio</h2><p>Se usi l'app gratuita puoi riscrivere quando vuoi. Con l'API, dopo 24 ore dall'ultimo messaggio del cliente, serve un modello approvato e si paga: circa 2,5 centesimi un avviso, 6,6 una promozione. Dieci clienti ricontattati tre volte costano al massimo 2 €. Fai i tuoi conti con il <a href='/calcolo-costo-messaggi-whatsapp'>calcolo dei messaggi</a>.</p>"
        "<h2>Cosa può fare un assistente AI</h2><ol><li><b>Evitare il silenzio:</b> risponde subito, anche la sera, e propone un orario</li><li><b>Segnare dove si è fermato:</b> prezzo, rata, permuta, visita</li><li><b>Preparare la bozza</b> del messaggio, che tu approvi</li><li><b>Fermarsi</b> quando il cliente dice no</li></ol><p>Lascia a te sconti e trattativa. Se usi ChatGPT per scrivere i testi, prima <a href='/guide/chatgpt-autosalone'>togli i dati del cliente</a>. Il recupero però vale meno della prima risposta: guarda <a href='/calcolo-clienti-persi-autosalone'>quanto ti costano i messaggi persi</a>.</p><p><a class='seo-cta' href='/assistente-ai-concessionarie'>Guarda l'assistente AI per autosaloni</a></p>"
        "<h2>Il foglio del lunedì</h2><p>Bastano cinque colonne: nome, auto, ultimo contatto, dove si è fermato, prossima data. Ogni lunedì conta tre numeri:</p><ul><li>quanti hanno chiesto un prezzo</li><li>quanti hanno ricevuto il secondo messaggio</li><li>quanti hanno risposto dopo il secondo o il terzo</li></ul><p>Dopo un mese sai quale messaggio funziona <b>nel tuo</b> salone. Le percentuali che girano online sono quasi sempre senza fonte: meglio le tue.</p>"
        + G["fonti"]([("Osborne Clarke: il soft spam e l'articolo 130", "https://www.osborneclarke.com/it/insights/soft-spam-italia-stiamo-correttamente-applicando-la-norma"),
                      ("Garante privacy: provvedimento 576 del 25 settembre 2025", "https://www.garanteprivacy.it/home/docweb/-/docweb-display/print/10191282"),
                      ("Garante privacy: provvedimento 89 del 12 febbraio 2026 sul soft spam", "https://www.garanteprivacy.it/garante/doc.jsp?ID=10227039"),
                      ("Velto: costi dei messaggi WhatsApp API, dicembre 2026", "https://www.velto.it/blog/pricing-fatturazione-whatsapp-business-api")]) + AGG,
        [("Quante volte posso riscrivere a un cliente che non risponde?", "Non c'è un numero fissato. Noi consigliamo tre messaggi in una settimana, l'ultimo di chiusura. Se dice basta, ci si ferma subito."),
         ("Posso proporgli un'altra auto?", "Se non te l'ha chiesto è una proposta commerciale: su WhatsApp e SMS serve il consenso. Chiediglielo mentre la conversazione è aperta."),
         ("Meglio telefonare o scrivere?", "Usa il mezzo con cui ti ha contattato. Se ti ha scritto, riscrivi. Se ha chiesto di essere chiamato, chiama.")],
        G["app"]("Messaggi per il cliente che non risponde", P), su=("Assistente AI", "/assistente-ai-concessionarie"))


def _km(x):
    n = x.get("nota") or ""
    v = ([int(a.replace(".", "")) for a in re.findall(r"\b(\d{2,3}\.\d{3}) ?km", n, re.I)] + [int(a) * 1000 for a in re.findall(r"\b(\d{2,3})(?:mila| ?000) ?km", n, re.I)]
         + [int(a.replace(".", "")) for a in re.findall(r"km (?:molto )?alti \((\d{3}\.\d{3})", n, re.I)])
    return v[0] if len(set(v)) == 1 else 0


def chilometri(G):
    P = "guide/vendere-auto-200000-km"
    S = [x for x in G["DATI"] if 200000 <= _km(x) < 500000]
    n, ok, ver, inc = len(S), *(sum(x["esito"] == k for x in S) for k in ("opportunita", "da_verificare", "incidentata"))
    sc = [x for x in S if x["esito"] == "scartata"]
    pz = sum(bool(re.search(r"margin|prezzo|soglia|mercato|gonfiat|rivendita|guadagn|valore", x["nota"], re.I)) for x in sc)
    L = [" ".join(c for c in x.get("controlli") or [] if not re.match(r"Telefonare|Preventivo dal|Visura|Vedere l'auto", c)) for x in S]
    L = [t for t in L if t]
    voci = [("Chilometri reali", r"\bkm\b|chilomet", "foto delle revisioni passate"), ("Tagliandi e storico", r"tagliand|storic|fattur", "fatture in ordine di data"), ("Cambio", r"\bcambio|dsg|tronic|cvt|robot|attuator", "fattura dell'olio, se automatico"),
            ("Frizione e volano", r"frizion|volano", "fattura, o una prova in salita"), ("Turbina, iniettori, filtro, EGR", r"turb|iniett|\bfap|dpf|egr", "lettura errori fatta in officina"), ("Distribuzione", r"distribuz|caten|cinghia", "fattura con data e chilometri")]
    righe = sorted(((round(100 * sum(bool(re.search(r, t, re.I)) for t in L) / len(L)), t, c) for t, r, c in voci), reverse=True)
    num = G["num"]
    js = ("<script>(function(){var g=" + VG + """,v=function(i){return parseFloat(g(i).value)},f=function(x){return Math.round(x).toString().replace(/\\B(?=(\\d{3})+$)/g,".")+" €"};function c(){var p=v("p"),k=v("k"),q=v("q"),h=v("h"),m=v("m"),t=(q-p)/(h-k),r=p+(m-k)*t;if(!(p>0&&q>0&&k>=0&&h>=0&&m>=0)||h==k){g("tot").textContent="–";g("r").textContent="–";g("n").textContent="Completa tutti i campi, con due chilometraggi diversi.";return}if(t>=0){g("tot").textContent="–";g("r").textContent="–";g("n").textContent="L'auto con più chilometri costa uguale o di più: i due annunci non sono confrontabili. Cercane altri.";return}r=Math.max(0,r);g("tot").textContent=f(Math.round(r/50)*50);g("r").textContent=f(-t*1e4);g("n").textContent=m>=Math.min(k,h)&&m<=Math.max(k,h)?"I tuoi chilometri stanno tra i due annunci: la stima è più solida.":"I tuoi chilometri sono fuori dai due annunci: la stima è debole, cerca un annuncio più vicino."}["p","k","q","h","m"].forEach(function(i){g(i).addEventListener("input",c)});c()})()</script>""")
    G["pagina"](P, "Vendere un'auto con 200.000 km: prezzo e consigli · Scovo", "Vendere un'auto con 200.000 km: quanto vale e a chi",
        f"Un'auto con 200.000 km si vende, se il prezzo tiene conto dei chilometri. Calcola quanto togliere e guarda i dati di Scovo su {num(n)} annunci controllati.",
        "<p>Sì, un'auto con 200.000 km <b>si vende</b>. Quello che la blocca di solito è il prezzo, copiato da auto che ne hanno la metà. Le fatture dei lavori fatti valgono più di qualsiasi descrizione.</p>"
        "<h2>Calcola il prezzo con i tuoi chilometri</h2><p>Cerca due annunci della <b>tua</b> auto: stesso motore, stesso cambio, stesso anno, ma chilometri diversi. Il calcolo trova la cifra che sta sulla tua.</p>"
        "<form class='sx-calc' id='c' onsubmit='return false'><div class='sx-due'><label>Annuncio 1: prezzo (€)<input id='p' type='number' min='0' step='100' value='5900' inputmode='numeric'></label><label>Annuncio 1: chilometri<input id='k' type='number' min='0' step='1000' value='150000' inputmode='numeric'></label><label>Annuncio 2: prezzo (€)<input id='q' type='number' min='0' step='100' value='4300' inputmode='numeric'></label><label>Annuncio 2: chilometri<input id='h' type='number' min='0' step='1000' value='230000' inputmode='numeric'></label><label>I chilometri della tua<input id='m' type='number' min='0' step='1000' value='200000' inputmode='numeric'></label></div>"
        f"<div class='sx-out' aria-live='polite'><span>Prezzo da annuncio, circa</span><b class='sx-tot' id='tot' {GR}>4.900 €</b><dl><dt>Ogni 10.000 km in più</dt><dd id='r'>200 €</dd></dl><p id='n' style='margin:10px 0 0'>I tuoi chilometri stanno tra i due annunci: la stima è più solida.</p></div><noscript><p>Senza JavaScript: dividi la differenza di prezzo per la differenza di chilometri, poi moltiplica per i chilometri che separano la tua auto dal primo annuncio.</p></noscript></form>" + js
        + "<p class='sx-agg'>I numeri iniziali sono inventati. Il risultato è un prezzo richiesto, non quello che incasserai: dopo la trattativa si chiude spesso più in basso. Un commerciante paga meno, perché ci mette garanzia e rischio.</p>"
        f"<h2>Cosa dicono i nostri dati</h2><p>Tra ottobre e dicembre 2026 abbiamo controllato <b>{num(n)} annunci</b> di auto con 200.000 km o più. Ecco come li avrebbe guardati chi compra per rivendere:</p>" + G["tab"](["Esito", "Annunci", "Quota"], [
            ("Buon affare", ok, f"{round(100 * ok / n)}%"), ("Da verificare", ver, f"{round(100 * ver / n)}%"), ("Scartata", len(sc), f"{round(100 * len(sc) / n)}%"), ("Incidentata", inc, f"{round(100 * inc / n)}%")])
        + f"<p>Nelle auto scartate, la nota parla di prezzo, valore di mercato o margine in <b>{round(pz / len(sc) * 100)} casi su 100</b>. Il difetto tipico è questo: una quotazione che non tiene conto dei chilometri, quindi troppo alta. Un'auto prezzata giusta passa anche con 250.000 km.</p>"
        "<p class='sx-agg'>Metodo: analisi automatica di testo e foto, con intelligenza artificiale, su annunci soprattutto del Nord Italia e sotto prezzo. Contiamo solo quelli in cui la nota riporta i chilometri. Alcuni sono stati scartati proprio per i chilometri. Non è una fotografia di tutto il mercato.</p>"
        f"<h2>Cosa controlla chi compra</h2><p>In {len(L)} di queste auto abbiamo segnato controlli specifici. Sono le domande che ti faranno: prepara la risposta prima.</p>" + tabw(["Controllo", "Quante volte", "La prova da avere"], [(t, f"{q}%", c) for q, t, c in righe])
        + "<h2>200.000 km sono tanti?</h2><p>Meno di quanto sembra. carVertical calcola che in Italia un'auto fa in media 19.558 km l'anno, alVolante parla di circa 15.000. A quel ritmo 200.000 km si fanno in <b>10-13 anni</b>. Un'auto di otto anni usata in autostrada può stare meglio di una di quindici che ha fatto solo città.</p>"
        "<h2>I lavori che spostano il prezzo</h2>" + tabw(["Lavoro", "Costo indicativo", "Conviene farlo prima?"], [
            ("Cinghia di distribuzione", "kit 40-150 € e manodopera 400-1.000 €", "solo se è scaduta e l'auto vale abbastanza"),
            ("Frizione e volano", "1.000-3.000 €; Facile.it indica fino a 1.000 €", "di solito no: dichiaralo e scala il prezzo"),
            ("Tagliando con filtri", "chiedi un preventivo", "spesso sì: costa poco e si vede in fattura"),
            ("Spia accesa", "prima la diagnosi", "almeno la diagnosi, sempre")])
        + "<p>La regola è semplice: chiedi un preventivo e fai il lavoro solo se alza il prezzo <b>più di quanto costa</b>. Esempio: 600 € di distribuzione su un'auto da 1.500 € quasi mai tornano indietro. Su una da 7.000 € possono evitare uno sconto più grande. Se è già guasta leggi <a href='/guide/vendere-auto-guasta'>vendere un'auto guasta</a>.</p>"
        "<h2>Cosa scrivere nell'annuncio</h2><ul><li><b>I chilometri veri nel titolo.</b> Chi li scopre al telefono non viene</li><li>Cosa è stato cambiato, con data e chilometri: \"distribuzione a 165.000 km, fattura\"</li><li>L'uso: \"quasi tutta autostrada, casa-lavoro\"</li><li>L'ultima revisione, con il dato registrato</li><li>Un difetto detto subito: rende credibile tutto il resto</li></ul><p>Il testo completo lo componi con il <a href='/guide/testo-annuncio-auto'>generatore di annunci</a>. Per provare i chilometri guarda <a href='/guide/chilometri-scalati-auto-usata'>dove si leggono</a>.</p>"
        "<h2>A chi venderla</h2>" + tabw(["A chi", "Quando ha senso"], [
            ("<b>Privato</b>", "fatture complete, auto in ordine, hai qualche settimana"),
            ("<b>Commerciante</b>", "vuoi chiudere in fretta. Guarda <a href='/guide/vendere-auto-a-commerciante'>come funziona</a>"),
            ("<b>Permuta</b>", "compri un'altra auto: controlla che non alzino quel prezzo"),
            ("<b>Demolizione</b>", "il lavoro da fare costa più dell'auto: fai il <a href='/guide/vendere-o-demolire-auto'>conto</a>")])
        + "<p>Un commerciante che vende a un privato deve dare la <a href='/guide/garanzia-auto-usata-commerciante'>garanzia</a>. Con tanti chilometri il rischio sale, e lo toglie dalla sua offerta. Non è per forza un insulto: è il costo di quel rischio.</p>"
        "<h2>Ti conviene aspettare?</h2><p>Se la usi ogni giorno, i chilometri salgono e il prezzo scende. Con l'esempio del calcolo, altri 15.000 km costano 300 €, oltre a un anno in più di età. Il resto lo vedi nel <a href='/calcolo-svalutazione-auto'>calcolo della svalutazione</a>.</p>"
        + G["fonti"]([("carVertical: chilometri medi annui, gennaio 2026", "https://www.carvertical.com/it/blog/chilometraggio-medio-annuo-auto"),
                      ("alVolante: quanto vale l'auto usata, luglio 2026", "https://www.alvolante.it/da_sapere/auto-usate/quanto-vale-tua-auto-usata-guida-alla-quotazione-giusta-415637"),
                      ("AutoSuperMarket: cinghia di distribuzione, dicembre 2026", "https://autosupermarket.it/magazine/manutenzione-cura-auto/cinghia-distribuzione"),
                      ("AutoSuperMarket: volano, dicembre 2026", "https://autosupermarket.it/magazine/manutenzione-cura-auto/volano-auto-sintomi-guasto"),
                      ("Facile.it: costo della frizione", "https://www.facile.it/mondo-auto/guida/quanto-costa-cambiare-la-frizione.html")])
        + "<p class='sx-agg'>Aggiornato il 2 gennaio 2027. Puoi citare i dati indicando Scovo e il link a questa pagina.</p>",
        [("Quanto si svaluta un'auto ogni 10.000 km?", "Dipende da modello ed età: non c'è una cifra valida per tutte. Confronta due annunci uguali con chilometri diversi e dividi la differenza."),
         ("I commercianti comprano auto con 200.000 km?", "Sì, se il prezzo lascia spazio per i lavori e la garanzia. Nei nostri controlli alcune auto sono passate anche oltre i 250.000 km."),
         ("Meglio un'auto con tanti km o una vecchia con pochi?", "Contano le prove di manutenzione. Un'auto ferma per anni può avere gomme, freni e liquidi da rifare anche con pochi chilometri.")],
        G["app"]("Prezzo di un'auto in base ai chilometri", P), su=G["SU"])


def chiave(G):
    P = "guide/vendere-auto-una-sola-chiave"
    js = ("<script>(function(){var g=" + VG + """;function c(){var r=g("t").value.split("-"),a=+r[0],b=+r[1],s=Math.max(0,parseFloat(g("s").value)||0);g("r").textContent=a+"-"+b+" €";g("tot").textContent=s>b?"Fai la copia":s<a?"Lascia lo sconto":"Chiedi un preventivo";g("n").textContent=s>b?"Anche al prezzo più alto la chiave costa meno dello sconto che ti chiedono.":s<a?"Lo sconto richiesto è più basso del costo della chiave.":"Lo sconto sta dentro la forbice dei costi: decide il preventivo per la tua auto."}["t","s"].forEach(function(i){g(i).addEventListener("input",c);g(i).addEventListener("change",c)});""" + G["COPIA"] + "c()})()</script>")
    testo = """CONSEGNA DELLE CHIAVI

Veicolo: [marca e modello], targa [targa]

Il venditore consegna all'acquirente n. 1 chiave del veicolo.
La seconda chiave: [è stata smarrita il ... / non è mai stata ricevuta dal venditore / è stata rubata il ..., denuncia del ...].
Il venditore dichiara di non avere altre chiavi o telecomandi e si impegna a consegnarli se li ritrova.
L'acquirente ne è informato e ne ha tenuto conto nel prezzo.

Luogo, data e ora della consegna: [...]
Firma del venditore          Firma dell'acquirente"""
    G["pagina"](P, "Vendere l'auto con una sola chiave: costi e testo · Scovo", "Vendere l'auto con una sola chiave: farne un'altra o scontare?",
        "Si può vendere, ma chi compra chiederà uno sconto. Guarda quanto costa la seconda chiave, confronta le due cifre e copia la frase per il contratto.",
        "<p>Sì, puoi vendere l'auto con una sola chiave: il passaggio di proprietà si fa con i documenti, non con le chiavi. Devi però <b>dirlo subito e scriverlo</b>. Una copia costa da 10 a 500 €, secondo il tipo, e spesso conviene rispetto allo sconto che ti chiedono.</p>"
        "<h2>Copia o sconto?</h2><form class='sx-calc' id='c' onsubmit='return false'><div class='sx-due'><label>Che chiave è<select id='t'><option value='10-30'>Solo metallo, auto vecchia</option><option value='50-120'>Con chip, senza tasti</option><option value='100-250' selected>Con telecomando</option><option value='200-500'>Senza chiave, si avvia con il tasto</option></select></label><label>Sconto che ti chiedono (€)<input id='s' type='number' min='0' step='50' value='300' inputmode='numeric'></label></div>"
        f"<div class='sx-out' aria-live='polite'><span>Cosa conviene</span><b class='sx-tot' id='tot' {GR}>Fai la copia</b><dl><dt>Costo indicativo della chiave</dt><dd id='r'>100-250 €</dd></dl><p id='n' style='margin:10px 0 0'>Anche al prezzo più alto la chiave costa meno dello sconto che ti chiedono.</p></div><noscript><p>Senza JavaScript: confronta lo sconto con la tabella dei costi qui sotto.</p></noscript></form>"
        "<p class='sx-agg'>Costi indicati da Facile.it nel 2026. Sono cifre di massima: su alcuni modelli, soprattutto in concessionaria, si spende di più. Motor1 parla di casi fino a 1.000 €.</p>"
        "<h2>Quanto costa e quanto ci vuole</h2>" + tabw(["Tipo di chiave", "Costo", "Tempo"], [
            ("Solo metallo", "10-30 €", "pochi minuti"), ("Con chip (transponder)", "50-120 €", "30-60 minuti"), ("Con telecomando", "100-250 €", "1-2 ore"), ("Chiave elettronica, avvio a tasto", "200-500 €", "anche diversi giorni")])
        + "<p>Centri specializzati e officine di solito costano meno della concessionaria. Portati documento d'identità, libretto e <b>la chiave che hai</b>: farne una partendo da una che funziona è molto più semplice. Se perdi anche quella servono i codici o un lavoro sulla centralina.</p><p>Quindi falla prima di vendere, non dopo averle perse tutte e due.</p>"
        "<h2>Perché chi compra si preoccupa</h2><ol><li><b>Qualcuno potrebbe avere l'altra.</b> Una chiave in giro apre l'auto sotto casa del nuovo proprietario</li><li><b>L'assicurazione furto.</b> Molte polizze chiedono di restituire tutte le chiavi. Nel 2016 la Cassazione, sentenza 14422, ha dato ragione alla compagnia che non pagava: la seconda chiave mancava e lo smarrimento era stato dichiarato solo dopo il furto</li><li><b>Il dubbio sulla provenienza.</b> L'ACI scrive che una sola chiave non indica per forza un'irregolarità, ma va spiegata prima della firma</li></ol>"
        "<h2>Se la seconda chiave è persa o rubata</h2><ul><li><b>Rubata:</b> fai denuncia</li><li><b>Persa:</b> le guide non dicono tutte la stessa cosa. alVolante consiglia la denuncia sempre, Automoto scriveva nel 2021 che non serve. Se hai la copertura furto falla: costa solo tempo</li><li>Avvisa la tua compagnia <b>adesso</b>, non il giorno di un eventuale furto</li><li>Chiedi a officina o concessionaria se la vecchia chiave si può <b>disattivare</b>: su molte auto con chip si riprogramma il sistema</li></ul><p>La ricevuta della riprogrammazione è la risposta migliore alla domanda \"e l'altra dov'è?\".</p>"
        "<h2>La frase da mettere nel contratto</h2><p>Protegge tutti e due: tu dimostri di averlo detto, chi compra ha un foglio da mostrare alla sua assicurazione.</p><form class='sx-calc' onsubmit='return false'>" + area(G, 13, "Testo da adattare", testo) + "</form>" + js
        + "<p class='sx-agg'>Schema di Scovo. Quello che scrivi resta sul tuo dispositivo. Aggiungilo al <a href='/guide/contratto-vendita-auto-privati'>contratto tra privati</a>.</p>"
        "<h2>Cosa scrivere nell'annuncio</h2><p>\"Una sola chiave, funzionante. La seconda è stata smarrita nel 2024. Prezzo già adeguato.\" Bastano tre frasi. Chi chiama lo sa già e la trattativa non riparte da zero davanti all'auto.</p>"
        "<h2>Se compri tu, privato o commerciante</h2><ul><li>Chiedi la seconda chiave <b>prima</b> di parlare di prezzo</li><li>Prova quella che c'è: apertura, chiusura, avviamento, baule</li><li>Controlla che chi vende sia l'intestatario con una <a href='/guide/visura-pra-auto'>visura PRA</a></li><li>Scrivi alla compagnia, prima di firmare la polizza furto, che le chiavi sono una. Conserva la risposta</li><li>Se sei un commerciante metti il costo nel <a href='/calcolo-margine-auto-usata'>calcolo del margine</a>: il tuo cliente ne vorrà due</li></ul>"
        "<h2>Occhio alle chiavi non duplicabili</h2><p>Alcuni antifurti meccanici che bloccano lo sterzo, come il Block Shaft, hanno chiavi proprie. Secondo SicurAUTO quelle dei modelli recenti non si copiano: si cambia il cilindro, con due chiavi nuove. Se la tua auto ne ha uno, chiedi il preventivo prima di promettere la seconda.</p>"
        "<p>Ti manca anche un documento? Ecco cosa fare con <a href='/guide/certificato-di-proprieta-smarrito'>certificato o libretto persi</a>.</p>"
        + G["fonti"]([("Facile.it: rifare le chiavi dell'auto, marzo 2026", "https://www.facile.it/assicurazioni/guida/rifare-le-chiavi-dell-auto.html"),
                      ("Motor1: quanto costa una chiave moderna, luglio 2026", "https://it.motor1.com/features/802493/chiave-auto-moderna-costo/"),
                      ("Automobilista.it: duplicare le chiavi, settembre 2026", "https://www.automobilista.it/come-duplicare-le-chiavi-dellauto-in-sicurezza-e-quanto-costa/"),
                      ("L'Automobile (ACI): i controlli prima dell'acquisto, luglio 2026", "https://www.lautomobile.aci.it/?p=47066"),
                      ("Studio Cataldi: Cassazione 14422/2016", "https://www.studiocataldi.it/articoli/22801-furto-auto-se-non-consegni-la-doppia-chiave-l-assicurazione-non-ti-paga.asp"),
                      ("alVolante: furto e doppie chiavi, 2016", "https://www.alvolante.it/news/furto-d-auto-niente-doppie-chiavi-niente-risarcimento-347671"),
                      ("Automoto: duplicazione delle chiavi, 2021", "https://www.automoto.it/news/duplicazione-chiavi-auto-come-fare-la-copia-chiavi-corretta-senza-e-con-immobilizer.html"),
                      ("SicurAUTO: chiave Block Shaft, 2021", "https://www.sicurauto.it/ricambi-e-accessori/tecnica-e-manutenzione/duplicato-chiave-block-shaft-come-ottenere-una-copia/")]) + AGG,
        [("È obbligatorio consegnare due chiavi quando si vende l'auto?", "Il passaggio si registra con i documenti, non con le chiavi. Se però prometti due chiavi e ne dai una, chi compra può contestarlo: scrivi quante ne consegni."),
         ("Quanto posso chiedere di sconto se manca la seconda chiave?", "Parti dal costo della copia per quel modello: da 10 a 500 euro secondo il tipo. Un preventivo scritto chiude la discussione."),
         ("L'assicurazione paga il furto con una sola chiave?", "Dipende dalla polizza. Molte chiedono tutte le chiavi: comunica per iscritto che ne hai una sola prima che succeda qualcosa.")],
        G["app"]("Seconda chiave: copia o sconto", P), su=G["SU"])
