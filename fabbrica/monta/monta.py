#!/usr/bin/env python3
"""monta.py da a uscita.mp4 [fps=60] [larghezza=1080]     (secondi del film)     es: python3 monta.py 0 3.6 prove/x.mp4 30 540
Mette in fila le riprese di film.json: fotogrammi veri di Blender (cartella resa/<ripresa>, oppure FONTE=prove/ante), intermedi ricostruiti con profondita' e telecamera (motore/interp.py),
schermate vive nei buchi (prospettiva esatta, sfocatura della lente punto per punto, scia, bagliore, riflesso sul vetro), attacchi, grana, vignetta. Uscita anche .jpg con un solo istante: monta.py 2.5 2.5 x.jpg 60 1080
Lavora a pezzi di 1 s (uscita.pezzi/), riprendibile: rilanciandolo rifa' solo i secondi in cui qualcosa e' cambiato. Il browser passa da web.sh; se viene ucciso si riprova. Ambiente: FONTE cartella dei fotogrammi · OPERAI=2 · SENZA_UI=1 schermi scuri · CRF=16"""
import sys,os,json,time,math,hashlib,subprocess,shutil,signal
Q=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,Q+'/motore')
import numpy as np,cv2,interp
from misure import misura   # noqa
cv2.setNumThreads(1);FONTE=os.path.join(Q,os.environ.get('FONTE','resa'));OTT=.55   # semi-otturatore in sessantesimi (18,3 ms come in Blender)
ss=lambda x:(lambda x:x*x*(3-2*x))(min(1.,max(0.,x)))
SCALE=[.2,.25,.33,.4,.5,.6,.75,.9,1,1.25,1.5,1.75,2,2.5,3]
# ───────── lente
def disco(d):
    n=int(math.ceil(d))|1;n=max(3,n+(0 if n>=d+1 else 2));c=n//2;y,x=np.mgrid[-c:c+1,-c:c+1].astype(np.float32);k=np.clip(d/2+.5-np.hypot(x,y),0,1);return k/k.sum()
def macchia(L,d):
    """sfocatura a disco di diametro d pixel"""
    if d<1.05: return L
    s=max(1,int(d//9));h,w=L.shape[:2]
    if s==1: return cv2.filter2D(L,-1,disco(d),borderType=cv2.BORDER_REPLICATE)
    q=cv2.resize(L,(max(2,w//s),max(2,h//s)),interpolation=cv2.INTER_AREA);q=cv2.filter2D(q,-1,disco(d/s),borderType=cv2.BORDER_REPLICATE);return cv2.resize(q,(w,h),interpolation=cv2.INTER_CUBIC if s<4 else cv2.INTER_LINEAR)
def sfoca(L,coc,ma):
    v=coc[ma]
    if v.size==0: return L
    a,b=float(np.percentile(v,1)),float(np.percentile(v,99))
    if b<1.1: return L
    if b<max(a,.8)*1.22 or b-a<.7: return macchia(L,(a+b)/2)
    D=[0.];d=1.5
    while D[-1]<b: D.append(d);d*=1.75
    i0=max(0,max(k for k,x in enumerate(D) if x<=a or k==0));out=None;c=np.clip(coc,0,D[-1]);prev=macchia(L,D[i0])
    for k in range(i0,len(D)-1):
        nxt=macchia(L,D[k+1]);u=np.clip((c-D[k])/(D[k+1]-D[k]),0,1)
        out=prev*(1-u[...,None])+nxt*u[...,None] if out is None else np.where((c>D[k])[...,None],prev*(1-u[...,None])+nxt*u[...,None],out);prev=nxt
        if D[k+1]>=b: break
    return out
# ───────── schermi nello spazio
class Scena:
    """una ripresa + le sue pagine"""
    def __init__(s,nome,W,H):
        s.nome,s.W,s.H=nome,W,H;s.v=FILM['riprese'][nome];s.R=None;c=f"{FONTE}/{s.v.get('piatto',nome)}"   # la fabbrica usa la stessa ripresa in piu' video: 'piatto' = cartella, 't0' = da che secondo della ripresa si parte, 'velocita'
        s.t0,s.vel=s.v.get('t0'),s.v.get('velocita',1.)
        if os.path.exists(c+'/camera.json'):
            R=interp.Ripresa(nome,c)
            if R.ist: s.R=R
        s.mis={p:misura(Q,p) for p in s.v['schermi'].values()}
    def j(s,i): return i if s.t0 is None else (i-s.v['da']*60)*s.vel+s.t0*60
    def N(s,k,j):
        """frazione di pagina (u,v,1) -> pixel d'arrivo omogenei, terza riga = profondita' in metri"""
        R=s.R;a=R.k(j);q=R.sch[k][min(a,len(R.sch[k])-1)];o,ex,ey=q[0],q[1]-q[0],q[3]-q[0];M=(R.P[a]@R.V[a])[[0,1,3]];C=np.stack([M[:,:3]@ex,M[:,:3]@ey,M[:,:3]@o+M[:,3]],1);return np.array([[s.W/2,0,s.W/2],[0,-s.H/2,s.H/2],[0,0,1.]])@C
    def omo(s,k,x): j=math.floor(x);u=x-j;return s.N(k,j)*(1-u)+(s.N(k,j+1)*u if u>1e-6 else 0)
    def coc(s,i,z): return s.R.coc(i,np.maximum(z,1e-3),s.H)
    def vista(s,k,i):
        """che parte della pagina si vede e a che densita' serve: (x,y,w,h,scala) in pixel di pagina, piu' misure utili"""
        i=s.j(i);pg=s.v['schermi'].get(k);m=s.mis.get(pg)
        if not pg or s.R is None or k not in s.R.sch: return None
        if m is None: m=(1920,1080) if k=='monitor' else (720,1580)
        pw,ph=m;Hm=s.omo(k,i);W,H=s.W,s.H;pd=.06*W;X,Y=np.meshgrid(np.linspace(-pd,W+pd,31),np.linspace(-pd,H+pd,53));P=np.stack([X.ravel(),Y.ravel(),np.ones(X.size)])
        try: q=np.linalg.inv(Hm)@P
        except np.linalg.LinAlgError: return None
        ok=q[2]>1e-6;q=q[:,ok]
        if not q.size: return None
        z=1/q[2];u,v=q[0]*z,q[1]*z;st=1.6*max(W,H)/50;d=(u>-.02)&(u<1.02)&(v>-.02)&(v<1.02)
        # aggiunge gli angoli della pagina che cadono nell'inquadratura (schermi piccoli)
        A=Hm@np.array([[0,1,1,0,.5],[0,0,1,1,.5],[1,1,1,1,1.]]);w=A[2];an=[(a,b,ww) for (a,b,ww),(x,y) in zip([(0,0,w[0]),(1,0,w[1]),(1,1,w[2]),(0,1,w[3]),(.5,.5,w[4])],(A[:2]/np.where(np.abs(w)<1e-9,1e-9,w)).T) if ww>1e-4 and -pd<=x<=W+pd and -pd<=y<=H+pd]
        U=np.concatenate([u[d],[a[0] for a in an]]);Vv=np.concatenate([v[d],[a[1] for a in an]]);Z=np.concatenate([z[d],[a[2] for a in an]])
        if not U.size: return None
        mu=.03+np.ptp(U)*.05;mv_=.03+np.ptp(Vv)*.05
        if len(an)<5 or d.sum()<6: mu=max(mu,.12);mv_=max(mv_,.12)
        x0,x1,y0,y1=max(0,U.min()-mu)*pw,min(1,U.max()+mu)*pw,max(0,Vv.min()-mv_)*ph,min(1,Vv.max()+mv_)*ph;x0,y0=int(x0)//8*8,int(y0)//8*8;x1,y1=min(pw,(int(x1)//8+1)*8),min(ph,(int(y1)//8+1)*8)
        Hp=Hm@np.diag([1/pw,1/ph,1]);det=abs(np.linalg.det(Hp));ing=np.sqrt(det/Z**3);c=s.coc(i,Z);sc=float((ing*1.22/np.maximum(1,c/5)).max());sc=next((x for x in SCALE if x>=sc),SCALE[-1])
        while (x1-x0)*(y1-y0)*sc*sc>9.5e6: sc*=.9
        return dict(pg=pg,x=x0,y=y0,w=x1-x0,h=y1-y0,sc=sc,z=float(np.median(Z)),zmin=float(Z.min()),pw=pw,ph=ph,manca=s.mis.get(pg) is None)
_AMB={}
def ambiente(d):
    """cio' che il vetro specchia: lame calde e un telo freddo dietro la telecamera. d = direzioni nel mondo (…,3)"""
    el=d[...,2];az=np.arctan2(d[...,1],d[...,0]);g=lambda x,m,l:np.exp(-((x-m)/l)**2)
    calda=g(el,.46,.035)*(.55+.45*np.cos(az*1.3))+.5*g(el,.60,.02);fredda=g(el,.74,.13)*g(az,.55,.55)+.45*g(el,.22,.10)*g(az,-.75,.35)
    return calda[...,None]*np.float32([110,165,235])*.75+fredda[...,None]*np.float32([255,205,170])*.85
def riflesso(S,k,i,x0,y0,x1,y1):
    """leggero riflesso sul vetro, calcolato largo e riportato alla misura"""
    R=S.R;a=R.k(i);q=R.sch[k][min(a,len(R.sch[k])-1)];n=np.cross(q[1]-q[0],q[0]-q[3]);n/=np.linalg.norm(n);Vi=np.linalg.inv(R.V[a]);P=R.P[a];gx,gy=max(4,(x1-x0)//24),max(4,(y1-y0)//24);X,Y=np.meshgrid(x0+(np.arange(gx)+.5)*(x1-x0)/gx,y0+(np.arange(gy)+.5)*(y1-y0)/gy)
    d=np.stack([(X/S.W*2-1+P[0,2])/P[0,0],(1-Y/S.H*2+P[1,2])/P[1,1],-np.ones_like(X)],-1)@Vi[:3,:3].T;d/=np.linalg.norm(d,axis=-1,keepdims=True)
    if (d@n).mean()>0: n=-n
    c=-(d@n);r=d+2*c[...,None]*n;F=.035+.965*(1-np.clip(c,0,1))**5;return cv2.resize((ambiente(r)*F[...,None]).astype(np.float32),(x1-x0,y1-y0),interpolation=cv2.INTER_CUBIC)
_VI={}
def vigna(W,H,f=.22):
    if (W,H) not in _VI: y,x=np.mgrid[-1:1:H*1j,-1:1:W*1j].astype(np.float32);_VI[W,H]=((1-f*np.clip((x*x*.7+y*y)*.62,0,1)**1.4)**.62)[...,None]
    return _VI[W,H]
def componi(S,i,img):
    """fotogramma di una ripresa all'istante i (sessantesimi). img(pagina,…)-> immagine del riquadro"""
    W,H=S.W,S.H;g_,i=i,S.j(i);fo=S.R.fondo(i,W,H) if S.R else None
    if fo is None: o=np.zeros((H,W,3),np.float32);o[:]=(16,11,9);return o*vigna(W,H)
    c=fo[...,:3];resta=1-fo[...,3];luce=np.zeros((H,W,3),np.float32);L=[]
    for k in S.v['schermi']:
        v=S.vista(k,g_)
        if v: L.append((v['z'],k,v))
    L.sort(key=lambda q:q[0])
    for n,(_,k,v) in enumerate(L):
        ult=n==len(L)-1;pw,ph=v['pw'],v['ph'];D=np.array([[1/pw/v['sc'],0,v['x']/pw],[0,1/ph/v['sc'],v['y']/ph],[0,0,1]]);im=img(v)
        if im is None: im=np.zeros((8,8,3),np.uint8)+np.uint8([14,10,8]);D=np.array([[1/8,0,0],[0,1/8,0],[0,0,1.]])
        # riquadro coperto e quanto corre
        U,Vv=np.meshgrid(np.linspace(v['x']/pw,(v['x']+v['w'])/pw,9),np.linspace(v['y']/ph,(v['y']+v['h'])/ph,9));P=np.stack([U.ravel(),Vv.ravel(),np.ones(81)]);A,B,C=[S.omo(k,i+e)@P for e in(-OTT,0,OTT)];ok=(A[2]>.004)&(B[2]>.004)&(C[2]>.004)
        if not ok.any(): continue
        qa,qb,qc=[(z[:2]/np.where(np.abs(z[2])<.004,.004,z[2])) for z in(A,B,C)];ins=ok&(qb[0]>-.2*W)&(qb[0]<1.2*W)&(qb[1]>-.2*H)&(qb[1]<1.2*H);mv=float(np.hypot(*(qc-qa))[ins if ins.any() else ok].max());coc=float(S.coc(i,B[2][ins if ins.any() else ok]).max());pad=int(min(90*W/1080,coc/2+3))
        if ok.all(): x0,x1=max(-pad,int(qb[0].min()-pad-mv-2)),min(W+pad,int(qb[0].max()+pad+mv+3));y0,y1=max(-pad,int(qb[1].min()-pad-mv-2)),min(H+pad,int(qb[1].max()+pad+mv+3))
        else: x0,y0,x1,y1=-pad,-pad,W+pad,H+pad
        if x1-x0<2 or y1-y0<2: continue
        nk=int(np.clip(round(mv/2.2),1,20));nk|=1;inv=[np.linalg.inv(S.omo(k,i+(0 if nk==1 else OTT*(2*(j+.5)/nk-1)))@D) for j in range(nk)]
        rg=S.R.raggi.get(k,0)*pw*v['sc'];T,z=interp.pagina(im,inv,x0,y0,x1,y1,rg,(3+coc*.8+mv*.6) if ult else .8);cov=T[...,3]
        if cov.max()<=0: continue
        T[...,:3]=T[...,:3]*1.02+cov[...,None]*3;T[...,:3]+=riflesso(S,k,i,x0,y0,x1,y1)*cov[...,None]
        if coc>1.05: T=sfoca(T,S.coc(i,np.where(z>0,z,S.R.fu[S.R.k(i)])).astype(np.float32),cov>.01)
        ax0,ay0,ax1,ay1=max(0,x0),max(0,y0),min(W,x1),min(H,y1)
        if ax1<=ax0 or ay1<=ay0: continue
        T=T[ay0-y0:ay1-y0,ax0-x0:ax1-x0];cov=np.clip(T[...,3],0,1);rr=resta[ay0:ay1,ax0:ax1];f=np.minimum(cov,rr);luce[ay0:ay1,ax0:ax1]+=np.maximum(T[...,:3],0)*(f/np.maximum(cov,1e-3))[...,None];rr-=f
    luce*=vigna(W,H);q=cv2.resize(np.clip(luce-70,0,255),(max(2,W//6),max(2,H//6)),interpolation=3);s=W/1080;gl=cv2.GaussianBlur(q,(0,0),7*s)*.22+cv2.GaussianBlur(q,(0,0),26*s)*.30
    return c+luce+cv2.resize(gl,(W,H))
# ───────── attacchi fra le riprese
def zoom(o,z,ang=0.,c=(.5,.5)):
    H,W=o.shape[:2];M=cv2.getRotationMatrix2D((W*c[0],H*c[1]),ang,z);return cv2.warpAffine(o,M,(W,H),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
def scia(o,a,n=7,c=(.5,.5)):
    """scia radiale (a>0: quota di zoom durante l'otturatore)"""
    if a<.004: return o
    return sum(zoom(o,1+a*(k/(n-1)-.5)+max(0,a/2),0,c) for k in range(n))/n
def attorno(t):
    for a in FILM.get('attacchi',[]):
        d=a.get('d',0)
        if a['tipo'] not in('taglio','continua') and d and abs(t-a['t'])<d/2: return a
    return None
def riprese_a(t):
    """[(nome, istante)] che servono al tempo t"""
    N=FILM['riprese'];r=[n for n,v in N.items() if v['da']-1e-6<=t<v['a']-1e-6];a=attorno(t)
    if a:
        e=[n for n,v in N.items() if abs(v['a']-a['t'])<1e-3]+[n for n,v in N.items() if abs(v['da']-a['t'])<1e-3]
        if len(e)==2: return e
    return r
def piena(t): return next((p for p in FILM.get('piene',[]) if p['da']-1e-6<=t<p['a']+1e-6),None)
def finale(i,W,H,scene,img):
    """fotogramma finito (float bgr) all'istante i/60"""
    t=i/60;p=piena(t)
    if p:
        m=misura(Q,p['pagina']) or (1080,1920);im=img(dict(pg=p['pagina'],x=0,y=0,w=m[0],h=m[1],sc=W/m[0],pw=m[0],ph=m[1]))
        return np.zeros((H,W,3),np.float32) if im is None else cv2.resize(im,(W,H),interpolation=cv2.INTER_AREA).astype(np.float32) if im.shape[:2]!=(H,W) else im.astype(np.float32)
    n=riprese_a(t)
    if not n: return np.zeros((H,W,3),np.float32)
    if len(n)==1: return componi(scene(n[0]),i,img)
    a=attorno(t);d=a['d'];u=(t-a['t'])/d+.5;A,B=componi(scene(n[0]),i,img),componi(scene(n[1]),i,img);k=ss(u);c=a.get('centro',(.5,.5))
    if a['tipo']=='attraverso':   # si continua ad andare avanti: chi esce cresce, chi entra arriva da poco piu' grande e si posa
        z=a.get('zoom',.10);A=scia(zoom(A,1+z*u*u*1.6,0,c),.05*u,7,c);B=scia(zoom(B,1+z*(1-u)**2,0,c),.05*(1-u),7,c)
    o=A*(1-k)+B*k
    if a['tipo']=='bagliore':
        b=math.sin(math.pi*u)**2*a.get('forza',.6);g=np.float32(a.get('colore',(.6,.75,1))[::-1])*255;s=W/1080;q=cv2.resize(np.maximum(A,B),(W//8,H//8),interpolation=3);q=cv2.GaussianBlur(q,(0,0),16*s);q=cv2.resize(q,(W,H));o=o+(q*1.1+g*.30)*b*(1-np.clip(o,0,255)/300)
    return o
# ───────── un pezzo di 1 secondo
def lavoro(I,W,H,scene,D):
    """elenco delle fotografie di pagina che servono"""
    V={}
    def ch(v): return f"{v['pg']}_{v['x']}_{v['y']}_{v['w']}_{v['h']}_{v['sc']:.4f}"
    for i in I:
        t=i/60;p=piena(t);L=[]
        if p:
            m=misura(Q,p['pagina'])
            if m: L=[dict(pg=p['pagina'],x=0,y=0,w=m[0],h=m[1],sc=W/m[0],manca=False)]
        else:
            for n in riprese_a(t):
                S=scene(n)
                if S.R: L+=[v for v in (S.vista(k,i) for k in S.v['schermi']) if v]
        for v in L:
            if v.get('manca'): continue
            f=f"{D}/{i:05d}_{ch(v)}.jpg";V[f]=[v['pg'],round(i/60,5),v['x'],v['y'],v['w'],v['h'],v['sc'],f]
    return V,ch
def fotografa(V,D,giri=6):
    if os.environ.get('SENZA_UI')=='1' or not V: return
    j=f'{D}/lavoro.json';L=list(V.values())
    for g in range(giri):
        m=[v for v in L if not os.path.exists(v[7])]
        if not m: return
        json.dump(dict(voci=m),open(j,'w'));r=subprocess.run([Q+'/web.sh',sys.executable,Q+'/motore/pagine.py',j],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,env=dict(os.environ,TEMPO_WEB=os.environ.get('TEMPO_WEB','900')))
        for l in r.stdout.splitlines():
            if l.startswith(('MANCA','ERRORE')): print(l,flush=True)
        n=[v for v in L if not os.path.exists(v[7])]
        if n and len(n)==len(m) and g>1: print('pagine non girate:',len(n),r.stdout[-300:],flush=True)
        if n: time.sleep(2+g*3)
def grana(o,i,W,H):
    r=np.random.Generator(np.random.SFC64(i*7919+3));g=r.standard_normal((H,W),np.float32);y=o.mean(2);o+=(g*(1.0+.9*np.clip(1-np.abs(y-70)/110,0,1)))[...,None];return o
def pezzo(i0,i1,passo,W,H,out,fps):
    sc={}
    def scene(n):
        if n not in sc: sc[n]=Scena(n,W,H)
        return sc[n]
    D=f"/dev/shm/film3_pag/{os.getpid()}_{i0}";os.makedirs(D,exist_ok=True)
    try:
        I=list(range(i0,i1,passo));bl=16 if W>=700 else 60;e=None;tmp=f'{out}.{os.getpid()}.tmp.mp4'
        if not out.endswith('.jpg'): e=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(fps),'-i','-','-c:v','libx264','-crf',os.environ.get('CRF','16'),'-preset',os.environ.get('PRESET','medium'),'-threads','1','-pix_fmt','yuv420p','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-vf','scale=out_color_matrix=bt709:out_range=tv','-bf','2','-g','60','-x264-params','open-gop=0:aq-mode=3','-video_track_timescale','15360',tmp],stdin=subprocess.PIPE)
        for b in range(0,len(I),bl):
            J=I[b:b+bl];V,ch=lavoro(J,W,H,scene,D);fotografa(V,D)
            for i in J:
                def img(v):
                    f=f"{D}/{i:05d}_{ch(v)}.jpg";return cv2.imread(f) if os.path.exists(f) else None
                o=np.clip(grana(finale(i,W,H,scene,img),i,W,H)+.5,0,255).astype(np.uint8)
                if e: e.stdin.write(o.tobytes())
                else: cv2.imwrite(out,o,[1,95])
            for f in V:
                if os.path.exists(f): os.remove(f)
        if e:
            e.stdin.close()
            if e.wait()==0: os.replace(tmp,out)
            else: raise RuntimeError('ffmpeg')
    finally: shutil.rmtree(D,ignore_errors=True)
def firma(i0,i1,W,H,passo):
    """cambia se cambia qualcosa che si vede in quei secondi"""
    h=hashlib.md5();mt=lambda f: str(int(os.path.getmtime(f)*10)) if os.path.exists(f) else '-'
    h.update(f"{i0}{i1}{W}{H}{passo}{FONTE}{os.environ.get('CRF','')}".encode());[h.update(mt(Q+'/'+f).encode()) for f in('monta.py','motore/interp.py','motore/nucleo.c')];h.update(json.dumps(FILM.get('attacchi')).encode());pg=set();js=sorted(f for f in os.listdir(Q+'/ui') if f.endswith(('.js','.css')))
    for t in np.arange(i0,i1,1)/60:
        p=piena(t)
        if p: pg.add(p['pagina'])
        for n in riprese_a(t):
            for q in FILM['riprese'][n]['schermi'].values(): pg.add(q)
    for q in sorted(pg):
        f=f'{Q}/ui/{q}.html';h.update((q+mt(f)).encode())
        if os.path.exists(f):
            s=open(f,errors='ignore').read()
            for j in js:
                if j in s: h.update((j+mt(f'{Q}/ui/{j}')).encode())
    for n in {x for t in np.arange(i0,i1,1)/60 for x in riprese_a(t)}:
        v_=FILM['riprese'][n];h.update(json.dumps(v_).encode());c=f"{FONTE}/{v_.get('piatto',n)}";h.update((n+mt(c+'/camera.json')).encode())
        if os.path.isdir(c):
            T=sorted((round(float(f[:7])*60),f) for f in os.listdir(c) if f[:3].isdigit() and f.endswith(('.png','.jpg')) and '.a.' not in f and 'tmp' not in f);a=[x for x in T if x[0]<=i0][-1:];b=[x for x in T if x[0]>=i1][:1]
            for x in a+[x for x in T if i0<x[0]<i1]+b: h.update((x[1]+mt(f'{c}/{x[1]}')).encode())
    return h.hexdigest()[:10]
FILM=json.load(open(Q+'/film.json'))
def main():
    if sys.argv[1]=='--pezzo': a=sys.argv[2:];return pezzo(int(a[0]),int(a[1]),int(a[2]),int(a[3]),int(a[4]),a[5],int(a[6]))
    da,a,out=float(sys.argv[1]),float(sys.argv[2]),os.path.abspath(sys.argv[3]);fps=int(sys.argv[4]) if len(sys.argv)>4 else 60;W=int(sys.argv[5]) if len(sys.argv)>5 else 1080;H=W*16//9//2*2;passo=round(60/fps);os.makedirs(os.path.dirname(out),exist_ok=True)
    if out.endswith('.jpg'): return pezzo(round(da*60),round(da*60)+1,1,W,H,out,60)
    P=out[:-4]+'.pezzi';os.makedirs(P,exist_ok=True);I0,I1=round(da*60),round(a*60);L=[]
    for i in range(I0,I1,60):
        j=min(i+60,I1);L.append((i,j,f"{P}/{i:05d}_{firma(i,j,W,H,passo)}.mp4"))
    buoni={x[2] for x in L}
    for f in os.listdir(P):
        if f'{P}/{f}' not in buoni: os.remove(f'{P}/{f}')
    da_fare=[x for x in L if not os.path.exists(x[2])];n=int(os.environ.get('OPERAI','2'));att={};prove={};t0=time.time();print(f'{len(da_fare)} pezzi da girare su {len(L)}',flush=True);fatti=0
    try:
        while da_fare or att:
            while da_fare and len(att)<n:
                x=da_fare.pop(0);att[subprocess.Popen([sys.executable,os.path.abspath(__file__),'--pezzo',str(x[0]),str(x[1]),str(passo),str(W),str(H),x[2],str(fps)],start_new_session=True)]=x
            time.sleep(.3)
            for p in list(att):
                if p.poll() is None: continue
                x=att.pop(p)
                if os.path.exists(x[2]): fatti+=1;print(f'pezzo {x[0]/60:.0f}-{x[1]/60:.1f} s fatto ({fatti}, {time.time()-t0:.0f} s)',flush=True)
                else:
                    prove[x]=prove.get(x,0)+1;print('pezzo',x[0]/60,'caduto, tentativo',prove[x],flush=True)
                    if prove[x]<5: da_fare.append(x)
                    else: print('RINUNCIO al pezzo',x[0]/60,flush=True)
    except KeyboardInterrupt:
        for p in att: os.killpg(p.pid,signal.SIGTERM)
        raise
    L=[x for x in L if os.path.exists(x[2])]
    if not L: sys.exit('niente da unire')
    open(P+'/lista.txt','w').write(''.join(f"file '{x[2]}'\n" for x in L));subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',P+'/lista.txt','-c','copy','-movflags','+faststart',out+'.tmp.mp4'],check=True);os.replace(out+'.tmp.mp4',out);print('FATTO',out,f'{time.time()-t0:.0f} s')
if __name__=='__main__': main()
