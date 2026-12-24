"""volo_piazza.py · ESTERNI 2 · misure della piazza e volo UNICO di s06+s07 (21-35 s). Solo numpy.
Assi: i cinque telefoni guardano verso +X, disposti a V (1 in mezzo in fondo, 2 e 4 a destra nell'immagine, 3 e 5 a sinistra); lo schermo LED sta sul lato +Y e guarda -Y; sotto c'e' la Classe G col totem alla sua destra. Dai telefoni si gira a destra verso lo schermo, dal totem si torna a sinistra sui telefoni."""
import sys,os,math,numpy as np
_Q=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));sys.path[:0]=[] if _Q+"/rip" in sys.path else [_Q+"/rip"]
import volo
V=lambda *a:np.array(a,float)
OCC=(39.,0.)                                                       # da qui si vedono tutti e cinque
TW,TH=5.47,12.0;TZ=.62+TH/2
TP=[(-5.,0.),(1.,6.1),(1.,-6.1),(9.5,9.7),(9.5,-9.7)]          # telefoni 1..5
TR=[math.atan2(OCC[1]-y,OCC[0]-x)*.80 for x,y in TP]
LW,LH=24.,13.5;LC=V(31.,33.2,15.6)                                 # LED gigante, rz=-90°
BW,BH=3.30,4.40;BC=V(35.3,10.4,3.05);BR=math.radians(-90+4)        # totem 3:4
CAR=(30.4,10.2,math.radians(-56))                                  # Classe G: x,y,rz
def su(c,rz,w,h,pw,ph,x,y): a=(x/pw-.5)*w;return V(c[0]-math.sin(rz)*a,c[1]+math.cos(rz)*a,c[2]+(.5-y/ph)*h)
pf=lambda i,x,y:su((*TP[i-1],TZ),TR[i-1],TW,TH,720,1580,x,y)
pl=lambda x,y:su(LC,-math.pi/2,LW,LH,1920,1080,x,y)
pb=lambda x,y:su(BC,BR,BW,BH,1080,1440,x,y)
VOLO=volo.Volo([
 # s06 · dal nero del telefono spento; si arretra volando all'indietro in mezzo ai giganti che si accendono
 (21.0,0,   pf(1,360,820),3.4,-3,1,-1.5,26,2.8),
 (20.85,1.55,pf(1,360,800),9.6,-15,-13,-2.0,25,None,"G"),
 (21.92,1.95,V(2,0,5.4),35.4,2,-5.2,1.2,23,None,"G"),
 (23.55,2.0,V(2,0,5.8),34.6,-1.5,-4.4,0,None),
 # si sterza a destra: lo schermo gigante
 (24.52,1.30,pl(960,560),27.2,-101,-9,1.6,26,None,"G"),
 (25.55,1.75,pl(960,545),25.7,-86,-2,0,None),
 # s07 · si scende sull'asfalto: sotto lo schermo c'e' la macchina vera
 (26.70,1.55,V(31,33.2,9.4),26.6,-88,-12.8,-1.0,25,None,"G"),
 (28.02,1.75,V(31,33.2,9.5),26.1,-92.8,-14.0,.9,None,None,"G"),
 (29.45,2.1,V(31,33.2,10.6),25.6,-88.5,-15.0,0,26,None,"G"),
 # frustata sul totem col post
 (31.16,.95,pb(520,735),5.25,-83,-7,-1.0,30,.40),
 (31.98,1.7,pb(540,760),4.55,-97,-3,.4,None),
 # si torna sui telefoni: pubblicano dal quinto al primo
 (32.70,.95,V(2,0,5.6),35.2,2,-5.0,-1.2,23,2.8),
 (33.45,1.6,V(1.5,0,5.8),34.6,-1,-4.4,0,None),
 # tuffo nella foto del post sul telefono 1
 (34.14,.76,pf(1,499,712),240/720*TW,0,0,0,33,None),
],[(21,0,pf(1,360,800)),(24.5,1.1,pl(960,560)),(31.1,.75,pb(540,720)),(32.7,.8,pf(3,360,800)),(34.1,.6,pf(1,499,712))],respiro=.45,seme=4.1,da=21,a=35)
posa=VOLO.posa
sale=lambda t:-5.6*(1-(lambda x:1-math.exp(-x)*(1+x+x*x/2))(7.5*max(0.,(t-30.80)/.80)))      # il totem esce dalla pietra (metri sotto il suo posto)
def angoli(nome,p,W=1080,H=1920):
    """4 angoli dello schermo in pixel d'inquadratura"""
    f,pw,ph=dict(monitor=(pl,1920,1080),tablet=(pb,1080,1440)).get(nome) or ((lambda x,y:pf(int(nome[-1]),x,y)),720,1580);return volo.proietta(p,[f(0,0),f(pw,0),f(pw,ph),f(0,ph)],W,H)
if __name__=="__main__":
    # quanto e' largo e dove sta ogni schermo, istante per istante
    for t in np.arange(21,35.01,.25):
        p=posa(t);r=[]
        for n in("monitor","tablet",*[f"telefono{i}" for i in range(1,6)]):
            q=angoli(n,p)
            if q[:,2].min()>.3 and q[:,0].max()>0 and q[:,0].min()<1080 and q[:,1].max()>0 and q[:,1].min()<1920: r.append(f"{n[0]}{n[-1]} {q[:,0].min():.0f}..{q[:,0].max():.0f} y{q[:,1].min():.0f}..{q[:,1].max():.0f}")
        print(f"{t:.2f} da {np.round(p['da'],1)} l{p['lente']:.0f} | "+" | ".join(r))
