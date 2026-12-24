"""volo_notte.py · curve di s06 (comodino) e s07 (servizio fotografico in strada). Solo numpy.   posa("s06"|"s07",t) come volo.py (coordinate del mondo)"""
import os,sys,math,numpy as np
_R=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"rip");sys.path[:0]=[] if _R in sys.path else [_R]
import volo
from volo import R3,V,Volo,_sch,punto
# ---- s06: origine sotto il telefono, +X verso chi guarda, +Y a destra, legno a z=ZC
ZC=.60;T6=((0,0,ZC+.098),(0,-.30,0));TEL6=_sch(*T6,.0745-.0058,.158-.0058,720,1580,.0005);p6=lambda x,y,f=0.:punto(TEL6,x,y,f)
VOLI={}
VOLI["s06"]=Volo([
 (21.0, 0,  p6(360,800),            .0125,  5,17.0, 0,  35, 4.0),
 (20.72,1.40,V(-.005,.018,ZC+.080),  .330,  36, 9.0,-2.0,34, 3.2,"G"),      # dal nero: il bicchiere davanti, la finestra bagnata
 (21.74,1.20,p6(400,745),           .122,   9, 8.0, 1.0,37, 4.0,"G"),      # si accende: si gira sul telefono
 (22.55,2.9, p6(392,735),           .115,  -9,11.5,-.4, 38, 4.0),
 (24.60,2.1, p6(372,745),           .106,   6, 8.0, .5, 38, 4.0),
 (26.28,.80, p6(360,800),           .012,   2,17.0, 0,  36, 4.0,"m"),
],[(21,0,p6(360,800)),(21.02,.34,V(.040,.075,ZC+.075)),(21.78,.52,p6(360,760))],respiro=.9,seme=3.3,da=21,a=27)
# ---- s07: sistema del set: origine a terra sotto il telefono, +X verso la telecamera del film (il telefono guarda l'auto verso -X), +Y a destra
CAR=(0.,3.2,math.radians(25))                                            # Classe G nella via
_c=R3(0,0,CAR[2])
FOTO_DA=V(CAR[0],CAR[1],0)+_c@V(5.05,-3.95,1.52);FOTO_A=V(CAR[0],CAR[1],0)+_c@V(.32,-.05,.84)      # la telecamera di g1.jpg, portata sul set: la foto combacia con g1
FI=math.atan2(FOTO_DA[1]-FOTO_A[1],FOTO_DA[0]-FOTO_A[0]);O=V(FOTO_DA[0],FOTO_DA[1],0);RF=R3(0,0,FI)
W=lambda q:O+RF@np.asarray(q,float)
T7=((0,.012,1.467),(0,-.11,0));TEL7=_sch(*T7,.0745-.0058,.158-.0058,720,1580,.0005);p7=lambda x,y,f=0.:punto(TEL7,x,y,f)
MW,MH=.345,.345*9/16;MC,MR=(-.02,.50,1.095),(0,-.30,0);MON=_sch(MC,MR,MW,MH,1920,1080,.0008);pm=lambda x,y,f=0.:punto(MON,x,y,f);px=lambda n:n*MW/1920
ZB=MC[2]-.1262                                                       # piano del baule
_au=RF.T@(V(CAR[0],CAR[1],1.0)+_c@V(1.9,-.7,0)-O)                         # il muso dell'auto nel sistema del set
VOLI["s07"]=Volo([
 (27.0, 0,   p7(360,700),    .0535,  10, 8.0,-1.0,32, 8.0),
 (26.86,1.05,p7(500,770),    .132,   15, 4.0, .8, 29, 8.0),               # il telefono intero a sinistra, a destra il muso dell'auto vera
 (27.42,1.9, p7(520,750),    .124,   11, 3.0,-.3, 29, 8.0),
 (28.08,1.02,pm(960,440),    px(1230),  7,16.0, .6,27, 5.6,"G",dict(mira=(.02,1.),larg=(.05,1.))),          # si scivola sul portatile, l'auto resta dietro
 (28.80,3.0, pm(960,430),    px(1190),-4,20.5,-.4,27, 5.6),
 (31.20,1.45,pm(960,440),    px(1230),-11,22.0,.8, 27, 5.6,"G"),
 (31.95,2.7, pm(960,440),    px(1180), 7,18.0,-.2,28, 5.6),
 (34.12,.90, pm(1219,540),   px(418),  0,math.degrees(.30),0,30, 5.6,"m"),
],[(27,0,p7(360,760)),(28.10,.34,_au),(28.42,.46,pm(960,600))],respiro=.8,seme=1.4,da=27,a=35)
def locale(n,t): return VOLI[n].posa(t)
def posa(n,t):
    q=locale(n,t)
    if n=="s06": return q
    r=dict(q)
    for k in("da","a","punto_fuoco"): r[k]=W(q[k])
    for k in("av","de","su"): r[k]=RF@q[k]
    return r
if __name__=="__main__":
    for n,S,(a,b) in(("s06",dict(tel=TEL6),(21,27)),("s07",dict(tel=TEL7,mon=MON),(27,35))):
        D=1/240;T=np.arange(a,b,D);P=[locale(n,t) for t in T];p=np.array([q["da"] for q in P]);v=np.array([q["av"] for q in P]);w=np.degrees(np.linalg.norm(np.diff(v,axis=0),axis=1))/D;vv=np.linalg.norm(np.diff(p,axis=0),axis=1)/D
        print(n,"vel max %.2f min %.4f · rot max %.0f gradi/s a %.2f"%(vv.max(),vv.min(),w.max(),T[w.argmax()]))
        for t in np.arange(a,b+.01,.4):
            q=locale(n,t);r=[]
            for k,s in S.items():
                z=volo.proietta(q,[punto(s,0,0),punto(s,s["pw"],0),punto(s,s["pw"],s["ph"]),punto(s,0,s["ph"])],1080,1920)
                if z[:,2].min()>0: r.append(f"{k} x {z[:,0].min():.0f}..{z[:,0].max():.0f} y {z[:,1].min():.0f}..{z[:,1].max():.0f}")
            print("%.1f"%t,np.round(q["da"],3),"fuoco %.3f"%q["fuoco"]," | ".join(r))
