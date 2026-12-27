# Siti artigiani v2 (26/12 notte). Livello: i siti delle concessionarie (../pronti_1200/anteprima, apri 3 pagine e m/), non disegnini.
Il titolare ha bocciato la v1 (disegni piatti): "voglio design molto ma molto più belli con dettagli perfetti… più completi, più lunghi, molto più animati, veloce". Quindi: immagini FOTOREALISTICHE rese in Blender, luce vera, profondità, movimento, pagina lunga e ricca, tipografia grande e curata. Mai vettoriale piatto, mai cartoni, mai icone generiche, mai sezioni tutte uguali.

## Nicchie e scene (prima e dopo dalla STESSA inquadratura)
- imbianchini: soggiorno con parete scrostata e ingiallita, teli, scala, rullo, secchio | dopo: parete perfetta di colore caldo, luce radente, arredi. Dettagli: rullo carico che lascia la traccia fresca, pennello sul bordo, campioni di colore
- ristrutturazioni: casa a grezzo (mattoni, tubi, massetto) | dopo: ambiente aperto finito con cucina. Dettagli: piastrella con distanziatori, piano cucina, doccia
- giardinieri: giardino incolto, erba alta | dopo: prato rasato a strisce, siepi squadrate, vialetto. Dettagli: erba con rugiada, cesoie sulla siepe, vaso e terra
- pulizie: ambiente con vetri sporchi e polvere | dopo: limpido, sole. Dettagli: tergivetro con acqua, pavimento a specchio, rubinetto brillante
- detailing: auto infangata in garage buio | dopo: lucida sotto esagoni di luce. Dettagli: gocce sulla vernice, cerchio, lucidatrice sul cofano
- parquet: stanza con pavimento graffiato e grigio | dopo: spina di rovere calda, luce bassa. Dettagli: listello nell'incastro, venatura, levigatrice
- traslochi: casa piena di scatoloni e mobili fasciati | dopo: casa nuova luminosa e in ordine. Dettagli: scatole con nastro, divano fasciato, furgone (ducato senza stemmi) carico
- sgomberi: cantina stipata di roba vecchia | dopo: stessa cantina vuota e pulita. Dettagli: catasta, porta che si apre sulla luce, scaffale vuoto
- serramenti: vecchia finestra rovinata, grigio fuori | dopo: grande infisso nuovo, luce del mattino. Dettagli: angolo del profilo, maniglia, tapparella
- climatizzatori: stanza d'estate afosa, luce gialla | dopo: fresca di sera, split acceso. Dettagli: split con alette, unità esterna, telecomando

## Contratto immagini: cartella web/m/<nicchia>/
prima.webp, dopo.webp verticali 1080x1620; prima_l.webp, dopo_l.webp orizzontali 1920x1200 (stessa scena); prof.webp, prof_l.webp = profondità 8 bit grigia (bianco = vicino) del DOPO, larga 540/960; d1.webp d2.webp d3.webp dettagli 1080x1350. Qualità 82; prima/dopo sotto 230 KB, dettagli sotto 160 KB. Poi, se avanza tempo: giro/00.webp…23.webp (720x1080, 24 passi di un movimento lento di camera nella scena finita, sotto 45 KB l'uno).
Prima/dopo combaciano al pixel sui punti fermi (muri, finestra): la pagina passa dall'uno all'altro col dito.

## Regole comuni
Niente marchi, loghi, targhe vere, testi leggibili inventati, persone. Macchina: 2 processori e 8 GB condivisi, quindi scene leggere e Blender SOLO con ./blender.sh (coda a 2 posti). Niente altri agenti, niente rete a pagamento, niente pubblicazioni, push, messaggi, rm -rf.

## CORSA (22:42, vale più di tutto il resto): il titolare vuole TUTTO stasera, non durante la notte
- Resa veloce: 24-32 campioni con denoise OIDN, verticali 864x1296, orizzontali 1440x900, dettagli 864x1080 (stesse proporzioni del contratto). Meno di 60-70 secondi a immagine. La qualità la fanno luce, materiali e composizione, non i campioni.
- UNA prova piccola sola (40 s), poi resa: prima e dopo verticali subito, poi orizzontali, poi i 3 dettagli. Il "giro" si salta.
- Riusa ambienti e oggetti già fatti in lib20 (rip/*.py e src/): cambia materiali, luce e oggetti, non costruire da zero.
- Tutto consegnato entro le 23:35. Meglio una scena semplice e bellissima che una ricca e lenta.

## CODA NUOVA (23:25, vale per tutti)
blender.sh ora è in ordine giusto: passa chi non disegna da più tempo; le viste orizzontali _l passano dopo tutte le verticali; ogni lavoro dura al massimo 480 s (metti TEMPO=480). I lavori già in attesa usano la versione vecchia: chiudi SOLO i tuoi in attesa (non quello che sta disegnando) e rilanciali spezzati così, uno alla volta:
1) una prova piccola se non hai mai visto la scena  2) prima,dopo,prof verticali  3) d1,d2,d3  4) le _l.
Campioni 16-20 con denoise, bastano. Ogni immagine salvata SUBITO in m/<nicchia>/ appena resa, così i siti la prendono. Nuovo termine: verticali entro le 00:30, _l dopo. Se una scena non entra in 480 s, meno campioni o una vista per volta.

## NICCHIE NUOVE (scritto 23:52)
Scene nuove, stesso contratto e stessa CODA NUOVA (la coda vi fa passare dopo le prime dieci: intanto scrivete le scene per intero e con cura). Copiate funzioni e stanze dagli script già riusciti in rip/ (imbianchini, ristrutturazioni, serramenti, detailing sono bellissimi: stesso livello di luce e materiali), senza modificarli. Prima/dopo = STESSA camera. Niente persone, niente marchi, niente scritte, niente telefoni.
- elettricisti: soggiorno-cucina di sera; prima = penombra, lampadina nuda, scatola aperta con fili; dopo = luci calde a incasso, strisce LED, sospensioni accese. d: quadro elettrico ordinato, interruttore/placca vicino, lampada a sospensione.
- antennisti: salotto con tv grande e, dalla finestra, tetti; prima = schermo a neve, vecchia antenna storta sul tetto; dopo = schermo con paesaggio 3D nitido, parabola e antenna dritte. d: parabola sul tetto al tramonto, videocitofono, cavo coassiale.
- piastrellisti: bagno; prima = piastrelle rotte, massetto grezzo, secchio; dopo = gres e zellige, doccia a filo con vetro. d: fughe da vicino, posa con spatola dentata e distanziatori, mosaico bagnato.
- tappezzieri: divano o poltrona in un atelier; prima = tessuto strappato, imbottitura fuori; dopo = velluto nuovo con bottoni capitonné. d: cuciture vicine, rotoli di tessuto, piedino in legno e bordo borchiato.
- falegnami: laboratorio con luce radente; prima = tavole grezze e trucioli sul banco; dopo = libreria/tavolo su misura finito nella stessa stanza. d: incastro a coda di rondine, pialla con ricciolo, venatura oliata.
- autofficine: officina con ponte; prima = auto (modello di detailing, senza marchi) alzata, ruota tolta, luci fredde, olio a terra; dopo = auto a terra lucida, officina ordinata. d: disco freno nuovo, chiavi in fila, gomma da vicino.
- parrucchieri: salone; prima = sala spenta, sedia girata, specchio opaco; dopo = specchi tondi retroilluminati, poltrone, piante. d: forbici e pettine, poltrona, flaconi generici in fila.
- toelettatura: sala con vasca e tavolo; protagonista un cane 3D SOLO se viene bello (pelo a particelle), altrimenti la stanza; prima = vasca con schiuma e asciugamani in disordine; dopo = pulito, luce, fiocco sul tavolo. d: schiuma e bolle, spazzola, asciugamani piegati.
