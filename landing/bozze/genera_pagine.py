"""Bozze SEO del 22/12 (settimana 1). Scrive in landing/bozze/sito/ e landing/bozze/cyber/. NIENTE va online da qui:
si pubblica solo spostando le pagine in landing/public (e nella sitemap) dopo l'ok del titolare.
    python landing/bozze/genera_pagine.py"""
import os, sys, json, html
from pathlib import Path
os.environ["PUBLIC_URL"] = "https://scovo.online"
QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI.parents[1]))
from dealfinder.web import seo
APP = "https://scovo.onrender.com"
SITO, CYBER = QUI / "sito", QUI / "cyber"

def par(sezioni):
    out = ""
    for t, c in sezioni:
        out += f"<h2>{t}</h2>"
        out += ("<ul>" + "".join(f"<li>{x}</li>" for x in c) + "</ul>") if isinstance(c, list) else f"<p>{c}</p>"
    return out

def pagina(slug, titolo, desc, h1, intro, sezioni, faq, cta="", nome=None):
    fh, fld = seo._faq_html(faq)
    corpo = f"<h1>{h1}</h1><p>{intro}</p>{cta}{par(sezioni)}{fh}{cta}"
    h = seo._pagina(f"/{slug}", titolo, desc, corpo, [x for x in [fld] if x], [("Scovo", "/"), (nome or h1, f"/{slug}")])
    h = h.replace('href="/#/', f'href="{APP}/#/')
    f = SITO / slug / "index.html"; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(h)

CTA_C = f'<p><a class="seo-cta" href="{APP}/#/entra">Guarda le auto su Scovo</a></p>'
CTA_AI = f'<p><a class="seo-cta" href="{APP}/#/entra">Chiedi l\'accesso</a></p>'

pagina("auto-per-commercianti", "Auto per commercianti da privati, a Milano e in Lombardia",
  "Auto usate di privati sotto prezzo per commercianti: prezzo di mercato, pezzi e guadagno già calcolati. Base 100 € al mese, primo mese a metà prezzo.",
  "Auto per commercianti, direttamente dai privati",
  "Scovo legge ogni giorno gli annunci dei privati a Milano e in Lombardia e ti mostra solo le auto con un margine. Per ognuna trovi già fatti i conti: mercato, pezzi, spese e guadagno.",
  [("Cosa trovi in ogni scheda", ["Il prezzo delle auto simili in vendita in zona", "Una rivendita prudente, 10% sotto il mercato", "I pezzi da cambiare, stimati da foto e descrizione", "Il guadagno, già tolti tagliando e pulizia (al massimo 200 €)", "Cosa chiedere al venditore prima di partire"]),
   ("Diverso da stock e aste", "Negli stock e nelle aste compri da altri operatori o da flotte. Qui parli con il proprietario: vedi l'auto dal vivo e tratti tu il prezzo. In cambio devi muoverti in fretta, perché le occasioni durano poco."),
   ("Al massimo 7 commercianti per auto", "Dopo 7 contatti l'auto sparisce dall'elenco. Così il venditore non riceve decine di telefonate e chi arriva prima tratta meglio."),
   ("Quanto costa", "Base: 100 € al mese. Max: 200 € al mese, con gli appuntamenti fissati da noi. IVA inclusa, primo mese al 50%, disdici quando vuoi.")],
  [("Le auto sono solo di privati?", "Sì. Gli annunci dei concessionari servono solo come prezzo di confronto."),
   ("Il guadagno è garantito?", "No, è una stima prudente. L'auto va sempre vista dal vivo prima di comprarla."),
   ("Che zone coprite?", "Milano, Monza e Brianza, Bergamo, Brescia, Como, Varese, Lecco, Lodi, Pavia, Cremona e Novara.")], CTA_C, "Auto per commercianti")

pagina("assistente-ai-concessionarie", "Assistente AI per concessionarie e autosaloni",
  "L'assistente AI che risponde ai clienti del salone su WhatsApp, Instagram, Messenger e TikTok, propone gli orari liberi e prepara i preventivi. Decidi tu cosa parte.",
  "L'assistente AI che risponde ai clienti del tuo autosalone",
  "Un cliente scrive mentre sei in prova su strada. L'assistente risponde con i dati veri delle tue auto, propone un orario libero e ti avvisa quando serve una tua decisione.",
  [("Cosa fa", ["Risponde su WhatsApp, Instagram, Messenger e TikTok", "Usa prezzo, chilometri, anno e versione delle auto che hai in vendita", "Fissa le visite solo negli orari liberi della tua agenda", "Prepara il preventivo e te lo fa approvare", "Di notte manda una sola risposta breve, salvo tua scelta diversa"]),
   ("Cosa non fa da solo", "Sconti, permute, finanziamenti e reclami passano sempre a te. Se un dato non c'è nel gestionale, l'assistente non lo inventa: ti gira la domanda."),
   ("Il cliente sa con chi parla", "Nel primo messaggio l'assistente si presenta come assistente virtuale. Quando vuoi, prendi tu la conversazione e lui si ferma."),
   ("Un esempio", "Cliente: «La Golf è ancora disponibile? Posso vederla sabato?» L'assistente controlla auto e agenda, propone gli orari liberi di sabato e, quando il cliente sceglie, segna la visita.")],
  [("Può sbagliare un prezzo?", "I numeri devono venire dal gestionale o dal messaggio del cliente. Se non è così, la risposta non parte e la domanda arriva a te."),
   ("Sostituisce i venditori?", "No. Toglie le domande ripetitive e gli orari da fissare. La trattativa resta a voi."),
   ("Devo cambiare numero WhatsApp?", "Dipende da come è configurato oggi il tuo numero: lo controlliamo insieme prima di partire.")], CTA_AI, "Assistente AI")

G = [
("guide/vendere-auto-subito", "Vendere l'auto subito: le strade e i tempi", "Come vendere l'auto in fretta: privato, commerciante o permuta, cosa preparare prima e come non svenderla.", "Come vendere l'auto subito senza svenderla",
 "Per vendere in fretta contano tre cose: prezzo giusto, documenti pronti e risposte veloci. Ecco come scegliere la strada adatta.",
 [("Privato, commerciante o permuta", ["<b>Privato:</b> di solito paga di più, ma servono tempo, telefonate e prove su strada", "<b>Commerciante:</b> più veloce, ma offre meno perché deve sistemare e rivendere l'auto", "<b>Permuta:</b> comoda se compri un'altra auto; confronta il valore dell'usato, non solo lo sconto"]),
  ("Cosa preparare oggi", ["Documento Unico o libretto", "Data dell'ultima revisione", "Fatture dei tagliandi", "Seconda chiave", "10-15 foto alla luce, difetti compresi"]),
  ("Il prezzo", "Guarda auto uguali per anno, chilometri e versione nella tua zona. I prezzi degli annunci sono richieste: quello finale è spesso più basso. Se hai fretta, parti da una cifra realistica invece di abbassarla ogni settimana."),
  ("L'errore che fa perdere più tempo", "Nascondere un difetto. Chi viene a vedere l'auto lo scopre, tratta al ribasso o se ne va. Scrivilo subito, con una foto.")],
 [("Conviene riparare l'auto prima di venderla?", "Solo se la spesa è piccola e si vede. Per i lavori grossi spesso conviene dichiarare il difetto e scendere di prezzo."), ("Posso vendere senza revisione?", "Sì, ma l'auto non può circolare normalmente e il compratore ne terrà conto nel prezzo.")]),
("guide/vendere-auto-incidentata", "Vendere un'auto incidentata: come fare e cosa dichiarare", "Vendere un'auto incidentata o danneggiata: foto, preventivo, cosa scrivere nell'annuncio e a chi conviene rivolgersi.", "Vendere un'auto incidentata",
 "Un'auto incidentata si può vendere anche senza ripararla. La cercano carrozzieri e commercianti, che sanno quanto costa sistemarla.",
 [("Prima di chiedere un'offerta", ["Fotografa il danno da vicino e da lontano", "Fotografa anche i lati sani e gli interni", "Scrivi se gli airbag sono esplosi", "Scrivi se l'auto si accende e si muove", "Se ce l'hai, allega il preventivo della carrozzeria"]),
  ("Ripararla o venderla così", "Fai questo conto: valore dell'auto sistemata, meno riparazione, meno il tempo per venderla. Se resta poco più dell'offerta che hai oggi, venderla così è la scelta più semplice."),
  ("Dichiara il danno", "Scrivi il danno nell'annuncio e nell'accordo di vendita. Ti protegge da contestazioni dopo la consegna."),
  ("Se c'è un'assicurazione di mezzo", "Se il risarcimento è ancora aperto, senti la compagnia o il perito prima di vendere: potrebbero dover vedere l'auto.")],
 [("Un'auto che non parte si può vendere?", "Sì. Chiarisci subito chi paga il trasporto."), ("Devo dire di un vecchio incidente già riparato?", "Sì, se ne sei a conoscenza e ha riguardato parti importanti: dirlo prima evita contestazioni.")]),
("guide/vendere-auto-a-commerciante", "Vendere l'auto a un commerciante: come funziona", "Come vendere l'auto a un commerciante in sicurezza: valutazione, pagamento, passaggio di proprietà e controlli da fare.", "Vendere l'auto a un commerciante",
 "Il commerciante compra per rivendere: offre meno di un privato, ma decide in fretta. Ecco come gestire la trattativa e la consegna.",
 [("Perché offre meno", "Dal prezzo di rivendita deve togliere riparazioni, tagliando, spese, garanzia al cliente finale e il suo guadagno. Conoscere questo conto ti aiuta a capire se l'offerta è corretta."),
  ("Prima di accettare", ["Chiedi almeno due o tre offerte", "Verifica ragione sociale e partita IVA", "Fatti scrivere il prezzo e chi paga il passaggio", "Diffida di chi abbassa molto il prezzo al momento del ritiro senza un motivo nuovo"]),
  ("Pagamento e consegna", ["Bonifico: aspetta l'accredito sul conto, non basta la ricevuta", "Assegno circolare: verificalo con la banca che lo ha emesso, a un numero trovato da te", "Consegna auto, chiavi e documenti solo dopo pagamento e firma"]),
  ("Dopo la vendita", "Chiedi copia dell'atto e controlla che il passaggio sia stato registrato. Poi avvisa l'assicurazione per sospendere o spostare la polizza.")],
 [("Quante offerte conviene chiedere?", "Due o tre bastano per capire il prezzo reale."), ("Il commerciante può ritirare l'auto a casa?", "Spesso sì. Concorda prima pagamento e firme: il ritiro viene per ultimo.")]),
("guide/quanto-vale-la-mia-auto", "Quanto vale la mia auto? Come calcolarlo da solo", "Come capire quanto vale la tua auto usata in 10 minuti: annunci simili, chilometri, difetti e differenza tra prezzo richiesto e venduto.", "Quanto vale la mia auto?",
 "Il valore di un'auto è il prezzo a cui auto uguali si vendono davvero nella tua zona. Puoi stimarlo in circa 10 minuti.",
 [("Il metodo in 5 passi", ["Cerca stessa marca, modello, motore e cambio", "Tieni solo auto con un anno in più o in meno", "Tieni solo chilometri simili ai tuoi", "Togli il più caro e il più economico, poi fai la media", "Sottrai i lavori da fare"]),
  ("Prezzo richiesto e prezzo di vendita", "Gli annunci mostrano quanto chiede il venditore. Dopo la trattativa si chiude spesso più in basso. Un'auto online da mesi di solito è troppo cara: non usarla come riferimento."),
  ("Cosa sposta il prezzo", ["Tagliandi documentati e un solo proprietario: in su", "Incidenti, spie accese, gomme finite: in giù", "Cambio automatico e versione richiesta: spesso in su", "Limiti alla circolazione per i vecchi diesel: in giù"]),
  ("Due prezzi, due obiettivi", "Chi ha tempo parte dalla media di mercato. Chi ha fretta scende sotto la media, perché deve convincere un commerciante o il primo privato che chiama.")],
 [("Le quotazioni online sono affidabili?", "Sono un buon punto di partenza, ma non vedono lo stato reale della tua auto. Confrontale con gli annunci della zona."), ("I tagliandi contano?", "Sì, soprattutto su auto con molti chilometri: danno fiducia e riducono la trattativa.")]),
]
for g in G: pagina(*g, nome=g[3])


# ---- 22/12 pomeriggio: secondo pacchetto privati (fonti controllate: ACI, Polizia di Stato, Quattroruote)
G2 = [
("guide/documenti-per-vendere-auto", "Documenti per vendere l'auto: la lista completa", "Quali documenti servono per vendere un'auto usata, chi autentica la firma, il termine dei 60 giorni e cosa controllare dopo la vendita.", "Documenti per vendere l'auto",
 "Servono i documenti dell'auto, i tuoi e un atto di vendita con la tua firma autenticata. Preparali prima dell'annuncio: chi compra decide più in fretta.",
 [("Cosa preparare", ["Documento Unico, oppure carta di circolazione e certificato di proprietà (anche digitale)", "Documento d'identità valido e codice fiscale", "Se l'auto è cointestata, i documenti di tutti gli intestatari", "Data dell'ultima revisione e fatture dei tagliandi", "Tutte le chiavi"]),
  ("La firma", "La tua firma sull'atto di vendita va autenticata. Si fa agli sportelli abilitati, per esempio al PRA o in un'agenzia di pratiche auto. Se la fai allo sportello del PRA, il passaggio si chiede subito, nello stesso momento."),
  ("Il termine dei 60 giorni", "Il passaggio va richiesto entro 60 giorni dall'autentica della firma. Oltre si può ancora fare, ma con sanzioni. Per chi vende è meglio chiudere tutto lo stesso giorno: finché il passaggio non è registrato, multe e bollo possono arrivare ancora a te."),
  ("Dopo la vendita", ["Chiedi una copia dell'atto", "Controlla che l'auto non risulti più intestata a te", "Avvisa l'assicurazione per sospendere, trasferire o chiudere la polizza", "Togli Telepass, permessi e account collegati all'auto"])],
 [("Chi paga il passaggio di proprietà?", "Di solito chi compra, ma si può concordare diversamente. Scrivetelo nell'accordo."), ("Ho perso il libretto: posso vendere?", "Prima va chiesto il duplicato. Rivolgiti a un'agenzia di pratiche auto o allo sportello competente.")]),
("guide/vendere-auto-fermo-amministrativo", "Vendere un'auto con fermo amministrativo: si può?", "Si può vendere un'auto con fermo amministrativo? Cosa comporta per chi compra, come verificare il fermo con la visura PRA e come toglierlo.", "Vendere un'auto con fermo amministrativo",
 "Sì, si può vendere, ma il fermo resta sull'auto e chi compra non può usarla finché non viene tolto. Va detto prima, per iscritto.",
 [("Cosa significa in pratica", ["L'auto non può circolare", "Non può restare parcheggiata su strada: va tenuta in uno spazio privato", "Il vincolo passa con l'auto, anche se cambia proprietario", "Per demolirla o esportarla, chiedi prima al PRA cosa è permesso nel tuo caso"]),
  ("Come controllare", "Fai una visura al PRA con la targa: costa circa 6 euro e si può chiedere online sul sito ACI o in agenzia. Mostra anche ipoteche e altri vincoli."),
  ("Come toglierlo", "Si paga il debito all'ente che lo ha chiesto, oppure si concorda una rateizzazione. Dopo il pagamento verifica con una nuova visura che il fermo sia stato davvero cancellato."),
  ("Se vuoi vendere subito", "Scrivi nell'annuncio che c'è il fermo e l'importo del debito. Un accordo possibile è usare parte del prezzo per chiudere il debito il giorno della vendita. In questo caso fatti seguire da un'agenzia di pratiche auto.")],
 [("Posso non dirlo a chi compra?", "No. Il fermo si vede con una visura e nasconderlo può portare a richieste di rimborso o all'annullamento della vendita."), ("Un commerciante la compra lo stesso?", "Alcuni sì, scalando il debito dal prezzo. Altri chiedono di togliere prima il fermo.")]),
("guide/vendere-auto-con-finanziamento", "Vendere un'auto con finanziamento in corso: come fare", "Come vendere un'auto con il finanziamento ancora aperto: cosa controllare nel contratto, conteggio estintivo e vincoli da cancellare.", "Vendere un'auto con il finanziamento in corso",
 "Spesso si può, ma dipende dal contratto. La prima cosa da capire è se l'auto è libera o se la finanziaria ha un vincolo sulla proprietà.",
 [("I tre casi", ["<b>Prestito senza vincoli sull'auto:</b> puoi vendere e continuare a pagare le rate", "<b>Ipoteca o riserva di proprietà:</b> di solito va chiuso il debito e cancellato il vincolo", "<b>Leasing:</b> l'auto è della società di leasing finché non la riscatti"]),
  ("I passi", ["Rileggi il contratto e cerca ipoteca o riserva di proprietà", "Fai una visura al PRA per vedere i vincoli registrati", "Chiedi alla finanziaria il conteggio estintivo, per iscritto", "Confronta la cifra con il prezzo che puoi ottenere", "Chiudi il debito e verifica la cancellazione del vincolo"]),
  ("Muoviti in anticipo", "Il conteggio estintivo può richiedere giorni o settimane. Chiedilo prima di mettere l'annuncio, così non perdi il compratore."),
  ("Se il debito supera il prezzo", "La differenza la devi mettere tu. Valuta se conviene aspettare qualche rata in più.")],
 [("Chi compra può prendersi il mio finanziamento?", "Solo se la finanziaria accetta. Un accordo privato non ti libera dalle rate."), ("C'è una penale per chiudere prima?", "Può esserci: è indicata nel contratto e nel conteggio estintivo.")]),
("guide/truffe-vendita-auto", "Truffe quando vendi l'auto: come riconoscerle", "Assegni circolari falsi, finti acquirenti, link per false visure: le truffe più comuni a chi vende l'auto e come evitarle.", "Le truffe a chi vende l'auto",
 "La regola che ne blocca la maggior parte è una: auto, chiavi e firma solo quando i soldi sono verificati dalla tua banca.",
 [("L'assegno circolare falso", "È la truffa più nota: sembra vero e te ne accorgi quando la banca lo rifiuta. Fattelo emettere davanti a te in filiale, oppure chiama la banca emittente a un numero cercato da te, non quello scritto sull'assegno."),
  ("Il finto acquirente", ["Non tratta sul prezzo e non vuole vedere l'auto", "Dice di essere all'estero e manda un corriere", "Ti chiede di pagare spese o documenti in anticipo", "Offre più del dovuto e chiede indietro la differenza"]),
  ("Il link per la visura", "Qualcuno ti chiede di comprare un rapporto sull'auto da un sito che ti manda lui. Non inserire i dati della carta: la visura si fa dal sito ACI o in agenzia."),
  ("Codici e password", "Per ricevere un bonifico basta l'IBAN. Nessun compratore ha bisogno di codici, password o foto della tua carta."),
  ("Se è già successo", "Chiama subito la banca e fai denuncia. Conserva messaggi, numeri, annuncio e copia dell'assegno.")],
 [("Il bonifico istantaneo è sicuro?", "Controlla l'accredito dalla tua app, mai dalla schermata che ti mostra l'altra persona."), ("Posso far provare l'auto?", "Sì, ma sali anche tu, controlla la patente e verifica prima cosa copre la tua assicurazione.")]),
("guide/foto-annuncio-auto", "Foto per vendere l'auto: le 15 da fare con il telefono", "Le 15 foto che servono per vendere l'auto più in fretta, fatte con il telefono: ordine, luce, difetti e errori da evitare.", "Le 15 foto per vendere l'auto",
 "Bastano un telefono, la luce del giorno e 15 minuti. Le foto complete riducono le domande inutili e le visite a vuoto.",
 [("Prima di iniziare", ["Lava l'auto e svuota l'abitacolo", "Cerca uno sfondo pulito e luce uniforme, senza sole diretto", "Tieni il telefono in orizzontale, all'altezza dei fari", "Pulisci l'obiettivo"]),
  ("Le 15 foto, in ordine", ["Tre quarti davanti, lato guida", "Davanti", "Lato guida", "Tre quarti dietro, lato passeggero", "Dietro", "Lato passeggero", "Una ruota da vicino, con il battistrada", "Posto guida", "Cruscotto acceso, con i chilometri", "Schermo e comandi", "Sedili davanti", "Sedili dietro", "Bagagliaio", "Vano motore", "Il difetto più evidente"]),
  ("I difetti vanno mostrati", "Una foto da vicino e una da lontano per ogni graffio o ammaccatura. Chi arriva sa già cosa trova e la trattativa parte da un prezzo realistico."),
  ("Cosa non pubblicare", "Copri la targa, se preferisci, e non mostrare libretto, indirizzo di casa o documenti. Evita filtri e foto prese da internet.")],
 [("Serve un video?", "Aiuta: 30 secondi con motore acceso e un giro attorno all'auto bastano."), ("Qual è la foto più importante?", "La prima, tre quarti davanti: è quella che si vede nell'elenco degli annunci.")]),
]
for g in G2: pagina(*g, nome=g[3])

# ------------------------------------------------ Pronto Intervento Cyber (sito separato)
TEL, TELV = "+393482425633", "348 242 5633"
def cyber(slug, titolo, desc, h1, intro, passi_t, passi, sez, faq):
    url = "/" + slug
    ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}
    nav = "".join(f'<a href="{u}">{n}</a>' for u, n in [("/", "Emergenza"), ("/server-sotto-attacco", "Server"), ("/sito-hackerato", "Sito"), ("/ransomware-cosa-fare", "Ransomware")])
    h = f"""<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{titolo}</title><meta name="description" content="{desc}"><meta name="robots" content="noindex,nofollow">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<style>:root{{--i:#14202b;--m:#51606d;--b:#fff;--c:#eef3f6;--r:#b3261e}}*{{box-sizing:border-box}}body{{margin:0;font:18px/1.55 system-ui,sans-serif;color:var(--i);background:var(--b)}}
main,header>div,footer{{max-width:760px;margin:auto;padding:0 20px}}header{{border-bottom:1px solid #d6dfe5}}header>div{{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:center;padding-top:14px;padding-bottom:14px}}
header b{{margin-right:auto}}header a{{color:var(--m);text-decoration:none;font-size:16px;padding:6px 0}}h1{{font-size:clamp(32px,7vw,50px);line-height:1.08;margin:44px 0 14px;letter-spacing:-.02em}}h2{{font-size:25px;line-height:1.2;margin:42px 0 10px}}
.tel{{display:inline-block;background:var(--r);color:#fff;text-decoration:none;font-weight:700;font-size:21px;padding:16px 24px;border-radius:10px;margin:10px 0 4px}}.n{{color:var(--m);font-size:16px}}
ol.p{{background:var(--c);border-radius:14px;padding:22px 22px 22px 46px}}ol.p li,ul li{{margin:9px 0}}details{{border-bottom:1px solid #d6dfe5;padding:13px 0}}summary{{font-weight:600;cursor:pointer}}footer{{color:var(--m);font-size:15px;padding-top:50px;padding-bottom:40px}}</style></head>
<body><header><div><b>Pronto Intervento Cyber</b>{nav}</div></header><main><h1>{h1}</h1><p>{intro}</p>
<a class="tel" href="tel:{TEL}">Chiama {TELV}</a><p class="n">Rispondiamo 24 ore su 24, anche nei festivi.</p>
<h2>{passi_t}</h2><ol class="p">{''.join(f'<li>{x}</li>' for x in passi)}</ol>{par(sez)}
<h2>Domande frequenti</h2>{''.join(f'<details><summary>{q}</summary><p>{a}</p></details>' for q, a in faq)}
<p><a class="tel" href="tel:{TEL}">Chiama {TELV}</a></p></main><footer>Pronto Intervento Cyber</footer></body></html>"""
    f = CYBER / (slug or ".") / "index.html"; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(h)
OBBL = ("Se ci sono dati personali", "Se l'attacco ha toccato dati di clienti o dipendenti, il titolare deve valutare la notifica al Garante, di norma entro 72 ore da quando ne viene a conoscenza. Coinvolgi subito chi segue la privacy.")
cyber("", "Pronto intervento cybersecurity 24 ore su 24", "Server sotto attacco, sito hackerato o ransomware? Chiama il pronto intervento cybersecurity, attivo 24 ore su 24.", "Sei sotto attacco? Chiama adesso.",
 "Ti aiutiamo a fermare il danno, capire cosa è successo e tornare operativo. Serve anche se hai solo un dubbio.", "Mentre chiami",
 ["Stacca dalla rete i computer e i server colpiti", "Non spegnerli, se puoi evitarlo: si perdono tracce utili", "Non cancellare file, email o messaggi di riscatto", "Non pagare e non rispondere a chi attacca", "Segna l'ora e cosa hai visto per primo"],
 [("Per cosa puoi chiamarci", ["Server lento, bloccato o con accessi sconosciuti", "Sito modificato, reindirizzato o segnalato come pericoloso", "File cifrati e richiesta di riscatto", "Account email o amministratore rubato"]),
  ("Cosa ti chiediamo al telefono", ["Quali sistemi sono coinvolti", "Da quanto tempo", "Se esistono backup e dove sono", "Chi può autorizzare gli interventi"]),
  ("Dopo l'emergenza", "Con il pacchetto Server Security controlliamo aggiornamenti, accessi e backup, così lo stesso attacco non riesce una seconda volta."), OBBL],
 [("Garantite il recupero dei dati?", "No, nessuno può garantirlo prima di vedere i sistemi. Dipende dal tipo di attacco e dai backup."), ("Posso chiamare se non sono sicuro?", "Sì. Un controllo su un falso allarme costa meno di un attacco scoperto tardi.")])
cyber("server-sotto-attacco", "Server sotto attacco: cosa fare adesso", "Server sotto attacco? I passi da fare subito, cosa non toccare e quando chiamare il pronto intervento 24 ore su 24.", "Server sotto attacco: cosa fare adesso",
 "Isola il server dalla rete, tienilo acceso e chiama. I primi minuti servono a fermare il danno senza cancellare le prove.", "I primi 15 minuti",
 ["Isola il server dalla rete, dal pannello del fornitore o staccando il cavo", "Salva uno snapshot, se il sistema lo permette", "Cambia le password di amministrazione da un computer pulito", "Metti al sicuro i backup, scollegandoli", "Copia i log prima che vengano sovrascritti"],
 [("I segnali più comuni", ["Processore al massimo senza motivo", "Utenti o chiavi di accesso che non conosci", "Traffico in uscita insolito", "Servizi di sicurezza disattivati", "Email inviate a tua insaputa"]),
  ("Cosa non fare", "Non reinstallare subito tutto. Se non capisci da dove sono entrati, rientreranno dalla stessa porta."), OBBL],
 [("È un attacco DDoS o un'intrusione?", "Se il sito è solo irraggiungibile può essere un DDoS. Se trovi file, utenti o processi nuovi, trattalo come un'intrusione."), ("Riavviare aiuta?", "Di solito no, e può cancellare tracce presenti solo in memoria.")])
cyber("sito-hackerato", "Sito hackerato: come ripristinarlo e metterlo in sicurezza", "Sito hackerato o segnalato come pericoloso da Google: cosa fare subito, come ripulirlo e come chiedere il riesame.", "Sito hackerato: come ripristinarlo",
 "Metti il sito in manutenzione, conserva una copia di tutto e cambia le password. Poi si cerca il punto di ingresso, prima di rimetterlo online.", "Cosa fare subito",
 ["Metti il sito in manutenzione", "Fai una copia di file e database, anche se infetti", "Cambia le password di hosting, amministratore, database ed email", "Controlla gli utenti amministratori e rimuovi quelli sconosciuti", "Cerca un backup precedente all'attacco"],
 [("Come capire se è stato violato", ["Porta i visitatori su altri siti", "Compaiono pagine o parole che non hai scritto", "Google o il browser mostrano un avviso", "L'hosting ti ha sospeso"]),
  ("Il ripristino corretto", ["Trovare il punto di ingresso, spesso un plugin vecchio o una password rubata", "Ripulire o ripartire da un backup sano", "Aggiornare tutto e togliere ciò che non serve", "Controllare di nuovo nei giorni successivi"]),
  ("Se Google segnala il sito", "Dopo la pulizia si chiede il riesame da Search Console, nella sezione dei problemi di sicurezza. Chiederlo prima di aver pulito fa solo perdere tempo."), OBBL],
 [("Basta ripristinare il backup?", "No, se resta aperta la falla usata per entrare."), ("Perdo il posizionamento su Google?", "Può calare finché il problema resta. Prima si pulisce, meglio è.")])
cyber("ransomware-cosa-fare", "Ransomware: cosa fare nella prima ora", "File cifrati e richiesta di riscatto? Cosa fare nella prima ora di un attacco ransomware e gli errori da evitare.", "Ransomware: cosa fare nella prima ora",
 "Isola i computer colpiti, proteggi i backup e non pagare d'impulso. Conserva il messaggio di riscatto: aiuta a riconoscere il tipo di attacco.", "La prima ora",
 ["Stacca cavo di rete e Wi-Fi dai computer colpiti", "Scollega dischi esterni e backup ancora sani", "Fotografa il messaggio di riscatto", "Conserva un paio di file cifrati", "Avvisa i colleghi di non accendere altri computer"],
 [("Pagare il riscatto?", "Pagare non garantisce di riavere i file e non impedisce un secondo attacco. Prima si controllano i backup e l'eventuale esistenza di strumenti gratuiti di recupero."),
  ("Sporgi denuncia", "Presenta denuncia, per esempio alla Polizia Postale. Può servire anche per l'assicurazione."), OBBL],
 [("I file cifrati si possono recuperare?", "A volte: da un backup sano, oppure con strumenti pubblici se quel ransomware è già stato risolto."), ("Devo spegnere tutto?", "Meglio isolare dalla rete. Spegni solo se non riesci a scollegare il computer e la cifratura è in corso.")])
print(*sorted(str(p.relative_to(QUI)) for p in QUI.rglob("*.html")), sep="\n")
