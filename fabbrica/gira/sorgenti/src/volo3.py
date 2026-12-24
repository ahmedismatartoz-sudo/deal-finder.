"""volo3.py · agente SFERA · curve di s03 e s10, lastre di vetro e volo della sfera. Solo numpy: lo usano Blender, le anteprime e il montaggio.
posa("s03",t) -> come volo.posa: dict(da,a,su,av,de,lente,f,fuoco,rollio)      schermi("s03",t) -> {nome: schermo} per volo.omografia(posa,schermo,W,H) in quell'istante
lastre("s03",t) -> {nome: dict(c,r,scala,luce,bordo,forma)}      sfera("s03",t) -> dict(c, scala, forma, voce, colore, luce)
Le curve valgono anche fuori dai tempi della ripresa: chi continua parte da qui e somma la sua spinta."""
import math,numpy as np,volo
from volo import V,X,Z,Volo,canale,g3,g4,mj,lancio,molla,pm,px,R3,_sch,orienta
SF=V(X+.06,.02,Z+.71);RS=.095
LW,LH=.204,.272                       # schermo della lastra (3:4, pagina 900x1200); il vetro attorno sporge di BV per lato
BV=.013
ss=lambda t,a,b:(lambda x:x*x*(3-2*x))(min(1.,max(0.,(t-a)/(b-a))))
def voce(t):
    for a,b,n in ((7.2,10.8,64),(47.2,49,40),(49.1,50.2,18),(50.3,52.9,70),(53.2,56.8,58)):
        if a<=t<=b: u=(t-a)/(b-a);x=u*n*.42;return min(1,u*8)*min(1,(1-u)*6)*(.35+.65*abs(math.sin(x*math.pi)*math.sin(x*1.37+n)))
    return 0.
def voce_l(t):
    """la stessa voce, piu' morbida: per la luce e la sfera (niente sfarfallio)"""
    return sum(voce(t+d)*w for d,w in ((-.06,.2),(-.03,.25),(0,.25),(.03,.18),(.06,.12)))
# ---------------------------------------------------------------- lastre: posto (rispetto alla sfera), rotazione, da dove arrivano, quando
#   arco attorno alla sfera: due basse ai lati, due alte piu' indietro, una in cima in fondo. (dx,dy,dz) · (ry,rz) · arrivo (dx,dy,dz),(ry,rz) · inizio
LAS={}
LAS["s03"]=dict(
 v1=((-.02,-.272,.030),(.00,.27),(.50, .43,-.01),(.02,1.30),8.00),          # questa attraversa tutta l'inquadratura, da destra a sinistra, davanti alla sfera
 v2=((-.02, .272,.030),(.00,-.27),(.56, .60,.06),(.06,-1.10),8.34),
 v3=((-.15,-.240,.345),(.10,.21),(.48,-.42,.42),(.26,1.10),8.22),
 v4=((-.15, .240,.345),(.10,-.21),(.50, .56,.44),(.26,-1.05),8.50),
 v5=((-.27, .000,.375),(.14,0.),(.34,.04,.74),(1.05,0.),8.66))
LAS["s10"]=dict(
 v1=((-.02,-.270,.030),(.00,.26),(.05,-.05,-.02),(.0,.9),47.30),
 v2=((-.02, .270,.030),(.00,-.26),(.05,.05,-.02),(.0,-.9),47.48),
 v3=((-.22, .000,.330),(.14,0.),(-.02,.0,.05),(.9,0.),47.66))
DUR=dict(s03=1.05,s10=1.0)
ENTRA=dict(s03={},s10=dict(v1=(48.46,48.98)))      # (partenza, tocco del monitor)
def lastre(n,t):
    o={}
    for i,(k,(c,r,c0,r0,a)) in enumerate(LAS[n].items()):
        x=(t-a)/DUR[n];u=g3(x);w=molla(x*1.02,.80,7.0);c=np.array(c);c0=np.array(c0);r=np.array(r);r0=np.array(r0)
        arco=np.array([.10,0,.05])*math.sin(math.pi*min(1,max(0,u)))                                      # non vanno dritte: fanno una curva larga
        viv=V(.004*math.sin(t*1.1+i*1.7),.004*math.sin(t*.9+i*2.3),.006*math.sin(t*1.3+i*1.3))
        cc=SF+c0+(c-c0)*u+arco+viv;rr=r0+(r-r0)*w;ro=(.018*math.sin(t*.8+i)*u,rr[0]+.012*math.sin(t*.93+i*1.9),rr[1]+.016*math.sin(t*.71+i*2.7))
        acc=ss(t,a+.30,a+.52);sk=1.;fuori=False;eco=0.
        if k in ENTRA[n]:
            e0,e1=ENTRA[n][k];q=mj((t-e0)/(e1-e0));fuori=t>=e1;m=volo.MON;cc=cc+(pm(960,dict(v1=560,v2=760,v3=430)[k],.012+.05*(1-q))-cc)*q+V(.16,0,.05)*math.sin(math.pi*q);ro=tuple(np.array(ro)+(np.array((0,-.05,.06))-np.array(ro))*q);sk=1-.30*q**3;eco=max(0,1-abs(t-e1)/.16);sk=1e-3 if fuori else sk
        o[k]=dict(c=cc,r=ro,scala=max(1e-3,min(1,ss(x,-.02,.30)*1.0))*sk if n=="s10" else (1. if x>-.02 else 1e-3),luce=acc*(.80+.20*math.exp(-max(0,t-a-.4)*3)),bordo=min(1,max(0,x*1.5)),visibile=x>-.02 and not fuori,eco=eco)
    return o
def schermi(n,t):
    """schermi della ripresa come li vuole volo.omografia"""
    o=dict(monitor=volo.MON,telefono=volo.TEL)
    for k,l in lastre(n,t).items():
        if l["visibile"]: o[k]=_sch(tuple(l["c"]),l["r"],LW*l["scala"],LH*l["scala"],900,1200,.0036)
    return o
# ---------------------------------------------------------------- la sfera
def sfera(n,t):
    vo=voce_l(t);c=SF+V(0,0,.005*math.sin(t*1.7));s=1.;fo=1.;col=0.;lu=1.
    if n=="s03":
        fo=.16+.84*mj((t-6.72)/1.16) if t<7.9 else 1.
        giu=mj((t-10.12)/.74);c=c+(pm(960,392,.012)-c)*giu+V(.10,0,.0)*math.sin(math.pi*giu);s=1-.42*giu;lu=1+1.2*math.exp(-((t-7.55)/.22)**2)
        if t>10.72: fo=1-mj((t-10.72)/.20)
    if n=="s10": c=c+V(-.065,0,-.070)*(mj((t-48.35)/1.0)-mj((t-52.25)/.75))
    return dict(c=c,scala=s*(1+.03*vo),forma=fo,voce=.62*vo,colore=col,luce=lu)
# ---------------------------------------------------------------- telecamera
VOLI={}
VOLI["s03"]=Volo([
 (7.0,  0,  SF+V(0,0,.0),      .66, -34,  5, -6, 28, 2.4),
 (6.72,1.25,SF+V(0,0,.0),      .31, -16,  3, -2, 30, 2.4),
 (7.52,1.05,SF+V(-.05,0,-.150),.57,   5,  4,  .4,29, 3.2),
 (8.20,1.50,SF+V(-.05,0,.090), .58,  36, -5, 1.6,27, 3.2),
 (9.05,1.45,SF+V(-.05,0,.075), .76, -15,  3,-1.0,26, 3.6),
],[(7,0,SF),(7.7,.8,SF+V(.03,0,-.10)),(8.35,.8,SF),(10.1,.7,pm(960,540))],seme=1.7,da=7,a=11)
VOLI["s10"]=Volo([
 (47,   0,  SF+V(0,0,-.03),    .36, -30,  2, -3, 30, 2.6),
 (46.7,1.6, SF+V(0,0,.0),      .40,  -6,  4, -1, 29, 2.8),
 (47.55,1.5,SF+V(-.05,0,.060), .66,  32, -3, 1.4,26, 3.2),
 (48.55,1.2,pm(960,390),   px(1330), -13, 6,-1.2,28, 3.4),
 (49.4,1.6, pm(960,395),   px(1250),   3, 4, .2, 29, 3.4),
 (50.62,1.1,pm(975,420),   px(1280), 25,  3, 1.4,28, 3.6),
 (51.3,1.5, pm(960,430),   px(1210), 12,  4, .4, 29, 3.6),
 (51.86,1.05,pm(965,380),  px(1200), -9, -2,-.8, 30, 3.6),
 (52.62,1.5,pm(960,420),   px(1290), -2,  4, 0,  29, 3.6),
],[(47,0,SF),(48.65,.8,pm(960,560)),(50.8,.8,pm(960,640)),(51.95,.7,pm(960,440)),(52.8,.9,pm(960,540))],seme=5.2,da=47,a=53)
def _mesc(a,b,u):
    q={k:(a[k]+(b[k]-a[k])*u) for k in("da","punto_fuoco")};av=a["av"]+(b["av"]-a["av"])*u;av/=np.linalg.norm(av);return orienta(q["da"],q["da"]+av,math.exp(math.log(a["lente"])*(1-u)+math.log(b["lente"])*u),math.exp(math.log(a["f"])*(1-u)+math.log(b["f"])*u),a["rollio"]*(1-u)+b["rollio"]*u,q["punto_fuoco"])
def posa(n,t):
    p=VOLI[n].posa(t)
    if n=="s03" and t>10.10:                       # a 11,0 e' esattamente la telecamera di s04: stessa posa, stessa velocita'
        p=_mesc(p,volo.posa("s04",t),mj((t-10.10)/.90))
    return p
if __name__=="__main__":
    for r in ("s03","s10"):
        v=VOLI[r];D=1/240;T=np.arange(v.DA,v.A,D);P=[posa(r,t) for t in T];p=np.array([q["da"] for q in P]);a=np.array([q["av"] for q in P]);vv=np.linalg.norm(np.diff(p,axis=0),axis=1)/D;ac=np.linalg.norm(np.diff(p,2,axis=0),axis=1)/D**2;w=np.degrees(np.linalg.norm(np.diff(a,axis=0),axis=1))/D
        print(r,"velocita' max %.2f m/s · min %.4f · accelerazione max %.1f · rotazione max %.0f gradi/s"%(vv.max(),vv.min(),ac.max(),w.max()))
