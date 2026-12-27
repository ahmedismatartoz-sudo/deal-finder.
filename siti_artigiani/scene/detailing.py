"""detailing · studio di detailing: la stessa auto infangata a luci spente (prima) e lucida sotto gli esagoni di luce (dopo).
USO (dalla cartella nicchie3d):  TEMPO=1500 ./blender.sh $PWD/rip/detailing.py prima,dopo,prima_l,dopo_l,prof,prof_l,d1,d2,d3 [scala=1] [campioni=28] [cartella uscita]
PNG in resa/detailing, webp in web/m/detailing. TIENI=1 salta cio' che esiste."""
import sys,os
QUI=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));LIB=os.path.join(os.path.dirname(QUI),"lib20");os.environ.setdefault("FILM3",LIB)
ARG=sys.argv[1:];sys.path[:0]=[LIB+"/src",LIB+"/rip"]
from am_con import *
from am_con import carro
from PIL import Image
BLU_=(.0022,.0085,.050)
X0,X1,Y0,Y1,H=-6.2,9.5,-9.5,5.2,3.75;ZE=3.42
ss=lambda x:max(0.,min(1.,x))**2*(3-2*max(0.,min(1.,x)))
def chai(P,n=3):
    """smussa un profilo (Chaikin) tenendo gli estremi"""
    P=[np.array(p,float) for p in P]
    for _ in range(n):
        Q=[P[0]]
        for a,b in zip(P,P[1:]): Q+=[a*.75+b*.25,a*.25+b*.75]
        P=Q+[P[-1]]
    return [tuple(p) for p in P]
def spl(K,n=30):
    """curva morbida per i punti (Catmull-Rom)"""
    K=[np.array(k,float) for k in K];K=[2*K[0]-K[1]]+K+[2*K[-1]-K[-2]];o=[];m=max(2,n//(len(K)-3))
    for i in range(1,len(K)-2):
        a,b,c,d=K[i-1:i+3]
        for j in range(m): t=j/m;o.append(tuple(.5*(2*b+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t**3)))
    return o+[tuple(K[-2])]
# ------------------------------------------------------------------ nodi
class N:
    def __init__(s,t): s.t=t
    def m(s,op,*a,cl=False):
        n=s.t.nodes.new("ShaderNodeMath");n.operation=op;n.use_clamp=cl
        for i,x in enumerate(a):
            if isinstance(x,(int,float)): n.inputs[i].default_value=x
            else: s.t.links.new(x,n.inputs[i])
        return n.outputs[0]
    def scalino(s,x,a,b):
        n=s.t.nodes.new("ShaderNodeMapRange");n.interpolation_type="SMOOTHSTEP";n.inputs[1].default_value=a;n.inputs[2].default_value=b;s.t.links.new(x,n.inputs[0]);return n.outputs[0]
    def mista(s,f,a,b):
        n=s.t.nodes.new("ShaderNodeMixShader")
        for i,x in enumerate((f,a,b)):
            if isinstance(x,(int,float)): n.inputs[i].default_value=x
            else: s.t.links.new(x,n.inputs[i])
        return n.outputs[0]
    def col(s,f,a,b):
        n=s.t.nodes.new("ShaderNodeMix");n.data_type="RGBA"
        for i,x in((0,f),(6,a),(7,b)):
            if isinstance(x,(int,float)): n.inputs[i].default_value=x
            elif isinstance(x,tuple): n.inputs[i].default_value=(*x,1)
            else: s.t.links.new(x,n.inputs[i])
        return n.outputs[2]
    def xyz(s,v): n=s.t.nodes.new("ShaderNodeSeparateXYZ");s.t.links.new(v,n.inputs[0]);return n.outputs
    def scala(s,v,k): n=s.t.nodes.new("ShaderNodeMapping");n.inputs["Scale"].default_value=k;s.t.links.new(v,n.inputs[0]);return n.outputs[0]
    def bsdf(s,c,r,nor=None,**k):
        n=s.t.nodes.new("ShaderNodeBsdfPrincipled")
        for q,x in(("Base Color",c),("Roughness",r),("Normal",nor)):
            if x is None: continue
            if isinstance(x,tuple): n.inputs[q].default_value=(*x,1)
            elif isinstance(x,(int,float)): n.inputs[q].default_value=x
            else: s.t.links.new(x,n.inputs[q])
        for q,x in k.items(): n.inputs[q.replace("_"," ")].default_value=x
        return n.outputs[0]
    def bump(s,h,f,d): n=s.t.nodes.new("ShaderNodeBump");n.inputs["Strength"].default_value=f;n.inputs["Distance"].default_value=d;s.t.links.new(h,n.inputs["Height"]);return n.outputs[0]
STATI={}            # materiale -> {stato: presa d'uscita}
def uscita(m): return [n for n in m.node_tree.nodes if n.type=="OUTPUT_MATERIAL"][0]
def stato(q):
    for m,d in STATI.values(): m.node_tree.links.new(d.get(q,d["dopo"]),uscita(m).inputs[0])
def registra(m,q,p):
    d=STATI.setdefault(m.name,(m,{}))[1]
    if "dopo" not in d: d["dopo"]=uscita(m).inputs[0].links[0].from_socket
    d[q]=p
def fango(m,tipo,ruote=()):
    """stato 'prima': velo di polvere + fango spesso, schizzi e colature, piu' forte in basso e dietro le ruote"""
    if m.name in STATI or not m.node_tree: return
    t=m.node_tree;q=N(t);o=uscita(m)
    if not o.inputs[0].links: return
    orig=o.inputs[0].links[0].from_socket;g=t.nodes.new("ShaderNodeNewGeometry");P=g.outputs["Position"];x,y,z=q.xyz(P)
    n1=rumore(t,2.3,4,.62,P).outputs[0];n2=rumore(t,13,4,.62,P).outputs[0];n3=rumore(t,75,3,.65,P).outputs[0]
    if tipo=="terra":
        dx=q.m("MAXIMUM",q.m("SUBTRACT",q.m("ABSOLUTE",x),2.25),0.);dy=q.m("MAXIMUM",q.m("SUBTRACT",q.m("ABSOLUTE",y),.85),0.);d=q.m("SQRT",q.m("ADD",q.m("MULTIPLY",dx,dx),q.m("MULTIPLY",dy,dy)))
        v=q.m("SUBTRACT",.42,q.m("MULTIPLY",d,.40))
        a=q.m("ABSOLUTE",q.m("SUBTRACT",q.m("ABSOLUTE",q.m("ADD",y,q.m("MULTIPLY",q.m("SINE",q.m("MULTIPLY",x,.55)),.10))),.79));tr=q.m("SUBTRACT",1.,q.scalino(a,.10,.15));bat=q.m("GREATER_THAN",q.m("SINE",q.m("MULTIPLY",q.m("ADD",x,q.m("MULTIPLY",a,1.2)),70.)),-.25)
        v=q.m("MAXIMUM",v,q.m("MULTIPLY",q.m("MULTIPLY",tr,q.m("GREATER_THAN",x,1.4)),q.m("MULTIPLY_ADD",bat,.30,.14)))
        v=q.m("ADD",v,q.m("ADD",q.m("MULTIPLY",q.m("SUBTRACT",n1,.5),1.5),q.m("MULTIPLY",q.m("SUBTRACT",n2,.5),.75)))
    else:
        v=q.m("MULTIPLY",q.m("SUBTRACT",.60,z),.95)
        for cx in ruote:
            dx=q.m("SUBTRACT",x,cx-.16);dz=q.m("SUBTRACT",z,.36);d=q.m("SQRT",q.m("ADD",q.m("MULTIPLY",q.m("MULTIPLY",dx,dx),.62),q.m("MULTIPLY",dz,dz)));v=q.m("MAXIMUM",v,q.m("SUBTRACT",.60,q.m("MULTIPLY",d,.98)))
        if tipo=="ruota": v=q.m("ADD",v,.22)
        col=rumore(t,1.,3,.6,q.scala(P,(24,24,1.3))).outputs[0]
        v=q.m("ADD",v,q.m("ADD",q.m("MULTIPLY",q.m("SUBTRACT",n1,.5),1.05),q.m("ADD",q.m("MULTIPLY",q.m("SUBTRACT",n2,.5),.80),q.m("MULTIPLY",q.m("SUBTRACT",col,.5),.55))))
    spesso=q.scalino(v,.30,.40);sch=None
    for sc,k,thr in((17,.62,1.02),(46,.60,.92),(120,.55,.90)):
        vo=t.nodes.new("ShaderNodeTexVoronoi");vo.inputs["Scale"].default_value=sc;t.links.new(P,vo.inputs["Vector"]);c=q.xyz(vo.outputs["Color"])[0];r=q.m("MULTIPLY",q.m("MAXIMUM",q.m("SUBTRACT",c,q.m("SUBTRACT",thr,q.m("MULTIPLY",v,.75))),0.),k*1.5);e=q.scalino(q.m("SUBTRACT",r,q.m("ADD",vo.outputs["Distance"],q.m("MULTIPLY",q.m("SUBTRACT",n3,.5),.10))),0.,.05);sch=e if sch is None else q.m("MAXIMUM",sch,e)
    f=q.m("MAXIMUM",spesso,q.m("MULTIPLY",sch,.94));nz=q.xyz(g.outputs["Normal"])[2]
    pol=q.m("ADD",q.m("MULTIPLY",q.m("MAXIMUM",nz,0.),.26),q.m("MULTIPLY_ADD",n1,.75,-.16));pol=q.m("ADD",pol,q.m("MULTIPLY",q.m("SUBTRACT",n2,.5),.35));pol=q.m("MULTIPLY",pol,dict(terra=.95,vetro=.62).get(tipo,.86),cl=True)
    if tipo=="vetro":      # due archi puliti dai tergicristalli
        for cy in(.42,-.34):
            a,b,c=q.m("SUBTRACT",y,cy),q.m("SUBTRACT",x,1.02),q.m("SUBTRACT",z,.92);d=q.m("SQRT",q.m("ADD",q.m("MULTIPLY",a,a),q.m("ADD",q.m("MULTIPLY",b,b),q.m("MULTIPLY",c,c))))
            fu=q.m("MAXIMUM",q.scalino(d,.555,.575),q.m("SUBTRACT",1.,q.scalino(d,.13,.16)));fu=q.m("MAXIMUM",fu,q.m("LESS_THAN",x,.12));pol=q.m("MULTIPLY",pol,q.m("MULTIPLY_ADD",fu,.82,.18));f=q.m("MULTIPLY",f,fu)
    velo=q.bsdf((.255,.205,.150),.92)
    bagn=q.scalino(q.m("ADD",v,q.m("MULTIPLY",n2,.4)),.62,1.05);c1=q.col(n2,(.090,.055,.031),(.235,.160,.098));cc=q.col(q.m("MULTIPLY",bagn,.80),c1,(.040,.023,.013))
    h=q.m("ADD",q.m("MULTIPLY",f,.9),q.m("ADD",q.m("MULTIPLY",n2,.55),q.m("MULTIPLY",n3,.22)));fg=q.bsdf(cc,q.m("MULTIPLY_ADD",bagn,-.52,.92),q.bump(h,.85,.014 if tipo!="terra" else .02))
    registra(m,"prima",q.mista(f,q.mista(pol,orig,velo),fg))
def segni(m,c,R0=.082):
    """stato 'lucida': meta' cofano opaca e piena di ragnatele, meta' a specchio; al centro c la pasta sotto il tampone"""
    t=m.node_tree;q=N(t);orig=STATI[m.name][1]["dopo"];P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];x,y,z=q.xyz(P);n1=rumore(t,9,3,.6,P).outputs[0];n2=rumore(t,55,3,.65,P).outputs[0]
    f=q.scalino(q.m("ADD",q.m("SUBTRACT",y,c[1]),q.m("MULTIPLY",q.m("SUBTRACT",n1,.5),.05)),-.004,.012);g=None
    for sc,se in((5.,0),(8.,3.3)):
        vo=t.nodes.new("ShaderNodeTexVoronoi");vo.inputs["Scale"].default_value=sc;mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Location"].default_value=(se,se,0);t.links.new(P,mp.inputs[0]);t.links.new(mp.outputs[0],vo.inputs["Vector"]);cb=t.nodes.new("ShaderNodeCombineXYZ");t.links.new(q.m("MULTIPLY",vo.outputs["Distance"],150.),cb.inputs[0]);r=rumore(t,1.,2,.7,cb.outputs[0]).outputs[0];e=q.m("MULTIPLY",q.scalino(r,.60,.72),q.scalino(n1,.30,.65));g=e if g is None else q.m("MAXIMUM",g,e)
    op=q.bsdf(tuple(v*1.5+.012 for v in BLU_),.42,None,Coat_Weight=1.,Coat_Roughness=.20,Metallic=.4);gr=q.bsdf((.34,.37,.42),.45);a=q.mista(f,orig,q.mista(q.m("MULTIPLY_ADD",g,.30,.035),op,gr))
    dx=q.m("SUBTRACT",x,c[0]);dy=q.m("SUBTRACT",y,c[1]);d=q.m("SQRT",q.m("ADD",q.m("MULTIPLY",dx,dx),q.m("MULTIPLY",dy,dy)));an=t.nodes.new("ShaderNodeCombineXYZ");t.links.new(q.m("MULTIPLY",d,160.),an.inputs[0]);t.links.new(q.m("MULTIPLY",q.m("ARCTAN2",dy,dx),1.6),an.inputs[1]);st=rumore(t,1.,3,.6,an.outputs[0]).outputs[0]
    k=q.m("MULTIPLY",q.m("SUBTRACT",1.,q.scalino(q.m("ADD",d,q.m("MULTIPLY",q.m("SUBTRACT",n1,.5),.05)),R0,R0+.055)),q.scalino(st,.42,.60));registra(m,"lucida",q.mista(q.m("MULTIPLY",k,.78),a,q.bsdf((.72,.74,.76),.38,q.bump(q.m("ADD",st,n2),.5,.002))))
# ------------------------------------------------------------------ scena
class Scena:
    def __init__(s):
        S=s.S=reset();cicli(S,864,1296,28,blur=False);c=S.cycles;c.use_light_tree=True;c.blur_glossy=0;c.adaptive_threshold=.045;c.sample_clamp_indirect=5
        k=bpy.data.cameras.new("c");s.cam=link(bpy.data.objects.new("c",k));S.camera=s.cam;k.clip_start=.01;k.clip_end=200;k.dof.aperture_blades=9;s.bg=mondo(S,None,.1,(.62,.72,.90));S.world.cycles.sampling_method="NONE"
        s.stanza();s.arredo();s.macchina();s.gocce=s.lucid=None
    def stanza(s):
        nb=liscio("pav_n",(.0085,.0090,.0105),.055,.25,.9);nb.node_tree.nodes["Principled BSDF"].inputs["IOR"].default_value=1.75;s.pav=nb
        mesh("pavimento",[(X0,Y0,0),(X1,Y0,0),(X1,Y1,0),(X0,Y1,0)],[(0,1,2,3)],nb)
        pn=liscio("pannello",(.013,.014,.0165),.16,.12,coat=.5);op=liscio("cielo_n",(.012,.013,.015),.65);ac=mat("canala",(.10,.10,.11),.28,1)
        o=box("soffitto",((X0+X1)/2,(Y0+Y1)/2,H+.1),(X1-X0,Y1-Y0,.2),op);o.visible_diffuse=False
        B=Costr("pareti");w=1.2
        for i in range(int((X1-X0)/w)+1):
            for y in(Y0-.06,Y1+.06): B.box((X0+w*(i+.5),y,H/2),(w-.012,.12,H),pn,rz=.012*(1 if i%2 else -1))
        for i in range(int((Y1-Y0)/w)+1):
            for x in(X0-.06,X1+.06): B.box((x,Y0+w*(i+.5),H/2),(.12,w-.012,H),pn,rz=.012*(1 if i%2 else -1))
        B.fine()
        s.zoc=spento(mat("zoccolo_l",(.5,.5,.5),.4,em=(.62,.80,1),es=0))
        for c,d in((((X0+X1)/2,Y1-.02,.03),(X1-X0,.02,.018)),((X0+.02,(Y0+Y1)/2,.03),(.02,Y1-Y0,.018))): box("zoc",c,d,s.zoc)
        # esagoni di luce: ogni lato un tubo con la sua canalina, giunto tondo agli angoli
        R=.98;s.lam=spento(mat("esagoni",(.60,.61,.62),.35,em=(.93,.965,1),es=0));T=Costr("esagoni");C=Costr("canaline");lati={};cx0,cy0=.35,-.75
        for a in range(-5,6):
            for b in range(-6,7):
                cx,cy=1.5*R*a,math.sqrt(3)*R*(b+a/2)
                if abs(cx)>5.2 or abs(cy)>4.6: continue
                for k in range(6):
                    p0,p1=[(cx0+cx+R*math.cos(math.radians(60*q)),cy0+cy+R*math.sin(math.radians(60*q))) for q in(k,k+1)];lati[tuple(sorted((tuple(round(v,2) for v in p0),tuple(round(v,2) for v in p1))))]=(p0,p1)
        for p0,p1 in lati.values():
            m=((p0[0]+p1[0])/2,(p0[1]+p1[1])/2);an=math.atan2(p1[1]-p0[1],p1[0]-p0[0]);l=math.hypot(p1[0]-p0[0],p1[1]-p0[1]);T.box((*m,ZE),(l*.955,.040,.022),s.lam,rz=an);C.box((*m,ZE+.032),(l,.058,.044),ac,rz=an)
        for p in {k for q in lati for k in q}: C.cil((*p,ZE-.012),(*p,ZE+.05),.034,ac,14)
        [C.cil((x,y,ZE+.05),(x,y,H),.004,ac,6) for x in(-4,-1.2,1.9,4.7) for y in(-4.2,-.75,2.7)];T.fine();C.fine()
        s.la=[(area("esa_l",(cx0+x,cy0+y,ZE-.08),0,(.93,.965,1),3.6,3.2,(cx0+x,cy0+y,0)),e) for x,y,e in((0,0,190),(3.6,0,150),(-3.6,0,150),(0,3.2,140),(0,-3.2,140))]
        s.lb=area("bordo",(-5.6,3.6,2.6),0,(.55,.74,1),.8,3.5,(0,0,.7));s.lk=area("fianco",(-2.6,-6.,1.35),0,(.95,.97,1),7,.5,(-2.6,-.9,.75),glo=True)
        # prima: giorno grigio da una porta alle spalle di chi guarda + un vecchio neon caldo in fondo
        s.gp=area("porta_g",(7.6,-7.2,2.3),0,(.80,.89,1),3.4,2.6,(.6,.0,.5),glo=True)
        s.neo=spento(mat("neon_v",(.55,.55,.52),.4,em=(1,.78,.48),es=0));box("neon_v",(-2.2,Y1-.16,2.72),(1.25,.05,.05),s.neo);box("neon_c",(-2.2,Y1-.09,2.72),(1.35,.08,.09),ac);s.gn=area("neon_l",(-2.2,Y1-.35,2.66),0,(1,.74,.44),1.2,.2,(-1.0,1.0,.6))
    def flacone(s,B,x,y,z,liq,h=.20,r=.036,spruzzo=True):
        ne=s.ne;B.giro([(0,0),(r*.92,0)]+chai([(r,.004),(r,h*.70),(r*.92,h*.82),(r*.38,h*.93),(r*.36,h)],2),liq,20,(x,y,z))
        if spruzzo: B.cil((x,y,z+h),(x,y,z+h+.028),.017,ne,14);B.box((x+.0,y-.018,z+h+.045),(.022,.080,.026),s.ros);B.box((x,y-.042,z+h+.018),(.012,.010,.045),s.ros,rx=.35);B.cil((x,y-.058,z+h+.047),(x,y-.072,z+h+.047),.009,ne,10)
        else: B.cil((x,y,z+h),(x,y,z+h+.030),.020,ne,18)
    def arredo(s):
        s.ne=mat("nero_p",(.012,.012,.013),.42);s.ros=mat("grilletto",(.020,.020,.022),.35,0,.4);al_=mat("acc_s",(.52,.53,.55),.26,1);an=liscio("mobile",(.030,.032,.036),.34,.1,coat=.3);gr=mat("maniglia",(.35,.36,.38),.25,1)
        liq=[mat(f"liq{i}",c,.12,0,1) for i,c in enumerate(((.36,.12,.010),(.012,.055,.17),(.10,.105,.11),(.012,.055,.17),(.42,.43,.43),(.36,.12,.010),(.016,.016,.018)))];s.fle=spento(mat("led_m",(.5,.5,.5),.4,em=(.80,.90,1),es=0));B=Costr("arredo");r=random.Random(8);y=Y1-.30
        # parete di fondo: basi con cassetti, piano d'acciaio, tre mensole piene di flaconi, strisce di luce
        for i in range(7):
            x=-5.5+i*.80;B.box((x,y,.47),(.785,.56,.80),an);[B.box((x,y-.286,.80-k*.255),(.765,.012,.243),an) for k in range(3)];[B.box((x,y-.300,.905-k*.255),(.62,.016,.012),gr) for k in range(3)]
        B.box((-3.1,y-.01,.895),(5.62,.61,.045),al_);B.box((-3.1,Y1-.02,1.30),(5.6,.03,.76),mat("alza",(.05,.052,.058),.22,.6))
        for z in(1.52,1.90,2.28):
            B.box((-3.1,Y1-.13,z),(5.6,.24,.022),an);B.box((-3.1,Y1-.235,z-.016),(5.5,.012,.010),s.fle);x=-5.8
            while x<-.4: k=r.choice((0,0,1,1,2,3,4,5,6));s.flacone(B,x,Y1-.14,z+.012,liq[k],r.uniform(.15,.215),r.uniform(.030,.040),r.random()<.62);x+=r.uniform(.088,.13) if r.random()<.88 else .30
        x=-5.6
        while x<-.7: s.flacone(B,x,Y1-.22+r.uniform(-.05,.05),.918,liq[r.randrange(7)],r.uniform(.18,.26),r.uniform(.036,.05));x+=r.choice((.12,.16,.45,.62))
        # parete di sinistra: portone sezionale scuro, avvolgitubo con lancia
        po=liscio("portone",(.034,.036,.041),.36,.1,coat=.2)
        for k in range(6): B.box((X0+.05,-1.2,.27+k*.52),(.06,4.2,.505),po);B.box((X0+.085,-1.2,.27+k*.52),(.012,4.0,.10),po)
        for yy in(-3.36,.96): B.box((X0+.06,yy,1.62),(.10,.09,3.24),gr)
        B.box((X0+.06,-1.2,3.22),(.10,4.4,.10),gr);cx,cy,cz=X0+.24,2.35,1.75;B.giro([(.05,-.10),(.21,-.10),(.21,-.085),(.10,-.08),(.10,.08),(.21,.085),(.21,.10),(.05,.10)],s.ne,36,(cx,cy,cz),"x");go=mat("tubo_g",(.50,.10,.02),.42)
        for i in range(5):
            for j in range(3): B.tubo([(cx-.062+i*.031,cy+(.112+.028*j)*math.cos(v),cz+(.112+.028*j)*math.sin(v)) for v in np.linspace(0,math.tau,33)],.0135,go,8)
        B.tubo(spl([(cx+.03,cy+.17,cz),(cx+.05,cy+.18,1.2),(cx+.06,cy+.30,.55),(cx+.02,cy+.62,.30),(cx,cy+.9,.75),(cx-.06,cy+.98,1.15)],40),.0135,go,8);B.cil((cx-.08,cy+.98,1.10),(cx-.08,cy+1.02,1.95),.013,al_,12);B.box((cx-.08,cy+.985,1.18),(.035,.05,.20),s.ne)
        # carrello a tre piani con lucidatrice e flaconi
        tx,ty=-3.4,2.55
        for z in(.16,.52,.88): B.box((tx,ty,z),(.80,.46,.022),an);[B.box((tx,ty+e*.225,z+.030),(.80,.010,.045),an) for e in(-1,1)];[B.box((tx+e*.395,ty,z+.030),(.010,.46,.045),an) for e in(-1,1)]
        for a in(-.385,.385):
            for b in(-.215,.215): B.cil((tx+a,ty+b,.07),(tx+a,ty+b,.96),.012,gr,10);B.cil((tx+a,ty+b-.013,.045),(tx+a,ty+b+.013,.045),.045,s.ne,18)
        for i in range(9): s.flacone(B,tx-.32+.08*i,ty+r.uniform(-.12,.14),(.532,.892)[i%2],liq[r.randrange(7)],r.uniform(.16,.23))
        B.fine()
        # solo nel "prima": secchio con l'acqua sporca e la spazzola
        s.solo_prima=[];B=Costr("secchio_t");se=mat("secchio",(.030,.032,.036),.45);sx,sy=2.35,1.75;B.giro(chai([(0,.006),(.118,.006),(.122,.02),(.150,.31),(.160,.315),(.160,.33),(.147,.33),(.143,.31),(.118,.03)],1),se,40,(sx,sy,0));B.cil((sx,sy,.235),(sx,sy,.238),.137,mat("acqua_s",(.060,.036,.020),.10,0,1),36);B.cil((sx+.02,sy,.20),(sx+.12,sy+.10,.52),.014,s.ros,12);s.solo_prima.append(B.fine());fango(se,"auto")
    def modello_lucidatrice(s,n):
        """lucidatrice rotativa: tampone sotto a z=0, asse Z; corpo lungo -X"""
        P=vuoto(n,(0,0,0));g=AU.plastica("luc_corpo",(.028,.030,.034),.36);go=mat("luc_gomma",(.012,.012,.013),.62);te=mat("luc_testa",(.56,.57,.59),.24,1);ac=mat("luc_acc",(.55,.14,.012),.32,0,.5);sp=mat("luc_spugna",(.80,.24,.018),.95);t=sp.node_tree;q=N(t);C=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];v=t.nodes.new("ShaderNodeTexVoronoi");v.inputs["Scale"].default_value=620;t.links.new(C,v.inputs["Vector"]);b=t.nodes["Principled BSDF"];t.links.new(q.bump(v.outputs["Distance"],.9,.0016),b.inputs["Normal"]);t.links.new(q.col(q.scalino(v.outputs["Distance"],.15,.55),(.30,.065,.004),(.86,.30,.03)),b.inputs["Base Color"])
        B=Costr(n+"_c");B.giro(chai([(0,.0),(.040,.0),(.072,.0),(.0775,.006),(.0775,.022),(.074,.030),(.066,.031)],2),sp,80);B.giro(chai([(0,.031),(.066,.031),(.0665,.036),(.060,.041),(.030,.044),(.016,.048),(.0155,.066)],2),go,64);B.cil((0,0,.044),(0,0,.070),.0145,te,32)
        B.giro(chai([(.0,.064),(.030,.064),(.034,.068),(.036,.085),(.0405,.100),(.0415,.135),(.036,.150),(.020,.156),(0,.157)],2),te,64)
        B.giro(chai([(0,.010),(.026,.008),(.036,-.012),(.038,-.045)],2),te,56,(0,0,.116),"x");B.giro([(.0385,-.044),(.0415,-.046),(.0415,-.056),(.0395,-.058)],ac,56,(0,0,.116),"x")
        B.giro(chai([(.0395,-.057),(.0405,-.075),(.0400,-.130),(.0375,-.165),(.0300,-.195),(.0275,-.230),(.0290,-.290),(.0325,-.325),(.0320,-.350),(.022,-.360),(0,-.361)],3),g,64,(0,0,.116),"x")
        for k in range(18):
            a=math.tau*k/18;[B.box((x,.0402*math.cos(a),.116+.0402*math.sin(a)),(.026,.0030,.0026),go,rx=a) for x in(-.085,-.120)]
        B.box((-.255,0,.0860),(.075,.020,.012),go);B.giro([(.0282,-.236),(.0300,-.238),(.0300,-.284),(.0292,-.286)],go,48,(0,0,.116),"x");B.cil((-.165,-.036,.130),(-.165,-.0395,.130),.0095,ac,24)
        L=spl([(-.012,-.040,.118),(.002,-.072,.150),(.010,-.060,.196),(.012,0,.212),(.010,.060,.196),(.002,.072,.150),(-.012,.040,.118)],42);B.tubo(L,.0068,te,12);B.tubo(L[9:34],.0125,go,16);[B.cil((-.012,e*.036,.118),(-.012,e*.050,.118),.013,go,20) for e in(-1,1)]
        B.cil((-.358,0,.116),(-.405,0,.112),.0090,go,16,r2=.0055);B.tubo(spl([(-.40,0,.112),(-.50,.01,.105),(-.62,.05,.09),(-.78,.16,.08)],40),.0048,go,10);figlio(B.fine(),P);return P
    def macchina(s):
        P,D=carro("sl",BLU_,(0,0,0),0,sterza=.32);s.P,s.D=P,D;T=D["tav"];bpy.context.view_layer.update();tc=mat("targa_cieca",(.010,.010,.011),.30,0,.5)
        for o in list(bpy.data.objects):      # targa cieca, niente scritte
            if "_targa" in o.name and o.type!="EMPTY":
                if any(k in o.name for k in("_cor","_fondo")): o.data.materials.clear();o.data.materials.append(tc)
                else: bpy.data.objects.remove(o,do_unlink=True)
        for l in T.ver.node_tree.links:      # riflessi netti: quasi niente buccia d'arancia
            if l.to_socket.name=="Coat Normal": l.from_node.inputs["Strength"].default_value=.008
            if l.to_socket.name=="Coat Roughness": l.from_node.color_ramp.elements[0].color=(.003,)*3+(1,);l.from_node.color_ramp.elements[1].color=(.012,)*3+(1,)
        s.ruote=sorted({round(D["punti"][k][0],2) for k in("ruota_ad","ruota_pd")});print("line ruote",D["punti"],flush=True);vis=set();s.pezzi=[]
        for o in D["ob"]:
            try: n=o.name
            except ReferenceError: continue
            s.pezzi.append(n)
            for k in getattr(o,"material_slots",[]):
                m=k.material
                if m and m.name not in vis and not any(v in m.name for v in("_pelle","_interni","_anello","_lente","_specchio")): vis.add(m.name);fango(m,"ruota" if any(v in m.name for v in("_gomma","_cerchio","_disco","_pinza")) else "vetro" if m.name.endswith(("_vetro","_vetro_post")) else "auto",s.ruote)
        fango(tc,"auto",s.ruote);fango(s.pav,"terra");s.ver=T.ver
    # ---- punto sul cofano: posizione e normale della vernice (raggio dall'alto)
    def tocca(s,x,y):
        dg=bpy.context.evaluated_depsgraph_get();ok,l,n,i,o,_=s.S.ray_cast(dg,Vector((x,y,1.7)),Vector((0,0,-1)))
        if not ok or not o.material_slots: return None
        ev=o.evaluated_get(dg);mt=o.material_slots[min(ev.data.polygons[i].material_index,len(o.material_slots)-1)].material
        return (l.copy(),n.copy() if n.z>0 else -n) if mt and mt.name==s.ver.name else None
    def cerca(s,x,y):
        """il punto di vernice piana piu' vicino a (x,y)"""
        for d in np.linspace(0,.4,12):
            for a in np.linspace(0,math.tau,9)[:-1]:
                T=s.tocca(x+d*math.cos(a),y+d*math.sin(a))
                if T: return T
        print("line cofano non trovato",x,y,flush=True);return Vector((x,y,.85)),Vector((0,0,1))
    def fai_gocce(s,c,R=(.20,.26),n=3600,seme=3):
        """gocce vere sulla vernice protetta: calotte alte (angolo di contatto ~105 gradi), grandi e piccole, senza toccarsi"""
        if s.gocce: return
        ac=bpy.data.materials.new("acqua");ac.use_nodes=True;t=ac.node_tree;t.nodes.clear();q=N(t);o=t.nodes.new("ShaderNodeOutputMaterial");g=t.nodes.new("ShaderNodeBsdfGlass");g.inputs["IOR"].default_value=1.333;g.inputs["Roughness"].default_value=0;tr=t.nodes.new("ShaderNodeBsdfTransparent");lp=t.nodes.new("ShaderNodeLightPath");t.links.new(q.mista(q.m("MAXIMUM",lp.outputs["Is Shadow Ray"],lp.outputs["Is Diffuse Ray"]),g.outputs[0],tr.outputs[0]),o.inputs[0])
        rg=np.random.default_rng(seme);M=[]
        for j in range(7):
            b=sfera(f"goccia{j}",(0,0,-40),1,ac,56);V=np.array([v.co for v in b.data.vertices]);a=np.arctan2(V[:,1],V[:,0]);k=1+sum(rg.uniform(-.055,.055)*np.cos(m_*a+rg.uniform(0,6)) for m_ in(2,3,4));V[:,:2]*=k[:,None];V[:,2]=np.where(V[:,2]>0,V[:,2]*(1-.10*V[:,2]),V[:,2]);b.data.vertices.foreach_set("co",V.astype(np.float32).ravel());b.data.update();M.append(b.data);b.hide_render=True
        G={};L=[];cel=.016;s.gocce=[];rr=np.sort(np.concatenate([rg.uniform(.0042,.0072,70),rg.uniform(.0022,.0042,420),rg.uniform(.0009,.0022,1700),rg.uniform(.0004,.0009,n-2190)]))[::-1]
        for r in rr:
            for _ in range(12):
                x,y=c[0]+rg.uniform(-R[0],R[0]),c[1]+rg.uniform(-R[1],R[1]);i,j=int(x//cel),int(y//cel)
                if all((x-a)**2+(y-b)**2>((r+q_)*1.10)**2 for di in(-1,0,1) for dj in(-1,0,1) for a,b,q_ in G.get((i+di,j+dj),())): break
            else: continue
            T=s.tocca(x,y)
            if T: G.setdefault((i,j),[]).append((x,y,r));L.append((T,r))
        for (l,nn),r in L:
            o=link(bpy.data.objects.new("goccia_i",M[rg.integers(7)]));h=.78-.24*ss((r-.001)/.005);o.scale=(r,r,r*h);o.rotation_mode="QUATERNION";o.rotation_quaternion=nn.to_track_quat("Z","Y")@Quaternion((0,0,1),rg.uniform(0,6.28));o.location=l+nn*r*h*.26;s.gocce.append(o)
        print("line gocce",len(L),flush=True)
    def tonde(s):
        """ruota anteriore destra senza spigoli da modello leggero: vertici uniti, spigoli vivi tenuti, suddivisione vera"""
        import bmesh
        w=Vector(s.D["punti"]["ruota_ad"])
        for n in s.pezzi:
            o=bpy.data.objects.get(n)
            if not o or o.type!="MESH" or not n.startswith("Wheel") or (o.matrix_world@(sum((Vector(c) for c in o.bound_box),Vector())/8)-w).length>.35 or o.modifiers: continue
            o.data=o.data.copy();bm=bmesh.new();bm.from_mesh(o.data);bmesh.ops.remove_doubles(bm,verts=bm.verts,dist=2e-5);bmesh.ops.join_triangles(bm,faces=bm.faces,angle_face_threshold=.12,angle_shape_threshold=.7,cmp_materials=True);k=bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
            for e in bm.edges:
                v=len(e.link_faces)!=2 or e.calc_face_angle(0)>.61;e.smooth=not v;e[k]=1. if v else 0.
            for f in bm.faces: f.smooth=True
            bm.to_mesh(o.data);bm.free();a=o.data.attributes.get("custom_normal")
            if a: o.data.attributes.remove(a)
            m=o.modifiers.new("tondo","SUBSURF");m.levels=m.render_levels=2;print("line tonda",n,len(o.data.polygons),flush=True)
    # ---- viste
    def luci(s,q):
        d=q!="prima";forza(s.lam,8.5 if d else 0.);[setattr(l.data,"energy",e*dict(gocce=.14,lucida=.45).get(q,.85) if d else 0) for l,e in s.la];s.lb.data.energy=170 if d else 0;s.lk.data.energy=(25 if q=="gocce" else 65) if d else 0;s.lk.hide_render=not d
        s.gp.data.energy=0 if d else 880;s.gp.hide_render=d;s.gn.data.energy=0 if d else 75;s.gn.hide_render=d;forza(s.neo,0 if d else 5);forza(s.zoc,2.6 if d else 0);forza(s.fle,5 if d else 0);s.bg.inputs[1].default_value=.12 if d else .15
        s.D["accendi"](0,anello=.05 if d else 0,stop=0);[setattr(o,"hide_render",d) for o in s.solo_prima];stato("dopo" if q in("dopo","gocce") else q)
    def vista(s,v):
        """mette camera, luci e stato; ritorna (larghezza, altezza, esposizione)"""
        c=s.S.cycles;c.transmission_bounces=2;c.max_bounces=4;s.D["sterza"](.32);[setattr(o,"hide_render",v!="d1") for o in s.gocce or []]
        if s.lucid: s.lucid.children[0].hide_render=v!="d3"
        if v in("prima","dopo","prof"): s.luci("prima" if v=="prima" else "dopo");mira(s.cam,(6.55,-4.35,1.04),(.33,.30,1.15),35,8,(1.9,-.8,.7));return 864,1296,.35 if v=="prima" else .1
        if v in("prima_l","dopo_l","prof_l"): s.luci("prima" if v=="prima_l" else "dopo");mira(s.cam,(5.65,-4.35,1.12),(.02,.0,.98),36,7,(1.9,-.8,.7));return 1440,900,.35 if v=="prima_l" else .1
        if v=="d1":
            T=s.cerca(1.62,-.36)[0];s.fai_gocce(T);s.luci("gocce");c.transmission_bounces=8;c.max_bounces=10;c.transparent_max_bounces=16;mira(s.cam,T+Vector((.36,-.185,.150)),T+Vector((-.02,.012,.012)),80,15,T+Vector((.035,-.015,.002)),2);return 864,1080,.1
        if v=="d2": s.luci("dopo");s.D["sterza"](-.30);w=s.D["punti"]["ruota_ad"];s.tonde();mira(s.cam,(w[0]+.52,w[1]-1.06,.43),(w[0]+.045,w[1]-.02,.345),70,4.5,(w[0]+.06,w[1]-.10,.35),-3);return 864,1080,.15
        if v=="d3":
            if not s.lucid:
                l,n=s.cerca(1.45,-.34);s.lucid=s.modello_lucidatrice("PL1");q1=n.to_track_quat("Z","Y");e=q1@Vector((1,0,0));d=(-.25,.97);s.lucid.rotation_mode="QUATERNION";s.lucid.rotation_quaternion=q1@Quaternion((0,0,1),math.atan2(-d[1],-d[0])-math.atan2(e.y,e.x));s.lucid.location=l+n*.0005;segni(s.ver,l);s.T3=l
            T=s.T3;s.luci("lucida");mira(s.cam,T+Vector((.62,-.42,.30)),T+Vector((-.035,.05,.055)),58,6.3,T+Vector((.03,-.04,.05)));return 864,1080,.1
# ------------------------------------------------------------------ resa
def webp(im,f,tetto,q=82):
    while True:
        im.save(f,"WEBP",quality=q,method=6)
        if os.path.getsize(f)<=tetto*1000 or q<50: break
        q-=4
    print("WEBP",f,os.path.getsize(f)//1000,"KB q",q,flush=True)
def profondita(s,w,h,W,out,png):
    S=s.S;c=S.cycles;m=bpy.data.materials.new("zeta");m.use_nodes=True;t=m.node_tree;t.nodes.clear();a=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");cd=t.nodes.new("ShaderNodeCameraData");t.links.new(cd.outputs["View Z Depth"],e.inputs[0]);t.links.new(e.outputs[0],a.inputs[0])
    vl=S.view_layers[0];vl.material_override=m;c.samples=4;c.use_denoising=False;c.use_adaptive_sampling=False;s.cam.data.dof.use_dof=False;S.render.resolution_x=W;S.render.resolution_y=round(W*h/w);f=S.render.filepath=f"/dev/shm/detz_{os.getpid()}.exr";bpy.ops.render.render(write_still=True)
    im=bpy.data.images.load(f);im.colorspace_settings.name="Non-Color";a_,b_=im.size;z=np.empty(a_*b_*4,np.float32);im.pixels.foreach_get(z);bpy.data.images.remove(im);os.remove(f);z=z.reshape(b_,a_,4)[::-1,:,0]
    vl.material_override=None;c.use_denoising=True;c.use_adaptive_sampling=True;d=1/np.maximum(z,.3);a_,b_=np.percentile(d,1),np.percentile(d,99.7);im=Image.fromarray((np.clip((d-a_)/(b_-a_),0,1)*255+.5).astype(np.uint8));im.save(png);webp(im.convert("RGB"),out,80,88)
if __name__=="__main__":
    VI=ARG[0].split(",");K=float(ARG[1]) if len(ARG)>1 else 1.;SP=int(ARG[2]) if len(ARG)>2 else 28;WEB=ARG[3] if len(ARG)>3 else QUI+"/web/m/detailing";RES=WEB if len(ARG)>3 else QUI+"/resa/detailing";os.makedirs(RES,exist_ok=True);os.makedirs(WEB,exist_ok=True)
    T0=time.time();s=Scena();S=s.S;print("SCENA %.0f s"%(time.time()-T0),flush=True)
    for v in VI:
        png=f"{RES}/{v}.png";out=f"{WEB}/{v}.webp"
        if os.environ.get("TIENI")=="1" and os.path.exists(out): continue
        w,h,ex=s.vista(v);bpy.context.view_layer.update()
        if v.startswith("prof"): profondita(s,w,h,960 if v=="prof_l" else 540,out,png);continue
        S.render.resolution_x=round(w*K);S.render.resolution_y=round(h*K);S.cycles.samples=SP;S.cycles.seed=7;t=time.time();S.render.filepath=f"/dev/shm/det_{os.getpid()}.exr";bpy.ops.render.render(write_still=True);im=sviluppa(S.render.filepath,esp=ex,bloom=.07 if v[:5]!="prima" else .04,sat=1.12,contr=1.13,grana=.004,vign=.20);os.remove(S.render.filepath);im=im.convert("RGB");im.save(png);webp(im,out,160 if v[0]=="d" and v[1:].isdigit() else 230);print("FATTO",v,"%.0f s"%(time.time()-t),flush=True)
