"""volo_off.py · telecamera di s12 e s13 (officina), numpy puro: posa("s12",t) -> da, verso, lente, f, rollio, fuoco (m). Tappe monotone (niente rimbalzi) ammorbidite nel tempo: niente strappi."""
import numpy as np,math
V=lambda *a: np.array(a,float)
def p(t,a,b): x=max(0.,min(1.,(t-a)/(b-a)));return x*x*x*(x*(6*x-15)+10)
# ---- s12
N0=V(1.55,-1.35,3.62);PH=V(3.02,-1.80,1.00);RT=(0,-.262,math.atan2(-.804,.595));NOR=V(math.cos(RT[1])*math.cos(RT[2]),math.cos(RT[1])*math.sin(RT[2]),-math.sin(RT[1]));LAT=V(.804,.595,0);RS=.28
DANNO=V(2.27,-.86,.70)
q=lambda d,l=0,z=0: PH+NOR*d+LAT*l+V(0,0,z)
K12=[(62.0,(2.36,-3.10,3.555),N0+V(0,0,-.115),35,2.8,0),(62.36,(2.40,-3.01,3.57),N0+V(0,0,-.09),35,2.8,0),(62.70,(2.56,-3.70,3.20),(1.36,-.80,2.70),28,3.2,-1.2),(63.05,(2.84,-3.98,2.38),(1.55,-.42,1.42),26,4,-1.6),(63.50,(3.24,-3.36,1.55),(2.06,-.74,.90),28,4,-.8),(64.0,q(.41,.045,.036),q(-.6,-.02,-.04),33,3.6,.6),(64.5,q(.258,.030,.016),q(-.6,-.01,-.01),35,4,.4),(65.2,q(.212,.010,.004),q(-.6),35,4,.1),(66.2,q(.186,-.014,-.003),q(-.6),35,4,-.2),(66.64,q(.136,-.003,0),q(-.6),35,4,0),(67.0,q(.078),q(-.6),35,4,0)]
# ---- s13
X0=-6.7;YM,YT=-2.05,1.62;MO=V(-6.3585,YM,1.42);TE=V(X0+.60,YT,.93+.098);RT2=(0,-.30,-.10);NT=V(math.cos(.30)*math.cos(-.10),math.cos(.30)*math.sin(-.10),math.sin(.30));LT=V(.0998,.995,0);SC=V(-5.366,.395,1.345)
m=lambda d,y=0,z=0: MO+V(d,y,z);h=lambda d,l=0,z=0: TE+NT*d+LT*l+V(0,0,z)
K13=[(67.0,m(.505),m(0),35,4,0),(67.35,m(.60,.006,.002),m(0,.003),35,4,0),(67.95,m(.90,-.045,.05),m(0,-.02,-.035),35,4,-.6),(68.8,m(1.02,.06,.085),m(0,.02,-.05),35,4,.2),(69.6,m(1.10,.22,.08),m(0,.10,-.04),35,4,.6),
 (70.02,(-4.52,-1.50,1.50),(-5.90,-.75,1.40),30,4,-.6),(70.40,(-4.13,-.98,1.50),(-5.55,.02,1.38),28,3.6,-1.),(70.82,(-4.50,-.44,1.46),(-5.42,.40,1.35),28,3.2,-.5),(71.24,(-4.46,-.15,1.43),(-5.38,.48,1.33),29,3.2,.2),(71.62,(-4.10,.62,1.36),(-5.60,1.25,1.12),29,3.6,.8),(71.98,(-4.86,1.44,1.24),(-6.10,1.60,1.05),32,3.6,.8),(72.38,h(.35,.045,.028),h(-.5,0,.0),35,3.6,.4),(72.95,h(.236,.020,.008),h(-.5),36,4,.1),(74.3,h(.206,-.012,.002),h(-.5),36,4,-.1),(75.5,h(.186,-.004),h(-.5),36,4,0),(76.0,h(.145),h(-.5),36,4,0)]
class Tappe:
    """passaggio monotono tra le tappe (Fritsch-Butland), poi media gaussiana di .075 s su una griglia di 1/240: posizione, velocita' e accelerazione continue"""
    def __init__(s,T,P,v0=.9,v1=1.,sig=.075):
        T=np.array(T,float);P=np.array(P,float).reshape(len(T),-1);h_=np.diff(T)[:,None];d=np.diff(P,axis=0)/h_;D=np.zeros_like(P);D[0]=d[0]*v0;D[-1]=d[-1]*v1
        for i in range(1,len(T)-1):
            a,b=d[i-1],d[i];w1,w2=2*h_[i]+h_[i-1],h_[i]+2*h_[i-1];D[i]=np.where(a*b>0,(w1+w2)/(w1/np.where(a==0,1,a)+w2/np.where(b==0,1,b)),0)
        s.t0=T[0];s.dt=1/240;m_=int(round(4*sig/s.dt));g=np.arange(-m_,int(round((T[-1]-T[0])/s.dt))+m_+1)*s.dt+T[0];R=np.zeros((len(g),P.shape[1]))
        for k,t in enumerate(g):
            if t<=T[0]: R[k]=P[0]+D[0]*(t-T[0])
            elif t>=T[-1]: R[k]=P[-1]+D[-1]*(t-T[-1])
            else: i=min(len(T)-2,int(np.searchsorted(T,t,"right"))-1);H_=h_[i,0];u=(t-T[i])/H_;R[k]=(2*u**3-3*u*u+1)*P[i]+(u**3-2*u*u+u)*H_*D[i]+(-2*u**3+3*u*u)*P[i+1]+(u**3-u*u)*H_*D[i+1]
        w=np.exp(-.5*(np.arange(-m_,m_+1)*s.dt/sig)**2);w/=w.sum();s.R=np.stack([np.convolve(R[:,c],w,"valid") for c in range(P.shape[1])],1)
    def __call__(s,t): x=(t-s.t0)/s.dt;x=min(max(x,0),len(s.R)-1.000001);i=int(x);return s.R[i]*(1-(x-i))+s.R[i+1]*(x-i)
_C={}
def _curve(n):
    if n not in _C: K={"s12":K12,"s13":K13}[n];T=[k[0] for k in K];_C[n]=[Tappe(T,[k[1] for k in K]),Tappe(T,[k[2] for k in K]),Tappe(T,[[k[3],k[4],k[5]] for k in K])]
    return _C[n]
def fuoco(n,t,c):
    d=lambda a: float(np.linalg.norm(np.array(a)-c))
    if n=="s12": a=p(t,62.4,62.95);b=p(t,63.0,63.5);k=p(t,63.72,64.10);return max(.03,((d(N0)*(1-a)+d((1.6,-.75,1.0))*a)*(1-b)+d(DANNO)*b)*(1-k)+d(PH)*k)
    a=p(t,69.65,70.25);b=p(t,71.3,71.9);return max(.03,(float(c[0]-MO[0])*(1-a)+d(SC)*a)*(1-b)+d(TE)*b)
def posa(n,t):
    a,b,c=_curve(n);da,ve,(l,f,r)=a(t),b(t),c(t);w=.0018*(.2 if (n=="s12" and t>63.9) or (n=="s13" and (t<67.6 or t>72.2)) else 1);da=da+w*np.array([math.sin(t*2.1),math.sin(t*1.7+1),math.sin(t*2.6+2)]);return dict(da=da,verso=ve,lente=float(l),f=float(f),rollio=float(r),fuoco=fuoco(n,t,da))
def assi(o):
    """destra, alto, avanti"""
    av=o["verso"]-o["da"];av/=np.linalg.norm(av);d=np.cross(av,(0,0,1));d/=np.linalg.norm(d);su=np.cross(d,av);r=math.radians(o["rollio"]);return d*math.cos(r)+su*math.sin(r),su*math.cos(r)-d*math.sin(r),av
def proietta(o,Q):
    """punti -> (x,y) in frazione dell'inquadratura 9:16 (0..1, y verso il basso) e profondita'"""
    d,s,a=assi(o);v=np.atleast_2d(Q)-o["da"];z=v@a;k=o["lente"]/36;return np.stack([.5+(v@d)/np.maximum(z,1e-6)*k*16/9,.5-(v@s)/np.maximum(z,1e-6)*k,z],1)
def quadro(c,rot,w,hh):
    """angoli di uno schermo: centro, (rx,ry,rz) di Blender, misure -> alto-sx, alto-dx, basso-dx, basso-sx"""
    _,ry,rz=rot;y=V(-math.sin(rz),math.cos(rz),0);z=V(math.sin(ry)*math.cos(rz),math.sin(ry)*math.sin(rz),math.cos(ry));return np.array([np.array(c)+y*a*w/2+z*b*hh/2 for a,b in((-1,1),(1,1),(1,-1),(-1,-1))])
if __name__=="__main__":
    import sys
    TELA=quadro(PH,RT,.0687,.1522);MOQ=quadro(MO,(0,-.03,0),.92,.5175);TEB=quadro(TE,RT2,.0687,.1522)
    for n,a,b in(("s12",62,67),("s13",67,76)):
        print("==",n);pr=None
        for t in np.arange(a,b+.01,.25 if n=="s12" else .3):
            o=posa(n,t);o2=posa(n,t+.02);v=np.linalg.norm(o2["da"]-o["da"])/.02;x,y=assi(o)[2],assi(o2)[2];w=math.degrees(math.acos(min(1,float(x@y))))/.02;s=f"{t:6.2f} da {np.round(o['da'],2)} L{o['lente']:.0f} v {v:4.2f} m/s rot {w:5.1f} g/s fuoco {o['fuoco']:.2f}"
            def rett(q,nome,o=o):
                r=proietta(o,q)
                if r[:,2].min()<.02: return ""
                x0,x1=r[[0,3],0].mean(),r[[1,2],0].mean();y0,y1=r[[0,1],1].mean(),r[[2,3],1].mean();return f" | {nome} x {x0:.2f}..{x1:.2f} y {y0:.2f}..{y1:.2f}" if x1>-.2 and x0<1.2 and y1>-.2 and y0<1.2 else ""
            if n=="s12": s+=rett(TELA,"tel");r=proietta(o,[N0,DANNO,(2.5,0,.6),(1.55,-.98,.39),(-2.4,-.9,1.0),(2.5,1.9,.9)]);s+=" | N0 dan muso ruota coda carr "+" ".join(f"({x:.2f},{y:.2f})" if z>0 else "-" for x,y,z in r)
            else: s+=rett(MOQ,"mon")+rett(TEB,"tel");r=proietta(o,[SC,(-4.5,-.96,1.4),(-4.5,.6,1.4)]);s+=" | scat ang1 ang2 "+" ".join(f"({x:.2f},{y:.2f})" if z>0 else "-" for x,y,z in r)
            print(s)
