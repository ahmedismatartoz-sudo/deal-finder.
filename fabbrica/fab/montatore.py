"""montatore.py · dal copione al video: voce → scaletta → schermate vere dentro le riprese 3D → suono → scritte → file 1080×1920.
Ogni video ha la sua cartella di lavoro (collegamenti, non copie): si puo' riprendere, cambiare un livello solo e rifare soltanto quello."""
import os,json,subprocess,shutil,sys,re,time
import numpy as np
from fab import libreria as L,regia,voce as VO,memoria as M
LAV=os.environ.get('LAVORO',L.RADICE+'/22_USED_VIDEOS');RIP=os.environ.get('RIPRESE',L.RADICE+'/01_ENVIRONMENTS/riprese')
FPS=30
def ln(a,b):
    if os.path.islink(b): os.remove(b)
    if not os.path.exists(b): os.symlink(a,b)
def prepara(C):
    d=f"{LAV}/{C['id']}";os.makedirs(d+'/ui/mezzi',exist_ok=True);mt=L.Q+'/monta'
    for x in('monta.py','motore','web.sh'): ln(f'{mt}/{x}',f'{d}/{x}')
    ln(RIP,d+'/resa');ln(L.Q+'/dati/caratteri',d+'/asset');ln(mt+'/ui/base.css',d+'/ui/base.css');json.dump(C,open(d+'/copione.json','w'),ensure_ascii=False,indent=1);return d
MIS=dict(telefono=(720,1580,'tel'),computer=(1920,1080,'mon'),tablet=(1080,1440,'tab'));DA_SCH=dict(monitor='computer',telefono='telefono',tablet='tablet')
def camera(r):
    return json.load(open(f'{RIP}/pl_{r}/camera.json'))
def schermate(d,S):
    """i fotogrammi del gestionale vero diventano pagine: una per ogni schermo acceso di ogni inquadratura. Lo schermo inquadrato parte dal secondo giusto; quelli dietro restano vivi con un'altra sequenza, cosi' nessuno schermo e' mai spento o bucato."""
    import sequenze as Z;SQ={q['id']:q for q in Z.Q};T=open(L.Q+'/gira/clip.html').read();fatte={};us={x['sequenza'] for x in S};pr=[r['id'] for r in L.db().execute("select id from sequenze where stato='pronta' order by id")];P=[]
    def pagina(nome,q,da,amb,dietro):
        m=f"{d}/ui/mezzi/{q['id']}"
        if q['id'] not in fatte:
            u=L.cartella(q)+'/ui.mp4'
            if not os.path.isdir(m) or os.path.getmtime(m)<os.path.getmtime(u): shutil.rmtree(m,ignore_errors=True);os.makedirs(m);subprocess.run(['ffmpeg','-y','-v','error','-i',u,'-q:v','2',m+'/%05d.jpg'],check=True)
            fatte[q['id']]=len(os.listdir(m))
        w,h,c=MIS[q['formato']];chiaro={'camera_notte':.66,'ufficio_notte':.70,'ufficio_sera':.76,'bar_esterno':.76}.get(amb,.84)*(.62 if dietro else 1)
        t=T.replace('class=__CLASSE__',f'class={c} data-m="{w}x{h}"').replace('__BIANCO__',f'{chiaro:.3f}').replace('__DATI__',json.dumps(dict(id=q['id'],n=fatte[q['id']],fps=FPS,da=da,velocita=1.)))
        if c=='tab': t=t.replace('<body',f'<style>body{{width:{w}px;height:{h}px}}</style><body')
        p=f'{d}/ui/{nome}.html'
        if not os.path.exists(p) or open(p).read()!=t: open(p,'w').write(t)
    for n,x in enumerate(S):
        sch={};b=x['bersaglio'] if x['sequenza'] else None
        for k in camera(x['ripresa']).get('schermi',{}):
            f=DA_SCH.get(k)
            if k==b: pagina(f'c{n}',SQ[x['sequenza']],x['ui_da']-x['da'],x['ambiente'],False);sch[k]=f'c{n}'
            elif f:
                L_=[i for i in pr if i in SQ and SQ[i]['formato']==f and i not in us] or [i for i in pr if i in SQ and SQ[i]['formato']==('telefono' if f=='tablet' else f)]
                if L_: q=SQ[L_[(n*5+len(k))%len(L_)]];pagina(f'c{n}_{k}',q,1.5-x['da'],x['ambiente'],True);sch[k]=f'c{n}_{k}'
        P.append(sch)
    return P
def film(d,S,P):
    F=dict(riprese={},durata=S[-1]['a'],attacchi=[],piene=[])
    for n,x in enumerate(S):
        F['riprese'][f'r{n}']=dict(piatto='pl_'+x['ripresa'],da=x['da'],a=x['a'],t0=x['t0'],velocita=1.,schermi=P[n])
        if x.get('attacco'): F['attacchi'].append(dict(t=x['a'],**x['attacco']))
    json.dump(F,open(d+'/film.json','w'));return F
def riquadri(S,passo=.1):
    """dove sta lo schermo inquadrato, istante per istante (pixel del video finito): serve a non mettere mai le scritte sopra le cose importanti. -> [(t, x0,y0,x1,y1)]"""
    O=[]
    for x in S:
        C=camera(x['ripresa']);k=x['bersaglio'] if x['sequenza'] else None
        if k not in C.get('schermi',{}): continue
        Vv,Pp=np.array(C['v'],float).reshape(-1,4,4),np.array(C['p'],float).reshape(-1,4,4);q=np.array(C['schermi'][k],float).reshape(-1,4,3)
        for t in np.arange(x['da'],x['a'],passo):
            i=int(min(len(Vv)-1,max(0,round((t-x['da']+x['t0'])*60)-C['da'])));w=np.c_[q[min(i,len(q)-1)],np.ones(4)]@(Pp[i]@Vv[i]).T
            if (w[:,3]>.01).all(): X,Y=(w[:,0]/w[:,3]*.5+.5)*1080,(.5-w[:,1]/w[:,3]*.5)*1920;O.append((round(float(t),2),*[round(float(v)) for v in(X.min(),Y.min(),X.max(),Y.max())]))
    return O
SUONI_AMB=dict(salone='neon',camera_notte='orologio',ufficio_notte='accendi',ufficio_sera='accendi',bar_esterno='soffio',officina_banco='attrezzo',officina_auto='attrezzo',studio_nero='nascita',studio_bianco='soffio',studio_tunnel='passaggio')
def suoni(C,S,V,cta):
    """effetti: aggancio, attacchi, e quello che succede davvero nel gestionale in quel momento"""
    import sequenze as Z;SQ={q['id']:q for q in Z.Q};E=[(.04,'apertura',1.),(.10,SUONI_AMB.get(S[0]['ambiente'],'impulso'),.9)];h=C['hook'].get('suono');E+=[(.30,h,1.)] if h else []
    for a,b in zip(S,S[1:]):
        k=a.get('attacco',{}).get('tipo');E.append((a['a']-.02,'attraversa' if a['movimento']=='entra_schermo' else 'passaggio' if b['movimento'] in('frustata','rullo','caduta','spirale') else 'soffio',1. if k!='dissolvi' else .55))
    for x in S:
        q=SQ.get(x['sequenza']);
        if not q: continue
        inizio,fine=x['ui_da'],x['ui_da']+x['a']-x['da'];dd=lambda t:x['da']+t-inizio
        for a in q['g'].get('azioni',[]):
            L_=[]
            if 'jarvis' in a:
                j=a['jarvis'];t1=a['t']+j.get('ascolta',1.2);t2=t1+j.get('pensa',.7);p=' '.join(j['passi']);L_=[(a['t'],'ascolta',.8),(t1,'pensa',1),(t2+.05,'risposta',1)];w='soldi' if '€' in j['risposta'] else 'messaggio' if re.search('whatsapp|contatta|proposta|invia',p) else 'fatto';L_.append((t2+.55,{'migliora_foto':'foto','permuta_da_foto':'foto','apri_lavoro':'timbro','fattura_lavoro':'carta','preventivo':'carta','ordine_arrivato':'pacco','cerca_affari':'scansione'}.get(p,w),1))
            elif 'clic' in a: L_=[(a['t'],'tocco',1)]
            elif 'scrivi' in a: L_=[(a['t'],'scrivi',1)]
            elif 'scorri' in a: L_=[(a['t'],'scorri',.8)]
            E+=[(dd(t),n,v) for t,n,v in L_ if inizio-.05<=t<fine-.1]
    if cta is not None: E+=[(cta+.05,'nascita',.9),(cta+.35,'firma',1.)]
    return sorted(E)
def monta(C,larghezza=1080,solo=None):
    """solo = 'testi' o 'suono' : rifa' soltanto quel livello"""
    sys.path[:0]=[L.Q+'/dati'];import scipy.io.wavfile as W;from fab import musica as MU,testi as TE
    t0=time.time();d=prepara(C);fr=[s['parlato'] for s in C['scene']];v=d+'/voce.json'
    if os.path.exists(v) and json.load(open(v))['frasi']==fr: j=json.load(open(v));V,wav=j['tempi'],j['wav']
    else: V,wav=VO.genera(fr,d);json.dump(dict(frasi=fr,tempi=V,wav=wav),open(v,'w'),ensure_ascii=False)
    V,wav=VO.respira(V,C,wav,cart=d)
    if C['scene'][-1].get('sequenza') is None: V[-1]['a']=max(V[-1]['a'],V[-1]['da']+2.8)
    s_=d+'/scaletta.json';D=[round(o['a']-o['da'],3) for o in V]
    if os.path.exists(s_) and json.load(open(s_))['D']==D and json.load(open(s_))['scene']==C['scene']: S=json.load(open(s_))['S']
    else: S=regia.scaletta(C,D,C['id']+str(C.get('giro','')));json.dump(dict(D=D,scene=C['scene'],S=S),open(s_,'w'),ensure_ascii=False,indent=1)
    film(d,S,schermate(d,S));dur=S[-1]['a']
    if solo is None or not os.path.exists(d+'/immagini.mp4'):
        r=subprocess.run([sys.executable,d+'/monta.py','0',str(dur),d+'/immagini.mp4',str(FPS),str(larghezza)],cwd=d,env=dict(os.environ,PROF='1',COMPATTO='1',OPERAI=os.environ.get('OPERAI','2'),CRF='15',PRESET='veryfast'),capture_output=True,text=True)
        if r.returncode or 'RINUNCIO' in r.stdout or 'ERRORE' in r.stdout: raise SystemExit('montaggio: '+(r.stdout+r.stderr)[-900:])
    cta=next((x['da'] for x in S if x['frase']==len(V)-1),None) if S[-1]['sequenza'] is None and S[-1]['bersaglio']=='sfera' else None
    st=[V[n]['da'] for n,s in enumerate(C['scene']) if s.get('silenzio')];mu,info=MU.componi(dur,C.get('tono','svelto'),C['id'],st,cta) if M.R['audio']['musica'] else (np.zeros((2,int(dur*MU.R))),None);fx,fatti=MU.effetti(dur,suoni(C,S,V,cta),C['id']);vo=None
    if wav: rr,x=W.read(wav);vo=x.astype(float)/32768
    x=MU.mescola(mu,fx,vo);W.write(d+'/audio.wav',MU.R,(np.clip(x,-1,1).T*32767).astype(np.int16))
    T=TE.Scritte(C,V,S,dur,demo=True,Q=riquadri(S));w,h=1080,1920;out=f"{d}/{C['id']}.mp4";a=subprocess.Popen(['ffmpeg','-v','error','-i',d+'/immagini.mp4','-vf',f'scale={w}:{h}:flags=lanczos','-f','rawvideo','-pix_fmt','bgr24','-'],stdout=subprocess.PIPE);b=subprocess.Popen(['ffmpeg','-y','-v','error','-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}','-r',str(FPS),'-i','-','-i',d+'/audio.wav','-c:v','libx264','-preset','fast','-crf','19','-maxrate','14M','-bufsize','20M','-pix_fmt','yuv420p','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart',out+'.t.mp4'],stdin=subprocess.PIPE);n=0
    while True:
        q=a.stdout.read(w*h*3)
        if len(q)<w*h*3: break
        f=np.frombuffer(q,np.uint8).reshape(h,w,3).copy();T.su(f,n/FPS);b.stdin.write(f.tobytes());n+=1
    b.stdin.close();b.wait();a.wait();os.replace(out+'.t.mp4',out);json.dump(dict(musica=info,effetti=fatti,scritte=T.esami,voce=bool(wav),secondi=round(time.time()-t0)),open(d+'/lavoro.json','w'),ensure_ascii=False)
    return dict(file=out,durata=dur,S=S,V=V,dir=d)
