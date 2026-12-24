"""voce.py · prima la voce, poi il montaggio. ElevenLabs con i tempi di ogni lettera -> tempi di ogni parola. Senza chiave il video si fa muto (musica, effetti, scritte) con tempi stimati."""
import os,json,base64,urllib.request,re,subprocess
def sillabe(p): return max(1,len(re.findall(r'[aeiouàèéìòù]+',p.lower())))+(.8*len(re.findall(r'\d',p)))
def stima(frasi,ritmo=.172,pausa=.34):
    """tempi come un narratore svelto: per ogni frase [(parola,da,a)] e durata"""
    O=[];t=0.
    for f in frasi:
        W=[];i=t+.06
        for p in f.split(): d=sillabe(p)*ritmo+.045;W.append((p,round(i,3),round(i+d,3)));i+=d+(.20 if p[-1] in '.!?:' else .11 if p[-1] in ',;' else 0)
        fine=max(i+pausa*.5,t+1.15);O.append(dict(parole=W,da=t,a=round(fine*30)/30));t=O[-1]['a']
    return O
def genera(frasi,cart,voce=None):
    k=os.environ.get('ELEVENLABS_API_KEY');voce=voce or os.environ.get('ELEVENLABS_VOCE')
    if not k or not voce: return stima(frasi),None
    testo=' '.join(frasi);q=urllib.request.Request(f'https://api.elevenlabs.io/v1/text-to-speech/{voce}/with-timestamps?output_format=mp3_44100_128',json.dumps(dict(text=testo,model_id=os.environ.get('ELEVENLABS_MODELLO','eleven_multilingual_v2'),voice_settings=dict(stability=.42,similarity_boost=.8,style=.35,use_speaker_boost=True))).encode(),{'xi-api-key':k,'Content-Type':'application/json'})
    j=json.load(urllib.request.urlopen(q,timeout=180));open(cart+'/voce.mp3','wb').write(base64.b64decode(j['audio_base64']));subprocess.run(['ffmpeg','-y','-v','error','-i',cart+'/voce.mp3','-ar','48000','-ac','1',cart+'/voce.wav'],check=True);A=j['alignment'];return da_lettere(frasi,A['characters'],A['character_start_times_seconds'],A['character_end_times_seconds']),cart+'/voce.wav'
def da_lettere(frasi,C,I,F):
    O=[];n=0;s=''.join(C)
    for f in frasi:
        W=[]
        for p in f.split():
            a=s.index(p,n);W.append((p,round(I[a],3),round(F[a+len(p)-1],3)));n=a+len(p)
        O.append(dict(parole=W,da=0,a=0))
    for i,o in enumerate(O): o['da']=O[i-1]['a'] if i else 0.;o['a']=round(((o['parole'][-1][2]+O[i+1]['parole'][0][1])/2 if i+1<len(O) else o['parole'][-1][2]+.5)*30)/30
    return O
def respira(V,C,wav,minimo=2.7,cart=None):
    """ogni inquadratura del gestionale resta almeno `minimo` secondi, anche se la frase e' corta: si allunga la pausa dopo la frase (e si allunga anche l'audio, nello stesso punto)"""
    G=[];sp=0.;O=[]
    for o,s in zip(V,C['scene']):
        d=o['a']-o['da'];ex=max(0.,round((minimo-d)*30)/30) if s.get('sequenza') else 0.;O.append(dict(parole=[(p,round(a+sp,3),round(b+sp,3)) for p,a,b in o['parole']],da=round(o['da']+sp,4),a=round(o['a']+sp+ex,4)));G.append((o['a'],ex));sp+=ex
    if wav and sp:
        import numpy as np,scipy.io.wavfile as W
        r,x=W.read(wav);P=[];i=0
        for t,ex in G: j=min(len(x),int(t*r));P+=[x[i:j],np.zeros(int(ex*r),x.dtype)];i=j
        P.append(x[i:]);wav=cart+'/voce_pause.wav';W.write(wav,r,np.concatenate(P))
    return O,wav
