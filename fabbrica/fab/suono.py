#!/usr/bin/env python3
# SUONO DEL FILM · solo effetti, niente musica. Tutto sintetizzato qui (numpy/scipy): nessun campione, nessun brano altrui.
#   nice -n 10 python3 audio/suono.py                 -> audio/suono.wav        effetti pieni (48 kHz stereo, 89 s)
#                                                        audio/suono_voce.wav   gli stessi effetti che si scansano sotto le frasi di comuni/voce.js
#                                                        audio/strati/*.wav     ambiente, telecamera, colpi, interfaccia, oggetti, jarvis
#   nice -n 10 python3 audio/suono.py --voce v.wav    -> in piu' audio/mix.wav  effetti + voce vera (si abbassano seguendo la voce, -14 LUFS)
#   nice -n 10 python3 audio/suono.py --catalogo      -> audio/catalogo.wav + elenco: ogni suono da solo
# Tempi: comuni/voce.js (frasi), comuni/passaggi.js (durata e confini), audio/telecamera.json (movimento vero, da audio/telecamera.mjs),
#        audio/eventi.json (elenco dei suoni: t = istante in cui l'occhio vede il colpo, il picco o l'arrivo).
import os
for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"): os.environ[k]="1"
import sys,re,json,zlib,time,subprocess as sp
import numpy as np
from functools import lru_cache
from scipy.signal import butter,sosfilt,sosfiltfilt,oaconvolve,resample_poly,lfilter
from scipy.ndimage import maximum_filter1d,minimum_filter1d,gaussian_filter1d
from scipy.io import wavfile
QUI=os.path.dirname(os.path.abspath(__file__));FILM=os.path.dirname(QUI);MONDO=os.path.join(os.path.dirname(FILM),"mondo")   # le frasi della voce stanno in ../mondo/comuni/voce.js
R=48000;TAU=2*np.pi
DUR=89.
N=int(round(DUR*R));NN=N+4*R

# ════════════════════════════ MATTONI ════════════════════════════
def seme(*k):return np.random.default_rng(zlib.crc32(repr(k).encode()))
def tt(d):return np.arange(int(round(d*R)))/R
def hz(m):return 440.*2**((m-69)/12)
def db(x):return 10**(x/20)
def sal(x):x=np.clip(x,0,1);return x*x*(3-2*x)
def flt(x,tipo,f,o=2):return sosfilt(butter(o,f,tipo,fs=R,output="sos"),x)
def bordi(x,a=.002,b=.012):                       # attacco e coda a coseno: mai uno scatto
    n=x.shape[-1];p=min(int(a*R),n//2);q=min(int(b*R),n//2);w=np.ones(n)
    if p:w[:p]=.5-.5*np.cos(np.pi*(np.arange(p)+.5)/p)
    if q:w[n-q:]=.5+.5*np.cos(np.pi*(np.arange(q)+.5)/q)
    return x*w
def uno(x):return x/(np.abs(x).max()+1e-12)
def somma(d,*pezzi,pre=0.):                       # pezzi (suono, istante, volume[, lato]) -> stereo lungo d; pre = spazio prima dello zero (allora torna anche l'istante)
    o=np.zeros((2,int(round((d+pre)*R))))
    for p in pezzi:metti(o,p[0],p[1]+pre,p[2],p[3] if len(p)>3 else 0.)
    return (o,pre) if pre else o
def metti(bus,x,t,g=1.,lato=0.):                  # mono o stereo; lato -1..1 a potenza costante (al centro ogni canale vale x)
    k=int(round(t*R))
    if k<0:
        x=x[...,-k:].copy();k=0;p=min(240,x.shape[-1])
        if p:x[...,:p]*=.5-.5*np.cos(np.pi*(np.arange(p)+.5)/p)
    m=min(x.shape[-1],bus.shape[1]-k)
    if m<=0:return
    a=(np.clip(lato,-1,1)+1)*np.pi/4;gl,gr=np.cos(a)*1.4142,np.sin(a)*1.4142
    if x.ndim==1:bus[0,k:k+m]+=g*gl*x[:m];bus[1,k:k+m]+=g*gr*x[:m]
    else:bus[0,k:k+m]+=g*min(gl,1.15)*x[0,:m];bus[1,k:k+m]+=g*min(gr,1.15)*x[1,:m]
def rumore(n,r,pend=-3.,ch=1,basso=20.,alto=19000.):   # rumore con pendenza in dB/ottava, volume medio 1
    X=np.fft.rfft(r.standard_normal((ch,n)));f=np.fft.rfftfreq(n,1/R);f[0]=f[1] if n>2 else 1
    X=X*(np.maximum(f,basso)/1000)**(pend/6.0206)/np.sqrt(1+(basso/f)**6)/np.sqrt(1+(f/alto)**8)
    x=np.fft.irfft(X,n);x/=np.sqrt((x**2).mean(-1,keepdims=True))+1e-12;return x[0] if ch==1 else x
def scolpisci(x,G,W=1024,blocco=700):             # filtro che cambia nel tempo: G(istanti,frequenze) -> (nf,nb) oppure (2,nf,nb), anche complesso
    x=np.atleast_2d(np.asarray(x,float));n=x.shape[1];H=W//4;nf=int(np.ceil((n+W)/H))+1
    y=np.pad(x,((0,0),(W,W*3)));w=np.sqrt(.5-.5*np.cos(TAU*(np.arange(W)+.5)/W));f=np.fft.rfftfreq(W,1/R);out=None
    for a in range(0,nf,blocco):
        k=np.arange(a,min(nf,a+blocco));tc=(k*H-W/2)/R
        s=np.fft.irfft(np.fft.rfft(y[:,(k*H)[:,None]+np.arange(W)]*w,axis=-1)*G(tc,f),W,axis=-1)*w*.5
        if out is None:out=np.zeros((s.shape[0],y.shape[1]))
        for q in range(4):
            fr=s[:,q::4];m=fr.shape[1]
            if m:p=(a+q)*H;out[:,p:p+m*W]+=fr.reshape(s.shape[0],-1)
    return out[:,W:W+n]
class Turbolenza:                                 # increspature casuali nel tempo e nelle frequenze: l'aria vera non e' mai liscia
    def __init__(s,d,r,dt=.012,nb=22,morb=1.3):
        Z=gaussian_filter1d(r.standard_normal((int(d/dt)+12,nb)),morb,axis=0);s.Z=Z/Z.std();s.dt=dt;s.nb=nb
    def __call__(s,tc,f):
        i=np.clip(tc/s.dt+3,0,len(s.Z)-2.001);a=i.astype(int);k=(i-a)[:,None];z=s.Z[a]*(1-k)+s.Z[a+1]*k
        b=np.clip(np.log2(np.maximum(f,30)/30)/9.4*(s.nb-1),0,s.nb-1.001);c=b.astype(int);q=b-c;return z[:,c]*(1-q)+z[:,c+1]*q
def orecchie(p,f,rit=.00024):                     # posizione -1..1 nel tempo -> due orecchie: bassi quasi al centro, acuti piu' laterali, piccolo ritardo
    p=np.atleast_1d(p)[:,None];q=np.clip(p*(.34+.62*f/(f+800.)),-1,1);a=(q+1)*np.pi/4;w=TAU*f*rit
    return np.stack([np.cos(a)*np.exp(-1j*w*np.maximum(p,0)),np.sin(a)*np.exp(-1j*w*np.maximum(-p,0))])*1.4142
def modi(F,A,T,d,contatto=.0005):                 # colpo su un corpo che risuona: frequenze, ampiezze, tempi di spegnimento; contatto = morbidezza del tocco
    t=tt(d);y=np.zeros(len(t))
    for f,a,T6 in zip(F,A,T):
        if f<21000:y+=a*np.exp(-6.91*t/T6)*np.sin(TAU*f*t)
    k=max(2,int(contatto*R));h=np.hanning(k+2)[1:-1];y=np.convolve(y,h/h.sum())[:len(t)];return bordi(y,.0003,min(.03,d*.3))
def scoppio(r,d,f0,f1,dec,att=.0004):             # sbuffo brevissimo di rumore in banda
    n=int(round(d*R));t=np.arange(n)/R;x=rumore(n+2400,r,0.)[1200:1200+n];x=flt(x,"band",[f0,min(f1,20000)]);return bordi(x*np.exp(-t/dec),att,d*.35)
def onda(f,d=None):f=np.asarray(f,float);return np.sin(TAU*np.cumsum(f)/R)
def scivolo(a,b,n,k=1.):return a*(b/a)**(np.linspace(0,1,n)**k)      # frequenza che scivola
def sature(x,k):return np.tanh(k*x)/np.tanh(k)
# livello percepito (K-weighting, finestra di 100 ms): serve a dosare ogni suono con lo stesso metro
KS=np.array([[1.53512485958697,-2.69169618940638,1.19839281085285,1.,-1.69065929318241,.73248077421585],[1.,-2.,1.,1.,-1.99004745483398,.99007225036621]])
def forza(x,fin=.1):
    y=sosfilt(KS,np.atleast_2d(x));e=(y**2).sum(0)*(2 if x.ndim==1 else 1);k=int(fin*R);e=np.pad(e,(k,k));c=np.cumsum(e);return -.691+10*np.log10((c[k:]-c[:-k]).max()/k+1e-14)
def lufs(x):                                      # integrato con doppia soglia (BS.1770)
    y=sosfilt(KS,x);e=np.cumsum(np.pad((y**2).sum(0),(1,0)));k=int(.4*R);h=k//4;i=np.arange(0,x.shape[1]-k,h);p=(e[i+k]-e[i])/k
    l=-.691+10*np.log10(p+1e-14);a=p[l>-70]
    if not len(a):return -99.
    s=-.691+10*np.log10(a.mean())-10;return -.691+10*np.log10(p[(l>-70)&(l>s)].mean())

# ════════════════════════════ STANZE (riverberi) ════════════════════════════
def coda_diffusa(r,d,T,att,pend=-1.5,ch=2):       # coda di sala: ogni frequenza si spegne col suo tempo T(f)
    n=int(round(d*R));x=rumore(n,r,pend,ch);t=np.arange(n)/R
    y=scolpisci(x,lambda tc,f:10**(-3*np.clip(tc,0,None)[:,None]/T(np.maximum(f,20))[None]),W=1024);return bordi(y*np.minimum(t/att,1)**1.5,.001,d*.25)
def primi_echi(L,sorg,mic,assorb,ordine=5,dm=.17):# prime riflessioni vere di una stanza a scatola (sorgenti immagine), due microfoni a 17 cm girati di 55 gradi
    n=int(.12*R);o=np.zeros((2,3,n));q=np.arange(-ordine,ordine+1)
    X=[np.array([2*i*l+s for i in q for s in(p,-p)]) for l,p in zip(L,sorg)]
    nr=[np.array([abs(i)+abs(i-u) for i in q for u in(0,1)]) for _ in L]
    for a,x in enumerate(X[0]):
        for b,y in enumerate(X[1]):
            R0=nr[0][a]+nr[1][b]
            if R0>ordine:continue
            for c,z in enumerate(X[2]):
                k=R0+nr[2][c]
                if k==0 or k>ordine:continue
                for m,s in((0,-1),(1,1)):
                    v=np.array([x-mic[0]-s*dm/2,y-mic[1],z-mic[2]]);D=np.sqrt((v**2).sum());i=D/343*R
                    if i>=n-2:continue
                    ca=np.cos(np.arctan2(v[0],v[1])-s*np.radians(55))*np.hypot(v[0],v[1])/D;g=(.5+.5*ca)/D;j=int(i);u=i-j
                    for w,be in enumerate(assorb):o[m,w,j]+=g*be**k*(1-u);o[m,w,j+1]+=g*be**k*u
    y=np.stack([flt(o[m,0],"low",400)+flt(flt(o[m,1],"high",400),"low",3000)+flt(o[m,2],"high",3000) for m in(0,1)]);return y
@lru_cache(None)
def stanza(nome):
    r=seme("stanza",nome)
    if nome=="ufficio":  # piccola, legno e tessuto, scura
        e=primi_echi((5.2,4.4,2.8),(2.9,2.6,1.1),(2.5,1.3,1.35),(.82,.72,.5));c=coda_diffusa(r,.75,lambda f:.46/(1+(f/5200)**1.2)+.06,.012);w=.55;pre=.0
    elif nome=="salone": # vetro e pavimento lucido
        e=primi_echi((22,14,5.4),(12.4,8.2,1.2),(10.6,4.4,1.3),(.9,.88,.7),4);c=coda_diffusa(r,2.6,lambda f:2.15/(1+(f/4200)**1.3)+.12,.045);w=.9;pre=.012
    elif nome=="officina": # cemento e lamiera: qualche risonanza
        e=primi_echi((17,12,6),(9.4,7.6,1.1),(8.2,3.5,1.4),(.92,.9,.72),4);c=coda_diffusa(r,2.,lambda f:(1.55+.5*np.exp(-((np.log2(f/310))/.35)**2))/(1+(f/3600)**1.3)+.1,.03);w=.85;pre=.008
    elif nome=="nero":   # il vuoto prima del logo
        e=np.zeros((2,int(.12*R)));c=coda_diffusa(r,4.2,lambda f:3.4/(1+(f/3800)**1.1)+.2,.05,-2.);w=1.;pre=.02
    else:                # spazio digitale: enorme, setoso, senza pareti
        e=np.zeros((2,int(.12*R)));c=coda_diffusa(r,4.6,lambda f:3.6/(1+(f/5200)**1.1)+.25,.075,-1.);w=1.;pre=.028
    n=max(e.shape[1],c.shape[1])+int(pre*R);h=np.zeros((2,n));c=flt(c,"high",150 if nome!="ufficio" else 190);c/=np.sqrt((c**2).sum(1,keepdims=True))
    if e.any():e=e/np.sqrt((e**2).sum(1,keepdims=True));h[:,:e.shape[1]]+=e*(1-w*.55)
    k=int((pre+(.018 if e.any() else 0))*R);h[:,k:k+c.shape[1]]+=(c*w)[:,:n-k];return h/np.sqrt((h**2).sum(1).mean())
def riverbera(x,nome):h=stanza(nome).astype(np.float32);x=x.astype(np.float32);return np.stack([oaconvolve(x[c],h[c])[:x.shape[1]] for c in(0,1)]).astype(float)
def riverbera_tratti(q,nome,basso):               # come sopra ma solo dove c'e' suono (molto piu' svelto), togliendo i bassi inutili alla coda
    o=np.zeros_like(q);b=4800;m=q.shape[1]//b;a=np.abs(q[:,:m*b]).max(0).reshape(m,b).max(1)>1e-7;i=0;H=stanza(nome).shape[1]
    while i<m:
        if not a[i]:i+=1;continue
        j=i;v=0
        while j<m and v<12:v=0 if a[j] else v+1;j+=1
        k0,k1=i*b,min(j*b+H,q.shape[1]);o[:,k0:k1]+=riverbera(flt(flt(np.pad(q[:,k0:min(j*b,q.shape[1])],((0,0),(0,k1-min(j*b,q.shape[1])))),"high",basso),"low",9500,1),nome);i=j
    return o

# ════════════════════════════ ARIA E MOVIMENTO ════════════════════════════
def soffio(r,d=.9,pic=.6,f=(240,1600,420),lato=(-.7,.7),corpo=.5,seta=.5,largo=.85,turb=.38,diff=.4,sale=2.2,cala=1.6,canna=.8):
    """aria che passa: la banda sale fino al picco e ricade (doppler), attraversa lo spazio da lato[0] a lato[1]"""
    n=int(round(d*R));T=Turbolenza(d,r);l0,l1,l2=np.log2(f);RI=[(o+r.uniform(-.18,.18),canna*r.uniform(.4,1.),r.uniform(.07,.13)) for o in((-.75,.35,1.25),(-.45,.70),(-.95,.10,1.05))[r.integers(3)]]     # ogni soffio ha il suo colore: poche risonanze che si muovono con lui
    def E(u):return np.where(u<pic,np.sin(np.pi/2*np.clip(u/pic,0,1))**sale,np.cos(np.pi/2*np.clip((u-pic)/(1-pic),0,1))**cala)*((u>=0)&(u<=1))
    def G(tc,fr):
        u=tc/d;e=E(u)[:,None];c=np.where(u<pic,l0+(l1-l0)*np.clip(u/pic,0,1)**1.6,l1+(l2-l1)*sal((u-pic)/(1-pic)))[:,None];D=np.log2(np.maximum(fr,15))[None]-c
        s=np.exp(-(D/largo)**2)+.28*np.exp(-((D+1.35)/1.1)**2)+.30*seta*e**1.5*np.exp(-((D-1.85)/.95)**2)
        for o,g,w in RI:s=s*(1+g*np.exp(-((D-o)/w)**2))
        return np.maximum(s*(1+turb*T(tc,fr)),0)*e
    def P(tc):x=(tc/d-pic)/.34;return lato[0]+(lato[1]-lato[0])*(.5+.5*np.tanh(x*1.5))
    y=scolpisci(rumore(n,r,-3.),lambda tc,fr:G(tc,fr)*orecchie(P(tc),fr))+diff*scolpisci(rumore(n,r,-3.,2),G)
    if corpo:                                    # il petto del movimento: aria bassa, al centro
        lo=scolpisci(rumore(n,r,-3.),lambda tc,fr:E(tc/d)[:,None]**1.4*np.exp(-((np.log2(np.maximum(fr,10)/(78+60*E(tc/d))[:,None]))/.62)**2),W=4096)[0];y=y+corpo*1.5*lo*np.abs(y).max()/(np.abs(lo).max()+1e-9)*.55
    return bordi(y,.006,.02)
def polvere(r,d,dens,f=(2200,9000),dur=(.008,.05),largo=.95,amp=None,note=None,stringe=False):
    """pulviscolo di luce: granelli brevissimi; dens(u) = granelli al secondo; note = frequenze di vetro a cui si avvicinano; stringe = dai lati al centro"""
    o=np.zeros((2,int((d+.12)*R)));t=0.;u=0.
    while True:
        t+=r.exponential(1/max(dens(min(u,1)),.5));u=t/d
        if u>=1:break
        q=r.uniform(*dur);n=int(q*R);fr=f[0]*(f[1]/f[0])**r.random()
        if note is not None:fr=note[r.integers(len(note))]*(1+r.normal(0,.05*(1-u)+.002))
        k=np.arange(n)/R;w=np.sin(np.pi*(np.arange(n)+.5)/n)**2*np.exp(-k/q*1.8);x=np.sin(TAU*fr*k+r.uniform(0,TAU))*w
        metti(o,x,t,(.25+.75*r.random()**2)*(amp(u) if amp else 1.)*(3000/max(fr,3000))**.5,r.uniform(-1,1)*largo*((1-.85*u) if stringe else 1))
    return o
def crescendo(r,d=1.6,f=(260,6200),nota=50,tono=.5,taglio=.05,trem=(5,19)):
    """rincorsa: aria che si stringe e sale, grappolo di toni che scivola verso l'alto con un tremito che accelera; finisce di netto sull'istante"""
    n=int(round(d*R));u=np.arange(n)/n;T=Turbolenza(d,r)
    def G(tc,fr):
        x=np.clip(tc/d,0,1);c=np.log2(f[0])+(np.log2(f[1]/f[0]))*x**1.5;D=np.log2(np.maximum(fr,15))[None]-c[:,None];return np.maximum(np.exp(-(D/(1.05-.45*x[:,None]))**2)*(1+.35*T(tc,fr)),0)*(x**2.3)[:,None]
    y=uno(scolpisci(rumore(n,r,-3.,2),G))*.55;fa=trem[0]*(trem[1]/trem[0])**u;tr=1-(.15+.5*u)*(.5+.5*np.cos(TAU*np.cumsum(fa)/R));z=np.zeros((2,n))
    for i,m in enumerate((nota,nota+7,nota+12,nota+14,nota+19,nota+24)):
        for c in(0,1):
            de=1+(.0035 if c else -.0035)*(1+i*.3);ph=TAU*np.cumsum(hz(m)*de*2**(u**2.2*1.0))/R+r.uniform(0,TAU);z[c]+=(np.sin(ph)+.33*np.sin(2*ph)*u+.16*np.sin(3*ph)*u**2)/(1+i*.55)
    y+=tono*uno(z*tr*u**2.0)*.42;s=onda(scivolo(38,92,n,1.6))*u**3*.35;y+=s
    k=int(taglio*R);w=np.ones(n);w[n-k:]=np.cos(np.linspace(0,np.pi/2,k))**2;return bordi(y*w,.04,.002)
def rovescio(x,nome,d):                          # l'eco di un suono che non e' ancora arrivato: riverbero al contrario
    y=riverbera(np.pad(x if x.ndim==2 else np.stack([x,x]),((0,0),(0,int(round(d*R))))),nome)[:,:int(round(d*R))][:,::-1];u=np.linspace(0,1,y.shape[1]);return bordi(y*u**1.3,.03,.006)

# ════════════════════════════ COLPI ════════════════════════════
def colpo(r,d=1.9,f=(118,37),peso=1.,aria=.5,testa_=.6,cor=.45):
    """impatto profondo: sub che scende, petto, tocco di feltro, polvere d'aria larga; le armoniche lo fanno sentire anche dal telefono"""
    t=tt(d);s=np.sin(TAU*np.cumsum(f[1]+(f[0]-f[1])*np.exp(-t*15))/R)*np.exp(-t*2.9)*np.minimum(t/.004,1);p=np.sin(TAU*np.cumsum(66+130*np.exp(-t*34))/R)*np.exp(-t*15)
    arm=flt(flt(np.tanh(5*s*np.exp(-t*1.8)),"high",95),"low",520);te=flt(scoppio(r,.12,90,1500,.022,.0008),"low",1700);te=np.pad(te,(0,len(t)-len(te)))
    o=np.stack([peso*sature(s,1.4)*.95+p*.55+cor*arm*.42+testa_*te/ (np.abs(te).max()+1e-9)*.34]*2);T=Turbolenza(d,r)
    if aria:a=scolpisci(rumore(len(t),r,-4.,2),lambda tc,fr:np.maximum((np.exp(-np.maximum(tc,0)*5.5)*(tc>=0))[:,None]*np.exp(-((np.log2(np.maximum(fr,20)/420))/1.5)**2)*(1+.3*T(tc,fr)),0));o+=aria*uno(a)*.22
    return bordi(o,.0012,.35)
def tonfo(r,f=(92,48),d=.55,v=1.):t=tt(d);y=np.sin(TAU*np.cumsum(f[1]+(f[0]-f[1])*np.exp(-t*26))/R)*np.exp(-t*9);a=flt(np.tanh(3*y),"band",[110,600])*.3;return bordi(y+a+np.pad(flt(scoppio(r,.05,120,900,.010,.0008),"low",1100)*.35,(0,len(t)-int(.05*R))),.0015,.12)*v
def battito(r,v=1.):                             # cuore di Jarvis: due tocchi bassi e tondi
    return somma(.75,(tonfo(r,(84,52),.42),0,.62*v),(tonfo(r,(96,58),.5),.17,1.*v))

def rovescia_colpo(r,d=.5):                       # l'onda d'urto che torna indietro: gonfia fino all'istante del colpo
    t=tt(.35);x=np.stack([np.sin(TAU*np.cumsum(58+70*np.exp(-t*20))/R)*np.exp(-t*8)*.6+flt(rumore(len(t),r,-4.),"low",1400)*np.exp(-t*14)*.5]*2);y=uno(rovescio(x,"salone",d));u=np.linspace(0,1,y.shape[1]);return bordi(y*u**.8,.04,.004)*.8

# ════════════════════════════ VETRO, FELTRO, CLIC ════════════════════════════
def vetro(f,d=1.2,v=.7,r=None,duro=.5,corpo=.3,spegni=1.):
    """nota di vetro morbida, stereo: due corde che battono piano, ottava, due modi inarmonici brevi, tocco di feltro"""
    r=r or seme("vetro",round(f),v);t=tt(d);k=(f/880)**.45*spegni;o=[]
    for c in(-1,1):
        b=.0007*c+r.normal(0,.0002);y=.62*np.sin(TAU*f*(1+b)*t)*np.exp(-t*3.7*k)+.38*np.sin(TAU*f*(1-b*1.7)*t+.7)*np.exp(-t*5.2*k)+corpo*np.sin(TAU*f*.5*t)*np.exp(-t*10*k)
        y+=.20*v*np.sin(TAU*2.003*f*t+.3*c)*np.exp(-t*8.5*k)+.15*v*duro*np.sin(TAU*2.76*f*(1+b)*t)*np.exp(-t*20*k)+.06*v*duro*np.sin(TAU*5.4*f*t)*np.exp(-t*46*k);o.append(y)
    o=np.stack(o);a=.0035-.0022*duro;o*=.5-.5*np.cos(np.pi*np.minimum(t/a,1));fe=flt(scoppio(r,.03,300,2600,.006,.0006),"low",3200);o[:,:len(fe)]+=.10*v*uno(fe);return bordi(o,.0004,d*.3)*.5
def feltro(r,f=210,v=1.,chiaro=.5):               # tocco di feltro su legno: il corpo di quasi tutta l'interfaccia
    j=lambda s=.025:1+s*r.standard_normal();y=modi([f*j(),f*2.31*j(),f*4.1*j(),f*7.6*j()],[1,.42,.22*chiaro,.10*chiaro],[.085,.05,.026,.013],.16,.0011);s=scoppio(r,.03,500,3800,.0035,.0005);y[:len(s)]+=.16*chiaro*uno(s);return y*v*.6
def clic(r,v=1.,chiaro=1.,rilascio=.078,su=.34):  # clic morbido: pressione + rilascio piu' piccolo e piu' alto
    j=lambda s=.03:1+s*r.standard_normal();o=np.zeros(int((rilascio+.13)*R))
    for q,(t0,g,h) in enumerate(((0,1.,1.),(rilascio*j(.06),su,1.19))):
        y=modi([232*j()*h,655*j()*h,1510*j()*h,2980*j()*h,5300*j()*h],[1.,.50,.44,.22*chiaro,.07*chiaro],[.040,.026,.015,.0085,.005],.12,.00045);s=scoppio(r,.012,1300,6800,.0011,.0002);y[:len(s)]+=.30*chiaro*uno(s);k=int(t0*R);o[k:k+len(y)]+=g*y[:len(o)-k]
    return bordi(o,.0002,.03)*v*.6
def tasto(r,v=1.,spazio=False,su=True):            # tasto di una tastiera premium: fondo corsa, cassa, ritorno leggero
    h=(.72 if spazio else 1.)*(1+.05*r.standard_normal());o=np.zeros(int(.2*R));y=modi([205*h,430*h,1180*h,2350*h,4300*h],[.75,.8,.42,.26,.12],[.034,.026,.012,.007,.004],.10,.0007);s=scoppio(r,.014,900,7000,.0016,.0003);y[:len(s)]+=.42*uno(s);o[:len(y)]+=y
    if su:k=int(r.uniform(.055,.095)*R);z=modi([480*h,1650*h,3600*h],[.4,.34,.18],[.014,.008,.004],.05,.0004);o[k:k+len(z)]+=.30*z
    return bordi(o,.0002,.03)*v*.55
def tic(r,f=1900,v=1.):                            # scatto minuscolo dei contatori
    y=modi([f*.31,f,f*2.4],[.55,.6,.12],[.018,.010,.004],.04,.0006);return y*v*.6
def nastro(r,d,f=(3500,6200),lato=(-.6,.6),v=1.):  # filo di luce che disegna un bordo
    n=int(round(d*R));T=Turbolenza(d,r,.02);e=lambda u:np.sin(np.pi*np.clip(u,0,1))**.8
    return uno(scolpisci(rumore(n,r,-1.),lambda tc,fr:np.maximum(e(tc/d)[:,None]*np.exp(-((np.log2(np.maximum(fr,20)/(f[0]*(f[1]/f[0])**np.clip(tc/d,0,1))[:,None]))/.28)**2)*(1+.5*T(tc,fr)),0)*orecchie(lato[0]+(lato[1]-lato[0])*np.clip(tc/d,0,1),fr)))*v*.4
def corda(r,f,d=.6,smorza=.985,v=1.):              # pizzico (corda di Karplus-Strong)
    P=R/f-.5;p=int(P);q=P-p;x=np.zeros(int(d*R));x[:p]=flt(r.standard_normal(p),"low",min(5200,f*7));x[:p]-=x[:p].mean();a=np.zeros(p+3);a[0]=1;g=smorza*.5;a[p]-=g*(1-q);a[p+1]-=g;a[p+2]-=g*q;y=flt(lfilter([1.],a,x),"high",f*.6);return bordi(uno(y),.001,d*.3)*v*.5

# ════════════════════════════ JARVIS ════════════════════════════
def aria_intonata(r,d,f,E,larg=.018,arm=(1,.35,.12),W=4096,lato=None):   # fiato che canta una nota (vetro strofinato): rumore strettissimo attorno a f(t)
    n=int(round(d*R))
    def G(tc,fr):
        q=np.maximum(f(np.clip(tc/d,0,1)),20)[:,None];x=np.log2(np.maximum(fr,15))[None];s=sum(a*np.exp(-((x-np.log2(q*(k+1)))/larg)**2) for k,a in enumerate(arm))
        g=s*E(np.clip(tc/d,0,1))[:,None]*((tc>-.05)&(tc<d+.05))[:,None];return g if lato is None else g*orecchie(lato(np.clip(tc/d,0,1)),fr)
    return bordi(uno(scolpisci(rumore(n,r,-1.,2 if lato is None else 1),G,W=W)),.01,.03)
def coro(r,note,d,att=.35,cala=1.7,v0=(430,820,2500),v1=(730,1190,2650),apre=.6,fiato=.16):
    """voce di vetro: armoniche filtrate da una bocca che passa da 'o' ad 'a'. E' il timbro di Jarvis"""
    t=tt(d);o=np.zeros((2,len(t)));tg=np.linspace(0,d,240);k=sal(tg/apre)[:,None];FO=np.array(v0)*(1-k)+np.array(v1)*k;AF=np.array([1.,.62,.20]);BF=np.array([150.,190.,420.])
    bocca=lambda fr:(AF*np.exp(-((fr-FO)/BF)**2)).sum(1)+.05
    for m in note:
        f=hz(m)
        for c in(0,1):
            for s in(-1,0,1):
                ph=TAU*np.cumsum(f*2**((s*4.2+(1.4 if c else -1.4)+2.2*np.sin(TAU*4.7*t+r.uniform(0,6))*sal(t/.7))/1200))/R+r.uniform(0,TAU)
                for n in range(1,int(min(14,6200/f))+1):o[c]+=np.interp(t,tg,bocca(n*f))*np.sin(n*ph+n*.7)/n**1.05/len(note)**.5
    b=scolpisci(rumore(len(t),r,-2.,2),lambda tc,fr:np.stack([bocca(x) for x in np.maximum(fr,20)],1)[np.clip((np.clip(tc,0,d)/d*239).astype(int),0,239)])
    e=np.sin(np.pi/2*np.minimum(t/att,1))**2*np.exp(-np.maximum(t-att,0)*cala);return bordi((uno(o)+fiato*uno(b))*e,.01,d*.35)*.7
FIRMA=((0.,74,.58),(.105,81,.68),(.21,88,.62),(.42,83,1.))     # re la mi si: quattro quinte arrotolate, l'ultima ricade e resta aperta. E' la firma di Jarvis
def firma(r,lunga=False,v=1.):                    # istante = prima nota; l'appoggio arriva .42 s dopo
    d=4.2 if lunga else 2.5;pre=.5;o=np.zeros((2,int((pre+d)*R)));k=[vetro(hz(m),1.0 if i<3 else d*.72,.6+.2*g,r,.42,.34,.85 if i<3 else .55) for i,(a,m,g) in enumerate(FIRMA)]
    acc=somma(.5,*[(x[:,:int(.4*R)],0,.4) for x in k]);metti(o,uno(rovescio(acc,"spazio",pre)),0,.10*v)                # inspira
    for i,(a,m,g) in enumerate(FIRMA):
        metti(o,k[i],pre+a,.62*g*v,(-.32,.30,-.12,.06)[i]);metti(o,vetro(hz(m-12),.7 if i<3 else 1.6,.4,r,.2,.2,.9),pre+a,.22*g*v,(.2,-.2,.1,0)[i])
    metti(o,coro(r,(59,64,69,71) if lunga else (59,66,71),d-.2,.40,1.15 if lunga else 1.7),pre+.10,.20*v)           # la voce di vetro che apre la bocca
    metti(o,tonfo(r,(82,50),.42),pre,.26*v);metti(o,tonfo(r,(98,49 if lunga else 55),.75),pre+.42,.55*v)                  # il cuore
    al=np.sin(np.pi/2*np.minimum(tt(d-.5)/.30,1))**2;metti(o,vetro(hz(95),d-.5,.3,r,.1,0.,.45)*al,pre+.45,.070*v,.25);metti(o,polvere(r,.8,lambda u:150*(1-u)**2,(4200,9800)),pre+.42,.045*v)   # la luce che resta
    return bordi(o,.01,.5),pre
def fatto(r,v=1.):return somma(1.,(vetro(hz(88),.35,.5,r,.4,.2,1.3),0,.42,-.12),(vetro(hz(83),.9,.6,r,.4,.3,.95),.095,.62,.10),(tonfo(r,(92,58),.35),.095,.22))   # "fatto": le ultime due note della firma
def nascita(r,d=1.6,v=1.):                        # la sfera si forma: particelle che si stringono, onde di luce, un grave che si accende
    o=np.zeros((2,int((d+.4)*R)));NV=[hz(m) for m in(86,93,95,98,100,102,107)];metti(o,polvere(r,d,lambda u:40+430*u**1.4,(1900,8800),(.010,.06),1.,lambda u:.25+.75*u,NV,True),0,.30*v)
    metti(o,uno(aria_intonata(r,d+.2,lambda u:146.8*2**(sal(u*1.1)*1.0),lambda u:np.clip(u,0,1)**1.8*np.cos(np.pi/2*np.clip((u-.88)/.12,0,1)),.022,(1,.6,.3,.16))),0,.34*v)
    for i,(a,g) in enumerate(((.18,.55),(.48,.75),(.78,1.))):metti(o,onda_luce(r,.62,(190+70*i,620+240*i),(-1)**i*.6),a*d-.24,.42*g*v)
    t=tt(d+.1);metti(o,np.sin(TAU*np.cumsum(scivolo(36.7,73.4,len(t),1.4))/R)*(t/t[-1])**2*np.cos(np.pi/2*np.clip((t/t[-1]-.93)/.07,0,1)),0,.34*v);return bordi(o,.02,.1),d
def onda_luce(r,d=.8,f=(220,800),lato=0.,v=1.):   # una onda che si allarga dalla sfera
    x=soffio(r,d,.38,(f[0],f[1],f[0]*.8),(lato,-lato),.35,.25,.7,.3,.55,1.8,1.5);t=tt(d);y=np.sin(TAU*np.cumsum(110+37*np.sin(np.pi*np.minimum(t/d,1)))/R)*np.sin(np.pi*t/d)**2;return (uno(x)*.8+.30*y)*v
def fioritura(r,d=2.4,note=(50,57,62,64,69),v=1.):# luce che si espande: aria larghissima + voce di vetro
    n=int(round(d*R));T=Turbolenza(d,r)
    def G(tc,fr):
        q=np.maximum(tc,0);D=np.log2(np.maximum(fr,20))[None]-np.log2(380+1750*np.exp(-q*2.4))[:,None];return np.maximum((np.minimum(q/.05,1)*np.exp(-q*2.7))[:,None]*np.exp(-(D/1.3)**2)*(1+.3*T(tc,fr)),0)
    o=.46*uno(scolpisci(rumore(n,r,-3.,2),G))+.55*coro(r,note,d,.22,1.35);p=polvere(r,1.1,lambda u:260*(1-u)**1.6,(3600,9800))[:,:n];o[:,:p.shape[1]]+=.10*p;return bordi(o,.004,d*.35)*v
def risucchio(r,d=.8,v=1.):                       # tutto rientra al centro: larghissimo -> un punto
    n=int(round(d*R));T=Turbolenza(d,r);x=rumore(n,r,-3.,2)
    def G(tc,fr):
        u=np.clip(tc/d,0,1);c=np.log2(300)+3.6*u**1.7;g=np.maximum(np.exp(-((np.log2(np.maximum(fr,15))[None]-c[:,None])/(1.2-.65*u[:,None]))**2)*(1+.35*T(tc,fr)),0)*(u**1.9)[:,None];return g
    y=scolpisci(x,G);m=y.mean(0);u=np.arange(n)/n;y=y*(1-u**2*.9)+m*(u**2*.9)*1.35;y=uno(y);s=onda(scivolo(70,190,n,2.))*u**2.6*.30;w=np.ones(n);k=int(.018*R);w[n-k:]=np.cos(np.linspace(0,np.pi/2,k))**2;return bordi((y*.6+s)*w,.03,.002)*v
def flussi(r,d=2.,n=7,v=1.):                      # fili luminosi che corrono verso il centro
    o=np.zeros((2,int((d+.2)*R)))
    for i in range(n):q=r.uniform(.55,.95);a=(d-q)*i/max(n-1,1);p=(-1)**i*r.uniform(.6,1.);f=2100*2**r.uniform(0,1.3);metti(o,nastro(r,q,(f,f*1.8),(p,p*.05)),a,.5*(.5+.5*i/n));metti(o,aria_intonata(r,q,lambda u,m=(74,76,81,83,86,88,93)[i%7]:hz(m)*(1+.02*u),lambda u:np.sin(np.pi*u)**1.4,.012,(1,.2),2048,lambda u,p=p:p*(1-u)),a,.16)
    return bordi(o,.05,.05)*v

# ════════════════════════════ INTERFACCIA ════════════════════════════
def notifica(r,v=1.,note=(81,88)):                # la notifica di Skovo: feltro, due vetri, un alito di luce
    return somma(1.6,(feltro(r,170,.8,.4),0,.55),(tonfo(r,(120,74),.22),0,.20),(vetro(hz(note[0]),.8,.6,r,.45,.35,1.),.004,.52*v,-.14),(vetro(hz(note[1]),1.4,.75,r,.45,.3,.8),.092,.62*v,.14),(polvere(r,.6,lambda u:170*(1-u)**1.5,(4200,9600)),.09,.055))
def canale(r,k,v=1.):                             # cinque avvisi diversi, tutti inventati
    if k==0:                                      # goccia
        t=tt(.35);g=lambda a,b:np.sin(TAU*np.cumsum(a*(b/a)**np.minimum(t/.045,1))/R)*np.exp(-t*25)*np.minimum(t/.003,1);return somma(.5,(bordi(g(590,1040),.001,.1),0,.55),(bordi(g(740,1290),.001,.1),.098,.34),(feltro(r,240,.4),0,.4))
    if k==1:return somma(1.1,(vetro(hz(90),1.,.8,r,.7,.15,.9),0,.5),(vetro(hz(93),.7,.5,r,.5,.1,1.2),.06,.26,.2))      # vetro
    if k==2:w=lambda f:modi([f,f*2.42,f*3.9],[1,.3,.1],[.085,.04,.02],.2,.0008);return somma(.4,(w(740),0,.6),(w(988),.082,.6),(feltro(r,200,.5),0,.4))        # legno
    if k==3:return somma(.8,(corda(r,hz(69),.6,.975),0,.6,-.1),(corda(r,hz(76),.6,.975),.07,.55,.1),(feltro(r,260,.4),0,.3))                                       # pizzico
    f=hz(86);t=tt(1.2);b=sum(a*np.sin(TAU*f*q*t+q)*np.exp(-t*e) for q,a,e in((1,.6,4.2),(2.0,.25,6.5),(3.01,.12,11),(4.17,.07,18),(.5,.18,5.)));return somma(1.3,(bordi(b,.0016,.4),0,.55),(feltro(r,300,.4),0,.3))   # campanella
def invia(r,v=1.,lato=0.):                        # messaggio che parte
    return somma(.62,(uno(soffio(r,.30,.62,(520,2500,1500),(lato*.4,lato),.12,.35,.8)),0,.30),(feltro(r,255,1.,.6),.150,.60,lato*.4),(vetro(hz(86),.30,.4,r,.4,.1,1.7),.185,.16,lato*.7)),.186
def ricevi(r,v=1.):return somma(.6,(feltro(r,238,1.,.5),0,.62),(feltro(r,318,1.,.6),.072,.55),(vetro(hz(81),.35,.4,r,.3,.2,1.5),.074,.17))
def spunta(r,v=1.):return somma(.95,(nastro(r,.11,(2400,5200),(-.1,.1)),-.075,.20*v),(feltro(r,300,.6,.7),0,.42*v),(vetro(hz(83),.35,.55,r,.45,.2,1.4),0,.34*v,-.08),(vetro(hz(88),.75,.65,r,.45,.2,1.05),.067,.46*v,.08),pre=.09)
def verde(r,v=1.,note=(74,78,81,86)):             # guadagno: quattro vetri quasi insieme, caldi, che si aprono
    return somma(2.,*[(vetro(hz(m),1.5-.1*i,.62,r,.35,.45,.72),i*.036,.40*(.8+.07*i),(-.3,.25,-.1,.15)[i%4]) for i,m in enumerate(note)],(polvere(r,.9,lambda u:240*(1-u)**1.7,(4000,9800)),.08,.07),(uno(soffio(r,.7,.2,(700,2600,900),(-.2,.2),.0,.4,1.1)),0,.12))
def conferma(r,v=1.):return somma(1.2,(clic(r),0,.75),(tonfo(r,(104,60),.4),.006,.42),(vetro(hz(83),.4,.6,r,.45,.3,1.2),.085,.36,-.1),(vetro(hz(88),1.,.7,r,.45,.3,.9),.165,.50,.1),(uno(soffio(r,.4,.3,(600,2200,900),(-.3,.3),0,.3)),.03,.07))
def premi(r,v=1.):return somma(.26,(clic(r),0,.9),(tonfo(r,(150,92),.14),0,.22))
def scheda(r,v=1.,lato=0.,nota=None):             # una scheda arriva e si posa
    p=[(uno(soffio(r,.34,.68,(420,1500,600),(lato*1.2,lato),.25,.25,.8)),0,.30),(feltro(r,r.uniform(176,205),1.,.4),.23,.62,lato*.8),(tic(r,1500*r.uniform(.94,1.06)),.232,.12,lato*.8)]
    if nota:p.append((vetro(hz(nota),.4,.4,r,.3,.2,1.4),.235,.13,lato))
    return somma(.75,*p),.232
def finestra(r,v=1.,lato=0.,chiude=False,grande=.5):   # finestra che si apre (o rientra)
    d=.42+.25*grande;f=(260,1350-250*grande,520) if not chiude else (900,1500,240);return somma(d+.35,(uno(soffio(r,d,.55 if not chiude else .42,f,(lato*.6,lato) if not chiude else (lato,0),.3+.4*grande,.35,1.)),0,.42),(tonfo(r,(118-30*grande,62-12*grande),.35),d*.55-.004,.34 if not chiude else .16),(feltro(r,170,.8,.35),d*.55,.40,lato*.6),(nastro(r,.34,(2600,5600),(lato-.4,lato+.4)),d*.5,.10)),d*.55
CURVE={"arriva":lambda y:-np.log(1-y*(1-np.exp(-6.5)))/6.5,"lin":lambda y:y,"sm":lambda y:np.interp(y,(lambda x:x*x*(3-2*x))(np.linspace(0,1,400)),np.linspace(0,1,400)),"sm5":lambda y:np.interp(y,(lambda x:x**3*(x*(6*x-15)+10))(np.linspace(0,1,400)),np.linspace(0,1,400))}
def contatore(r,d=1.,n=22,curva="arriva",su=True,v=1.,lato=(-.12,.12),chiudi=True):   # cifre che scorrono: uno scatto per ogni cifra, sulla stessa curva dell'animazione
    o=np.zeros((2,int((d+.3)*R)));tp=-1
    for i in range(1,n+1):
        y=i/n;a=float(CURVE[curva](min(y,.9985)))*d
        if a-tp<.018 and i<n:continue
        tp=a;q=y if su else 1-y;metti(o,tic(r,1250*2**(.85*q)*r.uniform(.985,1.015)),a,(.30+.45*y)*r.uniform(.85,1.1),lato[0]+(lato[1]-lato[0])*y)
    if chiudi:metti(o,feltro(r,232 if su else 196,1.,.6),d,.55)
    return o*v,0.
def digita(r,testo="",d=None,cps=18,modo="luce",v=1.,lato=0.,largo=.25):   # testo che si scrive: segue le parole vere (accento a inizio parola, spazio piu' basso)
    n=max(1,len(testo));d=d or n/cps;o=np.zeros((2,int((d+.3)*R)));tp=-1;pr=" "
    for i,c in enumerate(testo):
        a=d*(i+.5)/n+r.normal(0,.004)
        if a-tp>=.052 or (pr==" " and a-tp>.034):
            tp=a;g=(1. if pr==" " else .66)*r.uniform(.72,1.05);p=lato+largo*(i/n-.5)*2*.5
            x=tasto(r,1.,c==" ") if modo=="tasti" else somma(.10,(tic(r,(1500 if c!=" " else 980)*r.uniform(.9,1.12)),0,.62),(feltro(r,r.uniform(250,300)*(1 if c!=" " else .78),1.,.7)[:int(.1*R)],0,.34));metti(o,x,max(a,0),g,p)
        pr=c
    return o*v,0.
def sfoglia(r,n=9,d=.7,curva="arriva",v=1.,lato=0.):      # giorni o pagine che scorrono
    o=np.zeros((2,int((d+.25)*R)))
    for i in range(1,n+1):a=float(CURVE[curva](min(i/n,.998)))*d;x=flt(scoppio(r,.05,900,5200,.012,.004),"low",5200);metti(o,uno(x),a,.26*r.uniform(.8,1.1),lato+r.uniform(-.15,.15));metti(o,feltro(r,r.uniform(250,330),1.,.5),a,.26,lato)
    return o*v,0.
def carta(r,d=.34,v=1.,lato=(-.3,.2)):            # foglio che scivola
    n=int(round(d*R));g=np.zeros(n);k=r.integers(0,n,int(130*d/.34));g[k]=r.random(len(k))**3;g=gaussian_filter1d(g,9)+.35*gaussian_filter1d(r.random(n),400)/.5*.004;e=np.interp(np.arange(n)/n,[0,.12,.35,.55,.75,1],[0,1,.35,.8,.3,0])
    x=flt(rumore(n,r,-1.5)*(g/g.max()+.22)*e,"band",[850,7600]);u=np.arange(n)/n;p=lato[0]+(lato[1]-lato[0])*u;a=(p+1)*np.pi/4;return bordi(uno(np.stack([x*np.cos(a),x*np.sin(a)])),.004,.05)*v*.55
def timbro(r,v=1.):return somma(.6,(tonfo(r,(150,70),.32),0,.62),(feltro(r,150,1.,.8),0,.6),(carta(r,.16),.012,.30))
def scatta(r,v=1.,lato=0.):h=r.uniform(.94,1.06);return somma(.26,(modi([430*h,1120*h,2380*h,3900*h],[.8,.6,.3,.14],[.045,.024,.012,.006],.14,.0006),0,.62,lato),(feltro(r,190,1.,.4),.002,.42,lato))      # un pezzo che va al suo posto
def cursore(r,d=.9,lato=(-.7,.7),v=1.):           # prima/dopo: la luce passa sulla foto e la pulisce
    return somma(d+.7,(uno(soffio(r,d,.72,(500,2300,1500),lato,.12,.6,.7)),0,.36),(nastro(r,d,(1900,6800),lato),0,.26),(polvere(r,.8,lambda u:260*(1-u)**1.4,(4200,10500),largo=.5),d*.72,.10),(vetro(hz(90),.8,.5,r,.4,.1,1.),d*.74,.15,lato[1]*.4)),d*.72
def grafico(r,d=1.2,f=(293.66,587.33),forma=None,punti=5,v=1.,lato=(-.5,.5)):      # linea che si disegna: fiato intonato che segue la curva + punti che si accendono
    F=forma or (lambda u:f[0]*(f[1]/f[0])**(u+.10*np.sin(u*9)*(1-u)));o=somma(d+.4,(aria_intonata(r,d,F,lambda u:np.sin(np.pi*np.clip(u,0,1))**.5*(.5+.5*u),.016,(1,.4,.2),2048,lambda u:lato[0]+(lato[1]-lato[0])*u),0,.34),(nastro(r,d,(2200,5200),lato),0,.16))
    for i in range(punti):u=(i+1)/punti;metti(o,tic(r,1700*2**(.4*u)),u*d,.34,lato[0]+(lato[1]-lato[0])*u)
    return o*v,0.
def scansione(r,d=1.4,passate=1,v=1.,lato=(-.8,.8),alto=True):     # lama di luce che legge una superficie
    n=int(round(d*R));x=rumore(n,r,-2.);P=lambda tc:np.clip(tc/d,0,1)*passate;tri=lambda q:np.where(np.floor(q)%2<1,q%1,1-q%1)
    def G(tc,fr):
        q=tri(np.minimum(P(tc),passate-1e-6));c=np.log2(620)+2.0*q;D=np.log2(np.maximum(fr,15))[None]-c[:,None];b=np.sin(np.pi*np.clip(tc/d,0,1))**.45;pett=.62+.38*np.cos(TAU*fr[None]*(.0016+.0042*q[:,None]))
        return ((np.exp(-(D/.20)**2)+.30*np.exp(-((D-1.)/.22)**2)+.16*np.exp(-(D/.9)**2))*pett*b[:,None])*orecchie(lato[0]+(lato[1]-lato[0])*q,fr)
    y=uno(scolpisci(x,G));t=tt(d);y*=1-.34*(.5+.5*np.sin(TAU*31*t));h=(np.sin(TAU*110*t)+.4*np.sin(TAU*220*t)+.22*np.sin(TAU*330*t))*np.sin(np.pi*t/d)**.7;o=np.zeros((2,int((d+.2)*R)));metti(o,y,0,.62);metti(o,h,0,.10)
    for i in range(int(d*17)):metti(o,tic(r,2300*r.uniform(.95,1.05)),(i+.5)/17,.10*r.uniform(.6,1.),lato[0]+(lato[1]-lato[0])*float(tri(np.array((i+.5)/17/d*passate))))
    return bordi(o,.02,.05)*v,0.
def aggancia(r,v=1.,lato=0.):                     # trovato: i quattro angoli si stringono sul pezzo
    return somma(.5,(modi([880,2210,3600],[.7,.4,.16],[.05,.02,.01],.12,.0006),0,.42,lato),(modi([1174,2950,4400],[.8,.4,.14],[.07,.026,.01],.16,.0006),.075,.52,lato),(feltro(r,205,1.,.4),.075,.42,lato),(uno(soffio(r,.16,.6,(900,2600,1400),(0,lato),0,.2)),-.02,.10),pre=.03)
def costruisci(r,n=6,d=.8,v=1.,lato=.6,sale_=True):       # blocchi di pagina che si montano uno sull'altro
    o=np.zeros((2,int((d+.67)*R)))
    for i in range(n):a=.17+d*(i/max(n-1,1))**.85;p=lato*(-1)**i*(1-.5*i/n);metti(o,feltro(r,(165 if sale_ else 230)*2**((.6 if sale_ else -.5)*i/n)*r.uniform(.98,1.02),1.,.55),a,.55,p);metti(o,uno(soffio(r,.24,.7,(420,1500+130*i,700),(p*1.3,p),.1,.25)),a-.168,.20);metti(o,tic(r,1350*2**(.5*i/n)),a,.14,p)
    return o*v,.17
def scorri(r,d=1.,v=1.,n=20,lato=0.):return contatore(r,d,n,"arriva",False,.6*v,(lato,lato),False)
def rullo(r,d=1.,v=1.):n=int(round(d*R));T=Turbolenza(d,r);return bordi(uno(scolpisci(rumore(n,r,-3.,2),lambda tc,fr:np.maximum(np.exp(-((np.log2(np.maximum(fr,20)/700))/.9)**2)*(1+.5*T(tc,fr)),0)*np.sin(np.pi*np.clip(tc/d,0,1))[:,None])),.05,.05)*.3*v
def elabora(r,d=1.5,v=1.):                        # Jarvis che pensa: fruscio di dati, fittissimo e quasi trasparente
    return bordi(polvere(r,d,lambda u:120+120*np.sin(np.pi*u),(1500,5200),(.006,.022),.9,lambda u:.4+.6*np.sin(np.pi*u)),.08,.15)*.35*v
def pubblica(r,n=5,v=1.,passo=.10):               # un contenuto parte verso n canali
    o=somma(1.7,(uno(soffio(r,.7,.42,(300,2400,900),(0,.0),.5,.5,1.,diff=.9)),0,.46),(tonfo(r,(120,60),.4),.29,.40))
    for i in range(n):p=-.85+1.7*i/max(n-1,1);metti(o,vetro(hz((74,78,81,86,88)[i%5]),.7,.55,r,.4,.25,1.1),.36+i*passo,.36,p);metti(o,uno(soffio(r,.3,.5,(700,2300,1000),(p*.3,p),0,.3)),.36+i*passo-.17,.16)
    return o*v,.29

# ════════════════════════════ PASSAGGI ════════════════════════════
def attraversa(r,v=1.,entra_=True,d=1.15,pic=.78):       # la telecamera buca lo schermo: aria che monta, membrana elettrica, il mondo dietro
    k=d*pic;o=np.zeros((2,int((k+1.6)*R)));metti(o,uno(soffio(r,d,pic,(150,2300,260),(0,0),.9,.7,1.05,diff=1.,sale=3.,cala=1.2)),0,.70);n=int(.16*R);t=np.arange(n)/R
    z=sum(a*np.sin(TAU*np.cumsum(f1+(f0-f1)*np.exp(-t*24))/R+q) for f0,f1,a,q in((2900,190,.5,0),(1980,140,.6,1),(3900,330,.25,2)))*np.exp(-t*17);el=np.zeros(n);i=r.integers(0,int(n*.6),46);el[i]=r.normal(0,1,46);el=flt(el,"band",[2600,9000])
    metti(o,bordi(z,.004,.05),k-.022,.20);metti(o,bordi(np.stack([el,np.roll(el,37)]),.001,.05)/(np.abs(el).max()+1e-9),k-.05,.13);metti(o,tonfo(r,(112,43),.8),k-.004,.72)
    metti(o,polvere(r,.9,lambda u:210*(1-u)**1.5,(3000,9200)),k,.10);metti(o,aria_intonata(r,1.1,lambda u:hz(62)*(1+0*u),lambda u:np.minimum(u/.05,1)*(1-u)**2.2,.03,(1,.5,.3,.2)),k-.03,.13);return bordi(o,.02,.2)*v,k
def riflesso(r,v=1.,d=1.1,pic=.72):               # dentro la vernice: metallo liquido, scuro e lucido
    k=d*pic;n=int(1.5*R);t=np.arange(n)/R;y=np.zeros((2,n))
    for i,q in enumerate((1,1.51,2.27,3.08,4.17,5.6)):
        for c in(0,1):f=176*q*(1+.05*np.exp(-t*5)*np.sin(TAU*(3.1+i*.7)*t+c*.8+i))*(1+.35*np.exp(-t*9));y[c]+=np.sin(TAU*np.cumsum(f)/R+c*.6*i)*np.exp(-t*(2.6+i*.9))/(1+i*.7)
    o=np.zeros((2,int((k+1.7)*R)));metti(o,uno(soffio(r,d,pic,(130,1700,240),(.6,-.5),1.,.5,1.,diff=.7,sale=2.6)),0,.62);metti(o,uno(y)*np.minimum(t/.03,1),k-.05,.26);metti(o,tonfo(r,(88,40),.9),k,.58);metti(o,nastro(r,.5,(5200,2100),(.7,-.7)),k-.25,.18);return bordi(o,.02,.3)*v,k
def lente(r,v=1.,d=.95,pic=.76):                  # dentro l'obiettivo: lamelle del diaframma, vetro, aria
    k=d*pic;o=np.zeros((2,int((k+1.2)*R)));metti(o,uno(soffio(r,d,pic,(220,2700,420),(0,0),.7,.6,.9,diff=.9,sale=2.8)),0,.60)
    for i in range(7):metti(o,modi([1650*(1+.05*i),3700*(1+.03*i),6100],[.6,.4,.2],[.02,.012,.006],.05,.0004),k-.17+i*.021,.12+.02*i,.6*np.sin(i*TAU/7))
    metti(o,vetro(hz(69),.9,.6,r,.6,.4,1.),k,.24);metti(o,tonfo(r,(110,50),.6),k,.52);return bordi(o,.02,.2)*v,k
def frusta(r,v=1.,verso=1):return bordi(uno(soffio(r,.46,.5,(420,3000,600),(-.9*verso,.9*verso),.55,.7,.85,.3,.3,2.6,1.9)),.004,.03)*v,.23
def passa(r,v=1.,da=-.9,a=.9,d=.5,vicino=.6):return bordi(uno(soffio(r,d,.5,(260+120*vicino,1000+900*vicino,320),(da,a),.35*vicino+.1,.35*vicino,.8,.4,.25,2.,1.7)),.006,.03)*v,d*.5

# ════════════════════════════ COSE VERE ════════════════════════════
def tavolo(x,f=((196,.10,1.),(415,.06,.7),(860,.03,.5),(1540,.018,.25))):     # il piano della scrivania risponde
    return sum(a*lfilter([1.-np.exp(-6.91/(T*R))],[1,-2*np.exp(-6.91/(T*R))*np.cos(TAU*q/R),np.exp(-2*6.91/(T*R))],x) for q,T,a in f)
def vibra(r,d=.42,v=1.):                          # il telefono vibra sul legno: motorino con avvio e arresto, cassa del piano, piccoli contraccolpi
    n=int((d+.14)*R);t=np.arange(n)/R;f=np.interp(t,[0,.05,d,d+.14],[96,163,166,88])*(1+.004*gaussian_filter1d(r.standard_normal(n),900)*30);e=np.interp(t,[0,.03,.07,d,d+.06,d+.14],[0,.6,1,1,.35,0]);ph=TAU*np.cumsum(f)/R
    m=np.sin(ph)+.42*np.sin(2*ph+.6)+.24*np.sin(3*ph+1.1)+.12*np.sin(5*ph);u=np.diff(np.floor(ph/TAU),prepend=0)>0;im=np.zeros(n);im[u]=(.5+.5*r.random(u.sum()))*(r.random(u.sum())>.12);im=oaconvolve(im,np.hanning(40))[:n];b=tavolo(im*e**1.5);z=flt(im*rumore(n,r,0.),"band",[1100,4200]);return bordi(uno(m*e)*.42+uno(b)*.62+uno(z*e)*.10,.004,.03)*v
def altoparlante(x):return flt(flt(np.tanh(1.6*x)/1.2,"high",420,2),"low",8200,2)+.22*flt(x,"band",[820,1250],1)      # la cassa piccola del telefono
def squillo(r,v=1.,giro=1.72):                    # suoneria originale: la firma di Jarvis in legno e vetro, con la risposta
    o=np.zeros((2,int((giro+.5)*R)));S=((0,74,.8),(.105,81,.8),(.21,88,.9),(.42,83,1.),(.735,74,.7),(.84,81,.8),(.945,88,.9),(1.155,90,1.))
    for a,m,g in S:
        f=hz(m);t=tt(.7);y=(np.sin(TAU*f*t)*np.exp(-t*8.5)+.30*np.sin(TAU*3.93*f*t)*np.exp(-t*34)+.10*np.sin(TAU*9.2*f*t)*np.exp(-t*80)+.35*np.sin(TAU*f*.5*t)*np.exp(-t*12))*np.minimum(t/.0014,1);metti(o,bordi(y,.0005,.2),a,.46*g,0);metti(o,vetro(f,.7,.5,r,.4,.1,1.3),a,.30*g)
    m=altoparlante(o.mean(0));s=altoparlante((o[0]-o[1])*.5);return bordi(uno(np.stack([m+.5*s,m-.5*s])),.001,.1)*.6*v
def accetta(r,v=1.):                              # risponde: tocco, linea che si apre
    return somma(1.3,(premi(r),0,.8),(vetro(hz(81),.35,.5,r,.4,.25,1.4),.06,.34,-.1),(vetro(hz(88),.9,.6,r,.4,.25,1.),.15,.46,.1),(uno(soffio(r,.9,.25,(500,1900,700),(0,0),.15,.4,1.2,diff=1.)),.05,.10))
def monitor_acceso(r,v=1.):                       # lo schermo si accende: rele' morbido, luce che fiorisce
    return somma(1.2,(modi([140,390,1250,2700],[1,.5,.22,.08],[.06,.03,.012,.006],.14,.001),0,.55),(uno(soffio(r,.8,.28,(240,1300,500),(-.25,.25),.55,.35,1.2,diff=.9)),-.02,.30),(aria_intonata(r,.9,lambda u:220*2**(sal(u*3)*1.),lambda u:np.minimum(u/.12,1)*(1-u)**1.6,.02,(1,.5,.25)),.02,.18),(polvere(r,.4,lambda u:140*(1-u),(3500,8500)),.05,.05),pre=.03)
def faretto(r,v=1.,f=1.):                         # un grande faro da salone che si accende: scatto pesante, ronzio che si assesta
    t=tt(1.);h=sum(a*np.sin(TAU*100*q*t) for q,a in((1,.6),(2,.4),(3,.3),(5,.14),(7,.08)))*np.minimum(t/.01,1)*np.exp(-t*5.5);return somma(1.1,(modi([82*f,171*f,395*f,1040*f,2550*f],[1,.8,.5,.26,.10],[.16,.11,.06,.025,.01],.3,.0012),0,.62),(tonfo(r,(130*f,58*f),.45),0,.50),(flt(h,"band",[90,1800]),.012,.10),(uno(soffio(r,.6,.12,(900,2200,600),(0,0),.1,.3,1.2,diff=1.)),-.04,.10),pre=.05)
def scatto(r,v=1.):                               # fotografia: otturatore a due tempi, piccolo, preciso
    a=modi([620,1700,3400,5600],[.7,.7,.4,.18],[.020,.012,.007,.004],.06,.0003);b=modi([410,1290,2900,4700],[.9,.7,.4,.2],[.034,.018,.009,.005],.08,.0004);z=flt(rumore(int(.05*R),r,0.),"band",[1700,6200])*np.sin(np.pi*np.linspace(0,1,int(.05*R)))**2*(.6+.4*np.sin(TAU*310*tt(.05)))
    return somma(.42,(a,0,.62),(uno(z),.014,.12),(b,.062,.78),(scoppio(r,.03,1500,8000,.004,.0004),.062,.05),(tonfo(r,(180,95),.14),.062,.26))
def fuoco(r,v=1.):return somma(.3,(tic(r,2050),0,.5),(tic(r,2050),.085,.62),(flt(rumore(int(.08*R),r,0.)*(.5+.5*np.sin(TAU*190*tt(.08))),"band",[900,3600])*np.hanning(int(.08*R)),.01,.03))    # messa a fuoco
def lampo(r,v=1.):return somma(.6,(uno(soffio(r,.42,.10,(2600,4200,900),(0,0),.1,.8,1.3,diff=1.)),-.042,.34),(tonfo(r,(150,80),.2),0,.35),pre=.05)
def pistola(r,d=.62,v=1.):                        # avvitatore ad aria, lontano
    n=int((d+.5)*R);o=np.zeros(n);t=0.;k=0
    while t<d:s=modi([310,870*r.uniform(.98,1.02),1480,2350*r.uniform(.98,1.02),3300],[.7,.9,.7,.5,.25],[.05,.06,.035,.025,.012],.12,.0005);i=int(t*R);o[i:i+len(s)]+=s*r.uniform(.75,1.)*min(1,.4+k*.15);t+=1/(19+7*min(t/d*1.6,1)+r.normal(0,.5));k+=1
    e=np.interp(np.arange(n)/R,[0,.03,d,d+.10,d+.5],[0,1,.9,.0,0]);h=flt(rumore(n,r,-1.),"band",[500,4200])*e*.05;return bordi(uno(flt(o+h,"low",3000,1)),.004,.08)*.6*v
def cricchetto(r,n=9,v=1.,passo=.052):            # chiave a cricchetto
    o=np.zeros(int((n*passo+.2)*R))
    for i in range(n):s=modi([1350*r.uniform(.97,1.03),2700,4300],[.7,.6,.3],[.018,.012,.006],.05,.0003);k=int((i*passo*(1+.12*np.sin(i))+.0)*R);o[k:k+len(s)]+=s*r.uniform(.7,1.)
    return bordi(o,.001,.05)*.5*v
def attrezzo(r,v=1.,f=1870):                      # una chiave posata sul banco d'acciaio
    return somma(1.2,(modi([f,f*2.71,f*5.2,f*.53],[.6,.36,.14,.3],[.42,.20,.07,.16],.9,.0006),0,.45),(modi([f*1.03,f*2.66,f*.55],[.5,.3,.3],[.36,.16,.12],.7,.0008),.071,.26),(feltro(r,160,1.,.6),0,.50),(feltro(r,175,1.,.5),.071,.25))
def sfiato(r,d=.7,v=1.):                          # aria compressa che si scarica
    n=int(round(d*R));T=Turbolenza(d,r);return bordi(uno(scolpisci(rumore(n,r,0.,2),lambda tc,fr:np.maximum(np.exp(-((np.log2(np.maximum(fr,20)/(3300-1500*np.clip(tc/d,0,1))[:,None]))/.85)**2)*(1+.35*T(tc,fr)),0)*(np.minimum(np.maximum(tc,0)/.012,1)*np.exp(-np.maximum(tc,0)*5.2/d*.7))[:,None])),.004,.15)*.5*v
def sollevatore(r,d=1.8,v=1.):                    # ponte che si muove: pompa idraulica, fischio d'olio, fermo
    n=int((d+.5)*R);t=np.arange(n)/R;e=np.interp(t,[0,.12,d-.12,d+.02,d+.5],[0,1,1,0,0]);f=np.interp(t,[0,.25,d-.2,d],[70,99,97,62]);ph=TAU*np.cumsum(f)/R;m=sum(a*np.sin(q*ph+q) for q,a in((1,1),(2,.55),(3,.4),(4,.18),(6,.12)))*(1+.14*np.sin(TAU*7.3*t));w=np.sin(TAU*np.cumsum(np.interp(t,[0,.3,d],[320,402,386]))/R)*.10;z=flt(rumore(n,r,-3.),"band",[250,2200])*.18
    o=np.stack([uno((m+w+z)*e)]*2)*.5;metti(o,modi([120,290,760,1650],[1,.7,.4,.2],[.16,.10,.05,.02],.4,.0012),d,.5);return bordi(o,.02,.1)*v
def neon(r,d=.9,v=1.):                            # lampada industriale che prende: due tentativi e poi resta
    n=int(round(d*R));t=np.arange(n)/R;b=sum(a*np.sin(TAU*100*q*t+q*q) for q,a in((1,.5),(2,.6),(3,.5),(4,.4),(6,.3),(8,.25),(11,.18),(15,.12),(20,.07)));e=np.interp(t,[0,.004,.05,.07,.16,.165,.20,.23,.34,.345,.5,d],[0,1,.7,0,0,1,.6,0,0,1,.55,0]);o=np.stack([b*e*.16]*2)
    for a,g in((0,.7),(.162,.6),(.342,1.)):metti(o,modi([640,1830,3900],[.6,.5,.25],[.03,.018,.008],.08,.0004),a,.30*g)
    metti(o,tonfo(r,(140,70),.3),.342,.40);return bordi(o,.001,.2)*v,.342
def lucchetto(r,v=1.,passo=.088):return somma(.8+passo,(modi([180,520,1450,2900],[1,.7,.4,.15],[.05,.03,.014,.007],.12,.0008),0,.6,-.2),(modi([200,560,1520,3000],[1,.7,.4,.15],[.05,.03,.014,.007],.12,.0008),passo,.6,.2),(tonfo(r,(120,70),.25),.0,.3))     # serrature dell'auto
def fari(r,v=1.,d=.9):                            # i fari si accendono: scatto minuscolo, luce che si allarga, un filo di corrente
    t=tt(d);c=sum(a*np.sin(TAU*f*t+a*9) for f,a in((110,.6),(220,.4),(330,.22),(550,.1)))*np.minimum(t/.10,1)**2*np.exp(-np.maximum(t-.10,0)*4.2)
    c=bordi(c,.001,.35);return somma(d+.2,(modi([310,940,2500],[.7,.6,.25],[.035,.018,.008],.09,.0006),0,.42),(uno(soffio(r,.62,.32,(300,1700,620),(-.45,.45),.45,.45,1.1,diff=1.)),-.16,.34),(c,0,.16),(aria_intonata(r,.8,lambda u:hz(76)*(1+0*u),lambda u:np.minimum(u/.12,1)*(1-u)**2,.02,(1,.4,.15),2048),0,.10),pre=.18)
def spegni(r,d=1.,n=12,v=1.):                     # le luci muoiono una dopo l'altra: scatti sordi, sfarfallio, la corrente che scende
    o=np.zeros((2,int((d+.9)*R)));t=tt(d+.7);f=np.interp(t,[0,d*.55,d+.7],[100,88,30]);ph=TAU*np.cumsum(f)/R;h=sum(a*np.sin(q*ph+q) for q,a in((1,.7),(2,.6),(3,.4),(5,.2),(8,.1)))*np.interp(t,[0,.08,d*.6,d+.7],[0,.55,.8,0]);metti(o,flt(h,"low",900),0,.20)
    for i in range(n):
        a=d*(i/n)**.85+r.uniform(0,.02);p=(-1)**i*r.uniform(.35,.95);q=r.uniform(.9,1.12)
        for b,g in((0,.5),(.058,.35),(.13,1.)):metti(o,modi([118*q,265*q,820*q,1900*q],[.9,.7,.28,.08],[.07,.045,.016,.006],.13,.001),a+b,.40*g*(1-.45*i/n),p)
    return bordi(o,.02,.25)*v
def doghe(r,d=.86,n=24,v=1.):                     # la parete a doghe si apre dal centro verso i lati: tanti legni sottili che girano
    o=np.zeros((2,int((d+.6)*R)))
    for i in range(n):
        a=d*(i/n)**.9;w=.15+.85*i/n
        for l in(-1,1):h=r.uniform(.9,1.12);metti(o,modi([265*h,610*h,1430*h,2700*h],[.7,.6,.3,.1],[.05,.028,.012,.006],.1,.0011),a+r.uniform(0,.018),.30*r.uniform(.6,1.),l*w)
    x=soffio(r,d+.3,.55,(240,900,420),(0,0),.6,.2,1.1,.5,1.);return bordi(o+np.pad(uno(x)*.34,((0,0),(0,max(0,o.shape[1]-x.shape[1]))))[:,:o.shape[1]],.01,.2)*v
def cifra(r,v=1.):return somma(.4,(modi([340,910,2150,3700],[.7,.7,.35,.12],[.03,.018,.009,.005],.08,.0006),0,.30),(uno(flt(scoppio(r,.09,700,3600,.03,.02),"low",3600)),.02,.10),(modi([245,720,1820,3300],[1.,.8,.4,.15],[.05,.026,.011,.006],.12,.0006),.115,.62),(tonfo(r,(150,88),.16),.115,.28))      # le cifre dell'orologio che girano
def collega(r,nota=81,v=1.):h=2**((nota-81)/24);return somma(.95,(modi([390*h,1010*h,2150*h,3500*h],[.8,.6,.28,.1],[.04,.022,.011,.006],.12,.0007),0,.50),(tonfo(r,(132,80),.18),0,.26),(vetro(hz(nota),.75,.5,r,.4,.25,1.15),.012,.30),(nastro(r,.16,(2600,6200),(0,0)),-.11,.10),pre=.12)      # uno strumento si aggancia a Jarvis
def avverte(r,v=1.):return somma(1.4,(feltro(r,150,1.,.3),0,.6),(vetro(hz(71),.55,.5,r,.25,.45,1.1),0,.46,-.1),(feltro(r,134,1.,.3),.19,.6),(vetro(hz(67),1.1,.5,r,.25,.5,.9),.19,.52,.1),(tonfo(r,(86,50),.5),.19,.40))      # attenzione, sommesso: qualcosa e' fermo
def ascolta(r,v=1.):                              # Jarvis tende l'orecchio
    return somma(.95,(aria_intonata(r,.5,lambda u:hz(69)*2**(sal(u*1.6)*7/12),lambda u:np.sin(np.pi*u)**.8,.02,(1,.5,.2),2048),0,.34),(vetro(hz(76),.7,.5,r,.35,.3,1.2),.17,.34),(tonfo(r,(96,64),.28),0,.24))
def metallo_caldo(r,v=1.):f=r.uniform(2300,3900);return modi([f,f*1.62,f*2.41],[.6,.3,.15],[.05,.03,.015],.12,.0004)*.5*v      # il motore che si raffredda: tic
def orologio(r,v=1.,pari=True):h=1. if pari else .86;return modi([410*h,1240*h,2650*h,4100*h],[.35,.6,.34,.14],[.035,.022,.012,.006],.1,.0004)*.5*v
def radar(r,v=1.):f=hz(86);t=tt(1.2);return somma(1.3,(bordi(np.sin(TAU*f*t)*np.exp(-t*5.5)*np.minimum(t/.004,1)*.5+.2*np.sin(TAU*f*.5*t)*np.exp(-t*7),.001,.4),0,.5),(uno(soffio(r,.9,.18,(500,1500,420),(0,0),.2,.2,.9,diff=1.)),0,.16))
def puntina(r,v=1.):return somma(.6,(uno(soffio(r,.24,.8,(1500,900,400),(0,0),.1,.2)),0,.20),(tonfo(r,(170,84),.25),.19,.52),(feltro(r,240,1.,.6),.19,.55),(feltro(r,290,.5,.5),.285,.22)),.19
def tesse(r,d=1.,v=1.):return aria_intonata(r,d,lambda u:hz(62)*2**(u*1.),lambda u:np.sin(np.pi*u)**1.2,.02,(1,.5,.25,.12))*.35*v      # una cosa che diventa un'altra

# ════════════════════════════ AMBIENTI ════════════════════════════
def letto(n,r,forma,largo=.7,lento=.10):          # tono di stanza: spettro disegnato punto per punto, bassi al centro e acuti aperti, respiro lentissimo
    f=np.fft.rfftfreq(n,1/R);f[0]=f[1];a,b=zip(*forma);g=10**(np.interp(np.log2(f),np.log2(a),b)/20);w=largo*f/(f+260);c=np.fft.rfft(r.standard_normal(n))*g;s=np.fft.rfft(r.standard_normal(n))*g*w;c*=np.sqrt(1-w*w)
    o=np.stack([np.fft.irfft(c+s,n),np.fft.irfft(c-s,n)]);k=int(n/R*4)+8;m=1+lento*gaussian_filter1d(r.standard_normal(k),6)*4;return o*np.interp(np.arange(n)/R*4,np.arange(k),m)
def righe(n,f,arm,r,larg=0.):                     # ronzio elettrico: armoniche ferme, appena diverse fra destra e sinistra
    t=np.arange(n)/R;return np.stack([sum(a*np.sin(TAU*f*q*t+q*1.7+c*larg*q) for q,a in arm) for c in(0,1)])
def pari(x,l):y=sosfilt(KS,x);return x*db(l-(-.691+10*np.log10((y**2).sum(0).mean()+1e-14)))      # porta a un volume medio
def amb_ufficio(n,r):
    a=pari(letto(n,r,((30,-6),(50,0),(90,-2),(160,-8),(300,-15),(600,-22),(1200,-29),(2500,-37),(5000,-47),(10000,-60),(20000,-80)),.6),-45)
    v=pari(letto(n,r,((60,-50),(150,-26),(184,-4),(192,0),(200,-4),(240,-24),(370,-16),(384,-9),(398,-16),(500,-23),(760,-19),(1500,-26),(3000,-40),(8000,-62),(20000,-90)),.35,.05),-51)      # ventola del computer
    c=pari(letto(n,r,((30,-3),(60,0),(120,-3),(240,-10),(480,-24),(1000,-45),(20000,-90)),.8,.35),-52)                                                                                      # citta' lontana dietro i vetri
    return a+v+c+pari(righe(n,100,((1,1),(2,.5),(3,.3),(5,.12),(7,.06)),r,.2),-61)
def amb_salone(n,r):return pari(letto(n,r,((30,-4),(50,0),(100,-3),(200,-8),(400,-12),(800,-17),(1600,-22),(3200,-28),(6400,-38),(12000,-52),(20000,-75)),.9,.14),-43)+pari(righe(n,100,((1,1),(2,.7),(3,.4),(4,.25),(6,.12)),r,.4),-60)
def amb_officina(n,r):
    a=pari(letto(n,r,((30,0),(50,2),(100,0),(200,-5),(400,-9),(800,-13),(1600,-17),(3200,-23),(6400,-33),(12000,-47),(20000,-70)),.9,.16),-41);t=np.arange(n)/R
    c=pari(righe(n,48.6,((1,1),(2,.8),(3,.5),(4,.35),(6,.2),(9,.1)),r,.5)*(1+.22*np.sin(TAU*.71*t)+.10*np.sin(TAU*6.1*t)),-49);return a+c+pari(righe(n,100,((2,.6),(3,.5),(4,.5),(6,.3),(9,.2),(12,.14),(17,.08)),r,.9),-58)
def amb_spazio(n,r):                              # il vuoto di Jarvis: vento lontanissimo in una bottiglia di vetro, aria finissima che gira, qualche scintilla
    f=np.fft.rfftfreq(n,1/R);f[0]=f[1];l=np.log2(f);g=sum(a*np.exp(-((l-np.log2(q))/w)**2) for q,a,w in((73.4,1.,.050),(110.,.62,.045),(146.8,.42,.045),(220.,.30,.040),(329.6,.13,.035),(440.,.08,.035)))+.05*np.exp(-((l-np.log2(120))/1.3)**2)
    c=np.fft.rfft(r.standard_normal(n))*g;o=np.stack([np.fft.irfft(c+.75*np.fft.rfft(r.standard_normal(n))*g,n) for _ in(0,1)]);t=np.arange(n)/R
    a=letto(n,r,((100,-60),(500,-24),(1200,-8),(2400,0),(4200,-3),(8000,-16),(14000,-40),(20000,-70)),1.,.3);q=.5+.32*np.sin(TAU*.07*t);a=np.stack([a[0]*np.sqrt(q),a[1]*np.sqrt(1-q)]);p=polvere(r,n/R-.2,lambda u:3.2,(3200,9000),(.02,.09));p=np.pad(p,((0,0),(0,max(0,n-p.shape[1]))))[:,:n]
    return pari(o,-49.5)+pari(a,-50)+pari(p,-54)
LETTI=dict(ufficio=amb_ufficio,salone=amb_salone,officina=amb_officina,spazio=amb_spazio)

# ════════════════════════════ TELECAMERA ════════════════════════════
def leggi_telecamera():
    """audio/telecamera.json (scritto da telecamera.mjs) -> istanti a 60 al secondo, ambiente, velocita' apparente, scorrimento laterale, avanzamento"""
    p=QUI+"/telecamera.json";n=int(DUR*60)+1;t=np.arange(n)/60.
    if not os.path.exists(p):return dict(t=t,amb=np.array(["spazio"]*n),s=np.zeros(n),lat=np.zeros(n),av=np.zeros(n),scatti=[])
    J=json.load(open(p));A=np.array([{"ecosistema":"ufficio"}.get(a,a) for a in J["amb"]]);P=np.array(J["pos"],float);D=np.array(J["dir"],float);G=np.array(J["dist"],float);FO=np.array(J["fov"],float);RO=np.array(J.get("roll",[0]*len(A)),float);n=len(A);t=np.arange(n)/60.
    salto=np.zeros(n,bool);salto[1:]=(A[1:]!=A[:-1]);d=np.gradient(P,1/60.,axis=0)
    dx=np.stack([-D[:,2],np.zeros(n),D[:,0]],1);dx/=np.linalg.norm(dx,axis=1,keepdims=True)+1e-9;su=np.cross(dx,D)
    av=(d*D).sum(1)/G;vl=(d*dx).sum(1)/G;vs=(d*su).sum(1)/G;w=np.gradient(D,1/60.,axis=0);yaw=(w*dx).sum(1);pit=(w*su).sum(1);zo=-np.gradient(np.radians(FO),1/60.)*1.4;ro=np.gradient(np.radians(RO),1/60.)
    for k in np.flatnonzero(salto):                     # cambio di ambiente: le coordinate saltano, il movimento no
        for v in(av,vl,vs,yaw,pit,zo,ro):a,b=max(k-3,0),min(k+3,n-1);v[a:b+1]=np.linspace(v[a],v[b],b-a+1)
    mo=lambda v:gaussian_filter1d(np.clip(v,-9,9),2.2);av,vl,vs,yaw,pit,zo,ro=map(mo,(av,vl,vs,yaw,pit,zo,ro));s=np.sqrt((av*.75+zo)**2+(vl*.6+yaw)**2+(vs*.6+pit)**2+(ro*.5)**2);return dict(t=t,amb=A,s=s,lat=vl*.6+yaw,av=av*.75+zo,scatti=[])
def ambiente_a(cam,t):return str(cam["amb"][int(np.clip(round(t*60),0,len(cam["amb"])-1))])
def aria_telecamera(cam,bus,eventi,r):
    """1) un velo d'aria continuo che segue la velocita' apparente; 2) un soffio vero a ogni accelerazione, che attraversa lo stereo nel verso in cui scorre l'immagine"""
    t,s,lat=cam["t"],cam["s"],cam["lat"]
    if s.max()<=0:return []
    x=np.arange(N)/R;S0=1.0;T=Turbolenza(DUR,r,.02);si=lambda q:np.interp(q,t,s);la=lambda q:np.interp(q,t,gaussian_filter1d(lat,6))
    def G(tc,fr):
        k=np.minimum(si(tc)/S0,1.6);c=np.log2(210)+2.1*np.minimum(k,1.2);D=np.log2(np.maximum(fr,15))[None]-c[:,None];return np.maximum((np.exp(-(D/1.15)**2)+.35*np.exp(-((D+1.6)/1.)**2))*(1+.34*T(tc,fr)),0)*(k**1.5)[:,None]*orecchie(np.tanh(la(tc)*.8)*-.55,fr)
    y=scolpisci(rumore(N,r,-3.),G)+.75*scolpisci(rumore(N,r,-3.,2),lambda tc,fr:np.exp(-((np.log2(np.maximum(fr,15))[None]-(np.log2(260)+2.*np.minimum(si(tc)/S0,1.2))[:,None])/1.2)**2)*(np.minimum(si(tc)/S0,1.6)**1.5)[:,None])
    bus[:,:N]+=y*db(-27)/10**(.0)*.42
    fatti=[e["t"] for e in eventi if e["tipo"] in("attraversa","riflesso","lente","frusta","soffio","risucchio","crescendo","colpo")];sc=[]
    m=maximum_filter1d(s,41);base=gaussian_filter1d(s,40)
    for i in np.flatnonzero((s==m)&(s>.42)&(s>base*1.22)):
        a=i
        while a>0 and s[a]>s[i]*.42 and i-a<70:a-=1
        b=i
        while b<len(s)-1 and s[b]>s[i]*.42 and b-i<90:b+=1
        T0=t[i];d=float(np.clip((b-a)/60*1.35,.42,1.9));pic=float(np.clip((i-a)/max(b-a,1),.28,.72));v=min(s[i]/1.5,1.5);l=float(np.clip(np.mean(lat[a:b+1])/max(s[i],.2)*1.3,-1,1));g=-26+9*min(np.log2(max(v,.25))+.9,1.6)/1.6
        if any(abs(T0-q)<.30 for q in fatti):g-=7
        z=soffio(r,d,pic,(150+90*v,700+1100*v,260),(l*.85,-l*.85),.45+.4*min(abs(cam["av"][i])/max(s[i],.1),1),.25+.3*v,.95,.38,.45);sc.append((round(float(T0),2),round(float(s[i]),2),round(l,2),round(d,2)));metti(bus,z*db(g-forza(z)),T0-pic*d)
    return sc

# ════════════════════════════ TABELLA: dove va, quanto si sente (LUFS su 100 ms), quanto riverbero (dB) ════════════════════════════
TAB=dict(
 colpo=("colpi",-9,-13),tonfo=("colpi",-18,-16),battito=("jarvis",-21,-15),
 attraversa=("telecamera",-13,-14),riflesso=("telecamera",-14,-11),lente=("telecamera",-15,-13),frusta=("telecamera",-19,-15),soffio=("telecamera",-22,-15),passa=("telecamera",-25,-15),crescendo=("telecamera",-17,-12),risucchio=("telecamera",-18,-14),
 rovescia_colpo=("colpi",-17,-20),vetro=("interfaccia",-26,-11),
 firma=("jarvis",-13,-9),fatto=("jarvis",-23,-12),nascita=("jarvis",-17,-10),onda_luce=("jarvis",-26,-10),fioritura=("jarvis",-17,-9),flussi=("jarvis",-25,-10),elabora=("jarvis",-35,-16),tesse=("jarvis",-29,-10),coro=("jarvis",-27,-8),
 notifica=("interfaccia",-18,-13),canale=("interfaccia",-22,-13),invia=("interfaccia",-25,-16),ricevi=("interfaccia",-25,-16),spunta=("interfaccia",-24,-14),verde=("interfaccia",-19,-11),conferma=("interfaccia",-20,-13),premi=("interfaccia",-25,-20),clic=("interfaccia",-28,-20),
 scheda=("interfaccia",-26,-16),finestra=("interfaccia",-25,-15),contatore=("interfaccia",-29,-19),tic=("interfaccia",-36,-20),digita=("interfaccia",-31,-19),sfoglia=("interfaccia",-28,-17),carta=("interfaccia",-29,-17),timbro=("interfaccia",-23,-17),scatta=("interfaccia",-27,-18),cursore=("interfaccia",-24,-14),grafico=("interfaccia",-28,-14),
 scansione=("interfaccia",-24,-14),aggancia=("interfaccia",-25,-15),costruisci=("interfaccia",-25,-15),scorri=("interfaccia",-31,-18),rullo=("interfaccia",-33,-16),pubblica=("interfaccia",-20,-13),radar=("interfaccia",-27,-12),puntina=("interfaccia",-24,-15),nastro=("interfaccia",-34,-14),
 vibra=("oggetti",-20,-13),squillo=("oggetti",-19,-12),accetta=("interfaccia",-20,-14),monitor_acceso=("oggetti",-22,-13),faretto=("oggetti",-16,-8),scatto=("oggetti",-19,-13),fuoco=("oggetti",-32,-16),lampo=("oggetti",-22,-13),
 pistola=("oggetti",-33,-3),cricchetto=("oggetti",-35,-6),attrezzo=("oggetti",-33,-5),sfiato=("oggetti",-33,-6),sollevatore=("oggetti",-30,-9),neon=("oggetti",-25,-10),lucchetto=("oggetti",-24,-9),metallo_caldo=("oggetti",-40,-9),orologio=("oggetti",-36,-11),fari=("oggetti",-20,-9),spegni=("oggetti",-23,-10),doghe=("oggetti",-24,-9),cifra=("oggetti",-25,-11),collega=("interfaccia",-24,-14),avverte=("interfaccia",-22,-13),ascolta=("jarvis",-27,-13),tasto=("oggetti",-30,-15))
STRATI=("ambiente","telecamera","colpi","interfaccia","oggetti","jarvis")
import inspect
def suona(e,i):                                   # un evento dell'elenco -> (suono, secondi prima dell'istante)
    f=globals()[e["tipo"]];r=seme(e["tipo"],e.get("seme",round(e["t"],2)));P=inspect.signature(f).parameters;k={a:(tuple(v) if isinstance(v,list) else v) for a,v in e.items() if a in P and a not in("r","t","g")}
    if "r" in P:k["r"]=r
    if e["tipo"]=="vetro" and "nota" in e:k["f"]=hz(e["nota"])
    x=f(**k);s=0.
    if isinstance(x,tuple):x,s=x
    if e["tipo"]=="soffio":s=k.get("pic",.6)*k.get("d",.9)
    if e["tipo"] in("crescendo","risucchio","rovescia_colpo"):s=x.shape[-1]/R                      # finiscono sull'istante
    return x,s
def livello(t,F):                                 # lo stesso andamento di comuni/voce.js: guida sfera e luci
    o=np.zeros(len(t))
    for a,b,f in F:
        k=(t>=a)&(t<=b);u=(t[k]-a)/(b-a);x=u*len(f)*.42;o[k]=np.minimum(1,u*8)*np.minimum(1,(1-u)*6)*(.35+.65*np.abs(np.sin(x*np.pi)*np.sin(x*1.37+len(f))))
    return o
def voce_di_luce(ev,F):                           # solo nella versione senza parlato: quando la sfera "parla" si sente un fiato di vetro che segue la sua onda
    o=np.zeros((2,NN))
    for a,b,v in ev.get("presenza",[]):
        d=b-a;r=seme("presenza",round(a,1));g=np.linspace(0,1,int(d*100));l=gaussian_filter1d(livello(a+g*d,F),2.2)**1.2;tono=gaussian_filter1d(r.standard_normal(len(g)),16);tono=tono/np.abs(tono).max()*.22-.10*g
        x=aria_intonata(r,d,lambda u:hz(57)*2**np.interp(u,g,tono),lambda u:np.interp(u,g,l),.030,(1,.62,.40,.34,.16,.12,.05),2048);x=x+.5*flt(x,"band",[600,1500],1);x*=db(-33+v-forza(x));metti(o,x,a);metti(o,riverbera(np.pad(x,((0,0),(0,2*R))),"spazio")*db(-9),a)
    return o
def costruisci_film(ev,cam):
    B={k:np.zeros((2,NN)) for k in STRATI};V={};E=sorted(ev["eventi"],key=lambda e:e["t"]);sotto=np.ones(NN)
    def invio(nome):
        if nome not in V:V[nome]={}
        return V[nome]
    # ambienti: ogni stanza entra ed esce con la telecamera
    A=cam["amb"];tc=cam["t"]
    for nome,f in LETTI.items():
        k=(A==nome).astype(float)
        if not k.any():continue
        g=gaussian_filter1d(np.pad(k,(30,30),mode="edge"),7)[30:-30];g=np.interp(np.arange(NN)/R,tc,g);i=np.flatnonzero(g>1e-3);a,b=max(i[0]-R//10,0),min(i[-1]+R//10,NN);B["ambiente"][:,a:b]+=f(b-a,seme("letto",nome))*g[a:b]
    for z in ev.get("letti",[]):                                                               # una stanza che si sente anche se la telecamera non c'e' ancora (salone dietro le doghe)
        a,b=int(max(z["da"]-.4,0)*R),int((z["a"]+.4)*R);x=np.arange(b-a)/R+a/R;B["ambiente"][:,a:b]+=LETTI[z["nome"]](b-a,seme("letto2",z["nome"]))*sal((x-z["da"])/.7+.2)*(1-sal((x-z["a"])/.25))*db(z.get("vol",0))
    # telecamera
    sc=aria_telecamera(cam,B["telecamera"],E,seme("telecamera"));cam["scatti"]=sc
    # eventi
    for i,e in enumerate(E):
        bus,liv,riv=TAB.get(e["tipo"],("interfaccia",-26,-15));x,s=suona(e,i);l=liv+e.get("vol",0)-(8 if e.get("piano")=="secondo" else 0);g=db(l-forza(x));x=x*g;lo=e.get("lontano",0)
        am=e.get("amb") or ambiente_a(cam,e["t"]);riv=riv+e.get("riv",0)+(5 if e.get("piano")=="secondo" else 0)+(-3 if am=="spazio" and bus=="interfaccia" else 0)
        w=x if x.ndim==2 else np.stack([x,x])
        if lo:w=flt(w,"low",9000*(1-lo)+1500*lo,1);riv+=6*lo
        t0=e["t"]-s;metti(B[bus],w*(1-.55*lo),t0,1.,e.get("lato_",e.get("pan",0)))
        v=invio(am);q=v.setdefault(bus,np.zeros((2,NN)));metti(q,w*db(riv),t0,1.,e.get("pan",0)*.5)
        if e["tipo"]=="colpo":
            k=int(e["t"]*R);u=tt(.55);z=1-.45*min(1,db(e.get("vol",0)))*np.exp(-u*7)*np.minimum(u/.008,1);sotto[k:k+len(u)]=np.minimum(sotto[k:k+len(u)],z[:max(0,NN-k)])
    for nome,v in V.items():                                                                  # riverberi: ogni strato torna nel suo
        for bus,q in v.items():B[bus]+=riverbera_tratti(q,nome,70 if bus=="colpi" else 170)
    for k in("ambiente","telecamera"):B[k]*=sotto
    # respiri: istanti in cui tutto (o quasi) trattiene il fiato
    g=np.zeros(NN);x=np.arange(NN)/R
    for z in ev.get("silenzi",[]):w=sal((x-z["da"])/z.get("scende",.25))*(1-sal((x-z["a"])/z.get("sale",.02)));g+=z["db"]*w*(1. if not z.get("solo") else 0.)
    if g.any():
        for k in STRATI:B[k]*=db(g*(1. if k in("ambiente","telecamera") else ev.get("silenzi_altri",.35)))
    if ev.get("livelli"):a,b=zip(*ev["livelli"]);h=db(gaussian_filter1d(np.interp(np.arange(0,NN,480)/R,a,b),12));h=np.interp(np.arange(NN),np.arange(0,NN,480),h);B={k:v*h for k,v in B.items()}
    return B,sc

# ════════════════════════════ FINALE: limite, volume, scrittura ════════════════════════════
def picco_vero(x):return max(np.abs(resample_poly(x[c],4,1)).max() for c in(0,1))
def limita(x,tetto=-1.2):                         # limitatore che guarda avanti (5 ms) e misura i picchi fra i campioni
    T=db(tetto);p=np.maximum(*[np.abs(resample_poly(x[c],4,1)).reshape(-1,4).max(1)[:x.shape[1]] for c in(0,1)]);g=np.minimum(1,T/np.maximum(p,1e-9))
    if g.min()>=1:return x
    k=int(.005*R)|1;a=minimum_filter1d(g,2*k+1);h=np.hanning(k+2)[1:-1];a=oaconvolve(np.pad(a,(k,k),mode="edge"),h/h.sum(),mode="same")[k:-k];K=int(.06*R)|1;b=minimum_filter1d(g,2*K+1);h=np.hanning(K+2)[1:-1];b=oaconvolve(np.pad(b,(K,K),mode="edge"),h/h.sum(),mode="same")[K:-K];return x*np.minimum(np.minimum(a,1),1-(1-np.minimum(b,1))*.5)
def chiudi(x):                                    # taglio a 89 s con spegnimento morbido
    y=x[:,:N].copy();y[:,:384]*=.5-.5*np.cos(np.pi*np.arange(384)/384);k=int(.45*R);y[:,-k:]*=np.cos(np.linspace(0,np.pi/2,k))**2;y[:,-64:]=0;return y
def finisci(x,volume,tetto=-1.2,giri=4):
    x=flt(x,"high",26)
    for _ in range(giri):y=limita(x,tetto);e=volume-lufs(y);x=x*db(e);
    return limita(x,tetto)
def scrivi(nome,x):
    r=seme("dither",nome);d=(r.random(x.shape)-r.random(x.shape))/32768*(np.abs(x).sum(0)>0);wavfile.write(f"{QUI}/{nome}.wav",R,np.round(np.clip(x+d,-1,32766/32767)*32767).astype(np.int16).T)

# ════════════════════════════ SPAZIO PER LA VOCE ════════════════════════════
def frasi():
    s=open(MONDO+"/comuni/voce.js",encoding="utf8").read();s=s[s.index("VOCE=[")+5:s.index("]];")+2];return [(float(a),float(b),c or d) for a,b,c,d in re.findall(r"\[\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*(?:'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\")\s*\]",s)]
def presenza(F,n,att=.14,ril=.30):                # 0..1: quanto la voce occupa il campo (si apre un attimo prima, si richiude con calma)
    t=np.arange(0,n,240)/R;p=np.zeros(len(t))
    for a,b,_ in F:p=np.maximum(p,sal((t-(a-att))/att)*(1-sal((t-b)/ril)))
    return p
SCANSA=dict(ambiente=(-3,-6),telecamera=(-5,-10),colpi=(-1.5,-8),interfaccia=(-4,-9),oggetti=(-4,-9),jarvis=(-4,-10))     # (tutto, zona della voce) in dB
def fai_posto(B,p):                               # equalizzatore che si muove: scava fra 250 e 5000 Hz solo quando si parla
    o=np.zeros((2,NN))
    for k,x in B.items():
        a,b=SCANSA[k]
        def G(tc,f,a=a,b=b):
            h=1/(1+np.exp(-(np.log2(np.maximum(f,10)/250))*3.2))*1/(1+np.exp(np.log2(np.maximum(f,10)/5200)*3.2));q=np.interp(tc*R/240,np.arange(len(p)),p);return 10**(q[:,None]*(a+(b-a)*h[None])/20)
        o+=scolpisci(x,G,W=2048)
    return o

def main():
    T0=time.time();ev=json.load(open(QUI+"/eventi.json",encoding="utf8"));cam=leggi_telecamera();print(f"{len(ev['eventi'])} eventi, durata {DUR:g} s",flush=True)
    B,sc=costruisci_film(ev,cam);print("soffi della telecamera:",sc);print(f"montato in {time.time()-T0:.0f} s",flush=True)
    os.makedirs(QUI+"/strati",exist_ok=True)
    F=frasi();pieno=finisci(chiudi(sum(B.values())+voce_di_luce(ev,F)),ev.get("volume",-16.));scrivi("suono",pieno);print(f"suono.wav       {lufs(pieno):.1f} LUFS  picco vero {20*np.log10(picco_vero(pieno)):.1f} dB",flush=True)
    voce=chiudi(fai_posto(B,presenza(F,NN)));q=ev.get("volume_voce",-24.);voce=finisci(voce,q,-3.);scrivi("suono_voce",voce);print(f"suono_voce.wav  {lufs(voce):.1f} LUFS  picco vero {20*np.log10(picco_vero(voce)):.1f} dB",flush=True)
    if "--strati" in sys.argv:
        for k,x in B.items():scrivi("strati/"+k,chiudi(x)*.5)
    print(f"fatto in {time.time()-T0:.0f} s")
if __name__=="__main__":main()
