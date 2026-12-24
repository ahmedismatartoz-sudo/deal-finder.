"""volo_piazzale.py · agente ESTERNI 3 · telecamera, sfera e istanti di s10 e s11 (un volo solo, 47-62). Solo numpy.
Assi del piazzale: facciata del salone a x=0, si guarda verso -X, +Y = destra nell'immagine, z=0 asfalto. (src/set_piazzale.py lo posa dentro la citta')
posa(t) -> dict(da,a,av,de,su,lente,f,fuoco,rollio,punto_fuoco)   sfera_c(t) -> centro della sfera   T_* = istanti"""
import math,os,sys,numpy as np
_Q=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for q in(_Q+"/src",_Q+"/rip"):
    if q not in sys.path: sys.path.append(q)
from volo_sal import V,mj,g3,molla,Traccia,mano,orienta,mia,mesc,proietta
import volo3,volo_off as VO
R=1.0
C0,C1,C2=V(9.,0,7.4),V(4.2,0,8.65),V(13.,1.,9.3)         # la sfera: dove nasce · sopra il totem · dove ascolta alla fine
TOT=V(3.,0,3.5);TW,TH=8.,4.5                             # totem LED 16:9, centro e misure
LAS=dict(v1=(V(9.45,-1.70,9.92),.20),v2=(V(9.25,0,10.02),0.),v3=(V(9.45,1.70,9.92),-.20));LW,LH=1.50,2.0
# posti auto: lato (-1 sinistra, +1 destra), fila (0 dentro, 1 fuori), k lungo il corridoio
PX,PASSO,YI,YE,ANG=5.5,3.7,5.6,13.,math.radians(50)
def posto(sg,f,k): return V(PX+PASSO*k,sg*(YI if f==0 else YE),0),-sg*ANG
TTS=(1,0,1)
def nel_mondo(p,s=TTS):
    c,a=posto(*s);q=V(p[0]*math.cos(a)-p[1]*math.sin(a),p[0]*math.sin(a)+p[1]*math.cos(a),p[2]);return c+q
# tablet e telefono appoggiati sul cofano della TT (posto nel sistema dell'auto; centro dello schermo) · inclinazione all'indietro
TAB,TEL=(1.36,-.13,1.083),(1.42,.235,.997);BW,BH=.222,.296;PW,PH=.0687,.1508;INC=.36
RZ=posto(*TTS)[1];NOR=V(math.cos(INC)*math.cos(RZ),math.cos(INC)*math.sin(RZ),math.sin(INC));LAT=V(-math.sin(RZ),math.cos(RZ),0);SU=np.cross(NOR,LAT)
TB,TE=nel_mondo(TAB),nel_mondo(TEL)
# istanti
T_LAS=(47.24,47.32,47.40);T_VIA=48.52;T_TOT=48.66;T_ONDA=48.78;T_PREZZO=52.42;T_FIRMA=55.30
RIENTRO=dict(telefono=58.80,tablet=58.94,monitor=59.10)
def sfera_c(t):
    u=mj((t-48.75)/1.45);b=mj((t-47.6)/1.)*(1-mj((t-59.6)/1.2));u2=mj((t-59.0)/1.3);return C0+(C1-C0)*u+(C2-C1)*u2+V(0,0,.9)*math.sin(math.pi*u)*.35+V(0,0,.05*math.sin((t-47.6)*1.7))*b
tb=lambda d,l=0,z=0:TB+NOR*d+LAT*l+SU*z
te=lambda d,l=0,z=0:TE+NOR*d+LAT*l+SU*z
S1=C2
TR=Traccia([
 (46.80,(12.1,-2.2,7.25),(9,0,7.4),30,3.,-3,C0),
 (47.72,(15.6,-1.9,6.9),(9,0,8.62),26,3.5,-.8,(9.3,0,8.6)),
 (48.48,(16.2,-.3,7.1),(9,0,8.72),25,4,.2,(9.3,0,8.8)),
 (49.14,(26.4,1.2,11.6),(8.4,.1,2.5),22,7,.7,(9,0,3)),
 (49.60,(26.0,.5,10.4),(7.0,0,2.6),22.5,7,.4,(8,0,3)),
 (50.20,(16.9,-.30,4.8),(3,0,4.35),30,6,-.4,TOT),
 (51.00,(16.1,-.42,4.2),(3,0,4.30),30,6,-.5,TOT),
 (52.10,(15.5,.10,3.9),(3,0,4.20),30,6,.2,TOT),
 (53.00,(15.35,.34,4.05),(3,0,4.10),30,6,.3,TOT),
 (53.70,(15.2,.20,3.9),(3,.05,4.0),30,5,0,TOT),
 (54.06,(13.0,2.0,2.35),(8.0,3.4,1.95),32,4,-1.6,TB+V(0,0,.2)),
 (54.42,tb(.665,-.045,.03),tb(-.4,0,-.01),38,3.6,-1.0,TB),
 (55.00,tb(.592,-.012,.010),tb(-.4,0,-.005),38,3.6,.2,TB),
 (55.56,tb(.535,.014,-.004),tb(-.4,.0,-.005),38,3.6,.6,TB),
 (55.98,te(.232,-.025,.012),te(-.3),40,3.6,1.0,TE),
 (56.60,te(.205,.000,.003),te(-.3),40,3.6,.2,TE),
 (57.18,te(.186,.005,-.002),te(-.3),40,3.6,-.2,TE),
 (57.66,(12.5,2.6,1.95),(8.6,3.7,1.75),29,3.6,-1.2,TB),
 (58.30,(15.9,.55,3.3),(3.2,.15,4.2),29,6,-.3,TOT),
 (58.90,(16.2,-.15,3.9),(3.2,.05,4.5),29,6,.3,TOT),
 (59.80,(18.8,-5.4,7.7),S1+V(0,0,-.2),31,3,.6,S1),
 (60.60,S1+V(3.3,-7.3,-.45),S1+V(0,0,-.38),35,.60,0,S1),
 (62.20,S1+V(2.95,-6.3,-.25),S1+V(0,0,-.38),35,.40,0,S1)],sig=.085)
def fine09(t):
    q=dict(volo3.posa("s10",t));K=R/volo3.RS;q["da"]=C0+(q["da"]-volo3.SF)*K;q["fuoco"]*=K;q["punto_fuoco"]=q["da"]+q["av"]*q["fuoco"];q["a"]=q["da"]+q["av"];q["f"]=q["f"]*.45;return q
def fine11(t):
    """la telecamera di s12 (officina) ingrandita attorno alla sfera: a 62 stesso posto, misura, verso e velocita'"""
    K=R/VO.RS;q=lambda x:(lambda o:(C2+(o["da"]-VO.N0)*K,C2+(o["verso"]-VO.N0)*K,o))(VO.posa("s12",x));da,ve,o=q(max(62.,t))
    if t<62: d1,v1,_=q(62.03);x=-1.1*(1-math.exp((t-62)/1.1));da=da+(d1-da)/.03*x;ve=ve+(v1-ve)/.03*x
    return orienta(da,ve-da,o["lente"],max(.36,o["f"]*.13),o["rollio"],C2)
def posa(t):
    p=mia(TR,t,2.2 if t<53.8 or t>57.6 else .35)
    if t>58.8:                                          # da qui lo sguardo segue la sfera
        w=mj((t-58.8)/.75);q=(p["da"]+p["av"]*float((sfera_c(t)-p["da"])@p["av"]))*(1-w)+(sfera_c(t)+V(0,0,-.30))*w;p=orienta(p["da"],q-p["da"],p["lente"],p["f"],p["rollio"],p["punto_fuoco"]*(1-w)+sfera_c(t)*w)
    if t<48.0: p=mesc(fine09(t),p,mj((t-47.06)/.86))
    if t>60.2: p=mesc(p,fine11(t),mj((t-60.3)/1.45))
    return p
def quadro(c,rz,ry,w,h):
    n=V(math.cos(ry)*math.cos(rz),math.cos(ry)*math.sin(rz),math.sin(ry));l=V(-math.sin(rz),math.cos(rz),0);s=np.cross(n,l);return np.array([c-l*w/2+s*h/2,c+l*w/2+s*h/2,c+l*w/2-s*h/2,c-l*w/2-s*h/2])
QU=dict(monitor=quadro(TOT,0,0,TW,TH),tablet=quadro(TB,RZ,INC,BW,BH),telefono=quadro(TE,RZ,INC,PW,PH),**{k:quadro(c,a,-.10,LW,LH) for k,(c,a) in LAS.items()})
if __name__=="__main__":
    T=np.arange(47,62.001,1/60);P=[posa(t) for t in T];p=np.array([q["da"] for q in P]);a=np.array([q["av"] for q in P]);v=np.linalg.norm(np.diff(p,axis=0),axis=1)*60;w=np.degrees(np.linalg.norm(np.diff(a,axis=0),axis=1))*60
    for t in [47,47.3,47.6,47.9,48.2,48.5,48.8,49.2,49.6,50,50.2,50.6,51,51.6,52.2,52.6,53,53.5,53.8,54.1,54.3,54.5,55,55.4,55.7,55.9,56.2,56.8,57.1,57.4,57.7,58,58.3,58.7,59.2,59.8,60.4,61,61.6,62]:
        i=min(len(v)-1,int(round((t-47)*60)));q=posa(t);s=f"{t:6.2f} da {np.round(q['da'],2)} L{q['lente']:.0f} v{v[i]:5.1f} rot{w[i]:4.0f} fu{q['fuoco']:5.2f}"
        for k,Q in dict(QU).items():
            if k[0]=="v" and not 47.4<t<48.7: continue
            if k in("tablet","telefono") and t<54: continue
            z=proietta(q,Q)
            if z[:,2].min()>.02 and z[:,0].max()>0 and z[:,0].min()<1080 and z[:,1].max()>0 and z[:,1].min()<1920: s+=f" | {k} x{z[:,0].min():.0f}..{z[:,0].max():.0f} y{z[:,1].min():.0f}..{z[:,1].max():.0f}"
        c=sfera_c(t);z=proietta(q,c)[0];s+=f" | SF {z[0]/1080:.2f},{z[1]/1920:.2f} d{2*R*q['lente']/36*1920/z[2]/1080:.2f}" if z[2]>.1 else "";print(s)
