"""set_auto_g.py · Mercedes Classe G 500 (W463, 2008, passo lungo) modellata a mano lamiera per lamiera (agente AUTO). Misure prese dal modello OpenMATERIAL 3D, geometria rifatta da zero."""
from set_auto_geo import *
from set_auto_mat import *
from set_auto_mat import _m,_vm,_bump
from set_auto_geo import _area
# ---------------------------------------------------------------- superfici del fianco SINISTRO (y>0); il destro e' lo specchio
_SZ=curva([(.36,.788),(.45,.7912),(.58,.7942),(.700,.7962),(.7135,.7958),(.7335,.7852),(.752,.7845),(.85,.7875),(.95,.7893),(1.05,.7895),(1.100,.7886),(1.122,.7862),(1.142,.7820),(1.165,.7790),(1.20,.7758),(1.30,.7666),(1.50,.7482),(1.80,.7206),(1.90,.7114)])
_CX=curva([(-2.06,.010),(-1.95,.003),(-1.7,0),(.9,0),(1.2,.0008),(1.5,.0032),(1.75,.0075),(1.9,.0125),(2.0,.0190)])
def lato(x,z): x=np.asarray(x,float);z=np.asarray(z,float);return np.stack([x,_SZ(z)-_CX(x),z],-1)
def lato_dentro(d): return lambda x,z:lato(x,z)-np.array([0,d,0])
RIGHE=(.700,.7085,.717,.7255,.734,.742,.752,1.100,1.111,1.122,1.132,1.142,1.154)
# pianta del parafango: dal montante al muso, lungo l'arco u (metri da x=.897)
_pt=np.array([(.85,_SZ(.9)),(.897,_SZ(.9)),(1.05,_SZ(.9)-.0002),(1.2,_SZ(.9)-.0008),(1.5,_SZ(.9)-.0032),(1.75,_SZ(.9)-.0075),(1.9,_SZ(.9)-.0125),(2.0,_SZ(.9)-.0190),(2.07,.7600),(2.113,.7470),(2.143,.7285),(2.163,.7060),(2.1785,.6790),(2.1905,.6500),(2.2145,.5750),(2.2370,.5000),(2.2535,.4445),(2.2612,.4175),(2.270,.387)])
_us=np.r_[0,np.cumsum(np.linalg.norm(np.diff(_pt,axis=0),axis=1))];_us-=_us[1];_fx=curva(list(zip(_us,_pt[:,0])),False);_fy=curva(list(zip(_us,_pt[:,1])),False);U1=float(_us[-2]);_ud=np.linspace(_us[0],_us[-1],1600);_xd=_fx(_ud);_yd=_fy(_ud)
def u_di_x(x): return float(np.interp(x,_xd,_ud))
def u_di_y(y): k=_xd>2.05;return float(np.interp(-y,-_yd[k],_ud[k]))
def _nu(u): h=1e-3;dx,dy=_fx(u+h)-_fx(u-h),_fy(u+h)-_fy(u-h);l=np.sqrt(dx*dx+dy*dy);return -dy/l,dx/l     # normale in pianta verso l'esterno (su y>0 il muso va avanti)
ZL=curva([(.85,1.1290),(1.0,1.1195),(1.2,1.1050),(1.4,1.0870),(1.7,1.0590),(1.9,1.0400),(2.1,1.0205),(2.27,1.0050)])   # quota della mensola del parafango
RL=.016
def parafango(u,t):
    """u lungo la pianta, t in alto: parete, poi quarto di tondo verso la mensola"""
    u=np.asarray(u,float);t=np.asarray(t,float);x,y=_fx(u),_fy(u);nx,ny=_nu(u);zt=ZL(x);tl=zt-RL;a=np.clip((t-tl)/RL,0,math.pi/2);z=np.where(t<=tl,t,tl+RL*np.sin(a));off=-RL*(1-np.cos(a))+(_SZ(np.minimum(z,1.09))-_SZ(.9))*(1-liscia(u,u_di_x(1.90),u_di_x(2.12)));return np.stack([x+nx*off,y+ny*off,z],-1)
# cofano
YB=curva([(.90,.7590),(1.0,.7585),(1.2,.7440),(1.3,.7240),(1.4,.6980),(1.5,.6690),(1.6,.6420),(1.7,.6140),(1.8,.5850),(1.9,.5555),(2.0,.5265),(2.1,.4970),(2.2,.4680)]);YD=curva([(.9,.400),(1.2,.375),(1.6,.325),(2.1,.255),(2.2,.245)]);HD=curva([(.9,.002),(1.0,.003),(1.2,.009),(1.5,.018),(1.7,.024),(2.0,.031),(2.2,.034)])
XM,AM,LQ=2.050,.142,.190;UF=XM+LQ                        # il muso del cofano scende con un quarto d'ellisse
def _alto(x,ay): return ZL(x)+.0785*rampa_dolce((YB(x)-.007-ay)/.070,.17)+HD(x)*rampa_dolce((YD(x)-ay)/.034,.35)-.004*(ay/.6)**2
WK=np.array([0,.290,.350,.440,.4815,.5255,.5385,.5445])          # linee fisse: colmo, piano, spalla, mensola
def _yk(x): yb,yd=YB(x),YD(x);return [0*x,yd-.012,yd+.048,yb-.0985,yb-.057,yb-.013,yb-.006+.0,yb]
def y_di_w(x,w):
    a=np.abs(w);k=_yk(x);y=np.zeros_like(a)
    for i in range(len(WK)-1): y=y+np.clip((a-WK[i])/(WK[i+1]-WK[i]),0,1 if i<len(WK)-2 else 9)*(k[i+1]-k[i])
    return y
def cofano(u,w):
    """u lungo il cofano (dopo XM gira sul muso), w di traverso: linee costanti = spigoli"""
    u=np.asarray(u,float);w=np.asarray(w,float);a=np.clip((u-XM)/LQ,0,.999)*math.pi/2;x=np.where(u<=XM,u,XM+AM*np.sin(a));ay=y_di_w(x,w);zb=ZL(x)+.0005;z=zb+(_alto(x,ay)-zb)*np.where(u<=XM,1,np.cos(a)**.82);return np.stack([x,np.where(w<0,-ay,ay),z],-1)
RW=(.2815,.290,.299,.308,.317,.326,.335,.344,.353,.430,.440,.448,.456,.464,.473,.4815,.490,.499,.508,.517,.5255,.532)
# tetto
_ZC=curva([(-1.905,1.9050),(-1.8,1.9240),(-1.5,1.9335),(-1.0,1.9455),(-.3,1.9490),(0,1.9430),(.2,1.9280),(.4,1.8960),(.52,1.8700)]);_DY=curva([(0,0),(.1,.0005),(.2,.003),(.3,.008),(.4,.015),(.5,.0240),(.6,.0375),(.66,.0480),(.69,.0565),(.708,.0680),(.7185,.0830),(.7235,.1010),(.7245,.1160)])
X0T,X1T=-1.905,.520
def tetto(u,y):
    u=np.asarray(u,float);y=np.asarray(y,float);r=.016;a0=np.clip((u-X1T)/r,0,math.pi/2);a1=np.clip((X0T-u)/r,0,math.pi/2);x=np.clip(u,X0T,X1T)+r*np.sin(a0)-r*np.sin(a1);zc=_ZC(np.clip(u,X0T,X1T));k=(zc-1.8330)/.116;return np.stack([x,y,zc-k*_DY(np.abs(y))-r*(1-np.cos(a0))-r*(1-np.cos(a1))],-1)
# parabrezza: piano inclinato appena bombato
PW0=np.array([.8870,0,1.2320]);PWd=np.array([-.3660,0,.6260]);LW=float(np.linalg.norm(PWd));PWd=PWd/LW;PWn=np.array([PWd[2],0,-PWd[0]])
def parabrezza(y,t,d=0): y=np.asarray(y,float);t=np.asarray(t,float);return PW0+t[...,None]*PWd+np.stack([0*y,y,0*y],-1)-PWn*((.030*(y/.75)**2)+d)[...,None]
# dietro
XR=curva([(.55,-2.0400),(.62,-2.0460),(.9,-2.0455),(1.12,-2.0425),(1.30,-2.0075),(1.6,-1.9500),(1.885,-1.8955)]);RC=.032
def dietro(y,z,d=0): y=np.asarray(y,float);z=np.asarray(z,float);return np.stack([XR(z)-.004+.010*(np.abs(y)/.75)**2+d,y,z],-1)
def angolo_post(a,z):
    """a 0..1 quarto di tondo tra fianco e coda, oltre 1 prosegue piatto verso il centro (metri)"""
    a=np.asarray(a,float);z=np.asarray(z,float);xr=XR(z)+.006;ys=_SZ(z)-_CX(xr+RC);b=np.clip(a,0,1)*math.pi/2;e=np.maximum(a-1,0);x=xr+RC-RC*np.sin(b)-.010*np.clip(e/.25,0,1);y=ys-RC+RC*np.cos(b)-e;return np.stack([x,y,z],-1)
# archi passaruota (labbro interno), nel piano x-z
ARCO_A=[(2.046,.424),(1.852,.846,.14),(1.271,.846,.14),(1.085,.424)];ARCO_P=[(-.806,.424),(-1.0525,.824,.13),(-1.535,.824,.13),(-1.742,.500)]
def _apri(P,q):
    """linea aperta spostata verso l'esterno dell'arco di q"""
    P=np.asarray(P,float);d=np.gradient(P,axis=0);d/=np.linalg.norm(d,axis=1,keepdims=True);n=np.c_[d[:,1],-d[:,0]];c=P.mean(0);n*=np.sign(((P-c)*n).sum())or 1;a=P[1:]-P[:-1];return P+n*q
def linea_arco(A,n=10): return np.array(arr(A,0,n,chiuso=False))
G_=.0025                                                       # mezza fuga tra le lamiere
def porta_ant(): return arr([(.8915-G_,.4555,.014),(.8915-G_,1.2230,.035),(.5480,1.8130,.022),(-.139+G_,1.8130,.008),(-.139+G_,.4555,.014)],n=5)
def vetro_ant(d=0): return arr([(-.044-d,1.2100-d,.045+d),(.7600+d*1.7,1.2100-d,.040+d),(.4640+d*.55,1.7450+d,.045+d),(-.044-d,1.7450+d,.045+d)],n=7)
def porta_post(): return arr([(-.139-G_,.4555,.014),(-.139-G_,1.8130,.008),(-.9430+G_,1.8130,.010),(-.9780+G_,1.120,.05),(-.9780+G_,.800,.03),(-.7480+G_,.4555,.012)],n=5)
def vetro_post(d=0): return arr([(-.206+d,1.2100-d,.045+d),(-.206+d,1.7450+d,.045+d),(-.886-d*.9,1.7450+d,.045+d),(-.914-d,1.2100-d,.045+d)],n=7)
def vetro_quarto(d=0): return arr([(-1.055+d,1.2100-d,.050+d),(-1.028+d,1.7600+d,.050+d),(-1.775-d*.8,1.7600+d,.055+d),(-1.852-d,1.2100-d,.055+d)],n=7)
def quarto():
    a=np.array(fitto([tuple(q) for q in _apri(linea_arco(ARCO_P),.034)],.02,chiuso=False));k=[tuple(p) for p in a if p[1]>.600][::1];z=np.linspace(.600,1.8130,22);post=[(float(XR(v))+.006+RC,v) for v in z]
    return [(-.9780-G_,k[0][1]),(-.9780-G_,1.120),(-.9430-G_,1.8130)]+post[::-1]+k[::-1]
def bordo_parafango():
    """contorno (u,t) del parafango anteriore"""
    a=np.array(fitto([tuple(q) for q in _apri(linea_arco(ARCO_A),.034)[::-1]],.02,chiuso=False));ux=lambda P:[(u_di_x(x),z) for x,z in P];basso=[(u_di_x(.8915+G_),.4555)]+[(u_di_x(x),z) for x,z in a if z>.4555 and x<1.95];fr=[(u_di_x(x),z) for x,z in a if x>=1.95 and z>.600]
    us=np.linspace(U1,u_di_x(.8915+G_),90);top=[(u,float(ZL(_fx(u)))-RL+RL*math.pi/2) for u in us];return basso+fr+[(u_di_x(2.02),.600),(U1,.600)]+top
def mensola():
    """contorno (x,y) della mensola del parafango: fuori segue la pianta, dentro la fuga del cofano"""
    us=np.linspace(u_di_x(.8915+G_),U1,70);nx,ny=_nu(us);fuori=[(float(a),float(b)) for a,b in zip(_fx(us)-nx*RL,_fy(us)-ny*RL)];xs=np.linspace(2.108,.945,46);dentro=[(float(x),float(YB(x))+G_) for x in xs];return fuori+[(2.1985,.4175),(2.1985,.4640)]+dentro+[(.8915+G_,.7600)]
RT=tuple(k*y for k in(-1,1) for y in(.60,.64,.67,.69,.700,.707,.7125,.717,.7205,.7230))
def _spess(a,b): return abs(a-b)<.0008
def corpo(T,D):
    """riempie D con i Pz: fisso (tutto cio' che non si apre), porta_a, porta_p, cofano, portellone (solo lato sinistro dove simmetrico)"""
    ver=T.ver;pla=T.pla;ner=T.lus;S=Pz("scocca");R=RIGHE
    # porte
    for n,co,ve in(("porta_a",porta_ant,vetro_ant),("porta_p",porta_post,vetro_post)):
        p=D[n]=Pz(n);p.metti(*panno(co(),lato,[ve(.012)],sp=.022,r=.0035,passo=.055,seg=-1,righe=R)[:2],ver) if False else p.metti(*(lambda q:(q[0],q[1],ver,q[2]))(panno(co(),lato,[ve(.012)],sp=.022,r=.0035,passo=.055,seg=-1,righe=R)))
        q=panno(ve(.004),lato_dentro(.0125),sp=0,r=0,passo=.2,seg=-1);p.metti(q[0],q[1],T.vet if n=="porta_a" else T.vetp,q[2])
        guarn(p,ve(.0035),T)
    # quarto posteriore
    c=quarto();w=lambda u,v:~((np.abs(u-(XR(v)+.006+RC))<.003)&(v>.605))
    q=panno(c,lato,[vetro_quarto(.012)],sp=.020,r=.0035,passo=.055,seg=-1,righe=R,w=w);S.metti(q[0],q[1],ver,q[2],specchia=True)
    q=panno(vetro_quarto(.004),lato_dentro(.0125),sp=0,r=0,passo=.2,seg=-1);S.metti(q[0],q[1],T.vetp,q[2],specchia=True);guarn(S,vetro_quarto(.0035),T,True)
    q=griglia(angolo_post,list(np.linspace(0,1,8))+[1.04,1.10,1.18,1.2250],np.linspace(.600,1.8130,40),seg=1);S.metti(q[0],q[1],ver,q[2],specchia=True)
    # parafango anteriore, mensola, frontale
    uh=[(u_di_y(.600+.1135*math.cos(a)),.872+.1135*math.sin(a)) for a in np.linspace(0,2*math.pi,57)[:-1]]
    top=lambda u,t:~(t>ZL(_fx(u))-RL+RL*math.pi/2-.002)
    q=panno(bordo_parafango(),parafango,[uh],sp=.026,r=.0045,passo=.030,seg=-1,w=top,righe=[z for z in R if z<1.0],nr=4);S.metti(q[0],q[1],ver,q[2],specchia=True)
    men=mensola();us=np.linspace(u_di_x(.89),U1+.01,500);nx,ny=_nu(us);ex,ey=_fx(us)-nx*RL,_fy(us)-ny*RL
    fuo=lambda x,y:~(np.array([np.min((ex-a)**2+(ey-b)**2) for a,b in zip(x,y)])<4e-6)
    q=panno(men,lambda x,y:np.stack([x,y,ZL(x)],-1),sp=.020,r=.0035,passo=.05,w=fuo);S.metti(q[0],q[1],ver,q[2],specchia=True)
    cap=arr([(2.1985,-.4125,.004),(2.2625,-.4125,.012),(2.2645,0),(2.2625,.4125,.012),(2.1985,.4125,.004)]);q=panno(cap,lambda x,y:np.stack([x,y,ZL(x)],-1),sp=.022,r=.007,passo=.08);S.metti(q[0],q[1],ver,q[2])
    # cofano
    p=D["cofano"]=Pz("cofano");WB=.5445-G_;co=arr([(.945,-WB,.012),(UF-.052,-WB,.05),(UF,-.462,.05),(UF,.462,.05),(UF-.052,WB,.05),(.945,WB,.012)]);RR=tuple(-x for x in RW)+RW
    q=panno(co,cofano,sp=.020,r=.0035,passo=.040,passo_b=.03,righe=RR,colonne=[XM+LQ*i/9 for i in range(9)]);p.metti(q[0],q[1],ver,q[2])
    # tetto con tettuccio
    X0,X1=X0T-.016*math.pi/2,X1T+.016*math.pi/2;UU=sorted(set([X0+.016*math.pi/2*i/6 for i in range(7)]+[X1-.016*math.pi/2*i/6 for i in range(7)]+list(np.linspace(X0T+.05,X1T-.03,34))));YL=(.60,.62,.645,.665,.68,.692,.700,.7065,.712,.7165,.7200,.7225,.7238,.7245)
    q=panno(arr([(X0,-.60),(X1,-.60),(X1,.60),(X0,.60)]),tetto,[arr([(-.300,-.405,.05),(.165,-.405,.05),(.165,.405,.05),(-.300,.405,.05)])],sp=.020,r=.003,passo=.05,w=lambda x,y:(np.abs(y)<.5)&(np.abs(x-(-.07))<.5),colonne=UU,passo_b=.025);S.metti(q[0],q[1],ver,q[2])
    q=griglia(tetto,UU,YL);S.metti(q[0],q[1],ver,q[2],specchia=True)
    q=panno(arr([(-.2955,-.4005,.046),(.1605,-.4005,.046),(.1605,.4005,.046),(-.2955,.4005,.046)]),tetto,sp=.02,r=.003,passo=.07);S.metti(q[0],q[1],ner,q[2])
    # cornice del parabrezza
    P=arr([(-.7560,.0,.02),(.7560,.0,.02),(.7090,LW-.004,.02),(-.7090,LW-.004,.02)]);F_=lambda d:arr([(-.6950-d,.050-d,.045+d),(.6950+d,.050-d,.045+d),(.6600+d,LW-.058+d,.045+d),(-.6600-d,LW-.058+d,.045+d)],n=7)
    q=panno(P,parabrezza,[F_(.012)],sp=.030,r=.006,passo=.09,seg=1);S.metti(q[0],q[1],ver,q[2])
    q=panno(F_(.004),lambda y,t:parabrezza(y,t,.0085),sp=0,r=0,passo=.12,seg=1);S.metti(q[0],q[1],T.vet,q[2])
    c=np.array(fitto(F_(.0035),.03));C=parabrezza(c[:,0],c[:,1],.0045);S.metti(*spazza(C,GUA,np.tile(PWn,(len(C),1)),chiuso=True),T.gua)
    D["parab"]=F_
    # portellone
    p=D["portellone"]=Pz("portellone");co=arr([(-.5255,.5800,.025),(.5255,.5800,.025),(.5255,1.8830,.03),(-.5255,1.8830,.03)]);ho=lambda d:arr([(-.4370-d,1.2880-d,.045+d),(.4370+d,1.2880-d,.045+d),(.4370+d,1.7200+d,.045+d),(-.4370-d,1.7200+d,.045+d)],n=7)
    q=panno(co,dietro,[ho(.012)],sp=.024,r=.004,passo=.07,seg=-1);p.metti(q[0],q[1],ver,q[2]);q=panno(ho(.004),lambda y,z:dietro(y,z,.0125),sp=0,r=0,passo=.2,seg=-1);p.metti(q[0],q[1],T.vetp,q[2])
    c=np.array(fitto(ho(.0035),.03));C=dietro(c[:,0],c[:,1],.0070);nr=np.array([-1.,0,.0])+np.outer(np.where(C[:,2]>1.12,1,0),(.02,0,.19));p.metti(*spazza(C,GUA,nr,chiuso=True),T.gua)
    # listello sopra il portellone e montanti della coda
    q=griglia(lambda y,z:dietro(y,z,.004),np.linspace(-.72,.72,9),np.linspace(1.8850,1.8960,3),seg=-1);S.metti(q[0],q[1],ver,q[2])
    D["fisso"]=S;return D
GUA=[(-.0085,-.007),(.0085,-.007),(.0085,.0005),(.0060,.0040),(.0015,.0055),(-.0030,.0050),(-.0070,.0020),(-.0085,-.002)]      # guarnizione di gomma: labbro tondo
def guarn(p,C,T,sp=False):
    c=np.array(fitto(C,.03));Q=lato(c[:,0],c[:,1])-np.array([0,.0055,0]);sl=np.gradient(_SZ(np.linspace(1.15,1.85,50)),np.linspace(1.15,1.85,50)).mean();n=np.array([0,1.,-sl]);p.metti(*spazza(Q,GUA,np.tile(n,(len(Q),1)),chiuso=True),T.gua,specchia=sp)
# ---------------------------------------------------------------- finiture esterne
LAB=[(0,.765),(.070,.765),(.0785,.786),(.0770,.800),(.0725,.819),(.0655,.837),(.0565,.852),(.0455,.8630),(.0315,.8705),(.0165,.8738),(.0075,.8733),(.0022,.8707),(0,.8660)]    # parafanghino: (sporgenza radiale, y)
def _psezione(P):
    """profilo -> funzione t(metri) → (rientro, z) liscia"""
    P=np.array(P,float);t=np.r_[0,np.cumsum(np.linalg.norm(np.diff(P,axis=0),axis=1))];return curva(list(zip(t,P[:,0])),False),curva(list(zip(t,P[:,1])),False),t,P
def paraurti(pianta,sez,verso=1):
    """superficie (s,t): s metri lungo la pianta (0 al centro), t lungo la sezione"""
    H=np.array(pianta,float);Q=np.r_[H[:0:-1]*(1,-1),H];s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(Q,axis=0),axis=1))];s-=s[len(H)-1];fx,fy=curva(list(zip(s,Q[:,0])),False),curva(list(zip(s,Q[:,1])),False);d,z,t,_=_psezione(sez)
    def f(u,v): u=np.asarray(u,float);h=2e-3;dx,dy=fx(u+h)-fx(u-h),fy(u+h)-fy(u-h);l=np.hypot(dx,dy);nx,ny=dy/l,-dx/l;k=d(v);return np.stack([fx(u)-nx*k*verso,fy(u)-ny*k*verso,z(v)],-1)
    ss=np.linspace(s[0],s[-1],900);yy=fy(ss);return f,(lambda y:float(np.interp(y,yy,ss))),(lambda zz:float(np.interp(zz,np.maximum.accumulate(z(np.linspace(t[0],t[-1],400))),np.linspace(t[0],t[-1],400)))),float(s[-1]),float(t[-1])
PIA=[(2.3310,0),(2.3310,.15),(2.3305,.30),(2.3275,.40),(2.3175,.45),(2.3040,.50),(2.2790,.60),(2.2550,.70),(2.2400,.755),(2.2230,.795),(2.1950,.826),(2.1550,.8465),(2.1000,.8575),(2.0350,.8640)]
SEA=[(.078,.4040),(.066,.4040),(.052,.4085),(.043,.4195),(.036,.4360),(.018,.4900),(.004,.5400),(.0005,.5600),(0,.5800),(.0015,.5940),(.006,.6040),(.014,.6105),(.024,.6130),(.080,.6145)]
PIP=[(-2.1120,0),(-2.1120,.30),(-2.1115,.60),(-2.1090,.72),(-2.1010,.780),(-2.0780,.8260),(-2.0380,.8500),(-1.9800,.8600),(-1.8600,.8640),(-1.7250,.8650)]
SEP=[(.075,.3800),(.060,.3805),(.045,.3860),(.034,.4000),(.018,.4450),(.003,.5000),(0,.5300),(0,.5650),(.002,.5820),(.007,.5930),(.015,.5995),(.026,.6020),(.080,.6030)]
def listello(p,T,xa,xb,sp=False,z=.9425):
    """modanatura del fianco: base nera e lama cromata"""
    n=max(2,int(abs(xa-xb)/.05));x=np.linspace(max(xa,xb),min(xa,xb),n);C=np.stack([x,_SZ(z)-_CX(x),np.full(n,z)],-1);p.metti(*spazza(C,[(-.0215,-.002),(.0215,-.002),(.0215,.0055),(.0190,.0085),(.0120,.0102),(-.0120,.0102),(-.0190,.0085),(-.0215,.0055)],(0,1,0)),T.pla,specchia=sp)
    C2=C.copy();C2[0,0]-=.003;C2[-1,0]+=.003;p.metti(*spazza(C2,[(-.0085,.0095),(.0085,.0095),(.0078,.0120),(.0045,.0137),(0,.0143),(-.0045,.0137),(-.0078,.0120)],(0,1,0)),T.cro,specchia=sp)
def maniglia(p,T,xa):
    """conca nera, impugnatura cromata ad arco, pulsante tondo con serratura; xa = estremo posteriore (lunga 26 cm)"""
    z=.9425;y=float(_SZ(z));p.metti(*scat((xa+.130,y+.002,z),(.262,.012,.046),.0055,4),T.pla) if False else p.metti(*(lambda q:(q[0],q[1],T.pla,q[2]))(scat((xa+.130,y+.002,z),(.262,.012,.046),.0055,4)))
    u=np.linspace(0,1,17);C=np.stack([xa+.030+.165*u,y+.004+.026*np.clip(np.sin(math.pi*u),0,1)**.45,np.full(17,z)],-1)[::-1];p.metti(*spazza(C,arr([(-.0115,-.0055),(.0115,-.0055),(.0115,.0055),(-.0115,.0055)],.0045,3),(0,1,0)),T.cro)
    c=(xa+.228,y+.006,z);p.metti(*giro([(0,.0165),(.0085,.0165),(.0108,.0155),(.0118,.0130),(.0118,.004),(.0160,.004),(.0168,.0030),(.0168,-.004)],32,c,(0,1,0)),T.cro);q=scat((c[0],c[1]+.0168,c[2]),(.0024,.0012,.0100),.0005,1);p.metti(q[0],q[1],T.buio,q[2])
def cerniera(p,T,x,z,sp=False):
    y=float(_SZ(z));p.metti(*giro([(0,.041),(.0085,.041),(.0112,.0385),(.0112,.0145),(.0100,.0135),(.0112,.0125),(.0112,-.0125),(.0100,-.0135),(.0112,-.0145),(.0112,-.0385),(.0085,-.041),(0,-.041)],22,(x,y+.0135,z),(0,0,1)),T.ver,specchia=sp)
    for k,h in((1,.062),(-1,.024)): q=scat((x+k*.0215,y+.0045,z),(.040,.0110,h),.0045,3);p.metti(q[0],q[1],T.ver,q[2],specchia=sp)
    for dz in(-.018,.018): p.metti(*giro([(0,.0050),(.0044,.0050),(.0052,.0040),(.0052,-.002)],6,(x+.030,y+.0100,z+dz),(0,1,0)),T.ver,ang=20,specchia=sp)
def finiture(T,D):
    S=D["fisso"];pa,pp,po,co=D["porta_a"],D["porta_p"],D["portellone"],D["cofano"];ver,pla,ner,cro,sat=T.ver,T.pla,T.lus,T.cro,T.sat
    def B(c,s,m,r=.004,n=3,rot=None,sp=False,p=S): q=scat(c,s,r,n,rot);p.metti(q[0],q[1],m,q[2],specchia=sp)
    # parafanghini
    for A in(ARCO_A,ARCO_P): L=np.array(fitto(arr(A,0,16,chiuso=False),.04,chiuso=False));S.metti(*spazza(np.c_[L[:,0],0*L[:,0],L[:,1]],LAB,(0,1,0)),ver,specchia=True)
    # paraurti anteriore
    f,sy,tz,s1,t1=paraurti(PIA,SEA);fen=lambda y,z,a,b,r,k=0:arr([(sy(y-a),tz(z-b),r),(sy(y+a),tz(z-b),r),(sy(y+a),tz(z+b),r),(sy(y-a),tz(z+b),r)],n=8);C=arr([(-s1,0),(s1,0),(s1,t1),(-s1,t1)])
    q=panno(C,f,[fen(0,.4665,.335,.0290,.022),fen(.553,.4870,.0830,.0400,.036),fen(-.553,.4870,.0830,.0400,.036)],sp=.030,r=.004,nr=3,passo=.032,passo_b=.03,seg=1,w=lambda u,v:(v>.02)&(v<t1-.02)&(np.abs(u)<s1-.01));S.metti(q[0],q[1],ver,q[2])
    B((2.235,0,.4665),(.09,.74,.075),T.buio,.003,1);[B((2.286,0,.4665+k*.0148),(.010,.690,.0030),pla,.001,1) for k in(-1,0,1)];[B((2.286,-.33+i*.0165,.4665),(.007,.0026,.062),pla,.001,1) for i in range(41)]
    for k in(1,):                      # fendinebbia ovali
        c=np.array([2.250,.553,.4870]);R=Matrix.Rotation(math.radians(13),3,"Z");e=lambda P:np.asarray(P)*(1,1.0,.50)
        def ov(prof,m,ang=38): V,F=giro(prof,56,(0,0,0),(1,0,0));V=e(V)@np.array(R).T+c;S.metti(V,F,m,ang=ang,specchia=True)
        ov([(.088,.024),(.0835,.026),(.0790,.0235),(.0735,.012),(.0700,.004),(.0690,-.012)],pla);ov([(.0705,.006),(.0690,.0095),(.0660,.0100),(.0640,.0080),(.0630,.0)],cro);ov([(.0640,.004),(.045,.0095),(.022,.0125),(0,.0135)],T.lam);ov([(.0640,-.001),(.050,-.018),(.032,-.031),(.012,-.037),(0,-.038)],cro,12);ov([(.0,-.012),(.008,-.013),(.011,-.018),(.011,-.036)],T.bia)
    # porta targa e protezione sotto
    B((2.3180,0,.5975),(.058,.548,.142),pla,.010,4);B((2.175,0,.372),(.24,.86,.012),sat,.004,2,Euler((0,-.34,0)))
    for i in range(7): B((2.182,-.33+i*.11,.3745),(.15,.030,.004),T.buio,.002,1,Euler((0,-.34,0)))
    # frontale: cornice, rete, listelli, stella
    fr=lambda y,z:np.stack([2.2622+.0022*(1-(y/.42)**2),y,z],-1);cg=lambda d:arr([(-.3900-d,.7540-d,.030+d),(.3900+d,.7540-d,.030+d),(.3900+d,.9730+d,.022+d),(-.3900-d,.9730+d,.022+d)],n=7);q=panno(arr([(-.4125,.600),(.4125,.600),(.4125,.9820,.006),(-.4125,.9820,.006)]),fr,[cg(0)],sp=.030,r=.006,nr=4,passo=.10);S.metti(q[0],q[1],ver,q[2])
    c=np.array(fitto(cg(-.001),.03));S.metti(*spazza(np.c_[np.full(len(c),2.2470),c],[(-.013,-.030),(.001,-.030),(.001,.010),(-.002,.0125),(-.0095,.0125),(-.013,.0095)],(1,0,0),chiuso=True),ner)
    for i in range(65): B((2.2210,-.384+i*.012,.8635),(.0035,.0022,.225),pla,.0008,1)
    for i in range(19): B((2.2195,0,.7555+i*.012),(.0035,.785,.0022),pla,.0008,1)
    B((2.150,0,.862),(.05,.82,.25),T.buio,.002,1)
    for z in(.7830,.8575,.9320):
        C=np.array([(2.2400,y,z) for y in np.linspace(-.3785,.3785,3)]);S.metti(*spazza(C,arr([(-.0165,-.026),(-.012,.0135),(.0,.0205),(.012,.0135),(.0165,-.026)],.005,4)[::-1],(1,0,0)),sat)
        S.metti(*spazza(C,[(-.0052,.0165),(-.0045,.0215),(0,.0232),(.0045,.0215),(.0052,.0165)][::-1],(1,0,0)),cro)
    stella(S,T,(2.2680,0,.8575),.0900)
    # fari
    for k in(1,): faro(S,T,(2.1990,.600,.872))
    # frecce sulla mensola
    B((2.085,.7110,1.0275),(.112,.068,.018),pla,.006,3,sp=True);B((2.085,.7110,1.0560),(.098,.058,.046),T.ara,.012,5,sp=True);[B((2.0480+i*.0125,.7110,1.0560),(.0022,.0592,.034),T.ara,.001,1,sp=True) for i in range(7)];B((2.085,.7110,1.0370),(.104,.063,.006),cro,.0028,2,sp=True)
    # sfoghi laterali del cofano
    for i,(x,z) in enumerate(((1.2090,1.0550),(1.2170,1.0320),(1.2250,1.0090))):
        y=float(_SZ(z)-_CX(x));B((x,y-.004,z),(.196,.014,.0175),T.buio,.005,3,Euler((0,-.012,0)),True);B((x,y+.0012,z+.0052),(.192,.0060,.0052),pla,.0024,3,Euler((.30,-.012,0)),True)
    # modanature, maniglie, cerniere
    listello(S,T,.916,2.060,True);listello(pa,T,.196,.862);listello(pp,T,-.703,-.168);listello(S,T,-1.004,-1.940,True);maniglia(pa,T,-.080);maniglia(pp,T,-.9645)
    for z in(1.0480,.6720): cerniera(S,T,.8915,z,True);cerniera(pp,T,-.1390,z)
    # gocciolatoio lungo montante e tetto
    g=arr([(.9150,1.1700),(.8965,1.2330,.02),(.5520,1.8250,.045),(-1.8950,1.8250)],0,8,chiuso=False);g=np.array(fitto(g,.05,chiuso=False));y=_SZ(g[:,1])+.0015;S.metti(*spazza(np.c_[g[:,0],y,g[:,1]],[(-.0110,-.0200),(.0120,-.0200),(.0120,.0060),(.0100,.0092),(.0062,.0104),(.0025,.0092),(.0004,.0060),(-.0010,.0018),(-.0110,.0002)],(0,1,0)),ver,specchia=True)
    # base del parabrezza: griglia nera, tergicristalli, spruzzini
    B((.905,0,1.1710),(.074,1.490,.070),pla,.010,3);[B((.9130,-.70+i*.0264,1.2070),(.046,.0085,.0045),T.buio,.002,1) for i in range(54)]
    def sul(y,t,d): return parabrezza(np.array([y]),np.array([t]),-d)[0]
    for y0,y1 in((.610,.085),(.030,-.520)):
        b=np.array([sul(y,.072+.010*k,.012) for k,y in enumerate(np.linspace(y0-.01,y1,9))]);b2=b+PWn*.007;S.metti(*spazza(b,[(-.0035,-.010),(.0035,-.010),(.0025,.0),(-.0025,.0)],PWn),T.gua);S.metti(*spazza(b2,arr([(-.0065,-.004),(.0065,-.004),(.0045,.006),(-.0045,.006)],.002,2),PWn),ner)
        pe=sul(y0+.045,-.018,.012);m=b[5]+PWn*.016;S.metti(*giro([(0,.024),(.012,.024),(.0165,.018),(.0165,-.02)],20,pe,PWn),ner);C=np.array([pe+PWn*.016,pe*.65+m*.35+PWn*.020,pe*.3+m*.7+PWn*.014,m]);S.metti(*spazza(np.array(fitto([tuple(x) for x in C],.03,chiuso=False)),arr([(-.0075,-.004),(.0075,-.004),(.0055,.004),(-.0055,.004)],.002,2),PWn),ner)
    # specchi
    for p in(pa,):
        B((.7640,.7980,1.1720),(.086,.036,.070),pla,.012,4,p=p);C=np.array([(.7620,.805,1.182),(.7600,.830,1.200),(.7550,.858,1.224)]);p.metti(*tubetto(C,[.021,.019,.022],16),pla);B((.7440,.8980,1.3060),(.122,.196,.164),ver,.046,9,Euler((0,-.04,-.06)),p=p);B((.7450,.8980,1.2400),(.112,.182,.040),pla,.018,5,Euler((0,-.04,-.06)),p=p)
        B((.6845,.8930,1.3060),(.012,.176,.144),ner,.005,4,Euler((0,-.04,-.06)),p=p);B((.6782,.8930,1.3060),(.003,.164,.132),T.spe,.0012,2,Euler((0,-.04,-.06)),p=p);B((.7940,.9250,1.2960),(.014,.112,.010),T.ara,.004,3,Euler((0,-.04,-.10)),p=p)
    # brancardo e pedana
    B((.140,.7440,.4050),(1.90,.080,.092),pla,.010,3,sp=True);B((.1450,.8130,.3930),(1.810,.112,.040),sat,.0165,6,sp=True);[B((.1450,.7770+i*.0145,.4145),(1.690,.0085,.0060),T.gua,.0024,2,sp=True) for i in range(6)]
    for x in(-.55,.15,.85): B((x,.755,.385),(.05,.10,.022),pla,.004,2,sp=True)
    # fanali dietro
    B((-2.0520,.6560,.6820),(.044,.262,.164),pla,.008,3,sp=True);B((-2.0720,.6330,.6820),(.030,.188,.148),T.ros,.009,4,sp=True);B((-2.0700,.7560,.6820),(.030,.050,.148),T.ara,.009,4,sp=True);[B((-2.0868,.5530+i*.0200,.6820),(.0016,.0016,.128),T.ros,.0007,1,sp=True) for i in range(9)];B((-2.0872,.6330,.6250),(.003,.150,.030),T.bia,.0014,2,sp=True)
    # paraurti posteriore
    f,sy,tz,s1,t1=paraurti(PIP,SEP,-1);fe=lambda y,z,a,b,r:arr([(sy(y-a),tz(z-b),r),(sy(y+a),tz(z-b),r),(sy(y+a),tz(z+b),r),(sy(y-a),tz(z+b),r)],n=6)
    q=panno(arr([(-s1,0),(s1,0),(s1,t1),(-s1,t1)]),f,[fe(0,.4640,.285,.0740,.020),fe(.581,.4260,.078,.0370,.030),fe(-.581,.4260,.078,.0370,.030)],sp=.030,r=.004,passo=.034,passo_b=.03,seg=-1,w=lambda u,v:(v>.02)&(v<t1-.02)&(np.abs(u)<s1-.01));S.metti(q[0],q[1],ver,q[2]);B((-2.065,0,.4640),(.02,.60,.17),pla,.004,2)
    for y,m in((.581,T.ros),(-.581,T.bia)): V,F=giro([(.0,.012),(.04,.010),(.066,.004),(.070,-.004),(.070,-.02)],48,(0,0,0),(-1,0,0));S.metti(V*(1,1,.46)+np.array([-2.0800,y,.4260]),F,m);V,F=giro([(.084,.006),(.080,.010),(.073,.006),(.071,-.02)],48,(0,0,0),(-1,0,0));S.metti(V*(1,1,.47)+np.array([-2.0800,y,.4260]),F,pla)
    B((-2.1100,0,.5430),(.030,.130,.018),pla,.005,3)
    # ruota di scorta con guscio d'acciaio, cerniere, maniglia, terza luce, tergilunotto
    c=(-2.050,.1196,1.0210);po.metti(*giro([(.300,.010),(.388,.010),(.3985,.022),(.4015,.040),(.4015,.262),(.3990,.274),(.3920,.2830),(.3800,.2870),(.3680,.2868),(.3640,.2845),(.3620,.2800)],96,c,(-1,0,0)),sat);po.metti(*giro([(.3615,.276),(.3590,.2835),(.3540,.2870),(.3400,.2885),(.3340,.2875),(.3300,.2850),(.3260,.2850),(.3215,.2880),(.3100,.2900),(.2000,.2965),(.1000,.2995),(0,.3000)],96,c,(-1,0,0)),ver);stella(po,T,(c[0]-.3040,c[1],c[2]),.0600,-1)
    po.metti(*giro([(.14,.0),(.14,.03),(.12,.05),(0,.05)],32,c,(-1,0,0)),pla)
    for z in(1.1780,.7760):
        po.metti(*giro([(0,.042),(.009,.042),(.0125,.039),(.0125,-.039),(.009,-.042),(0,-.042)],20,(-2.0620,.5300,z),(0,0,1)),ver);B((-2.0560,.4900,z),(.014,.090,.060),ver,.005,3,p=po);B((-2.0540,.5620,z),(.014,.060,.060),ver,.005,3)
    B((-2.0520,-.4300,.9560),(.014,.125,.050),pla,.005,3,p=po);C=np.array([(-2.056,-.385,.956),(-2.078,-.395,.956),(-2.084,-.430,.956),(-2.078,-.465,.956),(-2.056,-.475,.956)]);po.metti(*spazza(np.array(fitto([tuple(x) for x in C],.01,chiuso=False)),arr([(-.010,-.0045),(.010,-.0045),(.010,.0045),(-.010,.0045)],.004,3),(-1,0,0)),cro)
    B((-1.9130,0,1.8060),(.020,.330,.024),T.ros,.006,3,Euler((0,.18,0)),p=po);B((-1.9110,0,1.8060),(.016,.345,.036),ner,.005,3,Euler((0,.18,0)),p=po)
    b=np.array([(XR(z)-.018,y,z) for y,z in zip(np.linspace(.02,-.33,8),np.linspace(1.318,1.306,8))],float);po.metti(*spazza(b,arr([(-.006,-.008),(.006,-.008),(.004,.006),(-.004,.006)],.002,2),(-1,0,0)),ner);po.metti(*giro([(0,.026),(.014,.026),(.018,.020),(.018,-.004)],20,(float(XR(1.262))-.004,.02,1.262),(-1,0,.1)),ner);po.metti(*tubetto(np.array([(XR(1.262)-.026,.02,1.262),(XR(1.29)-.030,-.06,1.288),(XR(1.31)-.026,-.15,1.312)],float),.0055,8),ner)
    q=griglia(lambda y,z:dietro(y,z,-.004),np.linspace(.5285,.7175,5),np.linspace(1.806,1.893,4),seg=-1);S.metti(q[0],q[1],ver,q[2],specchia=True)
    # bordo superiore della coda: visiera del tetto
    C=np.array([(-1.9090,y,1.8860-.010*(abs(y)/.72)**2) for y in np.linspace(-.718,.718,15)]);S.metti(*spazza(C,arr([(-.0125,-.022),(.0125,-.022),(.0125,.004),(-.0125,.009)],.0045,3),(-1,0,0)),ver)
def stella(p,T,c,R,verso=1):
    """stella a tre punte sfaccettata nel suo anello; c = centro, R = raggio esterno dell'anello, guarda ±x"""
    c=np.array(c,float);k=R/.09;a=verso;po=lambda V:V*(a,a,1)+c
    r=.0068*k;ra=R-r;an=np.linspace(0,2*math.pi,14)[:-1];V,F=giro([(ra+r*math.cos(t),r*1.05*math.sin(t)) for t in an],84,(0,0,0),(1,0,0),chiuso=True);p.metti(po(V),F,T.cro)
    V,F=giro([(0,-.0125*k),(ra*.55,-.0135*k),(ra*.92,-.0110*k),(ra,-.0060*k),(ra,-.020*k)],64);p.metti(po(V),F,T.lus)
    v=[];f=[];Rt,rv=ra-.0004*k,.0142*k;ap=(.0125*k,0,0)
    for j in range(3):
        t0=math.pi/2+j*2*math.pi/3;P=lambda q,t,x:(x,q*math.cos(t),q*math.sin(t));i=len(v);v+=[ap,P(Rt,t0,.0032*k),P(rv,t0-math.pi/3,.0050*k),P(rv,t0+math.pi/3,.0050*k),P(Rt,t0,-.006*k),P(rv,t0-math.pi/3,-.006*k),P(rv,t0+math.pi/3,-.006*k)];f+=[(i,i+2,i+1),(i,i+1,i+3),(i+2,i+5,i+4,i+1),(i+1,i+4,i+6,i+3)]
    p.metti(po(np.array(v)),f,T.cro,ang=8)
def faro(S,T,c):
    """faro tondo: tazza verniciata, anello di gomma, ghiera cromata, parabola sfaccettata, proiettore, anello luminoso, cristallo bombato"""
    c=np.array(c,float);an=np.linspace(0,2*math.pi,72,endpoint=False);R=.1130;us=np.array([u_di_y(c[1]+R*math.cos(a)) for a in an]);z=c[2]+R*np.sin(an);x=parafango(us,z)[:,0]
    # tazza che raccorda la lamiera inclinata al faro
    V=[];m=len(an);liv=[0,.3,.65,1]
    for k in liv: xx=(x-.0045)*(1-k)+(c[0]-.030)*k;V+=list(np.stack([xx,c[1]+R*np.cos(an),z],-1))
    F=[(i*m+j,(i+1)*m+j,(i+1)*m+(j+1)%m,i*m+(j+1)%m) for i in range(len(liv)-1) for j in range(m)];S.metti(V,F,T.ver,specchia=True)
    g=lambda P,mt,n=72,ang=38:S.metti(*giro(P,n,c,(1,0,0)),mt,ang=ang,specchia=True)
    g([(.1130,-.030),(.1130,-.012),(.1118,-.0075),(.1095,-.0060),(.1065,-.0070),(.1055,-.012),(.1055,-.030)],T.gua)
    g([(.1060,-.030),(.1060,-.004),(.1050,.0010),(.1025,.0040),(.0990,.0048),(.0962,.0030),(.0945,-.0010),(.0935,-.006),(.0930,-.014)],T.cro)
    g([(.0950,.0002),(.0890,.0068),(.0800,.0125),(.0680,.0172),(.0520,.0213),(.0340,.0240),(.0160,.0253),(0,.0257)],T.lam)
    # parabola: petali sfaccettati, piu' anelli
    rr=[.0930,.0840,.0745,.0650,.0560,.0480];xx=[-.0110,-.0235,-.0345,-.0440,-.0515,-.0570];n=30;v=[];f=[]
    for i in range(5):
        for j in range(n):
            a0,a1=2*math.pi*(j+(i%2)*.5)/n,2*math.pi*(j+1+(i%2)*.5)/n;q=len(v);am=(a0+a1)/2
            for r_,x_ in((rr[i],xx[i]),(rr[i+1],xx[i+1])):
                for a in(a0,am,a1): d=.0022 if a==am else 0;v.append((x_-d,r_*math.cos(a),r_*math.sin(a)))
            f+=[(q,q+3,q+4,q+1),(q+1,q+4,q+5,q+2)]
    S.metti(np.array(v)+c,f,T.cro,ang=40,specchia=True)
    # anello luminoso su guida nera
    g([(.0868,-.024),(.0868,-.0150),(.0855,-.0125),(.0835,-.0120),(.0825,-.0135),(.0820,-.024)],T.lus);r0,rt=.0787,.0036;g([(r0+rt*math.cos(t),-.0130+rt*math.sin(t)) for t in np.linspace(0,2*math.pi,13)],T.anello,96);g([(.0750,-.030),(.0750,-.0165),(.0738,-.0150),(.0722,-.0150),(.0710,-.0165),(.0705,-.034)],T.cro)
    # proiettore
    g([(.0480,-.0570),(.0470,-.0360),(.0455,-.0325),(.0425,-.0315),(.0400,-.0330),(.0390,-.0365),(.0385,-.050)],T.cro);g([(.0388,-.0400),(.0360,-.0365),(.0345,-.0365),(.0340,-.048)],T.lus)
    g([(.0345,-.0400),(.0320,-.0300),(.0270,-.0215),(.0200,-.0155),(.0110,-.0120),(0,-.0110)],T.lam);g([(.0338,-.0445),(.0300,-.0430),(.0160,-.0415),(0,-.0410)],T.lente)
    for a in(.5,2.6,4.7): q=scat((c[0]-.0185,c[1]+.0600*math.cos(a),c[2]+.0600*math.sin(a)),(.010,.0045,.0045),.002,2);S.metti(q[0],q[1],T.lus,q[2],specchia=True)
# ---------------------------------------------------------------- ruote, sotto, interni
RP=.3876
def ruota(T):
    """ruota 275/50 R20: asse Y, fuori = +y, centro nell'origine. Ritorna (gira, ferma)"""
    G=Pz("ruota");np_=54;ns=8;N=np_*ns;an=2*math.pi*np.arange(N)/N
    # battistrada e fianchi: maglia angolo × profilo, tasselli veri
    yb=[];[yb.extend(q) for q in ((-.1080,-.0990,-.0860),(-.0720,-.0600,-.0530),(-.0510,-.0435,-.0415),(-.0300,-.0180,-.0070),(-.0045,.0045),(.0070,.0180,.0300),(.0415,.0435,.0510),(.0530,.0600,.0720),(.0860,.0990,.1080))];yb=np.array(yb)
    sol=lambda y:((np.abs(np.abs(y)-.0473)<.0040)|(np.abs(y)<.0050)).astype(float);ph=(an*np_/(2*math.pi))[:,None];Y=np.broadcast_to(yb,(N,len(yb)));obl=.42*np.sin(np.clip(np.abs(Y)/.108,0,1)*2.2)*np.sign(Y);q=(ph+obl)%1;sp=np.abs(Y)>.051;tag=np.where(sp,q<.24,((q+.5)%1<.14)&(np.abs(Y)>.012))
    dep=np.maximum(sol(Y)*.0082,np.where(tag,np.where(sp,.0078,.0048),0));R=RP-.0042*(np.abs(Y)/.108)**2.6-dep
    fi=[(.1165,RP-.0125),(.1225,RP-.0225),(.1270,RP-.0360),(.1298,RP-.0530),(.1306,RP-.0680),(.1298,RP-.0810),(.1286,RP-.0835),(.1294,RP-.0870),(.1270,RP-.0960),(.1235,RP-.1030),(.1245,RP-.1080),(.1215,RP-.1140),(.1150,RP-.1185),(.1080,RP-.1200)]
    sx=np.array([(-y,r) for y,r in fi[::-1]]);dx=np.array(fi);PY=np.concatenate([np.broadcast_to(sx[:,0],(N,len(sx))),Y,np.broadcast_to(dx[:,0],(N,len(dx)))],1);PR=np.concatenate([np.broadcast_to(sx[:,1],(N,len(sx))),R,np.broadcast_to(dx[:,1],(N,len(dx)))],1)
    k0=len(sx);inc=np.where(q[:,-1]<.24,.0045,0);PR=PR.copy();PR[:,k0+len(yb)]-=inc;PR[:,k0-1]-=np.where(q[:,0]<.24,.0045,0);m=PY.shape[1];V=np.stack([PR*np.sin(an)[:,None],PY,PR*np.cos(an)[:,None]],-1).reshape(-1,3);F=[(i*m+j,i*m+j+1,((i+1)%N)*m+j+1,((i+1)%N)*m+j) for i in range(N) for j in range(m-1)];G.metti(V,F,T.gom,ang=34)
    asse=(0,1,0);g=lambda P,mt,n=96,ang=38,p=G,c=(0,0,0):p.metti(*giro(P,n,c,asse),mt,ang=ang)
    # canale e bordo del cerchio
    g([(.2500,-.112),(.2700,-.1165),(.2715,-.112),(.262,-.105),(.2480,-.085),(.2360,-.03),(.2360,.030),(.2440,.070),(.2500,.0960),(.2535,.1060),(.2580,.1130),(.2630,.1165),(.2680,.1172),(.2712,.1150),(.2718,.1110),(.2690,.1040)],T.cer);g([(.2475,.072),(.2425,.066),(.2410,.055)],T.cers)
    # cinque razze doppie, concave
    kk=np.linspace(0,1,15)
    for j in range(5):
        for lato_ in(-1,1):
            S=[]
            for u in kk:
                r=.040+.2115*u;ph0=j*2*math.pi/5+lato_*(.330-.300*u+.115*u*u+.05*u**3)*(1.0);w=.0165-.0050*math.sin(math.pi*min(1,u*1.05))+.0045*u**3;yf=.0640+.0060*u+.0390*u**2.4;yi=yf-(.044-.014*u);e=np.array([math.sin(ph0),0,math.cos(ph0)]);tg=np.array([math.cos(ph0),0,-math.sin(ph0)]);c=e*r
                sez=[(-w*1.10,yi),(w*1.10,yi),(w*1.12,yf-.016),(w*1.04,yf-.0060),(w*.88,yf-.0018),(w*.62,yf),(w*.12,yf-.0016),(-w*.12,yf-.0016),(-w*.62,yf),(-w*.88,yf-.0018),(-w*1.04,yf-.0060),(-w*1.12,yf-.016)];S.append([c+tg*a+np.array([0,b,0]) for a,b in sez])
            G.metti(*(lambda q:(q[0],[f[::-1] for f in q[1]]))(loft(S)),T.cer,ang=42)
    g([(.086,.018),(.0865,.050),(.0840,.0600),(.0780,.0655),(.0560,.0680),(.0440,.0690),(.0400,.0675),(.0390,.0600)],T.cer);g([(.0385,.055),(.0385,.0665),(.0370,.0690),(.0340,.0705),(.0315,.0700),(.0300,.0690),(0,.0705)],T.cers,64)
    q=Pz("st");stella(q,T,(0,0,0),.0265);G.unisci(q,Matrix.Translation((0,.0735,0))@Matrix.Rotation(math.pi/2,4,"Z"))
    for j in range(5):
        a=(j+.5)*2*math.pi/5;c=(.0600*math.sin(a),0,.0600*math.cos(a));g([(.0125,.0685),(.0118,.0660),(.0112,.0560),(0,.0560)],T.buio,24,38,G,c);g([(.0100,.050),(.0100,.0655),(.0085,.0675),(.0060,.0675),(.0052,.0640),(0,.0640)],T.cro,6,20,G,c)
    a=math.pi/5;c=(.2380*math.sin(a),.0,.2380*math.cos(a));G.metti(*tubetto(np.array([(c[0],.060,c[2]),(c[0]*.975,.082,c[2]*.975),(c[0]*.955,.098,c[2]*.955)]),[.0042,.0040,.0032],10),T.gua)
    # disco forato e campana
    g([(.0840,.010),(.0840,.0330),(.0860,.0340),(.1830,.0340),(.1845,.0325),(.1845,.0265),(.1780,.0255),(.1780,.0145),(.1845,.0135),(.1845,.0060),(.1000,.0050)],T.dis);g([(.0838,.0600),(.0838,.030)],T.cers)
    for i in range(60): rr=(.1020,.1220,.1420,.1620,.1540)[i%5];a=2*math.pi*i/60+.03*(i%5);G.metti(*giro([(.0034,.0343),(0,.0343)],8,(rr*math.sin(a),0,rr*math.cos(a)),asse),T.buio)
    # pinza (ferma): arco sul disco, dietro il mozzo
    H=Pz("pinza");aa=np.linspace(math.radians(-128),math.radians(-62),16);C=np.stack([.1560*np.sin(aa),0*aa,.1560*np.cos(aa)],-1);C[:,1]=.0215;H.metti(*spazza(C,arr([(-.040,-.030),(.040,-.030),(.040,.0265),(.030,.0360),(-.030,.0360),(-.040,.0265)],.007,4),asse),T.pin);[H.metti(*giro([(0,.0400),(.0110,.0400),(.0135,.0380),(.0135,.030)],24,(.156*math.sin(a),.0215,.156*math.cos(a)),asse),T.sat) for a in(math.radians(-112),math.radians(-78))];H.metti(*giro([(0,-.10),(.075,-.10),(.080,.004),(.0,.004)],32,(0,0,0),asse),T.pla)
    return G,H
def sotto(T,D):
    S=D["fisso"];pla=T.pla;bu=T.buio
    def B(c,s,m,r=.004,n=2,rot=None,sp=False): q=scat(c,s,r,n,rot);S.metti(q[0],q[1],m,q[2],specchia=sp)
    for x in(1.5624,-1.2872): S.metti(*giro([(.462,.795),(.462,.500),(.20,.500)],40,(x,0,.3876),(0,1,0),da=-1.95,a=1.95),T.gua,specchia=True)
    B((.05,0,.505),(4.10,.98,.05),bu);B((1.55,0,.72),(1.22,.96,.44),bu);B((-1.45,0,.56),(1.10,1.00,.06),bu);B((.08,.690,.4850),(1.85,.13,.075),bu,sp=True);B((-1.98,0,.52),(.14,1.45,.16),bu);B((2.12,.62,.55),(.12,.30,.10),bu,sp=True)
    B((.0,.430,.415),(4.05,.075,.115),pla,.012,3,sp=True)
    for x,k in((1.5624,.20),(-1.2872,0.)):
        S.metti(*tubetto(np.array([(x,-.62,.3876),(x,.62,.3876)]),.045,18),pla);q=giro([(0,.13),(.05,.125),(.10,.09),(.125,.04),(.130,0),(.125,-.05),(.09,-.10),(.04,-.125),(0,-.13)],24,(x,k,.3876),(1,0,0));S.metti(*q,pla)
        for y in(-.50,.50): t=np.linspace(0,1,90);S.metti(*tubetto(np.stack([x+.058*np.cos(t*34),y+.058*np.sin(t*34),.44+t*.27],-1),.0068,7),T.gua);S.metti(*tubetto(np.array([(x-.13,y*1.02,.36),(x-.10,y*1.0,.74)]),[.024,.024],14),T.sat)
    C=np.array([(.2,.24,.40),(-.9,.30,.42),(-1.7,.46,.45),(-1.95,.48,.375),(-2.075,.48,.352)]);S.metti(*tubetto(np.array(fitto([tuple(c) for c in C],.08,chiuso=False)),.030,16),T.sat);S.metti(*giro([(.030,.0),(.034,.0),(.0355,.10),(.0345,.105),(.0315,.105),(.030,.09)],28,(-2.000,.48,.352),(-1,0,-.04)),T.cro);B((-1.55,.40,.41),(.55,.24,.17),pla,.05,5)
def interni(T,D):
    S=D["fisso"];pe,nt,cr,ner=T.pel,T.int,T.sat,T.lus
    def B(c,s,m,r=.004,n=3,rot=None,sp=False,p=S): q=scat(c,s,r,n,rot);p.metti(q[0],q[1],m,q[2],specchia=sp)
    ry=lambda a:Euler((0,a,0));rx=lambda a:Euler((a,0,0))
    def estr(P,y0,y1,m,r=.012,k=2): Q=[(-x,z) for x,z in arr([(a,b,r) for a,b in P],n=5)];Q=Q if _area(Q)>0 else Q[::-1];S.metti(*spazza(np.array([(0,y,0) for y in np.linspace(y0,y1,k)]),Q,(0,0,1)),m)
    # rivestimenti: interno porte e montanti, cielo, pavimento
    for n,co,ve in(("porta_a",porta_ant,vetro_ant),("porta_p",porta_post,vetro_post)): q=panno([(x,z) for x,z in co()],lato_dentro(.026),[ve(.0055)],sp=0,r=0,passo=.14,seg=1);D[n].metti(q[0],q[1],nt,q[2])
    q=panno([(-.985,.62),(-.985,1.12),(-.945,1.806),(-1.880,1.806),(-1.965,1.20),(-1.99,.62)],lato_dentro(.030),[vetro_quarto(.0055)],sp=0,r=0,passo=.14,seg=1);S.metti(q[0],q[1],nt,q[2],specchia=True)
    q=griglia(lambda x,y:tetto(x,y)*(1,1,1)-np.array([0,0,.045]),np.linspace(-1.87,.475,14),np.linspace(-.705,.705,15),seg=-1);S.metti(q[0],q[1],T.cie,q[2]);B((-.45,0,.565),(2.75,1.44,.06),nt,.01);B((-1.46,0,.80),(1.05,1.18,.02),nt,.004)
    ho=arr([(-.430,1.2930,.045),(.430,1.2930,.045),(.430,1.7150,.045),(-.430,1.7150,.045)],n=6);q=panno([(-.52,.60),(.52,.60),(.52,1.86),(-.52,1.86)],lambda y,z:dietro(y,z,.030),[ho],sp=0,r=0,passo=.16,seg=1);D["portellone"].metti(q[0],q[1],nt,q[2])
    for y in(-1,1): q=griglia(lambda y_,z:dietro(y_,z,.034),np.linspace(.50*y,.70*y,3),np.linspace(.62,1.86,8),seg=1 if y>0 else -1);S.metti(q[0],q[1],nt,q[2])
    # plancia
    estr([(.865,.78),(.865,1.190),(.800,1.2120),(.660,1.2040),(.590,1.1800),(.5560,1.1420),(.5600,1.0650),(.6050,.9900),(.6250,.8600),(.7000,.7800)],-.712,.712,nt,.022,3);estr([(.5520,1.1550),(.5480,1.1350),(.5470,1.0920),(.5560,1.0760),(.58,1.08),(.58,1.15)],-.690,-.150,T.rad,.004);estr([(.5520,1.1550),(.5480,1.1350),(.5470,1.0920),(.5560,1.0760),(.58,1.08),(.58,1.15)],.610,.690,T.rad,.004)
    for z in(1.0725,1.1590): S.metti(*tubetto(np.array([(.5515,-.692,z),(.5515,-.150,z)]),.0022,8),T.cro)
    estr([(.735,1.190),(.735,1.2550),(.660,1.2820),(.5650,1.2790),(.5420,1.2660),(.5560,1.2560),(.6200,1.2450),(.6350,1.1700),(.700,1.170)],.205,.590,nt,.010,3);B((.6200,.398,1.2020),(.030,.360,.100),ner,.012,4,ry(-.18))
    for y,m in((.310,1.),(.486,1.)):
        c=np.array([.6020,y,1.2030]);d=(-.984,0,.178);S.metti(*giro([(.0475,-.004),(.0500,.0),(.0490,.0045),(.0455,.0050),(.0445,.0)],56,c,d),T.cro);S.metti(*giro([(.0450,-.0008),(0,-.0008)],48,c,d),T.qua)
        e1=np.array([0,1.,0]);e2=np.array([.178,0,.984])
        for i in range(31): a=math.radians(-130+260*i/30);l=.0085 if i%5==0 else .0045;w=e1*(-math.sin(a))+e2*math.cos(a);S.metti(*tubetto(np.array([c+w*(.0425-l)+np.array(d)*.0004,c+w*.0425+np.array(d)*.0004]),.00075 if i%5 else .0012,4),T.str)
        a=math.radians(-62 if y<.4 else -95);w=e1*(-math.sin(a))+e2*math.cos(a);S.metti(*tubetto(np.array([c+np.array(d)*.0030-w*.008,c+w*.036+np.array(d)*.0030]),[.0018,.0007],6),T.lan);S.metti(*giro([(0,.006),(.005,.006),(.0065,.004),(.0065,0)],20,c,d),ner)
    B((.6085,.398,1.2030),(.004,.060,.062),T.str2,.003,2,ry(-.18))
    # consolle centrale con schermo, bocchette, manopole
    estr([(.600,.80),(.600,1.170),(.5500,1.1780),(.5320,1.1650),(.5360,1.0700),(.5500,.9500),(.5200,.8300),(.5400,.80)],-.135,.135,nt,.012);B((.5330,0,1.1150),(.010,.186,.104),ner,.006,4,ry(.05));B((.5272,0,1.1150),(.002,.164,.084),T.scr,.001,1,ry(.05))
    for y in(-.066,.066): B((.5420,y,1.1960),(.030,.118,.036),ner,.010,4,ry(-.25));[B((.5262,y,1.1880+i*.0085),(.006,.104,.0022),cr,.001,1,ry(-.25)) for i in range(3)]
    for i in range(3): B((.5405,0,1.0420-i*.026),(.010,.190,.020),ner,.004,3,ry(-.08));[B((.5345,-.076+j*.0305,1.0420-i*.026),(.004,.0245,.0145),nt,.002,2,ry(-.08)) for j in range(6)]
    for y in(-.078,.078): S.metti(*giro([(0,.022),(.0135,.022),(.0165,.019),(.0175,.004),(.0185,.0)],28,(.5440,y,.9450),(-1,0,.08)),cr)
    B((.150,0,.715),(.86,.205,.27),nt,.030,5);B((.300,0,.8530),(.34,.168,.010),T.rad,.004,3);B((-.215,0,.8700),(.340,.180,.080),pe,.032,6)
    S.metti(*giro([(.036,0),(.030,.016),(.016,.040),(.010,.055)],28,(.300,.028,.857),(0,0,1)),pe);S.metti(*tubetto(np.array([(.300,.028,.90),(.293,.028,.955)]),[.0065,.0060],12),T.cro);B((.291,.028,.972),(.042,.040,.052),ner,.018,6)
    for y in(-.035,-.058): S.metti(*tubetto(np.array([(.41,y,.862),(.40,y,.895)]),[.004,.004],8),T.cro);S.metti(*giro([(0,.013),(.008,.011),(.0115,.0),(.008,-.011),(0,-.013)],16,(.398,y,.903),(0,0,1)),ner)
    # maniglione del passeggero
    C=np.array(fitto([(.575,-.235,1.172),(.520,-.245,1.186),(.505,-.270,1.190),(.505,-.560,1.190),(.520,-.585,1.186),(.575,-.595,1.172)],.02,chiuso=False));S.metti(*tubetto(C,.0135,14),pe);[S.metti(*giro([(.0148,-.010),(.0155,-.006),(.0155,.006),(.0148,.010)],20,(.505,y,1.190),(0,1,0)),T.cro) for y in(-.285,-.545)]
    # volante a quattro razze
    c=np.array([.4080,.398,1.2000]);n=np.array([-.829,0,.559]);up=np.array([.559,0,.829]);M=Matrix(((n[0],0,up[0],c[0]),(0,-1,0,c[1]),(n[2],0,up[2],c[2]),(0,0,0,1)));W=Pz("vol");W.metti(*giro([(.1870+.0160*math.cos(t)*(1.0),.0160*math.sin(t)*.92) for t in np.linspace(0,2*math.pi,17)[:-1]],72,(0,0,0),(1,0,0),chiuso=True),pe)
    for a0,a1 in((62,118),(242,298)): pass
    for a in(12,-32,168,212): w=math.radians(a);d=np.array([0,math.cos(w),math.sin(w)]);C=np.array([d*.055+(-.016,0,0),d*.105+(-.020,0,0),d*.150+(-.012,0,0),d*.180+(-.002,0,0)]);W.metti(*spazza(np.array(fitto([tuple(x) for x in C],.02,chiuso=False)),arr([(-.013,-.006),(.013,-.006),(.013,.006),(-.013,.006)],.004,3),(1,0,0)),cr if a in(12,168) else nt)
    q=scat((-.006,0,-.006),(.050,.146,.128),.024,7);W.metti(q[0],q[1],nt,q[2]);q=scat((-.004,0,-.052),(.044,.110,.060),.020,5);W.metti(q[0],q[1],nt,q[2]);t=Pz("s");stella(t,T,(0,0,0),.0300);W.unisci(t,Matrix.Translation((.0205,0,.004)))
    for y in(-.062,.062): q=scat((.016,y,.024),(.008,.022,.044),.003,3);W.metti(q[0],q[1],ner,q[2])
    S.unisci(W,M);S.metti(*tubetto(np.array([c-n*.02,(.62,.398,1.055)]),[.042,.050],18),nt);[B((.470,.398+k*.105,1.185),(.016,.150,.018),nt,.006,3,Euler((k*.10,-.3,0))) for k in(-1,1)]
    # sedili di pelle
    def sedile(x,y,la,dietro_=False):
        k=.108 if not dietro_ else 0;B((x,y,.800),(.500,la,.155),pe,.058,8,ry(-.07));a=.235;B((x-.300,y,1.120),(.130,la-.01,.640),pe,.055,8,ry(-a))
        for s in(-1,1): B((x+.01,y+s*(la/2-.038),.838),(.470,.088,.140),pe,.040,7,ry(-.09));B((x-.262,y+s*(la/2-.036),1.080),(.150,.086,.500),pe,.040,7,ry(-a))
        for i in range(4): B((x+.150-i*.105,y,.8800-i*.0078),(.094,la-.185,.022),pe,.010,4,ry(-.07));B((x-.2120-i*.0275,y,.985+i*.112),(.022,la-.180,.100),pe,.0100,4,ry(-a))
        for y2 in([y] if la<.6 else [y-.40,y,y+.40]): B((x-.4060,y2,1.5400),(.092,.262,.170),pe,.044,8,ry(-.16));[S.metti(*tubetto(np.array([(x-.392,y2+q,1.40),(x-.405,y2+q,1.50)]),.0062,8),T.cro) for q in(-.055,.055)]
    sedile(.010,.398,.470);sedile(.010,-.398,.470);sedile(-.860,0,1.260,True);[B((.02,y,.660),(.46,.38,.13),nt,.01) for y in(-.398,.398)]
    # pannelli porta
    for n,x0,x1 in(("porta_a",-.115,.845),("porta_p",-.850,-.165)):
        p=D[n];xm,l=(x0+x1)/2,x1-x0;B((xm,.7480,.830),(l,.026,.700),pe,.010,3,p=p);B((xm,.7300,1.1560),(l,.050,.062),nt,.022,5,p=p);B((xm-.02,.7080,.9400),(l*.62,.074,.070),pe,.028,6,p=p);B((xm,.7345,1.0600),(l*.86,.012,.060),T.rad,.004,3,p=p);B((xm+.20*l,.7250,1.0620),(.110,.016,.024),T.cro,.007,4,p=p);B((xm,.7330,.620),(l*.74,.030,.150),nt,.014,4,p=p);p.metti(*giro([(0,.004),(.070,.004),(.078,.0)],36,(xm+.26*l,.7345,.700),(0,-1,0)),nt)
    # specchietto, alette parasole, maniglie sul tetto
    B((.4550,.0,1.7250),(.026,.238,.066),ner,.012,5,ry(.10));B((.4405,.0,1.7235),(.002,.222,.052),T.spe,.0008,1,ry(.10));S.metti(*tubetto(np.array([(.470,0,1.735),(.505,0,1.790)]),.008,10),ner);[B((.3850,y,1.8120),(.150,.340,.018),T.cie,.007,3,ry(.20)) for y in(-.36,.36)]
    for x in(.05,-.75): C=np.array(fitto([(x-.09,.690,1.735),(x-.08,.665,1.722),(x+.08,.665,1.722),(x+.09,.690,1.735)],.02,chiuso=False));S.metti(*tubetto(C,.009,10),nt,specchia=True)
# ---------------------------------------------------------------- montaggio
PARTI=("corpo","finiture","sotto","interni")
class _Nomi:
    """al posto dei materiali mette il loro nome: cosi' la geometria si archivia"""
    def __getattr__(s,k):
        if k.startswith("__"): raise AttributeError(k)
        return k
def geometria():
    """tutta la Classe G come matrici pronte (archiviata: la seconda volta carica in un attimo)"""
    import pickle
    q=os.path.dirname(os.path.abspath(__file__));f=q+"/set_auto_g.cache";k=[os.path.getmtime(q+"/"+x) for x in("set_auto_g.py","set_auto_geo.py")]
    try:
        with open(f,"rb") as h: d=pickle.load(h)
        if d["k"]==k: return d["g"]
    except Exception: pass
    T=_Nomi();D={};[globals()[x](T,D) for x in PARTI];a,b=ruota(T);D["ruota"],D["pinza"]=a,b;g={n:p.piatto() for n,p in D.items() if isinstance(p,Pz)}
    with open(f+f".{os.getpid()}","wb") as h: pickle.dump(dict(k=k,g=g),h,4)
    os.replace(f+f".{os.getpid()}",f);return g
def _parole_giro(txt,r,y,mis,a0,verso,passo=1.0):
    """lettere in rilievo sul fianco della gomma; verso=+1 fianco verso +y, -1 verso -y"""
    f=bpy.data.fonts.load(f"{A}/inter700.ttf",check_existing=True);V=[];F=[];a=a0
    for ch in txt:
        if ch==" ": a+=mis*.42/r;continue
        c=bpy.data.curves.new("x","FONT");c.body=ch;c.font=f;c.size=mis;c.extrude=.0006;c.resolution_u=3;c.align_x="CENTER";o=bpy.data.objects.new("x",c);bpy.context.scene.collection.objects.link(o);bpy.context.view_layer.update();me=bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()));w=max((v.co.x for v in me.vertices),default=0)-min((v.co.x for v in me.vertices),default=0);a+=(w/2+mis*.05*passo)/r
        an=-a*verso;u=np.array([math.sin(an),0,math.cos(an)]);n=np.array([0,verso,0.]);d=np.cross(u,n);k=len(V)
        for v in me.vertices: p=u*(r+v.co.y)+d*v.co.x+n*(v.co.z);V.append((p[0],y*verso+p[1],p[2]))
        F+=[tuple(k+i for i in q.vertices) for q in me.polygons];a+=(w/2+mis*.05*passo)/r;bpy.data.objects.remove(o);bpy.data.curves.remove(c);bpy.data.meshes.remove(me)
    me=bpy.data.meshes.new("scritte_gomma");me.from_pydata(V,[],F);me.update();return me
def monta_g(T,nome):
    """costruisce tutto e ritorna (P vuoto padre, oggetti per nome, raccolta)"""
    t0=time.time();col=bpy.data.collections.new(nome);bpy.context.scene.collection.children.link(col);P=vuoto(nome,col=col)
    T.gua=plastica(nome+"_guarnizioni",(.008,.008,.0085),.55,.4);T.cie=plastica(nome+"_cielo",(.23,.225,.215),.9,.5,500);T.rad=mat(nome+"_radica",(.012,.011,.011),.10,0,1);T.qua=mat(nome+"_quadrante",(.004,.004,.005),.35);T.str=emis(nome+"_tacche",(.80,.90,1),.55);T.str2=emis(nome+"_display",(.30,.55,1),.22);T.lan=emis(nome+"_lancetta",(1,.10,.04),.7);T.scr=emis(nome+"_schermo",(.05,.14,.42),.55)
    T.anello=mat(nome+"_anello",(.72,.75,.80),.16,0,1,(.84,.92,1),0);O={};GE={k:dict(v,mat=[getattr(T,m) for m in v["mat"]]) for k,v in geometria().items()}
    for k,d in GE.items():
        if k in("ruota","pinza"): continue
        if k in("porta_a","porta_p"):
            c=(.889,.792,.0) if k=="porta_a" else (-.1415,.792,0)
            for s in(0,1): O[k+"_"+"sd"[s]]=posa(d,f"{nome}_{k}_{'sd'[s]}",P,col,(c[0],c[1]*(1-2*s),0),bool(s))
        else: O[k]=posa(d,f"{nome}_{k}",P,col,{"cofano":(.945,0,1.19),"portellone":(-2.05,.53,0)}.get(k,(0,0,0)))
    me={s:_parole_giro("SKOVO  275/50 R20 113V   SKOVO  GRAND SPORT   ",.3135,.1296,.0185,0,s) for s in(-1,1)}
    for m in me.values(): m.materials.append(T.gom)
    ru=[];st=[];dati={}
    for x,k in((1.5624,"a"),(-1.2872,"p")):
        for s in(-1,1):          # destra (y<0) e poi sinistra
            q=vuoto(f"{nome}_sterzo_{k}{'d' if s<0 else 's'}",(x,s*.7390,.3876),col=col);q.parent=P;g=vuoto(f"{nome}_giro_{k}{'d' if s<0 else 's'}",col=col);g.parent=q
            for n,pa in(("ruota",g),("pinza",q)):
                if (n,s) in dati: o=bpy.data.objects.new(f"{nome}_{n}",dati[n,s]);link(o,col);o.parent=pa
                else: o=posa(GE[n],f"{nome}_{n}",pa,col,(0,0,0),s<0);dati[n,s]=o.data
                if n=="pinza" and k=="p": o.scale=(1,1,1)
                O[f"{n}_{k}{'d' if s<0 else 's'}"]=o
            o=bpy.data.objects.new(f"{nome}_scritte",me[s]);link(o,col);o.parent=g;ru.append(g);st.append(q) if k=="a" else None
    b=figlio(scritta(nome+"_sigla","G 500",.064,T.cro,700,est=.0022,bis=.0010,sp=1.04,col=col),P);b.rotation_quaternion=Euler((math.pi/2,0,-math.pi/2)).to_quaternion();b.location=(float(XR(.84))-.0058,-.415,.8400)
    print("CLASSE G",round(time.time()-t0,1),"s",sum(len(o.data.polygons) for o in O.values()),"facce",flush=True);return P,O,ru,st,col
