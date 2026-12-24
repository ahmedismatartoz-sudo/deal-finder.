"""interp.py · ricostruisce i fotogrammi mancanti di una ripresa Blender: porta i due vicini veri nella posa giusta con profondita' + telecamera (e gruppi mossi), poi li fonde dove si vedono davvero.
R=Ripresa('s01','/…/resa/s01');  R.fondo(i,W,H) -> float32 HxWx4 (bgr 0..255 gia' premoltiplicato, alpha 0..1), i = sessantesimi di secondo del film"""
import os,json,re,ctypes,numpy as np,cv2
cv2.setNumThreads(1)
_L=ctypes.CDLL(os.path.dirname(os.path.abspath(__file__))+'/nucleo.so');_p=lambda a: None if a is None else a.ctypes.data_as(ctypes.c_void_p);_f=ctypes.c_float
f32=lambda a: np.ascontiguousarray(a,np.float32)
VUOTO=1e9
def raster(z,g,ks,A,kt,zb,gb,rap=1.045): h,w=z.shape;H,W=zb.shape;_L.raster(_p(z),_p(g),w,h,_p(f32(ks)),_p(f32(A)),_p(f32(kt)),W,H,_p(zb),_p(gb),_f(rap))
def riempi(zb,gb): H,W=zb.shape;_L.riempi(_p(zb),_p(gb),W,H,_f(VUOTO*.5))
def mappe(zb,gb,kti,B,ks,zs,t0=.02,t1=.05):
    H,W=zb.shape;h,w=zs.shape;x,y,v=[np.empty((H,W),np.float32) for _ in range(3)];_L.mappe(_p(zb),_p(gb),W,H,_p(f32(kti)),_p(f32(B)),_p(f32(ks)),_p(zs),w,h,_f(t0),_f(t1),_p(x),_p(y),_p(v));return x,y,v
def campiona(im,x,y,pe,out): h,w=im.shape[:2];x,y,pe=f32(x),f32(y),f32(pe);_L.campiona(_p(im),w,h,_p(x),_p(y),_p(pe),ctypes.c_size_t(x.size),_p(out));return out
def dilata(z,g,r,rap=1.05): h,w=z.shape;r=f32(r);zo=np.empty_like(z);go=np.empty(z.shape,np.uint8);_L.dilata(_p(z),_p(g),_p(r),w,h,_f(rap),_p(zo),_p(go));return zo,go
def pagina(im,inv,x0,y0,x1,y1,raggio,bordo=0.):
    h,w=im.shape[:2];o=np.zeros((y1-y0,x1-x0,4),np.float32);pr=np.zeros((y1-y0,x1-x0),np.float32);inv=np.ascontiguousarray(inv,np.float64);_L.pagina(_p(im),w,h,_p(inv),len(inv),x0,y0,x1,y1,_p(o),_p(pr),_f(raggio),_f(bordo));return o,pr
class Ripresa:
    def __init__(s,nome,cart):
        s.nome,s.cart=nome,cart;C=json.load(open(cart+'/camera.json'));s.i0=C['da'];s.V=np.array(C['v'],float).reshape(-1,4,4);s.P=np.array(C['p'],float).reshape(-1,4,4);s.n=len(s.V);s.fu=np.array(C['f'],float);s.dia=np.array(C['d'],float);s.le=np.array(C['l'],float)/1000
        s.sch={k:np.array(v,float).reshape(-1,4,3) for k,v in C.get('schermi',{}).items()};s.raggi=C.get('raggi',{});s.luce=C.get('luce') or [0]*s.n
        m=C.get('mossi') or {};s.M=[np.repeat(np.eye(4)[None],s.n,0)]+[np.array(m[k],float).reshape(-1,4,4) for k in sorted(m,key=int)];s.C={};s.D={};s.R={};s.TMAX=10;s.leggi()
    def leggi(s):
        s.T={}
        for f in os.listdir(s.cart):
            q=re.fullmatch(r'(\d+\.\d+)\.(png|jpg)',f)
            if q and os.path.exists(f'{s.cart}/prof/{q[1]}.png'): s.T[round(float(q[1])*60)]=f'{s.cart}/{f}'
        s.ist=sorted(s.T)
    def k(s,i): return int(min(max(round(i)-s.i0,0),s.n-1))
    def proie(s,i): P=s.P[s.k(i)];return np.array([P[0,0],P[1,1],P[0,2],P[1,2]])
    def inv(s,i): a=s.proie(i);return np.array([1/a[0],1/a[1],a[2],a[3]])
    def passa(s,i,j):
        """matrici 3x4 camera(i) -> camera(j), una per gruppo mosso"""
        a,b=s.k(i),s.k(j);Vi=np.linalg.inv(s.V[a]);r=[]
        for M in s.M:
            try: X=M[b]@np.linalg.inv(M[a])
            except np.linalg.LinAlgError: X=np.eye(4)
            r.append((s.V[b]@X@Vi)[:3])
        return np.array(r)
    def coc(s,i,z,H):
        """diametro della macchia di sfocatura in pixel, per profondita' z"""
        k=s.k(i);N,f,F=s.dia[k],s.le[k],max(s.fu[k],s.le[k]*1.05)
        return 0*z if N<=0 else (f/N)*np.abs(z-F)/(z*(F-f))*s.P[k][1,1]*H/2
    def grezzo(s,i):
        """fotogramma vero com'e' uscito da Blender + profondita', gruppi e profondita' allargata sugli aloni"""
        if i in s.C: return s.C[i]
        p=s.T[i];b=os.path.splitext(p)[0];q=os.path.basename(b)
        if p.endswith('.jpg'): im=np.dstack([cv2.imread(p),cv2.imread(b+'.a.png',0)]).astype(np.float32)
        else: im=cv2.imread(p,-1).astype(np.float32)
        im[...,3]/=255;z=cv2.imread(f'{s.cart}/prof/{q}.png',-1);Z=np.where(z>0,np.exp2(z.astype(np.float32)*(14/65535)-6),400).astype(np.float32);g=f'{s.cart}/prof/{q}.id.png';G=cv2.imread(g,-1) if len(s.M)>1 and os.path.exists(g) else None
        if G is not None and not G.any(): G=None
        h,w=Z.shape;ks=s.inv(i);cc=s.coc(i,Z,h);r=cc*.5+1.2
        # scia: quanto si sposta ogni punto mentre l'otturatore e' aperto
        g0=np.zeros(Z.shape,np.uint8) if G is None else G;y,x=np.mgrid[0:h,0:w].astype(np.float32);sp=0
        for j in(i-1,i+1): X,Y,_=mappe(Z,g0,ks,s.passa(i,j),s.proie(j),Z);sp=sp+np.hypot(X-x,Y-y)
        r=np.minimum(r+sp*.5*.55*.35,46*h/1280);Zd,Gd=dilata(Z,G,r);im[...,3]=liscia_alpha(im[...,3],cc,sp*.275);s.C[i]=(im,Z,g0,Zd,Gd)
        while len(s.C)>6: s.C.pop(next(iter(s.C)))
        return s.C[i]
    def vero(s,i):
        """come grezzo, ma il colore e' mediato coi due vicini riportati nella stessa posa: toglie il ribollire del rumore senza sfocare"""
        if i in s.D: return s.D[i]
        im,Z,G,Zd,Gd=s.grezzo(i);k=s.ist.index(i);h,w=Z.shape;H,W=im.shape[:2];ac,pe=im.copy(),np.ones((H,W),np.float32)
        for j in(k-1,k+1):
            if not 0<=j<len(s.ist) or abs(s.ist[j]-i)>s.TMAX: continue
            j=s.ist[j];Ij,_,_,Zj,_=s.grezzo(j);X,Y,v=mappe(Zd,Gd,s.inv(i),s.passa(i,j),s.proie(j),Zj)
            if (h,w)!=(H,W): X,Y,v=[cv2.resize(q,(W,H)) for q in(X,Y,v)];X=(X+.5)*W/w-.5;Y=(Y+.5)*H/h-.5
            o=campiona(Ij,X,Y,np.ones((H,W),np.float32),np.zeros((H,W,4),np.float32));e=np.abs(o-im);d=cv2.blur(np.maximum(e[...,:3].max(2),e[...,3]*60),(5,5));l=cv2.blur(im[...,:3].mean(2),(5,5));t=v*np.exp(-(d/(2.6+.045*l))**2)*.75;ac+=o*t[...,None];pe+=t
        ac/=pe[...,None];s.D[i]=(ac,Z,G,Zd,Gd)
        while len(s.D)>3: s.D.pop(next(iter(s.D)))
        return s.D[i]
    def residuo(s,a,b):
        """riflessi e bagliori non stanno sulla superficie: quel che resta fra i due vicini dopo la geometria e' un piccolo flusso liscio (pixel di a, meta' misura)"""
        if (a,b) in s.R: return s.R[a,b]
        Ia,Za,Ga,_,_=s.vero(a);Ib,_,_,Zb,_=s.vero(b);h,w=Za.shape;X,Y,v=mappe(Za,Ga,s.inv(a),s.passa(a,b),s.proie(b),Zb)
        ma=lambda q: cv2.resize(q,(w,h),interpolation=cv2.INTER_AREA) if q.shape[:2]!=(h,w) else q
        A,B=ma(Ia),cv2.remap(ma(Ib),X,Y,1,borderMode=1);v=v*(A[...,3]>.6)*(B[...,3]>.6);B=np.where(v[...,None]>.5,B,A)
        d=2 if w>400 else 1;gr=lambda q:(255*np.power(np.clip(cv2.resize(cv2.cvtColor(q[...,:3],cv2.COLOR_BGR2GRAY),(w//d,h//d),interpolation=cv2.INTER_AREA)/255,0,1),.6)).astype(np.uint8);ga,gb=gr(A),gr(B)
        D=cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST);D.setFinestScale(1);f=D.calc(ga,gb,None);yy,xx=np.mgrid[0:h//d,0:w//d].astype(np.float32);bl=lambda q:cv2.GaussianBlur(q,(0,0),2.5)
        e0=bl(np.abs(ga.astype(np.float32)-gb));e1=bl(np.abs(ga.astype(np.float32)-cv2.remap(gb,xx+f[...,0],yy+f[...,1],1,borderMode=1)));c=np.clip((e0-e1)/(e0+1.5)*2.2-.25,0,1)[...,None];m=14*w/720/d;l=np.linalg.norm(f,axis=2,keepdims=True)+1e-6;f=f*np.minimum(1,m/l)
        c=c*cv2.resize(v.astype(np.float32),(w//d,h//d),interpolation=cv2.INTER_AREA)[...,None];q=cv2.GaussianBlur(f*c,(0,0),3.);r=(q,d) if np.abs(q).max()>.35 else None;s.R[a,b]=r
        while len(s.R)>3: s.R.pop(next(iter(s.R)))
        return r
    def vicini(s,i):
        a=[k for k in s.ist if k<=i];b=[k for k in s.ist if k>=i];return (a[-1] if a else None),(b[0] if b else None)
    def fondo(s,i,W,H,a=None,b=None):
        if a is None and b is None: a,b=s.vicini(i)
        if a is None and b is None: return None
        if a is None: a=b
        if b is None: b=a
        kti,kt=s.inv(i),s.proie(i);F=[a] if a==b else [a,b];zb=np.full((H,W),VUOTO,np.float32);gb=np.zeros((H,W),np.uint8);D=[s.vero(k) for k in F]
        for k,(im,Z,G,Zd,Gd) in zip(F,D): raster(Zd,Gd,s.inv(k),s.passa(k,i),kt,zb,gb)
        riempi(zb,gb);u=0 if a==b else (i-a)/(b-a);m=[mappe(zb,gb,kti,s.passa(i,k),s.proie(k),q[3]) for k,q in zip(F,D)];fw=D[0][0].shape[1]/D[0][1].shape[1];out=np.zeros((H,W,4),np.float32)
        por=lambda q: q if fw==1 else (q+.5)*fw-.5
        if len(F)==1: x,y,v=m[0];campiona(D[0][0],por(x),por(y),np.ones((H,W),np.float32),out)
        else:
            (x0,y0,v0),(x1,y1,v1)=m;r=s.residuo(a,b)
            if r is not None:
                q,d=r;q=cv2.remap(q,(cv2.resize(x0,(W//2,H//2),interpolation=0)+.5)/d-.5,(cv2.resize(y0,(W//2,H//2),interpolation=0)+.5)/d-.5,1,borderMode=1)*d;q=cv2.resize(q,(W,H));x0=x0-u*q[...,0];y0=y0-u*q[...,1];x1=x1+(1-u)*q[...,0];y1=y1+(1-u)*q[...,1]
            sf=lambda v:v*np.maximum(.004,np.clip(2.2*morbida(v,W)-1.2,0,1));w0,w1=(1-u)*sf(v0),u*sf(v1);t=w0+w1;bu=t<.0008;w0=np.where(bu,1-u,w0/np.maximum(t,1e-6));w1=1-w0
            campiona(D[0][0],por(x0),por(y0),w0,out);campiona(D[1][0],por(x1),por(y1),w1,out)
            if bu.any(): out=ripara(out,bu)
        np.maximum(out,0,out=out);np.minimum(out[...,3],1,out=out[...,3]);return out
def liscia_alpha(a,cc,sp):
    """il bordo sfocato dei buchi esce granuloso (l'alpha non passa dalla riduzione rumore): si liscia quanto e' larga la sfocatura li' vicino"""
    h,w=a.shape;q=(h,w)!=cc.shape;f=h/cc.shape[0];b=(cv2.dilate(a,np.ones((3,3)))-cv2.erode(a,np.ones((3,3))))>.02
    if not b.any(): return a
    m=np.minimum(cv2.dilate(np.minimum(cc,60).astype(np.float32),np.ones((5,5)))+sp,60)*.20*f;m=cv2.resize(m,(w,h)) if q else m;m=cv2.blur(m,(9,9));out=a;S=[0,.8,1.6,3.2,6.4];P=a
    for k in range(1,len(S)):
        if (m>S[k-1]).sum()<20: break
        N=cv2.GaussianBlur(a,(0,0),S[k]);u=np.clip((m-S[k-1])/(S[k]-S[k-1]),0,1);out=np.where(m>S[k-1],P*(1-u)+N*u,out);P=N
    return out.astype(np.float32)
def morbida(v,W):
    """media larga (~60 px a 1080), a un quarto di misura"""
    h,w=v.shape;q=cv2.resize(v,(w//4,h//4),interpolation=cv2.INTER_AREA);r=max(3,int(15*W/1080)|1);q=cv2.blur(cv2.blur(cv2.copyMakeBorder(q,r,r,r,r,cv2.BORDER_CONSTANT,value=0),(r,r)),(r,r))[r:-r,r:-r];return cv2.resize(q,(w,h))
def ripara(o,bu):
    """zone che nessuno dei due vicini vede: colore preso dai bordi, a piramide (solo nel riquadro che serve)"""
    H,W=bu.shape;ys=np.flatnonzero(bu.any(1));xs=np.flatnonzero(bu.any(0));m=max(24,int(60*W/1080));y0,y1,x0,x1=max(0,ys[0]-m),min(H,ys[-1]+m),max(0,xs[0]-m),min(W,xs[-1]+m);O=o[y0:y1,x0:x1];B=cv2.dilate(bu[y0:y1,x0:x1].astype(np.uint8),np.ones((3,3)));h,w=B.shape
    ok=(1-B).astype(np.float32);g=lambda q,d:cv2.resize(q,(max(1,w//d),max(1,h//d)),interpolation=cv2.INTER_AREA);P=[(g(O*ok[...,None],2),g(ok,2))]
    for _ in range(6):
        c,q=P[-1]
        if min(q.shape)<4: break
        z=(max(1,q.shape[1]//2),max(1,q.shape[0]//2));P.append((cv2.resize(c,z,interpolation=cv2.INTER_AREA),cv2.resize(q,z,interpolation=cv2.INTER_AREA)))
    c,q=P[-1];r=c/np.maximum(q,1e-4)[...,None]
    for c,q in P[-2::-1]: r=cv2.resize(r,(c.shape[1],c.shape[0]));k=np.clip(q,0,1)[...,None];r=r*(1-k)+c/np.maximum(q,1e-4)[...,None]*k
    r=cv2.resize(r,(w,h));M=cv2.blur(B.astype(np.float32),(3,3))[...,None];o[y0:y1,x0:x1]=O*(1-M)+r*M;return o
