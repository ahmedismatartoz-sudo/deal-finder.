"""controllo.py · nessun video esce se rompe una regola. copione(C) guarda le parole prima di girare; video(...) guarda il file finito. Ogni voce: {regola,ok,grave,cosa}"""
import re,json,os,subprocess
import numpy as np
from fab import libreria as L,memoria as M
R=M.R
def voce(O,regola,ok,cosa,grave=True): O.append(dict(regola=regola,ok=bool(ok),grave=grave and not ok,cosa=cosa))
NUM=re.compile(r'(?<![\w.])(\d{1,3}(?:\.\d{3})+|\d+)(?=\s*(?:€|euro|km|chilometri))',re.I)
def cifre(t): return {int(x.replace('.','')) for x in NUM.findall(t)}
TEL=re.compile(r'(?<!\d)(?:\+39\s?)?3\d{2}[\s.]?\d{3}[\s.]?\d{3,4}(?!\d)');MAIL=re.compile(r'[\w.+-]+@[\w-]+\.\w+');IBAN=re.compile(r'\bIT\d{2}[A-Z]\d{10,}',re.I);TARGA=re.compile(r'\b[A-Z]{2}\s?\d{3}\s?[A-Z]{2}\b')
def testi(C): return [C['hook'].get('parlato',''),C['hook'].get('schermo',''),C.get('cta','')]+[s.get(k,'') for s in C['scene'] for k in('parlato','schermo')]
def copione(C,memoria=True):
    import sys;sys.path[:0]=[L.Q+'/dati'];import sequenze as Z
    O=[];h=C.get('hook',{});SQ={q['id']:q for q in Z.Q};S=C['scene'];t=M.parlato(C);H=R['hook']
    voce(O,'tre agganci insieme',all(h.get(k) for k in H['obbligatori']),'aggancio: servono frase detta, immagine, suono e testo a schermo')
    voce(O,'aggancio corto',len(h.get('parlato','').split())<=H['parlato_parole_max'] and len((h.get('schermo') or '').split())<=H['schermo_parole_max'],f"aggancio troppo lungo (max {H['parlato_parole_max']} parole dette, {H['schermo_parole_max']} a schermo)")
    voce(O,'si parte dall\'aggancio',S and S[0].get('parlato','').startswith(h.get('parlato','?')[:20]),'la prima frase deve essere l\'aggancio')
    voce(O,'testo a schermo diverso dal parlato',M.simili(h.get('parlato',''),h.get('schermo') or 'x')<.75,'il testo grande ripete la frase detta',False)
    lv=[x for x in C.get('leve',[]) if x in R['leve']];voce(O,'due leve',len(set(lv))>=R['leve_minime'],f"servono almeno {R['leve_minime']} leve fra quelle previste (trovate: {lv})")
    voce(O,'domanda aperta e risposta',C.get('domanda_aperta') and C.get('payoff'),'manca la domanda aperta o la sua risposta');voce(O,'un solo messaggio',C.get('messaggio') in R['messaggi'],'il messaggio commerciale deve essere uno di quelli previsti');voce(O,'forma',C.get('forma') in R['forme'],'forma di racconto non prevista')
    voce(O,'invito finale',C.get('cta') and len(C['cta'].split())<=9,'invito finale assente o lungo')
    es=[s['sequenza'] for s in S if s.get('sequenza')];voce(O,'sequenze vere',all(e in SQ for e in es),'sequenza inesistente: '+', '.join(e for e in es if e not in SQ));voce(O,'niente sequenze doppie',len(es)==len(set(es)),'la stessa sequenza compare due volte')
    am=set();[am.update(cifre(json.dumps(SQ[e]['g'],ensure_ascii=False))) for e in es if e in SQ];det=set().union(*[cifre(x) for x in testi(C)]) if S else set();voce(O,'prezzi coerenti',det<=am|set(C.get('numeri_ok',[])),f"numeri detti che nel video non si vedono: {sorted(det-am)}")
    tt=' '.join(testi(C)+[C.get('didascalia','')]);voce(O,'dati personali',not(TEL.search(tt) or MAIL.search(tt) or IBAN.search(tt) or TARGA.search(tt)),'c\'e\' un telefono, una mail, una targa o un IBAN');voce(O,'promesse vietate',not [v for v in R['vietate'] if v.lower() in tt.lower()],'frase vietata');voce(O,'nome giusto',not re.search(r'\bscovo\b(?!\.online)',tt,re.I),'il nome si scrive Skovo')
    nomi=set(re.findall(r'(?<![.!?«]\s)(?<!^)\b([A-Z][a-zà-ù]+ [A-Z][a-zà-ù]+)\b',t))-set(R['nomi_ammessi']);nomi={n for n in nomi if not re.search('Classe|Model|Audi|Mercedes|Hyundai|Volvo|Mini|Dacia|Toyota|Tesla|Google|Deal|Finder|Fiat|Panda|Opel',n)};voce(O,'solo nomi dimostrativi',not nomi,f'nomi non previsti: {sorted(nomi)}')
    g=[x for x in testi(C) if re.search(r'  |\s[,.!?]|\bpò\b|\bqual\'è\b|\bun\'altro\b|\bperchè\b|\bpoichè\b|\bE\' ',x)];voce(O,'ortografia',not g,'errori di scrittura: '+'; '.join(g)[:160]);voce(O,'frasi finite',all(s['parlato'].rstrip()[-1:] in '.?!…:»' for s in S if s.get('parlato')),'una frase senza punto finale')
    n=len(t.split());a,b=C.get('durata',[10,60]);voce(O,'lunghezza',a*1.7<=n<=b*3.1,f'{n} parole per {a}-{b} secondi',False)
    if memoria: P=M.problemi(C,None,C.get('id',''));voce(O,'mai visto prima',not P,'; '.join(P) or 'ok')
    return O
def video(C,r):
    O=copione(C,False);S=r['S'];f=r['file'];d=r['dir'];lav=json.load(open(d+'/lavoro.json'));Fm=R['formato'];V=r['V']
    P=M.problemi(C,S,C['id']);voce(O,'mai visto prima',not P,'; '.join(P) or 'ok')
    piat=[x for x in S if not os.path.isdir(f"{d}/resa/pl_{x['ripresa']}")];voce(O,'sempre dentro un ambiente 3D',S and not piat and not json.load(open(d+'/film.json')).get('piene'),'inquadrature senza ambiente 3D: '+str(len(piat)))
    voce(O,'mai la stessa ripresa due volte',len({x['ripresa'] for x in S})==len(S),'ripresa ripetuta nello stesso video');mv=[x['movimento'] for x in S];voce(O,'movimenti sempre diversi',not any(a==b for a,b in zip(mv,mv[1:])),'due movimenti di camera uguali di fila',False)
    I=[x['a']-x['da'] for x in S];a,b=R['inquadratura_s'];voce(O,'ritmo',all(a-.05<=x<=b+.05 for x in I),f'inquadrature da {min(I):.1f} a {max(I):.1f} s')
    q=sum(x['a']-x['da'] for x in S if x['sequenza'])/S[-1]['a'];lo,hi=R['quota_gestionale_vero'];voce(O,'prodotto vero in mostra',q>=lo,f'gestionale vero nel {q:.0%} del video',False)
    i=json.loads(subprocess.run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',f],capture_output=True,text=True).stdout);vs=next(x for x in i['streams'] if x['codec_type']=='video');au=[x for x in i['streams'] if x['codec_type']=='audio'];du=float(i['format']['duration']);voce(O,'formato',(vs['width'],vs['height'],vs['r_frame_rate'],vs['pix_fmt'])==(Fm['larghezza'],Fm['altezza'],f"{Fm['fps']}/1",'yuv420p') and au,'misure o formato sbagliati');voce(O,'peso',int(i['format']['size'])/1e6<=Fm['peso_max_mb'],f"{int(i['format']['size'])/1e6:.0f} MB");voce(O,'durata',C['durata'][0]*.88<=du<=C['durata'][1]*1.08,f"{du:.1f} s, previsti {C['durata']}")
    e=subprocess.run(['ffmpeg','-hide_banner','-i',f,'-af','ebur128=peak=true','-f','null','-'],capture_output=True,text=True).stderr;l=float(re.findall(r'I:\s+(-?[\d.]+) LUFS',e)[-1]);pk=float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS',e)[-1]);voce(O,'volume',abs(l-Fm['lufs'])<=(1.5 if lav['voce'] else 5) and pk<=-.1,f'{l} LUFS, picco {pk}')
    p=subprocess.Popen(['ffmpeg','-v','error','-i',f,'-vf','scale=96:170,format=gray','-f','rawvideo','-'],stdout=subprocess.PIPE);X=np.frombuffer(p.stdout.read(),np.uint8).reshape(-1,170,96).astype(np.float32);D=np.abs(np.diff(X,axis=0)).mean((1,2));tagli={round(x['da']*30) for x in S};fermo=mx=0
    for k,v in enumerate(D): fermo=fermo+1 if v<.045 else 0;mx=max(mx,fermo)
    voce(O,'mai fermo',mx<=20,f'{mx} fotogrammi fermi di fila');me=np.array([np.median(D[max(0,k-6):k+7]) for k in range(len(D))]);sc=[k for k in range(len(D)) if D[k]>9 and D[k]>me[k]*7 and not any(abs(k+1-t)<=8 for t in tagli)];voce(O,'niente scatti',len(sc)<=1,f'scatti ai secondi {[round(k/30,1) for k in sc][:8]}');neri=[k for k in range(len(X)) if X[k].mean()<3.5];voce(O,'niente nero',len(neri)<=8,f'{len(neri)} fotogrammi neri')
    Z=R['testi'];zs=Z['zona_sicura'];G=lav['scritte'];voce(O,'scritte leggibili',all(g['corpo']>=Z['corpo_min'] for g in G),'scritte piccole');voce(O,'scritte dentro la zona sicura',all(g['largo']<=1080-zs['sinistra']-zs['destra']+70 and g['y']>=zs['alto']-1 for g in G),'scritte che finiscono sotto i tasti dei social');voce(O,'due righe al massimo',all(g['righe']<=(3 if g.get('grande') else Z['righe_max']) for g in G),'troppe righe')
    voce(O,'parole a tempo',all(abs(o['parole'][0][1]-o['da'])<.6 for o in V),'voce e scritte fuori tempo');voce(O,'aggancio subito',V[0]['parole'][0][1]<=R['hook']['entro_s'] and lav['effetti'] and lav['effetti'][0][0]<=.3,'l\'aggancio parte tardi');voce(O,'voce',lav['voce'],'senza voce: manca la chiave di ElevenLabs',False)
    return O
def riassunto(O): g=[x for x in O if x['grave']];a=[x for x in O if not x['ok'] and not x['grave']];return dict(approvato=not g,bloccanti=[x['regola']+': '+x['cosa'] for x in g],avvisi=[x['regola']+': '+x['cosa'] for x in a],superate=sum(x['ok'] for x in O),totale=len(O))
