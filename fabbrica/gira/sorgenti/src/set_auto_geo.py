"""set_auto_geo.py · attrezzi di geometria per le auto (agente AUTO): lamiere con bordo arrotolato che seguono una superficie, profili lungo un percorso, tornitura, scatole raggiate; normali sempre vere"""
from comune_v1 import *
import bmesh
try: from mathutils.geometry import delaunay_2d_cdt
except ImportError:      # solo per le anteprime fuori da Blender
    from scipy.spatial import Delaunay
    def delaunay_2d_cdt(P,ed,fa,ty,eps,ids=True): q=np.array([tuple(p) for p in P]);return [Vector(p) for p in q],None,[tuple(int(i) for i in t) for t in Delaunay(q).simplices],[[i] for i in range(len(q))],None,None
def curva(P,mono=True):
    """curva liscia per punti (x,y): vettoriale, fuori dai limiti prosegue dritta"""
    X=np.array([p[0] for p in P],float);Y=np.array([p[1] for p in P],float);h=np.diff(X);d=np.diff(Y)/h;m=np.empty(len(X));m[0],m[-1]=d[0],d[-1];a,b=d[:-1],d[1:]
    if len(X)>2:
        if mono: w1=2*h[1:]+h[:-1];w2=h[1:]+2*h[:-1];ok=a*b>0;m[1:-1]=np.where(ok,(w1+w2)/(w1/np.where(ok,a,1)+w2/np.where(ok,b,1)),0)
        else: m[1:-1]=(a*h[1:]+b*h[:-1])/(h[1:]+h[:-1])
    def f(x):
        x=np.asarray(x,float);c=np.clip(x,X[0],X[-1]);i=np.clip(np.searchsorted(X,c,side="right")-1,0,len(X)-2);t=(c-X[i])/h[i];t2=t*t;t3=t2*t
        y=(2*t3-3*t2+1)*Y[i]+(t3-2*t2+t)*h[i]*m[i]+(-2*t3+3*t2)*Y[i+1]+(t3-t2)*h[i]*m[i+1];return y+np.where(x<X[0],(x-X[0])*m[0],0)+np.where(x>X[-1],(x-X[-1])*m[-1],0)
    return f
def rampa_dolce(q,k=.12):
    """0→1 lineare con i due spigoli raccordati (k = meta' larghezza del raccordo)"""
    q=np.asarray(q,float);return np.where(q<=-k,0,np.where(q<k,(q+k)**2/(4*k),np.where(q<=1-k,q,np.where(q<1+k,1-(1+k-q)**2/(4*k),1.))))
def liscia(x,a,b): t=np.clip((np.asarray(x,float)-a)/(b-a),0,1);return t*t*(3-2*t)
def arr(P,r=0,n=6,chiuso=True):
    """poligono [(x,y[,raggio])] con i vertici raccordati"""
    N=len(P);out=[]
    for i,p in enumerate(P):
        q=np.array(p[:2],float);rr=p[2] if len(p)>2 else r
        if rr<=0 or (not chiuso and i in(0,N-1)): out.append(tuple(q));continue
        a=np.array(P[i-1][:2],float)-q;b=np.array(P[(i+1)%N][:2],float)-q;la,lb=np.linalg.norm(a),np.linalg.norm(b);a/=la;b/=lb;c=float(np.clip(a@b,-1,1));an=math.acos(c)
        if an>math.pi-.02: out.append(tuple(q));continue
        t=min(rr/math.tan(an/2),.49*la,.49*lb);rr=t*math.tan(an/2);bi=(a+b)/np.linalg.norm(a+b);ce=q+bi*rr/math.sin(an/2);u=(q+a*t-ce)/rr;v=(q+b*t-ce)/rr;w=math.acos(float(np.clip(u@v,-1,1)));k=max(2,int(math.ceil(n*w/(math.pi/2))))
        for j in range(k+1): s=j/k;d=(math.sin((1-s)*w)*u+math.sin(s*w)*v)/math.sin(w);out.append(tuple(ce+d*rr))
    return out
def fitto(P,passo,chiuso=True):
    """aggiunge punti lungo i lati lunghi"""
    out=[];N=len(P)
    for i in range(N if chiuso else N-1):
        a,b=np.array(P[i],float),np.array(P[(i+1)%N],float);k=max(1,int(math.ceil(np.linalg.norm(b[:2]-a[:2])/passo)));out+=[tuple(a+(b-a)*j/k) for j in range(k)]
    if not chiuso: out.append(tuple(P[-1]))
    return out
def cerchio(cx,cy,r,n=48,ry=None): return [(cx+r*math.cos(2*math.pi*i/n),cy+(ry or r)*math.sin(2*math.pi*i/n)) for i in range(n)]
def _area(P): P=np.asarray(P,float);x,y=P[:,0],P[:,1];return .5*float(np.sum(x*np.roll(y,-1)-np.roll(x,-1)*y))
def _dentro(P,Q):
    """quali punti Q stanno nel poligono P"""
    P=np.asarray(P,float);Q=np.asarray(Q,float);x,y=Q[:,0][:,None],Q[:,1][:,None];x0,y0=P[:,0][None],P[:,1][None];x1,y1=np.roll(P[:,0],-1)[None],np.roll(P[:,1],-1)[None]
    c=((y0>y)!=(y1>y))&(x<(x1-x0)*(y-y0)/np.where(y1==y0,1e-12,y1-y0)+x0);return c.sum(1)%2==1
def _dist(P,Q):
    P=np.asarray(P,float);Q=np.asarray(Q,float);A=P[None];B=np.roll(P,-1,0)[None];q=Q[:,None];d=B-A;t=np.clip(((q-A)*d).sum(2)/np.maximum((d*d).sum(2),1e-14),0,1);return np.sqrt((((A+d*t[...,None])-q)**2).sum(2)).min(1)
def _fuori(P):
    """normale 2D verso l'esterno a ogni vertice di un poligono antiorario (con correzione d'angolo)"""
    P=np.asarray(P,float);a=P-np.roll(P,1,0);b=np.roll(P,-1,0)-P;a/=np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12);b/=np.maximum(np.linalg.norm(b,axis=1,keepdims=True),1e-12);na=np.c_[a[:,1],-a[:,0]];nb=np.c_[b[:,1],-b[:,0]];n=na+nb;n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-9);k=1/np.clip((n*na).sum(1),.5,1);return n,k
def deriva(sup,u,v,seg=1,h=1e-4):
    """punto, normale esterna, tangenti di una superficie vettoriale"""
    p=sup(u,v);du=(sup(u+h,v)-sup(u-h,v))/(2*h);dv=(sup(u,v+h)-sup(u,v-h))/(2*h);n=np.cross(du,dv);n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-12);return p,n*seg,du,dv
def normali_ang(V,F,ang=38):
    """normali per angolo di faccia: lisce sotto 'ang' gradi, vive sopra"""
    V=np.asarray(V,float);cf=np.concatenate([np.full(len(f),i) for i,f in enumerate(F)]);cv=np.concatenate([np.asarray(f) for f in F]);nx=np.concatenate([np.roll(np.asarray(f),-1) for f in F])
    fn=np.zeros((len(F),3));np.add.at(fn,cf,np.cross(V[cv],V[nx]));ln=np.linalg.norm(fn,axis=1,keepdims=True);un=fn/np.maximum(ln,1e-14)
    o=np.argsort(cv,kind="stable");sv=cv[o];st=np.r_[0,np.flatnonzero(np.diff(sv))+1];cnt=np.diff(np.r_[st,len(sv)]);inizio=np.repeat(st,cnt);k=np.repeat(cnt,cnt);tot=int(k.sum());ia=np.repeat(np.arange(len(sv)),k);off=np.arange(tot)-np.repeat(np.r_[0,np.cumsum(k)[:-1]],k);ib=np.repeat(inizio,k)+off
    fa,fb=cf[o][ia],cf[o][ib];ok=(un[fa]*un[fb]).sum(1)>math.cos(math.radians(ang));R=np.zeros((len(sv),3));np.add.at(R,ia[ok],fn[fb[ok]]);R/=np.maximum(np.linalg.norm(R,axis=1,keepdims=True),1e-14);out=np.empty_like(R);out[o]=R;return out
class Pz:
    """accumula pezzi con le loro normali; fine() ne fa un oggetto; gemello() lo specchia (y → −y)"""
    def __init__(s,n): s.n=n;s.V=[];s.F=[];s.L=[];s.M=[];s.mat=[];s.k=0
    def _im(s,m):
        if m not in s.mat: s.mat.append(m)
        return s.mat.index(m)
    def metti(s,V,F,m,N=None,ang=38,specchia=False,T=None):
        """N = normali per vertice (se mancano: per angolo). T = Matrix 4x4 facoltativa"""
        V=np.asarray(V,float).reshape(-1,3)
        if not len(F): return s
        L=normali_ang(V,F,ang) if N is None else np.asarray(N,float)[np.concatenate([np.asarray(f) for f in F])]
        if T is not None: R=np.array(T);V=V@R[:3,:3].T+R[:3,3];L=L@np.linalg.inv(R[:3,:3]);L/=np.maximum(np.linalg.norm(L,axis=1,keepdims=True),1e-12)
        s.F+=[tuple(int(i)+s.k for i in f) for f in F];s.V.append(V);s.L.append(L);s.M+=[s._im(m)]*len(F);s.k+=len(V)
        if specchia:
            c=np.cumsum([0]+[len(f) for f in F]);G=[tuple(reversed(f)) for f in F];ix=np.concatenate([np.arange(c[i],c[i+1])[::-1] for i in range(len(F))]);s.F+=[tuple(int(i)+s.k for i in f) for f in G];s.V.append(V*(1,-1,1));s.L.append(L[ix]*(1,-1,1));s.M+=[s._im(m)]*len(F);s.k+=len(V)
        return s
    def unisci(s,q,T=None):
        """aggiunge un altro Pz, trasformato da T (Matrix 4x4)"""
        V=np.concatenate(q.V);L=np.concatenate(q.L)
        if T is not None: R=np.array(T);V=V@R[:3,:3].T+R[:3,3];L=L@np.linalg.inv(R[:3,:3]);L/=np.maximum(np.linalg.norm(L,axis=1,keepdims=True),1e-12)
        s.F+=[tuple(i+s.k for i in f) for f in q.F];s.V.append(V);s.L.append(L);s.M+=[s._im(q.mat[i]) for i in q.M];s.k+=len(V);return s
    def piatto(s): return dict(V=np.concatenate(s.V).astype(np.float32),L=np.concatenate(s.L).astype(np.float32),I=np.concatenate([np.asarray(f) for f in s.F]).astype(np.int32),n=np.array([len(f) for f in s.F],np.int32),M=np.array(s.M,np.int32),mat=list(s.mat))
    def fine(s,padre=None,col=None,orig=(0,0,0),specchio=False,nome=None): return posa(s.piatto(),nome or s.n,padre,col,orig,specchio)
def posa(d,nome,padre=None,col=None,orig=(0,0,0),specchio=False):
    V,L,I,n,M=d["V"].copy(),d["L"].copy(),d["I"],d["n"],d["M"];st=np.r_[0,np.cumsum(n)[:-1]]
    if specchio: ix=np.repeat(st+n-1,n)-(np.arange(len(I))-np.repeat(st,n));I=I[ix];L=L[ix]*np.float32((1,-1,1));V*=np.float32((1,-1,1))
    me=bpy.data.meshes.new(nome);me.vertices.add(len(V));me.vertices.foreach_set("co",(V-np.float32(orig)).ravel());me.loops.add(len(I));me.loops.foreach_set("vertex_index",I);me.polygons.add(len(n));me.polygons.foreach_set("loop_start",st.astype(np.int32));[me.materials.append(m) for m in d["mat"]];me.polygons.foreach_set("material_index",M);me.polygons.foreach_set("use_smooth",np.ones(len(n),bool));me.update(calc_edges=True);me.normals_split_custom_set(L.tolist());o=bpy.data.objects.new(nome,me);link(o,col);o.location=orig
    if padre is not None: o.parent=padre
    return o
def loft(S,chiuso=True,tappi=True):
    """anelli di punti (k,m,3) cuciti"""
    S=np.asarray(S,float);k,m=S.shape[:2];F=[(i*m+j,i*m+(j+1)%m,(i+1)*m+(j+1)%m,(i+1)*m+j) for i in range(k-1) for j in range(m if chiuso else m-1)]
    if tappi and chiuso: F+=[tuple(range(m-1,-1,-1)),tuple((k-1)*m+j for j in range(m))]
    return S.reshape(-1,3),F
# ---------------------------------------------------------------- forme (ritornano V,F[,N])
def panno(P,sup,H=(),sp=.016,r=.0035,nr=3,passo=.05,seg=1,w=None,righe=(),passo_b=None,colonne=()):
    """lamiera: P contorno 2D (gia' raccordato), H fori, sup(u,v)->Nx3; bordo arrotolato di raggio r e profondo sp. w(u,v)->0/1 dice dove il bordo e' arrotolato. seg=+1 se du×dv esce, -1 altrimenti"""
    P=[tuple(p[:2]) for p in P]
    if _area(P)<0: P=P[::-1]
    pb=passo_b or passo;anelli=[(np.array(fitto(P,pb)),1)]
    for h in H:
        h=[tuple(p[:2]) for p in h]
        if _area(h)>0: h=h[::-1]          # i fori girano al contrario: 'fuori' = verso il vuoto del foro
        anelli.append((np.array(fitto(h,pb)),-1))
    VV=[];NN=[];FF=[];base=0;din=[];idx=[]
    for Q,_ in anelli:
        n2,k=_fuori(Q);ww=np.ones(len(Q)) if w is None else np.asarray(w(Q[:,0],Q[:,1]),float)*np.ones(len(Q));m=len(Q)
        st=[(0.,sp)]+[(r*(1-math.cos(a)),r*(1-math.sin(a))) for a in np.linspace(0,math.pi/2,nr+1)];an=[0.]+list(np.linspace(0,math.pi/2,nr+1))
        if r<=0: st=[(0.,0.)];an=[math.pi/2]
        for (ins,de),a in zip(st,an):
            q=Q-n2*(k*ins*ww)[:,None];p,N,du,dv=deriva(sup,q[:,0],q[:,1],seg);o3=du*n2[:,:1]+dv*n2[:,1:];o3/=np.maximum(np.linalg.norm(o3,axis=1,keepdims=True),1e-12);aa=np.where(ww>.5,a,math.pi/2)[:,None];VV.append(p-N*(de*ww)[:,None]);NN.append(np.cos(aa)*o3+np.sin(aa)*N)
        for j in range(len(st)-1):
            a0=base+j*m
            for i in range(m):
                i2=(i+1)%m
                if ww[i]<.5 and ww[i2]<.5: continue
                f=(a0+i,a0+i2,a0+m+i2,a0+m+i);FF.append(f if seg>0 else f[::-1])
        din.append(Q-n2*(k*(r if r>0 else 0)*ww)[:,None]);idx.append(np.arange(base+(len(st)-1)*m,base+len(st)*m));base+=len(st)*m
    Q0=din[0];lo,hi=Q0.min(0),Q0.max(0);us=np.linspace(lo[0],hi[0],max(2,int((hi[0]-lo[0])/passo)+2))[1:-1];vs=np.linspace(lo[1],hi[1],max(2,int((hi[1]-lo[1])/passo)+2))[1:-1];us=np.array(sorted([v for v in us if all(abs(v-x)>passo*.35 for x in colonne)]+[x for x in colonne if lo[0]<x<hi[0]]));vs=np.array(sorted([v for v in vs if all(abs(v-x)>passo*.35 for x in righe)]+[x for x in righe if lo[1]<x<hi[1]]))
    G=np.array([(u,v) for v in vs for u in us]) if len(us) and len(vs) else np.zeros((0,2))
    if len(G):
        ok=_dentro(Q0,G)&(_dist(Q0,G)>passo*.22)
        for D in din[1:]: ok&=~_dentro(D,G)&(_dist(D,G)>passo*.22)
        G=G[ok]
    pts=np.concatenate(din+[G]);ids=np.concatenate(idx+[np.arange(base,base+len(G))]);ed=[];c=0
    for D in din: ed+=[(c+i,c+(i+1)%len(D)) for i in range(len(D))];c+=len(D)
    if len(G): p,N,_,_=deriva(sup,G[:,0],G[:,1],seg);VV.append(p);NN.append(N);base+=len(G)
    vo,_,tr,ov,_,_=delaunay_2d_cdt([Vector(x) for x in pts],ed,[],0,1e-7,True);mp=[]
    for i,v in enumerate(vo):
        if ov[i]: mp.append(int(ids[ov[i][0]]))
        else: q=np.array([[v[0],v[1]]]);p,N,_,_=deriva(sup,q[:,0],q[:,1],seg);VV.append(p);NN.append(N);mp.append(base);base+=1
    vo=np.array([tuple(v) for v in vo]);T=np.array([t for t in tr if len(t)==3]);C=vo[T].mean(1);ok=_dentro(din[0],C)
    for D in din[1:]: ok&=~_dentro(D,C)
    for t in T[ok]:
        a,b,c=vo[t];s=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
        if abs(s)<1e-12: continue
        f=(mp[t[0]],mp[t[1]],mp[t[2]])
        if len(set(f))==3: FF.append(f if (s>0)==(seg>0) else f[::-1])
    return np.concatenate(VV),FF,np.concatenate(NN)
def griglia(sup,U,W,seg=1):
    """superficie a maglia regolare"""
    U=np.asarray(U,float);W=np.asarray(W,float);uu,ww=np.meshgrid(U,W,indexing="ij");p,N,_,_=deriva(sup,uu.ravel(),ww.ravel(),seg);m=len(W);F=[]
    for i in range(len(U)-1):
        for j in range(m-1): f=(i*m+j,(i+1)*m+j,(i+1)*m+j+1,i*m+j+1);F.append(f if seg>0 else f[::-1])
    return p,F,N
def spazza(C,prof,B,chiuso=False,tappi=True,prof_chiuso=True,gira=False):
    """profilo 2D [(a,b)] lungo la linea C (Nx3). B = direzione 'b' (una o una per punto); 'a' = B × tangente"""
    C=np.asarray(C,float);n=len(C);B=np.broadcast_to(np.asarray(B,float),(n,3)).copy()
    if chiuso: d0=C-np.roll(C,1,0);d1=np.roll(C,-1,0)-C
    else: d=np.diff(C,axis=0);d0=np.r_[d[:1],d];d1=np.r_[d,d[-1:]]
    d0/=np.maximum(np.linalg.norm(d0,axis=1,keepdims=True),1e-12);d1/=np.maximum(np.linalg.norm(d1,axis=1,keepdims=True),1e-12);t=d0+d1;t/=np.maximum(np.linalg.norm(t,axis=1,keepdims=True),1e-12);k=1/np.clip((t*d0).sum(1),.4,1)
    B-=t*(B*t).sum(1,keepdims=True);B/=np.maximum(np.linalg.norm(B,axis=1,keepdims=True),1e-12);A=np.cross(B,t);P=np.asarray(prof,float);m=len(P);V=(C[:,None]+A[:,None]*(P[None,:,:1]*k[:,None,None])+B[:,None]*P[None,:,1:]).reshape(-1,3);F=[]
    for i in range(n if chiuso else n-1):
        i2=(i+1)%n
        for j in range(m if prof_chiuso else m-1): j2=(j+1)%m;F.append((i*m+j,i*m+j2,i2*m+j2,i2*m+j))
    if tappi and not chiuso and prof_chiuso: F+=[tuple(range(m-1,-1,-1)),tuple((n-1)*m+j for j in range(m))]
    if gira: F=[f[::-1] for f in F]
    return V,F
def giro(prof,n=48,c=(0,0,0),asse=(1,0,0),chiuso=False,da=0,a=2*math.pi):
    """tornitura: prof [(raggio, quota lungo l'asse)]"""
    z=Vector(asse).normalized();x=Vector((0,0,1)) if abs(z.z)<.9 else Vector((1,0,0));y=z.cross(x).normalized();x=y.cross(z);R=np.array([x[:],y[:],z[:]]);P=np.asarray(prof,float);m=len(P);pieno=abs(a-da-2*math.pi)<1e-6;k=n if pieno else n+1;an=da+(a-da)*np.arange(k)/n
    V=np.stack([np.outer(np.cos(an),P[:,0]),np.outer(np.sin(an),P[:,0]),np.broadcast_to(P[:,1],(k,m))],-1).reshape(-1,3)@R+np.array(c,float);F=[]
    for i in range(n):
        i2=(i+1)%k
        for j in range(m if chiuso else m-1): j2=(j+1)%m;F.append((i*m+j,i2*m+j,i2*m+j2,i*m+j2))
    # poli: triangoli degeneri fusi
    W,inv=np.unique(np.round(V,7),axis=0,return_inverse=True);inv=inv.ravel();G=[]
    for f in F:
        g=[];[g.append(int(inv[i])) for i in f if int(inv[i]) not in g]
        if len(g)>2: G.append(tuple(g))
    return W,G
def scat(c,s,r=.004,n=3,rot=None):
    """scatola con spigoli raggiati, normali esatte. rot = Matrix/Euler/angolo z"""
    h=np.array(s,float)/2;r=min(r,h.min()*.999);V=[];N=[];th=[];ph=[]
    for q,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
        for i in range(n+1): th.append((math.pi/2*(q+i/n),sx,sy))
    for sz in(-1,1):
        for i in range(n+1): ph.append((math.pi/2*((i/n-1) if sz<0 else i/n),sz))
    for p,sz in ph:
        for t,sx,sy in th: v=(math.cos(p)*math.cos(t),math.cos(p)*math.sin(t),math.sin(p));N.append(v);V.append((sx*(h[0]-r)+r*v[0],sy*(h[1]-r)+r*v[1],sz*(h[2]-r)+r*v[2]))
    m=len(th);F=[(i*m+j,i*m+(j+1)%m,(i+1)*m+(j+1)%m,(i+1)*m+j) for i in range(len(ph)-1) for j in range(m)];F+=[(3*n+3,2*n+2,n+1,0)];k=(len(ph)-1)*m;F+=[(k,k+n+1,k+2*n+2,k+3*n+3)]
    V=np.array(V);N=np.array(N)
    if rot is not None: R=np.array(rot if isinstance(rot,Matrix) else (Matrix.Rotation(rot,3,"Z") if isinstance(rot,(int,float)) else rot.to_matrix()))[:3,:3];V=V@R.T;N=N@R.T
    return V+np.array(c,float),F,N
def tubetto(C,r,n=10,chiuso=False,tappi=True):
    """tubo lungo una linea 3D; r numero o uno per punto"""
    C=np.asarray(C,float);k=len(C);d=np.roll(C,-1,0)-np.roll(C,1,0) if chiuso else np.gradient(C,axis=0);d/=np.maximum(np.linalg.norm(d,axis=1,keepdims=True),1e-12);u=np.cross(d[0],(0,0,1.) if abs(d[0][2])<.9 else (1.,0,0));u/=np.linalg.norm(u);U=[u]
    for i in range(1,k): u=u-d[i]*(u@d[i]);u/=max(np.linalg.norm(u),1e-12);U.append(u)
    U=np.array(U);W=np.cross(d,U);R=np.broadcast_to(np.asarray(r,float),(k,));a=2*math.pi*np.arange(n)/n;V=(C[:,None]+(U[:,None]*np.cos(a)[None,:,None]+W[:,None]*np.sin(a)[None,:,None])*R[:,None,None]).reshape(-1,3);F=[]
    for i in range(k if chiuso else k-1):
        i2=(i+1)%k
        for j in range(n): j2=(j+1)%n;F.append((i*n+j,i*n+j2,i2*n+j2,i2*n+j))
    if tappi and not chiuso: F+=[tuple(range(n-1,-1,-1)),tuple((k-1)*n+j for j in range(n))]
    return V,F
def prisma(P,z0,z1,b=0,nb=2):
    """estrude il poligono P (x,y) da z0 a z1 con smusso tondo b sul lato z1. In coordinate locali"""
    P=[tuple(p[:2]) for p in P]
    if _area(P)<0: P=P[::-1]
    P=np.array(P);n2,k=_fuori(P);m=len(P);liv=[(0,z0)]+([(b*(1-math.cos(a)),z1-b+b*math.sin(a)) for a in np.linspace(0,math.pi/2,nb+1)] if b else [(0,z1)]);V=[];F=[]
    for ins,z in liv: q=P-n2*(k*ins)[:,None];V+=[(x,y,z) for x,y in q]
    for i in range(len(liv)-1): F+=[(i*m+j,i*m+(j+1)%m,(i+1)*m+(j+1)%m,(i+1)*m+j) for j in range(m)]
    q=np.array(V)[-m:,:2]
    vo,_,tr,ov,_,_=delaunay_2d_cdt([Vector(x) for x in q],[(i,(i+1)%m) for i in range(m)],[],1,1e-7,True)
    b0=(len(liv)-1)*m;ok=_dentro(q,np.array([np.mean([vo[i][:] for i in t],0) for t in tr])) if tr else []
    for t,y in zip(tr,ok):
        if y: g=[ov[i][0] for i in t];F.append(tuple(b0+i for i in g));F.append(tuple(reversed(g)))
    return np.array(V),F
