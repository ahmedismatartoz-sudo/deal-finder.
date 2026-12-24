"""volo_dehors.py · agente ESTERNI 1 · curva di s05 sul tavolino all'aperto. Solo numpy.
Il volo e' scritto nel sistema del TAVOLINO (origine al centro del piano, +X verso chi guarda, +Y a destra) e poi portato nella via (O, FI).
posa("s05",t) -> stesso dizionario di volo.py, in coordinate della via.   omografia(p,"monitor"|"telefono",W,H) come in volo.py"""
import os,sys,math,numpy as np
_R=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"rip");sys.path[:0]=[] if _R in sys.path else [_R]
import volo
from volo import R3,V,Volo,_sch,punto
XT,YT,ZT=20.,9.0,.15+.745                        # centro del piano di marmo nella via
O=V(XT,YT,ZT);FI=math.radians(35);RF=R3(0,0,FI)     # il tavolino e' girato: si guarda la via di sbieco, il tram passa dietro al portatile
MW,MH=.345,.345*9/16;PM=1920/MW;RO=.045           # portatile: schermo 15,6 pollici 16:9
MC,MR=(-.172,.030,.1262),(0,-.30,0)
TC,TR_=(.075,-.268,.098),(0,-.30,.24)
MON=_sch(MC,MR,MW,MH,1920,1080,.0008);TEL=_sch(TC,TR_,.0745-.0058,.158-.0058,720,1580,.0005)
pm=lambda x,y,f=0.:punto(MON,x,y,f)
pt=lambda x,y,f=0.:punto(TEL,x,y,f)
px=lambda n:n/PM
W=lambda q:O+RF@np.asarray(q,float)
VOLI={};FOTO_Y=467                               # con foto/citta_trovata.jpg nella scheda (vedi attacchi.md) l'auto sta nello stesso punto e alla stessa misura dell'ultimo fotogramma di s04b
VOLI["s05"]=Volo([
 (16.2, 0,   pt(360,FOTO_Y),  .0626,  13.75,17.19,0,  32, 12),                       # la scheda «Trovata» piena: la sua foto E' l'ultimo fotogramma di s04b
 (16.12,.95, pt(360,800),  .1220,   6, 11.0,-1.6, 34, 3.4),                      # il telefono intero, il marmo bagnato e la via dietro
 (16.50,.74, V(.055,-.172,.014), .150, -17,12.0,-3.0,28, 4.5),                   # si passa bassi sulle gocce, tra telefono e tasti
 (16.82,.98,pm(950,430),  px(1330), -24, 9.0, .8, 26, 3.6),                     # 1 · la chat, la via d'infilata
 (17.15,2.6, pm(955,450),  px(1215), -13,11.0, .2, 26, 3.6),
 (17.86,1.00,pm(955,470),  px(1240),  22,13.0, 1.5,27, 5.0),                     # 2 · il prezzo, il tram che passa dietro
 (18.15,2.4, pm(955,480),  px(1150),  13,17.0, .3, 27, 5.0),
 (18.80,1.05,pm(960,470),  px(1300),  -9,33.0,-1.5,29, 4.2),                     # 3 · l'appuntamento dall'alto, l'asfalto che luccica
 (19.10,2.6, pm(960,490),  px(1120),   4,26.0, .3, 29, 4.2),
 (19.50,1.00,pt(360,740),  .1160,    20,13.0, 1.6,36, 3.2,None,dict(mira=(.19,.56),larg=(.14,.86))),
 (19.9, 2.6, pt(360,710),  .0940,     8,16.0, .4, 38, 3.2),
 (20.70,.60, pt(360,720),  .012,      6,17.0, 0,  36, 3.2,"m"),
],[(16.2,0,pt(360,FOTO_Y)),(16.34,.30,V(.075,-.180,.002)),(16.86,.50,pm(930,620)),(17.88,.8,pm(955,620)),(18.95,.8,pm(960,600)),(19.86,.42,pt(360,680))],seme=2.1,da=16.2,a=21)
def locale(n,t): return VOLI[n].posa(t)
def posa(n,t):
    q=locale(n,t);r=dict(q)
    for k in("da","a","punto_fuoco"): r[k]=W(q[k])
    for k in("av","de","su"): r[k]=RF@q[k]
    return r
def _mondo(S): return dict(S,c=W(S["c"]),R=RF@S["R"])
SCH=dict(monitor=_mondo(MON),telefono=_mondo(TEL))
def omografia(p,n,w,h): return volo.omografia(p,SCH[n] if isinstance(n,str) else n,w,h)
# il tram: arriva dal fondo nella prima vista, passa dietro al portatile nella seconda
def tram(t): return XT-5.2+9.5*(t-18.35)           # x del muso (binario y=-1.55, viene verso di noi)
if __name__=="__main__":
    D=1/240;T=np.arange(16.2,21,D);P=[locale("s05",t) for t in T];p=np.array([q["da"] for q in P]);a=np.array([q["av"] for q in P]);vv=np.linalg.norm(np.diff(p,axis=0),axis=1)/D;w=np.degrees(np.linalg.norm(np.diff(a,axis=0),axis=1))/D
    print("vel max %.2f min %.4f m/s a t=%.2f · rot max %.0f gradi/s a t=%.2f · quota min %.3f a t=%.2f"%(vv.max(),vv.min(),T[vv.argmin()],w.max(),T[w.argmax()],p[:,2].min(),T[p[:,2].argmin()]))
    for t in(16.2,16.4,16.6,16.8,17,17.4,17.9,18.1,18.4,18.8,19,19.4,19.8,20,20.4,20.8,21): q=locale("s05",t);print(t,np.round(q["da"],3),"lente %.0f fuoco %.3f"%(q["lente"],q["fuoco"]))
