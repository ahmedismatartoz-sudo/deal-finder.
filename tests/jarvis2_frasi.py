"""I dieci comandi che devono essere perfetti (docs/jarvis2.md, «Livello da raggiungere»): venti modi veri di dirli, ognuno con lo
strumento, gli argomenti e l'inizio della risposta. Li usa tests/test_jarvis2_dieci.py coi gestori veri; la stessa tabella serve per
esaminare il modello dal vivo (frase -> chiamata), quando c'è la chiave."""
from __future__ import annotations

_R, _A = {"cosa": "riepilogo"}, {"cosa": "agenda"}


def _ag(giorno, giorni=None):
    return {"cosa": "agenda", "giorno": giorno, **({"giorni": giorni} if giorni else {})}


OGGI = [(f, "giornata", a, r) for f, a, r in [
    ("cosa ho oggi?", _ag("oggi"), r"Oggi 1 appuntamento"), ("cos'ho in agenda oggi", _ag("oggi"), r"Oggi 1 appuntamento"), ("che impegni ho?", _ag("oggi"), r"Oggi 1 appuntamento"),
    ("dimmi la giornata", _R, r"^Oggi 1 appuntamento"), ("com'è messa oggi?", _R, r"^Oggi 1 appuntamento"), ("fammi il punto", _R, r"^Oggi 1 appuntamento"), ("buongiorno, che c'è da fare?", _R, r"^Oggi"),
    ("cosa mi aspetta stamattina", _ag("oggi"), r"Oggi"), ("chi viene oggi?", _ag("oggi"), r"Bianchi"), ("a che ora ho il primo appuntamento", _ag("oggi"), r"alle 23:30"),
    ("domani cosa ho?", _ag("domani"), r"Domani 1 appuntamento: alle 10, Mario Rossi"), ("che ho domani mattina", _ag("domani"), r"Domani 1 appuntamento"), ("domani viene qualcuno?", _ag("domani"), r"Mario Rossi"),
    ("sono libero dopodomani?", _ag("dopodomani"), r"Dopodomani non hai appuntamenti"), ("questa settimana cosa c'è", _ag("oggi", 7), r"In questi giorni 2 appuntamenti"),
    ("appuntamenti dei prossimi tre giorni", _ag("oggi", 3), r"2 appuntamenti"), ("ho qualcosa in agenda?", _ag("oggi"), r"Oggi 1"), ("situazione di oggi", _R, r"^Oggi 1"), ("oggi com'è?", _R, r"^Oggi 1"),
    ("riassumimi la giornata in una frase", _R, r"^Oggi 1"),
]]


def _c(**k):
    return k


CERCA = [(f, "cerca_auto_da_comprare", a, r) for f, a, r in [
    ("mostrami le Audi", _c(marca="Audi"), r"Audi"), ("fammi vedere le Golf da comprare", _c(marca="Volkswagen", modello="Golf"), r"Ne ho 4, la migliore: Volkswagen Golf"),
    ("cercami una Panda", _c(marca="Fiat", modello="Panda"), r"Ce n’è una: Fiat Panda"), ("trovami una BMW sotto i quindicimila", _c(marca="BMW", prezzo_max=15000), r"BMW Serie"),
    ("ci sono Golf a meno di 12.000?", _c(marca="Volkswagen", modello="Golf", prezzo_max=12000), r"Golf"), ("Golf diesel dal 2019 in su", _c(marca="Volkswagen", modello="Golf", anno_min=2019, carburante="diesel"), r"Golf 1\.6 del 2020"),
    ("auto con meno di ottantamila chilometri", _c(km_max=80000), r"Ne ho \d"), ("cosa c'è di buono oggi?", _c(), r"Ne ho 7"), ("occasioni sotto i diecimila", _c(prezzo_max=10000), r"Ce n’è una: Fiat Panda"),
    ("dammi le auto migliori", _c(), r"Ne ho 7, la migliore"), ("hai una Panda a benzina?", _c(marca="Fiat", modello="Panda", carburante="benzina"), r"niente di buono|Panda"),
    ("mostrami qualche Golf recente", _c(marca="Volkswagen", modello="Golf", anno_min=2020), r"Golf 1\.6 del 2020 a 17\.900 euro"), ("cerca Audi A3", _c(marca="Audi", modello="A3"), r"Audi A3"),
    ("voglio comprare una Tesla", _c(marca="Tesla"), r"niente di buono per Tesla"), ("macchine a benzina sotto i dodicimila", _c(prezzo_max=12000, carburante="benzina"), r"Golf"),
    ("BMW Serie 1", _c(marca="BMW", modello="Serie 1"), r"BMW Serie 1"), ("una Golf con pochi chilometri, massimo sessantamila", _c(marca="Volkswagen", modello="Golf", km_max=60000), r"Ce n’è una"),
    ("avvisami se esce una Panda", _c(marca="Fiat", modello="Panda", avvisami=True), r"Ti avviso appena esce una Panda"), ("fammi sapere quando esce una Golf diesel", _c(marca="Volkswagen", modello="Golf", carburante="diesel", avvisami=True), r"Ti avviso"),
    ("Volkswagen fino a tredicimila", _c(marca="Volkswagen", prezzo_max=13000), r"Ne ho 2, la migliore: Volkswagen Golf"),
]]


def _ap(az, **k):
    return {"azione": az, **k}


# "prima": quello che c'è già in agenda (domani alle 10, Mario Rossi, Prova Golf)
APPUNTAMENTO = [(f, "appuntamento", a, r) for f, a, r in [
    ("mettimi un appuntamento domani alle 12", _ap("crea", quando="domani alle 12"), r"^Segnato: domani alle 12\.$"), ("segna domani alle tre Rossi", _ap("crea", quando="domani alle tre", cliente="Mario Rossi"), r"^Segnato: Rossi, domani alle 15\.$"),
    ("fissa lunedì alle dieci e mezza con Bianchi", _ap("crea", quando="dopodomani alle 15:30", cliente="Luca Bianchi"), r"^Segnato: Bianchi, .* alle 15:30\.$"), ("dopodomani alle 9 viene uno a vedere la Panda", _ap("crea", quando="dopodomani alle 9", titolo="Visita Panda"), r"Visita Panda, .* alle 9\.$"),
    ("alle 18 di domani devo andare in banca", _ap("crea", quando="domani alle 18", titolo="Banca"), r"^Segnato: Banca, domani alle 18\.$"), ("appuntamento venerdì prossimo alle 11", _ap("crea", quando="tra 6 giorni alle 11"), r"alle 11|festa"),
    ("domani alle 10 viene Verdi", _ap("crea", quando="domani alle 10", cliente="Luca Verdi", titolo="Visita"), r"^Segnato, ma si accavalla\.$"), ("segnami la consegna della Golf domani alle 17", _ap("crea", quando="domani alle 17", titolo="Consegna Golf"), r"^Segnato: Consegna Golf, domani alle 17\.$"),
    ("spostalo alle 16", _ap("sposta", quando="alle 16", quale="Rossi"), r"^Spostato a domani alle 16\.$"), ("sposta Rossi a dopodomani alle 11", _ap("sposta", quando="dopodomani alle 11", quale="Rossi"), r"^Spostato a .* alle 11\.$"),
    ("la prova della Golf mettila domani alle 14:30", _ap("sposta", quando="domani alle 14:30", quale="prova Golf"), r"^Spostato a domani alle 14:30\.$"), ("Rossi viene alle 9 invece che alle 10", _ap("sposta", quando="alle 9", quale="Rossi"), r"^Spostato a domani alle 9\.$"),
    ("anticipa l'appuntamento con Rossi alle 8 e mezza", _ap("sposta", quando="domani alle 8:30", cliente="Rossi"), r"^Spostato a domani alle 8:30\.$"), ("togli l'appuntamento con Rossi", _ap("togli", quale="Rossi"), r"^Tolto: Prova Golf\.$"),
    ("annulla la prova della Golf", _ap("togli", quale="prova Golf"), r"^Tolto: Prova Golf\.$"), ("Rossi non viene più domani", _ap("togli", quale="Rossi domani"), r"^Tolto: Prova Golf\.$"), ("cancella quello delle 10 con Mario Rossi", _ap("togli", cliente="Mario Rossi"), r"^Tolto"),
    ("Rossi è venuto, segnalo fatto", _ap("fatto", quale="Rossi"), r"^Fatto: Prova Golf\.$"), ("segna fatta la prova Golf", _ap("fatto", quale="prova Golf"), r"^Fatto: Prova Golf\.$"), ("metti in agenda il commercialista domani alle 15", _ap("crea", quando="domani alle 15", titolo="Commercialista"), r"^Segnato: Commercialista, domani alle 15\.$"),
]]

RICORDA = [(f, "promemoria", a, r) for f, a, r in [
    ("ricordami di chiamare Rossi domani alle 9", _ap("crea", testo="chiamare Rossi", quando="domani alle 9"), r"^Te lo ricordo domani alle 9\.$"), ("domani alle 8 ricordami il bollo della Golf", _ap("crea", testo="bollo della Golf", quando="domani alle 8"), r"domani alle 8"),
    ("tra due ore ricordami di spegnere il compressore", _ap("crea", testo="spegnere il compressore", quando="tra due ore"), r"alle \d"), ("fra venti minuti chiama il gommista, ricordamelo", _ap("crea", testo="chiamare il gommista", quando="tra 20 minuti"), r"alle \d"),
    ("ricordami l'assicurazione dopodomani alle 10", _ap("crea", testo="assicurazione", quando="dopodomani alle 10"), r"alle 10\.$"), ("ogni lunedì alle 8 ricordami di aprire l'officina", _ap("crea", testo="aprire l'officina", quando="ogni lunedì alle 8"), r"alle 8\.$"),
    ("tutti i giorni alle 19 ricordami di chiudere il cancello", _ap("crea", testo="chiudere il cancello", quando="tutti i giorni alle 19"), r"alle 19\.$"), ("segnati che domani alle 11 devo sentire la banca", _ap("crea", testo="sentire la banca", quando="domani alle 11"), r"domani alle 11"),
    ("domani pomeriggio alle tre ricordami la revisione", _ap("crea", testo="revisione", quando="domani alle 3 del pomeriggio"), r"domani alle 15"), ("non farmi dimenticare le targhe di prova domani alle 9 e mezza", _ap("crea", testo="targhe di prova", quando="domani alle 9:30"), r"domani alle 9:30"),
    ("domani alle 14 avvisami di richiamare Bianchi", _ap("crea", testo="richiamare Bianchi", quando="domani alle 14"), r"domani alle 14"), ("ricordami il commercialista il 15 gennaio alle 9", _ap("crea", testo="commercialista", quando="15 gennaio alle 9"), r"alle 9\.$"),
    ("che promemoria ho?", _ap("elenca"), r"^1 promemoria"), ("cosa mi devi ricordare?", _ap("elenca"), r"chiamare Verdi"), ("leggimi i promemoria", _ap("elenca"), r"^1 promemoria"),
    ("sposta quello di Verdi alle 16", _ap("sposta", testo="Verdi", quando="alle 16"), r"^Spostato a domani alle 16\.$"), ("ricordamelo dopodomani alle 9 invece", _ap("sposta", quando="dopodomani alle 9"), r"^Spostato a .* alle 9\.$"),
    ("togli il promemoria di Verdi", _ap("togli", testo="Verdi"), r"^Tolto: chiamare Verdi\.$"), ("ho già chiamato Verdi, cancellalo", _ap("togli", testo="chiamare Verdi"), r"^Tolto"), ("domani mattina alle 7 ricordami il treno", _ap("crea", testo="treno", quando="domani mattina alle 7"), r"domani alle 7"),
]]


def _p(auto, euro):
    return {"cosa": "prezzo", "auto": auto, "euro": euro}


PREZZO = [(f, "cambia_auto", a, r) for f, a, r in [
    ("abbassa la Golf a 15.500", _p("Golf", 15500), r"^Golf a 15\.500 euro\.$"), ("metti la Golf a quindicimila", _p("Golf", 15000), r"^Golf a 15\.000 euro\.$"), ("la Golf portala a 14.900", _p("Golf", 14900), r"^Golf a 14\.900 euro\.$"),
    ("cambia il prezzo della Golf, 16.500", _p("Golf", 16500), r"^Golf a 16\.500 euro\.$"), ("alza la Golf a sedicimila e nove", _p("Golf", 16900), r"^Golf a 16\.900 euro\.$"), ("Panda rossa a 11.500", _p("Panda rossa", 11500), r"^Panda a 11\.500 euro\.$"),
    ("la Panda bianca mettila a 8.500", _p("Panda bianca", 8500), r"^Panda a 8\.500 euro\.$"), ("la Panda del 2021 a undicimila", _p("Panda 2021", 11000), r"^Panda a 11\.000 euro\.$"), ("quella targata AB123CD mettila a 15.200", _p("AB123CD", 15200), r"^Golf a 15\.200 euro\.$"),
    ("ribassa la Golf grigia a 15.300", _p("Golf grigia", 15300), r"^Golf a 15\.300 euro\.$"), ("Golf quindicimilaquattro", _p("Golf", 15400), r"^Golf a 15\.400 euro\.$"), ("aggiorna il prezzo della Golf a 15.750", _p("Golf", 15750), r"^Golf a 15\.750 euro\.$"),
    ("fai la Golf 15.990", _p("Golf", 15990), r"^Golf a 15\.990 euro\.$"), ("prezzo nuovo per la Volkswagen: 15.100", _p("Volkswagen", 15100), r"^Golf a 15\.100 euro\.$"), ("sconta la Golf, mettila a 14.500", _p("Golf", 14500), r"^Golf a 14\.500 euro\.$"),
    ("metti la Golf a 12.000", _p("Golf", 12000), r"^Golf a 12\.000 euro, sotto costo\.$"), ("Panda bianca a ottomilanove... no, a novemila", _p("Panda bianca", 9000), r"^Panda a 9\.000 euro\.$"), ("la Panda rossa portala a 12.500", _p("Panda rossa", 12500), r"^Panda a 12\.500 euro\.$"),
    ("Golf a 15 e 8", _p("Golf", 15800), r"^Golf a 15\.800 euro\.$"), ("cambia: Golf 15.600 euro", _p("Golf", 15600), r"^Golf a 15\.600 euro\.$"),
]]


def _s(auto=None, **k):
    return {**({"auto": auto} if auto else {}), **k}


STOCK = [(f, "stock", a, r) for f, a, r in [
    ("com'è messa la Golf?", _s("Golf"), r"^Golf del 2018, 15\.900 euro, in salone da 70 giorni\.$"), ("quanto costa la Golf", _s("Golf"), r"15\.900 euro"), ("a quanto è la Panda rossa?", _s("Panda rossa"), r"^Panda del 2021, 11\.900 euro"),
    ("da quanto ho la Golf?", _s("Golf"), r"da 70 giorni"), ("che anno è la Panda bianca", _s("Panda bianca"), r"del 2019"), ("dimmi della AB123CD", _s("AB123CD"), r"^Golf del 2018"), ("la Golf c'è ancora?", _s("Golf"), r"^Golf"),
    ("quanto ci guadagno sulla Golf?", _s("Golf", cosa="margine"), r"^Golf: margine previsto 3\.400 euro\.$"), ("che margine ho sulla Panda rossa", _s("Panda rossa", cosa="margine"), r"^Panda: margine previsto 2\.400 euro\.$"),
    ("quante auto ho?", _s(), r"^3 auto in vendita"), ("quante Panda ho?", _s("Panda"), r"^Di Panda ne ho 2, da 8\.900 euro\.$"), ("quali sono ferme da più di due mesi?", _s(ferme_da_giorni=60), r"^Golf"), ("ho delle Fiat?", _s("Fiat"), r"Di Fiat ne ho 2"),
    ("abbiamo una Tesla?", _s("Tesla"), r"^Tesla non ce n'è in stock\.$"), ("com'è messo lo stock", _s(), r"1 ferma da oltre 60 giorni"), ("fammi vedere la Golf in salone", _s("Golf"), r"^Golf"), ("quante ne ho vendute in tutto?", _s(stato="venduta"), r"venduta|Audi"),
    ("quanto margine c'è su tutto lo stock?", _s(cosa="margine", stato="in_vendita"), r"^Su 3 auto il margine previsto è 7\.700 euro\.$"), ("la grigia com'è messa?", _s("grigia"), r"^Golf"), ("scheda della Golf", _s("Golf"), r"^Golf"),
]]


def _m(chi, testo):
    return {"cliente": chi, "testo": testo}


MESSAGGI = [
    *[(f, "giornata", {"cosa": "messaggi"}, r"^1 cliente aspetta risposta, il primo è Luca Bianchi\.$") for f in (
        "cosa mi hanno scritto?", "chi mi ha scritto?", "ci sono messaggi?", "qualcuno aspetta risposta?", "novità su WhatsApp?", "hai messaggi dei clienti?", "chi devo richiamare dei messaggi", "leggimi i messaggi")],
    *[(f, "messaggio_cliente", _m("Luca Bianchi", t), r"^Mandato a Luca Bianchi\.$") for f, t in (
        ("rispondi a Bianchi che è disponibile", "Sì, è disponibile."), ("scrivi a Luca Bianchi che lo aspetto domani", "Ti aspetto domani."), ("digli a Bianchi che va bene", "Va bene."), ("manda a Bianchi: ci vediamo alle 5", "Ci vediamo alle 5."),
        ("di' a Luca Bianchi che la Golf è a 15.900 euro", "La Golf è a 15.900 euro."), ("rispondi a Bianchi di passare in salone", "Passa pure in salone quando vuoi."))],
    *[(f, "messaggio_cliente", _m("Mario Rossi", t), r"^Pronto per Rossi: tocca e parte\.$") for f, t in (
        ("scrivi a Rossi che la macchina è pronta", "Buongiorno Mario, la macchina è pronta."), ("avvisa Mario Rossi che arrivo tardi", "Arrivo con un po' di ritardo."), ("manda un messaggio a Rossi, domani siamo chiusi", "Domani siamo chiusi."),
        ("chiedi a Rossi se viene domani", "Viene domani?"), ("ringrazia Rossi", "Grazie mille!"), ("ricorda a Rossi l'appuntamento", "Le ricordo l'appuntamento di domani."))],
]


def _i(titolo, **k):
    return {"azione": "crea", "titolo": titolo, **k}


INCARICO = [(f, "incarichi", a, r) for f, a, r in [
    ("tienimi d'occhio le Audi per 7 giorni", _i("Audi", marca="Audi", giorni=7), r"^Seguo Audi per 7 giorni, racconto alle 9, non scrivo ai venditori\.$"), ("per una settimana seguimi le Golf", _i("Golf", marca="Volkswagen", modello="Golf", giorni=7), r"^Seguo Volkswagen Golf per 7 giorni"),
    ("tienimi traccia delle incidentate per sette giorni", _i("Incidentate", danni=["incidentata"], giorni=7), r"^Seguo auto incidentate per 7 giorni"), ("incidentate senza airbag scoppiati, per dieci giorni", _i("Incidentate", danni=["incidentata"], senza_airbag_scoppiati=True, giorni=10), r"per 10 giorni"),
    ("cerca Panda sotto i seimila per due settimane", _i("Panda", marca="Fiat", modello="Panda", prezzo_max=6000, giorni=14), r"^Seguo Fiat Panda per 14 giorni"), ("guardami le BMW per tre giorni", _i("BMW", marca="BMW", giorni=3), r"per 3 giorni"),
    ("per un mese tieni d'occhio le grandinate", _i("Grandinate", danni=["grandinata"], giorni=30), r"^Seguo auto grandinate per 30 giorni"), ("seguimi le Audi e raccontami alle 8", _i("Audi", marca="Audi", ora="08:00"), r"racconto alle 8"),
    ("tienimi d'occhio le Golf e scrivi tu ai venditori", _i("Golf", marca="Volkswagen", modello="Golf", scrivi_ai_venditori=True), r"scrivo io ai venditori"), ("trovami le incendiate, contattale tutte da solo, per 5 giorni", _i("Incendiate", danni=["incendiata"], scrivi_ai_venditori=True, giorni=5), r"per 5 giorni.*scrivo io"),
    ("controlla ogni giorno le Toyota sotto i 10.000", _i("Toyota", marca="Toyota", prezzo_max=10000), r"^Seguo Toyota"), ("per 7 giorni le Mercedes dal 2018", _i("Mercedes", marca="Mercedes-Benz", anno_min=2018, giorni=7), r"^Seguo Mercedes"),
    ("tieni d'occhio le auto sotto i tremila euro", _i("Sotto tremila", prezzo_max=3000), r"^Seguo Sotto tremila per 7 giorni"), ("avvisami ogni giorno sulle ibride sotto i 12.000", _i("Ibride", prezzo_max=12000), r"^Seguo Ibride per 7 giorni"),
    ("che incarichi hai aperti?", {"azione": "elenca"}, r"^Alfa: "), ("com'è andata con le Alfa?", {"azione": "com_e_andata", "incarico": "Alfa"}, r"^Alfa: ancora niente, sto guardando\.$"), ("hai trovato qualcosa?", {"azione": "com_e_andata"}, r"^Alfa: "),
    ("metti in pausa le Alfa", {"azione": "pausa", "incarico": "Alfa"}, r"^In pausa: Alfa\.$"), ("togli l'incarico delle Alfa", {"azione": "togli", "incarico": "Alfa"}, r"^Tolto: Alfa\.$"), ("le Alfa tienile altri dieci giorni", {"azione": "cambia", "incarico": "Alfa", "giorni": 10}, r"per 10 giorni"),
]]


def _v(*voci):
    return [{"descrizione": d, "importo": i} for d, i in voci]


PREVENTIVO = [(f, "preventivo", a, r) for f, a, r in [
    ("fammi un preventivo per la Golf", {"tipo": "auto", "auto": "Golf"}, r"^Preventivo pronto: 15\.900 euro\.$"), ("preventivo Golf per Rossi", {"tipo": "auto", "auto": "Golf", "cliente": "Mario Rossi"}, r"15\.900"),
    ("prepara il preventivo della Golf a 15.000 per Bianchi", {"tipo": "auto", "auto": "Golf", "cliente": "Luca Bianchi", "prezzo": 15000}, r"15\.000"), ("preventivo Golf con 500 di sconto", {"tipo": "auto", "auto": "Golf", "sconto": 500}, r"15\.400"),
    ("preventivo della Panda rossa con garanzia 300", {"tipo": "auto", "auto": "Panda rossa", "garanzia": 300}, r"12\.200"), ("un preventivo Golf, passaggio 450", {"tipo": "auto", "auto": "Golf", "passaggio": 450}, r"16\.350"),
    ("preventivo Golf con permuta della sua Clio a 3.000", {"tipo": "auto", "auto": "Golf", "permuta_auto": "Clio", "permuta_valore": 3000}, r"12\.900"), ("fai il pdf della Panda bianca per Rossi", {"tipo": "auto", "auto": "Panda bianca", "cliente": "Mario Rossi"}, r"8\.900"),
    ("preventivo Golf: sconto 400, garanzia 200, passaggio 500", {"tipo": "auto", "auto": "Golf", "sconto": 400, "garanzia": 200, "passaggio": 500}, r"16\.200"), ("preventivo per un cliente nuovo, Anna Neri, Panda rossa", {"tipo": "auto", "auto": "Panda rossa", "cliente": "Anna Neri"}, r"11\.900"),
    ("preventivo tagliando 180 per Rossi", {"tipo": "libero", "cliente": "Mario Rossi", "voci": _v(("Tagliando", 180))}, r"219,60"), ("fammi un preventivo, freni 250 e gomme 400", {"tipo": "libero", "voci": _v(("Freni", 250), ("Gomme", 400))}, r"793"),
    ("preventivo carrozzeria per Bianchi, 1.200", {"tipo": "libero", "cliente": "Luca Bianchi", "voci": _v(("Carrozzeria", 1200))}, r"1\.464"), ("preventivo distribuzione 600 e pompa acqua 120", {"tipo": "libero", "voci": _v(("Distribuzione", 600), ("Pompa acqua", 120))}, r"878,40"),
    ("preventivo per la scheda di Rossi", {"tipo": "officina", "cliente": "Mario Rossi"}, r"Preventivo pronto"), ("manda il preventivo dell'officina a Rossi", {"tipo": "officina", "cliente": "Rossi"}, r"Preventivo pronto"),
    ("il preventivo del lavoro di Mario Rossi", {"tipo": "officina", "cliente": "Mario Rossi"}, r"Preventivo pronto"), ("preventivo della Golf targata AB123CD", {"tipo": "auto", "auto": "AB123CD"}, r"15\.900"),
    ("offerta per la Golf, quattordicimilacinque", {"tipo": "auto", "auto": "Golf", "prezzo": 14500}, r"14\.500"), ("preventivo revisione 79 euro e lampadine", {"tipo": "libero", "voci": [{"descrizione": "Revisione", "importo": 79.0}, {"descrizione": "Lampadine"}]}, r"^Pronto, ma mancano dei prezzi\.$"),
]]


def _f(periodo="oggi"):
    return {"azione": "racconta", "periodo": periodo}


DIARIO = [(f, "cosa_hai_fatto", a, r) for f, a, r in [
    *[(f, _f(), r"^Oggi 2 cose fatte, l'ultima alle \d+:\d\d\.$") for f in ("cosa hai fatto oggi?", "che hai combinato?", "dimmi cosa hai fatto", "hai lavorato?", "raccontami la tua giornata", "cosa hai sistemato oggi?", "fammi il resoconto",
                                                                          "quante cose hai fatto?", "hai cambiato qualcosa?", "l'hai fatto?", "hai segnato la nota?", "hai cambiato il prezzo della Golf?", "cosa hai fatto mentre ero via?")],
    ("cosa hai fatto ieri?", _f("ieri"), r"^Ieri"), ("e ieri?", _f("ieri"), r"^Ieri"), ("cosa hai fatto questa settimana", _f("settimana"), r"^In sette giorni 2 cose fatte"), ("ultimi sette giorni?", _f("settimana"), r"^In sette giorni"),
    *[(f, {"azione": "annulla_ultima"}, r"^Annullato\.$") for f in ("annulla l'ultima cosa", "torna indietro", "ho sbagliato, annulla")],
]]

DIECI = {"1 cosa ho oggi": OGGI, "2 auto da comprare": CERCA, "3 appuntamento": APPUNTAMENTO, "4 ricordami": RICORDA, "5 cambia prezzo": PREZZO, "6 com'è messa": STOCK,
         "7 messaggi": MESSAGGI, "8 tienimi d'occhio": INCARICO, "9 preventivo": PREVENTIVO, "10 cosa hai fatto": DIARIO}
