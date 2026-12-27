"""falegnami · laboratorio con luce radente: banco pieno di tavole grezze e trucioli (prima) -> libreria ad archi e tavolo di noce su misura nella stessa stanza (dopo).
TEMPO=480 ./blender.sh $PWD/rip/falegnami.py prova|prima dopo prof|d1 d2 d3|prima_l dopo_l prof_l"""
import sys;sys.path.insert(0,"/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d/rip")
from inf_base import *
X0,X1,Y0,H=-1.95,2.75,-6.4,3.2;WY0,WY1,WZ0,WZ1=-3.75,-.72,.92,2.86;TX,TY,ZT=-.24,-2.25,.80   # stanza, finestrone a sinistra, centro e altezza del banco/tavolo
# ================================================================ legno massello: anelli veri attorno al midollo, giusti anche in testa alla tavola
def massello(n,chiaro,scuro,anelli_=120.,fibra=.8,var=.45,r=.45,coat=0.,ruv=.3,nodi_=(),pori=.5,smusso=0.,olio=None):
    """legge gli attributi 'tr' (coordinate dentro il tronco), 'rn' (caso per tavola), 'ts' (1 = testa). olio=(funzione distanza, chiaro2, scuro2): meta' oliata"""
    m,t,b=nodi(n);K=lambda op,*a,c=False:_mat(t,op,*a,cl_=c)
    def at(k,u="Vector"): q=t.nodes.new("ShaderNodeAttribute");q.attribute_name=k;return q.outputs[u]
    def sep(v): q=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(v,q.inputs[0]);return q.outputs[:3]
    def comb(*v):
        c=t.nodes.new("ShaderNodeCombineXYZ")
        for i,q in enumerate(v):
            if isinstance(q,(int,float)): c.inputs[i].default_value=q
            else: t.links.new(q,c.inputs[i])
        return c.outputs[0]
    x,y,z=sep(at("tr"));a,b_,c_=sep(at("rn"));te=at("ts","Fac");X=K("MULTIPLY_ADD",a,31.,x)
    N=lambda sx,sy,d=2,ro=.55: rumore(t,1,d,ro,comb(K("MULTIPLY",X,sx),K("MULTIPLY",y,sy),K("MULTIPLY",z,sy))).outputs[0]
    n1,n2=N(1.8,7.),N(7.,55.);yy=K("ADD",y,K("MULTIPLY",K("SUBTRACT",n1,.5),.055));R=K("ADD",K("SQRT",K("ADD",K("MULTIPLY",yy,yy),K("MULTIPLY",z,z))),K("MULTIPLY",K("SUBTRACT",n2,.5),.0050));nk=None
    for kx,ky,s_ in nodi_:       # nodi del legno: gli anelli ci girano attorno
        dx,dy=K("SUBTRACT",x,kx),K("SUBTRACT",y,ky);d=K("ADD",K("MULTIPLY",K("MULTIPLY",dx,dx),.30),K("MULTIPLY",dy,dy));e=K("EXPONENT",K("MULTIPLY",d,-1/(s_*s_)));R=K("ADD",R,K("MULTIPLY",e,s_*1.9));q=K("EXPONENT",K("MULTIPLY",d,-1/(s_*s_*.045)));nk=q if nk is None else K("MAXIMUM",nk,q)
    fr=K("FRACT",K("MULTIPLY",R,anelli_));an=K("MULTIPLY",K("POWER",fr,1.6),K("SUBTRACT",1.,K("MULTIPLY",K("SUBTRACT",fr,.86,c=True),7.2,c=True)),c=True);am=rumore(t,1,1,.5,comb(K("MULTIPLY",R,anelli_*.23),K("MULTIPLY",b_,40.),0.)).outputs[0]
    fib=N(6.,330.);po=N(26.,1300.,1);P_=K("MULTIPLY",K("SUBTRACT",po,.60),8.,c=True);f=K("ADD",K("MULTIPLY",an,K("MULTIPLY_ADD",am,1.25,-.12)),K("MULTIPLY",K("SUBTRACT",fib,.42),fibra),c=True)
    def tinta(c1,c2):
        c=_mix(t,"MIX",f,c1,c2);w=lambda k:tuple(1+(q-1)*var*2 for q in k);c=_mix(t,"MULTIPLY",1.,c,rampa(t,c_,[(0.,w((.72,.69,.64))),(.3,w((.90,.89,.87))),(.6,w((1.,1.,1.))),(.85,w((1.12,1.08,1.02))),(1.,w((1.02,.93,.82)))]).outputs[0]);c=_mix(t,"MULTIPLY",K("MULTIPLY",P_,pori),c,(.40,.33,.27));c=_mix(t,"MULTIPLY",K("MULTIPLY",te,.62),c,(.52,.44,.37))
        return c if nk is None else _mix(t,"MULTIPLY",nk,c,(.20,.13,.09))
    c=tinta(chiaro,scuro);ru=K("ADD",K("MULTIPLY_ADD",K("SUBTRACT",fib,.5),ruv,r),K("MULTIPLY",te,.12),c=True);h=K("ADD",K("MULTIPLY",P_,-1.),K("MULTIPLY",K("ADD",an,fib),-.35))
    if olio:
        P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];d=K("ADD",olio[0](K,sep(P)),K("ADD",K("MULTIPLY",K("SUBTRACT",rumore(t,34,3,.6,P).outputs[0],.5),.035),K("MULTIPLY",K("SUBTRACT",fib,.5),.022)));k=K("MULTIPLY",d,170.,c=True);bo=K("SUBTRACT",1.,K("MULTIPLY",K("ABSOLUTE",K("SUBTRACT",d,.005)),130.),c=True);c=_mix(t,"MIX",k,c,tinta(*olio[1:3]));ru=K("MULTIPLY_ADD",k,-.28,ru,c=True);t.links.new(K("MULTIPLY",k,.95),b.inputs["Coat Weight"]);b.inputs["Coat Roughness"].default_value=.045
        b2=t.nodes.new("ShaderNodeBump");b2.inputs["Strength"].default_value=.35;b2.inputs["Distance"].default_value=.0010;t.links.new(K("ADD",rumore(t,38,2,.5,P).outputs[0],bo),b2.inputs["Height"]);t.links.new(b2.outputs[0],b.inputs["Coat Normal"])
    else: b.inputs["Coat Weight"].default_value=coat;b.inputs["Coat Roughness"].default_value=.16
    t.links.new(c,b.inputs["Base Color"]);t.links.new(ru,b.inputs["Roughness"]);bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.55;bu.inputs["Distance"].default_value=.0004;t.links.new(h,bu.inputs["Height"])
    if smusso: be=t.nodes.new("ShaderNodeBevel");be.samples=4;be.inputs[0].default_value=smusso;t.links.new(be.outputs[0],bu.inputs["Normal"])
    t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
class Leg:
    """costruttore di pezzi di legno: ogni pezzo ha il suo tronco e il verso della fibra g (0,1,2)"""
    def __init__(s,n,seme=1): s.n=n;s.r=random.Random(seme);s.v=[];s.f=[];s.m=[];s.sm=[];s.tr=[];s.rn=[];s.ts=[];s.mat=[]
    def pezzo(s,vs,fs,m,g=0,M=None,liscio=False,mid=None,tono=None):
        r=s.r
        if m not in s.mat: s.mat.append(m)
        k=s.mat.index(m);o=[q for q in(0,1,2) if q!=g];A=np.array(vs,float);e=np.ptp(A,axis=0);l,w=(o if e[o[0]]>=e[o[1]] else o[::-1]);mid=mid or(r.uniform(-.05,.05),r.uniform(.02,.11),r.uniform(-.05,.05),r.uniform(-.03,.03))
        T=np.stack([A[:,g],A[:,l]-A[:,l].mean()+mid[0]+A[:,g]*mid[3],A[:,w]+mid[1]+A[:,g]*mid[2]],1);q=(r.random(),r.random(),r.random() if tono is None else tono);W=A if M is None else np.array([tuple(M@Vector(p_)) for p_ in A])
        if liscio: b=len(s.v);s.v+=W.tolist();s.tr+=T.tolist();s.rn+=[q]*len(A);s.ts+=[0.]*len(A);s.f+=[tuple(b+i for i in f) for f in fs]
        else:
            for f in fs:
                b=len(s.v);n=np.cross(A[f[1]]-A[f[0]],A[f[2]]-A[f[0]]);n=abs(n[g])/(np.linalg.norm(n)+1e-12);s.v+=W[list(f)].tolist();s.tr+=T[list(f)].tolist();s.rn+=[q]*len(f);s.ts+=[1. if n>.75 else 0.]*len(f);s.f.append(tuple(range(b,b+len(f))))
        s.m+=[k]*len(fs);s.sm+=[liscio]*len(fs)
    def box(s,c,d,m,g=None,R=(0,0,0),ch=.0018,P=None,**k):
        """tavola con gli spigoli smussati: c centro, d misure, g asse della fibra"""
        g=int(np.argmax(d)) if g is None else g;ch=min(ch,min(d)*.3);V=[];I={}
        for sx in(-1,1):
            for sy in(-1,1):
                for sz in(-1,1):
                    for a in(0,1,2): I[sx,sy,sz,a]=len(V);V.append(tuple(q*(e/2-(0 if i==a else ch)) for i,(q,e) in enumerate(zip((sx,sy,sz),d))))
        F=[]
        for a in(0,1,2):
            u,w=[q for q in(0,1,2) if q!=a]
            for e in(-1,1):
                def K(p_,q): z=[0,0,0];z[a]=e;z[u]=p_;z[w]=q;return I[(*z,a)]
                F.append((K(-1,-1),K(1,-1),K(1,1),K(-1,1)))
            for p_ in(-1,1):
                for q in(-1,1):          # smusso lungo l'asse a
                    A=[0,0,0];A[a]=-1;A[u]=p_;A[w]=q;B=list(A);B[a]=1;F.append((I[(*A,u)],I[(*B,u)],I[(*B,w)],I[(*A,w)]))
        F+=[tuple(I[x,y,z,a] for a in(0,1,2)) for x in(-1,1) for y in(-1,1) for z in(-1,1)];V_=np.array(V);G=[]
        for f in F:
            n=np.cross(V_[f[1]]-V_[f[0]],V_[f[2]]-V_[f[0]]);G.append(f if np.dot(n,V_[list(f)].mean(0))>0 else f[::-1])
        M=Matrix.Translation(c)@Euler(R).to_matrix().to_4x4();s.pezzo(V,G,m,g,M if P is None else P@M,**k)
    def sagoma(s,poli,y0,y1,m,g,M=None,**k):
        """contorno (x,z) antiorario estruso lungo Y"""
        n=len(poli);V=[(x,y,z) for y in(y0,y1) for x,z in poli];s.pezzo(V,[tuple(range(n)),tuple(range(2*n-1,n-1,-1))]+[(i+n,(i+1)%n+n,(i+1)%n,i) for i in range(n)],m,g,M,**k)
    def grezza(s,c,L,w,t,m,co,R=(0,0,0)):
        """tavola segata dal tronco, bordi con la corteccia, fibra lungo X"""
        N=22;r=s.r;f=[r.uniform(0,6) for _ in range(6)];V=[]
        for i in range(N+1):
            x=(i/N-.5)*L;a=w/2*(1+.07*math.sin(x*3+f[0])+.04*math.sin(x*9+f[1]));b=w/2*(1+.07*math.sin(x*2.6+f[2])+.04*math.sin(x*8+f[3]));k=t*.55;V+=[(x,-a,t/2),(x,b,t/2),(x,b+k,-t/2),(x,-a-k,-t/2)]
        M=Matrix.Translation(c)@Euler(R).to_matrix().to_4x4();e=N*4;mid=(r.uniform(-.03,.03),r.uniform(.015,.06),r.uniform(-.02,.02),0);to=r.random()
        s.pezzo(V,[(i*4,i*4+4,i*4+5,i*4+1) for i in range(N)]+[(i*4+3,i*4+2,i*4+6,i*4+7) for i in range(N)]+[(0,1,2,3),(e+3,e+2,e+1,e)],m,0,M,mid=mid,tono=to);s.pezzo(V,[(i*4+1,i*4+5,i*4+6,i*4+2) for i in range(N)]+[(i*4,i*4+3,i*4+7,i*4+4) for i in range(N)],co,0,M)
    def fine(s):
        me=bpy.data.meshes.new(s.n);me.from_pydata(s.v,[],s.f);[me.materials.append(m) for m in s.mat];me.polygons.foreach_set("material_index",s.m);me.polygons.foreach_set("use_smooth",s.sm)
        for k,ty,D in(("tr","FLOAT_VECTOR",s.tr),("rn","FLOAT_VECTOR",s.rn),("ts","FLOAT",s.ts)): me.attributes.new(k,ty,"POINT").data.foreach_set("vector" if ty!="FLOAT" else "value",np.array(D,np.float32).ravel())
        me.update();return link(bpy.data.objects.new(s.n,me))
def corteccia():
    m,t,b=nodi("corteccia");P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];f=rumore(t,55,4,.7,P).outputs[0];t.links.new(rampa(t,f,[(.3,(.045,.028,.018)),(.7,(.17,.115,.075))]).outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.95;bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=1;bu.inputs["Distance"].default_value=.008;t.links.new(f,bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def truciolo_m(n="truciolo",c1=(.80,.60,.38),c2=(.56,.36,.19),tr=.42):
    """velo di legno: la luce ci passa attraverso; la fibra segue l'UV"""
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(1.6,34,1);t.links.new(t.nodes.new("ShaderNodeTexCoord").outputs["UV"],mp.inputs[0]);f=rumore(t,1,3,.6,mp.outputs[0]).outputs[0];c=rampa(t,f,[(.32,c2),(.66,c1)]).outputs[0]
    d=t.nodes.new("ShaderNodeBsdfPrincipled");d.inputs["Roughness"].default_value=.42;l=t.nodes.new("ShaderNodeBsdfTranslucent");x=t.nodes.new("ShaderNodeMixShader");x.inputs[0].default_value=tr;t.links.new(c,d.inputs["Base Color"]);t.links.new(_mix(t,"MULTIPLY",1.,c,(1.,.82,.58)),l.inputs[0]);bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.5;bu.inputs["Distance"].default_value=.0006;t.links.new(f,bu.inputs["Height"]);t.links.new(bu.outputs[0],d.inputs["Normal"]);t.links.new(d.outputs[0],x.inputs[1]);t.links.new(l.outputs[0],x.inputs[2]);t.links.new(x.outputs[0],o.inputs[0]);return m
def nastro(n,path,w,m,nw=7,onda=.0,seme=0):
    """striscia di truciolo larga w lungo Y che segue path=[(x,y,z)] con un po' di svergolatura"""
    r=random.Random(seme);N=len(path);V=[];UV=[];p1,p2=r.uniform(0,6),r.uniform(0,6);L=0
    for i,(x,y,z) in enumerate(path):
        if i: L+=math.dist(path[i],path[i-1])
        a=path[min(i+1,N-1)];b=path[max(i-1,0)];T=Vector((a[0]-b[0],0,a[2]-b[2]));T=T.normalized() if T.length else Vector((1,0,0));nn=Vector((-T.z,0,T.x));wi=w*(1-.06*math.sin(i*.33+p1)-.05*math.sin(i*.9+p2))
        for j in range(nw): v=j/(nw-1)-.5;q=Vector((x,y+v*wi,z))+nn*(onda*math.sin(i*.21+v*5+p1)+w*.05*(4*v*v-1));V.append(tuple(q));UV.append((L*22,j/(nw-1)))
    F=[(i*nw+j,(i+1)*nw+j,(i+1)*nw+j+1,i*nw+j+1) for i in range(N-1) for j in range(nw-1)];return mesh(n,V,F,m,uv=[UV[k] for f in F for k in f],liscio=True)
def ricci(m,k=7):
    """alcuni trucioli diversi, da spargere come copie"""
    O=[]
    for j in range(k):
        r=random.Random(40+j);g=r.uniform(1.2,3.4);r0,r1=r.uniform(.006,.010),r.uniform(.013,.024);d=r.uniform(.0,.020);N=int(26*g);o=nastro(f"ric{j}",[((r0+(r1-r0)*u)*math.cos(u*g*2*PI),d*u*g,(r0+(r1-r0)*u)*math.sin(u*g*2*PI)) for u in np.linspace(0,1,N)],r.uniform(.016,.036),m,5,.0008,j);o.location=(0,0,-30);o.hide_render=True;O.append(o)
    return O
def spargi(O,pt,seme=0,k=(.7,1.25)):
    r=random.Random(seme)
    for x,y,z in pt:
        o=r.choice(O);s_=r.uniform(*k);q=inst(o,(x,y,z+.016*s_),0,s_,rot=(r.uniform(-.5,.5)+(PI/2 if r.random()<.25 else 0),r.uniform(0,6.28),r.uniform(0,6.28)));q.hide_render=False
# ================================================================ attrezzi
def scalpello(P,L=.27,w=.018,m=None):
    """manico tornito, ghiera d'ottone, lama; punta verso +X, asse X"""
    B=Costr("scalp");M=m;B.giro([(0,-.135),(.010,-.135),(.0150,-.130),(.0165,-.118),(.0150,-.085),(.0125,-.055),(.0145,-.030),(.0150,-.014),(.0110,-.006),(.0085,0)],M["manico"],28,asse="x");B.giro([(.0112,-.008),(.0116,-.006),(.0095,.012),(.0060,.014)],M["ott"],28,asse="x");B.giro([(.0150,-.1360),(.0158,-.1330),(.0160,-.1250),(.0157,-.1240)],M["ott"],28,asse="x");B.cil((.010,0,0),(.045,0,0),.0052,M["acc"],16,.0045)
    x0,x1=.04,.04+L*.48;t=.0045;V=[(x0,-w*.32,-t/2),(x0,w*.32,-t/2),(x0,w*.32,t/2),(x0,-w*.32,t/2),(x0+.02,-w/2,-t/2),(x0+.02,w/2,-t/2),(x0+.02,w*.34,t/2),(x0+.02,-w*.34,t/2),(x1-.012,-w/2,-t/2),(x1-.012,w/2,-t/2),(x1-.012,w*.34,t/2),(x1-.012,-w*.34,t/2),(x1,-w/2,-t/2),(x1,w/2,-t/2),(x1,w/2,-t/2+.0003),(x1,-w/2,-t/2+.0003)]
    B.facce(V,[(3,2,1,0)]+[(a+i,a+(i+1)%4,a+4+(i+1)%4,a+4+i) for a in(0,4,8) for i in range(4)]+[(12,13,14,15)],M["lama"]);return figlio(B.fine(),P)
def mazzuolo(P,M,leg):
    L=Leg("mazz",5);L.sagoma([(-.062,-.038),(.062,-.038),(.074,.040),(-.074,.040)],-.034,.034,leg,0);o=L.fine();k=o.modifiers.new("b","BEVEL");k.width=.004;k.segments=3;q=tor("mz",[(0,-.30),(.013,-.30),(.0165,-.292),(.0175,-.26),(.0150,-.20),(.0140,-.12),(.0135,.050),(0,.050)],M["manico"],32);q.scale.x=.8
    for e in(o,q): figlio(e,P)
def pialla(P,M):
    """pialla di ferro: suola, fianchi curvi, ferro, cappello cromato, pomolo e impugnatura; avanti = +X, bocca in x=0"""
    B=Costr("pialla");gi,ne,cr,ott=M["ghisa"],M["lacca"],M["cromo"],M["ott"];w=.0315
    B.box((-.0655,0,.002),(.125,2*w,.004),gi);B.box((.0605,0,.002),(.115,2*w,.004),gi);C=cur([(-.128,.0135),(-.110,.0145),(-.086,.021),(-.055,.038),(-.018,.0525),(.012,.0525),(.045,.036),(.075,.019),(.098,.0140),(.118,.0135)],46);pr=[(-.128,0),(.118,0)]+[(a,b) for a,b in C[::-1]]
    for e in(-1,1):
        n=len(pr);y0,y1=e*(w-.0036),e*w;V=[(x,y,z) for y in(y0,y1) for x,z in pr];F=[tuple(range(n)),tuple(range(2*n-1,n-1,-1))];B.facce(V,F if e>0 else [f[::-1] for f in F],gi);B.facce(V,[(i,(i+1)%n,n+(i+1)%n,n+i) for i in range(n)],gi)
    B.box((-.0655,0,.0048),(.122,2*w-.008,.002),ne);B.box((.062,0,.0048),(.108,2*w-.008,.002),ne);B.box((-.036,0,.019),(.046,.044,.030),ne,ry=-.35)
    a=PI/4;D=Vector((-math.cos(a),0,math.sin(a)));NN=Vector((math.sin(a),0,math.cos(a)));q=lambda s_,h:tuple(Vector((.0,0,.0005))+D*s_+NN*h)
    B.box(q(.075,.001),(.150,.0505,.0024),M["lama"],ry=a);B.box(q(.082,.0035),(.128,.0500,.0018),M["lama"],ry=a)
    k=figlio(B.fine(),P);b=k.modifiers.new("b","BEVEL");b.width=.0009;b.segments=2;b.limit_method="ANGLE"
    c=sol("cappello",.047,.088,.0065,.010,.0026,cr,c=q(.066,.0088),P=P,seg=14,bs=5);c.rotation_mode="QUATERNION";c.rotation_quaternion=NN.to_track_quat("X","Z");c=sol("leva",.021,.034,.0050,.008,.0022,cr,c=q(.112,.0150),P=P,seg=12,bs=5);c.rotation_mode="QUATERNION";c.rotation_quaternion=NN.to_track_quat("X","Z")
    v=tor("vite",[(0,0),(.0075,0),(.0080,.0008),(.0080,.0024),(.0070,.0034),(0,.0036)],ott,36);v.rotation_mode="QUATERNION";v.rotation_quaternion=NN.to_track_quat("Z","X");v.location=q(.062,.0118);figlio(v,P);r=tor("rotella",[(0,-.005),(.0105,-.005),(.0120,-.0035),(.0120,.0035),(.0105,.005),(0,.005)],ott,48,(-.066,0,.034));r.rotation_euler.y=PI/2;figlio(r,P)
    figlio(tor("pomolo",[(0,.006),(.0125,.006),(.0135,.0085),(.0105,.015),(.0088,.024),(.0105,.032),(.0165,.041),(.0190,.050),(.0165,.0585),(.0095,.0625),(.0050,.0630),(0,.0626)],M["palis"],56,(.082,0,0)),P);figlio(tor("pv",[(0,.0622),(.0045,.0622),(.0048,.0640),(.0030,.0650),(0,.0650)],ott,24,(.082,0,0)),P)
    T=[Vector(q) for q in((-.078,.006),(-.074,.014),(-.080,.030),(-.084,.046),(-.080,.060),(-.074,.074),(-.070,.088),(-.074,.099),(-.086,.104),(-.099,.099),(-.110,.086),(-.112,.074),(-.106,.060),(-.104,.045),(-.108,.028),(-.119,.014),(-.121,.006))];C=[(a_[0],a_[1]) for a_ in cur([(*t_,0) for t_ in T],80)];c=bpy.data.curves.new("imp","CURVE");c.dimensions="2D";c.fill_mode="BOTH";c.extrude=.0022;c.bevel_depth=.0092;c.bevel_resolution=6;s_=c.splines.new("POLY");s_.points.add(len(C)-1);s_.use_cyclic_u=True;cx=sum(p_[0] for p_ in C)/len(C);cz=sum(p_[1] for p_ in C)/len(C)
    for p_,(x,z) in zip(s_.points,C): d=Vector((x-cx,z-cz));l=d.length;d=d*max(0,(l-.0085)/l);p_.co=(cx+d.x,cz+d.y,0,1)
    c.materials.append(M["palis"]);o=link(bpy.data.objects.new("imp",c));o.rotation_euler.x=PI/2;figlio(o,P);return P
# ================================================================ scena
class Fal(Scena):
    def costruisci(s):
        S,m,d=s.S,s.m,s.dopo;M=s.M=dict(manico=legno("bosso","Wood066",.5,(1.6,1.35,.95),r=.32,coat=.3,sat=.8),palis=legno("palis","Wood066",.35,(.75,.42,.34),r=.22,coat=.6),ott=metallo("ott_f",(.72,.50,.22),.22,0),acc=mat("acc_f",(.55,.55,.56),.28,1),lama=mat("lama_f",(.66,.66,.67),.16,1),cromo=mat("cro_f",(.80,.80,.81),.09,1),ghisa=metallo("ghisa_f",(.42,.42,.43),.30),lacca=mat("lacca_f",(.012,.012,.013),.28,0,.5),ferro=mat("ferro_n",(.05,.05,.053),.45,.6))
        ro=s.ro=massello("rovere_m",(.50,.345,.205),(.285,.170,.092),105,.55,.30,.44,.08);no=s.no=massello("noce_m",(.118,.056,.029),(.032,.0135,.007),95,.6,.35,.36,.12);ab=s.ab=massello("grezzo_m",(.66,.475,.29),(.45,.275,.145),85,.7,.55,.72,pori=.35);fa=s.fa=massello("faggio_m",(.50,.32,.185),(.33,.19,.10),120,.6,.35,.55);s.co=corteccia();tr=s.tru=truciolo_m()
        nuovo=d
        if nuovo: s.ci=Cielo(S,(1.0,.80,.58),(.25,.45,.85),1.0)
        else: s.ci=Cielo(S,(.62,.66,.70),(.42,.48,.56),.75)
        det=s.det;mu=intonaco("muro",(.80,.755,.68) if d else (.60,.565,.50),2.4,.88,.14,.05 if d else .18);sof=intonaco("soff",(.84,.82,.78) if d else (.62,.59,.54),4,.92,.05)
        if not d: macchia(mu,lambda t,P:rampa(t,rumore(t,2.2,6,.72,P).outputs[0],[(.50,0.),(.68,.65)]).outputs[0],(.62,.56,.47))
        B=Costr("stanza");B.parete((X0,Y0,0),(0,1,0),(-1,0,0),-Y0,H,[(WY0-Y0,WY1-Y0,WZ0,WZ1)],mu,.34);B.quad((X0,0,0),(X1,0,0),(X1,0,H),(X0,0,H),mu);B.quad((X1,Y0,0),(X1,0,0),(X1,0,H),(X1,Y0,H),mu);B.quad((X0,Y0,0),(X1,Y0,0),(X1,Y0,H),(X0,Y0,H),mu);B.quad((X0-.4,Y0-1,H),(X1,Y0-1,H),(X1,.3,H),(X0-.4,.3,H),sof);B.fine()
        # travi del soffitto e pavimento a tavoloni: uguali prima e dopo
        tv=massello("trave_m",(.20,.115,.062),(.085,.045,.024),60,.8,.5,.6,pori=.4) if d else massello("trave_m",(.155,.105,.068),(.075,.048,.032),60,.8,.5,.8);L=Leg("travi",3)
        for i in range(8): L.box(((X0+X1)/2,-.42-i*.86,H-.085),(X1-X0+.1,.15,.19),tv,0,ch=.008)
        L.fine();pv=massello("pav_m",(.40,.262,.150),(.225,.130,.068),75,.6,.5,.34,.18) if d else massello("pav_m",(.31,.225,.150),(.165,.112,.072),75,.7,.55,.70);L=Leg("pavim",7);r=random.Random(5);x=X0;i=0
        while x<X1:
            w=r.uniform(.17,.22);y=Y0-r.uniform(0,2)
            while y<0: l=r.uniform(1.6,2.6);a,b=max(y,Y0),min(y+l,0);(b-a>.02) and L.box((x+w/2,(a+b)/2,-.012),(w-.0022,b-a-.002,.024),pv,1,ch=.0016);y+=l
            x+=w
        L.fine();box("sotto",((X0+X1)/2,Y0/2,-.06),(X1-X0,-Y0,.06),m["nero"])
        # finestrone di ferro
        B=Costr("finestrone");fe=M["ferro"];x=X0-.12
        for k in range(6): y=WY0+(WY1-WY0)*k/5;q=.045 if k in(0,5) else .026;B.box((x,min(max(y,WY0+.02),WY1-.02),(WZ0+WZ1)/2),(.045,q,WZ1-WZ0),fe)
        for k in range(5): z=WZ0+(WZ1-WZ0)*k/4;q=.045 if k in(0,4) else .026;B.box((x,(WY0+WY1)/2,min(max(z,WZ0+.02),WZ1-.02)),(.045,WY1-WY0,q),fe)
        for z in(WZ0+(WZ1-WZ0)*.25,): B.box((x+.034,WY0+(WY1-WY0)*.5,z+.05),(.02,.02,.12),fe)
        B.fine();L=Leg("davanzale",9);L.box((X0-.02,(WY0+WY1)/2,WZ0-.018),(.44,WY1-WY0+.10,.036),ro if d else fa,1,ch=.004);L.fine();vt=vetro("vetro_f",(.98,1,.99),0) if d else s.vetro_sporco();v=mesh("vetri",[(x-.004,WY0,WZ0),(x-.004,WY1,WZ0),(x-.004,WY1,WZ1),(x-.004,WY0,WZ1)],[(0,1,2,3)],vt);v.visible_shadow=False;s.via.append(v)
        s.fuori();s.sole=sole("sole",(.80,.31,-.43),(19. if not det else 13.) if d else 8.5,(1,.80,.56) if d else (1,.90,.76),.7)
        s.L("fin","AREA",(X0-.05,(WY0+WY1)/2,1.9),70 if d else 62,(.84,.91,1) if d else (.78,.88,1),2.9,1.9,guarda=(2,-2,.9),lucida=False);s.L("soffo","AREA",(.4,-3.4,3.0),20 if d else 17,(1,.89,.76) if d else (.88,.92,1),3.6,4,guarda=(.2,-2.2,0),lucida=False);s.L("ret","AREA",(1.2,-6.0,1.7),16 if d else 11,(1,.92,.82) if d else (.92,.95,1),3,2,guarda=(-.4,-1,1.0),lucida=False)
        if det: s.banco();getattr(s,det)()
        elif d: s.finito()
        else: s.lavori()
    def vetro_sporco(s):
        m=bpy.data.materials.new("vsp");m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];f=rampa(t,rumore(t,3.2,5,.65,P).outputs[0],[(.35,.12),(.72,.50)]).outputs[0];tr=t.nodes.new("ShaderNodeBsdfTransparent");tr.inputs[0].default_value=(.90,.92,.88,1);l=t.nodes.new("ShaderNodeBsdfTranslucent");l.inputs[0].default_value=(.75,.74,.66,1);x=t.nodes.new("ShaderNodeMixShader");t.links.new(f,x.inputs[0]);t.links.new(tr.outputs[0],x.inputs[1]);t.links.new(l.outputs[0],x.inputs[2]);t.links.new(x.outputs[0],o.inputs[0]);return m
    def fuori(s):
        """giardino sfocato oltre il vetro"""
        d=s.dopo;m=bpy.data.materials.new("fuori");m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];x=xyz(t,P);n=rumore(t,.55,4,.62,P).outputs[0];q=rumore(t,3.2,3,.6,P).outputs[0];h=_mat(t,"MULTIPLY_ADD",_mat(t,"SUBTRACT",n,.5),7.5,x[2])
        ve=rampa(t,q,[(.34,(.035,.060,.018) if d else (.05,.062,.045)),(.52,(.16,.21,.055) if d else (.12,.14,.10)),(.68,(.62,.60,.24) if d else (.24,.27,.21))]).outputs[0];t.links.new(_mix(t,"MIX",rampa(t,_mat(t,"MULTIPLY_ADD",h,.25,-.15),[(.30,0.),(.46,1.)]).outputs[0],ve,(1.5,1.28,.98) if d else (.95,1.0,1.05)),e.inputs[0]);e.inputs[1].default_value=1.7 if d else 1.0;t.links.new(e.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE"
        p=mesh("fuori",[(-9,-16,-4),(-9,10,-4),(-9,10,12),(-9,-16,12)],[(0,1,2,3)],m);p.visible_shadow=p.visible_diffuse=False
    # ---------------------------------------------------------------- prima
    def banco(s):
        """banco da falegname: piano spesso, gambe, ripiano, morsa di legno"""
        L=Leg("banco",11);fa,M=s.fa,s.M;x,y=TX,TY;l,w=1.86,.80
        for k in range(5): L.box((x,y-w/2+w/5*(k+.5),ZT-.045),(l,w/5-.001,.09),fa,0,ch=.0025)
        for a in(-1,1):
            for b in(-1,1): L.box((x+a*(l/2-.16),y+b*(w/2-.09),(ZT-.09)/2),(.10,.10,ZT-.09),fa,2,ch=.004)
            L.box((x+a*(l/2-.16),y,.16),(.07,w-.28,.10),fa,1,ch=.004)
        for b in(-1,1): L.box((x,y+b*(w/2-.09),.60),(l-.42,.045,.12),fa,0,ch=.004)
        for k in range(4): L.box((x,y-.24+k*.16,.225),(l-.30,.15,.025),fa,0,ch=.003)
        L.box((x+l/2+.055,y-.18,ZT-.075),(.07,.42,.15),fa,1,ch=.005);L.fine();B=Costr("vite_b");B.cil((x+l/2-.05,y-.18,ZT-.095),(x+l/2+.17,y-.18,ZT-.095),.017,M["ferro"],20);B.cil((x+l/2+.155,y-.34,ZT-.095),(x+l/2+.155,y-.02,ZT-.095),.011,M["manico"],16);B.fine()
        if s.det:
            s.ric=ricci(s.tru);r=random.Random(3);spargi(s.ric,[(TX+r.uniform(-.85,.85),TY+r.uniform(.14,.38),ZT) for _ in range(60)],2)
            if s.det!="d2": s.muro_attrezzi()
    def muro_attrezzi(s):
        """pannello con seghe, scalpelli, squadre, martelli e morsetti appesi, uno per uno"""
        M=s.M;y=-.03;L=Leg("pannello",15);[L.box((-.62+0*k,y,1.17+k*.182),(2.36,.024,.180),s.fa,0,ch=.002) for k in range(6)];L.box((-.62,-.09,1.045),(2.40,.16,.030),s.fa,0,ch=.003);B=Costr("attrezzi");y=-.05;ac,ma,fe,ot,pa=M["acc"],M["manico"],M["ferro"],M["ott"],M["palis"]
        def piatto(pr,m,sp=.002,yy=y):
            n=len(pr);V=[(a,q,b) for q in(yy-sp,yy) for a,b in pr];B.facce(V,[tuple(range(n)),tuple(range(2*n-1,n-1,-1))]+[(i,(i+1)%n,n+(i+1)%n,n+i) for i in range(n)],m)
        for i,(x,l,h) in enumerate(((-1.70,.56,.135),(-1.44,.50,.12),(-1.20,.44,.11))):       # seghe a mano, lama in giu'
            z=2.02;piatto([(x-h/2,z),(x+h/2,z),(x+h/2,z-l*.2),(x-h/2+h*.42,z-l),(x-h/2,z-l)],ac,.0018,y-.012);piatto([(x-h*.46,z-.02),(x+h*.46,z-.02),(x+h*.52,z+.05),(x+h*.30,z+.125),(x-h*.05,z+.135),(x-h*.42,z+.10),(x-h*.50,z+.04)],pa,.022,y-.002);piatto([(x-h*.20,z+.028),(x+h*.22,z+.028),(x+h*.18,z+.085),(x-h*.14,z+.090)],s.co,.0235,y-.0015)
        for i in range(9):       # scalpelli
            x=-.98+i*.068;w=.008+.0028*i;z=1.93;B.giro([(0,0),(.010,0),(.0155,.006),(.0165,.018),(.0135,.055),(.0125,.078),(.0145,.105),(.0100,.120),(0,.120)],(ma,pa)[i%3==2],18,(x,y-.022,z));B.cil((x,y-.022,z-.012),(x,y-.022,z+.002),.010,ot,16);B.box((x,y-.022,z-.085),(w,.004,.15),ac)
        B.box((-.71,y-.022,1.93),(.66,.040,.012),fe)
        for i,x in enumerate((-.26,-.10,.06)):       # martelli
            z=1.98;B.cil((x,y-.03,z-.30),(x,y-.03,z),.0125,ma,14,.0105);B.cil((x-.055,y-.03,z),(x+.03,y-.03,z),.016-.002*i,fe,18);piatto([(x+.03,z-.014),(x+.03,z+.014),(x+.075,z+.003),(x+.075,z-.003)],fe,.022,y-.019)
        for x,l in((.28,.30),(.42,.22)): piatto([(x-.018,1.62),(x+.018,1.62),(x+.018,1.62+l*.55),(x-.018,1.62+l*.55)],pa,.018);piatto([(x+.018,1.62+l*.42),(x+.018+l*.75,1.62+l*.42),(x+.018+l*.75,1.62+l*.55),(x+.018,1.62+l*.55)],ac,.002,y-.008)
        for i in range(4):       # strettoi a barra
            x=-1.72+i*.135;z=1.12;B.box((x,y-.035,z+.24),(.020,.007,.46),ac);B.box((x+.035,y-.035,z+.45),(.090,.018,.030),fe);B.box((x+.035,y-.035,z+.17),(.090,.018,.030),fe);B.cil((x+.070,y-.035,z+.02),(x+.070,y-.035,z+.24),.006,ac,12);B.cil((x+.070,y-.035,z-.02),(x+.070,y-.035,z+.075),.0135,pa,16)
        for i in range(6): a=-.98+i*.10;B.cil((a,y-.024,1.42),(a,y-.024,1.62),.005+.0012*i,ac,12);B.giro([(0,0),(.012,0),(.0155,.02),(.012,.075),(.006,.095),(0,.095)],ma,16,(a,y-.024,1.62))
        cx,cz=-.12,1.42;B.tubo([(cx+.115*math.cos(a),y-.03,cz+.115*math.sin(a)) for a in np.linspace(.0,5.6,40)],.0055,pa,10);B.fine();L.fine()
        q=pialla(vuoto("pi2",(-1.35,-.10,1.060),(0,0,.1)),M);B=Costr("barattoli");r=random.Random(2);x=-1.05
        for k in range(9): h=r.uniform(.07,.15);ra=r.uniform(.028,.050);c=mat(f"bar{k}",r.choice(((.42,.13,.05),(.10,.16,.12),(.62,.52,.36),(.08,.10,.14),(.55,.33,.10))),.4,0,.3);B.cil((x+ra,-.10,1.061),(x+ra,-.10,1.061+h),ra,c,28);B.cil((x+ra,-.10,1.061+h),(x+ra,-.10,1.066+h),ra*1.03,ac,28);x+=2*ra+r.uniform(.012,.06)
        B.fine()
    def lavori(s):
        M=s.M;s.banco();s.muro_attrezzi();ab,co=s.ab,s.co;r=random.Random(9);L=Leg("grezze",21);z=ZT
        # catasta di tavole con la corteccia sul banco
        for i,(l,w,t,dx,dy,a) in enumerate(((1.62,.30,.045,-.05,.17,.02),(1.50,.26,.045,.06,.15,-.05),(1.38,.24,.040,-.10,.18,.07),(1.05,.20,.040,.05,.17,-.10))): L.grezza((TX+dx,TY+dy,z+t/2+.0005),l,w,t,ab,co,(0,0,a));z+=t+.001
        s.zc=z;L.box((TX-.10,TY-.235,ZT+.0165),(1.36,.155,.032),ab,0,(0,0,.03),ch=.001);L.box((TX+.60,TY-.02,ZT+.030),(.34,.07,.058),ab,0,(0,0,.75));L.box((TX+.63,TY-.05,ZT+.083),(.26,.055,.045),ab,0,(0,0,-.2))
        # assi in piedi contro il muro di fondo e la parete destra
        for i in range(7): l=r.uniform(2.35,2.95);w=r.uniform(.17,.27);x=.74+i*.23;k=r.uniform(.12,.17);L.grezza((x+r.uniform(-.02,.02),-.05-l/2*math.sin(k)-.03*(i%2),l/2*math.cos(k)+.012),l,w,.036,ab,co,(PI/2-k if 0 else 0,-PI/2+0*k,0)) if False else L.pezzo(*s.asse_dritta(l,w,.034,r),ab if i%3 else s.fa,2,Matrix.Translation((x,-.035-.036*(i%2)-l*math.sin(k),.004))@Euler((-k,r.uniform(-.03,.03),0)).to_matrix().to_4x4())
        # cavalletti con pannello in basso a destra, ritagli a terra
        for i in range(13): L.box((r.uniform(-1.5,1.1),r.uniform(-3.6,-.7),.020),(r.uniform(.10,.34),r.uniform(.05,.11),.036),ab,0,(0,0,r.uniform(0,3)))
        for i in range(5): L.box((TX-.45+i*.23,TY+.02,.25+.022),(.20,r.uniform(.3,.5),.040),ab,1,(0,0,r.uniform(-.15,.15)))
        L.fine();P=vuoto("pi",(TX-.18,TY-.232,ZT+.033),(0,0,.03+PI));pialla(P,M)
        P=vuoto("mz",(TX+.34,TY-.30,ZT+.036),(PI/2,0,.5));mazzuolo(P,M,s.fa);[scalpello(vuoto("sc",(TX+.12+i*.05,TY-.36+.012*i,ZT+.016),(PI*0,.0,-.35+i*.12)),w=.014+.006*i,m=M) for i in(0,)]
        # trucioli e segatura
        s.ric=O=ricci(s.tru);pt=[(TX+r.gauss(-.25,.33),TY-.235+r.gauss(-.0,.10),ZT+.002) for _ in range(150)];pt=[(x,y,z+(.032 if abs(y-TY+.235)<.075 and abs(x-TX+.1)<.66 else 0)) for x,y,z in pt if abs(y-TY)<.39 and abs(x-TX)<.92 and not(abs(x-TX+.18)<.16 and abs(y-TY+.235)<.05)];spargi(O,pt,1)
        pt=[]
        for _ in range(620):
            x,y=(TX+r.gauss(-.15,.62),TY-.50+r.gauss(0,.34)) if r.random()<.72 else (r.uniform(X0+.1,1.5),r.uniform(-4.0,-.3))
            if x>X0+.05 and y<-.1: pt.append((x,y,.030*math.exp(-((x-TX+.1)/.5)**2-((y-TY+.62)/.25)**2)+.001))
        spargi(O,pt,5,(.8,1.6));s.segatura([(TX-.25,TY-.62,.62,.28,.050),(TX+.55,TY-.45,.36,.22,.030),(-1.35,-1.1,.5,.4,.02),(.55,-.55,.5,.3,.03)])
        # lampadina da cantiere, scopa, secchio
        tubo("filo",[(TX,TY,H),(TX+.004,TY,2.05)],.004,s.m["nero"]);tor("porta",[(0,0),(.018,0),(.020,.03),(.014,.055),(0,.06)],s.m["nero"],24,(TX,TY,1.99));tor("bulbo",[(0,-.095),(.018,-.090),(.029,-.066),(.030,-.052),(.022,-.026),(.013,-.006),(.013,.0)],mat("bulbo",(.85,.85,.82),.08,0,.5),32,(TX,TY,1.995))
        B=Costr("scopa");B.cil((X0+.16,-.52,.20),(X0+.05,-.40,1.55),.012,M["manico"],14);B.box((X0+.165,-.525,.185),(.06,.30,.05),M["palis"],rz=.1);[B.cil((X0+.165+r.uniform(-.02,.02),-.525+(k/60-.5)*.28,.165),(X0+.17+r.uniform(-.045,.045),-.525+(k/60-.5)*.33,.004),.0022,mat("setole",(.45,.33,.17),.8) if k==0 else bpy.data.materials["setole"],5) for k in range(60)];B.fine()
    @staticmethod
    def asse_dritta(l,w,t,r):
        """tavola in piedi (fibra Z) con bordi appena irregolari"""
        N=14;V=[];f=[r.uniform(0,6) for _ in range(4)]
        for i in range(N+1): z=l*i/N;a=w/2*(1+.05*math.sin(z*2.6+f[0])+.025*math.sin(z*7+f[1]));b=w/2*(1+.05*math.sin(z*2.2+f[2])+.025*math.sin(z*8+f[3]));V+=[(-a,-t/2,z),(b,-t/2,z),(b,t/2,z),(-a,t/2,z)]
        e=N*4;return V,[(i*4+j,i*4+(j+1)%4,i*4+4+(j+1)%4,i*4+4+j) for i in range(N) for j in range(4)]+[(3,2,1,0),(e,e+1,e+2,e+3)]
    def segatura(s,Q):
        m,t,b=nodi("segatura");P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];f=rumore(t,420,3,.7,P).outputs[0];t.links.new(rampa(t,f,[(.3,(.44,.30,.17)),(.7,(.78,.60,.39))]).outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=1;bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=1;bu.inputs["Distance"].default_value=.004;t.links.new(rumore(t,190,4,.75,P).outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);g=np.random.default_rng(4)
        for k,(x,y,a,b_,h) in enumerate(Q):
            N=90;u=np.linspace(-1.25,1.25,N);U,V=np.meshgrid(u,u,indexing="ij");R=np.hypot(U,V);A=np.arctan2(V,U);w=1+.16*np.sin(3*A+k)+.09*np.sin(7*A+2*k);n=sum(np.sin(U*q1+q3)*np.sin(V*q2+q4) for q1,q2,q3,q4 in g.uniform(3,17,(9,4)))/9;Z=h*(np.exp(-(R/w/.52)**2)-.10)+n*.010*np.exp(-(R/.8)**2)+g.normal(0,.0011,U.shape);Z[R>1.2]=-.03;V_=np.stack([x+U*a,y+V*b_,Z],-1).reshape(-1,3);i,j=np.meshgrid(np.arange(N-1),np.arange(N-1),indexing="ij");i,j=i.ravel(),j.ravel();mesh_np(f"seg{k}",V_,np.stack([i*N+j,(i+1)*N+j,(i+1)*N+j+1,i*N+j+1],1),m,liscio=True)
    # ---------------------------------------------------------------- dopo
    def finito(s):
        m,M,ro,no=s.m,s.M,s.ro,s.no;D=.38;LB=.905;Z1=2.80;ZB=.78;fo=massello("rov_fondo",(.40,.255,.140),(.24,.140,.072),105,.5,.25,.55);L=Leg("libreria",31);led=emis("led_l",(1,.74,.44),9.);BL=Costr("led");r=random.Random(12);n=5;xs=[X0+.02+i*LB for i in range(n+1)]
        L.box(((xs[0]+xs[-1])/2,-D/2+.01,.035),(xs[-1]-xs[0]-.02,D-.06,.07),no,0);L.box(((xs[0]+xs[-1])/2,-D/2-.012,ZB+.016),(xs[-1]-xs[0]+.02,D+.05,.034),ro,0,ch=.004);L.box(((xs[0]+xs[-1])/2,-D/2-.006,Z1+.02),(xs[-1]-xs[0]+.02,D+.03,.045),ro,0,ch=.004)
        for x in xs: L.box((x if x>xs[0] else x+.013,-D/2,(ZB+Z1)/2+.02),(.026,D-.03,Z1-ZB-.02),ro,2)
        for i in range(n):
            a,b=xs[i],xs[i+1];cx=(a+b)/2;L.box((cx,-.012,(ZB+Z1)/2),(b-a,.014,Z1-ZB),fo,2)
            # fronte ad arco: montanti, lunette, intradosso
            R=.385;zs=Z1-.09-R;y0,y1=-D+.0,-D+.026;ar=[(cx-R*math.cos(t),zs+R*math.sin(t)) for t in np.linspace(0,PI,37)]
            for x0,x1 in((a,cx-R),(cx+R,b)): L.box(((x0+x1)/2,(y0+y1)/2,(ZB+.033+zs)/2),(x1-x0-.0006,y1-y0,zs-ZB-.033),ro,2,ch=.0012)
            V=[];F=[];K=len(ar)
            for y in(y0,y1): V+=[(x,y,z) for x,z in ar]+[(a+.0003+(b-a-.0006)*min(1,max(0,(x-(cx-R))/(2*R))) if 0<k<K-1 else (a+.0003 if k==0 else b-.0003),y,Z1) for k,(x,z) in enumerate(ar)]
            F+=[(k,k+1,K+k+1,K+k) for k in range(K-1)];q=2*K;F+=[(q+k+1,q+k,q+K+k,q+K+k+1) for k in range(K-1)];L.pezzo(V,F,ro,2);y_=y0+.0001;L.pezzo([(a+.0003,y_,zs),(cx-R,y_,zs),(a+.0003,y_,Z1),(b-.0003,y_,zs),(cx+R,y_,zs),(b-.0003,y_,Z1)],[(0,1,2),(4,3,5)],ro,2);V2=[(x,y,z) for y in(y0,y1) for x,z in ar];L.pezzo(V2,[(k,K+k,K+k+1,k+1) for k in range(K-1)],ro,2,liscio=True)
            # ripiani con luce calda dietro
            Zs=[(1.19,1.60,2.02),(1.30,1.76,2.13),(1.19,1.60,2.02),(1.30,1.76,2.13),(1.19,1.60,2.02)][i]
            for z in Zs: L.box((cx,-D/2+.004,z),(b-a-.028,D-.075,.026),ro,0);BL.box((cx,-.030,z-.018),(b-a-.06,.012,.008),led)
            BL.box((cx,-.030,Z1-.02),(b-a-.06,.012,.008),led);BL.box((cx,-D+.036,zs+R-.03),(.30,.010,.006),led)
            s.L(f"nic{i}","AREA",(cx,-D+.07,Z1-.05),3.2,(1,.74,.46),.6,.06,guarda=(cx,-.10,1.2),lucida=False)
            for j,z in enumerate(Zs[:2]+(Zs[2],)): s.L(f"ni{i}{j}","AREA",(cx,-.045,z-.022),1.15,(1,.72,.42),.7,.02,guarda=(cx,-.10,z-.5),lucida=False)
            # ante cannettate
            for x0,x1 in((a+.014,cx-.002),(cx+.002,b-.014)):
                k=19;w=(x1-x0)/k;V=[];G=7
                for zz in(.085,ZB-.012): V+=[(x0+w*(j+t_/G),-D-.004-.0085*math.sin(PI*t_/G)**.7,zz) for j in range(k) for t_ in range(G)]+[(x1,-D-.004,zz)]
                Q=k*G+1;L.pezzo(V,[(j,j+1,Q+j+1,Q+j) for j in range(Q-1)],ro,2,liscio=True);L.pezzo(V,[tuple(range(Q,2*Q))],ro,2)
            B=Costr("pom");[B.giro([(0,0),(.006,0),(.006,.010),(.011,.014),(.011,.020),(0,.021)],M["ott"],20,(0,0,0)) for _ in(0,)] if 0 else None
            for e in(-1,1): q=cil("maniglia",(cx+e*.022,-D-.026,.56),.0052,.19,M["ott"],16);[setattr(cil("mm",(cx+e*.022,-D-.018,.56+h),.0035,.018,M["ott"],10),"rotation_euler",(PI/2,0,0)) for h in(-.075,.075)]
            s.riempi(cx,b-a-.06,[ZB+.034]+[z+.013 for z in Zs],list(Zs)+[zs+.25],i,r)
        L.fine();o=BL.fine();o.visible_diffuse=False
        # tavolo di noce: piano a tavole larghe con chiavi a farfalla, gambe a V
        L=Leg("tavolo",44);w,l=.92,1.90;x,y=TX,TY;zt=.755;c=s.no
        for k,(a,b) in enumerate(((-.46,-.17),(-.17,.13),(.13,.46))): L.box((x,y+(a+b)/2,zt-.021),(l,b-a-.0006,.042),c,0,ch=.0016,mid=((-.02,.05,.012,.02),(.03,.035,-.016,-.015),(.0,.06,.010,.0))[k],tono=(.55,.72,.62)[k])
        for (fx,fy) in((-.42,-.17),(-.30,-.17),(.52,.13)): f=.040;L.sagoma([(-f,-f*.52),(0,-f*.16),(f,-f*.52),(f,f*.52),(0,f*.16),(-f,f*.52)],0,.0012,ro,2,Matrix.Translation((x+fx,y+fy,zt-.0004))@Euler((PI/2,0,0)).to_matrix().to_4x4()) 
        for e in(-1,1):
            X=x+e*(l/2-.30)
            for q in(-1,1): L.box((X,y+q*.22,(zt-.042)/2),(.075,.065,(zt-.042)/math.cos(.42)+.004),c,2,(q*-.42 if 0 else q*.42*-1,0,0),ch=.004)
            L.box((X,y,zt-.060),(.085,.80,.034),c,1,ch=.004);L.box((X,y,.026),(.085,.10,.05),c,1,ch=.004)
        L.box((x,y,.115),(l-.60,.05,.075),c,0,ch=.004);L.fine()
        # sul tavolo
        ce=mat("cer_a",(.70,.655,.58),.55);cs=mat("cer_s",(.10,.075,.060),.42);tor("vaso",[(0,0),(.052,0),(.058,.004),(.095,.055),(.108,.105),(.098,.155),(.062,.195),(.040,.215),(.036,.235),(.044,.252),(.040,.254),(.031,.238),(.032,.215),(0,.20)],ce,72,(x-.42,y+.06,zt));gambi("ulivo",(x-.42,y+.06,zt+.21),.58,(.075,.115,.050),13,6,.030,.75)
        tor("ciot",[(0,.006),(.045,.006),(.048,0),(.056,0),(.060,.008),(.115,.030),(.158,.066),(.163,.070),(.158,.073),(.112,.040),(.055,.018),(0,.016)],s.tornito(),80,(x+.26,y-.10,zt));lim=mat("fico",(.32,.13,.035),.42);[(lambda q:setattr(q,"scale",(1,1,1.12)))(sfera("fr",(x+.26+a,y-.10+b,zt+.058+h),.034,mat(f"fr{k}",(.62,.30,.045) if k%2 else (.50,.16,.03),.42),28)) for k,(a,b,h) in enumerate(((-.05,-.02,0),(.03,-.045,.002),(.04,.035,0),(-.025,.05,.0),(.0,.0,.048)))]
        sol("lib1",.24,.17,.022,.004,.002,mat("lc1",(.52,.46,.37),.7),asse="z",c=(x+.66,y+.16,zt+.0115),rz=.2);sol("lib2",.21,.15,.018,.004,.002,mat("lc2",(.30,.11,.06),.7),asse="z",c=(x+.655,y+.165,zt+.032),rz=.05);t=tazzina("tz",ce,scala=1.3);t.location=(x+.02,y-.27,zt)
        # sedie di noce dietro e in testa
        nc=legno("noce_s","Wood066",.9,(.50,.36,.28),r=.36,coat=.2);im=tela("imb",(.62,.55,.44),260,.95,.8);bo=None
        for i,(a,b,rz) in enumerate(((x-.45,y+.66,-PI/2),(x+.35,y+.70,-PI/2-.08),(x+1.32,y+.02,PI+.10),(x+.62,y-.86,PI/2+.35))[:3]): P=vuoto(f"sd{i}",(a,b,0),(0,0,rz));[figlio(o,P) for o in sedia(f"s{i}",nc,im)]
        # sospensione d'ottone e lino
        zz=1.98;tubo("filo",[(x,y,H),(x,y,zz+.2)],.0032,s.m["nero"]);tor("camp",[(.030,.205),(.045,.200),(.060,.170),(.155,.075),(.235,.004),(.238,0),(.233,.0),(.150,.070),(.052,.165),(.0,.185)],mat("camp",(.050,.047,.043),.48,.1),72,(x,y,zz));tor("camp_i",[(.0,.180),(.050,.162),(.149,.068),(.231,.0015)],mat("camp_i",(.75,.52,.25),.35,.9),72,(x,y,zz));b=sfera("lb",(x,y,zz+.07),.045,emis("lb",(1,.80,.54),9),24);b.visible_shadow=False;s.L("sosp","SPOT",(x,y,zz+.03),26,(1,.78,.50),.05,guarda=(x,y,0),spot=125,blend=.6,lucida=False)
        # vaso con pianta alta sotto la finestra
        _pianta((X0+.42,-.86,0),1.25,mat("vz",(.33,.16,.09),.75),mat("fogl",(.035,.095,.035),.42),random.Random(4),20)
    def tornito(s):
        m,t,b=nodi("ciot_l");P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(3,34,34);t.links.new(P,mp.inputs[0]);t.links.new(rampa(t,rumore(t,1,4,.6,mp.outputs[0]).outputs[0],[(.32,(.36,.20,.095)),(.68,(.62,.41,.22))]).outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.36;b.inputs["Coat Weight"].default_value=.2;return m
    def riempi(s,cx,w,Z,ZT_,i,r):
        """libri, vasi, ciotole e vuoti giusti nei vani: mai tutto pieno"""
        y=-.19;T=[(.50,.44,.35),(.40,.15,.07),(.10,.15,.12),(.62,.57,.48),(.20,.105,.06),(.09,.12,.17),(.58,.36,.14),(.30,.31,.27)];Lb=[bpy.data.materials.get(f"lb{k}") or mat(f"lb{k}",c,.62) for k,c in enumerate(T)];ce=[bpy.data.materials.get(f"ce{k}") or mat(f"ce{k}",c,ru) for k,(c,ru) in enumerate((((.72,.67,.59),.6),((.12,.095,.08),.45),((.40,.17,.09),.7),((.36,.38,.30),.5)))];B=Costr("oggetti")
        def fila(x,x1,z,hm):
            while x<x1: q=r.uniform(.016,.040);h=min(hm,r.uniform(.19,.29));d=r.uniform(.15,.20);k=r.randrange(8);B.box((x+q/2,-.045-d/2-.05,z+h/2),(q*.95,d,h),Lb[k]);B.box((x+q/2,-.0955-d,z+h*.80),(q*.7,.0008,.010),Lb[(k+3)%8]);x+=q
            return x
        for j,(z,z1) in enumerate(zip(Z,ZT_)):
            hm=z1-z-.05;k=((0,2,5,1),(4,0,1,2),(2,3,4,0),(1,5,0,3),(3,1,2,5))[i][j];x0=cx-w/2+.02
            if k==0: x=fila(x0,cx+.02,z,hm);h=min(hm*.85,.26);tor("vz",[(0,0),(.05,0),(.080,h*.25),(.085,h*.5),(.05,h*.80),(.032,h*.90),(.040,h),(.034,h),(.026,h*.9),(0,h*.85)],ce[(i+j)%4],56,(cx+.24,y,z))
            elif k==1:
                for q in range(3): B.box((cx-.22+r.uniform(-.01,.01),y,z+.016+q*.030),(.27-.02*q,.20,.028),Lb[r.randrange(8)],r.uniform(-.08,.08))
                tor("ci",[(0,.004),(.04,.004),(.045,0),(.10,.045),(.118,.078),(.112,.080),(.092,.050),(0,.012)],ce[(i+1)%4],56,(cx-.22,y,z+.092));fila(cx+.10,cx+w/2-.02,z,hm)
            elif k==2: h=min(hm*.9,.32);tor("vh",[(0,0),(.035,0),(.055,h*.18),(.050,h*.45),(.022,h*.72),(.018,h*.92),(.026,h),(.021,h),(.013,h*.92),(0,h*.7)],ce[(j+i)%4],56,(cx-.10,y,z));tor("vb",[(0,0),(.05,0),(.092,.05),(.096,.10),(.070,.145),(.050,.150),(.045,.146),(.0,.12)],ce[(j+i+2)%4],56,(cx+.12,y+.03,z))
            elif k==3: fila(x0,x0+w*.42,z,hm);q=min(hm,.30);o=sol("tq",q*.86,q,.014,.006,.002,ce[0],c=(cx+.20,-.06,z+q/2));o.rotation_euler=(0,-.12,-PI/2);a=figlio(piano("tq_o",q*.62,q*.74,s.astratto(i)),o);a.location.x=.0085
            elif k==4: h=min(hm*.55,.18);tor("va",[(0,0),(.06,0),(.075,.02),(.080,h*.8),(.076,h),(.070,h),(.068,h*.85),(0,h*.8)],ce[2],56,(cx-.18,y,z));gambi(f"g{i}{j}",(cx-.18,y,z+h*.8),min(hm-h*.8,.30),(.05,.10,.04),12,i+j,.040,.9);fila(cx+.06,cx+.26,z,hm)
            else: x=fila(cx-.06,cx+w/2-.02,z,hm);R=min(.10,hm*.33);tubo("an",[(cx-.24+R*math.cos(t),y,z+R+.012+R*math.sin(t)) for t in np.linspace(0,2*PI,49)[:-1]],.016,ce[1],chiuso=True)
        B.fine()
    def astratto(s,i):
        m=bpy.data.materials.get("astr")
        if m: return m
        m,t,b=nodi("astr");v=rumore(t,7,1,.4,t.nodes.new("ShaderNodeTexCoord").outputs["Object"]);q=rampa(t,v.outputs[0],[(.40,(.40,.15,.07)),(.47,(.70,.62,.50)),(.56,(.12,.15,.13))]);q.color_ramp.interpolation="CONSTANT";t.links.new(q.outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.7;return m
    # ---------------------------------------------------------------- dettagli
    def d1(s):
        """coda di rondine che entra: codoli di rovere, perni di noce"""
        M=s.M;no=massello("noce_d",(.190,.088,.042),(.050,.020,.010),260,.75,.1,.40,.15,smusso=.0006);ro=massello("rov_d",(.63,.435,.255),(.40,.245,.130),250,.65,.1,.46,.08,smusso=.0006);t=.022;h=.165;n=4;L=Leg("coda",3);Mx=Matrix.Translation((TX+.02,TY-.05,ZT+.0005))@Euler((0,0,.0)).to_matrix().to_4x4();sl=.18;pas=h/n;g=.0095;ap=.034
        # tavola A (rovere, code): piano XZ, spessore Y; il bordo x=0 ha le code
        P=[]
        zc=[(k*pas+(g if k else .006),(k+1)*pas-(g if k<n-1 else .006)) for k in range(n)];Q=[(.30,0),(.30,h),(t,h)]
        for a,b in reversed(zc): Q+=[(t,b-t*sl),(0,b),(0,a),(t,a+t*sl)]
        Q+=[(t,0)];P=[Q[i] for i in range(len(Q)) if i==0 or math.dist(Q[i],Q[i-1])>1e-6];L.sagoma(P[::-1],0,t,ro,0,Mx,mid=(.0,.055,.05,.03),tono=.6)
        # tavola B (noce, perni): spessore X, lunga Y
        MB=Mx@Matrix.Translation((0,ap,0));ga=[(None,zc[0][0])]+[(zc[k][1],zc[k+1][0]) for k in range(n-1)]+[(zc[-1][1],None)];pi_=[]
        for a,b in ga: a0,a1=(0,0) if a is None else (a,a-t*sl);b0,b1=(h,h) if b is None else (b,b+t*sl);pi_.append([(0,a0),(t,a1),(t,b1),(0,b0)])
        mid=(.01,.048,.04,-.02)
        for q in pi_: s.perno(L,q,t,h,no,MB,mid)
        L.pezzo([(x,y,z) for y in(t,.30) for x,z in((0,0),(t,0),(t,h),(0,h))],[(0,1,2,3),(7,6,5,4)]+[(i,4+i,4+(i+1)%4,(i+1)%4) for i in range(4)],no,1,MB,mid=mid,tono=.6);L.fine()
        P=vuoto("mz",(TX+.40,TY+.36,ZT+.036),(PI/2,0,1.9));mazzuolo(P,M,s.fa);[scalpello(vuoto(f"sc{i}",(TX-.20+i*.055,TY-.10-.045*i,ZT+.0168),(0,0,.62+i*.10)),w=.016+.008*i,m=M) for i in(0,)];r=random.Random(6);spargi(s.ric,[(TX+r.uniform(-.30,.30),TY+r.uniform(-.2,.3),ZT) for _ in range(16)],8,(.5,.8));B=Costr("polv");le=mat("sche",(.60,.42,.25),.8)
        for _ in range(420): a,q=r.uniform(0,6.28),abs(r.gauss(.04,.10));B.box((TX+.02+math.cos(a)*q,TY-.05+math.sin(a)*q,ZT+.0007),(r.uniform(.001,.0045),r.uniform(.0008,.002),.0010),le,r.uniform(0,3))
        B.fine()
    @staticmethod
    def perno(L,q,t,h,m,M,mid):
        """un perno: stessa fibra della tavola intera (coordinate del tronco comuni)"""
        n=len(L.v);L.pezzo([(x,y,z) for y in(0,t) for x,z in q],[(0,1,2,3)]+[(i,4+i,4+(i+1)%4,(i+1)%4) for i in range(4)],m,1,M,mid=mid,tono=.6)
        # riallinea la quota: il centro della tavola e' h/2, quello del perno no
        zc=sum(z for _,z in q)/4
        for i in range(n,len(L.v)): L.tr[i][1]+=zc-h/2
    def d2(s):
        M=s.M;fa2=massello("tav_p",(.64,.45,.265),(.42,.265,.140),210,.65,.1,.42,.10,nodi_=((.31,.02,.020),));L=Leg("tavp",8);bx,by=TX+.10,TY-.02;L.box((bx,by,ZT+.019),(1.20,.150,.036),fa2,0,ch=.0012,mid=(.012,.035,.014,.01),tono=.6);L.fine();z=ZT+.0372;P=pialla(vuoto("pi",(bx-.02,by,z),(0,0,.0)),M)
        tl=truciolo_m("truc_l",(.86,.66,.42),(.60,.39,.20),.50);N=230;pt=[]
        # il truciolo esce dalla bocca, sale lungo il ferro e si arrotola in avanti
        for u in np.linspace(0,1,34): pt.append((-.003-.020*u-.004*u*u,0,.004+.056*u))
        a0=PI*.0;R0=.034;c=(pt[-1][0]+R0*.98,pt[-1][2]+.010)
        for u in np.linspace(0,1,N):
            th=PI-u*2*PI*3.15;R=R0*(1-.60*u);pt.append((c[0]+R*math.cos(th)+.004*u,.030*u**1.2,c[1]+R*math.sin(th)*.96+.004*u))
        o=nastro("ricciolo",pt,.046,tl,11,.0010,3);figlio(o,P);r=random.Random(12)
        for k,(x,y,rz,g,sc) in enumerate(((bx+.15,by+.02,.4,2.4,1.15),(bx+.25,by-.055,2.1,1.8,1.0),(bx+.06,by-.125,.9,2.8,1.1),(bx-.20,by-.120,2.6,2.0,1.1),(bx+.31,by+.05,1.2,2.2,.9))): R=r.uniform(.020,.027);q=nastro(f"rl{k}",[((R*(1-.45*u))*math.cos(-u*g*2*PI),.034*u*g,R*(1-.45*u)*math.sin(-u*g*2*PI)) for u in np.linspace(0,1,int(46*g))],.040,tl,9,.0009,k);q.location=(x,y,(z if abs(y-by)<.075 else ZT)+R*sc*.98);q.rotation_euler=(0,r.uniform(0,2),rz);q.scale=(sc,)*3
        spargi(s.ric,[(bx+r.uniform(-.5,.5),by+r.choice((-1,1))*r.uniform(.10,.30),ZT) for _ in range(70)],9,(.8,1.5));s.L("ctr","AREA",(TX-.9,TY+.55,1.55),9,(1,.86,.66),.7,.9,guarda=(bx,by,ZT+.05),lucida=True);s.L("sch","AREA",(TX+.8,TY-1.1,1.5),5,(1,.93,.85),.8,.8,guarda=(bx,by,ZT+.05))
    def d3(s):
        """piano di noce mezzo oliato: il pennello lascia la fibra accesa"""
        M=s.M;ang=.42;ol=lambda K,p_:K("ADD",K("MULTIPLY",K("SUBTRACT",p_[0],TX+.045),-math.cos(ang)),K("MULTIPLY",K("SUBTRACT",p_[1],TY-.10),math.sin(ang)));nm=massello("noce_o",(.36,.225,.135),(.125,.066,.036),150,.75,.1,.62,pori=.6,nodi_=((-.13,.050,.034),(.21,-.075,.022)),olio=(ol,(.225,.088,.030),(.038,.0125,.005)));L=Leg("piano_o",5);L.box((TX,TY-.10,ZT+.025),(1.5,.52,.048),nm,0,ch=.003,mid=(-.015,.042,.020,.012),tono=.62);L.fine();z=ZT+.0492
        # pennello largo di setola: manico laccato, ghiera d'ottone
        P=vuoto("pen",(TX+.075,TY-.135,z+.0015),(0,0,ang*-1+.12));T=vuoto("pt",(0,0,0),(0,-.62,0));figlio(T,P);g=np.random.default_rng(2);n=2600;w=.060;V=[];F=[]
        for i in range(n):
            y,x=(g.random()-.5)*w,(g.random()-.5)*.013;l=.050+g.normal(0,.0016);b=Vector((x,y,.050));e=Vector((x*.35-.012-.006*abs(y/w)*g.random()+g.normal(0,.0007),y*1.07+g.normal(0,.0008),.050-l+.0025));md=(b+e)/2+Vector((.0045,0,0));k=len(V);r_=.00020
            for q,ra in((b,r_),(md,r_),(e,r_*.5)): V+=[tuple(q+Vector((ra,0,0))),tuple(q+Vector((-ra*.5,ra*.87,0))),tuple(q+Vector((-ra*.5,-ra*.87,0)))]
            F+=[(k+3*a+j,k+3*a+(j+1)%3,k+3*a+3+(j+1)%3,k+3*a+3+j) for a in(0,1) for j in range(3)]
        q=mesh("setole",V,F,mat("setola",(.50,.34,.17),.38,0,.3),liscio=True);figlio(q,T);q=sol("ghiera",.018,w+.004,.034,.0045,.0012,M["ott"],asse="z",c=(0,0,.064),P=T)
        B=Costr("chiodi");[B.cil((e*.0088,y,.066),(e*.0100,y,.066),.0022,M["acc"],14) for e in(-1,1) for y in(-.022,.022)];figlio(B.fine(),T);C=cur([(.0,.024,.0,),(.010,.026,0),(.030,.022,0),(.055,.0135,0),(.085,.0115,0),(.120,.0150,0),(.140,.0140,0),(.150,.0070,0),(.152,0,0)],60);pr=[(h,y) for y,h in [(a[1],a[0]) for a in C]]
        c=bpy.data.curves.new("man","CURVE");c.dimensions="2D";c.fill_mode="BOTH";c.extrude=.0022;c.bevel_depth=.0052;c.bevel_resolution=6;q=c.splines.new("POLY");Q=[(y-.0050 if y>.0052 else .0002,h) for y,h in [(a[1],a[0]) for a in C]];Q=Q+[(-y,h) for y,h in Q[::-1]];q.points.add(len(Q)-1);q.use_cyclic_u=True
        for a,(y,h) in zip(q.points,Q): a.co=(y,min(h,.147)+.080,0,1)
        c.materials.append(M["palis"]);o=link(bpy.data.objects.new("man",c));o.rotation_euler=(PI/2,0,PI/2);figlio(o,T)
        # barattolo d'olio ambrato e goccia
        ol_=bpy.data.materials.new("olio");ol_.use_nodes=True;t=ol_.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");gl=t.nodes.new("ShaderNodeBsdfPrincipled");gl.inputs["Base Color"].default_value=(.20,.050,.004,1);gl.inputs["Roughness"].default_value=.03;gl.inputs["Emission Color"].default_value=(.45,.11,.006,1);gl.inputs["Emission Strength"].default_value=.045;gl.inputs["Coat Weight"].default_value=1;t.links.new(gl.outputs[0],o.inputs[0]);bx,by=TX-.17,TY+.085;tor("olio",[(0,.003),(.0435,.003),(.0452,.007),(.0452,.064),(0,.064)],ol_,56,(bx,by,z));v=tor("bar",[(0,0),(.043,0),(.046,.004),(.046,.082),(.043,.092),(.043,.104),(.0450,.105),(.0450,.108),(.0425,.108)],vetro("vb",(.96,.99,.97),0),72,(bx,by,z));v.visible_shadow=False
        P=[(TX-.055+(.021+.004*math.sin(3*a)+.002*math.sin(5*a+1))*math.cos(a),TY-.185+(.015+.003*math.sin(2*a+1))*math.sin(a)) for a in np.linspace(0,2*PI,60)[:-1]];V=[(TX-.055,TY-.185,z+.0016)];F=[]
        for k,(u,h) in enumerate(((.45,.0015),(.75,.0011),(.93,.0005),(1.,.0))): V+=[(TX-.055+(x-TX+.055)*u,TY-.185+(y-TY+.185)*u,z+h) for x,y in P]
        n=len(P);F=[(0,1+i,1+(i+1)%n) for i in range(n)]+[(1+k*n+i,1+(k+1)*n+i,1+(k+1)*n+(i+1)%n,1+k*n+(i+1)%n) for k in range(3) for i in range(n)];None
        s.L("ctr","AREA",(TX-1.0,TY+1.0,1.45),8,(1,.88,.70),1.0,.7,guarda=(TX,TY-.1,ZT),lucida=False)
def camere(s,b):
    s.svil=dict(s.svil,esp=.12,contr=1.24,sat=1.14) if s.dopo else dict(s.svil,esp=.65,contr=1.24,sat=1.02)
    if s.det: s.svil=dict(s.svil,esp=-.12,contr=1.28)
    if b=="v": s.cam_((.62,-5.55,1.42),15.5,37,(0,-.03))
    elif b=="l": s.cam_((.62,-5.55,1.42),9.5,31,(0,-.02))
    elif b=="d1": s.cam_((TX-.33,TY-.50,ZT+.33),lens=56,mirino=(TX+.045,TY+.015,ZT+.076),f=5.6,fuoco=(TX+.02,TY-.045,ZT+.10))
    elif b=="d2": s.cam_((TX+.56,TY-.50,ZT+.27),lens=60,mirino=(TX+.105,TY-.02,ZT+.080),f=5.0,fuoco=(TX+.12,TY-.05,ZT+.09))
    elif b=="d3": s.cam_((TX+.20,TY-.52,ZT+.41),lens=52,mirino=(TX-.005,TY-.10,ZT+.066),f=5.0,fuoco=(TX+.05,TY-.15,ZT+.055))
if __name__=="__main__": lavora("falegnami",Fal,camere,1.6,14,sys.argv[1:] if not sys.argv[1:2]==["--"] else sys.argv[2:])
