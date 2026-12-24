"""set_citta.py · Milano inventata, notte bagnata del 22 dicembre (agente CITTA').
USO:   from comune_v1 import *;from set_citta import *
       S=reset();cicli_citta(S,w,h,sp)                      # motore gia' regolato (veloce, senza rumore)
       C=Citta(S)                                           # opzioni: seme=7, libero=[(x0,x1,y0,y1)] rettangoli senza palazzi, auto=True, alberi=True, traffico=True, senza_auto=[(x,y,raggio)]
Assi: metri, z=0 asfalto. Il VIALE corre lungo +Y a x=0 (carreggiata |x|<9, marciapiedi 9..13.5, facciate a |x|=13.5). Le vie traverse stanno in C.traverse (y del centro), le vie parallele in C.parallele (x del centro).
In luci(t):  C.regola(vita=1,finestre=1,lampioni=1,spenti=0)       spenti 0..1 = palazzi che si spengono uno a uno · vita = tutte le luci insieme
             C.regola(onda_x=,onda_y=,onda_r=,onda_k=)            onda di luce blu di Jarvis: raggio in metri, forza
             C.regola(off_x=,off_y=,off_r=,off_k=)                spegne (di off_k) tutto cio' che sta fuori dal raggio off_r
             C.regola(col_x=,col_y=,col_k=,col_r=,col_g=,col_b=)  una colonna/insegna che inonda di colore facciate e asfalto attorno a un punto
In muovi(t): return [s.cam]+C.traffico(t)                  auto che vanno, con fari accesi (oggetti veri: scie giuste)
Asfalto, facciate, auto e alberi prendono la luce dei lampioni da una mappa calcolata: niente rumore, nessuna luce vera da aggiungere. Le luci vere (poche) si sommano. Per dare la foschia a un materiale vostro: foschia(m).
C.auto_p = auto parcheggiate (x,y,rz) · C.lampioni (x,y,z) · istanze(nome,[oggetti],P,rz,sc,idx) = migliaia di copie leggere."""
from comune_v1 import *
QUI=os.path.dirname(os.path.abspath(__file__));TC="/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/film3/src/tex_citta"          # sempre quella vera, anche quando il set gira dalla copia congelata
if not os.path.isdir(TC): TC=QUI+"/tex_citta"
os.makedirs(TC,exist_ok=True)
def cicli_citta(S,w,h,sp,blur=True):
    cicli(S,w,h,sp,blur=blur);c=S.cycles;c.max_bounces=2;c.diffuse_bounces=0;c.glossy_bounces=1;c.transmission_bounces=1;c.transparent_max_bounces=7;c.adaptive_threshold=.10;c.adaptive_min_samples=4;c.denoising_prefilter="FAST";c.sample_clamp_indirect=4;c.blur_glossy=.8;c.use_light_tree=True;S.render.motion_blur_shutter=.5
# ================================================================ rete di nodi
class R_:
    def __init__(s,t): s.t=t
    def n(s,k,**a):
        q=s.t.nodes.new(k)
        for i,v in a.items(): setattr(q,i,v)
        return q
    def _(s,so,v):
        if v is None: return
        if isinstance(v,bpy.types.NodeSocket): s.t.links.new(v,so)
        elif isinstance(v,(tuple,list)): so.default_value=(*v,1.)[:len(so.default_value)]
        else:
            try: so.default_value=v
            except TypeError: so.default_value=(v,)*len(so.default_value)
    def m(s,op,a,b=None,c=None,cl=False):
        k=s.n("ShaderNodeMath",operation=op,use_clamp=cl)
        for i,v in enumerate((a,b,c)): s._(k.inputs[i],v)
        return k.outputs[0]
    def v(s,op,a,b=None,c=None):
        k=s.n("ShaderNodeVectorMath",operation=op);s._(k.inputs[0],a);s._(k.inputs[1],b);s._(k.inputs[2],c);return k.outputs["Value" if op in("DOT_PRODUCT","LENGTH","DISTANCE") else "Vector"]
    def sc(s,a,k):
        q=s.n("ShaderNodeVectorMath",operation="SCALE");s._(q.inputs[0],a);s._(q.inputs["Scale"],k);return q.outputs[0]
    def add(s,*a):
        r=a[0]
        for b in a[1:]: r=s.m("ADD",r,b)
        return r
    def mul(s,*a):
        r=a[0]
        for b in a[1:]: r=s.m("MULTIPLY",r,b)
        return r
    def sub(s,a,b): return s.m("SUBTRACT",a,b)
    def lt(s,a,b): return s.m("LESS_THAN",a,b)
    def gt(s,a,b): return s.m("GREATER_THAN",a,b)
    def mixf(s,f,a,b): return s.m("ADD",a if not isinstance(a,(int,float)) or True else a,s.m("MULTIPLY",s.m("SUBTRACT",b,a),f))
    def mix(s,f,a,b,modo="MIX"):
        k=s.n("ShaderNodeMix",data_type="RGBA",blend_type=modo,clamp_factor=True);s._(k.inputs[0],f);s._(k.inputs[6],a);s._(k.inputs[7],b);return k.outputs[2]
    def ss(s,x,a,b,c=0.,d=1.):
        k=s.n("ShaderNodeMapRange",interpolation_type="SMOOTHSTEP");s._(k.inputs[0],x);[s._(k.inputs[i+1],q) for i,q in enumerate((a,b,c,d))];return k.outputs[0]
    def xyz(s,v): k=s.n("ShaderNodeSeparateXYZ");s._(k.inputs[0],v);return k.outputs[0],k.outputs[1],k.outputs[2]
    def rgb(s,v): k=s.n("ShaderNodeSeparateColor");s._(k.inputs[0],v);return k.outputs[0],k.outputs[1],k.outputs[2]
    def cb(s,x,y,z): k=s.n("ShaderNodeCombineXYZ");[s._(k.inputs[i],q) for i,q in enumerate((x,y,z))];return k.outputs[0]
    def att(s,n): return s.n("ShaderNodeAttribute",attribute_name=n).outputs["Vector"]
    def noi(s,v,sc,det=3,ro=.55): k=s.n("ShaderNodeTexNoise");s._(k.inputs["Vector"],v);k.inputs["Scale"].default_value=sc;k.inputs["Detail"].default_value=det;k.inputs["Roughness"].default_value=ro;return k.outputs[0]
    def bianco(s,v): k=s.n("ShaderNodeTexWhiteNoise",noise_dimensions="3D");s._(k.inputs[0],v);return k.outputs[0],k.outputs[1]
    def ramp(s,x,pts,modo="LINEAR"):
        k=s.n("ShaderNodeValToRGB");k.color_ramp.interpolation=modo;el=k.color_ramp.elements
        while len(el)<len(pts): el.new(.5)
        for e,(p,c) in zip(el,pts): e.position=p;e.color=(*c,1) if isinstance(c,tuple) else (c,c,c,1)
        s._(k.inputs[0],x);return k.outputs[0]
    def gr(s,g,**a):
        k=s.n("ShaderNodeGroup");k.node_tree=g
        for i,v in a.items(): s._(k.inputs[i],v)
        return k
def _gruppo(nome,ing,usc):
    g=bpy.data.node_groups.new(nome,"ShaderNodeTree")
    for n,t in ing: g.interface.new_socket(name=n,in_out="INPUT",socket_type="NodeSocket"+t)
    for n,t in usc: g.interface.new_socket(name=n,in_out="OUTPUT",socket_type="NodeSocket"+t)
    return g,R_(g),g.nodes.new("NodeGroupInput"),g.nodes.new("NodeGroupOutput")
CTRL=dict(vita=1.,finestre=1.,lampioni=1.,spenti=0.,tempo=0.,onda_x=0.,onda_y=0.,onda_r=-9999.,onda_k=0.,off_x=0.,off_y=0.,off_r=99999.,off_k=0.,col_x=0.,col_y=0.,col_k=0.,col_r=.12,col_g=1.,col_b=.38,nebbia=1/620.,nebbia_k=1.)
LM=(-340.,340.,-320.,760.,.6)                       # mappa delle luci: x0,x1,y0,y1, metri per punto
class Base_:
    """gruppi condivisi: comandi, luce della citta', foschia"""
    def __init__(s,mappa,ao=True):
        s.ao=ao
        g,r,i,o=_gruppo("citta_comandi",[],[(k,"Float") for k in CTRL]);s.v={}
        for k,q in CTRL.items(): n=r.n("ShaderNodeValue");n.outputs[0].default_value=q;s.v[k]=n.outputs[0];g.links.new(n.outputs[0],o.inputs[k])
        s.com=g
        # vicino: 0..1 quanto e' acceso il posto (spegnimento a cerchio)
        g,r,i,o=_gruppo("citta_acceso",[],[("acceso","Float")]);c=r.gr(s.com).outputs;x,y,z=r.xyz(r.n("ShaderNodeNewGeometry").outputs["Position"]);d=r.m("SQRT",r.add(r.m("POWER",r.sub(x,c["off_x"]),2),r.m("POWER",r.sub(y,c["off_y"]),2)))
        fuori=r.m("DIVIDE",r.sub(d,c["off_r"]),14.,cl=True);r._(o.inputs[0],r.mul(c["vita"],r.sub(1.,r.mul(fuori,c["off_k"]))));s.acc=g
        # luce che arriva in un punto: lampioni (mappa), cielo, onda, colonna
        g,r,i,o=_gruppo("citta_luce",[],[("Luce","Color"),("onda","Float")]);c=r.gr(s.com).outputs;ac=r.gr(s.acc).outputs[0];ge=r.n("ShaderNodeNewGeometry");x,y,z=r.xyz(ge.outputs["Position"]);nx,ny,nz=r.xyz(ge.outputs["Normal"])
        x0,x1,y0,y1,_p=LM;uv=r.cb(r.m("DIVIDE",r.sub(r.add(x,r.mul(nx,1.3)),x0),x1-x0),r.m("DIVIDE",r.sub(r.add(y,r.mul(ny,1.3)),y0),y1-y0),0.);im=r.n("ShaderNodeTexImage",extension="EXTEND",interpolation="Linear");im.image=mappa;r._(im.inputs[0],uv)
        alt=r.m("MAXIMUM",r.sub(z,5.5),0.);kz=r.add(r.m("EXPONENT",r.mul(r.m("POWER",r.m("DIVIDE",alt,8.5),1.25),-1.)),.028);su=r.ss(z,5.,11.,.34,-.34);kn=r.add(.72,r.mul(nz,su))
        lam=r.sc(im.outputs[0],r.mul(kz,kn,c["lampioni"],ac))
        cie=r.mix(r.add(r.mul(nz,.5),.5),(.0050,.0036,.0042),(.0085,.0110,.0210))
        # onda: fronte, scia e righe che analizzano
        dx,dy=r.sub(x,c["onda_x"]),r.sub(y,c["onda_y"]);ra=r.m("SQRT",r.add(r.mul(dx,dx),r.mul(dy,dy)));d=r.sub(ra,c["onda_r"]);fr=r.m("EXPONENT",r.mul(r.m("POWER",r.m("DIVIDE",d,5.5),2.),-1.));die=r.mul(r.lt(d,0.),r.m("EXPONENT",r.m("DIVIDE",d,85.)))
        ri=r.m("MAXIMUM",r.ss(r.m("ABSOLUTE",r.sub(r.m("FRACT",r.m("DIVIDE",z,3.3)),.5)),.455,.49),r.ss(r.m("ABSOLUTE",r.sub(r.m("FRACT",r.m("DIVIDE",ra,7.)),.5)),.44,.49));on=r.mul(c["onda_k"],r.add(r.mul(fr,3.6),r.mul(die,r.add(.20,r.mul(ri,1.9)))))
        # colonna di colore: come un neon verticale altissimo
        cx,cy=r.sub(c["col_x"],x),r.sub(c["col_y"],y);dc=r.m("SQRT",r.add(r.mul(cx,cx),r.mul(cy,cy),.01));ver=r.m("DIVIDE",r.add(r.mul(nx,cx),r.mul(ny,cy)),dc);kc=r.mul(c["col_k"],r.m("DIVIDE",5.,r.add(dc,2.5)),r.add(.30,r.mul(r.m("MAXIMUM",ver,0.),.9)),r.ss(dc,170.,40.))
        tot=r.v("ADD",r.v("ADD",lam,cie),r.v("ADD",r.sc((.10,.30,1.),on),r.sc(r.cb(c["col_r"],c["col_g"],c["col_b"]),kc)));r._(o.inputs[0],tot);r._(o.inputs[1],on);s.luce=g
        # foschia
        g,r,i,o=_gruppo("citta_foschia",[("Shader","Shader")],[("Shader","Shader")]);c=r.gr(s.com).outputs;ac=r.gr(s.acc).outputs[0];d=r.n("ShaderNodeCameraData").outputs["View Distance"];x,y,z=r.xyz(r.n("ShaderNodeNewGeometry").outputs["Position"]);f=r.sub(1.,r.m("EXPONENT",r.mul(r.m("POWER",r.mul(d,c["nebbia"]),1.25),-1.)))
        em=r.n("ShaderNodeEmission");col=r.mix(r.ss(z,0.,75.),(.062,.037,.034),(.019,.020,.040));r._(em.inputs[0],col);r._(em.inputs[1],r.mul(c["nebbia_k"],r.add(.25,r.mul(ac,.75))));mx=r.n("ShaderNodeMixShader");r._(mx.inputs[0],r.m("MINIMUM",f,.93));r._(mx.inputs[1],i.outputs[0]);r._(mx.inputs[2],em.outputs[0]);r._(o.inputs[0],mx.outputs[0]);s.neb=g
def _mat(n):
    m=bpy.data.materials.new(n);m.use_nodes=True;m.node_tree.nodes.clear();m.cycles.emission_sampling="NONE";r=R_(m.node_tree);o=r.n("ShaderNodeOutputMaterial");return m,r,o
def foschia(m,B=None):
    """mette la foschia della citta' davanti a un materiale qualsiasi"""
    g=bpy.data.node_groups["citta_foschia"];t=m.node_tree;o=[n for n in t.nodes if n.type=="OUTPUT_MATERIAL"][0]
    if not o.inputs[0].links: return m
    s=o.inputs[0].links[0].from_socket;k=t.nodes.new("ShaderNodeGroup");k.node_tree=g;t.links.new(s,k.inputs[0]);t.links.new(k.outputs[0],o.inputs[0]);return m
def _opaco(B,n,colore,ruv=None,lucido=0.,ao=True,extra=None):
    """superficie opaca: colore × luce calcolata + luci vere; lucido>0 = pellicola d'acqua"""
    m,r,o=_mat(n);col=colore(r) if callable(colore) else colore;E=r.gr(B.luce).outputs["Luce"]
    if ao and B.ao: a=r.n("ShaderNodeAmbientOcclusion",samples=1,only_local=False);a.inputs["Distance"].default_value=1.1;E=r.sc(E,r.m("POWER",a.outputs["AO"],1.35))
    e=r.n("ShaderNodeEmission");r._(e.inputs[0],r.v("MULTIPLY",col,E));e.inputs[1].default_value=1.;d=r.n("ShaderNodeBsdfDiffuse");r._(d.inputs[0],col);s=r.n("ShaderNodeAddShader");r._(s.inputs[0],e.outputs[0]);r._(s.inputs[1],d.outputs[0]);s=s.outputs[0]
    if lucido:
        g=r.n("ShaderNodeBsdfGlossy");g.inputs["Roughness"].default_value=ruv or .25;f=r.n("ShaderNodeFresnel");f.inputs[0].default_value=1.38;x=r.n("ShaderNodeMixShader");r._(x.inputs[0],r.mul(f.outputs[0],lucido));r._(x.inputs[1],s);r._(x.inputs[2],g.outputs[0]);s=x.outputs[0]
    if extra: s=extra(r,s)
    k=r.gr(B.neb);r._(k.inputs[0],s);r._(o.inputs[0],k.outputs[0]);return m
def _emis(B,n,col,forza,neb=True,acceso=True,sampling="NONE"):
    """luce propria che segue lampioni/vita"""
    m,r,o=_mat(n);m.cycles.emission_sampling=sampling;e=r.n("ShaderNodeEmission");r._(e.inputs[0],col(r) if callable(col) else col);r._(e.inputs[1],r.mul(forza,r.gr(B.acc).outputs[0]) if acceso else forza);s=e.outputs[0]
    if neb: k=r.gr(B.neb);r._(k.inputs[0],s);s=k.outputs[0]
    r._(o.inputs[0],s);return m
# ================================================================ finestre con la stanza dietro
def _finestre(B):
    m,r,o=_mat("finestre");c=r.gr(B.com).outputs;ge=r.n("ShaderNodeNewGeometry");u,v,_z=r.xyz(r.n("ShaderNodeUVMap").outputs[0]);s0,s1,s2=r.xyz(r.att("fin"));ww,wh,tipo=r.xyz(r.att("mis"));oi=r.n("ShaderNodeObjectInfo").outputs["Random"]
    nx,ny,nz=r.xyz(ge.outputs["True Normal"]);ix,iy,iz=r.xyz(ge.outputs["Incoming"]);uff=r.mul(r.gt(tipo,.5),r.lt(tipo,1.5));neg=r.gt(tipo,1.5)
    d0,dc=r.bianco(r.cb(r.mul(s1,97.3),r.mul(oi,313.7),.5));a,b,cc=r.rgb(dc);e0,ec=r.bianco(r.cb(r.mul(s0,51.7),r.mul(oi,177.1),3.5));f,g,h=r.rgb(ec)
    dens=r.add(.47,r.mul(uff,-.12),r.mul(neg,.48));acc=r.mul(r.lt(d0,dens),r.gt(oi,c["spenti"]),r.gr(B.acc).outputs[0],c["finestre"])
    # raggio dentro la stanza (misure in finestre)
    dx=r.sub(r.mul(ny,ix),r.mul(nx,iy));dn=r.m("MAXIMUM",r.add(r.mul(nx,ix),r.mul(ny,iy)),.02);pro=r.add(3.4,r.mul(g,2.6));ax=r.add(r.m("DIVIDE",dx,ww),1e-4);ay=r.add(r.m("DIVIDE",r.mul(iz,-1.),wh),1e-4);az=r.m("DIVIDE",dn,pro)
    tx=r.m("DIVIDE",r.sub(r.add(.5,r.mul(r.m("SIGN",ax),.86)),u),ax);ty=r.m("DIVIDE",r.sub(r.add(.36,r.mul(r.m("SIGN",ay),.76)),v),ay);tz=r.m("DIVIDE",1.,az);tm=r.m("MINIMUM",tz,r.m("MINIMUM",tx,ty));hx=r.add(u,r.mul(ax,tm));hy=r.add(v,r.mul(ay,tm));hz=r.mul(az,tm)
    fondo=r.lt(tz,r.m("MINIMUM",tx,ty));vert=r.mul(r.sub(1.,fondo),r.lt(ty,tx));soff=r.mul(vert,r.gt(ay,0.));pav=r.mul(vert,r.lt(ay,0.))
    # lampada al soffitto e pareti
    lx=r.add(.2,r.mul(f,.6));q=r.add(r.m("POWER",r.mul(r.sub(hx,lx),1.25),2.),r.m("POWER",r.mul(r.sub(hy,1.02),1.35),2.),r.m("POWER",r.mul(r.sub(hz,.45),1.7),2.));lum=r.add(.20,r.m("DIVIDE",.95,r.add(1.,r.mul(q,6.5))))
    libri,lc=r.bianco(r.cb(r.m("FLOOR",r.mul(hx,r.add(9.,r.mul(neg,49.)))),r.m("FLOOR",r.mul(hy,r.add(7.,r.mul(neg,2.)))),r.mul(s0,31.)));scaf=r.mul(fondo,r.lt(h,r.add(.34,neg)),r.gt(hy,.05),r.lt(hy,.82),r.lt(r.m("ABSOLUTE",r.sub(hx,b)),.42))
    par=r.ramp(a,[(0,(.80,.66,.48)),(.35,(.86,.80,.70)),(.6,(.62,.70,.72)),(.8,(.80,.48,.36)),(1,(.72,.72,.60))]);par=r.mix(scaf,par,r.v("MULTIPLY",r.mix(.80,lc,r.cb(r.add(.12,libri),r.add(.12,libri),r.add(.12,libri))),(.62,.50,.40)));par=r.sc(par,r.sub(1.,r.mul(neg,r.add(.30,r.mul(scaf,r.lt(r.m("FRACT",r.mul(hy,9.)),.16),.60)))))
    div=r.mul(fondo,r.lt(hy,r.add(.02,r.mul(g,.22))),r.lt(r.m("ABSOLUTE",r.sub(hx,r.add(.25,r.mul(b,.5)))),.38));qua=r.mul(fondo,r.gt(h,.55),r.lt(r.m("ABSOLUTE",r.sub(hy,.58)),.13),r.lt(r.m("ABSOLUTE",r.sub(hx,r.add(.2,r.mul(a,.6)))),.16));par=r.mix(div,par,(.10,.07,.06));par=r.mix(qua,par,(.20,.24,.30));par=r.mix(pav,par,(.26,.15,.085));par=r.mix(soff,par,(.90,.87,.82))
    # uffici e negozi: file di luci al soffitto
    neon=r.mul(soff,r.m("MAXIMUM",uff,neg),r.lt(r.m("FRACT",r.mul(hz,4.)),.22),r.lt(r.m("ABSOLUTE",r.sub(r.m("FRACT",r.mul(hx,1.6)),.5)),.36));lum=r.add(r.mixf(r.m("MAXIMUM",uff,neg),lum,r.add(.42,r.mul(lum,.45))),r.mul(neon,4.2))
    tin=r.ramp(cc,[(0,(1,.50,.20)),(.34,(1,.62,.32)),(.60,(1,.74,.48)),(.80,(1,.86,.68)),(.90,(.70,.84,1)),(.955,(.24,.40,1)),(.985,(1,.24,.42))],"CONSTANT");tin=r.mix(uff,tin,r.ramp(b,[(0,(1,.84,.62)),(.42,(1,.72,.44)),(.74,(.80,.89,1)),(.92,(.52,.70,1))],"CONSTANT"));tin=r.mix(neg,tin,r.ramp(a,[(0,(1,.78,.52)),(.4,(1,.90,.76)),(.62,(.76,.88,1)),(.80,(1,.64,.34)),(.93,(.62,.50,1))],"CONSTANT"))
    fz=r.mul(r.add(.80,r.mul(r.m("POWER",e0,1.6),3.0)),r.add(1.,r.mul(neg,-.66),r.mul(uff,-.45)));sta=r.sc(r.v("MULTIPLY",par,tin),r.mul(lum,fz))
    # tende: ai lati, tutte chiuse, tapparella a meta'
    pie=r.add(.78,r.mul(r.m("SINE",r.mul(u,r.add(46.,r.mul(g,30.)))),.16));lat=r.mul(r.lt(b,.62),r.gt(r.m("ABSOLUTE",r.sub(u,.5)),r.add(.16,r.mul(h,.30))));chi=r.gt(b,.80);tap=r.mul(r.gt(f,.70),r.gt(v,r.add(.45,r.mul(g,.5))));mt=r.mul(r.m("MAXIMUM",r.m("MAXIMUM",lat,chi),tap),r.lt(tipo,.5));tcol=r.sc(tin,r.mul(fz,pie,r.add(.20,r.mul(r.m("POWER",r.sub(1.1,r.m("ABSOLUTE",r.sub(v,.75))),2.),.34))))
    dentro=r.mix(mt,sta,tcol);E=r.gr(B.luce).outputs["Luce"];spe=r.v("ADD",r.sc(E,.035),(.0016,.0022,.0040));dentro=r.mix(r.m("MINIMUM",acc,1.),spe,r.sc(dentro,acc))
    # telaio
    bo=r.m("MAXIMUM",r.gt(r.m("ABSOLUTE",r.sub(u,.5)),r.sub(.5,r.m("DIVIDE",.055,ww))),r.gt(r.m("ABSOLUTE",r.sub(v,.5)),r.sub(.5,r.m("DIVIDE",.055,wh))));mez=r.mul(r.lt(tipo,.5),r.lt(r.m("ABSOLUTE",r.sub(u,.5)),r.m("DIVIDE",.045,ww)));te=r.m("MAXIMUM",bo,mez);tc=r.mix(r.gt(r.m("FRACT",r.mul(oi,7.)),.5),(.42,.40,.37),(.07,.045,.032));tc=r.mix(r.m("MAXIMUM",uff,neg),tc,(.035,.037,.040))
    em=r.n("ShaderNodeEmission");r._(em.inputs[0],r.mix(te,dentro,r.v("MULTIPLY",tc,E)));em.inputs[1].default_value=1.
    gl=r.n("ShaderNodeBsdfGlossy");gl.inputs[0].default_value=(.92,.96,1,1);gl.inputs["Roughness"].default_value=.03;r._(gl.inputs["Normal"],r.v("NORMALIZE",r.v("ADD",ge.outputs["Normal"],r.sc(r.v("SUBTRACT",ec,(.5,.5,.5)),.030))));fr=r.n("ShaderNodeFresnel");fr.inputs[0].default_value=1.52;mx=r.n("ShaderNodeMixShader");r._(mx.inputs[0],r.mul(fr.outputs[0],r.sub(1.,te),r.add(1.,r.mul(uff,.9))));r._(mx.inputs[1],em.outputs[0]);r._(mx.inputs[2],gl.outputs[0])
    k=r.gr(B.neb);r._(k.inputs[0],mx.outputs[0]);r._(o.inputs[0],k.outputs[0]);return m
def _asfalto(B):
    m,r,o=_mat("asfalto_bagnato");ge=r.n("ShaderNodeNewGeometry");P=ge.outputs["Position"];a=r.noi(P,.085,5,.58);b=r.noi(P,1.3,4,.6);c=r.noi(P,34.,2,.6);poz=r.ss(r.add(a,r.mul(b,.12)),.47,.58);E=r.gr(B.luce).outputs["Luce"]
    alb=r.sc((.0085,.0085,.0100),r.add(.45,r.mul(b,.9),r.mul(poz,-.35)));bu=r.n("ShaderNodeBump");r._(bu.inputs["Strength"],r.mixf(poz,.30,.025));bu.inputs["Distance"].default_value=.01;r._(bu.inputs["Height"],r.add(r.mul(c,.8),b))
    p=r.n("ShaderNodeBsdfPrincipled");r._(p.inputs["Base Color"],alb);r._(p.inputs["Roughness"],r.add(r.mixf(poz,.17,.035),r.mul(b,.07)));p.inputs["IOR"].default_value=1.75;r._(p.inputs["Normal"],bu.outputs[0]);r._(p.inputs["Emission Color"],r.v("MULTIPLY",alb,E));p.inputs["Emission Strength"].default_value=1.
    k=r.gr(B.neb);r._(k.inputs[0],p.outputs[0]);r._(o.inputs[0],k.outputs[0]);return m
class Tavola:
    """i materiali della citta', un indice per ciascuno"""
    def __init__(s,B):
        P=lambda r:r.n("ShaderNodeNewGeometry").outputs["Position"];OI=lambda r:r.n("ShaderNodeObjectInfo").outputs["Random"]
        TI=[(0,(.42,.27,.13)),(.13,(.50,.40,.27)),(.27,(.40,.22,.14)),(.40,(.46,.44,.40)),(.54,(.48,.33,.17)),(.66,(.33,.31,.29)),(.78,(.44,.30,.23)),(.90,(.24,.24,.26))]
        def into(r): p=P(r);n=r.noi(p,.55,5,.62);st=r.noi(r.v("MULTIPLY",p,(1.6,1.6,.22)),1.,3,.6);return r.sc(r.ramp(OI(r),TI,"CONSTANT"),r.add(.42,r.mul(n,.55),r.mul(st,.62)))
        s.into=_opaco(B,"intonaco",into);s.pie=_opaco(B,"pietra",lambda r:r.sc((.36,.33,.29),r.add(.5,r.mul(r.noi(P(r),1.1,5,.6),.9))));s.fin=_finestre(B)
        s.per=_opaco(B,"persiane",lambda r:r.sc(r.ramp(r.m("FRACT",r.mul(OI(r),5.3)),[(0,(.035,.075,.045)),(.35,(.085,.038,.020)),(.6,(.070,.080,.075)),(.8,(.035,.050,.070))],"CONSTANT"),r.add(.55,r.mul(r.gt(r.m("FRACT",r.mul(r.xyz(P(r))[2],13.)),.42),.75))),ao=False)
        s.fer=_opaco(B,"ferro",(.020,.021,.023),ao=False);s.cop=_opaco(B,"coppi",lambda r:r.sc(r.mix(r.noi(P(r),.8,5,.7),(.075,.036,.024),(.150,.082,.055)),r.add(.55,r.mul(r.m("SINE",r.mul(r.xyz(r.n("ShaderNodeUVMap").outputs[0])[0],25.)),.18),r.mul(r.m("FRACT",r.mul(r.xyz(r.n("ShaderNodeUVMap").outputs[0])[1],2.6)),.45))),.30,.55)
        s.pia=_opaco(B,"tetto_piano",lambda r:r.sc((.050,.048,.047),r.add(.45,r.mul(r.noi(P(r),.35,6,.65),1.1))),.18,.8);s.ten=_opaco(B,"tende",lambda r:r.ramp(r.m("FRACT",r.mul(OI(r),11.7)),[(0,(.20,.028,.022)),(.3,(.030,.085,.055)),(.55,(.30,.24,.16)),(.8,(.035,.050,.110))],"CONSTANT"),ao=False)
        def ic(r):
            a,b,c=r.xyz(r.att("fin"));return r.ramp(r.bianco(r.cb(r.mul(OI(r),91.),r.mul(a,37.),2.))[0],[(0,(1,.80,.55)),(.28,(.22,.45,1)),(.46,(1,.13,.09)),(.60,(.16,1,.42)),(.72,(1,.42,.10)),(.84,(.75,.28,1)),(.93,(.85,.93,1))],"CONSTANT")
        s.ins=_emis(B,"insegne",ic,5.5);s.ver=_opaco(B,"piante",lambda r:r.sc((.030,.055,.018),r.add(.3,r.mul(r.noi(P(r),7.,3,.6),1.4))),ao=False);s.met=_opaco(B,"lamiera",lambda r:r.sc((.20,.205,.21),r.add(.5,r.mul(r.noi(P(r),1.,3,.5),.8))),.3,.8)
        s.asf=_asfalto(B);s.mar=_opaco(B,"marciapiede",lambda r:r.sc((.16,.148,.135),r.mul(r.add(.45,r.mul(r.noi(P(r),.7,5,.6),.9)),r.sub(1.,r.mul(r.m("MAXIMUM",r.gt(r.m("FRACT",r.mul(r.xyz(P(r))[0],1.25)),.955),r.gt(r.m("FRACT",r.mul(r.xyz(P(r))[1],1.25)),.955)),.45)))),.22,1.);s.cor=_opaco(B,"cortile",lambda r:r.sc((.060,.056,.052),r.add(.4,r.mul(r.noi(P(r),.3,5,.6),1.1))),.3,.5,ao=False);s.str=_opaco(B,"strisce",lambda r:r.sc((.27,.265,.25),r.add(.30,r.mul(r.noi(P(r),2.2,5,.7),.9))),.20,1.,ao=False)
        s.rot=_opaco(B,"rotaia",(.030,.030,.033),.10,3.,ao=False);s.lam=_emis(B,"lampione",(1,.60,.27),34.);s.lamb=_emis(B,"lampada_riflessa",(1,.58,.25),17.,neb=False);s.ros=_emis(B,"rosso_torre",(1,.045,.02),26.,acceso=False);s.luc=_emis(B,"lucine",(1,.66,.34),13.);s.tro=_opaco(B,"tronco",(.055,.042,.033),ao=False)
        s.M=[s.into,s.pie,s.fin,s.per,s.fer,s.cop,s.pia,s.ten,s.ins,s.ver,s.met,s.luc,s.tro]
INTO,PIE,FIN,PER,FER,COP,PIA,TEN,INS,VER,MET,LUC,TRO=range(13)
# ================================================================ geometria a quadri
class Quadri:
    def __init__(s): s.v=[];s.m=[];s.u=[];s.f=[];s.g=[]
    def q(s,a,b,c,d,m,uv=None,fin=(0,0,0),mis=(1,1,0)): s.v+=[a,b,c,d];s.m.append(m);s.u+=uv or [(0,0),(1,0),(1,1),(0,1)];s.f.append(fin);s.g.append(mis)
    def box(s,x0,x1,y0,y1,z0,z1,m,sotto=False,mt=None):
        A=[(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0)];Bz=[(x,y,z1) for x,y,_ in A]
        for i in range(4): j=(i+1)%4;s.q(A[i],A[j],Bz[j],Bz[i],m)
        s.q(*Bz,m if mt is None else mt)
        if sotto: s.q(*A[::-1],m)
    def fine(s,n,T):
        N=len(s.m);me=bpy.data.meshes.new(n);me.vertices.add(4*N);me.vertices.foreach_set("co",np.array(s.v,np.float32).ravel());me.loops.add(4*N);me.loops.foreach_set("vertex_index",np.arange(4*N,dtype=np.int32));me.polygons.add(N);me.polygons.foreach_set("loop_start",np.arange(0,4*N,4,dtype=np.int32));me.polygons.foreach_set("material_index",np.array(s.m,np.int32))
        l=me.uv_layers.new(name="UVMap");l.data.foreach_set("uv",np.array(s.u,np.float32).ravel())
        for k,a in(("fin",s.f),("mis",s.g)): q=me.attributes.new(k,"FLOAT_VECTOR","FACE");q.data.foreach_set("vector",np.array(a,np.float32).ravel())
        me.update(calc_edges=True)
        for m in T.M: me.materials.append(m)
        return bpy.data.objects.new(n,me)
class Facciata:
    """sistema di riferimento di una facciata: u verso destra guardandola da fuori, z in alto, n verso l'esterno"""
    def __init__(s,Q,O,T,N,W): s.Q=Q;s.O=O;s.T=T;s.N=N;s.W=W
    def P(s,u,z,n=0.): return (s.O[0]+s.T[0]*u+s.N[0]*n,s.O[1]+s.T[1]*u+s.N[1]*n,z)
    def r(s,u0,u1,z0,z1,n,m,**k): s.Q.q(s.P(u0,z0,n),s.P(u1,z0,n),s.P(u1,z1,n),s.P(u0,z1,n),m,**k)
    def bx(s,u0,u1,z0,z1,n0,n1,m,lati=True,sopra=True,sotto=True):
        s.r(u0,u1,z0,z1,n1,m);P=s.P
        if sopra: s.Q.q(P(u0,z1,n1),P(u1,z1,n1),P(u1,z1,n0),P(u0,z1,n0),m)
        if sotto: s.Q.q(P(u0,z0,n0),P(u1,z0,n0),P(u1,z0,n1),P(u0,z0,n1),m)
        if lati: s.Q.q(P(u0,z0,n0),P(u0,z0,n1),P(u0,z1,n1),P(u0,z1,n0),m);s.Q.q(P(u1,z0,n1),P(u1,z0,n0),P(u1,z1,n0),P(u1,z1,n1),m)
    def buco(s,u0,u1,z0,z1,a,b,c,d,rec,m,fin,tipo=0,mr=None):
        """cella di muro con finestra a-b, c-d arretrata di rec"""
        P=s.P;mr=m if mr is None else mr
        if a>u0: s.r(u0,a,z0,z1,0,m)
        if b<u1: s.r(b,u1,z0,z1,0,m)
        if c>z0: s.r(a,b,z0,c,0,m)
        if d<z1: s.r(a,b,d,z1,0,m)
        if rec: Q=s.Q;Q.q(P(a,c,0),P(b,c,0),P(b,c,-rec),P(a,c,-rec),mr);Q.q(P(a,d,-rec),P(b,d,-rec),P(b,d,0),P(a,d,0),mr);Q.q(P(a,c,0),P(a,c,-rec),P(a,d,-rec),P(a,d,0),mr);Q.q(P(b,c,-rec),P(b,c,0),P(b,d,0),P(b,d,-rec),mr)
        s.r(a,b,c,d,-rec,FIN,fin=fin,mis=(b-a,d-c,tipo))
def _facciate(Q,w,d): return [Facciata(Q,(-w/2,-d/2),(1,0),(0,-1),w),Facciata(Q,(w/2,-d/2),(0,1),(1,0),d),Facciata(Q,(w/2,d/2),(-1,0),(0,1),w),Facciata(Q,(-w/2,d/2),(0,-1),(-1,0),d)]
def _ringhiera(F,u0,u1,z,n,passo=.17):
    F.bx(u0,u1,z+.95,z+1.02,n-.03,n+.03,FER);k=int((u1-u0)/passo)
    for i in range(k+1): u=u0+(u1-u0)*i/k;F.r(u-.014,u+.014,z,z+.96,n,FER)
    for u,sg in((u0,-1),(u1,1)):
        F.bx(u-.03,u+.03,z+.95,z+1.02,.02,n,FER,sotto=False)
        for j in range(1,int(n/passo)): F.Q.q(F.P(u,z,j*passo-.014),F.P(u,z,j*passo+.014),F.P(u,z+.96,j*passo+.014),F.P(u,z+.96,j*passo-.014),FER)
def _negozio(F,r,hz,zoccolo=PIE):
    """pianoterra: vetrine, tende, insegne, portone"""
    W=F.W;n=max(2,round(W/4.4));L=W/n;po=r.randrange(n)
    for i in range(n):
        a,b=i*L,(i+1)*L
        if i==po: F.buco(a,b,0,hz,a+L/2-.95,a+L/2+.95,.12,3.05,.35,zoccolo,(r.random(),r.random(),0),0,PIE);F.bx(a+L/2-1.2,a+L/2+1.2,3.05,3.3,0,.22,PIE);continue
        F.buco(a,b,0,hz,a+.35,b-.35,.45,3.15,.25,zoccolo,(r.random(),r.random(),0),2,PIE);k=r.random()
        if k<.42: z1,z0=3.28,2.72;P=F.P;F.Q.q(P(a+.25,z0,1.25),P(b-.25,z0,1.25),P(b-.25,z1,.05),P(a+.25,z1,.05),TEN);F.r(a+.25,b-.25,z0-.2,z0,1.25,TEN)
        if k>.30: F.bx(a+.55,b-.55-r.random()*L*.3,3.38,3.38+r.uniform(.34,.62),.02,.16,INS if r.random()<.62 else FER,lati=False)
        if r.random()<.16: F.bx(b-.12,b+.02,3.5,3.5+r.uniform(1.,2.6),.25,.95,INS)
def palazzo(n,T,w,d,piani,stile,seme):
    """palazzo intero (4 facciate) centrato nell'origine, fronte verso -y"""
    r=random.Random(seme);Q=Quadri();hz=4.4 if stile!="uffici" else 5.;hp=dict(classico=3.45,moderno=3.1,uffici=3.7)[stile];H=hz+piani*hp;FF=_facciate(Q,w,d);bal=r.choice((0,1,2));colonna=r.random()<.5
    for fi,F in enumerate(FF):
        W=F.W;_negozio(F,r,hz,PIE if stile=="classico" or r.random()<.5 else MET)
        if stile=="classico":
            nb=max(3,round(W/3.05));L=W/nb;F.bx(-.12,W+.12,hz-.10,hz+.22,0,.24,PIE)
            for p in range(piani):
                z=hz+p*hp;ap=0;ga=r.random();ult=p==piani-1;hh=1.95 if p<piani-1 else 1.45
                for i in range(nb):
                    if ap<=0: ap=r.choice((1,2,2,3));ga=r.random()
                    ap-=1;c=(i+.5)*L;fr=(p in(0,1) and nb%2 and i==nb//2) or (bal==1 and i%3==1 and not ult) or (bal==2 and p==1);a,b=c-.58,c+.58;c0,c1=(z+.10 if fr else z+.92),z+.92+hh-.25
                    F.buco(i*L,(i+1)*L,z,z+hp,a,b,c0,c1,.24,INTO,(r.random(),ga,p),0,PIE)
                    F.bx(a-.13,a,c0,c1,0,.05,PIE,sopra=False,sotto=False);F.bx(b,b+.13,c0,c1,0,.05,PIE,sopra=False,sotto=False);F.bx(a-.2,b+.2,c1,c1+(.26 if p<2 else .14),0,.16 if p<2 else .07,PIE)
                    if not fr: F.bx(a-.18,b+.18,c0-.10,c0,0,.14,PIE)
                    if seme%3 and not(p==0):
                        for s0 in((a-.13-.56,a-.13),(b+.13,b+.13+.56)): F.bx(s0[0],s0[1],c0+.02,c1-.02,.03,.075,PER,sopra=False,sotto=False)
                    if fr: q=1.05;F.bx(c-q,c+q,z-.06,z+.08,0,.92,PIE);_ringhiera(F,c-q+.03,c+q-.03,z+.08,.88)
            F.bx(-.18,W+.18,H-.22,H,0,.30,PIE);F.bx(-.40,W+.40,H,H+.18,0,.55,PIE);F.bx(-.55,W+.55,H+.18,H+.34,0,.72,PIE)
        elif stile=="moderno":
            nb=max(3,round(W/3.6));L=W/nb;nastro=fi in(0,2) and bal
            for p in range(piani):
                z=hz+p*hp;ga=r.random()
                for i in range(nb):
                    if r.random()<.55: ga=r.random()
                    a,b=i*L+.45,(i+1)*L-.45;c0=z+(.12 if nastro else .85);F.buco(i*L,(i+1)*L,z,z+hp,a,b,c0,z+2.55,.20,INTO,(r.random(),ga,p),0,INTO)
                    if not nastro: F.bx(a-.06,b+.06,c0-.07,c0,0,.10,PIE)
                if nastro:
                    F.bx(.3,W-.3,z-.12,z+.06,0,1.45,PIE)
                    if colonna: F.bx(.3,W-.3,z+.06,z+.98,1.36,1.44,INTO if r.random()<.6 else PIE)
                    else: _ringhiera(F,.35,W-.35,z+.06,1.42,.24)
                    for i in range(nb):
                        if r.random()<.45: u=r.uniform(i*L+.6,(i+1)*L-.9);h_=r.uniform(.5,1.5);F.bx(u,u+r.uniform(.4,1.1),z+.06+(.5 if colonna else 0),z+.4+h_,.8,1.25,VER)
                    if nb>3 and r.random()<.8:
                        for i in range(0,nb,2): F.bx(i*L-.04 if i else .3,i*L+.06 if i else .4,z+.06,z+hp-.12,0,1.3,PIE,sopra=False,sotto=False)
            F.bx(-.05,W+.05,H-.1,H+.95,-.28,.10,INTO)
        else:
            nb=max(4,round(W/3.0));L=W/nb
            for p in range(piani):
                z=hz+p*hp;ga=r.random()
                for i in range(nb):
                    if r.random()<.30: ga=r.random()
                    F.r(i*L,(i+1)*L,z+.95,z+hp,0,FIN,fin=(r.random(),ga,p),mis=(L,hp-.95,1))
                F.bx(0,W,z,z+.95,0,.05,MET,lati=False)
            for i in range(nb+1): u=min(max(i*L,.05),W-.05);F.bx(u-.05,u+.05,hz,H,0,.24,FER,sopra=False,sotto=False)
            F.bx(-.1,W+.1,H-.05,H+1.2,-.3,.14,MET)
    # tetto
    if stile=="classico":
        o=.62;h=min(w,d)*.21;x,y=w/2+o,d/2+o;z=H+.34;k=min(x,y);cx=max(0,x-k);cy=max(0,y-k);A=(-cx,-cy,z+h);B_=(cx,cy,z+h);C=[(-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)];S1=math.hypot(k,h)
        if w>=d: Q.q(C[0],C[1],B_,A,COP,uv=[(0,0),(2*x,0),(2*x-k,S1),(k,S1)]);Q.q(C[2],C[3],A,B_,COP,uv=[(0,0),(2*x,0),(2*x-k,S1),(k,S1)]);Q.q(C[1],C[2],B_,B_,COP,uv=[(0,0),(2*y,0),(y,S1),(y,S1)]);Q.q(C[3],C[0],A,A,COP,uv=[(0,0),(2*y,0),(y,S1),(y,S1)])
        else: Q.q(C[1],C[2],B_,A,COP,uv=[(0,0),(2*y,0),(2*y-k,S1),(k,S1)]);Q.q(C[3],C[0],A,B_,COP,uv=[(0,0),(2*y,0),(2*y-k,S1),(k,S1)]);Q.q(C[0],C[1],A,A,COP,uv=[(0,0),(2*x,0),(x,S1),(x,S1)]);Q.q(C[2],C[3],B_,B_,COP,uv=[(0,0),(2*x,0),(x,S1),(x,S1)])
        for i in range(r.randint(3,6)): cx_,cy_=r.uniform(-w*.36,w*.36),r.uniform(-d*.28,d*.28);zz=z+h*(1-max(abs(cx_)/x,abs(cy_)/y));Q.box(cx_-.4,cx_+.4,cy_-.3,cy_+.3,zz-.5,zz+1.7,INTO);Q.box(cx_-.5,cx_+.5,cy_-.4,cy_+.4,zz+1.7,zz+1.85,PIE)
        for sy in(-1,1):
            for i in range(int(w/6)):
                if r.random()<.62: u=-w/2+3+i*6+r.uniform(-.5,.5);yy=sy*(d/2-1.1);zz=z+h*(1-abs(yy)/y);F=Facciata(Q,(u-.75,yy) if sy<0 else (u+.75,yy),(1,0) if sy<0 else (-1,0),(0,sy),1.5);F.buco(0,1.5,zz-.4,zz+1.55,.2,1.3,zz+.15,zz+1.35,.05,INTO,(r.random(),r.random(),9),0);Q.box(u-.75,u+.75,min(yy,yy-sy*2.6),max(yy,yy-sy*2.6),zz-.4,zz+1.55,INTO,mt=COP) if False else Q.box(u-.95,u+.95,min(yy+sy*.2,yy-sy*2.9),max(yy+sy*.2,yy-sy*2.9),zz+1.55,zz+1.72,COP,sotto=True);[Q.q((u+k_*.75,yy,zz-.4),(u+k_*.75,yy-sy*2.7,zz-.4),(u+k_*.75,yy-sy*2.7,zz+1.55),(u+k_*.75,yy,zz+1.55),INTO) for k_ in(-1,1)]
        ax=r.uniform(-w*.3,w*.3);Q.box(ax-.03,ax+.03,-.03,.03,z+h-.3,z+h+2.6,FER);[Q.box(ax-.55+.06*i,ax+.55-.06*i,-.02,.02,z+h+1.6+i*.22,z+h+1.64+i*.22,FER) for i in range(5)]
    else:
        z=H-.1;Q.q((-w/2,-d/2,z),(w/2,-d/2,z),(w/2,d/2,z),(-w/2,d/2,z),PIA);a,b=w*r.uniform(.22,.36),d*r.uniform(.2,.3)
        FA=_facciate(Q,2*a,2*b)
        for F in FA:
            nb=max(2,round(F.W/2.6));L=F.W/nb
            for i in range(nb): F.buco(i*L,(i+1)*L,z,z+3.2,i*L+.25,(i+1)*L-.25,z+.3,z+2.6,.12,INTO,(r.random(),r.random(),9),0)
        Q.box(-a-.5,a+.5,-b-.5,b+.5,z+3.2,z+3.45,PIA,sotto=True);Q.box(-a*.5,a*.3,-b*.6,b*.5,z+3.45,z+5.4,MET,mt=PIA)
        for i in range(r.randint(5,9)):
            x,y=r.uniform(-w/2+1.4,w/2-1.4),r.choice((-1,1))*r.uniform(b+1.2,d/2-1.);e,f,g=r.uniform(.4,1.2),r.uniform(.35,.8),r.uniform(.6,1.7);Q.box(x-e,x+e,y-f,y+f,z,z+g,MET if r.random()<.6 else VER)
        if stile=="moderno":
            for i in range(9): u=-w/2+.8+i*(w-1.6)/8;Q.box(u-.07,u+.07,-d/2+1.,-d/2+1.14,z+2.55,z+2.68,LUC)
            for u in(-w/2+.8,0,w/2-.8): Q.box(u-.04,u+.04,-d/2+1.02,-d/2+1.10,z,z+2.6,FER)
    o=Q.fine(n,T);o["H"]=H;return o
def torre(n,T,w,d,piani,seme,corona=True,hz=9.):
    """grattacielo di vetro: solai, montanti, corona accesa"""
    r=random.Random(seme);Q=Quadri();hp=3.8;H=hz+piani*hp;tipo=seme%3
    for F in _facciate(Q,w,d):
        W=F.W;nb=round(W/3.0);L=W/nb
        for i in range(max(2,nb//2)): a=i*W/max(2,nb//2);b=a+W/max(2,nb//2);F.buco(a,b,0,hz,a+.3,b-.3,.2,hz-1.4,.5,MET,(r.random(),.2,0),2,MET)
        for p in range(piani):
            z=hz+p*hp;ga=r.random();pie=r.random()<.16
            for i in range(nb):
                if r.random()<(.05 if pie else .26): ga=r.random()*(.3 if pie else 1)
                F.r(i*L,(i+1)*L,z+.7,z+hp,0,FIN,fin=(r.random(),ga,p),mis=(L,hp-.7,1))
            F.bx(0,W,z,z+.7,0,.10 if tipo else .45,MET if tipo else PIE,lati=False)
        if tipo!=0:
            for i in range(nb+1): u=min(max(i*L,.07),W-.07);F.bx(u-.07,u+.07,hz-.5,H+2.5,0,.38,MET,sotto=False)
        F.bx(-.2,W+.2,hz-1.,hz-.2,0,.6,MET)
        if corona: F.bx(-.3,W+.3,H+2.2,H+2.55,-.2,.5,INS);F.r(0,W,H,H+2.2,-.1,MET)
    Q.q((-w/2,-d/2,H+1.),(w/2,-d/2,H+1.),(w/2,d/2,H+1.),(-w/2,d/2,H+1.),PIA);Q.box(-w*.22,w*.22,-d*.2,d*.2,H+1,H+5.5,MET);Q.box(-.15,.15,-.15,.15,H+5.5,H+16,MET);o=Q.fine(n,T);o["H"]=H;return o
def albero(n,T,seme,lucine=True,h=9.):
    """platano spoglio d'inverno, con le lucine di Natale"""
    r=random.Random(seme);Q=Quadri();L=[]
    def ramo(p,q,a,b):
        p,q=Vector(p),Vector(q);d=(q-p).normalized();u=d.orthogonal().normalized();v=d.cross(u);k=5 if a>.04 else 3;c=[(u*math.cos(t)+v*math.sin(t)) for t in [2*math.pi*i/k for i in range(k)]]
        for i in range(k): j=(i+1)%k;Q.q(tuple(p+c[i]*a),tuple(p+c[j]*a),tuple(q+c[j]*b),tuple(q+c[i]*b),TRO)
    def cresci(p,d,l,a,liv):
        q=p+d*l;ramo(p,q,a,a*.68)
        for i in range(int(l/.42)): L.append(p.lerp(q,(i+r.random())/(l/.42))+Vector((r.uniform(-1,1),r.uniform(-1,1),r.uniform(-.6,.6)))*(a+.06))
        if liv==0: return
        for i in range(3 if liv>1 else 2): e=Vector((r.uniform(-1,1),r.uniform(-1,1),r.uniform(.15,.9))).normalized();cresci(p.lerp(q,r.uniform(.62,1.)),(d*.55+e*.75).normalized(),l*r.uniform(.58,.80),a*.60,liv-1)
    cresci(Vector((0,0,0)),Vector((r.uniform(-.04,.04),r.uniform(-.04,.04),1)).normalized(),h*.36,.17,4)
    if lucine:
        for p in L[::2]:
            if p.z>1.6: x,y,z=p;e=.042;Q.q((x-e,y,z),(x,y-e,z),(x+e,y,z),(x,y+e,z),LUC);Q.q((x-e,y,z-e),(x+e,y,z-e),(x+e,y,z+e),(x-e,y,z+e),LUC);Q.q((x,y-e,z-e),(x,y+e,z-e),(x,y+e,z+e),(x,y-e,z+e),LUC)
    return Q.fine(n,T)
# ================================================================ migliaia di copie con un oggetto solo
def istanze(n,modelli,P,rz=0.,sc=1.,idx=None,rot=None):
    """P (n,3); rz (n) o rot (n,3); sc (n) o (n,3); idx quale modello. Ritorna l'oggetto (o.data = punti: si aggiornano con aggiorna())"""
    P=np.asarray(P,np.float32).reshape(-1,3);N=len(P);col=bpy.data.collections.new(n+"_m")
    for i,o in enumerate(modelli):
        for c in list(o.users_collection): c.objects.unlink(o)
        o.name=f"{n}_{i:03d}";col.objects.link(o)
    me=bpy.data.meshes.new(n);me.vertices.add(N);me.vertices.foreach_set("co",P.ravel())
    for k,t in(("rot","FLOAT_VECTOR"),("sca","FLOAT_VECTOR"),("idx","INT")): me.attributes.new(k,t,"POINT")
    o=link(bpy.data.objects.new(n,me));g=bpy.data.node_groups.new("ist_"+n,"GeometryNodeTree");g.interface.new_socket(name="G",in_out="INPUT",socket_type="NodeSocketGeometry");g.interface.new_socket(name="G",in_out="OUTPUT",socket_type="NodeSocketGeometry")
    a=g.nodes.new("NodeGroupInput");b=g.nodes.new("NodeGroupOutput");ci=g.nodes.new("GeometryNodeCollectionInfo");ci.inputs["Collection"].default_value=col;ci.inputs["Separate Children"].default_value=True;ci.inputs["Reset Children"].default_value=True;ip=g.nodes.new("GeometryNodeInstanceOnPoints");ip.inputs["Pick Instance"].default_value=True
    def at(k,t): q=g.nodes.new("GeometryNodeInputNamedAttribute");q.data_type=t;q.inputs["Name"].default_value=k;return q.outputs["Attribute"]
    for x,y in((a.outputs[0],ip.inputs["Points"]),(ci.outputs[0],ip.inputs["Instance"]),(at("idx","INT"),ip.inputs["Instance Index"]),(at("rot","FLOAT_VECTOR"),ip.inputs["Rotation"]),(at("sca","FLOAT_VECTOR"),ip.inputs["Scale"]),(ip.outputs[0],b.inputs[0])): g.links.new(x,y)
    o.modifiers.new("i","NODES").node_group=g;aggiorna(o,None,rz,sc,idx if idx is not None else 0,rot);return o
def aggiorna(o,P=None,rz=None,sc=None,idx=None,rot=None):
    me=o.data;N=len(me.vertices)
    if P is not None: me.vertices.foreach_set("co",np.asarray(P,np.float32).ravel())
    if rot is not None or rz is not None: R=np.zeros((N,3),np.float32);R[:,2]=0 if rz is None else rz;R=R if rot is None else np.asarray(rot,np.float32);me.attributes["rot"].data.foreach_set("vector",R.ravel())
    if sc is not None: s=np.asarray(sc,np.float32);s=np.broadcast_to(s.reshape(-1,1) if s.ndim==1 else s,(N,3));me.attributes["sca"].data.foreach_set("vector",np.ascontiguousarray(s).ravel())
    if idx is not None: me.attributes["idx"].data.foreach_set("value",np.broadcast_to(np.asarray(idx,np.int32),(N,)).copy())
    me.update()
# ================================================================ auto leggere (dai modelli veri, senza interni)
MOD=("bmw_x1_2016","tesla_model3_2017","mini_countryman_2016","toyota_corolla_2014","volvo_ex30_2024")
def _auto_npz(mod,tri=15000):
    f=f"{TC}/{mod}.npz"
    if os.path.exists(f): return np.load(f)
    c,ob=importa(f"{A}/ox/{mod}.glb","tmp_"+mod);bpy.context.scene.collection.children.link(c);bpy.context.view_layer.update();V_=[];F_=[];M_=[];k0=0;G=[]
    for o in ob:
        n=o.name.lower()
        if o.type!="MESH" or any(k in n for k in("branding","numberplate","license","interior","seat","steering_wheel","console","pedal","belt","airbag","engine","undercarriage","suspension","exhaust","mirror_inner")): continue
        G.append(o)
    tot=sum(len(o.data.loop_triangles) if o.data.loop_triangles else len(o.data.polygons) for o in G);q=min(1,tri/max(tot,1))
    for o in G:
        if len(o.data.polygons)>400 and q<1: d=o.modifiers.new("d","DECIMATE");d.ratio=max(q,.06)
    dg=bpy.context.evaluated_depsgraph_get()
    for o in G:
        e=o.evaluated_get(dg).to_mesh();e.calc_loop_triangles();nv=len(e.vertices);nt=len(e.loop_triangles)
        if not nt: continue
        v=np.empty(nv*3,np.float32);e.vertices.foreach_get("co",v);v=v.reshape(-1,3);W=np.array(o.matrix_world,np.float32);v=v@W[:3,:3].T+W[:3,3];t=np.empty(nt*3,np.int32);e.loop_triangles.foreach_get("vertices",t);mi=np.empty(nt,np.int32);e.loop_triangles.foreach_get("material_index",mi);cl=[];n=o.name.lower()
        for s in o.material_slots:
            k=(s.material.name if s.material else "").lower();x=2
            if "wheel" in n: x=2 if "rubber" in k or "black" in k else 6
            elif "light" in n and("low" in n or "high" in n or "day" in n) or "lowbeam" in k or "highbeam" in k or "lightday" in k: x=4
            elif "red" in k and("light" in k or "retro" in k or "transp" in k): x=5
            elif "paint" in k and "black" not in k: x=0
            elif "glass" in k: x=1
            elif "transparent" in k: x=4 if n.startswith("front") or v[:,0].mean()>0 else 5
            elif "chrome" in k or "alumin" in k or "mirror" in k: x=3
            cl.append(x)
        cl=np.array(cl or [2]);V_.append(v);F_.append(t.reshape(-1,3)+k0);M_.append(cl[np.minimum(mi,len(cl)-1)]);k0+=nv
    for o in list(c.objects): bpy.data.objects.remove(o,do_unlink=True)
    bpy.data.collections.remove(c);np.savez(f,v=np.concatenate(V_),f=np.concatenate(F_),m=np.concatenate(M_));print("auto leggera",mod,tot,"->",sum(len(x) for x in F_),flush=True);return np.load(f)
def _auto_mat(B,accese):
    s="_a" if accese else "_p"
    def vern(n,ramp):
        m,r,o=_mat(n+s);col=r.ramp(r.n("ShaderNodeObjectInfo").outputs["Random"],ramp,"CONSTANT");E=r.gr(B.luce).outputs["Luce"];p=r.n("ShaderNodeBsdfPrincipled");r._(p.inputs["Base Color"],col);p.inputs["Metallic"].default_value=.35;p.inputs["Roughness"].default_value=.30;p.inputs["Coat Weight"].default_value=1.;p.inputs["Coat Roughness"].default_value=.03;r._(p.inputs["Emission Color"],r.v("MULTIPLY",col,E));p.inputs["Emission Strength"].default_value=.85;k=r.gr(B.neb);r._(k.inputs[0],p.outputs[0]);r._(o.inputs[0],k.outputs[0]);return m
    def sem(n,col,ro,sp,em=.8):
        return _opaco(B,n+s,col,ro,sp,ao=False)
    v=vern("vernice_m",[(0,(.60,.60,.58)),(.18,(.30,.31,.33)),(.36,(.030,.031,.034)),(.55,(.10,.105,.115)),(.70,(.020,.045,.120)),(.80,(.30,.018,.016)),(.88,(.42,.40,.34)),(.95,(.03,.075,.06))])
    if accese: a=_emis(B,"fari_acc",(.90,.95,1),48.);b=_emis(B,"coda_acc",(1,.03,.015),14.)
    else: a=sem("fari_spenti",(.35,.37,.40),.05,1.);b=sem("coda_spenta",(.16,.006,.006),.08,1.)
    return [v,sem("vetri_auto",(.010,.012,.015),.02,2.2),sem("gomma_auto",(.016,.016,.017),.4,.6),sem("cromo_auto",(.30,.31,.32),.12,3.),a,b,sem("cerchi",(.18,.185,.19),.25,2.)]
def auto_leggere(B,accese=False):
    M=_auto_mat(B,accese);R=[]
    for mod in MOD:
        z=_auto_npz(mod);me=bpy.data.meshes.new(mod);f=z["f"];n=len(f);v=z["v"];me.vertices.add(len(v));me.vertices.foreach_set("co",v.ravel());me.loops.add(3*n);me.loops.foreach_set("vertex_index",f.ravel().astype(np.int32));me.polygons.add(n);me.polygons.foreach_set("loop_start",np.arange(0,3*n,3,dtype=np.int32));me.polygons.foreach_set("material_index",z["m"].astype(np.int32));me.polygons.foreach_set("use_smooth",np.ones(n,bool));me.update(calc_edges=True)
        try: me.set_sharp_from_angle(angle=math.radians(38))
        except Exception: pass
        [me.materials.append(m) for m in M];R.append(bpy.data.objects.new(mod,me))
    return R
# ================================================================ la citta'
def _griglia(r,da,a,lmin,lmax,via):
    """tratti edificati [(inizio,fine)] lungo un asse"""
    x=da;o=[]
    while x<a: L=r.uniform(lmin,lmax);o.append((x,x+L));x+=L+via
    return o
def pianta(seme=7):
    """(r, colonne, righe): gli stessi isolati che costruisce Citta(seme=…), per sapere prima dove stanno le strade"""
    r=random.Random(seme);via=15.;dx=_griglia(r,13.5,430,50,74,via);sx=[(-b,-a) for a,b in _griglia(r,13.5,430,48,76,via)];return r,sx[::-1]+dx,_griglia(r,-300.,1000,56,84,16.)
class Citta:
    def __init__(s,S,seme=7,libero=(),auto=True,alberi=True,traffico=True,senza_auto=(),n_traffico=26,mappa_extra=(),ombre=True):
        t0=time.time();s.S=S;rn=np.random.default_rng(seme);S.world=None
        # pianta: viale lungo Y, isolati di misure diverse
        r,col,rig=pianta(seme)
        s.colonne,s.righe=col,rig;s.parallele=[(col[i][1]+col[i+1][0])/2 for i in range(len(col)-1)];s.traverse=[(rig[i][1]+rig[i+1][0])/2 for i in range(len(rig)-1)];s.isolati=[(a,b,c,d) for a,b in col for c,d in rig]
        # ---- lampioni, negozi -> mappa della luce
        L=[];rl=[]
        for j,y in enumerate(np.arange(-300,990,27.)):
            for sg in(-1,1): L.append((sg*9.6,y+(6 if sg>0 else -6),8.6,1.25));rl.append(0 if sg<0 else math.pi)
        for x in s.parallele:
            if abs(x)<1: continue
            for y in np.arange(-290,990,31.): L.append((x-4.9,y,7.4,.85));rl.append(0)
        for y in s.traverse:
            for x in np.arange(18,430,31.):
                for sg in(-1,1): L.append((sg*x,y-5.2,7.4,.85));rl.append(math.pi/2)
        L=np.array(L);s.lampioni=L
        # ---- auto parcheggiate
        AP=[]
        def fila(x0,y0,x1,y1,rz):
            n=int(math.hypot(x1-x0,y1-y0)/5.7)
            for i in range(n):
                if rn.random()<.80: k=(i+.5)/n;AP.append((x0+(x1-x0)*k+(rn.normal(0,.10) if y0!=y1 else rn.normal(0,.25)),y0+(y1-y0)*k+(rn.normal(0,.25) if y0!=y1 else rn.normal(0,.10)),rz+rn.normal(0,.018)+(math.pi if rn.random()<.12 else 0)))
        for c,d in rig:
            for x,sg in [(7.9,1),(-7.9,-1)]+[(q+k*3.6,k) for q in s.parallele if abs(q)>1 for k in(-1,1)]: fila(x,c+4,x,d-4,math.pi/2 if sg>0 else -math.pi/2)
        for y in s.traverse:
            for a,b in col:
                for k in(-1,1): fila(a+4,y+k*3.9,b-4,y+k*3.9,0 if k<0 else math.pi)
        AP=np.array(AP)
        for q in senza_auto: AP=AP[np.hypot(AP[:,0]-q[0],AP[:,1]-q[1])>q[2]]
        for q in libero: AP=AP[~((AP[:,0]>q[0]-1)&(AP[:,0]<q[1]+1)&(AP[:,1]>q[2]-1)&(AP[:,1]<q[3]+1))]
        s._lib=[q for q in s.isolati if any(a<(q[0]+q[1])/2<b and d<(q[2]+q[3])/2<e for a,b,d,e in libero)];s.auto_p=AP;B=s.B=Base_(s._mappa(L,AP if auto else AP[:0],mappa_extra),ombre);T=s.T=Tavola(B);s.v=B.v;s._cielo(S)
        # ---- suolo: asfalto, marciapiedi, cortili, strisce, binari
        Q=Quadri();E=2600
        g=mesh("asfalto",[(-E,-E,0),(E,-E,0),(E,E,0),(-E,E,0)],[(0,1,2,3)],T.asf);Q=Quadri()
        for a,b,c,d in s.isolati:
            m=4.5 if abs(a)<14 else 2.75;n=4.5 if abs(b)<14 else 2.75;Q.box(a-m,b+n,c-2.75,d+2.75,-.1,.15,0);(a,b,c,d) in s._lib or Q.q((a+12,c+12,.17),(b-12,c+12,.17),(b-12,d-12,.17),(a+12,d-12,.17),1)
        for y in s.traverse:
            for sg in(-1,1):
                for i in range(12): x=-8.2+i*1.42;Q.q((x,y+sg*7.4-1.6,.012),(x+.62,y+sg*7.4-1.6,.012),(x+.62,y+sg*7.4+1.6,.012),(x,y+sg*7.4+1.6,.012),2)
        for c,d in rig:
            y=c+3
            while y<d-5: [Q.q((x-.07,y,.011),(x+.07,y,.011),(x+.07,y+3.2,.011),(x-.07,y+3.2,.011),2) for x in(-3.1,3.1)];y+=7.5
            [Q.q((x-.06,c-1,.011),(x+.06,c-1,.011),(x+.06,d+1,.011),(x-.06,d+1,.011),2) for x in(-6.6,6.6)]
        for x in(-1.95,-.52,.52,1.95): Q.q((x-.045,-400,.014),(x+.045,-400,.014),(x+.045,1000,.014),(x-.045,1000,.014),3)
        o=Q.fine("suolo",T);o.data.materials.clear();[o.data.materials.append(m) for m in(T.mar,T.cor,T.str,T.rot)];link(o);s.suolo=o
        # ---- palazzi
        st=["classico","classico","moderno","classico","moderno","classico","uffici","classico","moderno","classico"];mo=[];nr=len(st);[mo.append(palazzo(f"riga{i}",T,18,12.5,(5,6,6,4,7,5,6,6,5,7)[i],e,20+i)) for i,e in enumerate(st)];ns=6;[mo.append(palazzo(f"ang{i}",T,14,14,(6,5,7,6,5,6)[i],("classico","classico","moderno","classico","moderno","uffici")[i],50+i)) for i in range(ns)]
        nt=6;[mo.append(torre(f"torre{i}",T,(24,30,21,27,36,24)[i],(24,21,21,27,18,30)[i],(26,19,34,22,15,41)[i],80+i)) for i in range(nt)];s.modelli=mo;K=[]
        def lib(x,y,q=8): return any(a-q<x<b+q and c-q<y<d+q for a,b,c,d in libero)
        def isolato(a,b,c,d,lon=1.):
            X,Y=(a+b)/2,(c+d)/2
            if lib(X,Y,-2): return
            cen=math.exp(-((X/230)**2+((Y-640)/210)**2));w,l=b-a,d-c
            if r.random()<.06+.62*cen and min(w,l)>42 and abs(Y-60)>150:
                n=r.choice((1,1,2));k=[(X,Y)] if n==1 else [(X-w*.24,Y-l*.2),(X+w*.24,Y+l*.22)]
                for q in k: K.append((*q,0,r.choice((0,math.pi/2)),1,1,r.uniform(.75,1.05) if cen<.3 else r.uniform(.95,1.45),nr+ns+r.randrange(nt)))
                return
            for x,y in((a+7,c+7),(b-7,c+7),(b-7,d-7),(a+7,d-7)): K.append((x,y,0,r.choice((0,1,2,3))*math.pi/2,1,1,r.uniform(.94,1.08),nr+r.randrange(ns)))
            for (x0,y0,x1,y1,rz) in((a+14,c,b-14,c,0),(b,c+14,b,d-14,math.pi/2),(b-14,d,a+14,d,math.pi),(a,d-14,a,c+14,-math.pi/2)):
                l_=math.hypot(x1-x0,y1-y0);n=max(1,round(l_/18.));e=l_/n
                for i in range(n):
                    k=(i+.5)/n;x,y=x0+(x1-x0)*k,y0+(y1-y0)*k;K.append((x-math.sin(rz)*6.25,y+math.cos(rz)*6.25,0,rz,e/18.,1,r.uniform(.92,1.10),r.randrange(nr)))
        for q in s.isolati: isolato(*q)
        # periferia lontana: file di palazzi piu' rade fino all'orizzonte
        for x in np.arange(-1500,1500,58.):
            for y in np.arange(-300,2300,62.):
                if abs(x)<445 and y<1015: continue
                if r.random()<.9: cen=math.exp(-((x/300)**2+((y-1250)/300)**2));to=r.random()<.05+.35*cen;K.append((x+r.uniform(-8,8),y+r.uniform(-8,8),0,r.choice((0,math.pi/2)),1 if to else 2.4,1 if to else 2.6,r.uniform(.8,1.3),nr+ns+r.randrange(nt) if to else r.randrange(nr)))
        K=np.array(K);s.palazzi=K;K=K[[not lib(k[0],k[1]) for k in K]];istanze("palazzi",mo,K[:,:3],K[:,3],K[:,4:7],K[:,7].astype(int))
        ro=[];[ro.append((k[0],k[1],mo[int(k[7])]["H"]*k[6]+16*k[6])) for k in K if k[7]>=nr+ns];ob=sfera("rosso",(0,0,0),.55,T.ros,8);istanze("luci_torri",[ob],ro)
        # ---- lampioni
        Q=Quadri();Q.box(-.09,.09,-.09,.09,.15,8.,FER);Q.box(-.05,1.9,-.05,.05,7.95,8.08,FER);Q.box(1.3,2.15,-.17,.17,7.84,7.98,FER,sotto=True);Q.q((1.36,.14,7.835),(2.1,.14,7.835),(2.1,-.14,7.835),(1.36,-.14,7.835),INS);p=Q.fine("palo",T);p.data.materials[INS]=T.lam;Q=Quadri();Q.box(1.42,2.04,-.12,.12,7.74,7.85,INS,sotto=True);v_=Q.fine("vetro",T);v_.data.materials[INS]=T.lam
        k=L[:,2]/8.6;PL=np.c_[L[:,0],L[:,1],0*k];PL=PL[[not lib(x,y,0) for x,y,_ in PL]] if len(libero) else PL;rl=np.array(rl);rl=rl if len(PL)==len(rl) else np.array([q for q,(x,y) in zip(rl,L[:,:2]) if not lib(x,y,0)]);kk=np.array([z/8.6 for x,y,z,_ in L if not(len(libero) and lib(x,y,0))]);istanze("lampioni",[p],PL,rl,np.c_[kk,kk,kk]);istanze("lampade",[v_],PL,rl,np.c_[kk,kk,kk])
        b=sfera("riflesso",(1.73,0,7.7),.85,T.lamb,10);b.data.transform(Matrix.Translation((1.73,0,7.6)));b.location=(0,0,0);b.visible_camera=False;b.visible_shadow=False;istanze("lampade_rif",[b],PL,rl,np.c_[kk,kk,kk])
        # ---- alberi del viale
        if alberi:
            al=[albero(f"albero{i}",T,i+3,i!=2) for i in range(4)];PA=[(sg*11.2,y+rn.normal(0,.3),.1) for sg in(-1,1) for y in np.arange(-290,990,9.) if min(abs(y-t) for t in s.traverse)>10 and min(abs(L[:len(np.arange(-300,990,27.))*2,1]-y))>2.6 and not lib(sg*11.2,y,1)];PA+=[(rn.uniform(a+16,b-16),rn.uniform(c+16,d-16),.1) for a,b,c,d in s.isolati for _ in range(3)];PA=np.array(PA);istanze("alberi",al,PA,rn.uniform(0,6.28,len(PA)),rn.uniform(.8,1.15,len(PA)),rn.integers(0,4,len(PA)))
        # ---- auto ferme e auto che vanno
        s.T_auto=[]
        if auto: am=auto_leggere(B);istanze("auto_ferme",am,np.c_[AP[:,:2],0*AP[:,0]],AP[:,2],1.,rn.integers(0,len(MOD),len(AP)))
        if traffico: s._traffico(n_traffico,rn)
        print(f"CITTA': {len(K)} palazzi, {len(AP)} auto, {len(L)} lampioni in {time.time()-t0:.1f}s",flush=True)
    def _mappa(s,L,AP,extra):
        """luce dei lampioni e delle vetrine sul suolo, ombre delle auto: un'immagine sola"""
        import hashlib
        h=hashlib.md5(np.ascontiguousarray(L).tobytes()+np.ascontiguousarray(AP).tobytes()+repr((s.isolati,s._lib,extra,"v5")).encode()).hexdigest()[:12];f=f"{TC}/mappa_{h}.exr"
        if not os.path.exists(f):
            x0,x1,y0,y1,p=LM;W,H=int((x1-x0)/p),int((y1-y0)/p);M=np.zeros((H,W,3),np.float32);R=int(46/p)
            def macchia(x,y,h_,k,col):
                i,j=(x-x0)/p,(y-y0)/p;i0,i1,j0,j1=max(0,int(i)-R),min(W,int(i)+R),max(0,int(j)-R),min(H,int(j)+R)
                if i1<=i0 or j1<=j0: return
                X=(np.arange(i0,i1)+.5-i)*p;Y=(np.arange(j0,j1)+.5-j)*p;d=X[None]**2+Y[:,None]**2;M[j0:j1,i0:i1]+=(k*(h_*h_/(d+h_*h_))**1.55)[...,None]*np.array(col,np.float32)
            for x,y,z,k in L: macchia(x+(1.7 if x<0 and abs(x)<10 else -1.7 if abs(x)<10 else 0),y,z*.95,k*2.25,(1,.55,.23))
            rr=np.random.default_rng(3)
            for a,b,c,d in [q for q in s.isolati if q not in s._lib]:      # vetrine e portoni: chiazze di colore sui marciapiedi
                for _ in range(16):
                    q=rr.integers(4);u=rr.random();x,y=((a+(b-a)*u,c-1),(b+1,c+(d-c)*u),(a+(b-a)*u,d+1),(a-1,c+(d-c)*u))[q];macchia(x,y,2.6,rr.uniform(.8,2.8),[(1,.72,.42),(1,.86,.68),(.62,.78,1),(1,.55,.25),(.72,.36,1),(1,.25,.2)][rr.choice(6,p=[.34,.26,.16,.12,.07,.05])])
            for e in extra: macchia(*e)
            for a,b,c,d in [q for q in s.isolati if q not in s._lib]:      # dentro i cortili la luce dei lampioni non arriva
                i0,i1,j0,j1=[int(np.clip(v,0,m)) for v,m in(((a+9-x0)/p,W),((b-9-x0)/p,W),((c+9-y0)/p,H),((d-9-y0)/p,H))];M[j0:j1,i0:i1]*=.16
            for x,y,rz in AP:
                i,j=(x-x0)/p,(y-y0)/p;q=6
                if not(q<i<W-q-1 and q<j<H-q-1): continue
                i0,j0=int(i)-q,int(j)-q;X=(np.arange(i0,i0+2*q+1)+.5-i)*p;Y=(np.arange(j0,j0+2*q+1)+.5-j)*p;c,n=math.cos(rz),math.sin(rz);u=X[None]*c+Y[:,None]*n;v=-X[None]*n+Y[:,None]*c;M[j0:j0+2*q+1,i0:i0+2*q+1]*=(1-.80*np.exp(-(u/2.35)**4-(v/1.02)**4))[...,None]
            im=bpy.data.images.new("m",W,H,float_buffer=True);a=np.ones((H,W,4),np.float32);a[...,:3]=M;im.colorspace_settings.name="Non-Color";im.pixels.foreach_set(a.ravel());im.filepath_raw=f+".tmp.exr";im.file_format="OPEN_EXR";im.save();bpy.data.images.remove(im);os.replace(f+".tmp.exr",f)
        im=bpy.data.images.load(f);im.colorspace_settings.name="Non-Color";return im
    def _cielo(s,S):
        def tinta(r,d):
            x,y,z=r.xyz(d);za=r.m("MAXIMUM",z,0.);q=r.add(za,.10);nu=r.noi(r.cb(r.m("DIVIDE",x,q),r.m("DIVIDE",y,q),3.),.85,6,.6);base=r.ramp(za,[(0,(.056,.035,.038)),(.07,(.034,.025,.037)),(.22,(.0155,.0145,.0290)),(.55,(.0055,.0062,.0135)),(1,(.0032,.0040,.0085))]);return r.v("ADD",base,r.sc((.052,.033,.040),r.mul(r.ss(nu,.44,.74),r.ss(za,.9,.05))))
        w=bpy.data.worlds.new("notte");S.world=w;w.use_nodes=True;t=w.node_tree;t.nodes.clear();r=R_(t);o=r.n("ShaderNodeOutputWorld");b=r.n("ShaderNodeBackground");r._(b.inputs[0],tinta(r,r.n("ShaderNodeTexCoord").outputs["Generated"]));s.cielo=b.inputs[1];b.inputs[1].default_value=1.;r._(o.inputs[0],b.outputs[0]);w.cycles.sampling_method="NONE"
        m,r,o=_mat("cupola");e=r.n("ShaderNodeEmission");r._(e.inputs[0],tinta(r,r.sc(r.n("ShaderNodeNewGeometry").outputs["Incoming"],-1.)));r._(e.inputs[1],r.add(.35,r.mul(r.gr(s.B.com).outputs["vita"],.65)));r._(o.inputs[0],e.outputs[0]);k=sfera("cupola",(0,300,-200),3900,m,48);k.visible_shadow=False;k.visible_diffuse=False;k.visible_glossy=False
    def regola(s,**k):
        for a,b in k.items(): s.v[a].default_value=float(b)
    def _traffico(s,n,rn):
        am=auto_leggere(s.B,True);s.tr=[];s.svolta=None
        for i in range(n): x=[1.9,4.85][i%2]*(1 if i%4<2 else -1);o=link(bpy.data.objects.new(f"traffico{i}",am[int(rn.integers(len(am)))].data));s.tr.append((o,x,rn.uniform(0,1020),rn.uniform(9.5,13.5)))
    def traffico(s,t):
        """auto che vanno. s.svolta=(y della traversa): il viale finisce li' e le auto girano (chi sale verso destra, chi scende arriva da destra)"""
        if not hasattr(s,"tr"): return []
        for o,x,q,v in s.tr:
            if s.svolta is None: y=(q+v*t)%1020;o.location=(x,y-260 if x>0 else 760-y,0);o.rotation_euler.z=math.pi/2 if x>0 else -math.pi/2;continue
            Y,R,a=s.svolta,7.,abs(x);yy=Y-2.4 if x>0 else Y+2.4;L1=yy-R+260;L2=math.pi*R/2;L3=400-(a+R if x>0 else R-a);k=(q*.8+v*t)%(L1+L2+L3);k=k if x>0 else L1+L2+L3-k
            if k<L1: p,g=(x,-260+k),math.pi/2
            elif k<L1+L2: w=(k-L1)/R;c=(x+R,yy-R);p,g=(c[0]-R*math.cos(w),c[1]+R*math.sin(w)),math.pi/2-w
            else: p,g=(x+R+k-L1-L2,yy),0.
            o.location=(*p,0);o.rotation_euler.z=g if x>0 else g+math.pi
        return [q[0] for q in s.tr]
    def scie(s,forza=1.):
        """scie di luce del traffico (posa lunga) su tutte le strade: bianche e rosse; prendono il blu dell'onda di Jarvis. Seguono il comando tempo"""
        B=s.B;m,r,o=_mat("nebb_scie");c=r.gr(B.com).outputs;u,v,_=r.xyz(r.n("ShaderNodeUVMap").outputs[0]);a,ve,ro=r.xyz(r.att("fin"));L=46.;ph=r.sub(r.m("DIVIDE",u,L),r.add(r.mul(c["tempo"],r.mul(ve,17./L)),r.mul(a,9.)));f=r.m("FRACT",ph);att=r.lt(r.bianco(r.cb(r.m("FLOOR",ph),r.mul(a,53.),1.))[0],.60);cor=r.m("EXPONENT",r.mul(r.sub(1.,f),-L/13.));bor=r.ss(r.m("ABSOLUTE",r.sub(v,.5)),.5,.05)
        lu=r.gr(B.luce).outputs["onda"];ac=r.gr(B.acc).outputs[0];col=r.v("ADD",r.sc(r.mix(ro,(1,.86,.66),(1,.035,.018)),r.mul(cor,att,r.mixf(ro,5.,4.2),ac)),r.sc((.10,.34,1.),r.mul(lu,5.)));e=r.n("ShaderNodeEmission");r._(e.inputs[0],col);r._(e.inputs[1],r.mul(bor,forza,r.ss(r.n("ShaderNodeCameraData").outputs["View Distance"],16.,52.)));tr=r.n("ShaderNodeBsdfTransparent");ad=r.n("ShaderNodeAddShader");r._(ad.inputs[0],e.outputs[0]);r._(ad.inputs[1],tr.outputs[0]);r._(o.inputs[0],ad.outputs[0]);Q=Quadri();rr=random.Random(5)
        def st(x0,y0,x1,y1,ro_):
            n=max(1,round(math.hypot(x1-x0,y1-y0)));dx,dy=(x1-x0)/n,(y1-y0)/n;w=.30;se=rr.random()
            Q.q((x0-dy*w,y0+dx*w,.7),(x1-dy*w,y1+dx*w,.7),(x1+dy*w,y1-dx*w,.7),(x0+dy*w,y0-dx*w,.7),0,uv=[(0,0),(n,0),(n,1),(0,1)],fin=(se,1,ro_))
        for x in(1.3,2.5,4.3,5.4): st(x,-300,x,1000,1);st(-x,1000,-x,-300,0)
        for x in s.parallele:
            if abs(x)>1: st(x+1.2,-300,x+1.2,1000,1);st(x-1.2,1000,x-1.2,-300,0)
        for y in s.traverse: st(-430,y-1.6,430,y-1.6,0);st(430,y+1.6,-430,y+1.6,1)
        o=Q.fine("nebb_scie",s.T);o.data.materials.clear();o.data.materials.append(m);link(o);o.visible_shadow=False;return o
def schermo_griglia(n,w,h,B,passo=.0556,vicino=(9.,24.)):
    """maglia dei pixel LED davanti a uno schermo: righe e colonne scure e giunti dei moduli; svanisce da lontano"""
    m,r,o=_mat(n);u,v,_=r.xyz(r.n("ShaderNodeUVMap").outputs[0]);d=r.n("ShaderNodeCameraData").outputs["View Distance"];X,Y=r.mul(u,w),r.mul(v,h);g=lambda q,p_,a,b:r.ss(r.m("ABSOLUTE",r.sub(r.m("FRACT",r.m("DIVIDE",q,p_)),.5)),a,b);px=r.mul(r.m("MAXIMUM",g(X,passo,.24,.44),g(Y,passo,.24,.44)),r.ss(d,vicino[1],vicino[0]),.36);mo=r.mul(r.m("MAXIMUM",g(X,w/round(w/.96),.487,.494),g(Y,h/round(h/.96),.487,.494)),r.ss(d,70.,16.),.20);k=r.m("MAXIMUM",px,mo)
    di=r.n("ShaderNodeEmission");di.inputs[0].default_value=(.004,.005,.007,1);tr=r.n("ShaderNodeBsdfTransparent");mx=r.n("ShaderNodeMixShader");r._(mx.inputs[0],k);r._(mx.inputs[1],tr.outputs[0]);r._(mx.inputs[2],di.outputs[0]);r._(o.inputs[0],mx.outputs[0]);q=piano(n,w,h,m);q.visible_shadow=False;q.visible_glossy=False;return q
def colonna(C,x,y,raggio=2.9,alto=330.,col=(.10,1,.36)):
    """fascio di luce verticale: cilindri che si schiariscono al centro, polvere che sale, cerchio a terra. Ritorna dict(k=socket forza, h=socket altezza, base=socket, obj)"""
    B=C.B;m,r,o=_mat("nebb_colonna");ge=r.n("ShaderNodeNewGeometry");px,py,pz=r.xyz(ge.outputs["Position"]);nx,ny,nz=r.xyz(ge.outputs["True Normal"]);ix,iy,iz=r.xyz(ge.outputs["Incoming"]);li=r.m("SQRT",r.add(r.mul(ix,ix),r.mul(iy,iy),1e-4));fa=r.m("ABSOLUTE",r.m("DIVIDE",r.add(r.mul(nx,ix),r.mul(ny,iy)),li));k=r.n("ShaderNodeValue");h=r.n("ShaderNodeValue");b=r.n("ShaderNodeValue");tm=r.gr(B.com).outputs["tempo"]
    st=r.noi(r.cb(r.mul(px,1.7),r.mul(py,1.7),r.sub(r.mul(pz,.055),r.mul(tm,1.3))),1.6,3,.6);cop=r.n("ShaderNodeObjectInfo").outputs["Object Index"];e=r.n("ShaderNodeEmission");e.inputs[0].default_value=(*col,1);al=r.mul(r.m("POWER",fa,2.4),r.add(.35,r.mul(st,1.3)),r.ss(pz,h.outputs[0],r.sub(h.outputs[0],30.)),r.mixf(r.ss(pz,1.6,13.),b.outputs[0],1.),r.ss(pz,alto,alto*.25),r.sub(1.,ge.outputs["Backfacing"]));r._(e.inputs[1],r.mul(al,k.outputs[0]));tr=r.n("ShaderNodeBsdfTransparent");ad=r.n("ShaderNodeAddShader");r._(ad.inputs[0],e.outputs[0]);r._(ad.inputs[1],tr.outputs[0]);r._(o.inputs[0],ad.outputs[0]);O=[]
    for i,q in enumerate((raggio,raggio*.42)): c=cil(f"nebb_colonna{i}",(x,y,alto/2+.05),q,alto,m,64);bm=c.data;c.visible_shadow=False;O.append(c)
    m2,r,o=_mat("nebb_cerchio");u,v,_=r.xyz(r.n("ShaderNodeUVMap").outputs[0]);d=r.mul(r.m("SQRT",r.add(r.m("POWER",r.sub(u,.5),2.),r.m("POWER",r.sub(v,.5),2.))),12.);an=r.add(r.m("EXPONENT",r.mul(r.m("POWER",r.m("DIVIDE",r.sub(d,3.35),.07),2.),-1.)),r.mul(r.m("EXPONENT",r.mul(r.m("POWER",r.m("DIVIDE",r.sub(d,3.35),.55),2.),-1.)),.16));k2=r.n("ShaderNodeValue");e=r.n("ShaderNodeEmission");e.inputs[0].default_value=(*col,1);r._(e.inputs[1],r.mul(an,k2.outputs[0]));tr=r.n("ShaderNodeBsdfTransparent");ad=r.n("ShaderNodeAddShader");r._(ad.inputs[0],e.outputs[0]);r._(ad.inputs[1],tr.outputs[0]);r._(o.inputs[0],ad.outputs[0]);g=mesh("nebb_cerchio",[(x-6,y-6,.022),(x+6,y-6,.022),(x+6,y+6,.022),(x-6,y+6,.022)],[(0,1,2,3)],m2,uv=[(0,0),(1,0),(1,1),(0,1)]);g.visible_shadow=False
    for q in(k,h,b,k2): q.outputs[0].default_value=0
    return dict(k=k.outputs[0],h=h.outputs[0],base=b.outputs[0],cerchio=k2.outputs[0],obj=O+[g])
def cartellini(C,testi,mis=1.72,cifre=(.70,.85,1),bordo=(.13,.38,1),f=(3.4,3.0),nome="cart"):
    """cartelli di prezzo luminosi (oggetti da dare a istanze): lastra scura, bordo e cifre accese, gambo di luce fino al tetto dell'auto. Origine in fondo al gambo, fronte +X"""
    B=C.B;lu=_emis(B,nome+"_cifre",cifre,f[0],neb=False,acceso=False);bo=_emis(B,nome+"_bordo",bordo,f[1],neb=False,acceso=False);fo=_emis(B,nome+"_lastra",tuple(.0025+.022*q*q for q in bordo),1.,neb=False,acceso=False);R=[]
    for i,t in enumerate(testi):
        o=scritta("tmp",t,mis,None);bpy.context.view_layer.update();me=bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()));me.transform(o.matrix_world);v=np.empty(len(me.vertices)*3,np.float32);me.vertices.foreach_get("co",v);v=v.reshape(-1,3);bpy.data.objects.remove(o,do_unlink=True);l=v[:,1].max()-v[:,1].min();v[:,1]-=(v[:,1].max()+v[:,1].min())/2;z=2.75;v[:,2]+=z-(v[:,2].max()+v[:,2].min())/2;v[:,0]=.05;W,H=l/2+.62,1.13
        n=len(me.polygons);lt=[tuple(p.vertices) for p in me.polygons];V=[tuple(q) for q in v];F_=list(lt);M=[0]*n
        def rett(x,a,b,c_,d,k): j=len(V);V.extend([(x,a,c_),(x,b,c_),(x,b,d),(x,a,d)]);F_.append((j,j+1,j+2,j+3));M.append(k)
        rett(0,-W,W,z-H,z+H,2);e=.085
        for a,b,c_,d in((-W,W,z-H,z-H+e),(-W,W,z+H-e,z+H),(-W,-W+e,z-H,z+H),(W-e,W,z-H,z+H)): rett(.04,a,b,c_,d,1)
        o=mesh(f"{nome}{i}",V,F_,lu);o.data.materials.append(bo);o.data.materials.append(fo);o.data.polygons.foreach_set("material_index",M);o.visible_shadow=False;R.append(o)
    return R
class Pioggia:
    """pioggia fine attorno alla telecamera: P=Pioggia(C); in luci(t): P.stato(t,cam.location)"""
    def __init__(s,C,n=1500,box=(30,30,20),forza=.55):
        B=C.B;m,r,o=_mat("nebb_pioggia");E=r.gr(B.luce).outputs["Luce"];e=r.n("ShaderNodeEmission");r._(e.inputs[0],r.v("ADD",(.22,.27,.38),r.sc(E,.5)));e.inputs[1].default_value=forza*.21;tr=r.n("ShaderNodeBsdfTransparent");mx=r.n("ShaderNodeAddShader");r._(mx.inputs[0],tr.outputs[0]);r._(mx.inputs[1],e.outputs[0]);r._(o.inputs[0],mx.outputs[0]);w,h=.0062,.42;g=mesh("goccia",[(-w,0,-h),(w,0,-h),(w,0,h),(-w,0,h),(0,-w,-h),(0,w,-h),(0,w,h),(0,-w,h)],[(0,1,2,3),(4,5,6,7)],m);g.visible_shadow=False;g.visible_glossy=False;s.b=np.array(box,float);s.p=np.random.default_rng(4).random((n,3))*s.b;s.o=istanze("nebb_pioggia",[g],s.p,0.,1.,None,np.tile([.05,.03,0.],(n,1)))
    def stato(s,t,c):
        c=np.array(c,float);q=s.p+np.array([-.4,.25,-9.6])*t;q=(q-c+s.b/2)%s.b-s.b/2;d=np.linalg.norm(q,axis=1);aggiorna(s.o,q+c,None,np.clip((d-2.4)/1.5,0,1)*np.clip((s.b[0]/2-d*.62)/3,0,1))
