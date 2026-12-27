import sys,json,re; sys.path.insert(0,'.')
from kokoro_onnx import Kokoro; import soundfile as sf, numpy as np
k=Kokoro("../tts/kokoro-v1.0.int8.onnx","../tts/voices-v1.0.bin")
S=[("hook","Arrivi in ufficio e i file non si aprono. Sullo schermo c'è una richiesta di riscatto. Adesso conta l'ordine in cui ti muovi. Ecco la prima ora, un passo alla volta."),
("net","Primo passo: scollega. Stacca il cavo di rete e spegni il uai-fai dei computer colpiti. Se sono tanti, togli corrente allo suìc che li collega. Senza rete, l'attacco non passa agli altri computer."),
("power","Scollegare, però, non vuol dire spegnere. Nella memoria del computer restano tracce che aiutano a capire da dove sono entrati. Spegnendo, le perdi. Fallo solo se non riesci a fermarlo in nessun altro modo."),
("backup","Secondo passo: salva le copie. Scollega i dischi esterni e i dispositivi di rete ancora sani. E non attaccare mai la copia buona a un computer infetto, nemmeno per provare."),
("prove","Terzo passo: raccogli le prove. Fotografa il messaggio di riscatto, segna l'ora e l'elenco dei computer colpiti. Non cancellare i file bloccati: se un giorno esce una soluzione, serviranno."),
("tel","Quarto passo: avvisa i colleghi, ma a voce o per telefono. Chi è entrato potrebbe leggere la tua posta. E se capisce che l'hai scoperto, può accelerare."),
("soldi","E il riscatto? Pagare non garantisce di riavere i file, e non impedisce che i dati rubati vengano pubblicati. Prima controlla le copie, e gli strumenti gratuiti del progetto No mor rènsom."),
("ore","Se ci sono dati di clienti o dipendenti, parte un conto alla rovescia. La notifica al Garante della privacy va fatta, se possibile, entro settantadue ore da quando lo scopri. Contano anche notti e festivi. E presenta denuncia alla Polizia Postale."),
("riparti","Poi si riparte, in quest'ordine. Si trova la porta da cui sono entrati, e si chiude. Si preparano computer puliti. Si controllano le copie, e solo allora si ripristinano. Alla fine, password nuove per tutti."),
("prima","Tre cose da fare oggi, prima che succeda. Una copia dei dati scollegata dalla rete. La doppia verifica su email e accessi da fuori. E una prova di ripristino vera: una copia mai provata è solo una speranza."),
("fine","Sul sito trovi la guida completa, il calcolo delle settantadue ore e un test gratuito in dieci domande. Se invece sta succedendo adesso, chiama: rispondiamo ventiquattro ore su ventiquattro. Scovo punto online, barra cybersicurezza.")]
R=[]
for i,t in S:
    parti=re.split(r'(?<=[.:?])\s+',t); w=[]; tt=[]; n=0
    for p in parti:
        s,r=k.create(p,voice="im_nicola",speed=1.06,lang="it"); nz=np.where(np.abs(s)>.01)[0]; s=s[max(0,nz[0]-600):nz[-1]+1800]
        tt.append(round(n/r,3)); w+= [s,np.zeros(int(r*.2))]; n+=len(s)+int(r*.2)
    a=np.concatenate(w); sf.write(i+".wav",a,r); R.append(dict(id=i,d=round(len(a)/r,3),t=tt)); print(i,R[-1]['d'],tt,flush=True)
json.dump(R,open("voce.json","w")); print(sum(x['d'] for x in R))
from kokoro_onnx.tokenizer import Tokenizer
print(Tokenizer().phonemize("uai-fai suìc No mor rènsom backup password email privacy","it"))
