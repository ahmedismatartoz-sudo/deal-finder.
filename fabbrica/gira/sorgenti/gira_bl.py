"""gira_bl.py ripresa larghezza campioni cartella "t1,t2,…"   (secondi del film)   es: ./blender.sh $PWD/gira_bl.py s01 270 6 $PWD/prove/s01 "0,1,2"
La ripresa e' rip/<nome>.py con: def crea(w,h,sp) -> F  dove F ha  S (scena) · cam · muovi(t)->[oggetti mossi] · luci(t) · schermi={nome:oggetto piano} (diventano buchi: ci va il gestionale vivo) · fuoco(t) facoltativo.
Scrive %06.3f.png RGBA (alpha 0 dove c'e' uno schermo) e angoli.json {t: {schermo:[[x,y,dist]*4 alto-sx,alto-dx,basso-dx,basso-sx]}} ogni 1/60 s.
In piu' (per l'interpolazione a 60): camera.json = {"da":i0,"w","h","v":[16 numeri mondo->camera per riga],"p":[16 proiezione],"f":[fuoco m],"d":[diaframma, 0 = tutto nitido],"l":[lente],"luce":[quanto cambiano le luci],"schermi":{nome:[12 numeri: i 4 angoli nel mondo, uno solo se fermo]},"mossi":{gruppo:[matrici 16]}}, indice = i0 + n in sessantesimi;
e prof/%07.3f.png = profondita' a 16 bit (log2(z)+6)/14*65535, 0 = vuoto; prof/%07.3f.id.png = gruppo mosso (0 = fermo). Ambiente: PROF=1 scrive anche la profondita' (serve solo a resa e anteprima, le prove restano veloci) · COMPATTO=1 scrive .jpg + .a.png · TIENI=1 non rifa' cio' che esiste · BASTA=250 esce pulito dopo quei secondi."""
import sys,os;Q=os.environ.get("FILM3","/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/film3");sys.argv.insert(1,Q+"/src");sys.path[:0]=[Q+"/src",Q+"/rip"]
from comune_v1 import *;import json,importlib,time;from bpy_extras.object_utils import world_to_camera_view as wc;from PIL import Image
n,w,sp,D=sys.argv[2],int(sys.argv[3]),int(sys.argv[4]),sys.argv[5];h=round(w*16/9/2)*2;os.makedirs(D,exist_ok=True);R=importlib.import_module(n);F=R.crea(w,h,sp);S=F.S;FPS=30
PROF=os.environ.get("PROF","0")=="1";COMP=os.environ.get("COMPATTO","0")=="1";TIENI=os.environ.get("TIENI","0")=="1"
S.render.film_transparent=True;S.render.image_settings.color_mode="RGBA";m=bpy.data.materials.new("buco");m.use_nodes=True;t=m.node_tree;t.nodes.clear();a=t.nodes.new("ShaderNodeOutputMaterial");b=t.nodes.new("ShaderNodeHoldout");t.links.new(b.outputs[0],a.inputs[0])
for o in F.schermi.values(): o.data.materials.clear();o.data.materials.append(m)
SORG=max([os.path.getmtime(R.__file__)]+[os.path.getmtime(x.__file__) for x in list(sys.modules.values()) if (getattr(x,"__file__",None) or "").startswith(Q+"/")])   # ripresa o set piu' recente
def ang(o):
    b=[Vector(c) for c in o.bound_box];ys=[c.y for c in b];zs=[c.z for c in b];r=[]
    for y,z in((min(ys),max(zs)),(max(ys),max(zs)),(max(ys),min(zs)),(min(ys),min(zs))): q=wc(S,F.cam,o.matrix_world@Vector((0,y,z)));r.append([round(q.x,5),round(1-q.y,5),round(q.z,4)])
    return r
def ang3(o):
    """i 4 angoli dello schermo in metri nel mondo (stesso giro di ang)"""
    b=[Vector(c) for c in o.bound_box];ys=[c.y for c in b];zs=[c.z for c in b];M=o.matrix_world;return [round(float(k),6) for y,z in((min(ys),max(zs)),(max(ys),max(zs)),(max(ys),min(zs)),(min(ys),min(zs))) for k in M@Vector((0,y,z))]
def rag(o):
    P=[v.co for v in o.data.vertices];y0,y1=min(p.y for p in P),max(p.y for p in P);z1=max(p.z for p in P);q=[p.z for p in P if p.y>y1-1e-5];return round(max(0.,z1-max(q))/(y1-y0),5)
agg=lambda: bpy.context.view_layer.update()
FJ=json.load(open(Q+"/film.json"));VF=FJ["riprese"].get(n,{});RAC=(FJ.get("raccordi") or {}).get(n) or {}
def raccorda(t):
    """spinta in piu' negli ultimi/primi 0,4 s (film.json "raccordi", la calcola motore/raccordi.py) perche' la velocita' combaci con la ripresa accanto; sul taglio la posa non cambia"""
    d=[0.]*4
    for lato,T0,g in(("inizio",VF.get("da",R.DA),1),("fine",VF.get("a",R.A),-1)):
        k=RAC.get(lato);x=(t-T0)*g
        if k and x<.4: b=x if x<0 else x*(1-x/.4)**2;d=[a+g*q*b for a,q in zip(d,k)]
    if not any(d): return
    c=F.cam;P=c.calc_matrix_camera(bpy.context.evaluated_depsgraph_get(),x=w,y=h);fy=P[1][1]/2;z=c.data.dof.focus_distance if c.data.dof.use_dof and not c.data.dof.focus_object else 1.;dz=z*(1-math.exp(-d[2]))
    q=c.rotation_quaternion.copy() if c.rotation_mode=="QUATERNION" else c.rotation_euler.to_quaternion();c.location=c.location+q@Vector((0,0,-dz));q=q@Quaternion((0,1,0),math.atan(d[0]/fy))@Quaternion((1,0,0),math.atan(d[1]/fy))@Quaternion((0,0,1),math.radians(d[3]))
    if c.rotation_mode=="QUATERNION": c.rotation_quaternion=q
    else: c.rotation_euler=q.to_euler(c.rotation_mode,c.rotation_euler)
    if c.data.dof.use_dof and not c.data.dof.focus_object: c.data.dof.focus_distance=max(.02,z-dz)
def muovi(t):
    """F.muovi + fuoco(t) se la ripresa ce l'ha: numero = distanza in metri, punto o oggetto = mette a fuoco li' """
    M=[o for o in (F.muovi(t) or [F.cam]) if o];q=getattr(F,"fuoco",None)
    if callable(q):
        r=q(t);d=F.cam.data.dof
        if isinstance(r,bpy.types.Object): r=r.matrix_world.translation
        if isinstance(r,(int,float)): d.focus_distance=float(r)
        elif r is not None and len(r)==3: d.focus_distance=max(.01,(Vector(r)-F.cam.location).length)
    if RAC: raccorda(t)
    return M
# ---------- cosa conta per la profondita' (niente vetri sottili, nebbia, polvere, luci) e chi si muove
def opaca(m):
    if not m or not m.node_tree: return True
    N=m.node_tree.nodes;u=[x for x in N if x.type=="OUTPUT_MATERIAL"];u=[x for x in u if x.is_active_output] or u
    if not u or not u[0].inputs["Surface"].links: return False
    st=[u[0].inputs["Surface"].links[0].from_node];v=set()
    while st:
        x=st.pop()
        if x.name in v: continue
        v.add(x.name);st+=[l.from_node for i in x.inputs for l in i.links]
    T={N[x].type for x in v}
    if "BSDF_TRANSPARENT" in T: return bool(T&{"BSDF_PRINCIPLED","BSDF_DIFFUSE"})
    return True
def solida(o):
    if o.type=="CURVES": return False                 # capelli e barba: niente profondita, si muovono col viso
    if o.name.split(".")[0] in("gr","gr0") or o.name.lower().startswith(("pol","vapor","fumo","nebb")) and o not in SCH or not o.visible_camera: return False
    if o.type=="EMPTY": return o.instance_type=="COLLECTION"
    if o.type not in("MESH","CURVE","FONT","SURFACE","META"): return False
    if o in SCH: return True
    ms=[s.material for s in o.material_slots if s.material];return not ms or any(opaca(x) for x in ms)
SCH=set(F.schermi.values());I0=round(R.DA*60)-6;I1=round(R.A*60)+6;GR={}
def gruppi():
    """oggetti che cambiano posto nella ripresa -> gruppi rigidi"""
    OB=[o for o in S.objects if solida(o)];T=np.linspace(R.DA,R.A,13);M=[];pp=set()
    for t in T: pp|={o.name for o in muovi(float(t))};agg();M.append([np.array(o.matrix_world,np.float64) for o in OB])
    if not OB: return OB,{}
    M=np.array(M);mo=np.abs(M-M[:1]).max((0,2,3))>1e-5;ix={o.name:i for i,o in enumerate(OB)};G={}
    for i,o in enumerate(OB):
        if not mo[i]: continue
        a=o;su=[]
        while a: su.append(a);a=a.parent
        r=o
        for a in su[1:]:
            if a.name in pp: r=a;break      # si muove col genitore mosso piu' vicino
        if o.name in pp: r=o
        G.setdefault(r.name,[]).append(o)
    # chi si muove allo stesso modo (auto in fila alla stessa velocita') e' un gruppo solo: cosi' il traffico intero sta in 250 gruppi
    U={}
    for r,L_ in G.items():
        i=ix[L_[0].name];k=r
        try: k=np.round(np.stack([m@np.linalg.inv(M[0][i]) for m in M[:,i]])[:,:3],3)+0.;k=k.tobytes()
        except np.linalg.LinAlgError: pass
        U.setdefault(k,(r,[]))[1].extend(L_)
    return OB,{r:L_ for r,L_ in U.values()}
OB=[];MOS={}
if PROF:
    OB,MOS=gruppi();MOS=dict(sorted(MOS.items(),key=lambda x:-max(max(o.dimensions) for o in x[1]))[:250])
    for k,(r,L_) in enumerate(MOS.items(),1):
        GR[k]=bpy.data.objects[r]
        for o in L_:
            o.pass_index=k
            if o.type=="EMPTY" and o.instance_collection:
                for q in o.instance_collection.all_objects: q.pass_index=k
def firma():
    """tutte le intensita' luminose in fila: serve a capire dove le luci cambiano in fretta"""
    v=[(o.data.energy*(0 if o.hide_render else 1)*(.1+max(o.data.color))) for o in LUX]
    for x in EMI: v.append(float(x.default_value))
    return v
def scrivi(f,txt): open(f+f".{os.getpid()}.tmp","w").write(txt);os.replace(f+f".{os.getpid()}.tmp",f)
def vecchia():
    """camera.json da rifare? se sono cambiati i raccordi butta anche i fotogrammi vicini al passaggio"""
    try: C=json.load(open(D+"/camera.json"))
    except Exception: return True
    v=C.get("rac") or {}
    if v!=RAC:
        for lato,a,b in(("inizio",-1e9,VF.get("da",R.DA)+.42),("fine",VF.get("a",R.A)-.42,1e9)):
            if v.get(lato)!=RAC.get(lato):
                for f in os.listdir(D):
                    if f[:3].isdigit() and a<=float(f[:7])<=b:
                        for q in(f"{D}/{f}",f"{D}/prof/{f[:7]}.png",f"{D}/prof/{f[:7]}.id.png"):
                            if os.path.exists(q): os.remove(q)
        return True
    return PROF and not C.get("prof")
if not os.path.exists(D+"/angoli.json") or vecchia() or os.path.getmtime(D+"/angoli.json")<SORG:
    LUX=[o for o in S.objects if o.type=="LIGHT"];EMI=[]
    for x in bpy.data.materials:
        if x.node_tree:
            for y in x.node_tree.nodes:
                if y.type=="EMISSION": EMI.append(y.inputs[1])
                elif y.type=="BSDF_PRINCIPLED": EMI.append(y.inputs["Emission Strength"])
    if S.world and S.world.node_tree: EMI+=[y.inputs[1] for y in S.world.node_tree.nodes if y.type=="BACKGROUND"]
    A={};C=dict(da=I0,w=w,h=h,prof=int(PROF),rac=RAC,v=[],p=[],f=[],d=[],l=[],luce=[],schermi={k:[] for k in F.schermi},raggi={k:rag(o) for k,o in F.schermi.items()},mossi={str(k):[] for k in GR},nomi={str(k):o.name for k,o in GR.items()});dg=bpy.context.evaluated_depsgraph_get();ff=lambda M: [round(float(x),7) for r in M for x in r];FI=[]
    F.salta=True          # solo telecamera e schermi: il corpo non serve qui ed e' lento
    for i in range(I0,I1+1):
        try: muovi(i/60)
        except Exception:
            if R.DA*60-2<=i<=R.A*60+2: raise
            muovi(min(max(i/60,R.DA),R.A))       # qualche secondo prima e dopo serve agli attacchi: chi non lo regge resta fermo
        if PROF: F.luci(min(max(i/60,R.DA),R.A));FI.append(firma())
        agg();A[i]={k:ang(o) for k,o in F.schermi.items()};c=F.cam.data;do=c.dof;[C["schermi"][k].append(ang3(o)) for k,o in F.schermi.items()]
        C["v"].append(ff(F.cam.matrix_world.normalized().inverted()));C["p"].append(ff(F.cam.calc_matrix_camera(dg,x=w,y=h)));C["l"].append(round(c.lens,4))
        C["f"].append(round((-(F.cam.matrix_world.normalized().inverted()@do.focus_object.matrix_world.translation).z) if do.focus_object else do.focus_distance,5));C["d"].append(round(do.aperture_fstop,4) if do.use_dof else 0)
        for k,o in GR.items(): C["mossi"][str(k)].append(ff(o.matrix_world))
    if FI: X=np.array(FI,np.float64);X=X/np.maximum(X.max(0),1e-9);d=np.sort(np.abs(np.diff(X,axis=0,prepend=X[:1])),1)[:,::-1];C["luce"]=[round(float(x),5) for x in (d[:,0]+d[:,1:6].sum(1)*.2 if d.shape[1]>5 else d.sum(1))]
    for k,v in C["schermi"].items():
        if max(np.ptp(np.array(v),axis=0))<1e-5: C["schermi"][k]=v[:1]
    scrivi(D+"/camera.json",json.dumps(C,separators=(",",":")));scrivi(D+"/angoli.json",json.dumps(A));F.salta=False
# ---------- scena gemella solo per la profondita': stessi oggetti, niente sfocature, 1 campione
def gemella():
    P=bpy.data.scenes.new("prof");r=P.render;r.engine="CYCLES";c=P.cycles;c.device="CPU";c.samples=1;c.use_adaptive_sampling=False;c.use_denoising=False;c.max_bounces=0;c.transparent_max_bounces=0;c.sample_clamp_direct=0;c.sample_clamp_indirect=0;c.pixel_filter_type="BLACKMAN_HARRIS";c.filter_width=.01
    r.use_motion_blur=False;r.use_persistent_data=True;r.threads_mode="FIXED";r.threads=2;r.film_transparent=True;r.resolution_x=w;r.resolution_y=h;r.resolution_percentage=100;r.image_settings.file_format="OPEN_EXR";r.image_settings.color_depth="32";r.image_settings.exr_codec="NONE";r.image_settings.color_mode="RGBA";r.use_compositing=False;r.use_sequencer=False
    k=bpy.data.cameras.new("cprof");kc=bpy.data.objects.new("cprof",k);P.collection.objects.link(kc);P.camera=kc
    m=bpy.data.materials.new("zeta");m.use_nodes=True;t=m.node_tree;t.nodes.clear();a=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");cd=t.nodes.new("ShaderNodeCameraData");oi=t.nodes.new("ShaderNodeObjectInfo");cx=t.nodes.new("ShaderNodeCombineColor")
    t.links.new(cd.outputs["View Z Depth"],cx.inputs[0]);t.links.new(oi.outputs["Object Index"],cx.inputs[1]);t.links.new(cx.outputs[0],e.inputs[0]);t.links.new(e.outputs[0],a.inputs[0]);P.view_layers[0].material_override=m
    for o in OB: P.collection.objects.link(o)
    return P
def profondita(P,t,out):
    k=P.camera;c,z=F.cam.data,k.data;k.matrix_world=F.cam.matrix_world.copy()
    for q in("type","lens","sensor_width","sensor_height","sensor_fit","shift_x","shift_y","clip_start","clip_end","ortho_scale"): setattr(z,q,getattr(c,q))
    z.dof.use_dof=False;P.frame_current=S.frame_current;e=f"/dev/shm/gp_{os.getpid()}.exr";P.render.filepath=e;bpy.ops.render.render(write_still=True,scene="prof")
    im=bpy.data.images.load(e);im.colorspace_settings.name="Non-Color";W,H=im.size;q=np.empty(W*H*4,np.float32);im.pixels.foreach_get(q);bpy.data.images.remove(im);os.remove(e);q=q.reshape(H,W,4)[::-1]
    v=q[...,3]>.5;zz=np.where(v,np.clip((np.log2(np.maximum(q[...,0],1e-6))+6)/14,1/65535,1)*65535+.5,0).astype(np.uint16);os.makedirs(D+"/prof",exist_ok=True)
    Image.fromarray(zz).save(out+".tmp",format="PNG",compress_level=6)
    if GR: Image.fromarray(np.where(v,np.clip(q[...,1]+.5,0,255),0).astype(np.uint8)).save(out[:-4]+".id.png")
    os.replace(out+".tmp",out)
GEM=gemella() if PROF else None
def istanti(q):
    """"t1,t2" oppure auto:min:max:parallasse[:quota] (oppure film[:quota]) = li sceglie motore/piano.py dal percorso (gap in sessantesimi)"""
    if q.startswith("film"): q=(VF.get("piano") or FJ.get("piano") or "auto:5:10:90")+q[4:]      # film:quota = il piano scritto in film.json per la ripresa
    if not q.startswith("auto"): return [float(x) for x in q.split(",") if x.strip() not in("","-")]
    sys.path.append(Q+"/motore");import piano;a=q.split(":")[1:];C=json.load(open(D+"/camera.json"));f=VF;L=[x/60 for x in piano.ordine(piano.istanti(C,f.get("da",R.DA),f.get("a",R.A),*[g(x) for g,x in zip((int,int,float),a)]))];scrivi(D+"/piano.json",json.dumps([f"{x:07.3f}" for x in L]));return L[:max(2,math.ceil(len(L)*float(a[3])))] if len(a)>3 else L
T0=time.time();BASTA=float(os.environ.get("BASTA","1e9"))      # BASTA=250: esce pulito dopo tanti secondi, il resto al giro dopo
for t in istanti(sys.argv[6]):      # "-" = solo camera.json e angoli.json
    if time.time()-T0>BASTA: print("BASTA",n,flush=True);break
    t=round(t*60)/60 if abs(t*60-round(t*60))<.04 else t   # 1.883 vuol dire 113/60
    out=f"{D}/{t:07.3f}"+(".jpg" if COMP else ".png");zf=f"{D}/prof/{t:07.3f}.png";tt=time.time();cp=[time.process_time()];ok=lambda f: os.path.exists(f) and (TIENI or os.path.getmtime(f)>SORG)
    if ok(out) and (not PROF or ok(zf)): continue
    if S.render.use_motion_blur:
        for f in(0,1,2):
            for o in muovi(t+(f-1)/FPS): o.keyframe_insert("location",frame=f);o.keyframe_insert("rotation_quaternion" if o.rotation_mode=="QUATERNION" else "rotation_euler",frame=f);o.keyframe_insert("scale",frame=f)
        S.frame_set(1);S.render.motion_blur_position="CENTER"
    muovi(t);F.luci(t);agg();tz=0
    cp.append(time.process_time())
    if PROF and not ok(zf): profondita(GEM,t,zf);tz=time.time()-tt
    cp.append(time.process_time())
    if ok(out): continue
    S.cycles.seed=int(t*60);e=f"/dev/shm/g_{os.getpid()}.exr";S.render.filepath=e;bpy.ops.render.render(write_still=True);cp.append(time.process_time())
    im=bpy.data.images.load(e);im.colorspace_settings.name="Non-Color";W,H=im.size;q=np.empty(W*H*4,np.float32);im.pixels.foreach_get(q);bpy.data.images.remove(im);al=(np.clip(q.reshape(H,W,4)[::-1,:,3],0,1)*255).astype(np.uint8);im=sviluppa(e,esp=.15,bloom=.11,grana=0,vign=.22).convert("RGB")
    if COMP: Image.fromarray(al).save(out[:-4]+".a.png",compress_level=6);im.save(out+".tmp",format="JPEG",quality=96,subsampling=0)
    else: Image.fromarray(np.dstack([np.asarray(im),al]),"RGBA").save(out+".tmp",format="PNG")
    os.replace(out+".tmp",out);os.remove(e);cp.append(time.process_time());print("FATTO",n,round(t,3),round(time.time()-tt,1),"s · cpu: posa %.1f profondita' %.1f resa %.1f sviluppo %.1f"%tuple(b-a for a,b in zip(cp,cp[1:])),flush=True)
