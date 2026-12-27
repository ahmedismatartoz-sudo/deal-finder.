"""tappezzieri · poltrona capitonné in un atelier: tessuto strappato e imbottitura fuori (prima), velluto nuovo coi bottoni (dopo), stessa inquadratura + 3 dettagli.
TEMPO=480 ./blender.sh $PWD/rip/tappezzieri.py prima,dopo,prof [scala=1] [campioni=20]"""
import sys
sys.path.insert(0,"/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d/rip")
from pst_comune import *
RUBINO=((.050,.0015,.006),(.215,.008,.022),(.80,.20,.22))
# ------------------------------------------------------------ tessuti
def velluto(n,scuro,chiaro,lume,grana=1.,sc=7.):
    """velluto: scuro di fronte, chiaro di taglio, pelo pettinato a chiazze"""
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];lw=t.nodes.new("ShaderNodeLayerWeight");lw.inputs[0].default_value=.42
    w=rumore(t,sc,3,.55,P).outputs[0];f=_mat(t,"MULTIPLY_ADD",_mat(t,"SUBTRACT",w,.5),.85,_mat(t,"POWER",lw.outputs[1],1.25),cl_=True);c=_mix(t,"MIX",f,scuro,chiaro);fi=rumore(t,900*grana,2,.6,P).outputs[0];c=_mix(t,"MULTIPLY",1.,c,rampa(t,fi,[(.3,.78),(.7,1.12)]).outputs[0]);t.links.new(c,b.inputs["Base Color"])
    b.inputs["Roughness"].default_value=.62;b.inputs["Specular IOR Level"].default_value=.12;b.inputs["Sheen Weight"].default_value=.42;b.inputs["Sheen Roughness"].default_value=.28;b.inputs["Sheen Tint"].default_value=(*lume,1);x=bump(t,b,rumore(t,38,3,.6,P).outputs[0],.12,.003);bump(t,b,fi,.22,.0006,x);return m
def trama(n,c1,c2,passo=.0014,forza=.8,rot=0.,riga=None,r=.85,uv=False):
    """tela vera: fili sopra e sotto; riga=(passo,colore,quanto) = righe tessute"""
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeTexCoord").outputs["UV" if uv else "Object"];mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Rotation"].default_value[2]=rot;t.links.new(P,mp.inputs[0]);K=lambda op,*a,c=False:_mat(t,op,*a,cl_=c)
    vm=t.nodes.new("ShaderNodeVectorMath");vm.operation="MULTIPLY_ADD";t.links.new(rumore(t,60,2,.5,mp.outputs[0]).outputs[1],vm.inputs[0]);vm.inputs[1].default_value=(passo*.8,)*3;t.links.new(mp.outputs[0],vm.inputs[2]);x=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(vm.outputs[0],x.inputs[0]);a,b_=K("DIVIDE",x.outputs[0],passo),K("DIVIDE",x.outputs[1],passo);fa,fb=K("FRACT",a),K("FRACT",b_);par=K("GREATER_THAN",K("FRACT",K("MULTIPLY",K("ADD",K("FLOOR",a),K("FLOOR",b_)),.5)),.25);np_=K("SUBTRACT",1.,par)
    ac=K("ADD",K("MULTIPLY",fa,par),K("MULTIPLY",fb,np_));al=K("ADD",K("MULTIPLY",fb,par),K("MULTIPLY",fa,np_));q=K("MULTIPLY_ADD",ac,2.,-1.);h=K("MULTIPLY",K("SQRT",K("SUBTRACT",1.,K("MULTIPLY",q,q),c=True)),K("MULTIPLY_ADD",K("SINE",K("MULTIPLY",al,PI)),.55,.45))
    wn=t.nodes.new("ShaderNodeTexWhiteNoise");cb=t.nodes.new("ShaderNodeCombineXYZ");t.links.new(K("MULTIPLY",K("FLOOR",a),par),cb.inputs[0]);t.links.new(K("MULTIPLY",K("FLOOR",b_),np_),cb.inputs[1]);t.links.new(cb.outputs[0],wn.inputs[0]);co=_mix(t,"MIX",par,c1,c2)
    if riga:
        for k,col,q_ in riga: co=_mix(t,"MIX",K("LESS_THAN",K("FRACT",K("DIVIDE",x.outputs[0],k)),q_),co,col)
    co=_mix(t,"MULTIPLY",1.,co,rampa(t,wn.outputs[0],[(0,.72),(1,1.15)]).outputs[0]);co=_mix(t,"MULTIPLY",1.,co,rampa(t,h,[(0,.35),(.6,1.)]).outputs[0]);t.links.new(co,b.inputs["Base Color"]);b.inputs["Roughness"].default_value=r;b.inputs["Sheen Weight"].default_value=.25;b.inputs["Specular IOR Level"].default_value=.2;bump(t,b,h,forza,passo*.5);return m
def consunto(n):
    """vecchio tessuto damascato, stinto, macchiato, liso"""
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];K=lambda op,*a,c=False:_mat(t,op,*a,cl_=c);u,v=uvr(t)
    f=K("ADD",K("SINE",K("MULTIPLY",u,58.)),K("SINE",K("ADD",K("MULTIPLY",v,46.),K("MULTIPLY",K("SINE",K("MULTIPLY",u,29.)),1.8))));c=_mix(t,"MIX",rampa(t,f,[(.35,0.),(.55,1.)]).outputs[0],(.245,.205,.120),(.335,.285,.175))
    st=rumore(t,5.5,5,.65,P).outputs[0];c=_mix(t,"MIX",rampa(t,st,[(.50,0.),(.72,.80)]).outputs[0],c,(.46,.42,.33));c=_mix(t,"MULTIPLY",1.,c,rampa(t,rumore(t,2.8,4,.7,P).outputs[0],[(.34,.40),(.56,1.)]).outputs[0]);fi=rumore(t,700,2,.6,P).outputs[0];c=_mix(t,"MULTIPLY",1.,c,rampa(t,fi,[(.3,.68),(.7,1.12)]).outputs[0]);t.links.new(c,b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.92;b.inputs["Specular IOR Level"].default_value=.15;b.inputs["Sheen Weight"].default_value=.2
    x=bump(t,b,rumore(t,24,4,.65,P).outputs[0],.55,.006);bump(t,b,fi,.4,.0008,x);return m
def gommapiuma(n,c=(.66,.47,.17)):
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];v=t.nodes.new("ShaderNodeTexVoronoi");v.inputs["Scale"].default_value=260;t.links.new(P,v.inputs["Vector"]);f=rumore(t,9,4,.6,P).outputs[0];q=_mix(t,"MULTIPLY",1.,rampa(t,f,[(.30,tuple(k*.55 for k in c)),(.68,c)]).outputs[0],rampa(t,v.outputs[0],[(.05,.55),(.45,1.08)]).outputs[0]);t.links.new(q,b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.95;b.inputs["Subsurface Weight"].default_value=0;x=bump(t,b,rumore(t,40,4,.7,P).outputs[0],.8,.008);bump(t,b,v.outputs[0],.6,.0015,x);return m
# ------------------------------------------------------------ forme
def raccorda(P,R,passo=.004,chiuso=False):
    """spezzata con angoli tondi, punti a passo costante"""
    P=[np.array(q,float) for q in P];n=len(P);O=[]
    for i in range(n):
        if not chiuso and i in(0,n-1): O.append(P[i]);continue
        a,b,c=P[i-1],P[i],P[(i+1)%n];u=(a-b)/np.linalg.norm(a-b);v=(c-b)/np.linalg.norm(c-b);an=math.acos(np.clip(np.dot(u,v),-1,1));r=R[i]
        if r<1e-6: O.append(b);continue
        d=r/math.tan(an/2);ce=b+(u+v)/np.linalg.norm(u+v)*r/math.sin(an/2);p0,p1=b+u*d-ce,b+v*d-ce;om=PI-an;O+=[ce+(p0*math.sin((1-k)*om)+p1*math.sin(k*om))/math.sin(om) for k in np.linspace(0,1,28)]
    O=np.array(O+([O[0]] if chiuso else []));d=np.r_[0,np.cumsum(np.linalg.norm(np.diff(O,axis=0),axis=1))];N=int(round(d[-1]/passo));s=np.linspace(0,d[-1],N+1);Q_=np.stack([np.interp(s,d,O[:,i]) for i in range(2)],1);return (Q_[:-1],s[:-1],d[-1]) if chiuso else (Q_,s,d[-1])
def griglia(n,P,m,tieni=None,uv=None,giro=False):
    a,b=P.shape[:2];i,j=np.meshgrid(np.arange(a if giro else a-1),np.arange(b-1),indexing="ij");i,j=i.ravel(),j.ravel();i2=(i+1)%a
    if tieni is not None: k=tieni[i,j]&tieni[i2,j]&tieni[i2,j+1]&tieni[i,j+1];i,j,i2=i[k],j[k],i2[k]
    F=np.stack([i*b+j,i2*b+j,i2*b+j+1,i*b+j+1],1);o=mesh_np(n,P.reshape(-1,3),F,m,liscio=True)
    if uv is not None: l=o.data.uv_layers.new();l.data.foreach_set("uv",uv.reshape(-1,2)[F.ravel()].astype(np.float32).ravel())
    return o
def normali(P):
    a=np.gradient(P,axis=0);b=np.gradient(P,axis=1);N=np.cross(a,b);return N/(np.linalg.norm(N,axis=2,keepdims=True)+1e-12)
def borchie(n,P,N,r,m,alta=.55,seg=16):
    P=np.array(P,float);N=np.array(N,float);N/=np.linalg.norm(N,axis=1)[:,None];k=[(1.0,-.05),(1.,.06),(.95,.28),(.80,.56),(.55,.82),(.28,.96),(.02,1.)];a=np.arange(seg)*2*PI/seg;base=np.array([(x*math.cos(q),x*math.sin(q),z*alta) for x,z in k for q in a])*r;ref=np.where(np.abs(N[:,2:])<.9,np.array([[0,0,1.]]),np.array([[1.,0,0]]));U=np.cross(ref,N);U/=np.linalg.norm(U,axis=1)[:,None];W=np.cross(N,U);V=P[:,None]+base[None,:,:1]*U[:,None]+base[None,:,1:2]*W[:,None]+base[None,:,2:]*N[:,None]
    i,j=np.meshgrid(np.arange(len(k)-1),np.arange(seg),indexing="ij");i,j=i.ravel(),j.ravel();f=np.stack([i*seg+j,i*seg+(j+1)%seg,(i+1)*seg+(j+1)%seg,(i+1)*seg+j],1);return mesh_np(n,V.reshape(-1,3),(f[None]+(np.arange(len(P))*len(k)*seg)[:,None,None]).reshape(-1,4),m,liscio=True)
def fili(n,C,r,m,seg=3):
    """C (N,K,3): fili sottili a sezione triangolare"""
    N,K=C.shape[:2];T=np.gradient(C,axis=1);T/=np.linalg.norm(T,axis=2,keepdims=True)+1e-12;a=np.array([.33,.51,.79]);U=np.cross(T,a);U/=np.linalg.norm(U,axis=2,keepdims=True)+1e-9;W=np.cross(T,U);q=np.arange(seg)*2*PI/seg;V=(C[:,:,None]+r*(U[:,:,None]*np.cos(q)[None,None,:,None]+W[:,:,None]*np.sin(q)[None,None,:,None])).reshape(-1,3);i,j=np.meshgrid(np.arange(K-1),np.arange(seg),indexing="ij");i,j=i.ravel(),j.ravel();f=np.stack([i*seg+j,i*seg+(j+1)%seg,(i+1)*seg+(j+1)%seg,(i+1)*seg+j],1);return mesh_np(n,V,(f[None]+(np.arange(N)*K*seg)[:,None,None]).reshape(-1,4),m,liscio=True)
def crine(n,c,nn,m,k=500,raggio=.05,l=.07,r=.0008,seme=1,K=9):
    """batuffolo di crine arricciato che esce dallo strappo"""
    g=np.random.default_rng(seme);nn=np.array(nn,float);nn/=np.linalg.norm(nn);P=np.array(c)+g.normal(0,raggio*.45,(k,3))-nn*.01;D=nn+g.normal(0,.75,(k,3));D/=np.linalg.norm(D,axis=1)[:,None];C=[P]
    for i in range(K-1): D=D+g.normal(0,.62,(k,3))-np.array([0,0,.06]);D/=np.linalg.norm(D,axis=1)[:,None];P=P+D*l/K*g.uniform(.5,1.4,(k,1));C.append(P)
    return fili(n,np.stack(C,1),r,m)
def filamenti(n,P,N,m,l=.018,r=.00035,seme=2):
    """fili sfilacciati lungo l'orlo dello strappo"""
    g=np.random.default_rng(seme);k=len(P);D=N*.35+g.normal(0,.6,(k,3))-np.array([0,0,.35]);C=[P]
    for i in range(6): D=D+g.normal(0,.3,(k,3))-np.array([0,0,.18]);D/=np.linalg.norm(D,axis=1)[:,None];P=P+D*l/6*g.uniform(.4,1.5,(k,1));C.append(P)
    return fili(n,np.stack(C,1),r,m)
def rotolo(n,R,L,m,anima=.018,sp=.0030,coda=.0,cade=0.,seg=44,seme=0):
    """rotolo di tessuto vero: spirale di strati lungo Y, faccia aperta alle teste; coda = lembo che pende"""
    g=np.random.default_rng(seme);giri=(R-anima)/sp;N=int(giri*seg);a=np.arange(N+1)*2*PI/seg;rr=anima+sp*a/(2*PI)+.0006*np.sin(a*1.03+seme)+.0004*np.sin(a*3.1);X=rr*np.cos(a);Z=rr*np.sin(a)
    if coda:
        k=30;t=np.array([X[-1]-X[-2],Z[-1]-Z[-2]]);t/=np.linalg.norm(t);x,z=X[-1],Z[-1];XX=[];ZZ=[]
        for i in range(k): t=t+np.array([0,-cade/k*3]);t/=np.linalg.norm(t);x+=t[0]*coda/k;z+=t[1]*coda/k;XX.append(x);ZZ.append(z)
        X,Z=np.r_[X,XX],np.r_[Z,ZZ]
    s=np.r_[0,np.cumsum(np.hypot(np.diff(X),np.diff(Z)))];ys=np.array([0,.004,L/2,L-.004,L])-L/2;V=np.stack([np.repeat(X[:,None],5,1),np.repeat(ys[None],len(X),0)+.0012*np.sin(s*31+seme)[:,None],np.repeat(Z[:,None],5,1)],-1);o=griglia(n,V[::1],m,uv=np.stack([np.repeat(s[:,None],5,1),np.repeat(ys[None],len(X),0)],-1));k=o.modifiers.new("s","SOLIDIFY");k.thickness=sp*.62;k.offset=0;return o
# ------------------------------------------------------------ la poltrona
WI,XF,XB,ZB=.300,.40,-.30,.175
def poltrona_c(nuova,m,ott,legno_,foam=None,cr=None,dett=1.):
    """capitonné a pozzetto: bracciolo e schienale in un nastro solo, arrotolato in fuori; rombi veri, bottoni, borchie"""
    G=vuoto("POL");F_=lambda o:figlio(o,G);p0=.0042/dett;Q_,s,L=raccorda([(XF,-WI),(XB,-WI),(XB,WI),(XF,WI)],[0,.25,.25,0],p0);T=np.gradient(Q_,axis=0);T/=np.linalg.norm(T,axis=1)[:,None];Nn=np.stack([T[:,1],-T[:,0]],1);Nn*=np.sign(np.sum(Nn*np.array([[0,-1.]]),1)[0]);ns=len(s)
    ba=ss(.14-Q_[:,0],0,.38);h=.645+.235*ba;R=.078;n1,n2,n3=int(150*dett),int(110*dett),34
    k1=np.linspace(0,1,n1,endpoint=False);an=np.linspace(PI,-.95,n2);k3=np.linspace(0,1,n3+1)[1:];n_=np.zeros((ns,n1+n2+n3));z_=np.zeros_like(n_)
    z_[:,:n1]=.30+(h[:,None]-R-.30)*k1[None];n_[:,:n1]=0;n_[:,n1:n1+n2]=R+R*np.cos(an)[None];z_[:,n1:n1+n2]=(h-R)[:,None]+R*np.sin(an)[None];ne_,ze_=R+R*math.cos(-.95),(h-R)+R*math.sin(-.95);n_[:,n1+n2:]=ne_+(.088-ne_)*ss(k3,0,.35)[None];z_[:,n1+n2:]=ze_[:,None]+(ZB-ze_)[:,None]*k3[None]
    n_=n_+(ba[:,None]*.085*np.clip((z_-.40)/.45,0,1.1)**1.2);P=np.stack([Q_[:,None,0]+Nn[:,None,0]*n_,Q_[:,None,1]+Nn[:,None,1]*n_,z_],-1);N=normali(P);S_=np.concatenate([np.zeros((ns,1)),np.cumsum(np.linalg.norm(np.diff(P,axis=1),axis=2),1)],1);kr=n1+int(n2*(PI-1.95)/(PI+.95));q=S_[:,kr:kr+1]-S_
    ds=L/round(L/.122);dq=.100;u=s[:,None]/ds+.5+0*q;v=q/dq;A,B_=u+v/2,u-v/2;sa=lambda x:np.abs(np.sin(PI*x));ro=(sa(A)*sa(B_)+1e-9)**.40;pie=(sa(u)+1e-9)**np.clip(.80+v*.25,.55,.80)*np.exp(np.minimum(v,0)*.55);H_=np.where(v>0,ro,pie);bordo=ss(np.minimum(s,L-s),.0,.055)[:,None];sotto=1-ss(S_,S_[:,-1:]-.26,S_[:,-1:]-.16)*.92
    amp=.033 if nuova else .017;du=np.abs(u-np.round(u-(np.round(v)%2)/2)-(np.round(v)%2)/2)*ds;dv=np.abs(v-np.round(v))*dq;bo=np.exp(-(du**2+dv**2)/.012**2)*(v>-.5);D=(amp*H_*bordo*sotto-(.007 if nuova else .003)*bo*bordo)
    D+=(.0016 if nuova else .0065)*(fbm(s[:,None]+0*q+3,q+3,7,5)-.5)*2*bordo
    if nuova: D+=.0012*np.sin(np.arctan2(v-np.round(v),u-np.round(u))*9)*np.exp(-(du**2+dv**2)/.030**2)*bordo
    tieni=None;PV=P+N*D[...,None];uv=np.stack([np.repeat(s[:,None],P.shape[1],1),q],-1)
    if not nuova:
        # strappi: (s, q, raggio s, raggio q, verso)
        M=np.zeros_like(D)
        for a,b,ra,rb,g_ in((L*.565,.17,.17,.055,.55),(L*.40,.02,.10,.075,0.),(L*.075,-.03,.10,.075,0.),(L*.93,.06,.06,.11,.2),(L*.70,.30,.035,.10,-.4)): x,y=s[:,None]-a,q-b;x,y=x*math.cos(g_)+y*math.sin(g_),-x*math.sin(g_)+y*math.cos(g_);M=np.maximum(M,1-np.hypot(x/ra,y/rb))
        f=fbm(s[:,None]+0*q+1,q+2,16,8,5);M=M+(f-.5)*.75*(M>0);orlo=np.exp(-(M/.12)**2)*(M>-.4)*(M!=0);tieni=~(M>.06);o=F_(griglia("sotto",P+N*(D*.5-.006+.018*ss(M,.05,.6)*(fbm(s[:,None]+0*q,q+2,22,4)-.05))[...,None],foam,M>-.25,uv));PV=PV+N*(orlo*.010*(fbm(s[:,None]+0*q+5,q+2,9,2)+.2))[...,None]
        k=(np.abs(M-.05)<.035);I=np.argwhere(k);I=I[np.random.default_rng(1).permutation(len(I))[:900]];F_(filamenti("sfil",PV[I[:,0],I[:,1]],N[I[:,0],I[:,1]],cr[1]))
        for w_,(a,b,k_,ra,l_) in enumerate(((L*.565,.17,1500,.085,.090),(L*.075,-.03,420,.05,.055),(L*.40,.02,800,.065,.075),(L*.93,.08,260,.04,.05))): i=int(a/L*(ns-1));j=int(np.argmin(np.abs(q[i]-b)));F_(crine(f"crine{w_}",PV[i,j],N[i,j],cr[w_%2],k_,ra,l_,seme=w_))
    F_(griglia("nastro",PV,m,tieni,uv))
    # bottoni
    bp=[];bn=[];g=np.random.default_rng(4)
    for j in range(0,5):
        for i in range(0,40):
            sb=(i+(j%2)/2-.5)*ds
            if sb<.05 or sb>L-.05: continue
            a=int(round(sb/L*(ns-1)));b=int(np.argmin(np.abs(q[a]-j*dq)))
            if z_[a,b]<.42 or (not nuova and (tieni[a,b]==False or g.random()<.42)): continue
            bp.append(PV[a,b]+N[a,b]*.0015);bn.append(N[a,b])
    F_(borchie("bottoni",bp,bn,.0125,m,.50,20))
    # fianchi: testata del bracciolo con cordoncino e borchie
    for e,sg in((0,-1),(ns-1,1)):
        C=np.stack([sg*(WI+n_[e]),z_[e]],1);C=C[z_[e]>=ZB-.001];C=np.vstack([[sg*WI,ZB],C]);d=np.r_[0,np.cumsum(np.linalg.norm(np.diff(C,axis=0),axis=1))];sn=np.arange(0,d[-1],.004);C=np.stack([np.interp(sn,d,C[:,i]) for i in(0,1)],1);n=len(C);tn=np.gradient(C,axis=0);tn/=np.linalg.norm(tn,axis=1)[:,None]+1e-9;no=np.stack([-tn[:,1],tn[:,0]],1);dentro=np.array([sg*(WI+.045),.45]);no*=np.sign(np.sum(no*(dentro-C),1))[len(C)//4]
        x=XF+.004;an_=[(0,0.),(.0015,.006),(.006,.0095),(.012,.0105)];V=[(x-.02,*c) for c in C];FC=[]
        for r_,dx in an_: V+=[(x+dx,*c) for c in C+no*r_]
        for k in range(len(an_)): FC+=[(k*n+i,k*n+i+1,(k+1)*n+i+1,(k+1)*n+i) if sg<0 else (k*n+i+1,k*n+i,(k+1)*n+i,(k+1)*n+i+1) for i in range(n-1)]
        b=len(an_)*n;FC.append(tuple(range(b,b+n)) if sg>0 else tuple(range(b,b+n))[::-1]);F_(mesh("testata",V,FC,m,liscio=False));F_(tubo("cord",[(x+.001,*c) for c in C-no*.001],.0042,m))
        ci=C+no*.0165;dd=np.r_[0,np.cumsum(np.linalg.norm(np.diff(ci,axis=0),axis=1))];w=np.arange(.012,dd[-1]-.006,.0205);pb=np.stack([np.interp(w,dd,ci[:,i]) for i in(0,1)],1)
        if not nuova: pb=pb[np.random.default_rng(3+e).random(len(pb))<.62]
        F_(borchie("bor",[(x+.0105,*c) for c in pb],[(1,0,0)]*len(pb),.0088,ott))
    # fascia davanti, bordo basso con borchie
    F_(sol("fascia",2*WI+.02,.205,.10,.012,.012,m,c=(XF-.055,0,ZB+.1025)));w=np.arange(-WI+.012,WI-.005,.0205);w=w if nuova else w[np.random.default_rng(9).random(len(w))<.6];F_(borchie("bor_f",[(XF-.005,y,ZB+.016) for y in w],[(1,0,0)]*len(w),.0088,ott));F_(tubo("cord_f",[(XF-.004,-WI,ZB+.033),(XF-.004,WI,ZB+.033)],.0038,m))
    w=np.arange(.01,L-.01,.0212);ii=(w/L*(ns-1)).round().astype(int);jj=int(P.shape[1]-1-3);F_(borchie("bor_b",PV[ii,jj]+N[ii,jj]*.001,N[ii,jj],.0088,ott));B=Costr("fondo");B.box((.04,0,ZB-.004),(.70,.62,.02),mat("tela_f",(.02,.018,.016),.9));F_(B.fine())
    # cuscino con cordoncino
    C,sc,Lc=raccorda([(XF+.022,-.288),(XB+.018,-.288),(XB+.018,.288),(XF+.022,.288)],[.045,.235,.235,.045],.0045,True);ce=np.array([.06,0]);z0=.415
    pr=np.array(cur([(.01,.100),(.35,.096),(.65,.084),(.85,.068),(.95,.054),(.992,.040),(1.004,.030),(1.022,.004),(1.004,-.030),(.98,-.040),(.80,-.045)],90))
    if not nuova: pr[:,1]-=.030*np.exp(-(pr[:,0]/.6)**2)*(pr[:,1]>0)
    PC=np.stack([ce[0]+(C[:,None,0]-ce[0])*pr[None,:,0],ce[1]+(C[:,None,1]-ce[1])*pr[None,:,0],z0+np.repeat(pr[None,:,1],len(C),0)],-1);x,y=PC[...,0],PC[...,1];su=(pr[None,:,1]>0);PC[...,2]+=(.004 if nuova else .016)*(fbm(x+2,y+2,5 if nuova else 7,6,4)-.5)*su*np.clip(1.15-pr[None,:,0],0,.6)*1.6;NC=-normali(np.concatenate([PC,PC[:2]]))[:len(C)];NC*=np.sign(NC[0,5,2]);tc=None;uc=np.stack([x,y+PC[...,2]],-1)
    if not nuova:
        a=.62;xx,yy=(x-.12)*math.cos(a)+(y+.03)*math.sin(a),-(x-.12)*math.sin(a)+(y+.03)*math.cos(a);M=np.maximum(1-np.hypot(xx/.20,yy/.055),1-np.hypot((x-.36)/.10,(y-.19)/.085))+(fbm(x+1,y+1,15,3,5)-.5)*.65;M=np.where(su|(pr[None,:,0]>.99),M,-1);tc=~(M>.05);F_(griglia("sotto_c",PC+NC*(-.005+.026*ss(M,.05,.7)*(fbm(x+1,y+1,24,5)+.1))[...,None],foam,M>-.25,uc,True)).data.flip_normals();PC=PC+NC*(np.exp(-(M/.12)**2)*.013*(fbm(x+3,y+2,8,2)+.1))[...,None];I=np.argwhere(np.abs(M-.05)<.04);I=I[np.random.default_rng(1).permutation(len(I))[:700]];F_(filamenti("sfil_c",PC[I[:,0],I[:,1]],NC[I[:,0],I[:,1]],cr[1],seme=5));F_(crine("cr_c",(.12,-.03,z0+.085),(.2,-.2,1),cr[0],1100,.10,.075,seme=11));F_(crine("cr_c2",(.40,.19,z0+.04),(1,.1,.2),cr[1],420,.055,.07,seme=12))
    F_(griglia("cuscino",PC,m,tc,uc,True)).data.flip_normals()
    for z in(.034,-.034): F_(tubo("cord_c",[(ce[0]+(c[0]-ce[0])*1.004,c[1]*1.004,z0+z) for c in C],.0046,m,chiuso=True))
    # piedi torniti davanti, a sciabola dietro
    pi=[(0,0),(.013,0),(.0165,.004),(.0165,.018),(.0125,.022),(.014,.030),(.021,.060),(.0265,.092),(.0262,.108),(.019,.120),(.0175,.126),(.027,.132),(.0285,.140),(.027,.148),(.024,.152),(.028,.158),(.031,.170),(.031,.180),(0,.180)]
    for sg in(-1,1):
        if nuova or sg>0: F_(tor("piede",pi,legno_,56,(XF-.045,sg*(WI+.035),0)));F_(tor("punta",[(.0168,.0),(.0175,.002),(.0175,.017),(.0168,.019)],ott,48,(XF-.045,sg*(WI+.035),0)))
        else: F_(box("zeppa",(XF-.05,sg*(WI+.03),.042),(.10,.13,.084),bpy.data.materials["abete"],.002));F_(box("zeppa2",(XF-.045,sg*(WI+.028),.128),(.085,.11,.088),bpy.data.materials["abete"],.002,rz=.2))
        B=Costr("pie_d");B.cil((XB-.03,sg*.20,.18),(XB-.085,sg*.215,0),.024,legno_,24,.014);F_(B.fine())
    return G
# ------------------------------------------------------------ atelier
WX,WY=-1.95,-2.25;H=3.1;FS=[(-1.72,-.55,.98,2.72)];FL=[(-1.35,1.55,.75,2.75)]
POSA=(0,0,0);RZ=-.42
def cam_larga(cam,oriz):
    if oriz: mira(cam,(3.55,-.42,1.12),(0,.06,.78),41,3.2,(.32,-.12,.55));cam.data.shift_y=.0
    else: mira(cam,(3.55,-.42,1.12),(0,.0,.74),50,3.0,(.32,-.12,.55));cam.data.shift_y=.045
def tessuti():
    v=lambda n,c:velluto(n,tuple(k*.38 for k in c),c,tuple(min(1,k*1.3+.08) for k in c))
    return [v("v_rub",RUBINO[1]),v("v_oc",(.50,.26,.045)),trama("t_lino",(.62,.56,.46),(.55,.49,.39),.0024),v("v_pet",(.022,.13,.155)),trama("t_riga",(.60,.54,.44),(.52,.46,.36),.0022,riga=[(.042,(.055,.11,.16),.28)],uv=True),v("v_sal",(.14,.19,.11)),v("v_ter",(.42,.13,.055)),trama("t_gri",(.22,.21,.20),(.32,.31,.29),.0026),v("v_ros",(.50,.27,.24)),v("v_blu",(.030,.050,.14))]
def atelier(S,nuova):
    mu=intonaco("muro_a",(.40,.355,.285) if nuova else (.37,.34,.29),2.0,.88,.22,.09);le=rov("asse_",(.095,.046,.021),(.205,.112,.056),(1.2,22,22),r=.42,var=.45);fe=mat("ferro",(.022,.022,.023),.42,.5);stanza("guscio",WX,4.4,WY,2.6,H,{"x0":FS,"y0":FL},mu,intonaco("sof",(.70,.67,.60),3,.9,.05,.04),.26)
    posa("asse_p",(WX,WY,-.02),(0,1,0),(1,0,0),(0,0,1),4.85,4.4-WX,.165,1.9,.0022,le,sp=.02,smusso=.0016,off=1.9,seme=4);lastra("sottop",(WX,WY,-.012),(1,0,0),(0,1,0),6.4,4.9,mat("buio_p",(.012,.008,.005),.9));B=Costr("bat");lb=rov("batt",(.085,.042,.020),(.185,.100,.050),(26,1.2,26));B.box((WX+.010,(WY+2.6)/2,.07),(.02,4.85,.14),lb);smussa(B.fine(),.004)
    vt=vetro("vetro_a",(.97,1,1),0)
    for (o,u,nn,w,a,b,c,d) in(((WX,FS[0][0],FS[0][2]),(0,1,0),(1,0,0),FS[0][1]-FS[0][0],*FS[0]),((FL[0][0],WY,FL[0][2]),(1,0,0),(0,1,0),FL[0][1]-FL[0][0],*FL[0])):
        infisso("ferr",o,u,w,d-c,2 if w<2 else 4,fe,vt,nn,.028,.045,3,arretra=.13)
    box("dav",(WX+.03,(FS[0][0]+FS[0][1])/2,FS[0][2]-.015),(.30,FS[0][1]-FS[0][0]+.08,.03),lb,.004)
    # rastrelliera dei rotoli, a destra sul fondo
    T=tessuti();r=random.Random(5);Y0_,Y1_=-.28,1.62;B=Costr("rast")
    for y in(Y0_,Y1_): B.box((WX+.19,y,1.22),(.36,.045,2.44),lb)
    for z in(.10,.55,1.0,1.45,1.90,2.36): B.box((WX+.19,(Y0_+Y1_)/2,z),(.36,Y1_-Y0_,.030),lb)
    smussa(B.fine(),.003);ord_=[2,6,1,5,0,8,7,3,5,9,2,1,0,6,3,8,6,7,5,2,9,1,3,0,8]
    k=0
    for iz,z in enumerate((.115,.565,1.015,1.465,1.915)):
        for ix in range(4):
            if not nuova and (iz*4+ix)%5 in(1,3): k+=1;continue
            R=r.uniform(.055,.078);x=WX+.115+.165*(ix%2);zz=z+R+(0 if ix<2 else .128);L=r.uniform(1.45,1.72);o=rotolo("rot",R,L,T[ord_[k%len(ord_)]] if nuova else T[(2,7,9,6)[k%4]],sp=.006,seg=30,seme=k);o.location=(x,(Y0_+Y1_)/2+r.uniform(-.05,.05),zz);o.rotation_euler.y=r.uniform(0,6);k+=1
    # tavolo da taglio sotto la finestra
    tx,ty=WX+.42,-1.18;B=Costr("tav");B.box((tx,ty,.84),(.74,1.55,.045),lb);[B.box((tx+a*.31,ty+b*.70,.41),(.065,.065,.82),lb) for a in(-1,1) for b in(-1,1)];B.box((tx,ty,.22),(.62,1.42,.03),lb);smussa(B.fine(),.004)
    [telo_piegato(f"pz{i}",(tx-.10+.02*i,ty-.52+.43*i,.8625),.36,.30,.026,4+i%2,T[(6,2,3)[i]] if nuova else T[(7,2,7)[i]],.05*i) for i in range(3 if nuova else 2)]
    if nuova:
        ott=metallo("ott_a",(.74,.52,.26),.22);[cil("roc",(tx+.20,ty+.10+.075*i,.8625+.03),.022,.055,T[(1,0,3,6)[i]],28) for i in range(4)];tor("lamp",[(.030,.21),(.034,.20),(.036,.17),(.06,.15),(.13,.09),(.175,0),(.170,0),(.126,.086),(.055,.144),(.03,.16)],mat("smalto_l",(.045,.075,.062),.22,0,.8),72,(-1.42,-1.10,1.92));tubo("cavo",[(-1.42,-1.10,2.12),(-1.42,-1.10,H)],.004,fe);sfera("bul",(-1.42,-1.10,1.985),.036,emis("bul_e",(1,.74,.44),12),24);luce("lam_l","SPOT",(-1.42,-1.10,1.96),30,(1,.74,.44),.05,guarda=(-1.42,-1.10,0),spot=120,blend=.9).visible_camera=False
        [tor("cono",[(0,0),(.034,0),(.034,.004),(.030,.007),(.0290,.012),(.0150,.112),(.0110,.116),(.0085,.117),(.0085,.128),(0,.128)],q,44,(tx+dx,ty+dy,.8625)) for dx,dy,q in((.12,.40,T[1]),(.03,.47,T[0]),(.15,.50,T[2]),(.05,.58,T[3]),(.18,.61,T[6]))];q=sfera("puntas",(tx+.22,ty+.30,.892),.042,T[0],32);q.scale.z=.72;r3=random.Random(4);[(tubo("spil",[(tx+.22,ty+.30,.89),(tx+.22+a,ty+.30+b,.945)],.0009,ott),sfera("cap",(tx+.22+a,ty+.30+b,.945),.0042,T[(1,3,2)[k%3]],14)) for k in range(9) for a,b in[(r3.uniform(-.035,.035),r3.uniform(-.035,.035))]]
    return T,lb,fe
def fuori_a(S,basso,alto,forza):
    Cielo(S,basso,alto,forza);S.world.cycles.sampling_method="AUTOMATIC";mc=mat("cort_",(.12,.085,.06),.9)
    for i,(x,y,h_) in enumerate(((-9,-3.2,7.),(-12,1.,8.),(-1.5,-11,7.5))):
        a,b=albero(f"alb{i}",h_,mc,foglia_m(f"alb_f{i}",(.045,.085,.020),(.13,.20,.05)),i+2,"tiglio",11000,.17)
        for q in(a,b): link(q);q.location=(x,y,-2.6);q.visible_shadow=False
def dopo(S,cam,dett=1.):
    fuori_a(S,(1.,.92,.80),(.50,.66,.92),1.3);T,lb,fe=atelier(S,True);ott=metallo("ottone_b",(.78,.53,.24),.20);no=rov("noce_p",(.030,.012,.006),(.095,.042,.019),(22,22,1.4),r=.22,coat=.6)
    G=poltrona_c(True,velluto("rubino",*RUBINO),ott,no,dett=dett);G.location=POSA;G.rotation_euler.z=RZ
    # rotolo dello stesso velluto, sgabello coi campioni e le forbici
    o=rotolo("rot_t",.075,1.30,T[0],sp=.0045,coda=.34,cade=1.0,seme=3);o.location=(-.55,1.02,.076);o.rotation_euler=(0,2.62,.35);o=rotolo("rot_t2",.060,1.20,T[1],sp=.0045,seme=5);o.location=(-.72,1.17,.061);o.rotation_euler=(0,.4,.30)
    sx,sy=.10,-.80;tor("sg_p",[(0,.455),(.165,.455),(.172,.462),(.172,.482),(.166,.488),(0,.488)],lb,64,(sx,sy,0));B=Costr("sg_g");[B.cil((sx+.155*math.cos(a),sy+.155*math.sin(a),0),(sx+.11*math.cos(a),sy+.11*math.sin(a),.46),.012,lb,16,.016) for a in(.5,.5+2.094,.5+4.189)];B.fine();[sol("camp",.15,.11,.005,.002,.002,T[k],asse="z",c=(sx+.01*i,sy+.004*i,.4915+.0055*i),rz=.3+.28*i) for i,k in enumerate((3,1,2,8,0))];forbici(ott,metallo("lama_f",(.60,.61,.63),.18)).location=(sx-.03,sy+.02,.523)
    # luci
    sole("sole",(-.34,1,-.66),7.5,(1,.84,.64),.9);area("fL",(.1,WY+.04,1.75),95,(1,.95,.88),2.8,1.95,(.15,0,.5),True);area("fS",(WX+.05,-1.13,1.85),26,(.90,.95,1),1.1,1.7,(.5,-.3,.6));area("riemp",(3.2,1.9,2.4),20,(1,.92,.82),1.6,1.2,(0,0,.5));area("taglio",(-1.2,1.9,2.5),16,(1,.80,.58),.6,1.2,(0,0,.6))
def forbici(ott,lama):
    P=vuoto("forb",(0,0,0),(0,0,.9))
    for s_ in(-1,1):
        B=Costr("lama");an=.13*s_;c,q=math.cos(an),math.sin(an);R=lambda x,y,z:(x*c-y*q,x*q+y*c,z);B.facce([R(0,-.010*s_,.002),R(.13,0,.002),R(0,.006*s_,.002),R(-.02,0,.002),R(0,-.010*s_,.004+.002*s_),R(.13,0,.003),R(0,.006*s_,.004+.002*s_),R(-.02,0,.004+.002*s_)],[(0,1,2,3),(7,6,5,4),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)],lama);figlio(B.fine(),P);figlio(tubo("an",[R(-.075+.027*math.cos(a)-.005,.021*s_*-1+.017*math.sin(a),.006) for a in np.linspace(0,2*PI,28)],.0036,ott),P);figlio(tubo("gb",[R(-.01,0,.004),R(-.03,-.006*s_,.005),R(-.052,-.013*s_,.006)],.0045,ott),P)
    figlio(cil("vite",(0,0,.006),.005,.005,ott,20),P);return P
def prima(S,cam):
    fuori_a(S,(.62,.67,.72),(.48,.56,.66),.95);T,lb,fe=atelier(S,False);ott=metallo("ruggine_b",(.34,.21,.11),.48);no=rov("noce_v",(.10,.052,.028),(.20,.115,.065),(22,22,1.4),r=.60);rov("abete",(.40,.27,.14),(.62,.46,.27),(26,1.3,26),r=.75);fo=gommapiuma("gomma_p");cr=[mat("crine1",(.16,.095,.045),.7),mat("crine2",(.46,.39,.27),.8)];te=consunto("consunto")
    G=poltrona_c(False,te,ott,no,fo,cr);G.location=(0,0,0);G.rotation_euler=(.012,.010,RZ)
    # molla che spunta, brandelli, imbottitura e chiodi a terra, attrezzi
    mo=metallo("molla",(.42,.36,.30),.42)
    def molla(c,rot,n=5.5,h=.13,r0=.030):
        a=np.linspace(0,n*2*PI,int(n*26));o=tubo("mol",[((r0*(1.18-.36*math.sin(PI*k/a[-1])))*math.cos(k),(r0*(1.18-.36*math.sin(PI*k/a[-1])))*math.sin(k),h*k/a[-1]) for k in a],.0019,mo);o.location=c;o.rotation_euler=rot;return o
    figlio(molla((-.02,.20,.47),(.35,.25,0)),G);molla((.78,.56,.031),(PI/2,0,.6));molla((.92,.40,.031),(PI/2,0,1.9),5,.10)
    g=random.Random(3)
    for i in range(9):
        x,y=(.72+g.uniform(-.25,.45),g.uniform(-.85,.75)) if i<6 else (g.uniform(-.5,.2),g.uniform(-1.15,-.75));w,l=g.uniform(.05,.12),g.uniform(.14,.34);a0=g.uniform(0,3);q=manto(f"brand{i}",(0,0,.004),(1,0,0),(0,1,0),(0,0,1),l,w,.006,lambda U,V,k=i,l_=l:.030*np.clip(fbm(U,V,7,k)-.32,0,1)+.016*np.sin(U/l_*5+k)**2+.004*fbm(U,V,20,k+3),te);q.location=(x,y,0);q.rotation_euler.z=a0;k=q.modifiers.new("s","SOLIDIFY");k.thickness=.0012
        [setattr(v.co,"y",v.co.y+.010*math.sin(v.co.x*70+i)+.006*math.sin(v.co.x*190)) for v in q.data.vertices]
    for i,(x,y,k_,ra) in enumerate(((.62,-.42,900,.10),(.98,.10,520,.07),(.55,.62,700,.085),(-.10,-.98,420,.07),(1.25,-.55,260,.05))):
        o=crine(f"fioc{i}",(0,0,.030),(0,0,.4),cr[1-(i==1)],k_,ra,.11,.0006,20+i)
        for v in o.data.vertices: v.co.z=abs(v.co.z)*.55+.001
        o.location=(x,y,0)
    B=Costr("pezzi_g")
    for i in range(60): s_=g.uniform(.006,.026);B.box((g.uniform(.1,1.5),g.uniform(-1.1,.95),s_*.35),(s_,s_*.8,s_*.7),fo,g.random()*3,g.random(),g.random())
    B.fine();N=90;borchie("bor_t",[(g.uniform(.35,1.5),g.uniform(-1.,.9),.003) for _ in range(N)],[(g.gauss(0,.5),g.gauss(0,.5),1) for _ in range(N)],.0085,ott)
    leg=bpy.data.materials["abete"];zi=metallo("zinco",(.46,.47,.48),.35);B=Costr("mart");B.cil((0,0,.012),(.27,0,.012),.0095,leg,16,.013);B.tubo(cur([(.0,-.055,.010),(.0,-.02,.013),(.0,.02,.013),(-.012,.062,.008)],12),.0085,zi,12);B.cil((0,-.055,.010),(0,-.066,.010),.0115,zi,16);q=B.fine();q.location=(1.12,-.28,.002);q.rotation_euler.z=.7
    q=sol("schiuma",.42,.42,.09,.02,.012,fo,c=(-.62,-1.05,.225));q.rotation_euler=(0,-.22,.35)
    o=rotolo("vecch",.07,.9,te,sp=.006,coda=.25,cade=1.,seme=3);o.location=(-.55,1.0,.071);o.rotation_euler=(0,2.6,.35)
    sole("sole",(-.34,1,-.66),.9,(1,.90,.78),3.);area("fL",(.1,WY+.04,1.75),62,(.84,.91,1),2.8,1.95,(.15,0,.5),True);area("fS",(WX+.05,-1.13,1.85),20,(.84,.91,1),1.1,1.7,(.5,-.3,.6));area("riemp",(3.2,1.9,2.4),12,(.90,.94,1),1.6,1.2,(0,0,.5))
# ------------------------------------------------------------ DETTAGLI
def det1(S,cam):
    """cucitura: velluto rubino e lino grezzo, cordoncino, doppia impuntura ocra, ago curvo col filo"""
    mondo(S,A+"/hdri/apartment.exr",.40);ve=velluto("ve",(.10,.004,.014),(.30,.016,.045),(.95,.40,.42),1.6,16);li=trama("li",(.60,.52,.38),(.46,.38,.26),.0016,1.);fi=trama("filo",(.70,.40,.075),(.60,.32,.05),.0006,.5);cu=trama("cord",(.50,.36,.17),(.40,.28,.12),.0009,.9);ac=metallo("ago",(.70,.70,.72),.12);P=vuoto("P",(0,0,0),(0,0,.72))
    W,Hh=.72,.24;pas=.0052;im=.0085
    def f(U,V,k=0):
        x=U-.20;v=V;pu=ss(v,0,.012)*.0052+ss(v,.004,.09)*.012;cuc=np.exp(-((v-im)/.0021)**2);fori=np.exp(-((np.mod(x,pas)-pas/2)/.0011)**2);arr=.0011*np.sin(x*2*PI/pas/2.)*np.exp(-(v-im)/.012)*(v>im)*.0;return pu-cuc*(.0017+.0012*(1-fori))+.0012*(fbm(U,V,26+k,4+k)-.5)*ss(v,.004,.03)+.0028*(fbm(U,V,7,8+k)-.5)*ss(v,.02,.08)+.00055*np.sin(x*2*PI/pas)*np.exp(-np.abs(v-im)/.006)
    for sg,m,k in((1,ve,0),(-1,li,2)): o=manto(f"pan{sg}",(-.20,0,0),(1,0,0),(0,sg,0),(0,0,1),W,Hh,.00095 if sg>0 else .0011,lambda U,V,k=k:f(U,V,k),m);figlio(o,P)
    figlio(tubo("cordone",[(x,.0004*math.sin(x*90),.0046+.0003*math.sin(x*140)) for x in np.linspace(-.2,.52,280)],.0033,cu),P);st=[]
    for sg in(1,-1):
        for i in range(-37,98):
            if sg>0 and i>9: continue
            x=i*pas;zf=float(f(np.array([[x+.20]]),np.array([[im]]))[0,0]);l=pas*.40;st.append([(x-l,sg*(im+.0002),zf-.0010),(x-l*.8,sg*(im+.0001),zf+.0009),(x,sg*im,zf+.0017),(x+l*.8,sg*(im-.0001),zf+.0009),(x+l,sg*(im-.0002),zf-.0010)])
    C=np.array([cur(q,14) for q in st]);figlio(fili("punti",C,.00062,fi,10),P)
    # pelo del velluto
    r=np.random.default_rng(3);N=170000;x=r.uniform(-.13,.42,N);v=.24*r.random(N)**1.7;z=f(x+.20,v);pe=mat("pelo",(.20,.007,.020),.6);b_=pe.node_tree.nodes["Principled BSDF"];b_.inputs["Sheen Weight"].default_value=1.;b_.inputs["Sheen Tint"].default_value=(1,.45,.45,1);P0=np.stack([x,v,z-.0002],1);d=np.stack([.35+r.normal(0,.25,N),.25+r.normal(0,.25,N),np.ones(N)],1);d/=np.linalg.norm(d,axis=1)[:,None];o=foglie("pelo_",P0,d,.0021,pe,3,.12);link(o);figlio(o,P)
    # ago curvo infilato, filo che lo segue, ditale
    x0=10*pas;R=.026;zc=.013;ago=[(x0+R*math.cos(a)+R*.9,im+.002*(a-1),zc+R*math.sin(a)) for a in np.linspace(3.75,.55,46)];B=Costr("ago_");k=len(ago)
    for i in range(k-1): u=i/(k-1);B.cil(ago[i],ago[i+1],.00088*min(1,.12+u*3.2),ac,12,.00088*min(1,.12+(i+1)/(k-1)*3.2),tappi=False)
    figlio(B.fine(),P);e=ago[-2];figlio(tubo("filo_",cur([(9*pas+.002,im,.004),(x0+.008,im+.010,.020),(x0+.030,im+.045,.034),(x0+.058,im+.040,.030),(x0+.060,im+.012,.027),e,(e[0]+.004,e[1]-.014,e[2]+.004),(e[0]+.020,e[1]-.030,.012),(e[0]+.05,e[1]-.050,.0125),(e[0]+.09,e[1]-.06,.013)],120),.00052,fi),P)
    di=metallo("dit",(.72,.55,.30),.22);q=figlio(tor("ditale",[(.0088,0),(.0094,.0004),(.0094,.0018),(.0088,.0024),(.0078,.017),(.0066,.0205),(.004,.0222),(0,.0226)],di,64),P);q.location=(-.052,.062,.0155);q.rotation_euler=(.10,-.06,0);F=[];N_=[]
    for j in range(8):
        for i in range(26): a=(i+.5*(j%2))*2*PI/26;z=.004+j*.0017;rr=.0088-.0010*(z-.0024)/.0146;F.append((rr*math.cos(a),rr*math.sin(a),z));N_.append((math.cos(a),math.sin(a),.05))
    q2=borchie("foss",F,N_,.00055,mat("foss_",(.10,.06,.025),.5,1),.25,8);figlio(q2,q)
    mira(cam,(-.085,-.135,.120),(.010,.006,.004),56,13.,(.006,.012,.006),-6);area("fin",(-.55,.60,.42),4.2,(1,.90,.76),.35,.6,(0,0,0),True);area("cielo",(.55,.35,.55),.9,(.78,.88,1),.5,.5,(0,0,0),True);area("fr",(-.1,-.7,.6),.55,(1,.95,.9),.5,.5,(0,0,0))
def det2(S,cam):
    """rotoli di tessuto impilati, teste a spirale, un lembo di velluto che scende"""
    mondo(S,A+"/hdri/apartment.exr",.22);T=tessuti();lb=rov("ripiano",(.24,.135,.07),(.40,.25,.14),(26,1.2,26),r=.4);ca=mat("cartone",(.36,.25,.15),.85);sol("rip",2.2,2.8,.045,.006,.004,lb,asse="z",c=(0,.0,-.0225));mu=intonaco("m",(.42,.36,.29),2,.9,.2,.08);lastra("mu",(-.9,-3,-1),(0,1,0),(0,0,1),6,4,mu)
    # asse dei rotoli lungo X: teste verso la camera
    r=random.Random(2);k=0;OR=[3,1,2,0,7,8,5,4,6,9,2,1]
    for fila,(z0,ys) in enumerate(((0,(-.33,-.165,0.,.165,.33)),(.143,(-.2475,-.0825,.0825,.2475)),(.286,(-.165,.0,.165)))):
        for y in ys:
            R=.0815;L=.62+r.uniform(-.02,.02);co=.0;t=OR[k%len(OR)];o=rotolo(f"r{k}",R,L,T[t],anima=.022,sp=.0036 if t!=3 else .0042,coda=.30 if (fila,round(y,2))==(2,0.) else .012,cade=.9 if fila==2 else .3,seg=64,seme=k);P=vuoto("pr",(.05+r.uniform(-.02,.03),y,z0+R),(0,0,-PI/2));o.parent=P;o.rotation_euler.y=(.35 if (fila,round(y,2))==(2,0.) else r.uniform(0,6));c=cil("anima",(0,0,0),.0215,L+.004,ca,40);c.rotation_euler.x=PI/2;c.parent=P;c2=cil("an2",(0,0,0),.0165,L+.010,mat("buio",(.012,.009,.007),.9),40);c2.rotation_euler.x=PI/2;c2.parent=P;k+=1
    lama=metallo("lama_f",(.60,.61,.63),.18);ott=metallo("ott_a",(.76,.54,.26),.2);f=forbici(ott,lama);f.location=(.40,-.12,.001);f.rotation_euler.z=1.1;f.scale=(1.25,)*3
    g=cil("rocch",(.405,.115,.027),.017,.040,T[1],40);[cil("roc_",(.405,.115,z),.021,.006,lb,40) for z in(.003,.051)]
    mira(cam,(1.30,-.50,.52),(.20,.012,.176),60,3.2,(.36,-.02,.20),0);area("fin",(1.0,-1.6,1.35),34,(1,.90,.76),.8,1.2,(.2,0,.15),True);area("alto",(.6,1.3,1.5),12,(.80,.90,1),1.0,.8,(.2,0,.1),True);area("dietro",(-.6,.6,1.2),8,(1,.75,.5),.4,1.2,(0,0,.3))
def det3(S,cam):
    dopo(S,cam,1.4);R=Matrix.Rotation(RZ,3,"Z");a=R@Vector((XF+.012,-WI-.045,.245));da=R@Vector((XF+.66,-WI-.42,.300));mira(cam,tuple(da),tuple(a),58,3.2,tuple(R@Vector((XF+.02,-WI-.03,.24))),0);area("chiave",tuple(R@Vector((1.5,-1.6,.9))),9,(1,.88,.72),.5,.8,tuple(a),True)
SV=dict(prima=(.095,dict(bloom=.10,sat=1.02,contr=1.18,vign=.36)),dopo=(.118,dict(bloom=.10,sat=1.12,contr=1.16,vign=.24)),d1=(.135,dict(bloom=.06,sat=1.10,contr=1.14)),d2=(.125,dict(bloom=.08,sat=1.10,contr=1.15)),d3=(.075,dict(bloom=.09,sat=1.10,contr=1.15)))
if __name__=="__main__": lancia("tappezzieri","tap",dict(prima=prima,dopo=dopo,d1=det1,d2=det2,d3=det3),cam_larga,SV,vicino=1/6.)
