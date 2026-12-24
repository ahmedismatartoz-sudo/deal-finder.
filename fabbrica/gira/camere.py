"""camere.py · libreria dei movimenti di camera. Ogni movimento e' scritto RISPETTO A UN BERSAGLIO (uno schermo, un'auto, la sfera), quindi funziona in qualsiasi ambiente.
bersaglio = dict(c=centro, r=destra, u=su, n=verso chi guarda, w=larghezza, h=altezza) in metri.
Un movimento = chiavi [u, dx, dy, dist, mira_x, mira_y, lente, rollio, diaframma]:  u 0..1 del tempo · dx, dy scostamento in larghezze del bersaglio · dist = quante volte la distanza che lo fa stare giusto nel quadro
parametri: durata, velocita, distanza, rotazione, intensita (tutti 1 = come disegnato)."""
import numpy as np
SENSORE=20.25                       # mm utili in larghezza, quadro 9:16 con sensore da 36
def _spline(x,Y):
    x=np.asarray(x,float);Y=np.asarray(Y,float);n=len(x)
    if n==2:                        # parte e arriva morbida
        return lambda t:Y[0]+(Y[1]-Y[0])*(lambda q:q*q*q*(q*(6*q-15)+10))(min(1,max(0,(t-x[0])/(x[1]-x[0]))))
    h=np.diff(x);A=np.zeros((n,n));B=np.zeros_like(Y);A[0,0]=2*h[0];A[0,1]=h[0];B[0]=6*(Y[1]-Y[0])/h[0];A[-1,-1]=2*h[-1];A[-1,-2]=h[-1];B[-1]=-6*(Y[-1]-Y[-2])/h[-1]
    for i in range(1,n-1):A[i,i-1]=h[i-1];A[i,i]=2*(h[i-1]+h[i]);A[i,i+1]=h[i];B[i]=6*((Y[i+1]-Y[i])/h[i]-(Y[i]-Y[i-1])/h[i-1])
    M=np.linalg.solve(A,B)
    def f(t):
        t=min(max(t,x[0]),x[-1]);i=int(np.clip(np.searchsorted(x,t)-1,0,n-2));a=(x[i+1]-t)/h[i];b=(t-x[i])/h[i];return a*Y[i]+b*Y[i+1]+((a**3-a)*M[i]+(b**3-b)*M[i+1])*h[i]*h[i]/6
    return f
#                      u    dx    dy   dist  mx   my  lente roll  f
MOVIMENTI={
"dolly_in":          [(0, .35, .30,2.10,  0,   0,  32, -2,2.8),(1,  .02, .03, .98,  0,   0,  38, 0,4.0)],
"dolly_out":         [(0, .02, .02, .72,  0,   0,  38,  0,4.0),(1, -.55, .42,2.40,  0, .05,  30, 2,3.2)],
"orbita_dx":         [(0,-1.25,.30,1.45,  0,   0,  35, -3,2.8),(.5, -.2,.16,1.18,  0,   0,  37, 0,2.8),(1, .95,.22,1.30,  0,   0,  35, 3,2.8)],
"orbita_sx":         [(0, 1.25,.30,1.45,  0,   0,  35,  3,2.8),(.5,  .2,.16,1.18,  0,   0,  37, 0,2.8),(1,-.95,.22,1.30,  0,   0,  35,-3,2.8)],
"macro":             [(0,-.55,-.18, .52,-.22,-.12, 60, -4,2.0),(1,  .30, .16, .46, .20, .14,  60, 3,2.0)],
"frustata":          [(0, .30, .10,1.10, 2.6,  .1, 30,  6,4.0),(.32,.10,.05,1.04, .02, .0, 34, 0,4.0),(1,  .0,  .0, .96,  0,   0,  36, 0,4.0)],
"entra_schermo":     [(0, .30, .24,1.70,  0,   0,  34, -2,3.2),(.55,.06,.05, .92,  0,   0,  36, 0,4.0),(1,   0,   0, .30,  0,   0,  36, 0,5.6)],
"esce_schermo":      [(0,   0,   0, .30,  0,   0,  36,  0,5.6),(.45,.05,.04,.92,  0,   0,  36, 0,4.0),(1, -.42,.30,1.85,  0,   0,  33, 2,3.2)],
"sopra_spalla":      [(0, .95, .62,1.95,-.05,  0,  38,  2,2.4),(1,  .62, .40,1.35,  0,   0,  42, 1,2.4)],
"prima_persona":     [(0, .06, .55,1.50,  0,-.10,  28, -1,4.0),(.5,-.05,.44,1.22, .02,-.03,  30, 1,4.0),(1, .02, .34,1.02,  0,   0,  32, 0,4.0)],
"dall_alto":         [(0, .10,1.70,1.60,  0,   0,  32, -6,4.0),(1, -.04, .78,1.08,  0,   0,  36, 0,4.0)],
"cinematografico":   [(0,-.40, .12,1.55,  0, .04,  45, -1,2.0),(1, -.12, .06,1.12,  0,   0,  50, 0,2.0)],
"laterale_dx":       [(0,-1.10,.08,1.12,-.55, .0,  38,  0,2.8),(1, 1.00, .08,1.12, .45,  .0,  38, 0,2.8)],
"laterale_sx":       [(0, 1.10,.08,1.12, .55, .0,  38,  0,2.8),(1,-1.00, .08,1.12,-.45,  .0,  38, 0,2.8)],
"cambio_fuoco":      [(0, .60, .20,1.35,  0,   0,  50,  0,1.6),(1,  .40, .14,1.22,  0,   0,  50, 0,1.8)],
"gru_su":            [(0, .20,-.55,1.35,  0,  .1,  30,  0,4.0),(1, -.15,1.25,1.75,  0,-.05,  32, 0,4.0)],
"gru_giu":           [(0, .15,1.55,2.00,  0,-.05,  30,  0,4.0),(1,  .04, .06,1.02,  0,   0,  36, 0,4.0)],
"radente":           [(0,-1.45,-.42,1.30, .1,-.10, 26, -5,3.2),(.6,-.4,-.30,1.02, .0,-.02, 30,-2,3.2),(1,-.05,-.05, .92, 0,   0,  34, 0,3.6)],
"spirale":           [(0,-1.60,1.05,2.30,  0,   0,  28,-14,3.6),(.5, .75,.62,1.55,  0,   0,  32,-6,3.6),(1,  .05, .04, .95,  0,   0,  37, 0,4.0)],
"vertigo":           [(0, .04, .06,2.40,  0,   0,  85,  0,2.8),(1,  .02, .03, .86,  0,   0,  30, 0,2.8)],
"tilt_su":           [(0, .10,-.35,1.25,  0,-.75,  32,  0,3.2),(1,  .03,-.05,1.05,  0,  .02, 35, 0,3.6)],
"tilt_giu":          [(0, .10, .60,1.30,  0, .85,  32,  0,3.2),(1,  .03, .08,1.05,  0, -.02, 35, 0,3.6)],
"arco_basso":        [(0,-1.15,-.40,1.35, 0,  .10, 26, -4,4.0),(.5, .0,-.48,1.18,  0,  .06, 27, 0,4.0),(1,1.10,-.34,1.30, 0,  .06,  26, 4,4.0)],
"rullo":             [(0, .02, .02,1.60,  0,   0,  30, 32,4.0),(1,    0,   0, .98,  0,   0,  36, 0,4.0)],
"a_mano":            [(0, .10, .12,1.20, .02,-.02, 35,-1.2,2.8),(.25,.02,.16,1.16,-.03,.02, 35,.8,2.8),(.5,.12,.08,1.12,.02,.03, 35,-.6,2.8),(.75,.03,.13,1.08,-.02,-.02, 35,1.0,2.8),(1,.07,.10,1.04,0,0,35,0,2.8)],
"pendolo":           [(0,-.75, .10,1.15,  0,   0,  36, -5,2.8),(.5, .65,.18,1.05,  0,   0,  36, 5,2.8),(1, -.06, .06, .98,  0,   0,  37, 0,3.2)],
"rivelazione":       [(0,-2.10,.02,1.05, -.9,  0,  34,  0,2.4),(.55,-.55,.05,1.02,-.1, 0,  36, 0,2.8),(1,   0, .02, .97,  0,   0,  37, 0,3.6)],
"caduta":            [(0, .05,2.60,1.30,  0,  .3,  24, 18,5.6),(.5, .04,.70,1.15,  0,  .05, 30, 5,4.0),(1,   0, .02, .98,  0,   0,  36, 0,4.0)],
"avvicina_posa":     [(0, .85, .48,2.60, .1, .05,  35,  3,2.8),(.6, .08,.07,1.06,  0,   0,  37, 0,3.2),(1,  .02, .03, .99,  0,   0,  38, 0,3.6)],
"riflesso":          [(0, .55,-.62,1.55, .1,-.95,  40, -2,2.4),(.5, .30,-.46,1.30, .04,-.35, 38,-1,2.8),(1,  .04, .02, .98,  0,   0,  37, 0,3.6)],
"abbraccio_auto":    [(0,-1.05,-.10,1.60,-.2,  0,  28, -3,4.0),(.5,-.1, .06,1.35,  0,   0,  30, 0,4.0),(1, 1.00, .22,1.50, .15,  0,  28, 3,4.0)],
}
INVERSI={"dolly_in":"dolly_out","orbita_dx":"orbita_sx","laterale_dx":"laterale_sx","gru_su":"gru_giu","entra_schermo":"esce_schermo"}
class Camera:
    def __init__(s,nome,b,durata=4.,velocita=1.,distanza=1.,rotazione=1.,intensita=1.,riempi=1.06,limiti=None):
        K=MOVIMENTI[nome];s.b={k:np.asarray(v,float) if k in "crun" else float(v) for k,v in b.items()};s.d=durata;s.vel=velocita;s.lim=limiti
        f=K[-1];q=[[k[1]*intensita+f[1]*(1-intensita),k[2]*intensita+f[2]*(1-intensita),np.log((k[3]*intensita+f[3]*(1-intensita))*distanza),k[4]*intensita,k[5]*intensita,np.log(k[6]),k[7]*rotazione,np.log(k[8])] for k in K]
        s.f=_spline([k[0] for k in K],q);s.lung=len(K);s.riempi=riempi
        s.lato=s.b["w"] if s.b["w"]*16/9>=s.b["h"] else s.b["h"]*9/16      # quello che comanda il quadro verticale
    def __call__(s,t):
        u=min(1,max(0,t/s.d*s.vel));u=u if s.lung==2 else (lambda q:q*q*(3-2*q)*.55+q*.45)(u)
        dx,dy,ld,mx,my,ll,ro,lf=s.f(u);le=float(np.exp(ll));dist=float(np.exp(ld))*s.lato*s.riempi*le/SENSORE;b=s.b;w,h=b["w"],b["h"]
        su=min(w,h*1.4);pos=b["c"]+b["r"]*dx*su*1.2+b["u"]*dy*su+b["n"]*dist;mira=b["c"]+b["r"]*mx*w+b["u"]*my*h
        g=(np.sin(t*1.7+.4)*.0022+np.sin(t*.93)*.0030,np.sin(t*1.31+1.1)*.0026)            # respiro: mai del tutto ferma
        pos=pos+b["r"]*g[0]*su+b["u"]*g[1]*su
        if s.lim is not None: pos=np.minimum(np.maximum(pos,s.lim[0]),s.lim[1])
        return pos,mira,le,float(np.exp(lf)),float(np.linalg.norm(mira-pos)),float(ro)
def prova():
    b=dict(c=(0,0,1),r=(1,0,0),u=(0,0,1),n=(0,-1,0),w=.6,h=.34)
    for n in MOVIMENTI:
        c=Camera(n,b,4.);P=np.array([c(i/30)[0] for i in range(121)]);v=np.linalg.norm(np.diff(P,axis=0),axis=1)*30;a=np.abs(np.diff(v))*30
        assert np.isfinite(P).all() and a.max()<16*b["w"]*4,(n,a.max())
    return len(MOVIMENTI)
if __name__=="__main__": print(prova(),"movimenti, tutti senza scatti")
