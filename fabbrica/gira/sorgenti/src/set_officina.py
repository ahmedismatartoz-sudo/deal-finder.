"""set_officina.py · officina premium (agente OFFICINA): resina lucida, neon in fila, ponte, Audi Q7 rotta davvero, banco col monitor, corsia dei ricambi.
Off(w,h,sp,zona="auto"|"banco")   auto = ponte + Q7 + telefono sul braccetto (s12) · banco = monitor, corsia tra due scaffali, telefono sul legno (s13)
Assi: auto in (0,0) muso +X, fiancata destra (y negativa) verso la telecamera. Parete dei banchi x=-6.7.
s.neon_k(t)->elenco 0..1 per tubo · s.schermi · s.punti (posti utili) · s.scelta(quanto,verde) accende la scatola"""
from set_scrivania import *
from set_auto import *
from set_auto import _vm
from mondo import *
from mathutils import noise as NZ
TXO=os.path.dirname(os.path.abspath(__file__))+"/tex_officina"
# ------------------------------------------------------------------ materiali
def laccato(n,col,r=.30,coat=.55,var=.18):
    """vernice a polvere su lamiera: tono e lucido appena irregolari"""
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];f=rumore(t,2.3,3,.6,g).outputs[0];r0=rampa(t,f,[(.3,tuple(c*(1-var) for c in col)),(.7,tuple(min(1,c*(1+var)) for c in col))]);t.links.new(r0.outputs[0],b.inputs["Base Color"]);t.links.new(_mat(t,"MULTIPLY_ADD",f,.16,r-.08,cl_=True),b.inputs["Roughness"]);b.inputs["Coat Weight"].default_value=coat;b.inputs["Coat Roughness"].default_value=.06;return m
def resina(n,col=(.0165,.0180,.0205)):
    """pavimento in resina: quasi specchio, onda leggerissima, tono che cambia piano"""
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];f=rumore(t,.5,4,.62,g).outputs[0];k=rumore(t,3.4,3,.6,g).outputs[0]
    r0=rampa(t,f,[(.30,tuple(c*.72 for c in col)),(.72,tuple(c*1.35 for c in col))]);t.links.new(r0.outputs[0],b.inputs["Base Color"]);t.links.new(_mat(t,"MULTIPLY_ADD",f,.11,_mat(t,"MULTIPLY_ADD",k,.06,-.035),cl_=True),b.inputs["Roughness"])
    w=rumore(t,1.6,2,.5,g);bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.05;bu.inputs["Distance"].default_value=.010;t.links.new(w.outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);b.inputs["IOR"].default_value=1.62;return m
def noce():
    leg,t,b=nodi("noce_o");g=t.nodes.new("ShaderNodeNewGeometry");mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(9,9,.7);t.links.new(g.outputs["Position"],mp.inputs[0]);f=rumore(t,3,4,.65,mp.outputs[0]);r0=rampa(t,f.outputs[0],[(.3,(.035,.017,.009)),(.7,(.13,.066,.033))]);t.links.new(r0.outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.42;return leg
def forata():
    """lamiera forata antracite, passo 38 mm"""
    m,t,b=nodi("forata");g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];sx=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g,sx.inputs[0]);k=[_mat(t,"POWER",_mat(t,"SUBTRACT",_mat(t,"FRACT",_mat(t,"MULTIPLY",q,1/.038)),.5),2.) for q in(sx.outputs[1],sx.outputs[2])];d=_mat(t,"SQRT",_mat(t,"ADD",*k));h=_mat(t,"LESS_THAN",d,.15);c=_mix(t,"MIX",h,(.040,.043,.050),(.0015,.0015,.0015));t.links.new(c,b.inputs["Base Color"]);t.links.new(_mat(t,"MULTIPLY_ADD",h,.5,.36),b.inputs["Roughness"]);b.inputs["Metallic"].default_value=.35
    bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.6;bu.inputs["Distance"].default_value=.002;t.links.new(_mat(t,"SMOOTHSTEP" if False else "MULTIPLY",_mat(t,"SUBTRACT",d,.11,cl_=True),12.,cl_=True),bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def buio_s(o,ombra=False):
    """luce solo da vedere: non rumoreggia nella luce diffusa"""
    o.visible_diffuse=False
    if not ombra: o.visible_shadow=False
    return o
def sfarfallio(u):
    """accensione di un neon: due lampi, poi pieno"""
    return 0. if u<0 else .85 if u<.035 else .10 if u<.075 else 1. if u<.12 else .30 if u<.15 else .8 if u<.20 else 1.
def estruso(B,pts,sp,m,M):
    """sagoma piana (a,b) spessa sp nel piano locale YZ, M = matrice"""
    n=len(pts);vs=[M@Vector((x,a,b)) for x in(-sp/2,sp/2) for a,b in pts];B.facce(vs,[tuple(range(n))[::-1],tuple(range(n,2*n))]+[(i,(i+1)%n,n+(i+1)%n,n+i) for i in range(n)],m)
def testo_in(B,txt,mis,m,f,peso=700):
    """scritta stampata dentro la mesh: f(xt,yt) -> punto"""
    c=bpy.data.curves.new("tmp_t","FONT");pf=f"{A}/inter{peso}.ttf";c.body=txt;c.font=bpy.data.fonts.load(pf,check_existing=True);c.size=mis;c.align_x="LEFT";c.align_y="BOTTOM_BASELINE";c.space_character=.98;c.resolution_u=3;o=link(bpy.data.objects.new("tmp_t",c));bpy.context.view_layer.update();me=o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh();V_=[f(v.co.x,v.co.y) for v in me.vertices];F_=[tuple(q.vertices) for q in me.polygons]
    if V_: B.facce(V_,F_,m)
    bpy.data.objects.remove(o,do_unlink=True);bpy.data.curves.remove(c)
def chiave_v(B,c,l,m,rot=0):
    """chiave combinata vera: forchetta in alto, anello in basso, gambo rastremato"""
    R=l*.105;M=Matrix.Translation(c)@Matrix.Rotation(rot,4,"X");top=l/2-R;P=[]
    for i in range(23): a=math.radians(90+15+38-(-1)*0)+math.radians(284)*i/22;P.append((R*math.cos(a),top+R*math.sin(a)))
    s=R*.56;ang=math.radians(105);dx,dy=math.cos(ang),math.sin(ang);px_,py=-dy,dx;P+=[(dx*-R*.10-px_*s+0,top+dy*-R*.10-py*s),(dx*-R*.38,top-dy*R*.38),(dx*-R*.10+px_*s,top+dy*-R*.10+py*s)];estruso(B,P,l*.034,m,M)
    g=l*.052;estruso(B,[(-g*1.25,top-R*.86),(-g*.8,0),(-g*1.2,-top+R*.72),(g*1.2,-top+R*.72),(g*.8,0),(g*1.25,top-R*.86)],l*.024,m,M)
    c2=M@Vector((0,0,-top));r=R*.92;B.giro([(r*.60,-l*.020),(r,-l*.020),(r*1.04,0),(r,l*.020),(r*.60,l*.020),(r*.56,0),(r*.60,-l*.020)],m,20,c2,"x")
# ------------------------------------------------------------------ urto sull'Audi
UX=Vector((.595,-.804,0));QX=np.array([.804,.595,0.])          # verso il telefono · asse orizzontale visto dal telefono
URTI=[((2.255,-.850,.640),(.33,.30,.255),(-.70,.71,-.02),.092,1.),((1.965,-.985,.765),(.36,.20,.135),(-.05,1.,-.10),.034,.7),((2.215,-.80,.885),(.20,.20,.10),(-.70,.68,-.18),.026,.4)]
def _campo(Q):
    """spostamento in metri: conca con cresta spezzata e pieghe della lamiera"""
    d=np.zeros_like(Q);a=Q@QX;z=Q[:,2]
    for c,R,di,am,gr in URTI:
        r=np.sqrt((((Q-np.array(c))/np.array(R))**2).sum(1));k=np.clip(1-r,0,1);k=k*k*(3-2*k);o=np.exp(-((r-1.02)/.16)**2)*.10
        w=a*21+2.1*np.sin(z*17+1.3)+1.2*np.sin(z*39);v=z*26+1.7*np.sin(a*15+.6);pieghe=(np.abs(np.sin(w))-.6)*.20+(np.abs(np.sin(v+.7*np.sin(w*.5)))-.6)*.17
        d+=((k*(1+gr*pieghe*np.clip(1.6*(1-k)+.35,0,1))-o*gr)*am)[:,None]*np.array(di)
    return d
def _nella_zona(p,m=1.12): return any(sum(((p[i]-c[i])/R[i])**2 for i in range(3))<m*m for c,R,*_ in URTI)
def ammacca(ob,giri=2):
    """infittisce la rete dove serve, sposta i vertici e ricalcola le normali con la derivata esatta della conca"""
    for o in ob:
        if o.type!="MESH" or o.name.startswith(("Wheel","Brake","Interior","Steering")): continue
        M=o.matrix_world.copy();me=o.data;n=len(me.vertices);co=np.empty(n*3,np.float32);me.vertices.foreach_get("co",co);W=co.reshape(-1,3)@np.array(M)[:3,:3].T+np.array(M)[:3,3]
        if np.abs(_campo(W)).max()<2e-4: continue
        if me.users>1: me=o.data=me.copy()
        N=np.empty(len(me.loops)*3,np.float32);me.corner_normals.foreach_get("vector",N);a=me.attributes.new("nn","FLOAT_VECTOR","CORNER");a.data.foreach_set("vector",N)
        if o.name.startswith("Body") and giri:
            bm=bmesh.new();bm.from_mesh(me)
            for g in range(giri):
                z={v for v in bm.verts if _nella_zona(M@v.co)};es=[e for e in bm.edges if e.verts[0] in z and e.verts[1] in z and e.calc_length()>.012];bmesh.ops.subdivide_edges(bm,edges=es,cuts=1,use_grid_fill=True)
            bm.to_mesh(me);bm.free()
        n=len(me.vertices);co=np.empty(n*3,np.float32);me.vertices.foreach_get("co",co);R=np.array(M)[:3,:3];W=(co.reshape(-1,3)@R.T+np.array(M)[:3,3]).astype(float);d=_campo(W);h=.0015;J=np.stack([(_campo(W+np.eye(3)[i]*h)-_campo(W-np.eye(3)[i]*h))/(2*h) for i in range(3)],2)+np.eye(3)[None]   # J[n,riga,colonna]
        Ri=np.linalg.inv(R);nv=(W+d-np.array(M)[:3,3])@Ri.T;me.vertices.foreach_set("co",nv.astype(np.float32).ravel());L=len(me.loops);li=np.empty(L,np.int32);me.loops.foreach_get("vertex_index",li);N=np.empty(L*3,np.float32);me.attributes["nn"].data.foreach_get("vector",N);Nw=N.reshape(-1,3)@Ri   # normali: inversa trasposta
        JT=np.linalg.inv(J).transpose(0,2,1);Nw=np.einsum("nij,nj->ni",JT[li],Nw);Nl=Nw@R;Nl/=np.linalg.norm(Nl,axis=1)[:,None]+1e-12;me.attributes.remove(me.attributes["nn"]);me.polygons.foreach_set("use_smooth",[True]*len(me.polygons));me.update();me.normals_split_custom_set([tuple(v) for v in Nl])
def _devia(t,b,nome,f):
    """mette f(valore di prima) davanti a un ingresso del materiale"""
    i=b.inputs[nome];x=i.links[0].from_socket if i.links else (tuple(i.default_value)[:3] if nome=="Base Color" else i.default_value);t.links.new(f(x),i)
def rovina(m):
    """graffi, vernice saltata e crepe sopra la vernice vera (disegno visto dal telefono)"""
    t=m.node_tree;b=t.nodes["Principled BSDF"];sx=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(t.nodes.new("ShaderNodeNewGeometry").outputs["Position"],sx.inputs[0]);q=_mat(t,"ADD",_mat(t,"MULTIPLY",sx.outputs[0],.804),_mat(t,"MULTIPLY",sx.outputs[1],.595));cb=t.nodes.new("ShaderNodeCombineXYZ");t.links.new(_mat(t,"MULTIPLY",_mat(t,"SUBTRACT",q,.70),1/1.2),cb.inputs[0]);t.links.new(_mat(t,"MULTIPLY",_mat(t,"SUBTRACT",sx.outputs[2],.30),1/.9),cb.inputs[1])
    i=t.nodes.new("ShaderNodeTexImage");i.image=bpy.data.images.load(TXO+"/danno_q7.png",check_existing=True);i.image.colorspace_settings.name="Non-Color";i.extension="CLIP";i.interpolation="Linear";t.links.new(cb.outputs[0],i.inputs[0]);s=t.nodes.new("ShaderNodeSeparateColor");t.links.new(i.outputs[0],s.inputs[0]);lato=_mat(t,"LESS_THAN",sx.outputs[1],-.33);a,c,o=[_mat(t,"MULTIPLY",k,lato) for k in s.outputs[:3]];ac=_mat(t,"ADD",a,c,cl_=True)
    _devia(t,b,"Base Color",lambda x:_mix(t,"MIX",c,_mix(t,"MIX",a,x,(.60,.61,.63)),(.005,.005,.006)));_devia(t,b,"Metallic",lambda x:_mat(t,"MULTIPLY",_mat(t,"SUBTRACT",1.,ac,cl_=True),x));_devia(t,b,"Roughness",lambda x:_mat(t,"ADD",x,_mat(t,"MULTIPLY",_mat(t,"MAXIMUM",o,ac),.34),cl_=True));_devia(t,b,"Coat Weight",lambda x:_mat(t,"SUBTRACT",1.,_mat(t,"ADD",ac,_mat(t,"MULTIPLY",o,.35)),cl_=True));_devia(t,b,"Coat Roughness",lambda x:_mat(t,"ADD",x,_mat(t,"MULTIPLY",o,.22),cl_=True))
    bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.9;bu.inputs["Distance"].default_value=.0022;bu.invert=True;t.links.new(_mat(t,"MAXIMUM",_mat(t,"MULTIPLY",a,.5),c),bu.inputs["Height"])
    if b.inputs["Coat Normal"].links: t.links.new(b.inputs["Coat Normal"].links[0].from_socket,bu.inputs["Normal"])
    t.links.new(bu.outputs[0],b.inputs["Coat Normal"]);return m
def vetro_rotto(n,colpo,fitto=5.2):
    """lente incrinata: schegge a raggiera dal punto d'urto, ognuna girata per conto suo, orli bianchi, pezzi mancanti"""
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();out=t.nodes.new("ShaderNodeOutputMaterial");g=t.nodes.new("ShaderNodeNewGeometry");vm=lambda op,a,b=None,sc=None:_vm(t,op,a,b,sc);v=vm("SUBTRACT",g.outputs["Position"],tuple(colpo));ln=t.nodes.new("ShaderNodeVectorMath");ln.operation="LENGTH";t.links.new(v,ln.inputs[0]);r=ln.outputs["Value"];w=vm("SCALE",v,None,_mat(t,"POWER",_mat(t,"ADD",r,.012),-.52))
    vo=[]
    for fe in("DISTANCE_TO_EDGE","F1"): q=t.nodes.new("ShaderNodeTexVoronoi");q.feature=fe;q.inputs["Scale"].default_value=fitto;t.links.new(w,q.inputs["Vector"]);vo.append(q)
    orlo=_mat(t,"LESS_THAN",vo[0].outputs["Distance"],_mat(t,"MULTIPLY_ADD",r,-.018,.0125,cl_=True));vicino=_mat(t,"SUBTRACT",1.,_mat(t,"DIVIDE",r,.34),cl_=True);orlo=_mat(t,"MULTIPLY",orlo,_mat(t,"GREATER_THAN",vicino,.05));sc=t.nodes.new("ShaderNodeSeparateColor");t.links.new(vo[1].outputs["Color"],sc.inputs[0]);buco=_mat(t,"MULTIPLY",_mat(t,"GREATER_THAN",sc.outputs[0],.62),_mat(t,"LESS_THAN",r,.105))
    nb=vm("NORMALIZE",vm("ADD",g.outputs["Normal"],vm("SCALE",vm("SUBTRACT",vo[1].outputs["Color"],(.5,.5,.5)),None,_mat(t,"MULTIPLY",vicino,.42))));tr=t.nodes.new("ShaderNodeBsdfTransparent");tr.inputs[0].default_value=(.93,.96,1,1);gl=t.nodes.new("ShaderNodeBsdfGlossy");gl.inputs["Roughness"].default_value=.01;t.links.new(nb,gl.inputs["Normal"]);fr=t.nodes.new("ShaderNodeFresnel");fr.inputs[0].default_value=1.5;t.links.new(nb,fr.inputs["Normal"]);mx=t.nodes.new("ShaderNodeMixShader");t.links.new(_mat(t,"MULTIPLY_ADD",fr.outputs[0],1.6,_mat(t,"MULTIPLY",vicino,.05),cl_=True),mx.inputs[0]);t.links.new(tr.outputs[0],mx.inputs[1]);t.links.new(gl.outputs[0],mx.inputs[2])
    df=t.nodes.new("ShaderNodeBsdfDiffuse");df.inputs[0].default_value=(.42,.47,.52,1);g2=t.nodes.new("ShaderNodeBsdfGlossy");g2.inputs["Roughness"].default_value=.25;m3=t.nodes.new("ShaderNodeMixShader");m3.inputs[0].default_value=.35;t.links.new(df.outputs[0],m3.inputs[1]);t.links.new(g2.outputs[0],m3.inputs[2]);m2=t.nodes.new("ShaderNodeMixShader");t.links.new(orlo,m2.inputs[0]);t.links.new(mx.outputs[0],m2.inputs[1]);t.links.new(m3.outputs[0],m2.inputs[2]);m4=t.nodes.new("ShaderNodeMixShader");t.links.new(buco,m4.inputs[0]);t.links.new(m2.outputs[0],m4.inputs[1]);t2=t.nodes.new("ShaderNodeBsdfTransparent");t.links.new(t2.outputs[0],m4.inputs[2]);t.links.new(m4.outputs[0],out.inputs[0]);return m
# ------------------------------------------------------------------ officina
class Off(Scatto):
    x0,x1,y0,y1,H=-6.7,6.4,-8.5,6.0,4.9
    N0=Vector((1.55,-1.35,3.62));PH=Vector((3.02,-1.80,1.00));RT=(0,-.262,math.atan2(-.804,.595))
    def __init__(s,w,h,sp,zona="auto",blur=None):
        t0=time.time();S=s.S=reset();cicli(S,w,h,sp,blur=(sp>5 if blur is None else blur));S.cycles.diffuse_bounces=1;s.zona=zona;s.fondo=mondo(S,None,.05,(.10,.14,.22));s.cam=camera(S);s.schermi={};s.pann={};s.punti={};s.X,s.Z=0,0
        s.materiali();s.stanza();s.neon_()
        if zona=="auto": s.parete_fondo();s.ponte();s.audi();s.carrello();s.braccetto()
        else: s.corsia()
        for m in bpy.data.materials:
            if m.node_tree:
                em=False
                for n in m.node_tree.nodes:
                    if n.type=="TEX_NOISE" and n.inputs["Detail"].default_value>3: n.inputs["Detail"].default_value=3
                    em|=n.type=="EMISSION"
                if em: m.cycles.emission_sampling="NONE"
        print("OFFICINA",zona,round(time.time()-t0,1),"s, oggetti",len(bpy.data.objects),flush=True)
    def materiali(s):
        s.m=dict(legno=legno_v(0),alu=metallo("alu"),scuro=metallo("alu_scuro",(.17,.175,.185),.34),tit=metallo("titanio",(.30,.29,.285),.30,0),nero=mat("d_nero",(.012,.012,.013),.38),lucido=mat("d_nl",(.007,.007,.008),.10,0,.6),gomma=mat("d_gom",(.018,.018,.019),.7),tasto=mat("tasto",(.022,.023,.026),.42),
            rosso=laccato("rosso_o",(.30,.010,.010),.26,.8),giallo=laccato("giallo_o",(.62,.33,.018),.32),blu=laccato("blu_o",(.018,.042,.105),.30),antra=laccato("antra_o",(.020,.022,.026),.34),acc=metallo("acciaio_o",(.62,.63,.65),.20,0),zinco=metallo("zinco_o",(.30,.31,.32),.40,0),opaco=mat("opaco_o",(.010,.010,.011),.8),bianco=mat("bianco_o",(.70,.71,.72),.35,0,.3),fondo=mat("sof_o",(.008,.008,.009),.9))
        s.cart=[pbr(f"cartone{i}","Cardboard004",.7,c,r=.82,bump=.18,macchie=.12,sat=.8) for i,c in enumerate(((.74,.60,.47),(.64,.52,.41),(.80,.67,.54)))]
    def stanza(s):
        m=s.m;x0,x1,y0,y1,H=s.x0,s.x1,s.y0,s.y1,s.H;mesh("pav",[(x0,y0,0),(x1,y0,0),(x1,y1,0),(x0,y1,0)],[(0,1,2,3)],resina("resina"));mu=muro("muro_o",(.040,.043,.050),1.2,.75,.10);B=Costr("stanza")
        for a,b in(((x0,y1),(x1,y1)),((x0,y0),(x0,y1)),((x1,y0),(x1,y1)),((x0,y0),(x1,y0))):
            for z0,z1,k in((0,1.16,m["antra"]),(1.16,H,mu)): B.quad((*a,z0),(*b,z0),(*b,z1),(*a,z1),k)
        B.quad((x0,y0,H),(x0,y1,H),(x1,y1,H),(x1,y0,H),m["fondo"])
        for x in(-4.6,-1.4,1.8,5.0): B.box((x,(y0+y1)/2,H-.16),(.16,y1-y0,.30),m["fondo"])
        for y in(-6.4,2.3): B.cil((x0,y,H-.45),(x1,y,H-.45),.13,m["antra"],16)
        # doghe di noce sulla parete di fondo + due lame di luce calda, come nel salone
        if s.zona=="auto":
            leg=noce()
            for i in range(82): x=x0+.06+i*.16;B.box((x+.045,y1-.05,2.72),(.09,.06,2.80),leg)
            s.caldo=emis("caldo_o",(1,.62,.32),0)
            for z in(1.25,4.18): B.box((0,y1-.055,z),(x1-x0,.09,.05),m["nero"]);buio_s(box("lama_c",(0,y1-.11,z),(x1-x0-.1,.02,.022),s.caldo))
            s.lc=[]
            for z,g in((1.30,(0,y1,2.3)),(4.12,(0,y1,3.2))): l=luce("calda_o","AREA",(0,y1-.20,z),0,(1,.60,.30),11.5,.05,guarda=(0,y1-.02,g[2]));l.visible_camera=False;l.visible_glossy=False;s.lc.append(l)
            ri=laccato("riga_o",(.58,.33,.02),.28,.6)
            for x in(-3.25,3.05): B.quad((x-.035,-2.05,.002),(x+.035,-2.05,.002),(x+.035,1.75,.002),(x-.035,1.75,.002),ri)
            B.quad((-3.285,-2.12,.002),(3.085,-2.12,.002),(3.085,-2.05,.002),(-3.285,-2.05,.002),ri)
        B.fine()
    def neon_(s):
        """tubi da 1,5 m in fila, paralleli all'auto; il primo nasce dalla sfera"""
        m=s.m;s.tubi=[];s.file=[];Z=s.N0.z;A_=s.zona=="auto"
        righe=((-1.35,(1.55,-.40,-2.35,-4.30,3.50)),(1.02,(1.55,-.40,-2.35,-4.30,3.50)),(4.95,(1.55,-.40,-2.35,-4.30)),(-4.35,(1.55,-.40,-2.35,-4.30))) if A_ else ((-2.0,(-3.2,)),(1.6,(-3.2,)))
        k=0
        for r,(y,xs) in enumerate(righe):
            for c,x in enumerate(xs):
                q=emis(f"neon{k}",(.90,.965,1),0);NB=Costr("plaf");NB.box((x,y,Z+.055),(1.62,.085,.055),m["nero"]);NB.box((x,y,Z+.026),(1.58,.060,.004),m["bianco"]);[NB.box((x+a*.755,y,Z),(.028,.040,.052),m["nero"]) for a in(-1,1)];[NB.cil((x+a*.6,y,Z+.08),(x+a*.6,y,s.H),.0035,m["nero"],6) for a in(-1,1)];pf_=NB.fine();s.plaf=pf_ if k==0 else s.plaf
                o=buio_s(cil(f"tubo{k}",(x,y,Z),.0185,1.48,q,16));o.rotation_euler=(0,math.pi/2,0);s.tubi.append(dict(m=q,o=o,r=r,c=c,x=x,y=y,k=k,t=0.));k+=1
            l=luce(f"fila{r}","AREA",(sum(xs)/len(xs),y,Z-.03),0,(.87,.945,1),1.95*len(xs)-.4,.10);l.visible_camera=False;l.visible_glossy=False;s.file.append((l,len(xs)))
    def accendi_neon(s,f,W=92):
        """f(tubo)->0..1"""
        for r,(l,n) in enumerate(s.file):
            q=[f(u) for u in s.tubi if u["r"]==r];l.data.energy=W*sum(q)
            for u,k in zip([u for u in s.tubi if u["r"]==r],q): forza(u["m"],17*k)
    # -------------------------------------------------------- zona auto
    def parete_fondo(s):
        m=s.m;y=s.y1;B=Costr("fondo_b")
        # mobili bassi rossi con piano nero, in fila
        for i in range(4):
            x=-3.55+i*.92;B.box((x,y-.36,.50),(.90,.62,.86),m["rosso"]);[B.box((x,y-.674,.18+j*.205),(.84,.012,.185),m["rosso"]) for j in range(4)];[B.box((x,y-.686,.255+j*.205),(.80,.016,.014),m["alu"]) for j in range(4)]
        B.box((-2.17,y-.36,.955),(3.74,.68,.045),m["legno"])
        for i in range(9): B.cil((-3.75+i*.15,y-.26,.98),(-3.75+i*.15,y-.26,1.13),.042,(m["giallo"],m["blu"],m["rosso"])[i//3],14)
        # compressore: serbatoio rosso bombato, piedi e ruote, testata alettata, motore, carter della cinghia, manometro
        cx,cy=1.30,y-.62;o=tornio("comp",[(0,-.62),(.10,-.612),(.17,-.585),(.215,-.54),(.232,-.48),(.232,.48),(.215,.54),(.17,.585),(.10,.612),(0,.62)],m["rosso"],48,(cx,cy,.50));o.rotation_euler=(0,math.pi/2,0)
        B.box((cx,cy,.755),(.86,.30,.024),m["zinco"]);[B.box((cx+a,cy,.735),(.05,.20,.05),m["zinco"]) for a in(-.34,.34)]
        for e in(-1,1): B.cil((cx-.40,cy+e*.27,.13),(cx-.40,cy+e*.205,.13),.13,m["gomma"],28);B.cil((cx-.40,cy+e*.274,.13),(cx-.40,cy+e*.20,.13),.070,m["acc"],20);B.box((cx-.40,cy+e*.17,.24),(.07,.03,.24),m["zinco"]);B.box((cx+.40,cy+e*.16,.15),(.06,.05,.30),m["zinco"]);B.cil((cx+.40,cy+e*.16,0),(cx+.40,cy+e*.16,.03),.04,m["gomma"],14)
        B.cil((cx-.30,cy,.89),(cx+.02,cy,.89),.098,m["scuro"],28);[B.cil((cx-.27+i*.040,cy,.89),(cx-.255+i*.040,cy,.89),.106,m["zinco"],28) for i in range(7)];B.box((cx+.26,cy,.86),(.16,.16,.18),m["scuro"]);[B.box((cx+.26,cy,.97+i*.022),(.20,.19,.009),m["acc"]) for i in range(7)];B.box((cx+.26,cy,1.135),(.17,.16,.03),m["scuro"])
        B.cil((cx+.02,cy-.165,.93),(cx+.02,cy-.150,.93),.20,m["nero"],40);[B.giro([(r_,-.004),(r_+.006,0),(r_,.004)],m["zinco"],40,(cx+.02,cy-.168,.93),"y") for r_ in(.05,.09,.13,.17,.196)]
        B.cil((cx+.46,cy-.12,.80),(cx+.46,cy-.12,.92),.012,m["acc"],10);B.cil((cx+.46,cy-.135,.95),(cx+.46,cy-.105,.95),.042,m["bianco"],24);B.giro([(.040,-.017),(.046,-.017),(.046,.017),(.040,.017)],m["acc"],24,(cx+.46,cy-.12,.95),"y")
        B.tubo([(cx-.62,cy-.05,.66),(cx-.80,cy-.05,.86),(cx-.80,cy+.05,.86),(cx-.62,cy+.05,.66)],.014,m["nero"],10)
        B.fine()
        # ruote a parete su mensola luminosa
        s.led_r=emis("led_r",(.72,.86,1),0)
        for z in(1.02,1.98): buio_s(box("led_ruote_o",(-5.35,y-.06,z),(2.3,.02,.02),s.led_r))
    def ponte(s):
        m=s.m;x,y,z=.35,3.05,1.92;P,D=x4(colore=(.33,.345,.365),nome="SU");P.location=(x,y,z);P.rotation_euler.z=math.pi;s.su=D;D["accendi"](0);B=Costr("ponte")
        for sg in(-1,1):
            yy=y+sg*1.64;B.box((x,yy,1.90),(.30,.20,3.8),m["blu"]);B.box((x,yy-sg*.085,1.90),(.15,.05,3.72),m["opaco"]);B.box((x,yy,.02),(.58,.46,.04),m["blu"]);B.box((x,yy-sg*.12,z+.05),(.24,.16,.46),m["giallo"]);B.box((x,yy,3.86),(.32,.24,.10),m["blu"])
            for k in(-1,1): e=(x+k*1.05,y+sg*.62,z+.16);B.box(((x+e[0])/2,(yy-sg*.1+e[1])/2,z+.08),(1.12,.09,.09),m["giallo"],rz=math.atan2(e[1]-(yy-sg*.1),e[0]-x));B.cil((e[0],e[1],z+.09),(e[0],e[1],z+.20),.065,m["gomma"],18)
        B.box((x,y,3.86),(.26,3.3,.10),m["blu"]);B.box((x+.20,y-1.66,1.35),(.10,.18,.32),m["nero"]);B.fine();s.led_p=emis("led_ponte",(.55,.76,1),0)
        for sg in(-1,1): buio_s(box("led_po",(x+.158,y+sg*1.64-.06,1.95),(.006,.012,3.3),s.led_p));buio_s(box("led_po",(x-.06,y+sg*1.64-.104,1.95),(.012,.006,3.3),s.led_p))
        buio_s(sfera("spia",(x+.255,y-1.66,1.44),.012,emis("spia",(.15,1,.45),5),12))
    def audi(s):
        P,D=q7(colore=(.0065,.0185,.080),danno=False);s.q7P,s.q7=P,D;bpy.context.view_layer.update();T=D["tav"];ammacca(D["ob"]);rovina(D["vernice"]);s.colpo=Vector((2.225,-.735,.885));s.vr=vetro_rotto("faro_rotto",s.colpo);s.dx=emis("faro_dx_led",(.84,.92,1),0);mr=mat("faro_dx_spento",(.30,.31,.33),.22,.6,.5)
        for o in D["ob"]:
            n=o.name
            if n.startswith("Frontlights_Static_Right"):
                for k in o.material_slots:
                    if k.material==T.lam: k.material=s.vr
            if n.startswith("Light_") and "Right_0" in n and any(k in n for k in("Day","High","Low")):
                for k in o.material_slots: k.material=s.dx if "Day" in n else mr
        # ruote uguali appese alla parete di fondo
        ru=[o for o in D["ob"] if o.name.startswith("Wheel_0_0")][0];c0=ru.matrix_world.translation.copy();M0=ru.matrix_world.copy();r=random.Random(4)
        for i in range(3):
            for z in(1.46,2.42): q=link(bpy.data.objects.new("ruota_p",ru.data));q.matrix_world=Matrix.Translation((-6.1+i*.80,s.y1-.26,z))@Matrix.Rotation(r.uniform(0,6),4,"Y")@Matrix.Translation(-c0)@M0
        D["accendi"](0,0,0)
    def carrello(s):
        """cassettiera rossa a sette cassetti, attrezzi in ordine sopra"""
        m=s.m;C=s.CR=vuoto("carrello",(2.52,1.92,0),(0,0,-.16));solido("cr_corpo",.72,.46,.80,.022,.006,m["rosso"],asse="z",c=(0,0,.555),P=C)
        for i,h in enumerate((.075,.075,.075,.10,.10,.13,.13)):
            z=.915-sum((.075,.075,.075,.10,.10,.13,.13)[:i])-h/2-i*.006;q=solido("cr_cas",.66,h,.016,.006,.003,m["rosso"],asse="x",c=(0,-.236,z),P=C);q.rotation_euler.z=-math.pi/2;q=solido("cr_man",.62,.014,.016,.004,.003,m["alu"],asse="x",c=(0,-.246,z+h/2-.012),P=C);q.rotation_euler.z=-math.pi/2
        solido("cr_top",.76,.50,.030,.024,.008,m["gomma"],asse="z",c=(0,0,.968),P=C);B=Costr("cr_attr");[B.cil((a*.29,b*.17-.018,.062),(a*.29,b*.17+.018,.062),.060,m["gomma"],24) for a in(-1,1) for b in(-1,1)];[B.box((a*.29,b*.17,.13),(.05,.06,.04),m["zinco"]) for a in(-1,1) for b in(-1,1)]
        for i in range(9): r=.0095+.0014*i;B.cil((-.27+i*.043,-.16,.984),(-.27+i*.043,-.16,1.018+.004*i),r,m["acc"],18)
        for i in range(4): M=Matrix.Rotation(math.pi/2,4,"Y")@Matrix.Rotation(math.pi/2,4,"X");chiave_v(B,(0,0,0),.20,m["acc"]) if False else None
        o=B.fine();figlio(o,C);tubo("cr_barra",[(.36,-.18,.86),(.42,-.18,.90),(.42,.18,.90),(.36,.18,.86)],.012,m["alu"]).parent=C
        s.torcia=None
    def tel_corpo(s,nome,loc,rot):
        """telefono: cornice in titanio, vetro nero, schermo bucato, tasti, fotocamera col lampo"""
        m=s.m;P=vuoto("P_"+nome,loc,rot);w,h=.0745,.158;solido("tcorpo",w,h,.0080,.0118,.0024,m["tit"],.0024,c=(-.0043,0,0),P=P,seg=10,bs=5);solido("tvetro",w-.0026,h-.0026,.0010,.0106,.0005,m["lucido"],c=(-.0003,0,0),P=P,seg=10,bs=3);solido("tretro",w-.004,h-.004,.0006,.010,.0003,m["nero"],c=(-.0084,0,0),P=P);solido("tcam",.041,.041,.0022,.0105,.0009,m["tit"],c=(-.0095,.0135,.053),P=P)
        for a,b in((.0040,.0625),(.0040,.0435),(.0230,.053)): figlio(cil("tob",(-.0112,a,b),.0074,.0016,m["lucido"],32),P).rotation_euler.y=math.pi/2
        for y,z,l in((w/2,.030,.0165),(-w/2,.050,.0065),(-w/2,.034,.0110),(-w/2,.0195,.0110)): solido("tbtn",.0014,l,.0030,.0006,.0004,m["tit"],c=(-.0044,y,z),P=P,seg=3,bs=2)
        a=figlio(piano("tschermo_"+nome,w-.0058,h-.0058,schermo("sc_"+nome,f"{A}/pan/tel_oggi.jpg",1.40),.0085),P);a.location.x=.0005;s.schermi[nome]=a;Scriv.luce_schermo(s,nome,P,w-.0058,h-.0058,.0005);return P
    def braccetto(s):
        """telefono su braccio snodato nero, morsetto sul carrello: sta fermo, e' la telecamera che ci arriva dietro"""
        m=s.m;P=s.telP=s.tel_corpo("telefono",s.PH,s.RT);n=Vector((math.cos(-s.RT[1])*math.cos(s.RT[2]),math.cos(-s.RT[1])*math.sin(s.RT[2]),math.sin(-s.RT[1])));s.nor=n;dst=s.PH-n*.0105+Vector((0,0,-.030));d2=dst-n*.045;s.punti.update(tel=s.PH,nor=n)
        q=figlio(cil("br_anello",(-.0125,0,-.030),.030,.0065,m["nero"],40),P);q.rotation_euler.y=math.pi/2;q=figlio(cil("br_perno",(-.030,0,-.030),.0085,.032,m["alu"],24),P);q.rotation_euler.y=math.pi/2
        g1=d2;g2=Vector((3.17,-1.60,1.115));g3=Vector((3.40,-1.58,1.045));[sfera("br_snodo",tuple(g),.0150,m["alu"],24) for g in(g1,g2,g3)];tubo("br_tubo",[g1,g2],.0080,m["nero"]);tubo("br_tubo",[g2,g3],.0080,m["nero"])
        cil("st_asta",(g3.x,g3.y,.53),.0125,1.03,m["nero"],24);cil("st_asta2",(g3.x,g3.y,.34),.0175,.64,m["scuro"],24);cil("st_ghiera",(g3.x,g3.y,.665),.024,.035,m["nero"],24);tornio("st_base",[(0,.022),(.125,.022),(.152,.018),(.160,.010),(.160,0)],m["nero"],56,(g3.x,g3.y,0))
        s.flash=luce("lampo","SPOT",tuple(s.PH-n*.016+Vector((0,0,.058))),0,(1,.97,.92),.006,spot=74,blend=.6,guarda=tuple(s.PH-n*1.3+Vector((0,0,.03))))
    # -------------------------------------------------------- zona banco
    def scatola(s,n,d,k=0,eti=True,txt=None,sotto=None):
        """cartone: nastro, etichetta bianca con codice. origine in basso al centro, fronte +X"""
        B=Costr(n);x,y,z=d;m=s.m;B.box((0,0,z/2),d,s.cart[k%3]);na=bpy.data.materials.get("nastro") or mat("nastro",(.46,.31,.15),.25,0,.7);bi=bpy.data.materials.get("eti") or mat("eti",(.74,.75,.76),.45);ne=m["opaco"];B.box((0,0,z+.0008),(x*1.002,.050,.0016),na);B.box((x/2+.0008,0,z-.045),(.0016,.050,.09),na);B.box((x/2+.0004,0,z-.0005),(.0008,y*.998,.0014),ne)
        if eti:
            w,h=min(.15,y*.40),min(.095,z*.42);ey,ez=y*.20,z*.42;B.box((x/2+.0010,ey,ez),(.0012,w,h),bi);[B.box((x/2+.0019,ey-w*.08,ez+h*(.32-.14*i)),(.0008,w*(.68-.14*i),h*.05),ne) for i in range(3)];q=ey-w*.40;r=random.Random(len(n)*7+int(y*100))
            if txt: ink=bpy.data.materials.get("inchiostro") or mat("inchiostro",(.030,.022,.017),.7);mi=min(.060,z*.20,y*.80/(.68*len(txt)));testo_in(B,txt,mi,ink,lambda a_,b_: (x/2+.0009,-y*.43+a_,z*.66+b_))
            if txt and sotto: testo_in(B,sotto,mi*.56,ink,lambda a_,b_: (x/2+.0009,-y*.43+a_,z*.66-mi*.80+b_),500)
            while q<ey+w*.36: g=r.choice((.0014,.002,.0038));B.box((x/2+.0019,q+g/2,ez-h*.24),(.0008,g,h*.30),ne);q+=g+r.choice((.0014,.002,.0032))
        return B.fine()
    def monitor(s,y):
        m=s.m;W,H=.92,.5175;M=s.mon=vuoto("mon",(-6.36,y,1.42),(0,-.03,0));solido("mscocca",W+.021,H+.021,.016,.0125,.0014,m["scuro"],.0045,c=(-.0076,0,0),P=M);solido("mvetro",W+.0165,H+.0165,.0014,.0105,.0005,m["lucido"],c=(.0003,0,0),P=M);solido("mpancia",.52,.26,.03,.03,.006,m["scuro"],c=(-.026,0,0),P=M);solido("mbraccio",.09,.09,.20,.01,.004,m["nero"],c=(-.13,0,0),P=M)
        a=figlio(piano("mschermo",W,H,schermo("sc_mon",f"{V}/cat/stock.jpg",1.45),.003),M);a.location.x=.0016;s.schermi["monitor"]=a;Scriv.luce_schermo(s,"monitor",M,W,H,.0016)
    def corsia(s):
        """banco 1 col monitor | scaffale | corsia | scaffale | banco 2 col telefono, tutti contro la parete x=-6.7"""
        m=s.m;x0=s.x0;B=Costr("banchi");s.Zb=.93;pf=forata();bl=s.led_b=[];YM=s.YM=-2.05;s.YT=1.62
        for ya,yb in((-3.05,-1.22),(1.02,2.95)):
            c=(ya+yb)/2;L=yb-ya;solido("piano_b",.80,L,.050,.010,.004,m["legno"],asse="z",c=(x0+.41,c,.905));n=2 if L<1.9 else 2
            for i in range(n):
                y=ya+.03+(L-.06)*(i+.5)/n;w=(L-.06)/n-.012;solido("mob",.70,w,.84,.014,.004,m["rosso"],asse="z",c=(x0+.37,y,.455))
                for j,h in enumerate((.12,.12,.16,.16,.22)): z=.86-sum((.12,.12,.16,.16,.22)[:j])-h/2;solido("cas",w-.03,h-.010,.014,.006,.003,m["rosso"],c=(x0+.727,y,z));solido("man",w-.10,.016,.018,.005,.003,m["alu"],c=(x0+.738,y,z+h/2-.022))
            B.box((x0+.02,c,1.72),(.03,L,1.50),pf);B.box((x0+.05,c,.955),(.05,L,.05),m["nero"])
            for z,al in((2.44,-1),): B.box((x0+.10,c,z),(.18,L,.03),m["nero"])
        # attrezzi in ordine sopra il monitor e accanto
        X=x0+.052
        for i in range(13): l_=.262-.0085*i;chiave_v(B,(X,YM-.50+i*.083,1.992-l_/2),l_,m["acc"]);B.cil((x0+.03,YM-.50+i*.083,1.978),(X+.014,YM-.50+i*.083,1.978),.004,m["nero"],8)
        for i in range(8): y=s.YT-.42+i*.075;c=(m["rosso"],m["giallo"],m["nero"],m["blu"])[i//2];B.cil((X+.01,y,1.90),(X+.01,y,1.79),.0145,c,14);B.cil((X+.01,y,1.79),(X+.01,y,1.62-.012*(i%4)),.0042,m["acc"],8);B.box((X-.005,y,1.795),(.05,.050,.006),m["nero"])
        for i in range(7): chiave_v(B,(X,s.YT+.28+i*.075,1.80),.26-.012*i,m["acc"])
        for i in range(5): y=s.YT-.36+i*.20;B.cil((X+.02,y,2.02),(X+.02,y,2.27),.012,(m["legno"],m["rosso"],m["legno"],m["blu"],m["legno"])[i],12);B.box((X+.02,y,2.285),(.034,.115,.032),m["acc"])
        B.fine()
        # cassettine della minuteria in ordine sul banco 2
        for i in range(5):
            for j in range(4): y=2.33+i*.098;z=.975+j*.074;B.box((x0+.17,y,z),(.20,.092,.068),m["antra"]);B.box((x0+.274,y,z-.002),(.008,.080,.054),(m["blu"],m["rosso"],m["giallo"],m["scuro"])[j]);B.box((x0+.279,y,z+.004),(.003,.044,.016),m["bianco"])
        s.monitor(YM);s.X,s.Z=x0+.22,.93;Scriv.tastiera(s);bpy.data.objects["tast"].location=(x0+.475,YM,.93);bpy.data.objects["tast"].rotation_euler=(0,.05,0);me=sfera("mouse",(x0+.50,YM+.27,.934),1,m["lucido"],40);me.scale=(.056,.031,.034)
        # lama blu-viola sul legno dietro al monitor + alone sulla lamiera forata; luce bianca fredda in alto
        s.m_lb=sfuma("led_banco",[(.02,.16,1),(.05,.24,1),(.30,.10,1),(.50,.08,.95)],0,1,YM-.52,YM+.52);solido("led_b0",.022,1.06,.012,.004,.0015,m["scuro"],asse="z",c=(x0+.125,YM,.937));buio_s(solido("led_m",.0050,1.04,.0055,.002,.0008,s.m_lb,asse="z",c=(x0+.137,YM,.9425)));s.l_blu=[]
        for y,z,sy,sz,c,k,g in((YM-.26,.985,.50,.03,(.05,.24,1),1.,(x0+.36,YM-.26,.93)),(YM+.28,.985,.50,.03,(.38,.12,1),.9,(x0+.36,YM+.28,.93)),(YM-.30,1.44,.55,.40,(.06,.26,1),1.9,(x0,YM-.30,1.44)),(YM+.30,1.44,.55,.40,(.34,.14,1),1.7,(x0,YM+.30,1.44))): l=luce("blu_banco","AREA",(x0+.17,y,z),0,c,sz,sy,guarda=g);l.visible_camera=False;l.visible_glossy=False;s.l_blu.append((l,k))
        s.m_lf=emis("led_freddo",(.80,.90,1),0);s.l_f=[]
        for ya,yb in((-3.05,-1.22),(1.02,2.95)): c=(ya+yb)/2;buio_s(box("led_f",(x0+.17,c,2.422),(.014,yb-ya-.06,.006),s.m_lf));l=luce("fredda_b","AREA",(x0+.17,c,2.41),0,(.82,.91,1),.03,yb-ya-.1,guarda=(x0+.16,c,1.0));l.visible_camera=False;l.visible_glossy=False;s.l_f.append(l)
        s.scaffali();P=s.telP=s.tel_corpo("telefono",(x0+.60,s.YT,.93+.098),(0,-.30,-.10));G=vuoto("G_t",(x0+.60,s.YT,.93),(0,0,-.10));Scriv.dock(s,G)
        # lampada calda e chiave dell'auto accanto al telefono
        prima=set(bpy.data.objects);s.X,s.Z=x0+.40,.93;Scriv.lampada(s)
        for o in [o for o in bpy.data.objects if o not in prima and o.parent is None]: o.location.y+=1.30
        kx,ky=x0+.52,s.YT-.20;c=sfera("chiave",(kx,ky,.938),1,m["lucido"],40);c.scale=(.036,.018,.0085);c.rotation_euler.z=.9;tubo("cr",[(kx,ky,.9466),(kx+.012,ky+.010,.9458)],.0014,m["alu"]);tubo("anello",[(kx-.034+.014*math.cos(a),ky-.040+.014*math.sin(a),.9322+.002*math.sin(a*2)) for a in np.linspace(0,2*math.pi,30)[:-1]],.0011,m["alu"],chiuso=True);solido("targhetta",.052,.030,.0030,.006,.0009,mat("cuoio",(.15,.055,.02),.5),asse="z",c=(kx-.055,ky-.072,.9322),rz=.95)
    def scaffali(s):
        """due scaffali gialli e blu perpendicolari alla parete, corsia in mezzo; scatole tutte allineate"""
        m=s.m;xa,xb=-6.62,-4.50;LV=s.LV=(.10,.64,1.18,1.72,2.26);r=random.Random(21);tipi={};B=Costr("scaf")
        def cassa(d,k):
            q=(d,k)
            if q not in tipi: n_=len(tipi);o=s.scatola(f"tipo{n_}",d,k,txt=("FILTRI ARIA","PASTIGLIE","FARI","SPECCHI","DISCHI","CINGHIE","CANDELE","SENSORI","PARAFANGHI","BATTERIE","SPAZZOLE","FILTRI OLIO")[n_%12]);o.location=(0,0,-20);o.hide_render=True;tipi[q]=o
            return tipi[q]
        vas=[m["blu"],m["rosso"],m["giallo"]]
        for ns,(yc,fr) in enumerate(((-.96,1),(.60,-1))):
            for x in(xa+.03,xb-.03):
                for y in(yc-.21,yc+.21): B.box((x,y,1.40),(.055,.045,2.80),m["blu"]);[B.box((x+.028*(1 if x>-5 else -1),y,.16+k*.075),(.002,.014,.034),m["opaco"]) for k in range(35)]
                for k in range(4): z=.30+k*.62;B.cil((x,yc-.20,z),(x,yc+.20,z+.50),.011,m["blu"],8)
            for z in LV:
                B.box(((xa+xb)/2,yc,z-.012),(xb-xa-.10,.41,.018),m["zinco"])
                for e in(-1,1): B.box(((xa+xb)/2,yc+e*.222,z-.035),(xb-xa-.06,.030,.078),m["giallo"])
            for li,z in enumerate(LV):
                hm=.40 if li<4 else .34;x=xb-.10;gr=(li+ns)%3
                if gr==1 and li!=2:   # vaschette in fila
                    w=.196
                    for i in range(int((xb-xa-.16)/w)):
                        c=(x-w*(i+.5),yc);M_=vas[(li+ns+i//4)%3];B.box((c[0],c[1],z+.008),(w-.012,.38,.012),M_);[B.box((c[0]+e*(w/2-.010),c[1],z+.085),(.006,.38,.16),M_) for e in(-1,1)];B.box((c[0],c[1]-fr*.187,z+.085),(w-.012,.006,.16),M_);B.box((c[0],c[1]+fr*.187,z+.050),(w-.012,.006,.09),M_);B.box((c[0],c[1]+fr*.1915,z+.052),(.085,.002,.036),m["bianco"]);B.box((c[0],c[1],z+.09),(w-.03,.34,.09),m["opaco"])
                    continue
                n=(3,4,5)[(li*2+ns)%3] if li!=2 else 4;w=(xb-xa-.18)/n;h=(.36,.30,.26)[(li+ns)%3] if li!=2 else .33
                for i in range(n):
                    if ns==1 and li==2 and i==1: s.sc=((x-w*(i+.5),yc,z),(.40,w-.03,h),fr);continue
                    o=cassa((.40,round(w-.03,3),h),(li+i*2+ns)%3);q=inst(o,(x-w*(i+.5),yc+fr*.005,z+.001),rz=fr*math.pi/2+r.uniform(-.008,.008))
        B.fine()
        # la scatola scelta: spigoli ed etichetta che si accendono da dentro
        (x,y,z),d,fr=s.sc;o=s.scatola("scelta",d,2,txt="PARAURTI",sotto="AUDI Q7");o.location=(x,y+fr*.005,z+.001);o.rotation_euler.z=fr*math.pi/2;s.m_sc=emis("scelta_l",(.06,.34,1),0);s.m_sc.cycles.emission_sampling="NONE";a,b,c=d;V_=[(i*a/2,j*b/2,k*c) for i in(-1,1) for j in(-1,1) for k in(0,1)];E=[(i,j) for i in range(8) for j in range(i) if sum(abs(p_-q_)>1e-6 for p_,q_ in zip(V_[i],V_[j]))==1]
        for i,j in E: buio_s(figlio(tubo("sc_sp",[V_[i],V_[j]],.0032,s.m_sc),o))
        s.m_et=emis("scelta_e",(.70,.86,1),0);q=buio_s(figlio(box("sc_et",(a/2+.0032,b*.20,c*.42),(.0010,min(.15,b*.40)*1.05,min(.095,c*.42)*1.05),s.m_et),o));q.hide_render=True;s.sc_o=o;s.punti["scatola"]=Vector((x,y+fr*a/2,z+c/2));s.l_sc=[]
        for p_,g,k in(((x,y+fr*(a/2+.10),z+c*.5),(x,y+fr*(a/2+1),z+c*.2),1.),((x,y+fr*(a/2+.06),z+c+.05),(x,y+fr*(a/2-.3),z+c+.02),.12)): l=luce("l_scelta","AREA",p_,0,(.08,.36,1),b*.8,.12,guarda=g);l.visible_camera=False;l.visible_glossy=False;s.l_sc.append((l,k))
        # neon in testa alla corsia
        s.m_co=emis("neon_corsia",(.88,.955,1),0);buio_s(cil("tubo_c",(-5.50,-.18,2.78),.0165,1.9,s.m_co,14)).rotation_euler=(0,math.pi/2,0);NB=Costr("plaf_c");NB.box((-5.50,-.18,2.83),(2.0,.08,.05),m["nero"]);NB.fine();s.l_co=luce("corsia","AREA",(-5.50,-.18,2.75),0,(.86,.94,1),1.9,.08);s.l_co.visible_camera=False;s.l_co.visible_glossy=False
    def scelta(s,k,verde=0.):
        c=tuple(a*(1-verde)+b*verde for a,b in zip((.06,.34,1),(.06,1,.30)))
        for n in s.m_sc.node_tree.nodes:
            if n.type=="EMISSION": n.inputs[0].default_value=(*c,1)
        forza(s.m_sc,9.5*k)
        for l,q in s.l_sc: l.data.energy=9*q*k;l.data.color=c
    def schermo_luce(s,nome,quanto,colore=(.42,.60,1)): Scriv.schermo_luce(s,nome,quanto,colore)
