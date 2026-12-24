"""volo_sal.py · agente SALONE · curve di s02, s09, s15. Solo numpy (come volo.py): le usano Blender, le anteprime e il montaggio.
posa("s02",t) -> dict(da,a,su,av,de,lente,f,fuoco,rollio,punto_fuoco,sx,sy)   sx,sy = spostamento ottico (solo s02 all'inizio, per combaciare con la foto)"""
import math,os,sys
import numpy as np
_Q=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _Q+"/rip" not in sys.path: sys.path.append(_Q+"/rip")
V=lambda *a:np.array(a,float)
def mj(x): x=min(1.,max(0.,x));return x**3*(10-15*x+6*x*x)                            # simmetrica
def g3(x): x=max(0.,x)*7.52;return 1-math.exp(-x)*(1+x+x*x/2)                          # parte svelta, coda lunga
def molla(x,z=.72,w=7.6): x=max(0.,x)*w;q=math.sqrt(1-z*z);return (1-math.exp(-z*x)*(math.cos(q*x)+z/q*math.sin(q*x)))*g3(x/w*1.9)
class Traccia:
    """chiavi (t, vettori…): Hermite senza sorpassi, poi ammorbidita nel tempo (sig secondi): velocita' e accelerazione sempre continue"""
    def __init__(s,C,sig=.07,passo=1/240):
        T=np.array([c[0] for c in C],float);Y=np.array([np.concatenate([np.atleast_1d(np.array(v,float)) for v in c[1:]]) for c in C]);d=np.diff(Y,axis=0)/np.diff(T)[:,None];n=len(T);m=np.zeros_like(Y);m[0]=d[0];m[-1]=d[-1]
        for j in range(1,n-1):
            a,b=d[j-1],d[j];h0,h1=T[j]-T[j-1],T[j+1]-T[j];q=(a*h1+b*h0)/(h0+h1);lim=3*np.minimum(np.abs(a),np.abs(b));m[j]=np.where(a*b>0,np.clip(q,-lim,lim),0)
        s.t0=T[0]-.5;g=np.arange(s.t0,T[-1]+.5,passo);i=np.clip(np.searchsorted(T,g)-1,0,n-2);h=np.diff(T)[i];u=(g-T[i])/h;u1=np.clip(u,0,1);H=lambda a,b,c,e:(a[:,None]*Y[i]+b[:,None]*m[i]*h[:,None]+c[:,None]*Y[i+1]+e[:,None]*m[i+1]*h[:,None])
        P=H(2*u1**3-3*u1**2+1,u1**3-2*u1**2+u1,-2*u1**3+3*u1**2,u1**3-u1**2);P+=np.where((u<0)[:,None],(u*h)[:,None]*m[0],0)+np.where((u>1)[:,None],((u-1)*h)[:,None]*m[-1],0)
        r=int(3*sig/passo);k=np.exp(-.5*(np.arange(-r,r+1)*passo/sig)**2);k/=k.sum();W=np.pad(P,((r,r),(0,0)),"reflect",reflect_type="odd");s.P=np.stack([np.convolve(W[:,c],k,"valid") for c in range(P.shape[1])],1);s.p=passo
    def __call__(s,t):
        x=max(0,min(len(s.P)-1.001,(t-s.t0)/s.p));i=int(x);u=x-i;return s.P[i]*(1-u)+s.P[i+1]*u
def mano(t,k=1.): return V(math.sin(t*2.3)*.6+math.sin(t*5.1+1)*.25,math.sin(t*1.9+1)*.6+math.sin(t*4.3)*.25,math.sin(t*2.7+2)*.5+math.sin(t*6.1)*.2)*.005*k
def orienta(da,av,lente,f,ro,pf,sx=0.,sy=0.):
    av=av/np.linalg.norm(av);de=np.cross(av,V(0,0,1));de/=np.linalg.norm(de);su=np.cross(de,av);c,q=math.cos(math.radians(ro)),math.sin(math.radians(ro))
    return dict(da=da,a=da+av,av=av,de=de*c+su*q,su=su*c-de*q,lente=lente,mm=lente,f=f,rollio=ro,punto_fuoco=pf,fuoco=max(.02,float((pf-da)@av)),sx=sx,sy=sy)
def mia(TR,t,mosso=1.):
    v=TR(t);da=v[:3]+mano(t,mosso);n=len(v);return orienta(da,v[3:6]-da,float(v[6]),max(.7,float(v[7])),float(v[8]),v[9:12] if n>=12 else v[3:6],float(v[12]) if n>=14 else 0.,float(v[13]) if n>=14 else 0.)
def mesc(a,b,u):
    if u<=0: return a
    if u>=1: return b
    g=lambda x,y:math.exp(math.log(x)*(1-u)+math.log(y)*u);h=lambda k:a[k]*(1-u)+b[k]*u;pa=a.get("punto_fuoco",a["da"]+a["av"]*a["fuoco"]);pb=b.get("punto_fuoco",b["da"]+b["av"]*b["fuoco"])
    return orienta(h("da"),h("av"),g(a["lente"],b["lente"]),g(a["f"],b["f"]),h("rollio"),pa*(1-u)+pb*u,a.get("sx",0)*(1-u)+b.get("sx",0)*u,a.get("sy",0)*(1-u)+b.get("sy",0)*u)
def proietta(p,P,W=1080,H=1920):
    q=np.atleast_2d(P)-p["da"];z=q@p["av"];k=p["lente"]/36*H;return np.stack([W/2+k*(q@p["de"])/z-p.get("sx",0)*H,H/2-k*(q@p["su"])/z+p.get("sy",0)*H,z],1)
# ════════ s02 · foto vera -> cerchio -> faro -> cofano con l'insegna -> dentro il faro sinistro
FD,FS=(2.13,-.60,.872),(2.13,.60,.872);RU=(1.60,-.86,.40);INS=(1.02,0,1.63)
TR={}
TR["s02"]=Traccia([ # t · da · verso · lente · diaframma · rollio · fuoco · spostamento ottico (la prima e' la telecamera di foto/g1.jpg: ritaglio u .655 v .50 alto il 62%)
 (3.60,(6.10,-4.90,1.55),(.15,.25,.86),98,5.6,0,(2.2,-.45,.85),(.40,0)),
 (3.96,(4.55,-3.25,1.02),(1.45,-.45,.66),50,3.2,-1.5,(1.95,-.75,.62),(.07,0)),
 (4.30,(3.02,-2.02,.45),(1.60,-.80,.43),33,2.8,-4,RU,(0,0)),
 (4.64,(2.92,-1.60,.56),(1.95,-.72,.66),33,2.8,-3,(1.98,-.80,.58),(0,0)),
 (4.95,(3.02,-1.12,.92),(2.05,-.54,.90),35,2.8,-1.5,FD,(0,0)),
 (5.26,(3.22,-.66,1.56),(1.50,-.10,1.20),30,3.5,0,(1.75,-.2,1.12),(0,0)),
 (5.60,(3.92,-.78,1.98),(1.15,-.02,1.40),28,4,1.2,INS,(0,0)),
 (6.24,(3.98,.66,1.72),(1.18,.04,1.38),28,4,-.6,INS,(0,0)),
 (6.62,(3.42,.80,1.25),(1.95,.50,1.02),31,3.2,-1.6,(2.13,.60,.90),(0,0)),
 (7.00,(2.37,.612,.886),(2.05,.600,.872),36,2.8,-2,(2.16,.60,.872),(0,0))],sig=.07)
# ════════ s09 · dal buio sopra la scrivania (s08) a terra davanti allo 0 € · poi la telecamera di s10 ingrandita attorno alla mia sfera
RS=.42;KS=RS/.095;Y0,YE=-.938,.927;ZC=.913;C09=V(-.50,Y0,ZC)
TR["s09"]=Traccia([ # si tuffa nel buio, striscia a un palmo da terra davanti alle cifre spente; lo zero si accende in faccia e la telecamera viene spinta indietro; poi rientra
 (42.20,(7.60,.20,1.66),(2.0,.30,1.60),29,3.0,0,(-.4,.9,1.0)),
 (42.66,(6.55,.55,1.50),(-.3,.70,1.20),28,3.0,-1,(-.4,.9,1.0)),
 (43.20,(4.10,1.42,.70),(-.5,1.00,.88),26,2.8,-3,(-.4,.95,.9)),
 (43.72,(2.25,1.35,.30),(-.55,.66,.74),25,2.8,-4,(-.42,.75,.7)),
 (44.30,(1.50,.38,.22),(-.55,-.30,.80),24,2.8,-2.5,(-.42,-.2,.8)),
 (44.94,(1.32,-.62,.25),(-.55,-.93,.92),24,3.0,-.5,(-.42,-.9,.9)),
 (45.16,(2.05,-.66,.29),(-.55,-.72,.98),24,3.2,0,(-.42,-.6,.95)),
 (45.62,(4.55,-.50,.43),(-.55,-.03,1.08),24,3.6,1.2,(-.42,0,1.0)),
 (46.10,(4.78,-1.02,.70),(-.55,-.16,1.06),24.5,3.6,1.2,(-.42,-.2,1.0)),
 (46.55,(3.70,-1.70,.92),(-.50,-.80,.98),27,3.2,0,(-.42,-.9,.95)),
 (47.10,(2.00,-2.00,.95),(-.50,-.93,.93),30,3.0,-2,(-.42,-.94,.93))],sig=.085)
def fine09(t):
    import volo3
    q=dict(volo3.posa("s10",t));q["da"]=C09+(q["da"]-volo3.SF)*KS;q["fuoco"]*=KS;q["punto_fuoco"]=q["da"]+q["av"]*q["fuoco"];q["f"]=q["f"]*.9;return q
# ════════ s15 · fuori, di notte: dietro la Classe G che arriva al salone acceso, poi su, sopra il tetto e la citta' (asse della strada x=7, facciata y=9.5, si guarda verso -Y)
IMP=85.90;SF15=V(7,0,14.2);R15=3.1
TR["s15"]=Traccia([
 (82.60,(8.0,53.0,1.75),(7.0,9,2.7),29,2.8,0,(7,40,1.2)),
 (83.00,(7.8,47.2,1.85),(7.0,9,2.9),28,2.8,0,(7,36,1.2)),
 (83.50,(7.3,41.6,3.4),(7.0,7,4.3),27,4,-1,(7,20,3)),
 (84.10,(5.4,41.6,11.0),(7.0,3,6.6),25,6,-1.6,(7,8,6)),
 (84.80,(2.4,47.0,22.5),(7.2,-2,8.8),24,8,-.8,(7,0,12)),
 (85.50,(.4,52.2,30.0),(7.3,-5,9.8),24,8,0,(7,0,14)),
 (86.20,(-.5,54.6,33.0),(7.3,-6,10.1),24,8,.4,(7,0,14)),
 (86.80,(-.8,55.4,34.0),(7.3,-6,10.2),24,8,.5,(7,0,14))],sig=.13)
def auto15(t):
    """y della Classe G che arriva (muso verso -Y, x=7): 14,8 m/s a 83,0, ferma davanti all'ingresso a 85,7"""
    u=(t-83.0)/2.7;return 16.6+20*(1-u)**2 if u<1 else 16.6
def posa(n,t):
    if n=="s02": return mia(TR[n],t,1.)
    if n=="s09":
        import cam2
        return mesc(mesc(cam2.VOLI["s08"](t),mia(TR[n],t,1.2),mj((t-42.40)/.62)),fine09(t),mj((t-46.22)/.76))
    return mia(TR[n],t,6.)
if __name__=="__main__":
    for r,a,b in(("s02",3.6,7.),("s09",42.6,47.),("s15",83.,86.2)):
        D=1/240;T=np.arange(a,b,D);P=[posa(r,t) for t in T];p=np.array([q["da"] for q in P]);v=np.array([q["av"] for q in P]);vv=np.linalg.norm(np.diff(p,axis=0),axis=1)/D;ac=np.linalg.norm(np.diff(p,2,axis=0),axis=1)/D**2;w=np.degrees(np.linalg.norm(np.diff(v,axis=0),axis=1))/D
        print(r,"velocita' max %.2f min %.3f m/s · acc max %.0f · giro max %.0f gradi/s"%(vv.max(),vv.min(),ac.max(),w.max()),"| v ogni 0.2s:",[round(float(x),1) for x in vv[::48]])
