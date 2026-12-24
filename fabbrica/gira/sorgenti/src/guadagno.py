"""guadagno.py: i due fondali fermi della scena 9. Mare(acceso|spento): distesa di auto a perdita d'occhio, notte. Venduta: salone con l'auto venduta."""
from mondo import *
def fondi_mesh(nome,obs,mats):
    """unisce i pezzi di un'auto in UNA mesh: si ripete migliaia di volte senza peso"""
    V_=[];F=[];M=[];S_=[];n=0;mt=[]
    for o in obs:
        if o.type!="MESH" or "Interior" in o.name: continue
        me=o.data;W=o.matrix_world;V_+=[tuple(W@v.co) for v in me.vertices]
        for q in me.polygons:
            m=o.material_slots[q.material_index].material;m=mats(o,m)
            if m not in mt: mt.append(m)
            F.append(tuple(n+i for i in q.vertices));M.append(mt.index(m));S_.append(True)
        n+=len(me.vertices)
    me=bpy.data.meshes.new(nome);me.from_pydata(V_,[],F);[me.materials.append(m) for m in mt];me.polygons.foreach_set("material_index",M);me.polygons.foreach_set("use_smooth",S_);me.update();return bpy.data.objects.new(nome,me)
class Mare(Scatto):
    svil=dict(esp=.55,bloom=.13,sat=1.14,contr=1.12,grana=.002)
    def __init__(s,w,h,sp,blur=False,acceso=True):
        t0=time.time();S=s.S=reset();cicli(S,w,h,sp,blur=blur);rn=random.Random(2);mondo(S,None,.004,(.5,.6,.8));s.cam=camera(S);s.acceso=acceso
        # vernice che cambia a ogni auto; fari e cartellini accesi a caso
        m,t,b=nodi("vern_mare");oi=t.nodes.new("ShaderNodeObjectInfo").outputs["Random"];r=rampa(t,oi,[(0,(.030,.034,.042)),(.17,(.42,.43,.44)),(.33,(.012,.012,.014)),(.48,(.20,.21,.23)),(.60,(.26,.012,.014)),(.70,(.02,.06,.20)),(.80,(.60,.60,.58)),(.92,(.06,.07,.06))]);r.color_ramp.interpolation="CONSTANT";t.links.new(r.outputs[0],b.inputs["Base Color"]);b.inputs["Metallic"].default_value=.6;b.inputs["Roughness"].default_value=.32;b.inputs["Coat Weight"].default_value=1;b.inputs["Coat Roughness"].default_value=.03;ver=m
        def acc_(n,col,f,soglia):
            m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");q=t.nodes.new("ShaderNodeObjectInfo").outputs["Random"];k=_mat(t,"FRACT",_mat(t,"MULTIPLY",q,37.7));t.links.new(_mat(t,"MULTIPLY",_mat(t,"MULTIPLY_ADD",_mat(t,"GREATER_THAN",k,soglia),1.,.04),f if acceso else f*.030),e.inputs[1]);e.inputs[0].default_value=(*col,1);t.links.new(e.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE";return m
        faro=acc_("faro_m",(.88,.94,1),16 if acceso else 3,.30);car=acc_("cartello",(.92,.96,1),1.9 if acceso else .5,.06);cab=acc_("cartello_b",(.10,.30,1),3.2 if acceso else .8,.06);cor=acc_("cartello_g",(.30,.36,.46),.5,.06);vet=mat("vet_s",(.006,.007,.009),.05,0,1);nero=mat("nero_s",(.010,.010,.011),.45);cer=mat("cer_s",(.30,.31,.33),.25,1);coda=mat("coda_s",(.2,.004,.006),.15)
        fac=[]
        for mod,n in(("volvo_v60_polestar_2013","A"),("bmw_x1_2016","B"),("tesla_model3_2017","C"),("toyota_corolla_2014","D"),("mini_countryman_2016","E")):
            a=auto(mod,n,(.03,.036,.046),True,vedi=False)
            if n=="A": s.eroe=a
            def mm(o,m,a=a):
                k=m.name if m else "";nn=o.name.lower()
                if m==a["vernice"]: return ver
                if "vetro" in k: return vet
                if "faro" in k or "light_day" in nn or "low_beam" in nn or "frontlights" in nn: return faro
                if "coda" in k: return coda
                return cer if "cerchio" in k or "cromo" in k else nero
            fac.append(fondi_mesh("far_"+n,a["col"].objects,mm))
        # cartellino dell'annuncio sopra il tetto: foto, titolo, prezzo a barre
        C=Costr("ann");C.box((.30,0,2.12),(.03,1.18,.66),nero);C.cil((.28,0,1.40),(.28,0,1.8),.012,nero,6)
        C.quad((.318,-.55,1.83),(.318,.55,1.83),(.318,.55,2.41),(.318,-.55,2.41),car);C.quad((.322,-.50,2.10),(.322,-.02,2.10),(.322,-.02,2.36),(.322,-.50,2.36),cor);C.quad((.322,.06,2.27),(.322,.48,2.27),(.322,.48,2.33),(.322,.06,2.33),nero);C.quad((.322,.06,2.17),(.322,.36,2.17),(.322,.36,2.21),(.322,.06,2.21),cor);C.quad((.322,-.50,1.89),(.322,.18,1.89),(.322,.18,2.03),(.322,-.50,2.03),cab);an=C.fine(agg=False)
        for q,dz in zip(fac,(-.02,.16,-.04,-.02,.10)):   # auto + cartellino in una mesh sola
            a0,b0=q.data,an.data;nv=len(a0.vertices);V_=[tuple(v.co) for v in a0.vertices]+[(v.co.x,v.co.y,v.co.z+dz) for v in b0.vertices];F=[tuple(f.vertices) for f in a0.polygons]+[tuple(nv+i for i in f.vertices) for f in b0.polygons];nm=len(a0.materials);M=[f.material_index for f in a0.polygons]+[nm+f.material_index for f in b0.polygons]
            me=bpy.data.meshes.new(a0.name+"_c");me.from_pydata(V_,[],F);[me.materials.append(m) for m in [*a0.materials,*b0.materials]];me.polygons.foreach_set("material_index",M);me.polygons.foreach_set("use_smooth",[True]*len(a0.polygons)+[False]*len(b0.polygons));me.update();q.data=me
        n=0;hx,hy=.55,14.2;s.lista=[]
        y=7.5
        for j in range(92):
            y+=5.4 if j<45 else 5.4+(j-45)*.62;me_=y*.40+5
            for i in range(int(-me_/2.85)-1,int(me_/2.85)+2):
                x=i*2.85+(.2 if j%2 else -.2)+rn.uniform(-.10,.10);yy=y+rn.uniform(-.25,.25)
                if abs(x-hx)<2.1 and yy<hy+4.4: continue
                if (i%9==4): continue   # corsie
                k=rn.randrange(5);rz=-math.pi/2+rn.uniform(-.03,.03);inst(fac[k],(x,yy,0),rz)
                n+=1
        # l'unica che resta accesa
        q=copia(s.eroe["col"],"eroe",(hx,hy,0),-math.pi/2-.10);
        for k in s.eroe["col"].objects:
            for g in k.material_slots:
                if g.material and "faro" in g.material.name: g.material=emis("faro_eroe",(.90,.95,1),26 if not acceso else 14) if not bpy.data.materials.get("faro_eroe") else bpy.data.materials["faro_eroe"]
        if not acceso: luce("su_eroe","SPOT",(hx-1.2,hy-6,9),5200,(.80,.90,1),.25,spot=24,blend=.5,guarda=(hx,hy,.6));[luce("fe","SPOT",(hx+k,hy-2.4,.66),500,(.88,.94,1),.05,spot=60,blend=.8,guarda=(hx+k*1.2,hy-12,-.4)) for k in(-.7,.7)]
        asf=asfalto("asf",3.,(.44,.55),.40);mesh("suolo",[(-500,-20,0),(500,-20,0),(500,1500,0),(-500,1500,0)],[(0,1,2,3)],asf);lin=mat("lin",(.45,.45,.43),.5);L_=Costr("righe")
        for j in range(40):
            for i in range(-22,23): L_.quad((i*2.85-1.47,5+j*5.4,.005),(i*2.85-1.38,5+j*5.4,.005),(i*2.85-1.38,9.6+j*5.4,.005),(i*2.85-1.47,9.6+j*5.4,.005),lin)
        L_.fine()
        # torri faro e luci di citta' all'orizzonte
        T_=Costr("torri");tl=emis("torre",(1,.90,.74) if acceso else (.5,.55,.65),90 if acceso else 3)
        for x,y in((-15,58),(17,92),(-29,140),(34,190),(-52,260),(60,330),(-20,420)):
            T_.cil((x,y,0),(x,y,13),.13,nero,8,.07);T_.box((x,y,13),(2.4,.12,.12),nero);[T_.box((x+k,y-.12,12.85),(.44,.10,.32),tl) for k in(-.9,-.3,.3,.9)]
            if acceso and y<200: luce("tor","SPOT",(x,y,12.6),9000,(1,.90,.74),.4,spot=120,blend=.7,guarda=(x*.4,y-6,0))
        cl_=[emis(f"cit{i}",c,f*(1 if acceso else .35)) for i,(c,f) in enumerate((((1,.62,.30),16),((1,.80,.55),12),((.75,.86,1),10)))]
        for i in range(420): x=rn.uniform(-560,560);T_.box((x,rn.uniform(1130,1190),rn.uniform(2,22)*rn.random()+3),(1.5,.5,1.3),rn.choice(cl_))
        T_.fine()
        if acceso: luce("luna","AREA",(0,-6,24),5200,(.72,.82,1),40,30,guarda=(0,30,0))
        else: luce("luna","AREA",(0,40,40),9000,(.62,.72,.95),90,60,guarda=(0,45,0))
        m=bpy.data.materials.new("nebbia_f")   # foschia a terra lontana
        for y,f in((60,.05),(120,.09),(240,.14),(480,.25)):
            m=bpy.data.materials.new("foschia");m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");mx=t.nodes.new("ShaderNodeMixShader");sx=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(t.nodes.new("ShaderNodeNewGeometry").outputs["Position"],sx.inputs[0]);k=6+y*.10;t.links.new(_mat(t,"MULTIPLY",_mat(t,"POWER",_mat(t,"SUBTRACT",1.,_mat(t,"DIVIDE",sx.outputs[2],k),cl_=True),2.),f*2),mx.inputs[0]);e.inputs[0].default_value=(.72,.80,1,1);e.inputs[1].default_value=.16 if acceso else .02;t.links.new(t.nodes.new("ShaderNodeBsdfTransparent").outputs[0],mx.inputs[1]);t.links.new(e.outputs[0],mx.inputs[2]);t.links.new(mx.outputs[0],o.inputs[0]);v=mesh("nebbia_velo",[(-600,y,0),(600,y,0),(600,y,k),(-600,y,k)],[(0,1,2,3)],m);v.visible_shadow=v.visible_diffuse=v.visible_glossy=False
        leggero();print("COSTRUITA",round(time.time()-t0,1),"s, auto",n,flush=True)
    def muovi(s,t): mira(s.cam,Vector((0,-3.2,7.6)),Vector((.3,30,3.6)),28);return[s.cam]
    def luci(s,t): pass
class Spento(Mare):
    def __init__(s,*a,**k): k["acceso"]=False;super().__init__(*a,**k)
