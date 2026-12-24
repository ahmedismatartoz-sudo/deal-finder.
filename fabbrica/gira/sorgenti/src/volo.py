"""volo.py · TELECAMERA 1 · curve di ripresa sulla scrivania. Solo numpy: lo usano Blender (rip/sNN.py), le anteprime e il montaggio.
posa("s04",t) -> dict(da,a,su,av,de,lente,f,fuoco,rollio)     omografia("s04",t,"monitor",1080,1920) -> 3x3 pagina->inquadratura (pixel), giusta anche quando un angolo passa dietro la telecamera
Ogni movimento e' una spinta che si somma alle altre: parte svelta, coda morbida (gamma 3), quindi accelerazione sempre continua e telecamera mai ferma. Le curve proseguono oltre la fine della ripresa: chi continua puo' partire da qui e sommare la sua spinta."""
import math,numpy as np
X,Z=5.7,.745
R3=lambda rx,ry,rz:(np.array([[math.cos(rz),-math.sin(rz),0],[math.sin(rz),math.cos(rz),0],[0,0,1.]])@np.array([[math.cos(ry),0,math.sin(ry)],[0,1.,0],[-math.sin(ry),0,math.cos(ry)]])@np.array([[1.,0,0],[0,math.cos(rx),-math.sin(rx)],[0,math.sin(rx),math.cos(rx)]]))
V=lambda *a:np.array(a,float)
# schermi: centro, rotazione, larghezza, altezza, pixel della pagina
MW,MH=.735,.413;PM=1920/MW
def _sch(c,r,w,h,pw,ph,su): return dict(c=V(*c),R=R3(*r),w=w,h=h,pw=pw,ph=ph,su=su)
MON=_sch((X-.10,.02,Z+.115+MH/2),(0,-.05,.06),MW,MH,1920,1080,.0016)
TEL=_sch((X+.36,-.205,Z+.098),(0,-.30,.22),.0745-.0058,.158-.0058,720,1580,.0005)
STESO=dict(c=(X+.470,-.125,Z+.0105),r=(0,-1.543,.20))          # s14: telefono steso sul legno, cima verso il monitor
TES=_sch(STESO["c"],STESO["r"],.0745-.0058,.158-.0058,720,1580,.0005)
def punto(S,px,py,fuori=0.): return S["c"]+S["R"]@V(S["su"]+fuori,(px/S["pw"]-.5)*S["w"],(.5-py/S["ph"])*S["h"])
pm=lambda x,y,fuori=0.:punto(MON,x,y,fuori)
pt=lambda x,y,fuori=0.:punto(TEL,x,y,fuori)
ps=lambda x,y,fuori=0.:punto(TES,x,y,fuori)
# ---- forme del tempo (x=0 parte, x=1 arrivato al 98%)
def g3(x,a=7.52):  x=max(0.,x)*a;return 1-math.exp(-x)*(1+x+x*x/2)                    # parte svelta, coda lunga
def g4(x,a=9.1):   x=max(0.,x)*a;return 1-math.exp(-x)*(1+x+x*x/2+x**3/6)            # partenza piu' morbida
def mj(x):         x=min(1.,max(0.,x));return x**3*(10-15*x+6*x*x)                    # simmetrica
def lancio(x):     x=max(0.,x);return x**3*(1.6-.6*x) if x<1 else 1+2.4*(x-1)          # accelera e non si ferma: per entrare nelle cose
def molla(x,z=.72,w=7.6):                                                            # come g3 ma passa di un soffio e torna
    x=max(0.,x)*w;q=math.sqrt(1-z*z);u=1-math.exp(-z*x)*(math.cos(q*x)+z/q*math.sin(q*x));return u*g3(x/w*1.9)
FORME=dict(g=g3,G=g4,m=mj,l=lancio,b=molla)
def canale(K,t,ant=0.,k=1.,forma=None):
    """K=[(t,durata,valore,forma)]: somma di spinte. ant = anticipo in secondi, k = durata piu' corta/lunga"""
    v=np.asarray(K[0][2],float);p=v
    for (a,d,q,f) in K[1:]:
        q=np.asarray(q,float);v=v+(q-p)*FORME[forma or f]((t-a+ant)/(d*k));p=q
    return v
class Volo:
    """righe: (t, durata, bersaglio xyz, larghezza inquadrata nel punto [m], azimut°, elevazione°, rollio°, lente mm, diaframma, forma, {mira:(ritardo,k)})   None = resta com'e'
    fuoco: (t, durata, punto)      az 0 = di fronte (da +X), positivo = da destra; larghezza->distanza con la lente
    il dizionario vale per ogni canale: {larg:(ritardo,k[,forma]), el:(…), mira:(…)}; il rollio si assesta con un micro-rimbalzo (molla)
    mira: di solito lo sguardo parte un filo prima del corpo; con un ritardo positivo si muove prima il corpo e lo sguardo arriva dopo (cio' che sta davanti entra da solo in primo piano)"""
    def __init__(s,righe,fuoco,respiro=1.,seme=0.,da=0,a=99):
        n=("bers","larg","az","el","rol","len","f");s.K={k:[] for k in n+("mira",)};s.respiro=respiro;s.seme=seme;s.DA,s.A=da,a
        for r in righe:
            t,d=r[0],r[1];fo=r[9] if len(r)>9 and r[9] else "g";x=r[10] if len(r)>10 else {}
            for k,v in zip(n,r[2:9]):
                if v is None: continue
                if k in("larg","len","f"): v=math.log(v)
                rk=x.get(k,(0,1));s.K[k].append((t+rk[0],d*rk[1],v,rk[2] if len(rk)>2 else "b" if k=="rol" and fo=="g" else fo))
                if k=="bers": rit,kk=x.get("mira",(-.05,.88));s.K["mira"].append((t+rit,d*kk,v,fo))
        s.F=[(q[0],q[1],q[2],q[3] if len(q)>3 else "G") for q in fuoco]
    def grezza(s,t):
        K=s.K;mira=canale(K["mira"],t);base=canale(K["bers"],t);L=float(canale(K["larg"],t));az=math.radians(float(canale(K["az"],t,-.02,1.08)));el=math.radians(float(canale(K["el"],t,0,1.04)));le=math.exp(float(canale(K["len"],t)))
        d=math.exp(L)*le/20.25;da=base+d*V(math.cos(el)*math.cos(az),math.cos(el)*math.sin(az),math.sin(el));return da,mira,le,math.exp(float(canale(K["f"],t))),float(canale(K["rol"],t,-.03,1.05)),d
    def posa(s,t):
        da,a,le,f,ro,d=s.grezza(t)
        # inerzia: la macchina si inclina appena seguendo la velocita' laterale
        e=.02;d1,a1,*_=s.grezza(t+e);d0,a0,*_=s.grezza(t-e);av=a-da;av=av/np.linalg.norm(av);de=np.cross(av,V(0,0,1));de/=np.linalg.norm(de);vl=float(((a1-a0)/(2*e))@de)/max(d,.05);ro+=2.2*math.tanh(vl*.55)
        # respiro dell'operatore: pochi pixel, mai periodico
        q=s.seme;B=s.respiro;n=lambda a,b,c:(math.sin(t*a+q)+.6*math.sin(t*b+q*1.7+1.1)+.35*math.sin(t*c+q*2.3+.4))/1.95
        rx=V(n(2.1,3.7,6.1),n(1.7,3.1,5.3),n(2.6,4.3,7.0));ry=V(n(1.9,2.9,5.7),n(2.3,3.9,6.4),n(1.6,3.3,5.9));da=da+rx*.0036*d*B;a=a+ry*.0042*d*B;ro+=.16*B*n(1.3,2.7,4.9)
        return orienta(da,a,le,f,ro,canale(s.F,t))
def orienta(da,a,le,f,ro,fu):
    av=a-da;av=av/np.linalg.norm(av);de=np.cross(av,V(0,0,1));de/=np.linalg.norm(de);su=np.cross(de,av);r=math.radians(ro);c,q=math.cos(r),math.sin(r)
    d2=de*c+su*q;s2=su*c-de*q          # rollio attorno all'asse di vista, stesso verso di mira() in comune_v1
    return dict(da=da,a=a,av=av,de=d2,su=s2,lente=le,f=f,rollio=ro,punto_fuoco=fu,fuoco=max(.02,float((fu-da)@av)))
def proietta(p,P,W,H):
    """punti (n,3) -> (n,3): x,y in pixel (y in basso), profondita'"""
    q=np.atleast_2d(P)-p["da"];z=q@p["av"];k=p["lente"]/36*H;return np.stack([W/2+k*(q@p["de"])/z,H/2-k*(q@p["su"])/z,z],1)
# ---- s14: il telefono vibra davvero (stessi istanti della pagina t14): trema di pochi decimi di millimetro e a ogni squillo cammina e gira un poco sul legno
SQUILLI=((76.40,76.95),(77.25,77.80),(78.10,78.65))
_ss=lambda x:(lambda x:x*x*(3-2*x))(min(1.,max(0.,x)))
def squillo(t):
    """0..1 forza della vibrazione"""
    return max([0.]+[_ss((t-a)/.045)*(1-_ss((t-b+.02)/.12)) for a,b in SQUILLI if a<=t<=b+.12])
def trema(t):
    """(dx,dy,dz) metri, giro e dondolio in gradi"""
    k=squillo(t);T=2*math.pi*t;fatto=sum(_ss((t-a)/(b-a)) for a,b in SQUILLI);q=math.sin
    return (k*(.00042*q(T*22.7)+.00022*q(T*27.1+1))+.0011*fatto,k*(.00046*q(T*24.3+.7)+.00020*q(T*19.9))-.0009*fatto,k*.00030*abs(q(T*23.5+.3))),k*(.28*q(T*23.1+.4)+.14*q(T*28.3))+.75*fatto,k*.20*q(T*25.7)
def steso_posa(t):
    """centro e rotazione (euler xyz) del telefono steso all'istante t: la usano s14, s15 e l'anteprima"""
    (dx,dy,dz),g,b=trema(t);c,r=STESO["c"],STESO["r"];return (c[0]+dx,c[1]+dy,c[2]+dz),(math.radians(b),r[1]+math.radians(b*.6),r[2]+math.radians(g))
def steso(t): c,r=steso_posa(t);return _sch(c,r,.0745-.0058,.158-.0058,720,1580,.0005)          # schermo da passare a omografia()
def _S(nome): return dict(monitor=MON,telefono=TEL,telefono_steso=TES)[nome]
def omografia(p,nome,W,H):
    """pagina (px) -> inquadratura (px). p = posa. La terza riga vale la profondita' in metri: punti con w<=0 sono dietro la telecamera"""
    S=_S(nome) if isinstance(nome,str) else nome;o=punto(S,0,0)-p["da"];ex=(punto(S,1,0)-punto(S,0,0));ey=(punto(S,0,1)-punto(S,0,0));k=p["lente"]/36*H
    M=np.array([[k,0,W/2],[0,-k,H/2],[0,0,1.]])@np.stack([p["de"],p["su"],p["av"]]);return M@np.stack([ex,ey,o],1)
# ════════ LE RIPRESE ════════
px=lambda n:n/PM                      # pixel della pagina monitor -> metri
VOLI={}
# s01 · 0-3.6 · telefono -> volo sul tavolo -> monitor -> dentro la foto (a 3,6 dritti su pm(960,540): la foto cresce anche dentro la pagina)
VOLI["s01"]=Volo([
 (0,   0,  pt(360,800),   .124, -23,  4.2, -4, 40, 2.8),
 (-.42,2.15,pt(360,745),  .107,   9, 13.0, -.4,42, 2.8),
 (1.15,.90, pm(930,740),  px(2900),-16, 21,  2.4,32, 2.8),
 (1.66,.82, pm(960,690),  px(1200), -7, 9.0, .2, 34, 3.2),
 (2.1, 3.0, pm(960,640),  px(1030),  8, 5.0, 0,  34, 3.2),
 (2.92,1.02,pm(960,533),  px(462),   3, 2.9, 0,  30, 3.2,"m"),
],[(0,0,pt(360,700)),(1.30,.58,pm(960,700)),(2.95,.6,pm(960,540))],seme=.3,da=0,a=3.6)
# s04 · 11-12.9 · rasoterra sui tasti -> il monitor dal basso -> tuffo dentro la sfera di Jarvis (poi si vola sulla citta', s04b)
VOLI["s04"]=Volo([
 (11,   0,  V(X+.17,.075,Z+.050), .176, 19,  5, -4, 28, 2.4),
 (10.75,1.7,V(X+.12,.045,Z+.062), .172,  7,  3, -1.5,27,2.4),
 (11.32,.98,pm(960,610), px(1150), -20, -9, 4.5, 25, 3.0),
 (11.70,2.2,pm(960,590), px(930),   9,  2, -1.0,25, 3.0),
 (12.40,.82,pm(960,385), px(78),    2, 2.9, 16, 23, 3.0,"m"),
],[(11,0,V(X+.235,.07,Z+.026)),(11.38,.60,pm(960,610)),(12.45,.4,pm(960,385))],seme=2.1,da=11,a=12.9)
# s04b · 12.9-16.2 · (niente citta') stesso monitor: si esce dalla sfera, le Occasioni vere scorrono, ricerca, scheda, tuffo nella foto della Classe G (stesso ritaglio con cui parte s05)
VOLI["s04b"]=Volo([
 (12.9, 0,  pm(960,430),  px(520),   3, 2.9, 9, 24, 3.2),
 (12.70,1.35,pm(960,560), px(1190),-23, 7.0,-2.2,27, 3.4),
 (13.35,1.9,pm(960,520),  px(980),  14, 1.0, 1.6,29, 3.4),
 (14.45,1.2,pm(960,600),  px(1120), -9, 5.0,-1.0,30, 3.6),
 (15.05,1.1,pm(960,585),  px(960),   8, 3.0, .6, 30, 3.6),
 (15.58,.95,pm(1215,722), px(632),   2, 2.9, 7, 30, 5.0,"m"),
],[(12.9,0,pm(960,430)),(13.1,.7,pm(960,560)),(14.4,.6,pm(960,600)),(15.6,.5,pm(1215,722))],seme=2.7,da=12.9,a=16.2)
# s05 · 16.2-21 · si esce dalla foto nella notifica del telefono -> si scavalca il telefono -> chat dal basso -> prezzo -> agenda dall'alto -> dentro il nero del telefono
VOLI["s05"]=Volo([
 (16.2, 0,  pt(470,702),  .0270,  12.6,17.2, 7, 30, 16),
 (16.08,.90,pt(360,680),  .1080,    2,15.0, -1.0,38, 3.2),
 (16.60,1.05,pm(690,790), px(690), -44,  9,-2.4,24, 3.4),
 (16.98,2.3, pm(850,730), px(660), -31, -26, -.6,24, 3.4),
 (17.80,1.02,pm(812,740), px(1010), 27, 2.0, 1.9,30, 3.4),
 (18.05,2.4,pm(812,700),  px(890),  13, 5.0, .4, 30, 3.4),
 (18.84,1.08,pm(985,600), px(1150),-15, 34,-1.6,32, 3.4),
 (19.15,2.6, pm(975,560), px(1030), 0,  24, .3, 32, 3.4),
 (19.40,1.02,pt(360,650), .1000,    24,15.0, 1.8,40, 2.8,None,dict(mira=(.36,.58),larg=(.18,.86))),
 (19.9,2.6, pt(360,640),  .0850,     8,18.0, .4, 42, 2.8),
 (20.70,.60,pt(360,720),  .012,      6,17.0, 0,  38, 2.8,"m"),
],[(16.2,0,pt(440,700)),(16.74,.62,pm(700,760)),(17.2,1.4,pm(860,730)),(17.88,.8,pm(812,720)),(18.95,.9,pm(985,620)),(19.86,.46,pt(360,640))],seme=2.1,da=16.2,a=21)
# (s14 e' passata all'agente STRADA: queste curve restano solo per chi le usa ancora) 76-83 · il telefono suona, poi si vola bassi sui tasti fino alla mappa vista dal basso
VOLI["s14"]=Volo([
 (76,   0,  ps(360,900,.004), .25,  -40,  8, -5, 38, 2.4),
 (75.6,2.0, ps(360,760,.002), .128, -20, 13, -2.5,40,2.4),
 (76.72,1.40,ps(360,770),     .106,   7, 46,  .8, 42, 9.0,None,dict(f=(.12,.75))),
 (77.3,3.4, ps(360,790),      .094,  17, 54, 2.0, 42, 9.0),
 (78.98,1.10,pm(700,680),    px(720),-14,-44, -2.0,24, 3.4),
 (79.45,2.4, pm(800,600),     px(740), -2,-35, -.3, 24, 3.4),
 (80.40,1.02,pm(1205,390),   px(960), 12, 1.0, 1.2,30, 3.4),
 (80.7,2.2, pm(1200,375),   px(890),  5, 4.0, .4, 30, 3.4),
 (81.42,1.06,pm(1205,740),   px(990), 35, 4.0, 1.2,30, 3.4),
 (81.8,2.8, pm(1195,745),    px(850), 20, 6.0, .4, 30, 3.4),
 (82.66,1.8,pm(960,560),     px(2200), 5,13.0, 0,  31, 3.6),
],[(76,0,ps(360,760)),(76.8,.7,ps(360,430)),(78.45,.6,ps(420,900)),(79.12,.60,pm(760,690)),(80.48,.8,pm(1190,380)),(81.5,.8,pm(1190,740)),(82.7,.9,pm(960,560))],seme=4.4,da=76,a=83)
def posa(r,t): return VOLI[r].posa(t)
if __name__=="__main__":
    import sys
    for r in ("s01","s04","s14"):
        v=VOLI[r];D=1/240;T=np.arange(v.DA,v.A,D);P=[v.posa(t) for t in T];p=np.array([q["da"] for q in P]);a=np.array([q["av"] for q in P]);vv=np.linalg.norm(np.diff(p,axis=0),axis=1)/D;ac=np.linalg.norm(np.diff(p,2,axis=0),axis=1)/D**2;w=np.degrees(np.linalg.norm(np.diff(a,axis=0),axis=1))/D
        print(r,"velocita' max %.2f m/s · min %.4f · accelerazione max %.1f · rotazione max %.0f gradi/s · quota minima sul legno %.3f"%(vv.max(),vv.min(),ac.max(),w.max(),(p[:,2]-Z).min()))
