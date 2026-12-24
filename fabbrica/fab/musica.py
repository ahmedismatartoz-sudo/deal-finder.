"""musica.py · musica originale, ogni volta diversa: tonalita', giro, tempo, timbro e disegno nascono dal codice del video. Nessun campione di altri, nessun diritto da pagare."""
import numpy as np,zlib
from fab import suono as S
R=S.R;GIRI=[[(0,'m9'),(-4,'M7'),(3,'M7'),(-2,'6')],[(0,'m9'),(-2,'6'),(-4,'M7'),(-5,'m7')],[(0,'m7'),(3,'M7'),(-2,'6'),(-4,'M7')],[(0,'M7'),(-3,'m9'),(-7,'M7'),(-5,'6')],[(0,'m9'),(5,'m7'),(-4,'M7'),(-2,'6')]]
ACC=dict(m9=(0,3,7,14),M7=(0,4,7,11),m7=(0,3,7,10));ACC['6']=(0,4,7,9)
TONI=dict(misterioso=(92,102,.75),svelto=(118,126,1.),ironico=(104,112,.9),caldo=(88,98,.7),pratico=(106,114,.9),energico=(120,128,1.),diretto=(108,116,.95),spettacolare=(100,110,1.),consulente=(96,104,.75),visionario=(94,106,.85))
def lp(x,f): return np.stack([S.flt(c,"low",f) for c in x])
def componi(durata,tono='svelto',seme='x',stacchi=(),chiusura=None):
    """stacchi = secondi delle interruzioni (la musica si toglie e rientra); chiusura = inizio del marchio finale"""
    rg=np.random.default_rng(zlib.crc32(str(seme).encode()));N=int(durata*R);a,b,forza=TONI.get(tono,(104,114,.9));bpm=int(rg.integers(a,b+1));B=60/bpm;rad=int(rg.integers(45,54));giro=GIRI[int(rg.integers(len(GIRI)))];MU=np.zeros((2,N));KI=np.zeros(N);dis=[int(x) for x in rg.permutation(4)];tim=float(rg.uniform(.9,2.2));cas=[(0,2),(0,1,2,3),(0,2,3)][int(rg.integers(3))];bs=[(0,3,6),(0,3,4,6),(0,2,3,5,6)][int(rg.integers(3))]
    st=[0,1.2,min(4,durata*.2),durata*.55,durata*.8,(chiusura or durata-2),durata];li=[.30,.55,.8,.9,1.,.75,.35];liv=lambda t:float(np.interp(t,st,li))*forza
    def met(x,i,g=1.):
        n=min(x.shape[1],N-i)
        if n>0 and i>=0: MU[:,i:i+n]+=x[:,:n]*g
    def sega(f,n,det=.006,v=5):
        t=np.arange(n)/R;y=np.zeros((2,n))
        for i in range(v): ph=(t*f*(1+det*(i-(v-1)/2)/v*2)+rg.random())%1;s=2*ph-1;p=(i/(v-1)*2-1)*.8;y[0]+=s*(1-p)*.5;y[1]+=s*(1+p)*.5
        return y/v
    env=lambda n,a,d:(lambda t:np.minimum(1,t/a)*np.exp(-np.maximum(0,t-a)/d))(np.arange(n)/R)
    bat=0
    while bat*B<durata:
        t=bat*B;gr,ac=giro[(bat//4)%4];no=[rad+12+gr+x for x in ACC[ac]];no=[n-12 if n>rad+28 else n for n in no];ba=rad-12+gr;ba+=12 if ba<33 else 0;l=liv(t);i=int(t*R)
        if bat%4==0:
            n=int(4*B*R*1.15);p=lp(sum(sega(S.hz(m),n,.008) for m in no),500+2400*l);e=np.minimum(1,np.minimum(np.arange(n)/(.35*R),(n-np.arange(n))/(.5*R)));met(p*e*.10*(.45+.55*l),i)
        if l>.42 and (chiusura is None or t<chiusura-.05):
            if bat%4 in cas:
                n=int(.34*R);q=np.arange(n)/R;k=np.tanh(1.8*np.sin(2*np.pi*np.cumsum(46+130*np.exp(-q*34))/R)*np.exp(-q*8.5))*.5;met(np.stack([k,k]),i);m=min(n,N-i);KI[i:i+m]=np.maximum(KI[i:i+m],np.exp(-q*7)[:m])
            if bat%2==1: n=int(.2*R);s=S.flt(rg.normal(size=n),"band",[1300,7200])*env(n,.001,.055);met(np.stack([s,np.roll(s,180)]),i,.115)
            for j in range(8):
                u=i+int(j*B/2*R/2) if False else i+int(j*B/8*R*1)
                if j in bs and j%2==0 or (j in bs and l>.7): n2=int(.2*R);met(lp(sega(S.hz(ba),n2,.003,3)*env(n2,.004,.085),190+900*l),u,.26*(.4+.6*l))
                if l>.6 and j%2==0: h=S.flt(rg.normal(size=int(.05*R)),"high",8200)*env(int(.05*R),.001,.012 if j!=4 else .03);met(np.stack([h,h]),u,.03 if j!=4 else .05)
        for j in range(4):
            if l<.45 and (bat+j)%3: continue
            u=i+int(j*B/4*R);m=no[(bat*3+dis[j])%4]+12*(1+((bat+j)%5==0));n=int(.7*R);q=np.arange(n)/R;f=S.hz(m);y=np.sin(2*np.pi*f*q+tim*np.sin(4*np.pi*f*q)*np.exp(-q*9))*np.exp(-q*7.5)*np.minimum(1,q/.003);p=.5+.42*np.sin(bat*1.3+j*2.1);met(np.stack([y*(1-p)*2,y*p*2]),u,.055*(.35+.65*l))
        bat+=1
    MU*=1-.45*KI;t=np.arange(N)/R
    for s in stacchi: MU*=np.interp(t,[s-.03,s,s+.45,s+.62],[1,.06,.06,1])
    MU*=np.interp(t,[0,.03,durata-.6,durata],[0,1,1,0]);return S.riverbera(MU,"salone")*.35+MU,dict(bpm=bpm,nota=rad,battuta=B)
# ───────── effetti
def cose(nome,q):
    f=dict(apertura=lambda:S.colpo(q,1.9,(108,34)),serratura=lambda:S.lucchetto(q),impulso=lambda:S.battito(q),accendi=lambda:S.monitor_acceso(q),neon=lambda:S.neon(q,.7),motore=lambda:S.fari(q),passaggio=lambda:S.passa(q,1.,-.9,.9,.7),soffio=lambda:S.soffio(q,.8,.55,(240,1900,420),(-.6,.6)),attraversa=lambda:S.attraversa(q),ascolta=lambda:S.battito(q),pensa=lambda:S.elabora(q,.8),risposta=lambda:S.finestra(q),soldi=lambda:S.verde(q),fatto=lambda:S.conferma(q),messaggio=lambda:S.invia(q),arriva=lambda:S.ricevi(q),avviso=lambda:S.notifica(q),tocco=lambda:S.premi(q),scorri=lambda:S.scorri(q,.8),scansione=lambda:S.scansione(q,.9),carta=lambda:S.carta(q),timbro=lambda:S.timbro(q),foto=lambda:S.scatto(q),scrivi=lambda:S.digita(q,"14.400",.6),orologio=lambda:S.orologio(q),silenzio=lambda:S.rovescia_colpo(q,.5),nascita=lambda:S.nascita(q,1.3),firma=lambda:S.firma(q),pacco=lambda:S.nastro(q,.5),attrezzo=lambda:S.attrezzo(q));return f[nome]()
VOL=dict(apertura=.62,serratura=.6,impulso=.45,accendi=.3,neon=.3,motore=.3,passaggio=.34,soffio=.24,attraversa=.48,ascolta=.28,pensa=.13,risposta=.27,soldi=.27,fatto=.32,messaggio=.26,arriva=.26,avviso=.3,tocco=.34,scorri=.16,scansione=.24,carta=.3,timbro=.4,foto=.5,scrivi=.18,orologio=.3,silenzio=.35,nascita=.42,firma=.5,pacco=.24,attrezzo=.3)
def effetti(durata,E,seme='e'):
    """E = [(secondo, nome, volume=1)]"""
    N=int(durata*R);B=np.zeros((2,N));fatti=[]
    for n,e in enumerate(E):
        t,nome=e[:2];g=VOL[nome]*(e[2] if len(e)>2 else 1)
        try: x=cose(nome,S.seme(seme,n,nome))
        except Exception as z: print('suono saltato',nome,str(z)[:80]);continue
        p=0.
        if isinstance(x,tuple): x,p=x
        x=np.asarray(x,float);x=np.stack([x,x]) if x.ndim==1 else x;p=p if isinstance(p,(int,float)) else 0.;x=x/(np.abs(x).max()+1e-9)*g;i=int((t-p)*R);j=max(0,-i);i=max(0,i);m=min(x.shape[1]-j,N-i)
        if m>0: B[:,i:i+m]+=x[:,j:j+m];fatti.append((round(t,2),nome))
    return B,fatti
def mescola(MU,FX,voce=None,lufs=-14.,tetto=-1.2):
    nr=lambda x,l:x*S.db(l-S.lufs(x)) if np.abs(x).max()>1e-5 else x;N=MU.shape[1];senza=np.abs(MU).max()<1e-5;MU=nr(MU,-19.5);FX=nr(FX,-22.5)
    if voce is not None:
        v=np.pad(voce,(0,max(0,N-len(voce))))[:N];V=nr(np.stack([v,v]),-15.5);h=np.hanning(int(.30*R));p=np.clip(np.convolve((np.abs(v)>.012).astype(float),h/h.sum(),"same")*1.5,0,1);X=V+MU*(1-.62*p)+FX*(1-.35*p)
    else: X=MU*1.25+FX
    return S.limita(nr(X,lufs-(2.5 if senza and voce is None else 0)),tetto)
