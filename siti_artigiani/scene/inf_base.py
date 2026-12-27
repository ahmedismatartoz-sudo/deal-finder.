"""inf_base.py · pezzi comuni di serramenti e climatizzatori: resa, sviluppo, profondita', profili a sezione vera, tende, paesaggio"""
import sys,os
R_="/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d"
for q in(R_+"/src",R_+"/rip"):
    if q not in sys.path: sys.path.insert(0,q)
from am_casa import *
import comune_v1 as CV
from PIL import Image
MIS=dict(v=(864,1296),l=(1440,900),d=(864,1080))
class Scena(Amb):
    """dopo=True/False, det=nome del dettaglio o None"""
    svil=dict(esp=0,bloom=.09,sat=1.12,contr=1.15,vign=.16,grana=.004)
    def __init__(s,dopo,det=None,sp=16):
        s.dopo=dopo;s.det=det;s.via=[];super().__init__(864,1296,sp);c=s.S.cycles;c.adaptive_threshold=.09;c.adaptive_min_samples=6;c.diffuse_bounces=2;c.max_bounces=4;c.transmission_bounces=2;c.transparent_max_bounces=10;c.sample_clamp_indirect=4;s.S.render.film_transparent=False
    def cam_(s,pos,yaw=0,lens=35,shift=(0,0),mirino=None,f=None,fuoco=None):
        c=s.cam;d=c.data;d.sensor_width=36;d.sensor_fit="AUTO";d.shift_x,d.shift_y=shift;d.dof.use_dof=False
        if mirino is not None: mira(c,pos,mirino,lens,f,fuoco)
        else: c.location=pos;c.rotation_mode="QUATERNION";c.rotation_quaternion=Euler((PI/2,0,math.radians(yaw))).to_quaternion();d.lens=lens
    def rendi(s,w,h,k=1.,tieni=None):
        S=s.S;S.render.resolution_x=int(w*k);S.render.resolution_y=int(h*k);f=f"/dev/shm/inf_{os.getpid()}.exr";S.render.filepath=f;t=time.time();bpy.ops.render.render(write_still=True);im=sviluppa(f,**s.svil);(__import__("shutil").move(f,tieni) if tieni else os.remove(f));print(f"RESA {S.render.resolution_x}x{S.render.resolution_y} {time.time()-t:.0f}s",flush=True);return im
    def profondita(s,w,h,vicino,lontano):
        """passo Z: distanza dalla camera, 1/z normalizzata, bianco = vicino; vetri tolti"""
        S=s.S;m=bpy.data.materials.new("zeta");m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");z=t.nodes.new("ShaderNodeCameraData").outputs["View Z Depth"]
        v=_mat(t,"DIVIDE",_mat(t,"SUBTRACT",_mat(t,"DIVIDE",1.,z),1/lontano),1/vicino-1/lontano,cl_=True);t.links.new(v,e.inputs[1]);t.links.new(e.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE"
        for o in s.via: o.hide_render=True
        vl=bpy.context.view_layer;vl.material_override=m;W=S.world;S.world=None;sp=S.cycles.samples;S.cycles.samples=12;dn=S.cycles.use_denoising;S.cycles.use_denoising=False;S.cycles.max_bounces=0;S.render.resolution_x=w;S.render.resolution_y=h;f=f"/dev/shm/infz_{os.getpid()}.exr";S.render.filepath=f;bpy.ops.render.render(write_still=True)
        im=bpy.data.images.load(f);im.colorspace_settings.name="Non-Color";a=np.empty(w*h*4,np.float32);im.pixels.foreach_get(a);bpy.data.images.remove(im);os.remove(f);a=np.clip(a.reshape(h,w,4)[::-1,:,0],0,1)**.75;a=np.clip(a/max(.05,np.percentile(a,99.8)),0,1)
        for o in s.via: o.hide_render=False
        vl.material_override=None;S.world=W;S.cycles.samples=sp;S.cycles.use_denoising=dn;S.cycles.max_bounces=4;return Image.fromarray((a*255+.5).astype(np.uint8),"L")
def salva(im,f,kb,q=82):
    os.makedirs(os.path.dirname(f),exist_ok=True)
    while True:
        im.save(f,"WEBP",quality=q,method=6)
        if os.path.getsize(f)<=kb*1000 or q<45: break
        q-=4
    print(f"FATTO {f} {im.size} {os.path.getsize(f)//1000} KB q{q}",flush=True)
def lavora(nome,Cl,camere,vic,lon,argv):
    """argomenti: prova | tutti | prima dopo prima_l dopo_l prof prof_l d1 d2 d3"""
    D=f"{R_}/web/m/{nome}";V=argv or ["tutti"]
    if "tutti" in V: V=["prima","dopo","prima_l","dopo_l","prof","prof_l","d1","d2","d3"]
    if V[0]=="prova":
        F=[]
        for v in V[1:] or ["prima","dopo","dopo_l","d1","d2","d3"]:
            det=v if v[0]=="d" and v[1:].isdigit() else None;s=Cl(det is not None or v.startswith("dopo"),det,14);b=det or ("l" if v.endswith("_l") else "v");camere(s,b);F.append(s.rendi(*MIS["d" if det else b],.36))
        h=max(i.size[1] for i in F);im=Image.new("RGB",(sum(i.size[0]+6 for i in F),h));x=0
        for i in F: im.paste(i,(x,0));x+=i.size[0]+6
        im.save(f"{R_}/prove/{nome}_{V[1] if len(V)==2 else 'x'}.jpg",quality=92);return
    G={}
    for v in V: det=v if v in("d1","d2","d3") else None;G.setdefault((det is not None or not v.startswith("prima"),det),[]).append(v)
    for (dopo,det),L in G.items():
        s=Cl(dopo,det)
        for v in L:
            b=det or ("l" if v.endswith("_l") else "v");camere(s,b)
            if v.startswith("prof"): salva(s.profondita(*((960,600) if b=="l" else (540,810)),vic,lon),f"{D}/{v}.webp",90)
            else: salva(s.rendi(*MIS["d" if det else b],tieni=f"{R_}/resa/{nome}_{v}.exr"),f"{D}/{v}.webp",160 if det else 230)
# ------------------------------------------------------------ geometrie
def smussa(P,r=.0012,n=2):
    """arrotonda gli angoli di un poligono chiuso"""
    P=[Vector(q) for q in P];R=[]
    for i,q in enumerate(P):
        a,b=P[i-1]-q,P[(i+1)%len(P)]-q;k=min(r,a.length*.45,b.length*.45);p0,p1=q+a.normalized()*k,q+b.normalized()*k
        for j in range(n+1): u=j/n;R.append(tuple(p0*(1-u)**2+q*2*u*(1-u)+p1*u*u))
    return R
def giro_telaio(B,x0,x1,z0,z1,sez,m,r=.0015):
    """sezione (a = verso il centro, y = profondita') girata attorno al rettangolo, angoli a 45"""
    S=smussa(sez,r);n=len(S);vs=[(cx+sx*a,y,cz+sz*a) for cx,sx,cz,sz in((x0,1,z0,1),(x1,-1,z0,1),(x1,-1,z1,-1),(x0,1,z1,-1)) for a,y in S]
    B.facce(vs,[(k*n+j,((k+1)%4)*n+j,((k+1)%4)*n+(j+1)%n,k*n+(j+1)%n) for k in range(4) for j in range(n)],m)
def estr(B,sez,x0,x1,m,r=0,liscio=False,tappi=True):
    """sezione (y,z) tirata lungo X"""
    S=smussa(sez,r) if r else sez;n=len(S);B.facce([(x,y,z) for x in(x0,x1) for y,z in S],[(j,(j+1)%n,n+(j+1)%n,n+j) for j in range(n)],m,liscio=liscio)
    if tappi: B.facce([(x0,y,z) for y,z in S],[tuple(range(n))],m);B.facce([(x1,y,z) for y,z in S],[tuple(range(n))],m)
def tenda2(n,x0,x1,y,h,m,pieghe=8,amp=.04,vento=0,seme=0,z0=.015,spinta=0,nz=26):
    """tenda lungo X, pieghe fitte in alto e morbide sotto; vento = quanto si gonfia verso -Y, spinta = verso X"""
    N=pieghe*14;V_=[];r=random.Random(seme);f1,f2,f3=[r.uniform(0,6) for _ in range(3)]
    for i in range(N+1):
        u=i/N;ph=u*pieghe*2*PI+.7*math.sin(u*7+f1)
        for j in range(nz+1):
            v=j/nz;k=1-v;w=math.sin(min(1,k*1.15)*PI*.72)*k**.5;a=amp*(.55+.6*k)
            V_.append((x0+(x1-x0)*u+.35*a*math.sin(ph*.5+f2+k*2)*k+spinta*w*(.4+.6*u),y+a*math.sin(ph+.5*k*math.sin(u*9+f3))-vento*w*(.55+.45*math.sin(u*PI*1.1+.5+k*.8)),z0+(h-z0)*v+.03*vento*w))
    F_=[(i*(nz+1)+j,(i+1)*(nz+1)+j,(i+1)*(nz+1)+j+1,i*(nz+1)+j+1) for i in range(N) for j in range(nz)];return mesh(n,V_,F_,m,liscio=True)
def velo(n,col,passa=.28,luce_=.6):
    """lino leggero: lascia vedere e si accende in controluce"""
    m=lino_tenda(n,col,luce_);t=m.node_tree;o=next(q for q in t.nodes if q.type=="OUTPUT_MATERIAL");x0=o.inputs[0].links[0].from_node;tr=t.nodes.new("ShaderNodeBsdfTransparent");x=t.nodes.new("ShaderNodeMixShader");P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(160,160,6);t.links.new(P,mp.inputs[0])
    t.links.new(_mat(t,"MULTIPLY_ADD",rumore(t,1,2,.5,mp.outputs[0]).outputs[0],.25,passa-.12,cl_=True),x.inputs[0]);t.links.new(x0.outputs[0],x.inputs[1]);t.links.new(tr.outputs[0],x.inputs[2]);t.links.new(x.outputs[0],o.inputs[0]);return m
def poltrona(boc,leg,loc,rz):
    q=vuoto("polt",loc,(0,0,rz));L=[sol("pl_b",.76,.80,.20,.16,.05,boc,asse="z",c=(0,0,.27),bs=6),sol("pl_s",.24,.88,.60,.11,.09,boc,asse="z",c=(-.36,0,.55),bs=6)]+[sol("pl_br",.72,.18,.40,.08,.07,boc,asse="z",c=(.0,a,.42),bs=6) for a in(-.42,.42)]+[cuscino("pl_c",(.06,0,.43),.70,.66,.24,(0,0,0),boc,32),cuscino("pl_k",(-.17,0,.68),.60,.46,.20,(0,1.25,0),boc,32)]+[cil("pl_p",(a,b,.09),.013,.19,leg,16,r2=.020) for a in(-.29,.27) for b in(-.32,.32)];[figlio(o,q) for o in L];return q
def macchia(m,fac,col,modo="MULTIPLY",r=None):
    """aggiunge una macchia sopra il colore di un materiale: fac(t,posizione) -> uscita 0..1"""
    t=m.node_tree;b=next(q for q in t.nodes if q.type=="BSDF_PRINCIPLED");g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];k=fac(t,g);i=b.inputs["Base Color"];t.links.new(_mix(t,modo,k,i.links[0].from_socket if i.links else tuple(i.default_value[:3]),col),i);return m
def xyz(t,P): x=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(P,x.inputs[0]);return x.outputs
def colline(n,y,base,h,col,col2,foschia,seme,L=260,passo=1.6,filari=False):
    """cresta di colline a distanza y; foschia = (colore, quanto)"""
    N=90;K=14;V_=[];r=random.Random(seme);f=[(r.uniform(.6,2.6)/L*2*PI,r.uniform(0,6),r.uniform(.3,1)) for _ in range(5)];W=y*1.9+30
    for i in range(N+1):
        x=(i/N-.5)*2*W;c=h*(.55+.45*sum(a*math.sin(x*w+p_) for w,p_,a in f)/2.2)
        for j in range(K+1): v=j/K;V_.append((x,y+v*y*.6,base+(c-0)*math.sin(v*PI/2)+.02*h*math.sin(x*.3+v*9)))
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];c=rampa(t,rumore(t,3.5/y**.8,5,.62,P).outputs[0],[(.36,col),(.62,col2)]).outputs[0]
    if filari:
        wv=t.nodes.new("ShaderNodeTexWave");wv.inputs["Scale"].default_value=.35;wv.inputs["Distortion"].default_value=.6;t.links.new(P,wv.inputs[0]);c=_mix(t,"MULTIPLY",.7,c,rampa(t,wv.outputs[1],[(.3,.45),(.6,1.)]).outputs[0])
    b.inputs["Roughness"].default_value=1;b.inputs["Specular IOR Level"].default_value=0;t.links.new(_mix(t,"MIX",foschia[1],c,(0,0,0)),b.inputs["Base Color"]);b.inputs["Emission Color"].default_value=(*foschia[0],1);b.inputs["Emission Strength"].default_value=foschia[1]*foschia[2];m.cycles.emission_sampling="NONE"
    return mesh(n,V_,[(i*(K+1)+j,(i+1)*(K+1)+j,(i+1)*(K+1)+j+1,i*(K+1)+j+1) for i in range(N) for j in range(K)],m,liscio=True)
__all__=[k for k in globals() if not k.startswith("__")]
