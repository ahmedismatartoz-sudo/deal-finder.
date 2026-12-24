"""volo2.py · curve della TELECAMERA 2 (s06 s07 s08 s11). Solo numpy, niente bpy: lo stesso volo gira in Blender, nelle prove veloci e nel montaggio.
La telecamera e' un braccio: perno (punto della scena) + larghezza inquadrata nel perno + azimut/elevazione + lente. Ogni parametro e' una somma di spinte a gamma:
parte svelta, si posa con una coda morbida, continua fino all'accelerazione (nessuno scatto possibile), mai ferma. Spinte che si accavallano = curve larghe.
Lo sguardo parte un filo prima del corpo (inerzia), il corpo si inclina seguendo la velocita' laterale, la mano respira di pochi pixel."""
import math
import numpy as np
X,Z=5.7,.745
V=lambda *a:np.array(a,float)
def R3(rx,ry,rz):
    cx,sx,cy,sy,cz,sz=math.cos(rx),math.sin(rx),math.cos(ry),math.sin(ry),math.cos(rz),math.sin(rz)
    return np.array([[cz,-sz,0],[sz,cz,0],[0,0,1.]])@np.array([[cy,0,sy],[0,1.,0],[-sy,0,cy]])@np.array([[1.,0,0],[0,cx,-sx],[0,sx,cx]])
# schermi del set (misure di src/set_scrivania.py): centro, rotazione, larghezza, altezza, pixel della pagina, sporgenza
def _s(c,r,w,h,pw,ph,su=.0005): return dict(c=V(*c),R=R3(*r),r=r,w=w,h=h,pw=pw,ph=ph,su=su)
SCH=dict(monitor=_s((X-.10,.02,Z+.3215),(0,-.05,.06),.735,.413,1920,1080,.0016),telefono=_s((X+.36,-.205,Z+.098),(0,-.30,.22),.0687,.1522,720,1580),tablet=_s((X+.33,.42,Z+.115),(0,-.45,-.30),.171,.228,1080,1440))
for _i in range(1,6): SCH[f"telefono{_i}"]=_s((X+.43+.012*(_i-3)**2,.02+.118*(_i-3),Z+.098),(0,-.30,-.10*(_i-3)),.0687,.1522,720,1580)
SFERA=V(X+.06,.02,Z+.71)
def punto(n,px,py,fuori=0.):
    """pixel della pagina -> punto nella scena"""
    s=SCH[n];return s["c"]+s["R"]@V(s["su"]+fuori,(px/s["pw"]-.5)*s["w"],(.5-py/s["ph"])*s["h"])
pm=lambda x,y,f=0.:punto("monitor",x,y,f)
pt=lambda i,x=360,y=700,f=0.:punto(f"telefono{i}" if i else "telefono",x,y,f)
pb=lambda x,y,f=0.:punto("tablet",x,y,f)
lm=lambda n:n*.735/1920                                      # pixel del monitor -> metri
# ---- forme del tempo (x=1: arrivato al 98%)
def g3(x):  x=max(0.,x)*7.52;return 1-math.exp(-x)*(1+x+x*x/2)                       # parte svelta, coda lunga
def g4(x):  x=max(0.,x)*9.1;return 1-math.exp(-x)*(1+x+x*x/2+x**3/6)                 # partenza piu' rotonda
def mj(x):  x=min(1.,max(0.,x));return x**3*(10-15*x+6*x*x)                          # simmetrica
def ml(x):                                                                           # come g4 ma passa di un soffio e torna: micro-rimbalzo controllato
    x=max(0.,x)*6.6;z=.80;q=math.sqrt(1-z*z);return (1-math.exp(-z*x)*(math.cos(q*x)+z/q*math.sin(q*x)))*g3(x/6.6*2.2)
FORME=dict(g=g3,G=g4,m=mj,b=ml)
def canale(K,t,ant=0.,k=1.):
    v=np.asarray(K[0][2],float);pr=v
    for a,d,q,f in K[1:]: q=np.asarray(q,float);v=v+(q-pr)*FORME[f]((t-a+ant)/(d*k));pr=q
    return v
PAR=("p","larg","az","el","rol","mm","f","fuoco")
class Volo:
    """Volo([(t, durata, dict(p=perno xyz, larg=metri inquadrati in larghezza nel perno, az=gradi 0 davanti + da destra, el=gradi, rol, mm, f, fuoco=punto a fuoco), forma), …]); la prima riga e' la partenza. Chi manca resta com'e'."""
    def __init__(s,righe,da,a,respiro=1.,seme=0.,inclina=1.):
        s.DA,s.A,s.respiro,s.seme,s.inclina=da,a,respiro,seme,inclina;s.K={k:[] for k in PAR}
        for r in righe:
            t,d,q=r[:3];fo=r[3] if len(r)>3 else "g"
            for k,v in q.items(): s.K[k].append((t,d,math.log(v) if k in("larg","mm","f") else v,(q.get("forma_"+k) or fo)))
    def grezza(s,t):
        K=s.K;base=canale(K["p"],t);mira=canale(K["p"],t,.05,.88);L=math.exp(float(canale(K["larg"],t)));mm=math.exp(float(canale(K["mm"],t)));az=math.radians(float(canale(K["az"],t,-.02,1.06)));el=math.radians(float(canale(K["el"],t,0,1.04)))
        d=L*mm/20.25;return base+d*V(math.cos(el)*math.cos(az),math.cos(el)*math.sin(az),math.sin(el)),mira,mm,math.exp(float(canale(K["f"],t))),float(canale(K["rol"],t,-.03,1.05)),d
    def __call__(s,t):
        """-> dict: da, verso, de/su/av (destra, su, avanti), mm, f, rollio, fuoco (metri lungo l'asse)"""
        da,a,mm,f,ro,d=s.grezza(t);e=.02;_,a1,*_=s.grezza(t+e);_,a0,*_=s.grezza(t-e);av=a-da;av/=np.linalg.norm(av);de=np.cross(av,V(0,0,1));de/=np.linalg.norm(de)
        ro+=s.inclina*2.0*math.tanh(float(((a1-a0)/(2*e))@de)/max(d,.05)*.55)
        q=s.seme;B=s.respiro;n=lambda x,y,z:(math.sin(t*x+q)+.6*math.sin(t*y+q*1.7+1.1)+.35*math.sin(t*z+q*2.3+.4))/1.95
        da=da+V(n(2.0,3.6,5.9),n(1.7,3.2,5.2),n(2.5,4.1,6.7))*.0034*d*B;a=a+V(n(1.9,3.0,5.6),n(2.2,3.8,6.2),n(1.6,3.4,5.8))*.0040*d*B;ro+=.15*B*n(1.3,2.7,4.7)
        av=a-da;av/=np.linalg.norm(av);de=np.cross(av,V(0,0,1));de/=np.linalg.norm(de);su=np.cross(de,av);c,z=math.cos(math.radians(ro)),math.sin(math.radians(ro))
        return dict(da=da,a=a,verso=a,av=av,de=de*c+su*z,su=su*c-de*z,mm=mm,lente=mm,f=f,rollio=ro,fuoco=max(.03,float((canale(s.K["fuoco"],t,.03)-da)@av)),punto_fuoco=canale(s.K["fuoco"],t,.03))
def proietta(p,P,W=1080,H=1920):
    """punti (n,3) -> (n,3): x, y in pixel (y verso il basso), profondita' in metri"""
    q=np.atleast_2d(P)-p["da"];z=q@p["av"];k=p["mm"]/36*H;return np.stack([W/2+k*(q@p["de"])/z,H/2-k*(q@p["su"])/z,z],1)
