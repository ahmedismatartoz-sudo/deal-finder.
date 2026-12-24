import bpy,sys,math,time,random,os,warnings
warnings.filterwarnings("ignore")
from mathutils import Vector,Matrix,Euler,Quaternion
import numpy as np
V="/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/video2212"
L=V+"/look";A=L+"/asset"
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try: bpy.context.preferences.edit.keyframe_new_interpolation_type='LINEAR'
    except Exception as e: print(e)
    return bpy.context.scene
def link(o,col=None): (col or bpy.context.scene.collection).objects.link(o);return o
# ---------- materiali
def nodi(n):
    m=bpy.data.materials.new(n);m.use_nodes=True;return m,m.node_tree,m.node_tree.nodes["Principled BSDF"]
def mat(n,col=(.5,.5,.5),r=.5,met=0,coat=0,em=None,es=0,tr=0,ior=1.45,alpha=1):
    m,t,b=nodi(n);b.inputs["Base Color"].default_value=(*col,1);b.inputs["Roughness"].default_value=r;b.inputs["Metallic"].default_value=met
    b.inputs["Coat Weight"].default_value=coat;b.inputs["Coat Roughness"].default_value=.03;b.inputs["Transmission Weight"].default_value=tr;b.inputs["IOR"].default_value=ior
    if em: b.inputs["Emission Color"].default_value=(*em,1);b.inputs["Emission Strength"].default_value=es
    return m
def emis(n,col,s):
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value=(*col,1);e.inputs[1].default_value=s;t.links.new(e.outputs[0],o.inputs[0]);m["e"]=1;return m
def forza(m,s):
    for n in m.node_tree.nodes:
        if n.type=="EMISSION": n.inputs[1].default_value=s
        if n.type=="BSDF_PRINCIPLED": n.inputs["Emission Strength"].default_value=s
def rumore(t,sc,det=4,ro=.55,vec=None):
    n=t.nodes.new("ShaderNodeTexNoise");n.inputs["Scale"].default_value=sc;n.inputs["Detail"].default_value=det;n.inputs["Roughness"].default_value=ro
    if vec: t.links.new(vec,n.inputs["Vector"])
    return n
def rampa(t,src,pts):
    r=t.nodes.new("ShaderNodeValToRGB");el=r.color_ramp.elements
    while len(el)<len(pts): el.new(.5)
    for e,(p,c) in zip(el,pts): e.position=p;e.color=(c,c,c,1) if not isinstance(c,tuple) else (*c,1)
    t.links.new(src,r.inputs[0]);return r
def pavimento(n,base=(.018,.019,.021),mattone=1.6,bagnato=.5,giunti=True):
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry");P=g.outputs["Position"]
    a=rumore(t,.55,6,.6,P);f=rumore(t,9,8,.65,P);u=rumore(t,60,3,.6,P)
    # colore: cemento con macchie
    mx=t.nodes.new("ShaderNodeMix");mx.data_type="RGBA";mx.inputs[6].default_value=(*base,1);mx.inputs[7].default_value=(*[c*2.4 for c in base],1)
    r0=rampa(t,f.outputs[0],[(.35,0.),(.7,1.)]);t.links.new(r0.outputs[0],mx.inputs[0])
    # ruvidità: zone lucide e zone opache + aloni
    r1=rampa(t,a.outputs[0],[(.40,.035 if bagnato else .12),(.62,.20)])
    ma=t.nodes.new("ShaderNodeMath");ma.operation="MULTIPLY_ADD";t.links.new(f.outputs[0],ma.inputs[0]);ma.inputs[1].default_value=.14;t.links.new(r1.outputs[0],ma.inputs[2])
    mb=t.nodes.new("ShaderNodeMath");mb.operation="SUBTRACT";t.links.new(ma.outputs[0],mb.inputs[0]);mb.inputs[1].default_value=.045;mb.use_clamp=True
    rough=mb.outputs[0];col=mx.outputs[2]
    bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.05;bu.inputs["Distance"].default_value=.01;t.links.new(u.outputs[0],bu.inputs["Height"])
    if giunti:
        br=t.nodes.new("ShaderNodeTexBrick");br.offset=0;br.inputs["Scale"].default_value=1;br.inputs["Brick Width"].default_value=mattone;br.inputs["Row Height"].default_value=mattone;br.inputs["Mortar Size"].default_value=.004;br.inputs["Mortar Smooth"].default_value=.3
        br.inputs["Color1"].default_value=(1,1,1,1);br.inputs["Color2"].default_value=(.82,.82,.82,1);br.inputs["Mortar"].default_value=(.12,.12,.12,1);t.links.new(P,br.inputs["Vector"])
        mm=t.nodes.new("ShaderNodeMix");mm.data_type="RGBA";mm.blend_type="MULTIPLY";mm.inputs[0].default_value=1;t.links.new(col,mm.inputs[6]);t.links.new(br.outputs["Color"],mm.inputs[7]);col=mm.outputs[2]
    t.links.new(col,b.inputs["Base Color"]);t.links.new(rough,b.inputs["Roughness"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);b.inputs["IOR"].default_value=1.6
    return m
def muro(n,col=(.06,.062,.068),sc=2.2,r=.75,forte=.35):
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry");f=rumore(t,sc,9,.65,g.outputs["Position"]);k=rumore(t,sc*14,4,.6,g.outputs["Position"])
    r0=rampa(t,f.outputs[0],[(.3,tuple(c*.6 for c in col)),(.72,tuple(c*1.5 for c in col))]);t.links.new(r0.outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=r
    bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=forte;bu.inputs["Distance"].default_value=.015;t.links.new(k.outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def vernice(n,col,met=.75,r=.32):
    m,t,b=nodi(n);b.inputs["Base Color"].default_value=(*col,1);b.inputs["Metallic"].default_value=met;b.inputs["Roughness"].default_value=r;b.inputs["Coat Weight"].default_value=1;b.inputs["Coat Roughness"].default_value=.015;b.inputs["Coat IOR"].default_value=1.55
    tc=t.nodes.new("ShaderNodeTexCoord");vo=t.nodes.new("ShaderNodeTexVoronoi");vo.inputs["Scale"].default_value=900;t.links.new(tc.outputs["Object"],vo.inputs["Vector"])
    nm=t.nodes.new("ShaderNodeBump");nm.inputs["Strength"].default_value=.10;nm.inputs["Distance"].default_value=.0006;t.links.new(vo.outputs["Distance"],nm.inputs["Height"]);t.links.new(nm.outputs[0],b.inputs["Normal"])
    # polvere/aloni leggeri sullo strato lucido
    f=rumore(t,5,8,.7,tc.outputs["Object"]);r0=rampa(t,f.outputs[0],[(.45,.012),(.8,.07)]);t.links.new(r0.outputs[0],b.inputs["Coat Roughness"]);return m
def vetro(n,tinta=(.9,.95,1),scuro=.0,ior=1.5):
    """vetro sottile: riflette, lascia passare, niente rifrazione (veloce)"""
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");tr=t.nodes.new("ShaderNodeBsdfTransparent");gl=t.nodes.new("ShaderNodeBsdfGlossy");mx=t.nodes.new("ShaderNodeMixShader");fr=t.nodes.new("ShaderNodeFresnel")
    fr.inputs[0].default_value=ior;gl.inputs["Roughness"].default_value=.01;tr.inputs[0].default_value=(*[c*(1-scuro) for c in tinta],1)
    ma=t.nodes.new("ShaderNodeMath");ma.operation="MULTIPLY";ma.inputs[1].default_value=1.7;ma.use_clamp=True;t.links.new(fr.outputs[0],ma.inputs[0]);t.links.new(ma.outputs[0],mx.inputs[0]);t.links.new(tr.outputs[0],mx.inputs[1]);t.links.new(gl.outputs[0],mx.inputs[2]);t.links.new(mx.outputs[0],o.inputs[0]);return m
def schermo(n,file,s=1.0,alone=.0):
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");i=t.nodes.new("ShaderNodeTexImage");i.image=bpy.data.images.load(file,check_existing=True);i.interpolation="Cubic";i.extension="EXTEND"
    t.links.new(i.outputs[0],e.inputs[0]);e.inputs[1].default_value=s
    gl=t.nodes.new("ShaderNodeBsdfGlossy");gl.inputs["Roughness"].default_value=.03;fr=t.nodes.new("ShaderNodeFresnel");fr.inputs[0].default_value=1.07;ad=t.nodes.new("ShaderNodeMixShader");df=t.nodes.new("ShaderNodeBsdfDiffuse");t.links.new(i.outputs[0],df.inputs[0]);so=t.nodes.new("ShaderNodeAddShader");t.links.new(e.outputs[0],so.inputs[0]);t.links.new(df.outputs[0],so.inputs[1]);t.links.new(fr.outputs[0],ad.inputs[0]);t.links.new(so.outputs[0],ad.inputs[1]);t.links.new(gl.outputs[0],ad.inputs[2]);t.links.new(ad.outputs[0],o.inputs[0]);return m
# ---------- geometrie
def mesh(n,vs,fs,m=None,uv=None,col=None,liscio=False):
    me=bpy.data.meshes.new(n);me.from_pydata(vs,[],fs);me.update();o=bpy.data.objects.new(n,me)
    if uv:
        l=me.uv_layers.new()
        for i,u in enumerate(uv): l.data[i].uv=u
    if m: me.materials.append(m)
    if liscio: me.polygons.foreach_set("use_smooth",[True]*len(me.polygons))
    return link(o,col)
def box(n,c,s,m=None,b=0,col=None,rz=0):
    x,y,z=[k/2 for k in s];vs=[(i*x,j*y,k*z) for i in(-1,1) for j in(-1,1) for k in(-1,1)]
    o=mesh(n,vs,[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)],m,col=col);o.location=c;o.rotation_euler.z=rz
    if b: k=o.modifiers.new("b","BEVEL");k.width=b;k.segments=3
    return o
def piano(n,w,h,m=None,r=0,col=None,seg=10):
    """rettangolo nel piano YZ che guarda +X, UV diritte viste da +X; angoli tondi"""
    P=[]
    if r:
        for cx,cy,a0 in((w/2-r,h/2-r,0),(-w/2+r,h/2-r,90),(-w/2+r,-h/2+r,180),(w/2-r,-h/2+r,270)):
            for i in range(seg+1): a=math.radians(a0+90*i/seg);P.append((cx+r*math.cos(a),cy+r*math.sin(a)))
    else: P=[(w/2,h/2),(-w/2,h/2),(-w/2,-h/2),(w/2,-h/2)]
    return mesh(n,[(0,p[0],p[1]) for p in P],[tuple(range(len(P)))],m,uv=[(p[0]/w+.5,p[1]/h+.5) for p in P],col=col)
_F={}
def scritta(n,txt,mis,m,peso=700,est=0,bis=0,al="CENTER",col=None,sp=.96):
    """testo nel piano YZ che guarda +X"""
    p=f"{A}/inter{peso}.ttf";f=_F.get(p) or bpy.data.fonts.load(p,check_existing=True)
    c=bpy.data.curves.new(n,"FONT");c.body=txt;c.font=f;c.size=mis;c.extrude=est;c.bevel_depth=bis;c.bevel_resolution=2;c.align_x=al;c.align_y="CENTER";c.space_character=sp;c.resolution_u=8
    if m: c.materials.append(m)
    o=bpy.data.objects.new(n,c);link(o,col);o.rotation_mode="QUATERNION";o.rotation_quaternion=Euler((math.pi/2,0,math.pi/2)).to_quaternion();return o
def vuoto(n,loc=(0,0,0),rot=(0,0,0),col=None,s=1):
    o=bpy.data.objects.new(n,None);o.location=loc;o.rotation_euler=rot;o.scale=(s,s,s);return link(o,col)
def figlio(o,p): o.parent=p;return o
def tubo(n,pts,r,m,col=None,chiuso=False):
    c=bpy.data.curves.new(n,"CURVE");c.dimensions="3D";c.bevel_depth=r;c.bevel_resolution=3;s=c.splines.new("POLY");s.points.add(len(pts)-1)
    for q,p in zip(s.points,pts): q.co=(*p,1)
    s.use_cyclic_u=chiuso;c.materials.append(m);return link(bpy.data.objects.new(n,c),col)
def sfera(n,c,r,m,seg=32,col=None):
    import bmesh
    me=bpy.data.meshes.new(n);bm=bmesh.new();bmesh.ops.create_uvsphere(bm,u_segments=seg,v_segments=seg//2,radius=r)
    for f in bm.faces:f.smooth=True
    bm.to_mesh(me);bm.free();me.materials.append(m);o=bpy.data.objects.new(n,me);o.location=c;return link(o,col)
def cil(n,c,r,h,m,seg=32,col=None,r2=None):
    import bmesh
    me=bpy.data.meshes.new(n);bm=bmesh.new();bmesh.ops.create_cone(bm,cap_ends=True,segments=seg,radius1=r,radius2=r if r2 is None else r2,depth=h)
    for f in bm.faces:f.smooth=len(f.verts)==4
    bm.to_mesh(me);bm.free();me.materials.append(m);o=bpy.data.objects.new(n,me);o.location=c;return link(o,col)
def luce(n,tipo,c,e,col=(1,1,1),size=1,size_y=None,guarda=None,spot=None,blend=.4,cc=None):
    l=bpy.data.lights.new(n,tipo);l.energy=e;l.color=col
    if tipo=="AREA":
        l.size=size
        if size_y: l.shape="RECTANGLE";l.size_y=size_y
    else: l.shadow_soft_size=size
    if spot: l.spot_size=math.radians(spot);l.spot_blend=blend
    o=bpy.data.objects.new(n,l);o.location=c;link(o,cc)
    if guarda is not None: o.rotation_mode="QUATERNION";o.rotation_quaternion=(Vector(guarda)-Vector(c)).to_track_quat("-Z","Y")
    return o
# ---------- auto
def importa(f,nome):
    prima=set(bpy.data.objects);bpy.ops.import_scene.gltf(filepath=f);nuovi=[o for o in bpy.data.objects if o not in prima]
    c=bpy.data.collections.new(nome)
    for o in nuovi:
        for k in list(o.users_collection): k.objects.unlink(o)
        c.objects.link(o)
    return c,nuovi
VETRO=None
def togli_stemma(o):
    """V60: toglie anello e barra diagonale rimasti nella griglia (isole di facce riconosciute dalla misura)"""
    import bmesh
    bm=bmesh.new();bm.from_mesh(o.data);vis=set();via=[]
    for f in bm.faces:
        if f.index in vis: continue
        st=[f];vis.add(f.index);g=[]
        while st:
            q=st.pop();g.append(q)
            for e in q.edges:
                for k in e.link_faces:
                    if k.index not in vis: vis.add(k.index);st.append(k)
        P=[o.matrix_world@v.co for q in g for v in q.verts];x1=max(p.x for p in P);y0,y1=min(p.y for p in P),max(p.y for p in P);z0,z1=min(p.z for p in P),max(p.z for p in P);l=y1-y0
        if x1>2.305 and z0>.50 and z1<.69 and abs(y0+y1)<.02 and (l<.16 and z1-z0>.04 or .5<l<.58 and z1-z0>.12) and l>.02: via+=g
        elif x1>2.32 and .57<z0 and z1<.62 and max(abs(y0),abs(y1))<.06 and l<.012: via+=g
    n=len(via);bmesh.ops.delete(bm,geom=via,context="FACES");bm.to_mesh(o.data);bm.free();print("stemma: tolte",n,"facce")
def auto(modello,nome,tinta,fari=True,targa="GH 314 LK",vedi=True):
    """porta dentro un'auto CC-BY, toglie marchi e targhe, rifà vernice/vetri/fari. Muso verso +X."""
    c,ob=importa(f"{A}/ox/{modello}.glb",nome);out={"col":c}
    if "v60" in modello: togli_stemma([o for o in ob if o.name.split(".")[0]=="Body"][0])
    ver=vernice(nome+"_vernice",tinta);gl=vetro(nome+"_vetro",(.75,.85,.9),.35)
    faro=vetro(nome+"_faro",(1,1,1),.02);led=emis(nome+"_led",(.86,.93,1),0);coda=mat(nome+"_coda",(.25,.004,.006),.12,0,1,(1,.02,.01),.0);cromo=mat(nome+"_cromo",(.75,.77,.8),.08,1)
    gomma=mat(nome+"_gomma",(.012,.012,.013),.62);nero=mat(nome+"_nero",(.010,.010,.011),.38);cer=mat(nome+"_cerchio",(.30,.31,.33),.22,1,.6);disco=mat(nome+"_disco",(.45,.45,.46),.25,1);pel=mat(nome+"_pelle",(.022,.021,.02),.5);rosso=mat(nome+"_pinza",(.35,.01,.01),.3,0,.8)
    for o in list(ob):
        if any(k in o.name for k in("Branding","NumberPlate","License_Plate")): bpy.data.objects.remove(o,do_unlink=True);continue
        if o.type!="MESH": continue
        for s in o.material_slots:
            k=(s.material.name if s.material else "").lower();n=o.name.lower()
            if "glass_tempered" in k: s.material=gl
            elif "mirror" in k: s.material=cromo
            elif "lowbeam" in k or "highbeam" in k or "lightday" in k or "whitelightfog" in k or k.startswith("polymer_pp_transparent") and "red" not in k: s.material=faro if fari else mat(nome+"_f",(.5,.5,.52),.1,.2,1)
            elif "red" in k and ("light" in k or "retro" in k): s.material=coda
            elif "wheel" in n: s.material=gomma if "rubber" in k else (cer if "alumin" in k else disco if "steel" in k and "paint" not in k else nero)
            elif "caliper" in n: s.material=rosso
            elif "cover_paint_white" in k or "cover_paint_gray" in k: s.material=ver
            elif "chrome" in k: s.material=cromo
            elif "paint_black" in k or "glossy" in k: s.material=mat(nome+"_nerolucido",(.008,.008,.009),.12,0,1)
            elif "leather" in k or "fabric" in k: s.material=pel
            elif "orange" in k: s.material=mat(nome+"_freccia",(.5,.18,.02),.15,0,1)
            elif "polymer" in k or "steel" in k or "iron" in k: s.material=nero
    out.update(vernice=ver,led=led,coda=coda,cromo=cromo,nero=nero,ob=[o for o in c.objects]);
    if vedi: bpy.context.scene.collection.children.link(c)
    return out
def copia(col,nome,loc,rz):
    o=bpy.data.objects.new(nome,None);o.instance_type="COLLECTION";o.instance_collection=col;o.location=loc;o.rotation_euler.z=rz;return link(o)
# ---------- sfera di Jarvis: guscio di vetro con seta di luce dentro
def jarvis(r=.5):
    """sfera di vetro pieno: rifrange il salone, dentro un cuore scuro con seta blu, fili di luce e scintille"""
    P=vuoto("Jarvis");g=mat("jv_vetro",(1,1,1),.0,0,0,tr=1,ior=1.30);o1=sfera("jv_guscio",(0,0,0),r,g,160);figlio(o1,P);o1.visible_shadow=False
    def seta(n,sc,dist,pts,velo):
        m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();out=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission")
        tc=t.nodes.new("ShaderNodeTexCoord");mp=t.nodes.new("ShaderNodeMapping");t.links.new(tc.outputs["Object"],mp.inputs[0]);w=rumore(t,.9/r,2,.4,mp.outputs[0]);vm=t.nodes.new("ShaderNodeVectorMath");vm.operation="MULTIPLY_ADD";t.links.new(w.outputs[1],vm.inputs[0]);vm.inputs[1].default_value=(dist*r,)*3;t.links.new(mp.outputs[0],vm.inputs[2])
        n1=rumore(t,sc/r,2,.45,vm.outputs[0]);v=rampa(t,n1.outputs[0],pts);v.color_ramp.interpolation="B_SPLINE";t.links.new(v.outputs[0],e.inputs[0])
        if velo:
            tr=t.nodes.new("ShaderNodeBsdfTransparent");ad=t.nodes.new("ShaderNodeAddShader");t.links.new(e.outputs[0],ad.inputs[0]);t.links.new(tr.outputs[0],ad.inputs[1]);t.links.new(ad.outputs[0],out.inputs[0])
        else:
            gl=t.nodes.new("ShaderNodeBsdfGlossy");gl.inputs["Roughness"].default_value=.12;fr=t.nodes.new("ShaderNodeFresnel");fr.inputs[0].default_value=1.45;mx=t.nodes.new("ShaderNodeMixShader");t.links.new(fr.outputs[0],mx.inputs[0]);t.links.new(e.outputs[0],mx.inputs[1]);t.links.new(gl.outputs[0],mx.inputs[2]);t.links.new(mx.outputs[0],out.inputs[0])
        m.cycles.emission_sampling="NONE";return m,mp
    m1,mp1=seta("jv_fondo",.95,2.6,[(.44,(.0002,.0006,.003)),(.56,(.0008,.006,.04)),(.63,(.005,.06,.36)),(.69,(.04,.27,.95)),(.75,(.55,.82,1.0))],False)
    m2,mp2=seta("jv_velo",1.25,3.4,[(.55,(0,0,0)),(.63,(.001,.016,.10)),(.69,(.03,.20,.8)),(.735,(.7,.88,1.0))],True)
    m3,mp3=seta("jv_velo2",1.7,2.0,[(.60,(0,0,0)),(.67,(.001,.010,.07)),(.72,(.02,.16,.65)),(.76,(.5,.78,1.0))],True)
    st=[figlio(sfera("jv_dentro",(0,0,0),r*.56,m1,96),P),figlio(sfera("jv_velo",(0,0,0),r*.70,m2,96),P),figlio(sfera("jv_velo2",(0,0,0),r*.82,m3,96),P)]
    filo=emis("jv_filo",(.10,.34,1),2);sc_=emis("jv_scint",(.75,.9,1),16);rn=random.Random(5);filo.cycles.emission_sampling="NONE";sc_.cycles.emission_sampling="NONE"
    for k in range(2):
        an=[];q_=2+k
        for i in range(120):
            a=2*math.pi*i/120;R=r*(.74+.05*math.sin(q_*a+k));el=.42*math.sin(q_*a+k*1.3);an.append((R*math.cos(a)*math.cos(el),R*math.sin(a)*math.cos(el),R*math.sin(el)))
        o=tubo("jv_filo",an,r*.0018,filo,chiuso=True);o.rotation_euler=(k*1.05,k*.8,k*.5);figlio(o,P);st.append(o)
    G=vuoto("jv_polv");figlio(G,P);me=sfera("jv_s",(0,0,0),1,sc_,8);me.hide_render=True;figlio(me,P)
    for i in range(110):
        v=Vector((rn.gauss(0,1),rn.gauss(0,1),rn.gauss(0,1))).normalized()*r*rn.uniform(.60,.86);o=bpy.data.objects.new("jv_s",me.data);link(o);o.location=v;o.scale=(r*rn.uniform(.003,.009),)*3;figlio(o,G)
    st.append(G)
    for o in P.children_recursive: o.visible_shadow=False
    lu=luce("jv_luce","POINT",(0,0,0),60,(.35,.6,1),r*1.02);figlio(lu,P);lu.visible_camera=False;lu.visible_glossy=False;lu.visible_transmission=False
    return dict(P=P,seta=st,m=[m1,m2,m3,filo,sc_],maps=[mp1,mp2,mp3],luce=lu,nasc=me)
# ---------- motore e sviluppo
def cicli(S,w,h,sp,rimb=5,blur=True):
    S.render.engine="CYCLES";c=S.cycles;c.device="CPU";c.samples=sp;c.use_adaptive_sampling=True;c.adaptive_threshold=.03;c.use_denoising=True;c.denoiser="OPENIMAGEDENOISE";c.denoising_input_passes="RGB_ALBEDO_NORMAL";c.denoising_prefilter="ACCURATE"
    c.max_bounces=min(rimb,4);c.diffuse_bounces=1;c.glossy_bounces=3;c.transmission_bounces=2;c.transparent_max_bounces=10;c.volume_bounces=0;c.volume_step_rate=20;c.volume_max_steps=8;c.caustics_reflective=False;c.caustics_refractive=False;c.sample_clamp_indirect=6;c.sample_clamp_direct=0;c.blur_glossy=.5;c.use_light_tree=False
    S.render.use_persistent_data=True;S.render.threads_mode="FIXED";S.render.threads=2
    S.render.resolution_x=w;S.render.resolution_y=h;S.render.resolution_percentage=100;S.render.use_motion_blur=blur;S.render.motion_blur_shutter=.42
    S.render.image_settings.file_format="OPEN_EXR";S.render.image_settings.color_depth="16";S.render.image_settings.exr_codec="ZIP";S.view_settings.view_transform="Raw" if False else S.view_settings.view_transform
def mondo(S,hdr=None,s=1,col=(0,0,0),rz=0):
    w=bpy.data.worlds.new("w");S.world=w;w.use_nodes=True;t=w.node_tree;b=t.nodes["Background"];b.inputs[1].default_value=s;b.inputs[0].default_value=(*col,1)
    if hdr:
        n=t.nodes.new("ShaderNodeTexEnvironment");n.image=bpy.data.images.load(hdr);t.links.new(n.outputs[0],b.inputs[0]);mp=t.nodes.new("ShaderNodeMapping");tc=t.nodes.new("ShaderNodeTexCoord");mp.inputs["Rotation"].default_value[2]=rz;t.links.new(tc.outputs["Generated"],mp.inputs[0]);t.links.new(mp.outputs[0],n.inputs[0])
    return b
def _giu(a):
    h,w=a.shape[:2];a=a[:h//2*2,:w//2*2];a=(a[::2,::2]+a[1::2,::2]+a[::2,1::2]+a[1::2,1::2])*.25
    p=np.pad(a,((1,1),(1,1),(0,0)),"edge");return (p[:-2,1:-1]+2*p[1:-1,1:-1]+p[2:,1:-1]+p[1:-1,:-2]+2*p[1:-1,1:-1]+p[1:-1,2:])/8
def _su(a,h,w):
    y=np.clip((np.arange(h)+.5)*a.shape[0]/h-.5,0,a.shape[0]-1);x=np.clip((np.arange(w)+.5)*a.shape[1]/w-.5,0,a.shape[1]-1)
    y0=y.astype(int);x0=x.astype(int);y1=np.minimum(y0+1,a.shape[0]-1);x1=np.minimum(x0+1,a.shape[1]-1);fy=(y-y0)[:,None,None].astype(np.float32);fx=(x-x0)[None,:,None].astype(np.float32)
    return (a[y0][:,x0]*(1-fx)+a[y0][:,x1]*fx)*(1-fy)+(a[y1][:,x0]*(1-fx)+a[y1][:,x1]*fx)*fy
def agx(c):
    M=np.array([[.842479062253094,.0784335999999992,.0792237451477643],[.0423282422610123,.878468636469772,.0791661274605434],[.0423756549057051,.0784336,.879142973793104]],np.float32)
    I=np.array([[1.19687900512017,-.0980208811401368,-.0990297440797205],[-.0528968517574562,1.15190312990417,-.0989611768448433],[-.0529716355144438,-.0980434501171241,1.15107367264116]],np.float32)
    c=np.clip(c,1e-10,None)@M.T;c=np.clip((np.log2(np.maximum(c,1e-10))+12.47393)/(4.026069+12.47393),0,1);x2=c*c;x4=x2*x2
    c=15.5*x4*x2-40.14*x4*c+31.96*x4-6.868*x2*c+.4298*x2+.1191*c-.00232
    return c@I.T
def sviluppa(exr,esp=0,bloom=.10,sat=1.18,contr=1.12,grana=.007,seme=0,vign=.28,out=None,q=93):
    """bagliore, tono AgX, contrasto, vignettatura, aberrazione, grana -> jpg"""
    from PIL import Image
    im=bpy.data.images.load(exr);im.colorspace_settings.name="Non-Color";w,h=im.size;a=np.empty(w*h*4,np.float32);im.pixels.foreach_get(a);bpy.data.images.remove(im);a=a.reshape(h,w,4)[::-1,:,:3].copy()
    a=np.nan_to_num(np.clip(a,0,400))*2**esp
    k=np.minimum(a,40);liv=[];x=k
    while min(x.shape[:2])>10: x=_giu(x);liv.append(x)
    y=np.zeros_like(liv[-1]);
    for i in range(len(liv)-1,-1,-1): y=_su(y,*liv[i].shape[:2])*.92+liv[i]*(.5 if i<2 else 1)
    y=_su(y,h,w)/len(liv);a=a*(1-bloom)+y*bloom*1.6
    # aberrazione cromatica leggera ai bordi
    s=int(round(w/1080*1.2))
    if s>0:
        fx=np.abs(np.linspace(-1,1,w))[None,:]**2;R=np.concatenate([a[:,:1,0].repeat(s,1),a[:,:-s,0]],1);B=np.concatenate([a[:,s:,2],a[:,-1:,2].repeat(s,1)],1);a[...,0]=a[...,0]*(1-fx)+R*fx;a[...,2]=a[...,2]*(1-fx)+B*fx
    yy,xx=np.mgrid[-1:1:h*1j,-1:1:w*1j].astype(np.float32);a*=(1-vign*np.clip((xx*xx*.7+yy*yy)*.62,0,1)**1.4)[...,None]
    c=np.clip(agx(a),0,1);g=c.mean(2,keepdims=True)*0+(c@np.array([.2126,.7152,.0722],np.float32))[...,None];c=g+(c-g)*sat;c=np.clip(.42+(c-.42)*contr,0,1)
    if grana: rg=np.random.default_rng(seme);c=c+rg.normal(0,grana,(h,w,1)).astype(np.float32)*(.35+c.mean(2,keepdims=True))
    c=(np.clip(c,0,1)*255+.5).astype(np.uint8);im=Image.fromarray(c)
    if out: im.save(out,quality=q,subsampling=0)
    return im
def fotogramma(S,out,**k):
    k.setdefault('vign',.22)
    S.render.filepath=f"/dev/shm/look_{os.getpid()}.exr";t=time.time();bpy.ops.render.render(write_still=True);t1=time.time()-t;im=sviluppa(S.render.filepath,out=out,**k);print(f"FOTO {out} {t1:.1f}s + sviluppo {time.time()-t-t1:.1f}s",flush=True);os.remove(S.render.filepath);return im
def mira(cam,da,a,lens=35,f=None,fuoco=None,roll=0):
    cam.location=da;q=(Vector(a)-Vector(da)).to_track_quat("-Z","Y");cam.rotation_mode="QUATERNION";cam.rotation_quaternion=q@Quaternion((0,0,1),math.radians(roll));cam.data.lens=lens
    if f: cam.data.dof.use_dof=True;cam.data.dof.aperture_fstop=f;cam.data.dof.focus_distance=(Vector(fuoco if fuoco is not None else a)-Vector(da)).length
