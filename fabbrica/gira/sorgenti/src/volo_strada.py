"""volo_strada.py · agente STRADA · curve di s09 e s14. Solo numpy (come volo.py): Blender, anteprime, montaggio. posa("s09",t) -> dict(da,a,av,de,su,lente,f,fuoco,rollio,punto_fuoco)
auto09(t) -> x, beccheggio(rad), affondo(m) della Classe G in s09"""
import math,numpy as np
from volo_sal import V,mj,g3,molla,Traccia,mano,orienta,mia,mesc,proietta
# ════════ s09 · dall'alto sui tetti (s08) si tuffa nella via mentre i palazzi si spengono, rasoterra davanti allo 0 €, poi sale attorno alla sfera
RS=1.0;KS=RS/.095;C09=V(2.3,-1.3,4.25)
STOP,FER,DEC=46.12,8.4,15.5                  # istante e punto di arresto (x del centro auto), frenata m/s2
V0=17.
def auto09(t):
    d=STOP-t;db=V0/DEC;x=FER if d<=0 else FER-.5*DEC*d*d if d<db else FER-.5*DEC*db*db-V0*(d-db)
    fr=mj((t-(STOP-db))/.22)*(1 if d>0 else 0);a=.036*fr
    if d<=0: u=-d;a=.036*math.exp(-u*4.6)*math.cos(u*11.5)
    return x,a,-.030*(a/.036)
TR={}
TR["s09"]=Traccia([
 (42.20,(45.0,1.9,12.4),(-6,.3,6.4),23,4,1.5,(6,0,5)),
 (42.62,(39.2,1.5,10.4),(-8,.2,5.0),23,4,.8,(4,0,5)),
 (43.06,(33.0,.95,6.9),(-10,.1,3.4),22,4,-1.2,(0,0,5)),
 (43.50,(27.0,.45,3.2),(-12,0,2.7),21,4,-2.6,(0,0,5)),
 (43.96,(22.0,.15,.95),(-9,-.2,3.5),20,3.6,-1.6,(0,-1,6)),
 (44.50,(19.0,.05,.44),(-6,-.4,4.9),19.5,3.6,-.4,(0,-1,6)),
 (45.02,(17.7,.0,.36),(-4,-.5,5.7),19,4,0,(0,-1,6)),
 (45.50,(17.0,-.25,.38),(-3,-.5,5.7),19,4,.6,(1.5,-1,4)),
 (45.95,(15.9,-1.4,.74),(-1,-.7,5.2),20,4,1.8,(3,-1,3)),
 (46.35,(13.6,-3.1,2.30),(1,-1.0,4.7),23,3.6,1.6,(2.3,-1.3,4.2)),
 (46.72,(10.6,-3.5,3.75),(2.2,-1.3,4.3),27,3,0,(2.3,-1.3,4.25)),
 (47.20,(8.0,-3.3,4.3),(2.3,-1.3,4.25),30,2.8,-1,(2.3,-1.3,4.25))],sig=.085)
def fine09(t):
    """la telecamera di s10 ingrandita attorno alla sfera grande: a 47 stessa grandezza, posto, rollio e velocita' della sfera nell'inquadratura"""
    import volo3
    q=dict(volo3.posa("s10",t));q["da"]=C09+(q["da"]-volo3.SF)*KS;q["fuoco"]=q["fuoco"]*KS;q["punto_fuoco"]=q["da"]+q["av"]*q["fuoco"];q["a"]=q["da"]+q["av"];q["f"]=q["f"]*.45;return q
# ════════ s14 · dentro la Classe G in corsa: nasce sul telefono spento (fine di s13), si apre sull'abitacolo, vola sullo schermo dell'auto, esce dal parabrezza e segue il filo blu fino al punto di luce (s15)
VEL=14.;X76=-104.                             # m/s e posizione del centro auto a 76,0
TEL,MON14=V(.470,.163,1.302),V(.512,-.070,1.312)       # centri del telefono e dello schermo dell'auto, nel sistema dell'auto (muso +X, +Y = guidatore)
RT14,RM14=(0,-.17,math.pi),(0,-.17,math.pi-.14)
def auto14(t):
    """posizione (x,y,z) e (rollio,beccheggio) dell'auto: corre dritta, la scocca respira sulle giunte"""
    q=math.sin;return V(X76+VEL*(t-76),.05+.05*q((t-76)*.9),.004*q(t*8.3)+.003*q(t*13.1+1)),(.006*q(t*2.1),.004*q(t*3.3+.5))
_F=V(40,0,1.5)
TR["s14"]=Traccia([
 (75.50,(.238,.160,1.352),TEL,40,2.8,.4,TEL),
 (76.00,(.262,.162,1.343),TEL,40,2.8,0,TEL),
 (76.42,(.246,.176,1.348),TEL+V(0,-.003,0),38,2.8,-.8,TEL),
 (77.02,(.030,.270,1.455),(.50,.128,1.305),30,3.0,-2.6,TEL),
 (77.55,(-.012,.232,1.468),(.50,.122,1.318),29,3.0,-1.2,TEL),
 (78.15,(.150,.142,1.392),(.472,.156,1.302),35,2.8,1.4,TEL),
 (78.80,(.206,.128,1.352),TEL+V(0,-.004,-.004),37,2.8,.8,TEL),
 (79.04,(.196,.110,1.352),(.480,.120,1.303),35,2.8,-.4,(.482,.09,1.304)),
 (79.42,(.082,.006,1.402),(.512,-.066,1.318),28,3.2,-1.6,MON14),
 (80.34,(.112,-.024,1.382),(.512,-.070,1.315),28,3.2,-.3,MON14),
 (80.72,(.108,-.120,1.374),(.512,-.056,1.313),28,3.2,1.5,MON14),
 (81.34,(.122,-.088,1.380),(.512,-.055,1.313),28,3.2,.3,MON14),
 (81.68,(.108,.030,1.344),(.512,-.056,1.311),27.5,3.2,-1.4,MON14),
 (82.24,(.134,-.016,1.356),(.512,-.060,1.314),27,3.2,-.2,MON14),
 (82.44,(.215,-.048,1.392),(.80,-.055,1.352),27,3.4,0,(1.2,-.05,1.35)),
 (82.56,(.420,-.052,1.462),(3.4,-.02,1.400),27,3.6,0,(8,0,1.3)),
 (82.66,(.830,-.045,1.520),(9.0,0,1.36),27,4,0,_F),
 (82.75,(2.45,-.02,1.625),(18,0,1.36),27.4,4,0,_F),
 (82.84,(4.75,0,1.740),(30,0,1.48),27.8,4,0,_F),
 (82.93,(6.60,0,1.820),(40,0,1.60),28,4,0,_F),
 (83.02,(7.75,0,1.850),(48,0,1.68),28,4,0,_F),
 (83.40,(11.4,0,1.850),(60,0,1.72),28,4,0,_F)],sig=.045)
def posa14(t):
    v=TR["s14"](t);da=v[:3];fuori=mj((da[0]-.55)/1.6);A,(ro,_)=auto14(t);lib=V(A[0],A[1]*(1-fuori),A[2]*(1-fuori));m=mano(t,.42);p=da+lib+m*V(1,1,1);a=v[3:6]+lib
    return orienta(p,a-p,float(v[6]),float(v[7]),float(v[8])+math.degrees(ro)*(1-fuori),v[9:12]+lib)
def posa(n,t):
    if n=="s09": return mesc(mia(TR[n],t,3.),fine09(t),mj((t-46.20)/.78))
    return posa14(t)
