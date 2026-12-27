"""giardinieri.py · giardino di una casa in collina: incolto (prima) e curato (dopo), stessa inquadratura, piu' tre dettagli.
./blender.sh rip/giardinieri.py nomi scala campioni [cartella]   nomi: prima,dopo,prima_l,dopo_l,prof,prof_l,d1,d2,d3,g00..g23"""
import sys,os
N_=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));sys.path[:0]=[N_+"/src"]
import mondo as MO
from mondo import *
from mondo import _mix,_mat,_img
from comune_v1 import cicli,mira,sviluppa,vetro
CAR=N_+"/rip/giard_tex";USC=N_+"/web/m/giardinieri";os.makedirs(CAR,exist_ok=True);os.makedirs(USC,exist_ok=True)
AZ,EL=206.,25.   # sole
HD=False
# ------------------------------------------------------------------ geometria fitta
def _uvs(me,U): l=me.uv_layers.new(name="UVMap");l.data.foreach_set("uv",U.astype(np.float32).ravel())
def foglie2(n,C,D,mis,m,seme=0,larg=.55,su=None):
    """foglie vere: 8 vertici, piegate sulla nervatura, punta che cade; UV (0..1)"""
    g=np.random.default_rng(seme+77);N=len(C);D=D/np.maximum(1e-6,np.linalg.norm(D,axis=1,keepdims=True));r=g.normal(size=(N,3))
    if su is not None: r=np.cross(su+g.normal(0,.45,(N,3)),D)
    U=np.cross(D,r) if su is None else r;U/=np.maximum(1e-6,np.linalg.norm(U,axis=1,keepdims=True));W=np.cross(D,U);s=mis*g.uniform(.6,1.3,(N,1));w=s*larg*.5;c=g.uniform(-.05,.28,(N,1))
    P=lambda a,b,k:C+D*s*a+U*w*b+W*(w*k*.45*abs(b)-s*c*a*a)
    if HD:   # da vicino: contorno morbido
        tt=(.10,.26,.44,.62,.80,.92);ww=(.50,.90,1.,.86,.52,.24);R=[P(0,0,0)]+[P(t_,b*q_,1) for t_,q_ in zip(tt,ww) for b in(-1,0,1)]+[P(1,0,0)];uv=np.array([(.5,0)]+[(.5+.5*b,t_) for t_ in tt for b in(-1,0,1)]+[(.5,1)]);f=[(0,2,1),(0,3,2)]
        for i in range(5):
            j=1+3*i;f+=[(j,j+1,j+4),(j,j+4,j+3),(j+1,j+2,j+5),(j+1,j+5,j+4)]
        f=np.array(f+[(16,17,19),(17,18,19)]);F=(np.arange(N)[:,None,None]*20+f[None]).reshape(-1,3);o=mesh_np(n,np.stack(R,1).reshape(-1,3),F,m,True,agg=False);_uvs(o.data,np.tile(uv[f].reshape(-1,2),(N,1)));return o
    V=np.stack([P(0,0,0),P(.33,0,0),P(.68,0,0),P(1,0,0),P(.30,1,1),P(.68,.80,1),P(.30,-1,1),P(.68,-.80,1)],1).reshape(-1,3)
    f=np.array([(0,1,4),(0,6,1),(4,1,2),(4,2,5),(6,7,2),(6,2,1),(5,2,3),(7,3,2)]);F=(np.arange(N)[:,None,None]*8+f[None]).reshape(-1,3)
    o=mesh_np(n,V,F,m,True,agg=False);uv=np.array([(.5,0),(.5,.33),(.5,.68),(.5,1),(1,.3),(.9,.68),(0,.3),(.1,.68)]);_uvs(o.data,np.tile(uv[f].reshape(-1,2),(N,1)));return o
MO.foglie=foglie2
def fili(n,B,h,w,pieg,m,seg=3,seme=0):
    """fili d'erba: B basi (N,3), h altezze, w larghezze, pieg (N,2) quanto si piegano (frazione dell'altezza)"""
    g=np.random.default_rng(seme+5);N=len(B);a=g.random(N)*6.283;U=np.stack([np.cos(a),np.sin(a),0*a],1);V=[];h=np.asarray(h)*np.ones(N);w=np.asarray(w)*np.ones(N);k=np.concatenate([pieg,np.zeros((N,1))],1);kk=np.minimum(.8,(pieg**2).sum(1)*.45)
    q=lambda t:B+np.stack([0*a,0*a,h*(t-kk*t*t)],1)+k*h[:,None]*t*t
    for i in range(seg): t=i/seg;l=(w*(1-t**2.2*.75)*.5)[:,None]*U;V+=[q(t)-l,q(t)+l]
    V.append(q(1.));V=np.stack(V,1).reshape(-1,3);f=[]
    for i in range(seg-1): j=2*i;f+=[(j,j+1,j+3),(j,j+3,j+2)]
    j=2*(seg-1);f.append((j,j+1,j+2));f=np.array(f);u=np.array([(e%2,(e//2)/seg) for e in range(2*seg)]+[(.5,1)]);F=(np.arange(N)[:,None,None]*(2*seg+1)+f[None]).reshape(-1,3);o=mesh_np(n,V,F,m,True,agg=False);_uvs(o.data,np.tile(u[f].reshape(-1,2),(N,1)));return o,q
def unisci(n,L):
    """una mesh sola da piu' oggetti (non collegati), tutto in numpy"""
    ms=[];CO=[];LV_=[];LS=[];MI=[];UV=[];nv=nl=0
    for o in L:
        d=o.data;a=np.empty(len(d.vertices)*3,np.float32);d.vertices.foreach_get("co",a);l=np.empty(len(d.loops),np.int32);d.loops.foreach_get("vertex_index",l);s=np.empty(len(d.polygons),np.int32);d.polygons.foreach_get("loop_start",s);i=np.empty(len(s),np.int32);d.polygons.foreach_get("material_index",i);u=np.zeros(len(l)*2,np.float32)
        if d.uv_layers: d.uv_layers[0].data.foreach_get("uv",u)
        for m in d.materials:
            if m not in ms: ms.append(m)
        j=np.array([ms.index(m) for m in d.materials],np.int32);CO.append(a);LV_.append(l+nv);LS.append(s+nl);MI.append(j[i]);UV.append(u);nv+=len(d.vertices);nl+=len(l)
    me=bpy.data.meshes.new(n);me.vertices.add(nv);me.vertices.foreach_set("co",np.concatenate(CO));me.loops.add(nl);me.loops.foreach_set("vertex_index",np.concatenate(LV_));LS=np.concatenate(LS);me.polygons.add(len(LS));me.polygons.foreach_set("loop_start",LS);me.polygons.foreach_set("use_smooth",np.ones(len(LS),bool));[me.materials.append(m) for m in ms];me.polygons.foreach_set("material_index",np.concatenate(MI));_uvs(me,np.concatenate(UV));me.update(calc_edges=True);return bpy.data.objects.new(n,me)
# ------------------------------------------------------------------ materiali vivi
def verde(n,c1,c2,c3=None,luc=.42,lucido=.09,ru=.34,macro=0,vena=0.,sc=.8):
    """foglia: tinta diversa per ogni foglia, chiazze larghe, luce che passa attraverso, velo lucido"""
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");g=t.nodes.new("ShaderNodeNewGeometry");k=_mat(t,"MULTIPLY_ADD",g.outputs["Random Per Island"],.62,_mat(t,"MULTIPLY_ADD",rumore(t,sc,2,.6,g.outputs["Position"]).outputs[0],.9,-.26))
    pt=[(.12,c1),(.62,c2)]+([(.97,c3)] if c3 else []);c=rampa(t,k,pt).outputs[0];nor=None
    if macro or vena:
        s=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(t.nodes.new("ShaderNodeTexCoord").outputs["UV"],s.inputs[0]);u=s.outputs[0]
        if vena: c=_mix(t,"MIX",_mat(t,"MULTIPLY",_mat(t,"LESS_THAN",_mat(t,"ABSOLUTE",_mat(t,"SUBTRACT",u,.5)),.045),vena),c,tuple(min(1,q*2.1+.02) for q in c2))
        if macro: st=_mat(t,"MULTIPLY_ADD",_mat(t,"SINE",_mat(t,"MULTIPLY",u,62.)),.5,.5);c=_mix(t,"MULTIPLY",.35,c,rampa(t,st,[(0,.45),(1,1.15)]).outputs[0]);bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.35;bu.inputs["Distance"].default_value=.0004;t.links.new(st,bu.inputs["Height"]);nor=bu.outputs[0]
    d=t.nodes.new("ShaderNodeBsdfDiffuse");tr=t.nodes.new("ShaderNodeBsdfTranslucent");gl=t.nodes.new("ShaderNodeBsdfGlossy");gl.inputs["Roughness"].default_value=ru
    if nor: [t.links.new(nor,q.inputs["Normal"]) for q in(d,gl)]
    t.links.new(c,d.inputs[0]);t.links.new(_mix(t,"MULTIPLY",1.,c,(1.75,1.75,.55)),tr.inputs[0]);a=t.nodes.new("ShaderNodeMixShader");a.inputs[0].default_value=luc;t.links.new(d.outputs[0],a.inputs[1]);t.links.new(tr.outputs[0],a.inputs[2]);fr=t.nodes.new("ShaderNodeFresnel");fr.inputs[0].default_value=1.4;e=t.nodes.new("ShaderNodeMixShader");t.links.new(_mat(t,"MULTIPLY_ADD",fr.outputs[0],.55 if lucido else .18,lucido*.35,cl_=True),e.inputs[0]);t.links.new(a.outputs[0],e.inputs[1]);t.links.new(gl.outputs[0],e.inputs[2]);t.links.new(e.outputs[0],o.inputs[0]);return m
def terriccio(n,c1=(.030,.018,.010),c2=(.095,.058,.032),sc=26.,forte=.9,dist=.02):
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];f=rumore(t,sc,5,.72,P).outputs[0];t.links.new(rampa(t,f,[(.32,c1),(.70,c2)]).outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.95;bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=forte;bu.inputs["Distance"].default_value=dist;t.links.new(f,bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def cotto(n,c=(.52,.225,.115)):
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];a=rumore(t,7,5,.65,P).outputs[0];f=rumore(t,90,3,.6,P).outputs[0];k=rampa(t,a,[(.30,tuple(q*.62 for q in c)),(.52,c),(.74,(min(1,c[0]*1.25+.05),c[1]*1.5+.05,c[2]*1.7+.06))]).outputs[0];t.links.new(_mix(t,"MULTIPLY",.5,k,rampa(t,f,[(.35,.6),(.6,1.1)]).outputs[0]),b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.82
    bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.35;bu.inputs["Distance"].default_value=.002;t.links.new(f,bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
# ------------------------------------------------------------------ piante
rg=np.random.default_rng
def pelle(facce,N,g):
    """punti a caso su rettangoli [(origine,u,v,normale)]"""
    A_=np.array([np.linalg.norm(np.cross(f[1],f[2])) for f in facce]);i=g.choice(len(facce),N,p=A_/A_.sum());O,U,V,n=[np.array([f[k] for f in facce],float)[i] for k in range(4)];return O+U*g.random((N,1))+V*g.random((N,1)),n
def getti(P,Nn,N,g,l0,l1,su=1.):
    """rametti ribelli che escono dalla pelle"""
    i=g.integers(0,len(P),N);B=P[i];d=Nn[i]*.55+g.normal(0,.35,(N,3))+np.array([0,0,su]);d/=np.linalg.norm(d,axis=1,keepdims=True);l=g.uniform(l0,l1,(N,1))*g.uniform(.4,1,(N,1));C=[];D=[]
    for t in np.linspace(.08,1,13): C.append(B+d*l*t+np.array([0,0,-.10])*l*t*t+g.normal(0,.006,(N,3)));D.append(d*.7+g.normal(0,.6,(N,3)))
    return np.concatenate(C),np.concatenate(D),(B,d,l)
def siepe2(n,L,h,d,m,mc,dens=5200,mis=.030,seme=0,testa=0,sel=0,md=None):
    """modulo di siepe lungo Y centrato nell'origine. sel=1: lasciata andare"""
    g=rg(seme);F=[((-d/2,-L/2,0),(0,L,0),(0,0,h),(-1,0,0)),((d/2,-L/2,0),(0,L,0),(0,0,h),(1,0,0)),((-d/2,-L/2,h),(0,L,0),(d,0,0),(0,0,1))]
    if testa: F.append(((-d/2,-L/2,0),(d,0,0),(0,0,h),(0,-1,0)))
    N=int(sum(np.linalg.norm(np.cross(f[1],f[2])) for f in F)*dens);P,O=pelle(F,N,g);Q=P+O*g.normal(-.012,.012 if not sel else .05,(N,1))
    if sel: Q=Q+O*(.10*np.sin(P[:,1:2]*4.4+seme)+.09*np.sin(P[:,2:3]*5.1+P[:,1:2]*3+seme*2))
    R=[foglie2(n+"f",Q,O*.75+g.normal(0,.62,(N,3))+np.array([0,0,.40]),mis*(1.15 if sel else 1),m,seme,.56,su=O+np.array([0,0,.5]))]
    if sel:
        C,D,_=getti(P,O,int(75*L*(h+d)),g,.18,.75);R.append(foglie2(n+"g",C,D,mis*1.45,m,seme+3,.5));q=g.random(N)<.07;R.append(foglie2(n+"s",Q[q]+O[q]*.02,O[q]+g.normal(0,.7,(q.sum(),3)),mis*1.2,md,seme+4,.5))
    B_=Costr(n+"_c");B_.box((0,0,(h-.05)/2),(d-.13,L-(.12 if testa else 0),h-.05),mc);R.append(B_.fine(agg=False));return unisci(n,R)
def palla(n,r,m,mc,N=17000,mis=.019,seme=0,sel=0,md=None):
    g=rg(seme);O=g.normal(0,1,(N,3));O/=np.linalg.norm(O,axis=1,keepdims=True);O[:,2]=np.abs(O[:,2]+.25)-.25;P=O*r*np.array([1,1,.96])*(1+g.normal(-.02,.018 if not sel else .07,(N,1)));P[:,2]+=r*.86
    R=[foglie2(n+"f",P,O*.8+g.normal(0,.6,(N,3))+np.array([0,0,.3]),mis,m,seme,.6,su=O)]
    if sel: C,D,_=getti(P,O,150,g,.12,.5);R.append(foglie2(n+"g",C,D,mis*1.7,m,seme+3,.5));q=g.random(N)<.25;R.append(foglie2(n+"s",P[q]*1.03,O[q]+g.normal(0,.7,(q.sum(),3)),mis*1.4,md,seme,.5))
    k=sfera(n+"c",(0,0,0),r*.93,mc,20);bpy.context.scene.collection.objects.unlink(k);k.data.transform(Matrix.Translation((0,0,r*.86)));R.append(k);return unisci(n,R)
def ortensia(n,m,mf,seme=0):
    """cespuglio con foglie larghe e palle di fiori a quattro petali"""
    g=rg(seme);N=520;O=g.normal(0,1,(N,3));O/=np.linalg.norm(O,axis=1,keepdims=True);O[:,2]=np.abs(O[:,2]);P=O*np.array([.40,.40,.52])*g.uniform(.72,1,(N,1))+np.array([0,0,.10]);R=[foglie2(n+"f",P,O+g.normal(0,.35,(N,3))+np.array([0,0,-.15]),.135,m,seme,.66,su=np.array([0,0,1.]))]
    K=15;a=np.arange(K)*2.399;z=np.linspace(.98,.22,K);q=np.sqrt(1-z*z);T_=np.stack([q*np.cos(a)*.43,q*np.sin(a)*.43,z*.56+.12],1)+g.normal(0,.03,(K,3));C=[];D=[]
    for c in T_:
        k=95;u=g.normal(0,1,(k,3));u/=np.linalg.norm(u,axis=1,keepdims=True);r=g.uniform(.070,.095);b=c+u*r*np.array([1,1,.82]);t1=np.cross(u,g.normal(size=(k,3)));t1/=np.linalg.norm(t1,axis=1,keepdims=True);t2=np.cross(u,t1)
        for e in(t1,t2,-t1,-t2): C.append(b);D.append(e+u*.25)
    R.append(foglie2(n+"p",np.concatenate(C),np.concatenate(D),.022,mf,seme+1,.95));R.append(fili(n+"st",g.normal(0,.05,(40,3))*np.array([1,1,0]),.55,.008,g.normal(0,.6,(40,2)),m,3)[0]);return unisci(n,R)
def lavanda(n,ms,mf,seme=0,ns=210,sc=1.,ap=9.,di=.16):
    g=rg(seme);B=np.stack([g.normal(0,.05,ns),g.normal(0,.05,ns),0*g.random(ns)],1)*sc;h=g.uniform(.38,.60,ns)*sc;k=B[:,:2]/sc*ap+g.normal(0,di,(ns,2));o,q=fili(n+"s",B,h,.0035*sc,k,ms,4,seme);C=[];D=[];u=q(1.)-q(.82);u/=np.linalg.norm(u,axis=1,keepdims=True)
    for t in np.linspace(.80,1.02,9):
        for _ in range(4): C.append(q(t)+g.normal(0,.0035*sc,(ns,3)));D.append(u*.7+g.normal(0,.55,(ns,3)))
    b=420;a=g.random(b)*6.283;e=np.stack([np.cos(a),np.sin(a),g.uniform(.4,1.6,b)],1);return unisci(n,[o,foglie2(n+"f",np.concatenate(C),np.concatenate(D),.017*sc,mf,seme,.55),foglie2(n+"b",e*np.array([.05,.05,.02])*sc,e,.17*sc,ms,seme+2,.10)])
# ------------------------------------------------------------------ cielo e luce
def cielo(sat=1.,forza_=1.,tinta=(1,1,1)):
    w=bpy.data.worlds.new("w");bpy.context.scene.world=w;w.use_nodes=True;t=w.node_tree;b=t.nodes["Background"];i=t.nodes.new("ShaderNodeTexEnvironment");i.image=bpy.data.images.load(CAR+"/cielo.png");i.interpolation="Cubic";h=t.nodes.new("ShaderNodeHueSaturation");h.inputs["Saturation"].default_value=sat;t.links.new(i.outputs[0],h.inputs["Color"]);t.links.new(_mix(t,"MULTIPLY",1.,h.outputs[0],tinta),b.inputs[0]);b.inputs[1].default_value=forza_;w.cycles.sampling_method="MANUAL";w.cycles.sample_map_resolution=256;return b
def sole(e,col,ang=.012,az=AZ,el=EL):
    s=luce("sole","SUN",(0,0,50),e,col,ang);a,b=math.radians(az),math.radians(el);s.rotation_mode="QUATERNION";s.rotation_quaternion=Vector((-math.cos(b)*math.cos(a),-math.cos(b)*math.sin(a),-math.sin(b))).to_track_quat("-Z","Y");s.data.angle=ang;return s
# ------------------------------------------------------------------ casa
def casa(sel):
    x0,x1,Y,H=-1.7,10.4,8.,5.75;B=Costr("casa");mu=pbr("intonaco","PaintedPlaster017" if not sel else "PaintedPlaster015",3.2,(1.42,1.12,.80) if not sel else (1.15,.98,.76),r=.88,bump=.35,macchie=.10 if not sel else .42,mult=1.05);pi=pbr("pietra_c","Concrete036",1.6,(1.42,1.28,1.05),r=.8,bump=.5,macchie=.15);per=mat("persiana",(.115,.165,.125) if not sel else (.15,.17,.14),.5);inf=mat("infisso",(.70,.66,.58),.4);ve=vetro("vetro_c",(.80,.86,.86),.25);tenda=mat("tenda",(.72,.66,.56),.9);bui=mat("interno",(.10,.075,.05),.9);ott=mat("ferro",(.03,.028,.026),.42,.6)
    P=[(.62,1.55,.12,2.50),(4.25,1.9,.12,2.50),(7.75,1.9,.12,2.50)];S=[(.62,1.05,3.45,4.95),(4.25,1.05,3.45,4.95),(7.75,1.05,3.45,4.95)];bu=[(x-w/2-x0,x+w/2-x0,a,b) for x,w,a,b in P+S]
    B.parete((x0,Y,0),(1,0,0),(0,-1,0),x1-x0,H,bu,mu,.24,pi);B.quad((x0,Y+9,0),(x0,Y,0),(x0,Y,H),(x0,Y+9,H),mu);B.box(((x0+x1)/2,Y+.6,H/2),(x1-x0-.1,.05,H),bui)
    for a,b in((x0,P[0][0]-.95),(P[0][0]+.95,P[1][0]-1.1),(P[1][0]+1.1,P[2][0]-1.1),(P[2][0]+1.1,x1)): B.box(((a+b)/2,Y-.035,.28),(b-a,.07,.56),pi)
    B.box(((x0+x1)/2,Y-.03,3.02),(x1-x0+.06,.06,.16),pi);lu=emis("stanza",(1,.60,.27),1.5 if not sel else .12)
    for k,(x,w,a,b) in enumerate(P+S):
        for s_ in(-1,1): B.box((x+s_*(w/2+.06),Y-.03,(a+b)/2),(.12,.07,b-a+.02),pi)
        B.box((x,Y-.035,b+.07),(w+.32,.09,.15),pi)
        if k>2: B.box((x,Y-.07,a-.05),(w+.34,.20,.09),pi)
        y=Y+.15
        for q in(-w/2+.035,0,w/2-.035): B.box((x+q,y,(a+b)/2),(.07 if q else .11,.06,b-a),inf)
        for z in([a+.10 if k<3 else a+.04,b-.035]+([a+.92,a+1.62] if k<3 else [a+.55,a+1.0])): B.box((x,y,z),(w,.05,.20 if k<3 and z<a+.2 else .035 if a+.2<z<b-.1 else .07),inf)
        B.quad((x-w/2,y,a),(x+w/2,y,a),(x+w/2,y,b),(x-w/2,y,b),ve);B.quad((x-w/2-.2,Y+.55,a),(x+w/2+.2,Y+.55,a),(x+w/2+.2,Y+.55,b),(x-w/2-.2,Y+.55,b),lu if k in(0,1,2,4) else bui)
        n=9
        for s_ in(-1,1):
            for i in range(n): u=x+s_*(w/2-(i+.5)*w*.30/n);B.box((u,y+.10+.03*(i%2),(a+b)/2),(w*.30/n*1.15,.012,b-a),tenda,rz=.5*(-1)**i)
        if k>2:
            for s_ in(-1,1):
                c=x+s_*(w/2+.12+.29);z=(a+b)/2;h=b-a+.04
                for q in(-.26,.26): B.box((c+q,Y-.075,z),(.06,.04,h),per)
                for q in(-h/2+.04,0,h/2-.04): B.box((c,Y-.075,z+q),(.5,.04,.08),per)
                for i in range(22): B.box((c,Y-.075,z-h/2+.08+i*(h-.16)/21),(.47,.045,.012),per,rx=.65)
    te=pbr("coppi_t","RoofingTiles014B",3.,(1.15,.92,.78),r=.85,bump=.8,macchie=.3);cp=[cotto("coppo%d"%i,c) for i,c in enumerate(((.46,.20,.11),(.56,.27,.16),(.40,.19,.12)))];le=pbr("travi","WoodSiding004",1.4,(1.9,1.5,1.15),r=.7,bump=.3);g=.62;sl=.40;r=random.Random(5)
    q=lambda x,d,z=0:(x,Y-g+d,H-.02+d*sl+z);B.quad(q(x0-g,0),q(x1+g,0),q(x1-3,6),q(x0+3,6),te);B.quad((x0-g,Y+10,H-.02),(x0-g,Y-g,H-.02),q(x0+3,6),(x0+3,Y+5.5,H+2.4),te);B.quad((x0-g,Y-g,H-.05),(x0-g,Y,H+.05),(x1+g,Y,H+.05),(x1+g,Y-g,H-.05),le)
    for i in range(int((x1-x0+1)/.62)): B.box((x0-.4+i*.62,Y-.31,H-.13),(.09,.66,.13),le)
    x=x0-g+.08
    while x<x1+g:
        for j in range(3): B.cil(q(x,-.05+j*.42,.045+j*.004),q(x,.45+j*.42,.03+j*.004),.088,r.choice(cp),9,.072)
        x+=.185
    ra=mat("rame",(.30,.17,.10),.4,.85);B.cil((x0-g,Y-g-.07,H-.045),(x1+g,Y-g-.07,H-.045),.07,ra,12);B.cil((x1-.2,Y-.10,0),(x1-.2,Y-.10,H-.1),.045,ra,12);B.box((3,Y+3.4,H+2.1),(.75,.6,1.7),mu);B.box((3,Y+3.4,H+3),(.95,.8,.10),pi)
    la=emis("lanterna",(1,.62,.28),9. if not sel else .0)
    for x in(-.62,1.86): B.box((x,Y-.10,2.42),(.03,.22,.03),ott);B.box((x,Y-.19,2.36),(.17,.17,.03),ott);B.box((x,Y-.19,2.10),(.13,.13,.02),ott);B.box((x,Y-.19,2.22),(.06,.06,.13),la);[B.box((x+a*.065,Y-.19+b*.065,2.23),(.012,.012,.25),ott) for a in(-1,1) for b in(-1,1)]
    pv=pbr("lastricato","PavingStones038",2.6,(1.85,1.60,1.28) if not sel else (.95,.95,.80),r=.7,bump=.5,macchie=.18 if not sel else .5);B.box(((x0+x1)/2-.4,Y-1.25,.055),(x1-x0+2,2.5,.13),pv);B.box(((x0+x1)/2-.4,Y-2.52,.06),(x1-x0+2.05,.10,.145),pi);B.fine()
def percorso():
    L=[];y=-8.9
    while y<5.15: x=1.0+.92*math.sin((y+8.6)*.30);dx=.92*.30*math.cos((y+8.6)*.30);L.append((x,y,-math.atan(dx)));y+=.76
    return L
def vaso(B,c,r,h,m,mt):
    R=r;B.giro([(0,.0),(R*.66,.0),(R*.70,.015),(R*.94,h*.80),(R*1.08,h*.82),(R*1.10,h*.97),(R*1.06,h),(R*.96,h),(R*.93,h*.86),(0,h*.86)],m,48,c);B.giro([(0,h*.93),(R*.95,h*.90)],mt,32,c)
# ------------------------------------------------------------------ giardino
def giardino(sel):
    """sel=0 dopo, 1 prima"""
    r=random.Random(11);g=rg(3);CP=lambda o,c,rz=0,s=1:inst(o,c,rz,s,n="v");al_=verde
    if sel: cielo(.30,1.05,(.92,.97,1.05));sole(1.55,(1,.90,.78),.16)
    else: cielo(1.05,.92);sole(8.2,(1,.69,.38),.013)
    casa(sel);te=terriccio("terra_g");nuc=mat("nucleo",(.010,.018,.006),1.)
    sotto=pbr("sotto","Prato",1.7,(.55,.75,.40) if not sel else (.95,.85,.55),r=.95,bump=.6,macchie=.3);mesh("suolo",[(-90,-40,-.01),(90,-40,-.01),(90,160,-.01),(-90,160,-.01)],[(0,1,2,3)],sotto)
    sec=al_("secco",(.16,.095,.035),(.33,.21,.085),(.46,.33,.16),luc=.3,lucido=.02)
    # ---- alberi di fondo
    fA=al_("f_quercia",(.022,.050,.010),(.060,.112,.020),(.135,.175,.030),sc=.35);fB=al_("f_acero",(.035,.070,.012),(.095,.150,.025),(.20,.21,.04),sc=.35);co=pbr("cort","Bark007",1.3,(.62,.52,.42),r=.9,bump=.9,macchie=.2);T1=MO.albero("qa",8.5,co,fA,3,"tiglio",24000,.21);T2=MO.albero("ac",7.5,co,fB,8,"tiglio",22000,.19);cy=al_("f_cip",(.010,.026,.008),(.026,.054,.014),(.055,.085,.022),luc=.18,sc=2.);T3=MO.albero("cip",7.4,co,cy,4,"cipresso",26000,.12)
    def alb(T_,x,y,k,rz): [CP(o,(x,y,-.05),rz,k) for o in T_]
    for i,(x,y,k) in enumerate(((-9.5,13,1.05),(-14,9,1.0),(-4.6,21,1.15),(-10,24,1.4),(-18,18,1.35),(1,25,1.35),(15,17,1.3),(14.5,8.5,1.05),(21,14,1.3),(-24,10,1.2),(-1.5,33,1.5),(-16,34,1.7),(8,30,1.6),(-26,30,1.8),(-6.2,17.5,.95),(-2.6,18.5,1.05),(-8.2,18.5,1.2),(-12.5,16,1.1))): alb(T1 if i%2 else T2,x,y,k,i*1.7)
    for x,y,k in((-6.9,-1.5,.78),(-6.9,1.4,.83),(-6.9,4.3,.80),(-6.9,7.2,.86),(-5.2,10.6,.92),(-3.3,11.2,.98)): alb(T3,x,y,k,x+y*3)
    alb(T2,-13.5,-11.5,.72,1.);alb(T1,-3,-24,1.1,2.);alb(T2,6,-22,1.2,.4)   # ombre e riflessi, fuori campo
    V=[];nx,ny=90,26
    for j in range(ny):
        for i in range(nx): x=-320+640*i/(nx-1);y=60+j*16;V.append((x,y,-1.2+32*(1-math.exp(-j*.12))*(.55+.45*math.sin(x*.011+1+j*.05)+.2*math.sin(x*.031+j*.2))))
    F=[(j*nx+i,j*nx+i+1,(j+1)*nx+i+1,(j+1)*nx+i) for j in range(ny-1) for i in range(nx-1)];hm,t,b=nodi("colline");P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];t.links.new(_mix(t,"MIX",.42,rampa(t,rumore(t,.05,6,.7,P).outputs[0],[(.36,(.030,.055,.018)),(.52,(.075,.10,.035)),(.68,(.17,.15,.065))]).outputs[0],(.36,.36,.38)),b.inputs["Base Color"]);b.inputs["Roughness"].default_value=1;mesh("colline",V,F,hm,liscio=True)
    # ---- prato
    if not sel:
        A1=al_("erba_c",(.060,.135,.018),(.115,.225,.030),(.19,.29,.05),luc=.45,ru=.5,lucido=.0,sc=.55);A2=al_("erba_s",(.044,.106,.014),(.086,.180,.025),(.145,.24,.042),luc=.45,ru=.5,lucido=.0,sc=.55);TT=[]
        for q,m,l in((0,A1,.55),(1,A2,-.55)):
            for k in range(3): N=11500;e=rg(20+k+7*q);TT.append(fili(f"zolla{q}{k}",np.stack([e.uniform(-.5,.5,N),e.uniform(-.5,.5,N),0*e.random(N)],1),e.uniform(.026,.043,N),.0042,np.stack([e.normal(0,.28,N),e.normal(l,.28,N)],1),m,3,k)[0])
        for i in range(-4,5):
            for j in range(-9,6):
                x,y=i+.4,j+.5
                if -3.6<=x<=3.75: CP(TT[(i%2)*3+r.randrange(3)],(x,y,0),0)
    else:
        A1=al_("erba_a",(.055,.090,.018),(.125,.165,.040),(.33,.27,.11),luc=.4,sc=.7);A3=al_("paglia",(.24,.17,.07),(.42,.32,.15),(.55,.45,.25),luc=.35,sc=.9);lb=al_("erbacce",(.035,.075,.016),(.075,.130,.028),(.15,.18,.05),sc=1.2);Z=[]
        for k in range(4):
            e=rg(40+k);N=2300;a=fili(f"sel{k}",np.stack([e.uniform(-.55,.55,N),e.uniform(-.55,.55,N),0*e.random(N)],1),e.gamma(5,.066,N).clip(.10,.80),e.uniform(.004,.009,N),e.normal(0,.55,(N,2))+e.normal(0,.2,2),A1,5,k)[0];N=300;b_,q=fili(f"pag{k}",np.stack([e.uniform(-.5,.5,N),e.uniform(-.5,.5,N),0*e.random(N)],1),e.uniform(.45,.95,N),.0038,e.normal(0,.35,(N,2)),A3,5,k+9);C=np.concatenate([q(t)+e.normal(0,.006,(N,3)) for t in np.linspace(.84,1.02,10)]);sp=foglie2(f"spi{k}",C,e.normal(0,.5,C.shape)+np.array([0,0,1.]),.026,A3,k,.35);N=110;a_=e.random(N)*6.283;c=e.uniform(-.45,.45,(9,2))[e.integers(0,9,N)];lg=foglie2(f"lar{k}",np.stack([c[:,0],c[:,1],0*a_+.02],1),np.stack([np.cos(a_),np.sin(a_),e.uniform(.4,1.8,N)],1),.26,lb,k,.34);Z.append(unisci(f"incolto{k}",[a,b_,sp,lg]))
        Lp=percorso()
        for i in range(-6,6):
            for j in range(-10,7):
                x,y=i+.4+r.uniform(-.2,.2),j+.5+r.uniform(-.2,.2);d=min(math.hypot(x-p[0],y-p[1]) for p in Lp);k=r.uniform(.72,1.18)*(.42 if d<.55 else .8 if d<.9 else 1)
                if y<-7.2: k*=.45
                if y>5.4 or x>4.6 or x<-4.9: continue
                CP(Z[r.randrange(4)],(x,y,-.01),r.uniform(0,6.28),(r.uniform(.95,1.15),r.uniform(.95,1.15),k))
        for x,y,k in((-1.2,5.75,.35),(2.4,5.7,.4),(4.9,5.8,.5),(3.5,7.7,.4),(-1.4,7.7,.5),(6.4,6.9,.35),(1.7,6.8,.18)): CP(Z[r.randrange(4)],(x,y,.10),r.random()*6,(.45,.35,k))
    # ---- vialetto di lastre
    pl=[pbr(f"lastra{i}","Concrete036",1.1+.3*i,tuple(q*(1 if not sel else .62) for q in c),r=.72,bump=.55,macchie=.12 if not sel else .5) for i,c in enumerate(((1.55,1.40,1.16),(1.38,1.26,1.06),(1.68,1.52,1.28)))]
    for i,(x,y,a) in enumerate(percorso()): box("lastra",(x+r.uniform(-.03,.03),y,.026 if not sel else .030+r.uniform(-.01,.012)),(1.30+r.uniform(-.08,.08),.60,.06),pl[i%3],.010,rz=a+r.uniform(-.02,.02)*(1 if not sel else 4))
    # ---- aiuole e siepi
    for x0,x1 in((-5.0,-3.55),(3.72,4.9)): mesh("aiuola",[(x0,-9.5,.012),(x1,-9.5,.012),(x1,5.45,.012),(x0,5.45,.012)],[(0,1,2,3)],te)
    fs=al_("f_siepe",(.022,.058,.010),(.052,.115,.018),(.125,.190,.032),lucido=.16,ru=.28,sc=1.4,vena=.35) if not sel else al_("f_siepe",(.026,.050,.012),(.060,.098,.022),(.15,.16,.045),lucido=.08,sc=1.1);fb=al_("f_bosso",(.028,.066,.012),(.062,.128,.022),(.15,.215,.045),lucido=.12,ru=.3,sc=2.)
    M=[siepe2(f"si{k}",1.,1.62 if not sel else 1.95,.78,fs,nuc,5600 if not sel else 3900,.034,k,k==3,sel,sec) for k in range(4)]
    for x in(-5.55,5.25):
        for j in range(15): y=-9.+j+.5;CP(M[3 if j==0 else r.randrange(3)],(x+(r.uniform(-.12,.12) if sel else 0),y,0),0 if j==0 or r.random()<.5 else math.pi,(1,1.005,1 if not sel else r.uniform(.85,1.18)))
    if not sel:
        ba=[siepe2(f"ba{k}",1.,.42,.36,fb,nuc,9500,.019,30+k,k==2,sel,sec) for k in range(3)]
        for j in range(15): CP(ba[2 if j==0 else r.randrange(2)],(-3.72,-9.+j+.5,0),0 if j==0 or r.random()<.5 else math.pi)
    BP=[palla(f"pa{k}",.42,fb if not sel else fs,nuc,17000 if not sel else 6000,.019 if not sel else .030,60+k,sel,sec) for k in range(2)]
    ml=al_("lav_s",(.075,.11,.055),(.14,.18,.095),(.21,.25,.15),luc=.3);mv=al_("lav_f",(.13,.085,.24),(.24,.17,.38),(.42,.33,.54),luc=.35,sc=3.);LV=[lavanda(f"lv{k}",ml if not sel else sec,mv if not sel else sec,80+k) for k in range(3)]
    fo=al_("f_ort",(.035,.085,.014),(.075,.150,.026),(.14,.21,.045),lucido=.1,vena=.7,sc=2.) if not sel else sec
    fio=[al_(f"fio{k}",*c,luc=.35,lucido=.02,sc=4.) if not sel else sec for k,c in enumerate((((.55,.58,.46),(.80,.80,.70),(.90,.88,.80)),((.50,.16,.28),(.72,.30,.42),(.85,.50,.58)),((.16,.20,.52),(.28,.34,.68),(.48,.50,.80))))];OR=[ortensia(f"or{k}",fo,fio[k%3],90+k) for k in range(3)]
    y=-8.6;i=0
    while y<5.1:
        x=4.28
        if i%2==0: CP(BP[(i//2)%2],(x,y,0),r.uniform(0,6),r.uniform(.94,1.04) if not sel else r.uniform(.9,1.35))
        else: [CP(r.choice(LV),(x+a,y+b,.0),r.uniform(0,6),r.uniform(.95,1.2)) for a,b in((-.20,-.22),(-.22,.20),(.12,.0),(.25,.30),(.24,-.32))]
        y+=.98;i+=1
    y=-8.4;i=0
    while y<5.2: CP(OR[i%3],(-4.45+(.16 if i%2 else -.12),y,0),r.uniform(0,6),r.uniform(1.05,1.3) if not sel else r.uniform(.8,1.2));y+=.90;i+=1
    # ---- olivo nel prato con il suo cerchio
    fu=al_("f_olivo",(.075,.10,.050),(.145,.180,.095),(.28,.31,.20),luc=.3,lucido=.14,ru=.35,sc=3.);xo,yo=-1.95,2.1
    for o in MO.albero("olivo",3.7,co,fu,21,"tiglio",30000,.075): CP(o,(xo,yo,0),.6)
    if not sel:
        cil("cerchio",(xo,yo,.012),.92,.03,te,48);[CP(LV[k%3],(xo+.62*math.cos(k*.698),yo+.62*math.sin(k*.698),.01),k*1.3,.78) for k in range(9)]
        tubo("bordo",[(xo+.95*math.cos(a*math.tau/60),yo+.95*math.sin(a*math.tau/60),.03) for a in range(60)],.022,mat("corten",(.20,.085,.04),.7,.4),chiuso=True)
        fe=mat("ferro_l",(.035,.032,.03),.45,.6);em=emis("faretto",(1,.66,.32),14.);B=Costr("paletti")
        for x,y in((2.95,-4.2),(2.75,.2),(-.05,-1.6),(1.7,4.4)): B.cil((x,y,0),(x,y,.44),.022,fe,14);B.cil((x,y,.44),(x,y,.455),.075,fe,24);B.cil((x,y,.405),(x,y,.438),.030,em,16)
        B.fine()
    else:
        a=g.random(1500)*6.283;CP(foglie2("poll",np.stack([.30*np.cos(a),.30*np.sin(a),g.uniform(0,1.1,1500)],1),g.normal(0,.5,(1500,3))+np.array([0,0,1.]),.085,fu,5,.25),(xo,yo,0))
    # ---- vasi, pergola
    B=Costr("vasi");ct=cotto("cotto_v");vaso(B,(-.62,6.72,.12),.30,.56,ct,te)
    if not sel: vaso(B,(1.88,6.72,.12),.30,.56,ct,te);[CP(BP[k],(x,6.72,.62),k,.80) for k,x in enumerate((-.62,1.88))];vaso(B,(2.75,6.1,.12),.20,.36,ct,te);CP(OR[0],(2.75,6.1,.44),1,.62)
    B.fine()
    if sel:
        B=Costr("vaso_r");vaso(B,(0,0,0),.30,.56,ct,te);o=B.fine();o.location=(1.55,6.35,.44);o.rotation_euler=(1.45,.1,.8);CP(LV[0],(-.62,6.72,.60),0,.9)
        e=rg(9);N=2600;C=np.concatenate([np.stack([e.uniform(-1.6,9,N),e.uniform(5.55,7.9,N),0*e.random(N)+.127],1),np.stack([e.uniform(-.2,2.8,1500),e.uniform(-8.5,5.4,1500),0*e.random(1500)+.066],1)]);link(foglie2("cadute",C,e.normal(0,1,C.shape)*np.array([1,1,.12]),.075,sec,3,.6,su=np.array([0,0,1.])))
        P=np.concatenate([np.stack([a,0*a+7.95,b],1) for a,b in((e.uniform(-1.75,-.25,5200),e.uniform(.1,5.4,5200)),(e.uniform(1.6,3.2,3000),e.uniform(.1,2.6,3000)))]);q=np.sin(P[:,0]*3.1+P[:,2]*1.3)+np.sin(P[:,2]*2.3-P[:,0]*4)+.8*np.sin(P[:,2]*5+P[:,0]*7)>-.05+.16*(P[:,2]-2);P=P[q];link(foglie2("edera",P+e.normal(0,.03,P.shape),np.array([0,-.5,-.5])+e.normal(0,.4,P.shape),.10,lb,3,.85,su=np.array([0,-1.,.3])))
    le=pbr("legno_p","Wood066",1.2,(1.05,.80,.58) if not sel else (.62,.60,.56),r=.62,bump=.35,macchie=.2);B=Costr("pergola")
    for x in(3.05,6.1,9.3): B.box((x,5.95,1.42),(.13,.13,2.6),le);B.box((x,6.95,2.80),(.09,2.3,.15),le)
    B.box((6.2,5.95,2.66),(7.0,.10,.16),le);[B.box((3.0+i*.45,6.95,2.93),(.05,2.55,.10),le) for i in range(15)];B.fine()
    e=rg(6);N=9000 if not sel else 15000;x=e.uniform(2.8,9.6,N);y=e.uniform(5.7,8,N);d=np.sin(x*2.3)+np.sin(y*3+x);q=d>(-.35 if not sel else -1.2);x,y=x[q],y[q];P=np.stack([x,y,3.02+e.normal(0,.07,len(x))+(.0 if not sel else .10)*e.random(len(x))],1);link(foglie2("glicine",P,e.normal(0,.6,P.shape)+np.array([0,-.2,-.1]),.10,fo if not sel else lb,2,.42))
    if not sel:
        C=[];D=[]
        for k in range(46):
            c=np.array([e.uniform(2.9,9.4),e.uniform(5.72,6.3),2.90]);l=e.uniform(.22,.42);n=170;t=e.random(n);w=.055*(1-t*.85);a=e.random(n)*6.283;C.append(c+np.stack([w*np.cos(a),w*np.sin(a),-l*t],1));D.append(np.stack([np.cos(a),np.sin(a),0*a-.4],1))
        link(foglie2("glic_f",np.concatenate(C),np.concatenate(D),.028,mv,4,.9))
        tk=pbr("teak","Wood066",.9,(1.1,.75,.48),r=.5,bump=.2);cu=mat("cuscino",(.74,.69,.60),.95);B=Costr("divano");x,y,z=5.1,7.1,.12;B.box((x,y,z+.30),(1.9,.75,.07),tk);B.box((x,y+.36,z+.58),(1.9,.06,.10),tk);[B.box((x+a*.92,y+b*.34,z+(.31 if b<0 else .33)),(.07,.07,.62 if b<0 else .66),tk) for a in(-1,1) for b in(-1,1)];[B.box((x+a*.92,y,z+.60),(.09,.76,.045),tk) for a in(-1,1)];B.box((x+2.0,y-.3,z+.36),(.9,.6,.05),tk);[B.box((x+2.0+a*.4,y-.3+b*.25,z+.17),(.05,.05,.34),tk) for a in(-1,1) for b in(-1,1)];B.fine()
        for a in(-.45,.45): box("cus",(x+a,y-.02,z+.42),(.87,.68,.15),cu,.05);c=box("sch",(x+a,y+.26,z+.68),(.82,.17,.44),cu,.06);c.rotation_euler.x=-.18
CAM=((.15,-9.7,1.92),(-.05,8,1.62))
def cam(S,da,a,lens,**k): c=bpy.data.cameras.new("c");o=link(bpy.data.objects.new("c",c));S.camera=o;c.clip_start=.01;c.clip_end=2000;c.dof.aperture_blades=8;mira(o,da,a,lens,**k);return o
# ------------------------------------------------------------------ dettagli
def fondo_verde(y0=2.2,kk=1.):
    """quinte sfocate dietro ai dettagli"""
    f1=verde("q1",(.030,.070,.012),(.085,.150,.024),(.20,.24,.05),sc=.6);co=mat("qc",(.12,.09,.06),.9);T1=MO.albero("qa",6.5,co,f1,3,"tiglio",15000,.22);r=random.Random(2)
    for i in range(16):
        x,y,z,k=-13+i*1.8+r.uniform(-.5,.5),y0+9+r.uniform(-1,5),i*1.3,r.uniform(.8,1.25)*kk
        for o in T1: inst(o,(x,y,-.3),z,k)
def rugiada(S):
    cielo(1.1,.75);sole(9.5,(1,.74,.42),.012,az=108,el=24);e=rg(4);A1=verde("lama",(.045,.125,.012),(.10,.235,.022),(.20,.33,.045),luc=.55,lucido=.14,ru=.22,macro=1,sc=9.)
    N=26000;y=e.uniform(-.36,1.6,N);x=e.uniform(-1,1,N)*(.22+.42*(y+.36));h=e.uniform(.035,.078,N)*(1-.25*(y<-.12));B=np.stack([x,y,0*x],1);k=e.normal(0,.38,(N,2))+np.array([.12,0]);link(fili("lame",B,h,e.uniform(.0026,.0046,N),k,A1,7,1)[0]);mesh("sotto",[(-4,-1,0),(4,-1,0),(4,9,0),(-4,9,0)],[(0,1,2,3)],terriccio("t",(.012,.022,.006),(.035,.055,.015)));mesh("lontano",[(-60,1.6,-.002),(60,1.6,-.002),(60,90,-.002),(-60,90,-.002)],[(0,1,2,3)],pbr("pr","Prato",1.6,(1.3,1.6,.7),r=.9,bump=.5));fondo_verde(34,1.15)
    aq=mat("acqua",(1,1,1),0,tr=1,ior=1.333);s0=sfera("goccia",(0,0,-9),1,aq,28);s0.visible_shadow=False;j=np.where((y>-.20)&(y<.26)&(np.abs(x)<.20)&(h>.05))[0];e.shuffle(j)
    for n_,i in enumerate(j[:1500]):
        t=1. if n_%4==0 else e.uniform(.45,.97);kk=min(.8,(k[i]**2).sum()*.45);p=B[i]+np.array([k[i,0]*h[i]*t*t,k[i,1]*h[i]*t*t,h[i]*(t-kk*t*t)]);r=e.uniform(.0015,.0027) if t==1. else .0006+.0019*e.random()**1.8;z=inst(s0,(p[0]+e.normal(0,.0006),p[1]-r*.5,p[2]+(r*.25 if t<1 else -r*.35)),0,(r,r,r*(1.06 if t==1. else .86)),n="goccia_i");z.visible_shadow=False
    S.cycles.transmission_bounces=5;S.cycles.max_bounces=7;return cam(S,(.012,-.44,.165),(0,.03,.058),62,f=5.6,fuoco=(0,-.03,.055))
def _lama(m,verso):
    P=[(-.030,-.011),(.02,-.014),(.10,-.012),(.20,-.006),(.262,.001),(.258,.005),(.20,.017),(.12,.026),(.05,.027),(.0,.020),(-.030,.012)];P=[(x,y*verso) for x,y in P];n=len(P);h=.0016;vs=[(x,y,z) for z in(-h,h) for x,y in P];fs=[tuple(range(n))[::-1],tuple(range(n,2*n))]+[(i,(i+1)%n,n+(i+1)%n,n+i) for i in range(n)];o=mesh("lama_c",vs,fs,m);k=o.modifiers.new("b","BEVEL");k.width=.0009;k.segments=2;return o
def legno_t(n,c1=(.30,.13,.045),c2=(.52,.27,.11),coat=.35):
    m,t,b=nodi(n);mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(6,70,70);t.links.new(t.nodes.new("ShaderNodeTexCoord").outputs["Object"],mp.inputs[0]);f=rumore(t,1.,5,.6,mp.outputs[0]).outputs[0];t.links.new(rampa(t,f,[(.32,c1),(.66,c2)]).outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.42;b.inputs["Coat Weight"].default_value=coat;b.inputs["Coat Roughness"].default_value=.18;return m
def acciaio(n,r=.26,c=(.60,.60,.59)):
    m,t,b=nodi(n);mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(30,900,30);t.links.new(t.nodes.new("ShaderNodeTexCoord").outputs["Object"],mp.inputs[0]);f=rumore(t,1.,3,.6,mp.outputs[0]).outputs[0];b.inputs["Base Color"].default_value=(*c,1);b.inputs["Metallic"].default_value=1;t.links.new(rampa(t,f,[(.3,r*.7),(.7,r*1.5)]).outputs[0],b.inputs["Roughness"]);return m
def cesoie(S):
    global HD;HD=True
    cielo(1.05,.85);sole(6.2,(1,.72,.42),.012,az=158,el=30);e=rg(8);nuc=mat("nucleo",(.012,.022,.007),1.);fs=verde("f_siepe",(.024,.066,.010),(.058,.135,.018),(.15,.23,.036),lucido=.2,ru=.25,sc=6.,vena=.6);H=1.2
    F=[((-1.3,-.40,H),(2.6,0,0),(0,.95,0),(0,0,1)),((-1.3,-.40,H-.75),(2.6,0,0),(0,0,.75),(0,-1,0))];N=36000;P,O=pelle(F,N,e);link(foglie2("sie",P+O*e.normal(-.010,.010,(N,1)),O*.7+e.normal(0,.6,(N,3))+np.array([0,0,.35]),.032,fs,3,.58,su=O+np.array([0,0,.4])));box("nuc",(0,.09,H-.42),(2.5,.86,.76),nuc)
    q=(P[:,0]>.10)&(O[:,2]>.5);C,D,(b,d,l)=getti(P[q],O[q],330,e,.10,.30,1.5);link(foglie2("get",C,D,.036,fs,5,.52));link(fili("ste",b,(l[:,0]*d[:,2]),.0028,d[:,:2]/np.maximum(.3,d[:,2:3]),verde("stelo",(.09,.14,.03),(.16,.20,.05)),4,2)[0])
    ac=acciaio("acc");ot=mat("ottone",(.62,.43,.18),.28,1);le=legno_t("manico",(.42,.16,.05),(.66,.33,.12));PV=vuoto("ces",(-.055,-.135,H+.052),(math.radians(-5),math.radians(-4),math.radians(28)))
    for v in(1,-1):
        G=vuoto("g",(0,0,.0018*v),(0,0,v*math.radians(17)));G.parent=PV;figlio(_lama(ac,-v),G)
        B=Costr("cod");B.tubo([(-.025,0,0),(-.07,v*.004,0),(-.11,v*.020,0),(-.15,v*.030,0)],.0062,ac,12);B.cil((-.150,v*.030,0),(-.185,v*.034,0),.0135,ot,24,.0150);figlio(B.fine(),G)
        B=Costr("man");B.giro([(0,0),(.0135,.0),(.0150,.03),(.0165,.10),(.0150,.17),(.0162,.215),(.0150,.232),(.008,.240),(0,.241)],le,28,asse="x");h=figlio(B.fine(),G);h.location=(-.184,v*.034,0);h.rotation_euler.z=math.pi-v*.115
    figlio(cil("perno",(0,0,.0045),.0105,.004,ot,32),PV);figlio(cil("vite",(0,0,.0075),.0055,.003,ac,6),PV)
    C=np.concatenate([np.stack([e.uniform(-.40,.18,46),e.uniform(-.38,.12,46),0*e.random(46)+H+.024],1),np.stack([e.uniform(-.24,.22,16),e.uniform(-.40,-.05,16),H+e.uniform(.06,.30,16)],1)]);D=e.normal(0,1,C.shape);D[:46,2]*=.15;link(foglie2("tag",C,D,.036,fs,9,.52,su=np.array([0,0,1.])));mesh("prato",[(-60,-9,0),(60,-9,0),(60,70,0),(-60,70,0)],[(0,1,2,3)],pbr("pr","Prato",1.6,(.9,1.15,.55),r=.9,bump=.5));HD=False;fondo_verde(3)
    return cam(S,(-.24,-1.12,H+.56),(-.085,-.10,H+.030),52,f=4.5,fuoco=(-.03,-.15,H+.04))
def vaso_terra(S):
    cielo(1.05,.80);sole(6.4,(1,.72,.42),.012,az=150,el=27);e=rg(12);te=terriccio("tv",(.022,.013,.008),(.085,.052,.030),60.,1.,.006);r=random.Random(3)
    lg=pbr("tavolo","Wood066",.85,(.92,.74,.56),r=.58,bump=.45,macchie=.3);[box("asse",(0,-.80+i*.176,-.022),(2.6,.170,.044),lg,.006) for i in range(9)]
    ct=cotto("cotto_g",(.56,.25,.13));B=Costr("vaso");vaso(B,(0,.05,0),.150,.265,ct,te)
    for k in range(3): B.giro([(q*.092,h+.045*k) for q,h in((.62,0),(.90,.10),(1.08,.105),(1.10,.140),(1.02,.142),(.94,.12),(.60,.02))],ct,40,(-.345,.24,0))
    B.fine()
    ms=verde("lv_s",(.085,.125,.055),(.16,.21,.10),(.25,.30,.17),luc=.35,sc=9.);mf=verde("lv_f",(.14,.065,.34),(.27,.14,.52),(.48,.32,.70),luc=.4,sc=14.);link(lavanda("lv",ms,mf,5,170,1.0,5.,.09)).location=(0,.05,.235);link(lavanda("lv2",ms,mf,9,40,.80,6.,.12)).location=(.03,.02,.235)
    n=90;V=[]
    def Zq(x,y): q=((x-.17)/.26)**2+((y+.16)/.15)**2;return .085*math.exp(-q*1.5)*(1+.18*math.sin(x*61+y*23)*math.sin(y*71))+.010*math.exp(-q*.5)-.0075
    for j in range(n):
        for i in range(n): x=-.42+1.1*i/(n-1);y=-.46+.72*j/(n-1);V.append((x,y,Zq(x,y)))
    mesh("mucchio",V,[(j*n+i,j*n+i+1,(j+1)*n+i+1,(j+1)*n+i) for j in range(n-1) for i in range(n-1)],te,liscio=True)
    zo=[]
    for k in range(5):
        o=sfera("zolla",(0,0,-9),1,te,14)
        for v in o.data.vertices: a=v.co.copy();v.co*=1+.28*math.sin(a.x*4+k)*math.sin(a.y*5+k*2)+.16*math.sin(a.z*9+a.x*7+k)
        zo.append(o)
    for _ in range(2600):
        x=r.gauss(.17,.17);y=r.gauss(-.16,.09);z=max(0,Zq(x,y));q=.0014+.0085*r.random()**4
        if math.hypot(x,y-.05)<.115+q or y<-.50: continue
        inst(zo[r.randrange(5)],(x,y,z+q*.4),0,q,n="z",rot=(r.random()*6,r.random()*6,r.random()*6))
    for _ in range(520):
        a=r.random()*6.28;d=.13*r.random()**.5;q=.0016+.006*r.random()**3;inst(zo[r.randrange(5)],(d*math.cos(a),.05+d*math.sin(a),.245+q*.2),0,q,n="z",rot=(r.random()*6,r.random()*6,0))
    ac=acciaio("acc_p",.30,(.50,.50,.49));nu,nv=15,22;V=[]
    for j in range(nv):
        t=j/(nv-1);w=.040*(1-t**3.2)**.6*(.86+.14*min(1,t*4))
        for i in range(nu): u=-1+2*i/(nu-1);V.append((t*.165,u*w,.022*(u*u)*(1-.5*t)))
    p=mesh("pala",V,[(j*nu+i,j*nu+i+1,(j+1)*nu+i+1,(j+1)*nu+i) for j in range(nv-1) for i in range(nu-1)],ac,liscio=True);k=p.modifiers.new("s","SOLIDIFY");k.thickness=.0018;G=vuoto("pal",(.245,-.205,.190),(0,math.radians(58),math.radians(162)));figlio(p,G);p.location=(.02,0,0)
    B=Costr("collo");B.tubo([(.035,0,.003),(.005,0,.004),(-.025,0,.020),(-.055,0,.026)],.0058,ac,14);B.cil((-.052,0,.0255),(-.075,0,.029),.0125,mat("ott",(.55,.38,.16),.3,1),24,.0135);figlio(B.fine(),G);B=Costr("man");B.giro([(0,0),(.0130,0),(.0158,.03),(.0172,.075),(.0150,.115),(.0140,.128),(0,.131)],legno_t("man_p"),28,asse="x");h=figlio(B.fine(),G);h.location=(-.074,0,.029);h.rotation_euler=(0,.15,math.pi)
    C=np.stack([e.uniform(-.5,.5,60),e.uniform(-.46,.1,60),0*e.random(60)+.004],1);link(foglie2("fc",C,e.normal(0,1,C.shape)*np.array([1,1,.06]),.016,mf,3,.6,su=np.array([0,0,1.])));fondo_verde(1);mesh("prato",[(-60,1,-.8),(60,1,-.8),(60,70,-.8),(-60,70,-.8)],[(0,1,2,3)],pbr("pr","Prato",1.6,(1.1,1.35,.60),r=.9,bump=.5))
    return cam(S,(.10,-1.62,.50),(.028,.0,.268),52,f=3.6,fuoco=(.03,-.08,.22))
# ------------------------------------------------------------------ resa
def scatta(S,nome,out,esp=0,peso=230,**k):
    S.render.filepath=f"/dev/shm/gia_{os.getpid()}.exr";t=time.time();bpy.ops.render.render(write_still=True);im=sviluppa(S.render.filepath,esp=esp,grana=.0,**k);os.remove(S.render.filepath);os.makedirs(out,exist_ok=True);im.save(f"{CAR}/{nome}_{im.size[0]}.png");salva(im,f"{out}/{nome}.webp",peso);print(f"FOTO {nome} {im.size} {time.time()-t:.0f}s",flush=True)
def salva(im,f,peso):
    q=82
    while True:
        im.save(f,quality=q,method=6)
        if os.path.getsize(f)/1024<peso or q<=26: break
        q-=4
    print(f"{os.path.getsize(f)/1024:.0f}KB q{q}",flush=True)
def profondita(S,nome,out,w,h):
    """distanza lungo l'asse della camera (Z), bianco = vicino"""
    from PIL import Image,ImageFilter
    m=bpy.data.materials.new("zz");m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");t.links.new(_mat(t,"DIVIDE",1.,t.nodes.new("ShaderNodeCameraData").outputs["View Z Depth"]),e.inputs[0]);t.links.new(e.outputs[0],o.inputs[0]);bg=S.world.node_tree.nodes["Background"].inputs[1];S.view_layers[0].material_override=m;f0=(S.cycles.samples,S.cycles.use_denoising,bg.default_value);S.cycles.samples=8;S.cycles.use_denoising=False;bg.default_value=0;S.render.resolution_x,S.render.resolution_y=w,h;S.render.filepath=f"/dev/shm/giaz_{os.getpid()}.exr";bpy.ops.render.render(write_still=True)
    im=bpy.data.images.load(S.render.filepath);im.colorspace_settings.name="Non-Color";a=np.empty(w*h*4,np.float32);im.pixels.foreach_get(a);bpy.data.images.remove(im);os.remove(S.render.filepath);a=a.reshape(h,w,4)[::-1,:,0];lo,hi=1/45,np.percentile(a,98.5);d=np.clip((a-lo)/(hi-lo),0,1)**.62;Image.fromarray((d*255).astype(np.uint8),"L").filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.GaussianBlur(1.6)).convert("RGB").save(f"{out}/{nome}.webp",quality=88,method=6);print("PROF",nome,flush=True);S.view_layers[0].material_override=None;S.cycles.samples,S.cycles.use_denoising,bg.default_value=f0
def fai_cielo():
    if os.path.exists(CAR+"/cielo.png"): return
    from PIL import Image
    a=np.array(Image.open(CAR+"/cielo_g.jpg"))[:,::-1];h,w=a.shape[:2];H=w//2;b=np.empty((H,w,3),np.uint8);b[:h]=a[:H];b[h:]=np.array([70,78,52],np.uint8);Image.fromarray(b).save(CAR+"/cielo.png")
def avvia(w,h,sp):
    S=reset();cicli(S,w,h,sp,rimb=4,blur=False);c=S.cycles;c.adaptive_threshold=.10;c.diffuse_bounces=2;c.transparent_max_bounces=6;c.sample_clamp_indirect=4;S.render.use_persistent_data=False;return S
MIS=dict(prima=(864,1296),dopo=(864,1296),prima_l=(1440,900),dopo_l=(1440,900),d1=(864,1080),d2=(864,1080),d3=(864,1080),prof=(540,810),prof_l=(960,600))
if __name__=="__main__":
    fai_cielo();nomi=sys.argv[1].split(",");sc=float(sys.argv[2]);sp=int(sys.argv[3]);out=sys.argv[4] if len(sys.argv)>4 else USC;stato=None;os.makedirs(out,exist_ok=True)
    def uno(n):
        global stato,S,HD
        sc_,sp_,o_=sc,sp,out
        if ":" in n: n,q=n.split(":");sc_=float(q);sp_=16;o_=N_+"/prove/giard";os.makedirs(o_,exist_ok=True)
        w,h=MIS[n];w,h=int(w*sc_)//2*2,int(h*sc_)//2*2;t0=time.time()
        if n in("d1","d2","d3"):
            if stato!=n: S=avvia(w,h,sp_);HD=False;{"d1":rugiada,"d2":cesoie,"d3":vaso_terra}[n](S);stato=n
            S.cycles.samples=sp_;S.render.resolution_x,S.render.resolution_y=w,h;scatta(S,n,o_,.0,160,bloom=.13,sat=1.16,vign=.30);return
        k="prima" if n.startswith("prima") else "dopo"
        if stato!=k: S=avvia(w,h,sp_);HD=False;stato=None;giardino(k=="prima");stato=k;print("scena",k,f"{time.time()-t0:.0f}s",flush=True)
        S.cycles.samples=sp_;S.render.resolution_x,S.render.resolution_y=w,h
        cam(S,*CAM,26 if n.endswith("_l") else 27)
        if n.startswith("prof"): profondita(S,n,o_,w,h);return
        scatta(S,n,o_,.18 if k=="dopo" else .75,230,bloom=.12 if k=="dopo" else .06,sat=1.15 if k=="dopo" else .92,contr=1.12 if k=="dopo" else 1.04,vign=.24)
    import traceback
    for n in nomi:
        try: uno(n)
        except Exception: print("ERRORE",n,flush=True);traceback.print_exc()
