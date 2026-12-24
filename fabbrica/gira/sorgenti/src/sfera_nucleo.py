"""sfera_nucleo.py · la sfera di Jarvis calcolata senza rumore (C + numpy, niente bpy): la usano set_sfera.py dentro Blender e serie_sfera.py per la serie delle schermate."""
import ctypes,os,math,subprocess,numpy as np
from concurrent.futures import ThreadPoolExecutor
Q=os.path.dirname(os.path.abspath(__file__));_so=Q+"/libsfera_nucleo.so";_c=Q+"/sfera_nucleo.c"
if not os.path.exists(_so) or os.path.getmtime(_so)<os.path.getmtime(_c)-1:
    subprocess.run(["gcc","-O3","-march=native","-ffast-math","-shared","-fPIC","-o",_so+f".{os.getpid()}",_c,"-lm"],check=True);os.replace(_so+f".{os.getpid()}",_so)
_L=ctypes.CDLL(_so);_fp=ctypes.POINTER(ctypes.c_float);_L.sfera_rendi.argtypes=[_fp,ctypes.c_int,ctypes.c_float,_fp,_fp,_fp,_fp,ctypes.c_int,ctypes.c_int,_fp,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int];_L.sfera_rendi.restype=None
PERIODO=152/30   # secondi di un ciclo: la serie delle schermate e la sfera vera sono la stessa cosa allo stesso istante
NOMI="phi voce forma rho iori iore passi guad rifl tras warp scala giro piega caust base lx ly lz onda nuc velo sfuma spes vort seta masc viola fili".split()
BASE=dict(phi=0,voce=0,forma=1,rho=.905,iori=1.06,iore=1.5,passi=28,guad=.88,rifl=1.,tras=1.,warp=1.15,scala=.84,giro=0,piega=.35,caust=1.,base=1.,lx=.55,ly=.62,lz=-.56,onda=0,nuc=2.0,velo=1.2,sfuma=1.,spes=.085,vort=1.25,seta=.36,masc=.05,viola=-.04,fili=13.)
# fondo · blu · azzurro · viola · ghiaccio · caustica   (lineare)
TINTE=dict(blu=((.0004,.005,.075),(.0004,.032,1.2),(.005,.26,4.1),(.60,.020,2.5),(1.3,3.0,5.6),(.008,.22,2.4)),
           verde=((.0008,.030,.016),(.001,.42,.09),(.02,2.0,.60),(.004,.85,.70),(1.7,5.2,2.7),(.010,1.15,.30)),
           ghiaccio=((.010,.018,.050),(.05,.14,.60),(.30,.75,2.2),(.40,.36,1.9),(2.6,3.6,5.2),(.30,.65,2.0)))
def tinta(c):
    """0 blu .. 1 verde, oppure un nome, oppure una lista (nome,nome,quanto)"""
    if isinstance(c,str): return np.array(TINTE[c],np.float32)
    if isinstance(c,(tuple,list)) and not isinstance(c[0],str):      # una terna r,g,b: si sceglie la ricetta piu' vicina (verde se domina il verde)
        r,g,b=[float(x) for x in c[:3]];u=max(0,min(1,(g-b)/max(g,b,1e-6)*2));k=max(0,min(1,(min(r,g,b)/max(r,g,b,1e-6)-.45)*2.2));x=tinta(u);return x*(1-k)+np.array(TINTE["ghiaccio"],np.float32)*k
    if isinstance(c,(tuple,list)): a,b,u=c;return np.array(TINTE[a],np.float32)*(1-u)+np.array(TINTE[b],np.float32)*u
    return np.array(TINTE["blu"],np.float32)*(1-c)+np.array(TINTE["verde"],np.float32)*c
_amb={}
def ambiente(f=None):
    """mappa del salone attorno alla sfera (equirettangolare lineare, centro verso -X)"""
    f=f or Q+"/sfera_ambiente.npy"
    if f not in _amb: _amb[f]=np.ascontiguousarray(np.load(f).astype(np.float32)) if os.path.exists(f) else studio()
    return _amb[f]
def piccola(e,k=8):
    q=id(e)
    if q not in _amb: h,w=e.shape[0]//k*k,e.shape[1]//k*k;x=e[:h,:w].reshape(h//k,k,w//k,k,3).mean((1,3)) if min(h,w)>=k*4 else e;x=np.minimum(x,9);y=np.pad(x,((1,1),(1,1),(0,0)),"edge");_amb[q]=np.ascontiguousarray((sum(y[1+i:y.shape[0]-1+i,1+j:y.shape[1]-1+j] for i in(-1,0,1) for j in(-1,0,1))/9).astype(np.float32))
    return _amb[q]
def studio(w=1024):
    """riserva: stanza scura con lame di luce calde e bianche"""
    h=w//2;az=(.5-(np.arange(w)+.5)/w)*2*np.pi;el=(.5-(np.arange(h)+.5)/h)*np.pi;A,E=np.meshgrid(az,el);x=-np.cos(E)*np.cos(A);y=-np.cos(E)*np.sin(A);z=np.sin(E);o=np.zeros((h,w,3),np.float32)+np.array((.012,.013,.017))
    g=lambda v,c,s:np.exp(-((v-c)/s)**2)
    def som(m,c): o[...]+=m[...,None]*np.array(c)
    som((z<0)*(.4+.6*g(z,0,.4)),(.045,.022,.011));som(g(z,.40,.010)*(x<.2),(26,15,7));som(g(z,-.02,.008)*(x<0),(14,8,4))
    som(g(y,.35,.030)*(z>.5)*(np.abs(x)<.75),(20,22,26));som(g(y,-.42,.024)*(z>.45)*(np.abs(x)<.7),(20,22,26));som(((np.abs(x-.25)<.20)&(np.abs(y)<.14)&(z>.7))*1.,(9,10,12));som(((np.abs(z-.18)<.22)&(np.abs(y+.45)<.05)&(x>0))*1.,(5,7,11))
    return np.ascontiguousarray(o.astype(np.float32))
_ex=ThreadPoolExecutor(2)
def base(cam,centro=(0,0,0),su=(0,0,1)):
    """terna (destra, alto, avanti) che guarda il centro"""
    a=np.array(centro,float)-np.array(cam,float);D=np.linalg.norm(a);a/=D;r=np.cross(a,su);r/=max(np.linalg.norm(r),1e-9);return np.array([r,np.cross(r,a),a]),D
def rendi(N,cam,raggio=1.,centro=(0,0,0),m=1.0,tinte="blu",env=None,su=(0,0,1),**k):
    """-> immagine N x N x 4 lineare (riga 0 in alto), base, distanza in raggi"""
    P=dict(BASE);P.update(k);p=np.zeros(32+18,np.float32);p[:len(NOMI)]=[P[n] for n in NOMI];p[32:]=(tinta(tinte) if not isinstance(tinte,np.ndarray) else tinte).ravel();B,D=base(cam,centro,su);D=max(D/raggio,1.03);ro=(-B[2]*D).astype(np.float32);b=B.astype(np.float32).ravel();e=ambiente(env) if not isinstance(env,np.ndarray) else env
    e2=piccola(e);o=np.zeros((N,N,4),np.float32);f=lambda a:a.ctypes.data_as(_fp);n=16;q=[(i*N//n,(i+1)*N//n) for i in range(n)]
    list(_ex.map(lambda r:_L.sfera_rendi(f(o),N,m,f(ro),f(b),f(p),f(e),e.shape[1],e.shape[0],f(e2),e2.shape[1],e2.shape[0],*r),q));return o,B,D
def agx(c):
    M=np.array([[.842479062253094,.0784335999999992,.0792237451477643],[.0423282422610123,.878468636469772,.0791661274605434],[.0423756549057051,.0784336,.879142973793104]],np.float32);I=np.array([[1.19687900512017,-.0980208811401368,-.0990297440797205],[-.0528968517574562,1.15190312990417,-.0989611768448433],[-.0529716355144438,-.0980434501171241,1.15107367264116]],np.float32)
    c=np.clip(c,1e-10,None)@M.T;c=np.clip((np.log2(np.maximum(c,1e-10))+12.47393)/(4.026069+12.47393),0,1);x2=c*c;x4=x2*x2;return (15.5*x4*x2-40.14*x4*c+31.96*x4-6.868*x2*c+.4298*x2+.1191*c-.00232)@I.T
def sviluppo(a,esp=.15,sat=1.18,contr=1.12,bagliore=.11):
    """stesso sviluppo delle riprese (comune_v1.sviluppa)"""
    import cv2
    a=np.clip(a,0,400)*2**esp
    if bagliore: h=a.shape[0];y=sum(cv2.GaussianBlur(np.minimum(a,40),(0,0),h*s)*w for s,w in((.008,.4),(.03,.3),(.09,.3)));a=a*(1-bagliore)+y*bagliore*1.6
    c=np.clip(agx(a),0,1);g=(c@np.array([.2126,.7152,.0722],np.float32))[...,None];c=g+(c-g)*sat;return np.clip(.42+(c-.42)*contr,0,1)
