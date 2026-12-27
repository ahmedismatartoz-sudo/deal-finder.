"""pezzi comuni di piastrellisti e tappezzieri: gres, zellige, esagoni, cocci, piante, gocce, comando di resa."""
import sys
Q="/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d";sys.path[:0]=[Q+"/src",Q+"/rip"]
import pst_base as RB
from am_casa import *
from pst_base import *
ARG=RB.ARG
def nb(t,k,**i):
    n=t.nodes.new(k)
    for a,v in i.items(): setattr(n,a,v)
    return n
def spos(t,v,a,b,k=(17.,23.,31.)):
    """posizione spostata a caso pezzo per pezzo (UV)"""
    c=t.nodes.new("ShaderNodeCombineXYZ");[t.links.new(_mat(t,"MULTIPLY",q,z),c.inputs[i]) for i,(q,z) in enumerate(((a,k[0]),(b,k[1]),(a,k[2])))];ad=t.nodes.new("ShaderNodeVectorMath");t.links.new(v,ad.inputs[0]);t.links.new(c.outputs[0],ad.inputs[1]);return ad.outputs[0]
def bump(t,b,h,forza,dist,prima=None):
    bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=forza;bu.inputs["Distance"].default_value=dist;t.links.new(h,bu.inputs["Height"])
    if prima: t.links.new(prima,bu.inputs["Normal"])
    t.links.new(bu.outputs[0],b.inputs["Normal"]);return bu.outputs[0]
def gres(n,c1,c2,ven,sc=1.1,r=.24,forte=.35,coat=.15):
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];a,b_=uvr(t);v=spos(t,g,a,b_)
    f=rumore(t,sc,5,.62,v).outputs[0];gr=rumore(t,150,2,.6,v).outputs[0];w=rumore(t,sc*1.3,3,.6,v);vm=t.nodes.new("ShaderNodeVectorMath");vm.operation="MULTIPLY_ADD";t.links.new(w.outputs[1],vm.inputs[0]);vm.inputs[1].default_value=(.5/sc,)*3;t.links.new(v,vm.inputs[2])
    col=rampa(t,_mat(t,"MULTIPLY_ADD",gr,.10,_mat(t,"SUBTRACT",f,.05)),[(.34,c1),(.66,c2)]).outputs[0];k=_mat(t,"SUBTRACT",1.,_mat(t,"DIVIDE",_mat(t,"ABSOLUTE",_mat(t,"SUBTRACT",rumore(t,sc*.9,3,.55,vm.outputs[0]).outputs[0],.5)),.022),cl_=True);col=_mix(t,"MIX",_mat(t,"MULTIPLY",_mat(t,"POWER",k,2.),forte),col,ven)
    to=_mat(t,"MULTIPLY_ADD",a,.10,.95);cc=t.nodes.new("ShaderNodeCombineColor");[t.links.new(to,cc.inputs[i]) for i in range(3)];t.links.new(_mix(t,"MULTIPLY",1.,col,cc.outputs[0]),b.inputs["Base Color"])
    t.links.new(_mat(t,"MULTIPLY_ADD",f,.22,r-.11),b.inputs["Roughness"]);b.inputs["Coat Weight"].default_value=coat;b.inputs["Coat Roughness"].default_value=.12;bump(t,b,gr,.12,.0006);return m
def posa(n,o,u,v,nn,w,h,a,b,g,m,sp=.010,smusso=.0012,seme=1,off=0.,x0=0.,y0=0.):
    """lastre a griglia a*b sul rettangolo w*h, sporgenti sp; x0,y0 = dove cade la prima fuga"""
    r=random.Random(seme);o,u,v,nn=map(Vector,(o,u,v,nn));B=Costr(n);i=0
    for i in range(-1,int(w/a)+2):
        for j in range(-2,int(h/b)+2):
            s0,s1=x0+(i-1)*a+g/2,x0+i*a-g/2;t0,t1=y0+(j-1)*b+g/2+((i*.618)%1)*off,y0+j*b-g/2+((i*.618)%1)*off;s0,s1,t0,t1=max(0,s0),min(w,s1),max(0,t0),min(h,t1)
            if s1-s0<.012 or t1-t0<.012: continue
            dz=r.uniform(-.0002,.0002);V=[o+u*p_+v*q+nn*z for z in(-.002,sp+dz) for p_,q in((s0,t0),(s1,t0),(s1,t1),(s0,t1))];k=len(B.uv);B.facce([tuple(q) for q in V],[(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)] if u.cross(v).dot(nn)>0 else [(7,6,5,4),(4,5,1,0),(5,6,2,1),(6,7,3,2),(7,4,0,3)],m);B.uv[k:]=[(r.random(),r.random())]*(len(B.uv)-k)
    q=B.fine();k=q.modifiers.new("b","BEVEL");k.width=smusso;k.segments=2;return q
def lastra(n,o,u,v,w,h,m): o,u,v=map(Vector,(o,u,v));return mesh(n,[tuple(q) for q in(o,o+u*w,o+u*w+v*h,o+v*h)],[(0,1,2,3)],m)
def smalto(n,toni,r=.06,var=.35,chiazze=.5):
    """zellige: smalto profondo, tono diverso per ogni pezzo, piu' chiaro dove lo smalto e' sottile"""
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];a,b_=uvr(t);v=spos(t,g,a,b_);f=rumore(t,16,4,.65,v).outputs[0];k=_mat(t,"MULTIPLY_ADD",_mat(t,"SUBTRACT",f,.5),chiazze,a)
    N=len(toni);t.links.new(rampa(t,k,[((i+.5)/N,c) for i,c in enumerate(toni)]).outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=r+.06;b.inputs["Coat Weight"].default_value=1;b.inputs["Coat Roughness"].default_value=r*.6;b.inputs["IOR"].default_value=1.55
    x=bump(t,b,rumore(t,26,2,.5,v).outputs[0],.35,.0022);bump(t,b,rampa(t,rumore(t,330,2,.6,v).outputs[0],[(.24,0.),(.30,1.)]).outputs[0],.25,.0006,x);return m
def zellige(n,o,u,v,nn,w,h,lato,g,m,seme=1,inc=.014,via=(),sp=.0085,K=(0,.012,.05,.2,.5,.8,.95,.988,1),salta=None,orlo=.0009):
    """piastrelline a mano: ognuna inclinata, gonfia e coi bordi storti"""
    r=np.random.default_rng(seme);o,u,v,nn=[np.array(q,float) for q in(o,u,v,nn)];nu,nv=int(round(w/lato)),int(round(h/lato));K=np.array(K);k=len(K);A,B_=np.meshgrid(K,K,indexing="ij");e=np.minimum(np.minimum(A,1-A),np.minimum(B_,1-B_));giu=np.where(e<=0,-.0062,np.where(e<.02,-.0011,0.));V=[];F=[];UV=[];i_,j_=np.meshgrid(np.arange(k-1),np.arange(k-1),indexing="ij");i_,j_=i_.ravel(),j_.ravel();f0=np.stack([i_*k+j_,(i_+1)*k+j_,(i_+1)*k+j_+1,i_*k+j_+1],1)
    if np.dot(np.cross(u,v),nn)<0: f0=f0[:,::-1]
    for i in range(nu):
        for j in range(nv):
            cu,cv=(i+.5)*w/nu,(j+.5)*h/nv
            if any(a<cu<b and c<cv<d for a,b,c,d in via) or (salta and salta(cu,cv,r)): continue
            lu,lv=w/nu-g,h/nv-g;p1,p2,p3,p4=r.uniform(-orlo,orlo,4);U=(A-.5)*lu*(1+(p1*(B_-.5)+p2*.3)/lu*2);W=(B_-.5)*lv*(1+(p3*(A-.5)+p4*.3)/lv*2);ti,tj=r.normal(0,inc,2);D=sp+r.normal(0,.0005)+U*ti+W*tj+giu+.0009*np.sin(A*r.uniform(2,5)+r.uniform(0,6))*np.sin(B_*r.uniform(2,5)+r.uniform(0,6))+.0007*(4*A*(1-A)*4*B_*(1-B_))
            F.append(f0+len(V)*k*k);V.append(o+(cu+U)[...,None]*u+(cv+W)[...,None]*v+D[...,None]*nn);UV.append(np.repeat(r.random((1,2)),len(f0)*4,0))
    q=mesh_np(n,np.concatenate([x.reshape(-1,3) for x in V]),np.concatenate(F),m,liscio=True);l=q.data.uv_layers.new();l.data.foreach_set("uv",np.concatenate(UV).astype(np.float32).ravel());return q
def esagoni(n,x0,x1,y0,y1,lato,g,m,z=0.,h=.004,seme=1,inc=.006,salta=None,fini=True):
    """mosaico esagonale vero, lato = distanza fra i piatti"""
    r=np.random.default_rng(seme);R=(lato-g)/math.sqrt(3);px=lato;py=lato*math.sqrt(3)/2;rr=np.array([1,.985,.95,.88,.60,.02]) if fini else np.array([1,.96,.80,.02]);zz=np.array([0,.62,.86,.96,1.,1.02])*h if fini else np.array([0,.80,1.,1.02])*h;an=np.arange(6)*PI/3+PI/6;C=[]
    for j in range(int((y1-y0)/py)+2):
        for i in range(int((x1-x0)/px)+2):
            x,y=x0+i*px+(j%2)*px/2,y0+j*py
            if x<x0 or x>x1 or y<y0 or y>y1 or (salta and salta(x,y)): continue
            C.append((x,y))
    C=np.array(C);N=len(C);k=len(rr);base=np.stack([np.outer(rr*R,np.cos(an)),np.outer(rr*R,np.sin(an)),np.repeat(zz[:,None],6,1)],-1).reshape(-1,3);V=base[None]+np.concatenate([C,np.full((N,1),z)],1)[:,None];ti=r.normal(0,inc,(N,2));V[...,2]+=(base[None,:,0]*ti[:,:1]+base[None,:,1]*ti[:,1:])+r.normal(0,.0001,(N,1))
    i,j=np.meshgrid(np.arange(k-1),np.arange(6),indexing="ij");i,j=i.ravel(),j.ravel();f=np.stack([i*6+j,i*6+(j+1)%6,(i+1)*6+(j+1)%6,(i+1)*6+j],1);F=(f[None]+(np.arange(N)*k*6)[:,None,None]).reshape(-1,4);q=mesh_np(n,V.reshape(-1,3),F,m,liscio=True);l=q.data.uv_layers.new();l.data.foreach_set("uv",np.repeat(r.random((N,2)),len(f)*4,0).astype(np.float32).ravel());return q
def taglia(P,p0,d):
    """tiene la parte di poligono a sinistra della retta p0,d"""
    s=lambda q:d[0]*(q[1]-p0[1])-d[1]*(q[0]-p0[0]);R=[]
    for a,b in zip(P,P[1:]+P[:1]):
        x,y=s(a),s(b)
        if x>=0: R.append(a)
        if x*y<0: k=x/(x-y);R.append((a[0]+(b[0]-a[0])*k,a[1]+(b[1]-a[1])*k))
    return R
def prisma(B,P,sp,m,M=None,md=None,uv=None):
    """poligono 2D estruso: M = matrice 4x4; md = materiale del taglio (biscotto)"""
    n=len(P);V=[Vector((x,y,z)) for z in(0,sp) for x,y in P];V=[tuple(M@q) if M else tuple(q) for q in V];k=len(B.uv);B.facce(V,[tuple(range(n,2*n)),tuple(range(n))[::-1]],m);B.facce(V,[(i,(i+1)%n,n+(i+1)%n,n+i) for i in range(n)],md or m)
    if uv: B.uv[k:]=[uv]*(len(B.uv)-k)
def smussa(q,w=.001,s=2): k=q.modifiers.new("b","BEVEL");k.width=w;k.segments=s;k.limit_method="ANGLE";return q
def gocce(n,P,R,m,piatto=.55,sbava=None,seg=14):
    """gocce d'acqua (P centri, R raggi) sul piano XY"""
    pr=[(1.,0.),(.99,.10),(.93,.30),(.78,.60),(.52,.86),(.25,.97),(.02,1.)];a=np.arange(seg)*2*PI/seg;r=np.random.default_rng(3);V=[];k=len(pr);N=len(R)
    base=np.array([[(x*math.cos(q),x*math.sin(q),y) for q in a] for x,y in pr]).reshape(-1,3);S_=1+.16*np.sin(a[None]*2+r.uniform(0,6,(N,1)))+.07*np.sin(a[None]*3+r.uniform(0,6,(N,1)));S_=np.tile(S_,(1,k));V=base[None]*np.stack([S_*R[:,None],S_*R[:,None],np.repeat(R[:,None]*piatto,k*seg,1)],-1)+P[:,None]
    i,j=np.meshgrid(np.arange(k-1),np.arange(seg),indexing="ij");i,j=i.ravel(),j.ravel();f=np.stack([i*seg+j,i*seg+(j+1)%seg,(i+1)*seg+(j+1)%seg,(i+1)*seg+j],1);q=mesh_np(n,V.reshape(-1,3),(f[None]+(np.arange(N)*k*seg)[:,None,None]).reshape(-1,4),m,liscio=True);q.visible_shadow=False;return q
def pianta(n,c,h,k=13,seme=1,c1=(.020,.060,.022),c2=(.07,.15,.05),larg=.085,apre=.55,lam=.52):
    """foglie grandi lanceolate su gambo ad arco"""
    r=random.Random(seme);mf=foglia_m(n+"_f",c1,c2,.30);mg=mat(n+"_g",(.09,.16,.05),.5);B=Costr(n+"_gg");V=[];F=[]
    for i in range(k):
        a=i*2.399+r.uniform(-.3,.3);u_=(i+1)/k;H_=h*(1.05-.45*u_)*r.uniform(.9,1.05);A_=apre*(.25+.9*u_)*r.uniform(.85,1.1);L=lam*(1-.25*u_);d=np.array([math.cos(a),math.sin(a),0]);la=np.array([-d[1],d[0],0]);G=lambda s:np.array([0,0,0])+d*A_*h*.55*s**1.7+np.array([0,0,H_*(s-.18*s**3*u_*1.8)])
        B.tubo([tuple(np.array(c)+G(s)) for s in np.linspace(0,1,9)],.006*(1-.4*u_),mg,6);p0=G(1.);t0=G(1.)-G(.93);t0/=np.linalg.norm(t0);N=14;b0=len(V);P=p0.copy();tt=t0.copy();ca=r.uniform(.8,1.5)*(1+u_)
        for j in range(N+1):
            s=j/N;w=larg*(math.sin(PI*min(1,s*.98+.02)**.72))**.9*(1.12-.35*s)
            for q in(-1,-.5,0,.5,1): V.append(tuple(np.array(c)+P+la*w*q+np.array([0,0,1])*(abs(q)*w*.42+.006*math.sin(s*22+q*3+i))-d*0))
            tt=tt+np.array([0,0,-ca/N*1.0]);tt/=np.linalg.norm(tt);P=P+tt*L/N
        for j in range(N):
            for q in range(4): e=b0+j*5+q;F.append((e,e+1,e+6,e+5))
    B.fine();return mesh(n,V,F,mf,liscio=True)
def telo_piegato(n,c,w,d,h,strati,m,rz=0):
    """asciugamani piegati in pila"""
    P=vuoto(n,c,(0,0,rz));r=random.Random(5)
    for i in range(strati): figlio(sol(f"{n}{i}",w*r.uniform(.96,1.),d*r.uniform(.97,1.),h,h*.46,h*.44,m,asse="z",c=(r.uniform(-.004,.004),r.uniform(-.004,.004),h*(i+.5)*.96)),P)
    return P
def lancia(nome,sigla,FA,camera,SV,limiti=dict(v=195,l=165,d=105),vicino=1/8.,secondi=None):
    """python <nicchia>.py prima,dopo,prof,d1… [scala] [campioni]; scala<1 -> prove/<sigla>_*.jpg"""
    k=float(ARG[1]) if len(ARG)>1 else 1.;sp=int(ARG[2]) if len(ARG)>2 else 20;D=f"{Q}/web/m/{nome}";os.makedirs(D,exist_ok=True);RB.SV.clear();RB.SV.update(SV)
    def uno(n):
        t0=time.time();pr=n.startswith("prof");l=n.endswith("_l");b="dopo" if pr else n.split("_")[0];de=b[0]=="d" and b!="dopo";w,h=[int(round(q*k)) for q in MIS["d" if de else "l" if l else "v"]];exr=f"{Q}/resa/{sigla}_{n}{'' if k==1 else '_p'}.exr";out=f"{D}/{n}.webp" if k==1 else f"{Q}/prove/{sigla}_{n}.jpg"
        if not(os.environ.get("SOLO") and os.path.exists(exr)):
            S,cam=avvia(w,h,sp);FA[b](S,cam)
            if b in("prima","dopo"): camera(cam,l)
            for m in bpy.data.materials:
                if m.node_tree and any(q.type=="EMISSION" for q in m.node_tree.nodes): m.cycles.emission_sampling="NONE"
            print(n,"scena",round(time.time()-t0,1),"s",flush=True)
            if pr:
                s_=(960,600) if l else (540,810);out=out if k==1 else out.replace(".jpg",".webp");RB.profondita(S,out,*s_);return
            S.cycles.time_limit=(limiti["d"] if de else limiti["l" if l else "v"]) if k==1 else 45;S.render.filepath=exr;bpy.ops.render.render(write_still=True);print(n,"resa",round(time.time()-t0,1),"s",flush=True)
        sviluppo(n,exr,out,155 if de else 225)
    import traceback
    for n in ARG[0].split(","):
        try: uno(n)
        except Exception: traceback.print_exc();print("ERRORE",n,flush=True)
__all__=[k for k in globals() if not k.startswith("__")]
