"""pt_base.py · pezzi comuni di parrucchieri e toelettatura: resa con esposizione automatica, peli e capelli veri (curve), cuoio, graniglia, flaconi, asciugamani, bolle"""
import sys
sys.path.insert(0,"/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d/rip")
from inf_base import *
from mathutils import kdtree
from mondo import siepe
import traceback
def leggi(f):
    im=bpy.data.images.load(f);im.colorspace_settings.name="Non-Color";w,h=im.size;a=np.empty(w*h*4,np.float32);im.pixels.foreach_get(a);bpy.data.images.remove(im);return a.reshape(h,w,4)[::-1,:,:3]
class Base(Scena):
    """tono medio voluto (tg) -> esposizione da sola"""
    tg=.20;ACCESI=();limite=170
    def __init__(s,dopo,det=None,sp=18):
        super().__init__(dopo,det,sp);c=s.S.cycles;c.diffuse_bounces=3;c.max_bounces=6;c.glossy_bounces=4;c.transmission_bounces=5;c.transparent_max_bounces=14;c.adaptive_threshold=.06
        for n in s.ACCESI:
            if n in bpy.data.materials: bpy.data.materials[n].cycles.emission_sampling="AUTO"
    def rendi(s,w,h,k=1.,tieni=None):
        S=s.S;S.cycles.time_limit=(125 if s.det else s.limite)*(1 if k==1 else .3);S.render.resolution_x=int(w*k);S.render.resolution_y=int(h*k);f=f"/dev/shm/pt_{os.getpid()}.exr";S.render.filepath=f;t=time.time();bpy.ops.render.render(write_still=True)
        a=leggi(f);g=np.exp(np.log(np.maximum(a@np.array([.2126,.7152,.0722],np.float32),1e-3)).mean());esp=float(np.log2(s.tg/g));im=sviluppa(f,**dict(s.svil,esp=esp))
        if tieni: __import__("shutil").move(f,tieni)
        else: os.remove(f)
        print(f"RESA {S.render.resolution_x}x{S.render.resolution_y} {time.time()-t:.0f}s esp {esp:+.2f}",flush=True);return im
def lavora2(nome,Cl,camere,vic,lon,argv):
    """prova [viste] | viste: ogni immagine e' salvata appena resa"""
    D=f"{R_}/web/m/{nome}";V=list(argv) or ["prima","dopo","prof"]
    if V[0]=="prova":
        F=[]
        for v in V[1:] or ["prima","dopo","dopo_l","d1","d2","d3"]:
            det=v if v in("d1","d2","d3") else None;t=time.time()
            try: s=Cl(det is not None or v.startswith("dopo"),det,12);b=det or ("l" if v.endswith("_l") else "v");camere(s,b);print(v,"scena",round(time.time()-t),"s",flush=True);F.append(s.rendi(*MIS["d" if det else b],.42))
            except Exception: print("ERRORE",v,flush=True);traceback.print_exc(limit=-3,file=sys.stdout);continue
            h=max(i.size[1] for i in F);im=Image.new("RGB",(sum(i.size[0]+6 for i in F),h));x=0
            for i in F: im.paste(i,(x,0));x+=i.size[0]+6
            im.save(f"{R_}/prove/{nome}_x.jpg",quality=93)
        return
    G={}
    for v in V: det=v if v in("d1","d2","d3") else None;G.setdefault((det is not None or not v.startswith("prima"),det),[]).append(v)
    for (dopo,det),L in G.items():
        t=time.time();s=Cl(dopo,det);print(L,"scena",round(time.time()-t),"s",flush=True)
        for v in L:
            b=det or ("l" if v.endswith("_l") else "v");camere(s,b)
            if v.startswith("prof"): salva(s.profondita(*((960,600) if b=="l" else (540,810)),vic,lon),f"{D}/{v}.webp",90)
            else: salva(s.rendi(*MIS["d" if det else b],tieni=f"{R_}/resa/{nome}_{v}.exr"),f"{D}/{v}.webp",160 if det else 230)
# ------------------------------------------------------------ peli e capelli
def capelli(n,P,r,m,punta=.35):
    """P (N,S,3) punti; r raggio alla radice (numero o N)"""
    N,K=P.shape[:2];c=bpy.data.hair_curves.new(n);c.add_curves([K]*N);c.attributes["position"].data.foreach_set("vector",P.astype(np.float32).ravel())
    a=c.attributes.get("radius") or c.attributes.new("radius","FLOAT","POINT");s=np.linspace(0,1,K);q=np.broadcast_to(np.asarray(r,float).reshape(-1,1),(N,1))*(1-(1-punta)*s**2)[None];a.data.foreach_set("value",q.astype(np.float32).ravel());c.materials.append(m);return link(bpy.data.objects.new(n,c))
def pelo_m(n,c1,c2,var=.35,sc=14,r=.45,luc=.25,spec=.35):
    """pelo: tono che cambia a chiazze e da pelo a pelo, punta piu' chiara, un po' di luce che passa"""
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];h=t.nodes.new("ShaderNodeHairInfo");f=_mat(t,"MULTIPLY_ADD",h.outputs["Random"],.45,_mat(t,"MULTIPLY",rumore(t,sc,3,.6,P).outputs[0],.75));c=rampa(t,f,[(.32,c1),(.85,c2)]).outputs[0]
    c=_mix(t,"MULTIPLY",1.,c,rampa(t,h.outputs["Intercept"],[(0.,1-var),(1.,1.)]).outputs[0]);t.links.new(c,b.inputs["Base Color"]);b.inputs["Roughness"].default_value=r;b.inputs["Specular IOR Level"].default_value=spec
    o=next(q for q in t.nodes if q.type=="OUTPUT_MATERIAL");tr=t.nodes.new("ShaderNodeBsdfTranslucent");t.links.new(c,tr.inputs[0]);x=t.nodes.new("ShaderNodeMixShader");x.inputs[0].default_value=luc;t.links.new(b.outputs[0],x.inputs[1]);t.links.new(tr.outputs[0],x.inputs[2]);t.links.new(x.outputs[0],o.inputs[0]);return m
def campiona(o,N,seme=0):
    """punti a caso sulla pelle di una mesh, con normale"""
    me=o.data;me.calc_loop_triangles();V=np.empty(len(me.vertices)*3,np.float32);me.vertices.foreach_get("co",V);V=V.reshape(-1,3);T=np.empty(len(me.loop_triangles)*3,np.int32);me.loop_triangles.foreach_get("vertices",T);T=T.reshape(-1,3);VN=np.empty(len(V)*3,np.float32);me.vertex_normals.foreach_get("vector",VN);VN=VN.reshape(-1,3)
    A,B,C=V[T[:,0]],V[T[:,1]],V[T[:,2]];ar=np.linalg.norm(np.cross(B-A,C-A),axis=1);g=np.random.default_rng(seme);i=g.choice(len(T),N,p=ar/ar.sum());u,v=g.random((N,1)),g.random((N,1));k=u+v>1;u,v=np.where(k,1-u,u),np.where(k,1-v,v);P=A[i]*(1-u-v)+B[i]*u+C[i]*v;Q=VN[T[i,0]]*(1-u-v)+VN[T[i,1]]*u+VN[T[i,2]]*v;return P,Q/np.linalg.norm(Q,axis=1)[:,None]
def onde(P,sc,seme,ott=3):
    """rumore vettoriale morbido fatto di seni: (N,3) in -1..1"""
    g=np.random.default_rng(seme);o=np.zeros_like(P);k=1.
    for i in range(ott):
        for _ in range(3): W=g.normal(size=(3,3))*sc*2**i;o+=k*np.sin(P@W.T+g.uniform(0,6.28,3))
        k*=.55
    return o/3.2
def pettina(P,N,L,K=2500,seg=8,ciuffo=.6,ricci=(.003,1.3),caos=.25,grav=.3,verso=None,piega=0.,seme=0,sc=22):
    """punti dei peli: P radici, N normali, L lunghezze; K ciocche; verso (N,3) direzione di piega"""
    g=np.random.default_rng(seme);D=N*(1-piega)+(verso*piega if verso is not None else 0)+caos*onde(P,sc,seme)+g.normal(0,.10,P.shape);D/=np.linalg.norm(D,axis=1)[:,None];s=np.linspace(0,1,seg)[None,:,None];L=np.asarray(L,float).reshape(-1,1,1)
    G=np.zeros((1,1,3));G[...,2]=-1;Q=P[:,None]+L*(D[:,None]*s*(1-.25*grav*s)+G*grav*s**2);k=g.choice(len(P),min(K,len(P)),replace=False);kd=kdtree.KDTree(len(k));[kd.insert(P[j],i) for i,j in enumerate(k)];kd.balance();ix=np.array([kd.find(p_)[1] for p_ in P]);G_=k[ix]
    C=Q[G_];w=(s**1.3)*ciuffo*g.uniform(.7,1.,(len(P),1,1));Q=Q*(1-w)+C*w;d=D[G_];u=np.cross(d,[.3,.5,.81]);u/=np.linalg.norm(u,axis=1)[:,None]+1e-9;v=np.cross(d,u);fa=g.uniform(0,6.28,len(k))[ix][:,None,None]+g.normal(0,.35,(len(P),1,1));gi=(g.uniform(.7,1.3,len(k))*np.where(g.random(len(k))<.5,1,-1))[ix][:,None,None]*ricci[1]*2*PI
    return Q+ricci[0]*np.minimum(1,L/.018)*s**.7*(u[:,None]*np.cos(fa+gi*s)+v[:,None]*np.sin(fa+gi*s))
def ciocche(n,C,N,m,raggio=.12,L=.07,seme=0,r=.00022,z=.0015,alto=.012):
    """mucchietti di capelli tagliati per terra: C centri (x,y,quanto)"""
    g=np.random.default_rng(seme);q=np.array([c[2] for c in C],float);i=g.choice(len(C),N,p=q/q.sum());C=np.array(C)[i];k=3;a0=g.uniform(0,6.28,(len(q)*6,));gr=g.integers(0,6,N)+i*6;of=g.normal(0,1,(len(q)*6,2))[gr]*raggio*.8*q[i][:,None]**.5;p0=C[:,:2]+of+g.normal(0,1,(N,2))*raggio*.20*q[i][:,None]**.5;a=a0[gr]+g.normal(0,.35,N);l=L*g.uniform(.4,1.3,N);cu=(g.normal(0,1,len(q)*6)[gr]*18+g.normal(0,8,N));s=np.linspace(0,1,9);A=a[:,None]+cu[:,None]*l[:,None]*s[None]
    st=(l/8)[:,None];X=p0[:,:1]+np.cumsum(np.cos(A)*st,1);Y=p0[:,1:]+np.cumsum(np.sin(A)*st,1);Z=z+alto*g.random(N)[:,None]*np.sin(s*PI)[None]*np.exp(-(of**2).sum(1)/raggio**2)[:,None];return capelli(n,np.stack([X,Y,Z],2),r,m,.6)
# ------------------------------------------------------------ materiali
def cuoio(n,col,r=.40,grana=520,forte=.35,coat=.12,rughe=.35,var=.22):
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];f=rumore(t,5,4,.6,P).outputs[0];t.links.new(rampa(t,f,[(.3,tuple(c*(1-var) for c in col)),(.7,tuple(min(1,c*(1+var*.6)) for c in col))]).outputs[0],b.inputs["Base Color"]);t.links.new(_mat(t,"MULTIPLY_ADD",f,.22,r-.11),b.inputs["Roughness"]);b.inputs["Coat Weight"].default_value=coat;b.inputs["Coat Roughness"].default_value=.25
    v=t.nodes.new("ShaderNodeTexVoronoi");v.inputs["Scale"].default_value=grana;t.links.new(P,v.inputs["Vector"]);b1=t.nodes.new("ShaderNodeBump");b1.inputs["Strength"].default_value=forte;b1.inputs["Distance"].default_value=.0006;t.links.new(v.outputs["Distance"],b1.inputs["Height"]);b2=t.nodes.new("ShaderNodeBump");b2.inputs["Strength"].default_value=rughe;b2.inputs["Distance"].default_value=.006;t.links.new(rumore(t,16,4,.6,P).outputs[0],b2.inputs["Height"]);t.links.new(b2.outputs[0],b1.inputs["Normal"]);t.links.new(b1.outputs[0],b.inputs["Normal"]);return m
def graniglia(n,fondo,tinte,r=.16,sc=(34,75),lastra=.9,giunto=(.30,.27,.23),mult=1.):
    """terrazzo: due misure di scaglie colorate nel legante, lastre con giunto sottile"""
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];w=rumore(t,60,2,.5,P);vm=t.nodes.new("ShaderNodeVectorMath");vm.operation="MULTIPLY_ADD";t.links.new(w.outputs[1],vm.inputs[0]);vm.inputs[1].default_value=(.012,)*3;t.links.new(P,vm.inputs[2]);c=_mix(t,"MULTIPLY",1.,fondo,rampa(t,rumore(t,240,2,.6,P).outputs[0],[(.3,.86),(.7,1.06)]).outputs[0])
    for i,(s_,sg) in enumerate(((sc[1],.30),(sc[0],.36))):
        v=t.nodes.new("ShaderNodeTexVoronoi");v.voronoi_dimensions="2D";v.inputs["Scale"].default_value=s_;t.links.new(vm.outputs[0],v.inputs["Vector"]);x=t.nodes.new("ShaderNodeSeparateColor");t.links.new(v.outputs["Color"],x.inputs[0]);k=_mat(t,"MULTIPLY",_mat(t,"LESS_THAN",v.outputs["Distance"],_mat(t,"MULTIPLY_ADD",x.outputs[1],.22,sg-.11)),_mat(t,"GREATER_THAN",x.outputs[2],.25+.12*i));q=rampa(t,x.outputs[0],[(j/len(tinte),h) for j,h in enumerate(tinte)]);q.color_ramp.interpolation="CONSTANT";c=_mix(t,"MIX",k,c,q.outputs[0])
    br=t.nodes.new("ShaderNodeTexBrick");br.offset=0;br.inputs["Scale"].default_value=1;br.inputs["Brick Width"].default_value=br.inputs["Row Height"].default_value=lastra;br.inputs["Mortar Size"].default_value=.0016;br.inputs["Color1"].default_value=(1,1,1,1);br.inputs["Color2"].default_value=(.95,.95,.95,1);br.inputs["Mortar"].default_value=(*giunto,1);t.links.new(P,br.inputs["Vector"]);c=_mix(t,"MULTIPLY",1.,_mix(t,"MULTIPLY",1.,c,br.outputs[0]),(mult,mult,mult))
    t.links.new(c,b.inputs["Base Color"]);t.links.new(_mat(t,"MULTIPLY_ADD",rumore(t,2.2,4,.6,P).outputs[0],.16,r-.08),b.inputs["Roughness"]);return m
def specchio_m(n,sporco=0.):
    m,t,b=nodi(n);b.inputs["Base Color"].default_value=(.90,.91,.91,1);b.inputs["Metallic"].default_value=1;b.inputs["Roughness"].default_value=.012
    if sporco:
        P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(1,1,.35);t.links.new(P,mp.inputs[0]);a=rumore(t,7,5,.68,mp.outputs[0]).outputs[0];t.links.new(rampa(t,a,[(.30,.16),(.66,.55)]).outputs[0],b.inputs["Roughness"]);t.links.new(rampa(t,rumore(t,3.5,5,.7,P).outputs[0],[(.40,.75),(.62,.15)]).outputs[0],b.inputs["Metallic"]);b.inputs["Base Color"].default_value=(.42,.42,.38,1)
    return m
def bolla_m(n="bolla"):
    """pellicola di sapone: trasparente al centro, riflesso iridescente verso il bordo"""
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");lw=t.nodes.new("ShaderNodeLayerWeight");lw.inputs[0].default_value=.5;f=lw.outputs["Facing"];N=t.nodes.new("ShaderNodeNewGeometry");k=_mat(t,"FRACT",_mat(t,"MULTIPLY_ADD",f,1.7,rumore(t,14,2,.5,N.outputs["Position"]).outputs[0]));c=rampa(t,k,[(0.,(1,.62,.78)),(.25,(1,.86,.55)),(.5,(.55,.95,.85)),(.75,(.55,.72,1)),(1.,(1,.62,.78))]).outputs[0]
    gl=t.nodes.new("ShaderNodeBsdfGlossy");gl.inputs["Roughness"].default_value=.02;t.links.new(_mix(t,"MIX",.55,c,(1,1,1)),gl.inputs[0]);tr=t.nodes.new("ShaderNodeBsdfTransparent");x=t.nodes.new("ShaderNodeMixShader");t.links.new(rampa(t,f,[(0.,.05),(.50,.13),(.80,.45),(1.,.95)]).outputs[0],x.inputs[0]);t.links.new(tr.outputs[0],x.inputs[1]);t.links.new(gl.outputs[0],x.inputs[2]);t.links.new(x.outputs[0],o.inputs[0]);return m
def schiuma_m(n="schiuma",sc=150,celle=False):
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];b.inputs["Base Color"].default_value=(.90,.92,.93,1);b.inputs["Roughness"].default_value=.42;b.inputs["Subsurface Weight"].default_value=.25;b.inputs["Subsurface Radius"].default_value=(.01,.01,.012);p_=None
    for s_,d in((sc*.42,.006),(sc,.003),(sc*2.6,.0012)):
        v=t.nodes.new("ShaderNodeTexVoronoi");v.inputs["Scale"].default_value=s_;t.links.new(P,v.inputs["Vector"]);bu=t.nodes.new("ShaderNodeBump");bu.invert=True;bu.inputs["Strength"].default_value=.42 if celle else .75;bu.inputs["Distance"].default_value=d;t.links.new(_mat(t,"POWER",v.outputs["Distance"],2.),bu.inputs["Height"])
        if p_: t.links.new(p_.outputs[0],bu.inputs["Normal"])
        p_=bu
    t.links.new(p_.outputs[0],b.inputs["Normal"])
    if celle: # bordo delle bollicine piu' scuro: la schiuma si legge a celle
        q=None
        for s_,k in((sc*.42,.86),(sc,.90)): v=t.nodes.new("ShaderNodeTexVoronoi");v.inputs["Scale"].default_value=s_;t.links.new(P,v.inputs["Vector"]);z=rampa(t,v.outputs["Distance"],[(.38,(1.,1.,1.)),(.72,(k*.95,k*.99,k*1.02))]).outputs[0];q=z if q is None else _mix(t,"MULTIPLY",1.,q,z)
        t.links.new(_mix(t,"MULTIPLY",1.,q,(.93,.94,.95)),b.inputs["Base Color"])
    return m
def ambra(n="ambra",col=(.55,.17,.025)):
    m=mat(n,col,.03,0,.6,None,0,1,1.45);return m
# (rovere e noce a tavole: da ristrutturazioni.py)
def uvr(t):
    x=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(t.nodes.new("ShaderNodeTexCoord").outputs["UV"],x.inputs[0]);return x.outputs[0],x.outputs[1]
def rov(n,c1=(.36,.215,.115),c2=(.56,.38,.225),asse=(1.3,26,26),rot=0,r=.42,var=.35,coat=0):
    """rovere: fibra allungata, ogni tavola (numero a caso nell'UV) con la sua vena e il suo tono"""
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];a,b_=uvr(t);m1=t.nodes.new("ShaderNodeMapping");m1.inputs["Rotation"].default_value[2]=rot;t.links.new(g,m1.inputs[0]);c=t.nodes.new("ShaderNodeCombineXYZ");[t.links.new(_mat(t,"MULTIPLY",k,q),c.inputs[i]) for i,(k,q) in enumerate(((a,17.),(b_,23.),(a,31.)))]
    ad=t.nodes.new("ShaderNodeVectorMath");t.links.new(m1.outputs[0],ad.inputs[0]);t.links.new(c.outputs[0],ad.inputs[1]);m2=t.nodes.new("ShaderNodeMapping");m2.inputs["Scale"].default_value=asse;t.links.new(ad.outputs[0],m2.inputs[0]);v=m2.outputs[0]
    f=rumore(t,1.,4,.62,v).outputs[0];p_=rumore(t,5.,2,.6,v).outputs[0];l=rumore(t,.22,2,.5,v).outputs[0];k=_mat(t,"MULTIPLY_ADD",f,.60,_mat(t,"MULTIPLY_ADD",l,.55,_mat(t,"MULTIPLY",p_,.22)))
    col=rampa(t,k,[(.50,c1),(.86,c2)]).outputs[0];to=_mat(t,"MULTIPLY_ADD",a,var,1-var/2);cc=t.nodes.new("ShaderNodeCombineColor");[t.links.new(q,cc.inputs[i]) for i,q in enumerate((to,_mat(t,"MULTIPLY_ADD",to,.94,.05),_mat(t,"MULTIPLY_ADD",to,.86,.12)))]
    t.links.new(_mix(t,"MULTIPLY",1.,col,cc.outputs[0]),b.inputs["Base Color"]);t.links.new(_mat(t,"MULTIPLY_ADD",p_,.16,r-.08),b.inputs["Roughness"]);b.inputs["Coat Weight"].default_value=coat
    bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.25;bu.inputs["Distance"].default_value=.0012;t.links.new(k,bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
# ------------------------------------------------------------ oggetti
def palle(n,C,R,m,seg=16):
    """tante sfere in una mesh sola"""
    a=np.linspace(0,PI,seg//2+1);b=np.arange(seg)*2*PI/seg;V=np.stack([np.outer(np.sin(a),np.cos(b)),np.outer(np.sin(a),np.sin(b)),np.repeat(np.cos(a)[:,None],seg,1)],2).reshape(-1,3);F=[(i*seg+j,(i+1)*seg+j,(i+1)*seg+(j+1)%seg,i*seg+(j+1)%seg) for i in range(seg//2) for j in range(seg)];F=np.array(F);C,R=np.array(C,float),np.array(R,float);W=(C[:,None]+V[None]*R[:,None,None]).reshape(-1,3);G=(F[None]+np.arange(len(C))[:,None,None]*len(V)).reshape(-1,4);return mesh_np(n,W,G,m,liscio=True)
def flacone(tipo,c,h,m,mt,eti=None,rz=0,scala=1.):
    """0 pompa · 1 contagocce · 2 vasetto · 3 spray cilindrico · 4 borraccia metallo"""
    P=vuoto("flac",c,(0,0,rz),s=scala);r={0:.034,1:.022,2:.040,3:.026,4:.029}[tipo];A=lambda o:figlio(o,P)
    if tipo in(0,3,4): pr=[(0,0),(r-.004,0),(r-.001,.0015),(r,.005),(r,h*.70),(r*.97,h*.735),(r*.80,h*.775),(r*.48,h*.80),(r*.42,h*.81),(r*.42,h*.84),(0,h*.84)]
    elif tipo==1: pr=[(0,0),(r-.003,0),(r,.003),(r,h*.52),(r*.92,h*.57),(r*.52,h*.62),(r*.50,h*.66),(0,h*.66)]
    else: pr=[(0,0),(r-.004,0),(r,.004),(r,h*.66),(r*.94,h*.70),(0,h*.70)]
    A(tor("fl_c",pr,m,48))
    if eti: z0,z1=h*.16,h*(.55 if tipo!=1 else .42);A(tor("fl_e",[(r+.0002,z0),(r+.0005,z0),(r+.0005,z1),(r+.0002,z1)],eti,48))
    if tipo==0: A(tor("fl_t",[(0,h*.835),(r*.52,h*.835),(r*.52,h*.875),(r*.46,h*.882),(.0045,h*.885),(.0045,h*.94),(r*.36,h*.942),(r*.38,h*.955),(r*.36,h*.975),(0,h*.98)],mt,36));A(tubo("fl_b",cur([(0,0,h*.96),(.020,0,h*.965),(.036,0,h*.962),(.043,0,h*.940)],14),.0042,mt))
    elif tipo==1: A(tor("fl_t",[(0,h*.655),(r*.62,h*.655),(r*.62,h*.80),(r*.56,h*.81),(r*.34,h*.815),(r*.36,h*.90),(r*.30,h*.97),(0,h*.99)],mt,36))
    elif tipo==2: A(tor("fl_t",[(0,h*.70),(r*1.02,h*.70),(r*1.03,h*.715),(r*1.03,h*.965),(r*1.0,h*.99),(0,h)],mt,48))
    elif tipo==3: A(tor("fl_t",[(0,h*.82),(r*.70,h*.82),(r*.72,h*.83),(r*.72,h*.985),(r*.68,h),(0,h)],mt,40))
    else: A(tor("fl_t",[(0,h*.835),(r*.56,h*.835),(r*.58,h*.845),(r*.58,h*.93),(r*.52,h*.94),(0,h*.94)],mt,40))
    return P
def asciug(n,c,w,d,t_,m,seme=0,rz=0,P=None):
    """telo piegato in quattro: due U una nell'altra, piega verso -Y; spessore 4*t_"""
    g=np.random.default_rng(seme);nx=46;X=np.concatenate([np.linspace(-w/2,-w/2+t_*.6,5)[:-1],np.linspace(-w/2+t_*.6,w/2-t_*.6,nx),np.linspace(w/2-t_*.6,w/2,5)[1:]]);kx=np.sqrt(np.clip(1-((np.abs(X)-(w/2-t_*.6))/(t_*.6)).clip(0)**2,.02,1));Vs=[];Fs=[];b0=0
    for r,y0 in((1.5*t_,0),(.5*t_,1.02*t_)):
        y1=d*g.uniform(.985,1.);L=[(y,2*t_-r,0,-1) for y in np.linspace(y1,y0+r,16)[:-1]]+[(y0+r-r*math.sin(a),2*t_-r*math.cos(a),-math.sin(a),-math.cos(a)) for a in np.linspace(0,PI,15)]+[(y,2*t_+r,0,1) for y in np.linspace(y0+r,y1,16)[1:]];L=np.array(L);C,N=L[:,:2],L[:,2:];k=t_*.49;S=np.concatenate([np.stack([C+N*k,N],1),np.stack([C-N*k,-N],1)[::-1]]);n_=len(S)
        for i,x in enumerate(X):
            q=C;o=np.concatenate([C+N*k*kx[i],(C-N*k*kx[i])[::-1]]);f=.10*t_*np.sin(x*31+o[:,1]*140+seme)+.10*t_*np.sin(x*13+o[:,0]*22+seme*2);sg=.16*t_*np.sin((x/w+.5)*PI)*(o[:,1]/(4*t_));Vs.append(np.column_stack([np.full(n_,x)+.004*np.sin(o[:,1]*90+seme)*(abs(x)/w*2)**4,o[:,0]+f*.8,o[:,1]+f*(o[:,1]>t_)-sg]))
        i,j=np.meshgrid(np.arange(len(X)-1),np.arange(n_),indexing="ij");i,j=i.ravel(),j.ravel();jj=(j+1)%n_;Fs.append(b0+np.stack([i*n_+j,i*n_+jj,(i+1)*n_+jj,(i+1)*n_+j],1));e=len(X)-1
        H=n_//2;q=np.arange(H-1)
        for base,vr in((0,1),(e*n_,-1)): f_=np.stack([base+q,base+n_-1-q,base+n_-2-q,base+q+1],1);Fs.append(b0+(f_ if vr>0 else f_[:,::-1]))
        b0+=n_*len(X)
    o=mesh_np(n,np.concatenate(Vs),np.concatenate(Fs),m,liscio=True);o.location=c;o.rotation_euler.z=rz;return figlio(o,P) if P else o
def straccio(n,c,w,h,m,seme=0,alto=.10,rz=0,N=90):
    """telo gettato per terra: pieghe a cresta, bordi che toccano terra"""
    u,v=np.meshgrid(np.linspace(-1,1,N),np.linspace(-1,1,N),indexing="ij");g=np.random.default_rng(seme);z=0
    x,y=u*w/2,v*h/2;P=np.stack([x,y,0*x],2).reshape(-1,3);q=onde(P*1.,7,seme,2);X=x+.5*alto*q[:,0].reshape(N,N)*1.6;Y=y+.5*alto*q[:,1].reshape(N,N)*1.6
    for i in range(6): a=g.uniform(0,PI);f=g.uniform(9,20);p_=g.uniform(0,6);s_=np.sin((x*math.cos(a)+y*math.sin(a))*f+p_+1.5*q[:,2].reshape(N,N));z=z+(1-np.abs(s_))**2.2*g.uniform(.5,1.)
    z=z/z.max();e=np.clip(1.15-np.maximum(np.abs(u),np.abs(v))**3,0.12,1);Z=.004+alto*z*e*(.45+.55*np.exp(-(u**2+v**2)*1.2));V=np.stack([X,Y,Z],2).reshape(-1,3);i,j=np.meshgrid(np.arange(N-1),np.arange(N-1),indexing="ij");i,j=i.ravel(),j.ravel();o=mesh_np(n,V,np.stack([i*N+j,(i+1)*N+j,(i+1)*N+j+1,i*N+j+1],1),m,liscio=True);k=o.modifiers.new("s","SOLIDIFY");k.thickness=.007;k.offset=1;o.location=c;o.rotation_euler.z=rz;return o
def drappo(n,c,w,su,giu,m,seme=0,rz=0,r=.02,N=70):
    """telo a cavallo di un bordo: su = parte dietro che pende, giu = parte davanti (verso -Y)"""
    L=su+giu+PI*r;s=np.linspace(0,L,64);y=np.where(s<su,r,np.where(s>su+PI*r,-r,r*np.cos((s-su)/r)));z=np.where(s<su,s-su,np.where(s>su+PI*r,-(s-su-PI*r),r*np.sin(((s-su)/r).clip(0,PI))));u=np.linspace(-1,1,N);V=[]
    for a in u: k=np.where(s>su+PI*r,(s-su-PI*r)/giu,0)+np.where(s<su,(su-s)/su,0);on=np.sin(a*7+seme)*.5+.5*np.sin(a*12+seme*2);V.append(np.column_stack([a*w/2*(1-.10*k)+.012*np.sin(k*5+seme),y+np.sign(y+1e-9)*(.022*k*(on+1)),z+.012*np.sin(a*3+seme)*(k>0)]))
    n_=len(s);i,j=np.meshgrid(np.arange(N-1),np.arange(n_-1),indexing="ij");i,j=i.ravel(),j.ravel();o=mesh_np(n,np.concatenate(V),np.stack([i*n_+j,(i+1)*n_+j,(i+1)*n_+j+1,i*n_+j+1],1),m,liscio=True);k=o.modifiers.new("s","SOLIDIFY");k.thickness=.006;k.offset=0;o.location=c;o.rotation_euler.z=rz;return o
def verde_fuori(S,dir_,forza,basso,alto,g=1.,dist=0):
    """giardino fuori dalla finestra; dir_ = angolo del centro (rad)"""
    ci=Cielo(S,basso,alto,forza);R=lambda x,y:(x*math.cos(dir_)-y*math.sin(dir_),x*math.sin(dir_)+y*math.cos(dir_));O=[];box("prato_f",(*R(24+dist,0),-.12),(44,60,.08),pbr("prato_fm","Prato",2.,(1,1,.9),r=.9,mult=.9*g),rz=dir_);o=link(siepe("siepe_f",24,1.7,.8,foglia_m("si_f",(.035*g,.075*g,.020*g),(.11*g,.19*g,.05*g)),700,.10,3));o.location=(*R(6.5+dist,0),-.1);o.rotation_euler.z=dir_;O.append(o);mc=mat("cort_f",(.12,.085,.06),.9)
    for i,(x,y,h_) in enumerate(((9.5,-4.2,6.0),(11,.6,7.0),(9,5.0,5.4))):
        a,b=albero(f"alb{i}",h_,mc,foglia_m(f"alb_f{i}",(.045*g,.085*g,.020*g),(.14*g,.22*g,.05*g)),i+2,"tiglio",12000,.18)
        for q in(a,b): link(q);q.location=(*R(x+dist,y),-.1);O.append(q)
    for q in O: q.visible_shadow=False
    return ci
__all__=[k for k in globals() if not k.startswith("__")]
