"""mondo.py: materiali con texture vere (ambientCG CC0), costruttore di mesh, vegetazione, villette, lampioni. Usato da strada.py e officina.py"""
from comune import *
T=A+"/tex"
def cl(x): return max(0.,min(1.,x))
def p(t,a,b,c="s"):
    x=cl((t-a)/(b-a));return {"s":x*x*(3-2*x),"o":1-(1-x)**3,"i":x**3,"io":4*x**3 if x<.5 else 1-(-2*x+2)**3/2,"l":x,"b":1+2.4*(x-1)**3+1.4*(x-1)**2}[c]
def _img(t,f,dati=False,vec=None,box=True,alfa=False):
    i=t.nodes.new("ShaderNodeTexImage");i.image=bpy.data.images.load(f"{T}/{f}",check_existing=True)
    if dati: i.image.colorspace_settings.name="Non-Color"
    if box: i.projection="BOX";i.projection_blend=.15
    if vec: t.links.new(vec,i.inputs[0])
    return i
def _mix(t,modo,f,a,b):
    m=t.nodes.new("ShaderNodeMix");m.data_type="RGBA";m.blend_type=modo
    for k,v in((0,f),(6,a),(7,b)):
        if isinstance(v,(int,float)) and k==0: m.inputs[0].default_value=v
        elif isinstance(v,tuple): m.inputs[k].default_value=(*v,1)
        else: t.links.new(v,m.inputs[k])
    return m.outputs[2]
def _mat(t,op,a,b=None,c=None,cl_=False):
    m=t.nodes.new("ShaderNodeMath");m.operation=op;m.use_clamp=cl_
    for i,v in enumerate((a,b,c)):
        if v is None: continue
        if isinstance(v,(int,float)): m.inputs[i].default_value=v
        else: t.links.new(v,m.inputs[i])
    return m.outputs[0]
def pbr(n,base,m_=2.,tinta=(1,1,1),r=None,rk=1.,bump=.6,uv=False,met=0,est="jpg",macchie=.35,coat=0,rot=0,mult=1.,sat=1.):
    """materiale fotografico: m_ = metri coperti dalla texture; tinta moltiplica; macchie = variazione larga di tono"""
    m,t,b=nodi(n);mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(1/m_,)*3;mp.inputs["Rotation"].default_value[2]=rot
    if uv: s=t.nodes.new("ShaderNodeTexCoord").outputs["UV"]
    else: s=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    t.links.new(s,mp.inputs[0]);v=mp.outputs[0];c=_img(t,base+"_C.jpg",vec=v,box=not uv).outputs[0]
    if sat!=1: h=t.nodes.new("ShaderNodeHueSaturation");h.inputs["Saturation"].default_value=sat;t.links.new(c,h.inputs["Color"]);c=h.outputs[0]
    c=_mix(t,"MULTIPLY",1.,c,tuple(k*mult for k in tinta));g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    if macchie: f=rumore(t,.55,4,.6,g);q=rampa(t,f.outputs[0],[(.32,1-macchie),(.68,1.)]);c=_mix(t,"MULTIPLY",1.,c,q.outputs[0])
    t.links.new(c,b.inputs["Base Color"]);b.inputs["Metallic"].default_value=met;b.inputs["Coat Weight"].default_value=coat
    if r is None and os.path.exists(f"{T}/{base}_R.jpg"): t.links.new(_mat(t,"MULTIPLY",_img(t,base+"_R.jpg",True,v,not uv).outputs[0],rk,cl_=True),b.inputs["Roughness"])
    else: b.inputs["Roughness"].default_value=.7 if r is None else r
    if bump:
        d=base+"_D.jpg" if os.path.exists(f"{T}/{base}_D.jpg") else base+"_C.jpg";bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=bump;bu.inputs["Distance"].default_value=.012*m_
        t.links.new(_img(t,d,True,v,not uv).outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"])
    return m
def asfalto(n,m_=3.,pozze=(.50,.58),col=.75,base="Asf",macchia=.0):
    """asfalto bagnato: zone d'acqua a specchio, zone umide, grana vera"""
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(1/m_,)*3;t.links.new(g,mp.inputs[0]);v=mp.outputs[0]
    c=_img(t,base+"_C.jpg",vec=v).outputs[0];w=rumore(t,.32,5,.62,g).outputs[0];f=rumore(t,2.6,4,.6,g).outputs[0]
    q=rampa(t,_mat(t,"MULTIPLY_ADD",f,.16,_mat(t,"SUBTRACT",w,.08)),[(pozze[0],0.),(pozze[1],1.)]).outputs[0]
    scura=_mix(t,"MULTIPLY",1.,c,(.42*col,.43*col,.45*col));chiara=_mix(t,"MULTIPLY",1.,c,(col,col,col*1.02));t.links.new(_mix(t,"MIX",q,chiara,scura),b.inputs["Base Color"])
    r=_mat(t,"MULTIPLY_ADD",_mat(t,"SUBTRACT",1.,q),.30,_mat(t,"MULTIPLY_ADD",f,.10,-.02,cl_=True),cl_=True);t.links.new(r,b.inputs["Roughness"])
    bu=t.nodes.new("ShaderNodeBump");bu.inputs["Distance"].default_value=.012;t.links.new(_mat(t,"MULTIPLY_ADD",q,-.80,.90),bu.inputs["Strength"]);t.links.new(_img(t,base+"_C.jpg",True,v).outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);b.inputs["IOR"].default_value=1.45;return m
def foglia_m(n,c1,c2,luc=.35):
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    r=rampa(t,rumore(t,9,2,.6,g).outputs[0],[(.3,c1),(.7,c2)]).outputs[0];d=t.nodes.new("ShaderNodeBsdfDiffuse");tr=t.nodes.new("ShaderNodeBsdfTranslucent");gl=t.nodes.new("ShaderNodeBsdfGlossy");gl.inputs["Roughness"].default_value=.38
    t.links.new(r,d.inputs[0]);t.links.new(_mix(t,"MULTIPLY",1.,r,(1.5,1.6,.7)),tr.inputs[0]);a=t.nodes.new("ShaderNodeMixShader");a.inputs[0].default_value=luc;t.links.new(d.outputs[0],a.inputs[1]);t.links.new(tr.outputs[0],a.inputs[2]);e=t.nodes.new("ShaderNodeMixShader");e.inputs[0].default_value=.06;t.links.new(a.outputs[0],e.inputs[1]);t.links.new(gl.outputs[0],e.inputs[2]);t.links.new(e.outputs[0],o.inputs[0]);return m
def finestra_m(n,col,s,seme=0):
    """stanza accesa vista da fuori: tende, luce dall'alto, ombre di mobili"""
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];sx=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g,sx.inputs[0])
    mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(9,9,.35);mp.inputs["Location"].default_value=(seme*3.1,0,0);t.links.new(g,mp.inputs[0]);tende=rampa(t,rumore(t,1.6,3,.6,mp.outputs[0]).outputs[0],[(.35,.35),(.65,1.)]).outputs[0]
    mob=rampa(t,rumore(t,1.1,1,.4,g).outputs[0],[(.42,.25),(.52,1.)]).outputs[0];c=_mix(t,"MULTIPLY",1.,_mix(t,"MULTIPLY",.8,tende,mob),col);t.links.new(c,e.inputs[0]);e.inputs[1].default_value=s;t.links.new(e.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE";return m
# ---------- costruttore: tante parti, una sola mesh
class Costr:
    def __init__(s,n): s.n=n;s.v=[];s.f=[];s.m=[];s.uv=[];s.mat=[];s.sm=[]
    def _m(s,m):
        if m not in s.mat: s.mat.append(m)
        return s.mat.index(m)
    def facce(s,vs,fs,m,uv=None,liscio=False):
        b=len(s.v);k=s._m(m);s.v+=[tuple(map(float,q)) for q in vs]
        for i,f in enumerate(fs): s.f.append(tuple(b+j for j in f));s.m.append(k);s.sm.append(liscio);s.uv+=(uv[i] if uv else [(0,0)]*len(f))
    def quad(s,a,b,c,d,m,uv=None): s.facce([a,b,c,d],[(0,1,2,3)],m,[uv] if uv else None)
    def box(s,c,d,m,rz=0,ry=0,rx=0):
        R=Euler((rx,ry,rz)).to_matrix() if (rx or ry or rz) else None;vs=[]
        for i in(-.5,.5):
            for j in(-.5,.5):
                for k in(-.5,.5):
                    q=Vector((i*d[0],j*d[1],k*d[2]));q=(R@q) if R else q;vs.append((c[0]+q.x,c[1]+q.y,c[2]+q.z))
        s.facce(vs,[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)],m)
    def cil(s,a,b,r,m,seg=10,r2=None,tappi=True):
        a,b=Vector(a),Vector(b);d=(b-a).normalized();u=d.orthogonal().normalized();w=d.cross(u);r2=r if r2 is None else r2;vs=[]
        for c,rr in((a,r),(b,r2)):
            for i in range(seg): q=2*math.pi*i/seg;vs.append(c+(u*math.cos(q)+w*math.sin(q))*rr)
        s.facce(vs,[(i,(i+1)%seg,seg+(i+1)%seg,seg+i) for i in range(seg)],m,liscio=True)
        if tappi: s.facce(vs[:seg],[tuple(range(seg))[::-1]],m);s.facce(vs[seg:],[tuple(range(seg))],m)
    def tubo(s,P,r,m,seg=8):
        for a,b in zip(P[:-1],P[1:]): s.cil(a,b,r,m,seg,tappi=False)
    def giro(s,prof,m,seg=32,c=(0,0,0),asse="z",chiudi=False):
        """solido di rotazione: prof=[(r,h)...]"""
        vs=[];n=len(prof)
        for i in range(seg):
            a=2*math.pi*i/seg
            for r,h in prof:
                q=(r*math.cos(a),r*math.sin(a),h);q={"z":q,"x":(q[2],q[0],q[1]),"y":(q[0],q[2],q[1])}[asse];vs.append((c[0]+q[0],c[1]+q[1],c[2]+q[2]))
        s.facce(vs,[(i*n+j,((i+1)%seg)*n+j,((i+1)%seg)*n+j+1,i*n+j+1) for i in range(seg) for j in range(n-1)],m,liscio=True)
    def parete(s,o,u,n,w,h,buchi,m,prof=.22,ms=None):
        """parete verticale con buchi veri. o=angolo basso, u=direzione, n=normale verso fuori; buchi=[(u0,u1,z0,z1)]"""
        o,u,n=Vector(o),Vector(u),Vector(n);P=lambda a,z,d=0:o+u*a+Vector((0,0,z))-n*d;us=sorted({0,w,*[k for b in buchi for k in b[:2]]});zs=sorted({0,h,*[k for b in buchi for k in b[2:]]})
        for a,b in zip(us,us[1:]):
            for c,d in zip(zs,zs[1:]):
                if any(q[0]<=a and b<=q[1] and q[2]<=c and d<=q[3] for q in buchi): continue
                s.quad(P(a,c),P(b,c),P(b,d),P(a,d),m)
        for a,b,c,d in buchi:
            k=ms or m;s.quad(P(a,c),P(a,c,prof),P(b,c,prof),P(b,c),k);s.quad(P(a,d),P(b,d),P(b,d,prof),P(a,d,prof),k);s.quad(P(a,c),P(a,d),P(a,d,prof),P(a,c,prof),k);s.quad(P(b,c),P(b,c,prof),P(b,d,prof),P(b,d),k)
        return P
    def fine(s,col=None,agg=True):
        me=bpy.data.meshes.new(s.n);me.from_pydata(s.v,[],s.f);[me.materials.append(m) for m in s.mat];me.polygons.foreach_set("material_index",s.m);me.polygons.foreach_set("use_smooth",s.sm);l=me.uv_layers.new();l.data.foreach_set("uv",np.array(s.uv,np.float32).ravel());me.update();o=bpy.data.objects.new(s.n,me)
        if agg: link(o,col)
        return o
def inst(o,loc,rz=0,s=1,n=None,col=None,rot=None):
    q=bpy.data.objects.new(n or o.name+"_i",o.data);q.location=loc;q.rotation_euler=rot or (0,0,rz);q.scale=(s,)*3 if isinstance(s,(int,float)) else s;return link(q,col)
def mesh_np(n,V,F,m,liscio=False,agg=True):
    """mesh da numpy, facce tutte con lo stesso numero di vertici"""
    me=bpy.data.meshes.new(n);k=F.shape[1];me.vertices.add(len(V));me.vertices.foreach_set("co",V.astype(np.float32).ravel());me.loops.add(F.size);me.loops.foreach_set("vertex_index",F.astype(np.int32).ravel());me.polygons.add(len(F));me.polygons.foreach_set("loop_start",np.arange(0,F.size,k,dtype=np.int32))
    if liscio: me.polygons.foreach_set("use_smooth",np.ones(len(F),bool))
    me.materials.append(m);me.update(calc_edges=True);o=bpy.data.objects.new(n,me);return link(o) if agg else o
# ---------- vegetazione: foglie vere (rombi piegati), niente trasparenze
def foglie(n,C,D,mis,m,seme=0,larg=.55):
    """C centri (N,3), D direzioni (N,3)"""
    g=np.random.default_rng(seme);N=len(C);D=D/np.maximum(1e-6,np.linalg.norm(D,axis=1,keepdims=True));r=g.normal(size=(N,3));U=np.cross(D,r);U/=np.maximum(1e-6,np.linalg.norm(U,axis=1,keepdims=True));W=np.cross(D,U);s=mis*g.uniform(.65,1.35,(N,1));w=s*larg*.5
    V=np.stack([C,C+D*s*.45+U*w+W*w*.35,C+D*s,C+D*s*.45-U*w+W*w*.35],1).reshape(-1,3);i=np.arange(N)*4;return mesh_np(n,V,np.concatenate([np.stack([i,i+1,i+2],1),np.stack([i,i+2,i+3],1)]),m,agg=False)
def siepe(n,L,h,d,m,dens=2600,mis=.055,seme=0):
    """siepe lungo Y, squadrata ma viva: foglie sulla pelle"""
    g=np.random.default_rng(seme);A_=2*L*h+L*d+2*d*h;N=int(A_*dens);f=g.choice(5,N,p=np.array([L*h,L*h,L*d,d*h,d*h])/A_);a,b=g.random(N),g.random(N);C=np.empty((N,3));O=np.empty((N,3))
    for k,(fx,no) in enumerate([(lambda a,b:(-d/2+0*a,(a-.5)*L,b*h),(-1,0,0)),(lambda a,b:(d/2+0*a,(a-.5)*L,b*h),(1,0,0)),(lambda a,b:((b-.5)*d,(a-.5)*L,h+0*a),(0,0,1)),(lambda a,b:((a-.5)*d,-L/2+0*a,b*h),(0,-1,0)),(lambda a,b:((a-.5)*d,L/2+0*a,b*h),(0,1,0))]): q=f==k;C[q]=np.stack(fx(a[q],b[q]),1);O[q]=no
    o_=.05*np.sin(C[:,1]*3.1+seme)+.04*np.sin(C[:,1]*7.7+C[:,2]*5)+.03*np.sin(C[:,2]*9+seme);C+=O*(o_[:,None]+g.normal(-.02,.045,(N,1)));o=foglie(n,C,O*.7+g.normal(0,.7,(N,3))+np.array([0,0,.45]),mis,m,seme);return o
def albero(n,h,m_leg,m_fo,seme=0,tipo="tiglio",foglie_n=30000,mis=.12):
    """ritorna (tronco, chioma) senza collegarli"""
    g=np.random.default_rng(seme);B=Costr(n+"_leg");punte=[]
    if tipo=="cipresso":
        B.cil((0,0,0),(0,0,h*.9),.13,m_leg,8,.03);N=foglie_n;z=g.random(N)**.8;R=.62*h/7*np.sin(np.clip(z*1.03+.03,0,1)*math.pi)**.55*(1-z*.45)*(1+.10*np.sin(z*40+seme));a=g.random(N)*6.283;R*=1+.08*np.sin(a*5+z*20);q=R*(1-np.abs(g.normal(0,.10,N)));C=np.stack([q*np.cos(a),q*np.sin(a),.25+z*(h-.25)],1);D=np.stack([np.cos(a)*.35,np.sin(a)*.35,np.ones(N)],1)+g.normal(0,.28,(N,3));return B.fine(agg=False),foglie(n+"_fo",C,D,mis,m_fo,seme,.35)
    def ramo(a,d,l,r,k):
        q=Vector(a);d=Vector(d).normalized();n_=3
        for i in range(n_):
            e=q+d*(l/n_);B.cil(q,e,r*(1-.25*i/n_),m_leg,max(4,9-2*k),r*(1-.25*(i+1)/n_),tappi=False);q=e;d=(d+Vector(g.normal(0,.13,3))+Vector((0,0,.05))).normalized()
            if k>=2: punte.append((q[:],max(.42,l*.85)))
        if k>=4: return
        for i in range(int(g.integers(3,5)) if k else 5):
            u=d.orthogonal().normalized();u.rotate(Quaternion(d,g.random()*6.283));an=g.uniform(.45,.95) if tipo!="pino" else g.uniform(.6,1.05);ramo(q,d*math.cos(an)+u*math.sin(an)+Vector((0,0,.12)),l*g.uniform(.62,.82),r*.58,k+1)
    if tipo=="pino":
        c=Vector((.25,.1,h*.60));B.cil((0,0,0),c,.17*h/8,m_leg,10,.12*h/8)
        for i in range(34):
            a=g.random()*6.283;q=g.random()**.5*h*.36;e=Vector((math.cos(a)*q,math.sin(a)*q,h*(.93-.55*(q/h)**2*2.2)+g.normal(0,.12)))+Vector((.25,.1,0));m_=c.lerp(e,.55)+Vector((0,0,-.25));B.cil(c+(e-c)*0,m_,.055*h/8,m_leg,6,.035*h/8,tappi=False);B.cil(m_,e,.035*h/8,m_leg,5,.012,tappi=False);punte.append((e[:],h*.115))
    else: ramo((0,0,0),(.03,.02,1),h*.30,.15*h/7,0)
    P=np.array([q[0] for q in punte]);rr=np.array([q[1] for q in punte]);
    i=g.integers(0,len(P),foglie_n);O=g.normal(0,1,(foglie_n,3));O/=np.linalg.norm(O,axis=1,keepdims=True);ra=(rr[i]*.75*g.random(foglie_n)**.4)[:,None];C=P[i]+O*ra*np.array([1.15,1.15,.55] if tipo=="pino" else [1,1,.8]);D=O*.8+g.normal(0,.6,(foglie_n,3))+np.array([0,0,-.25 if tipo!="pino" else .6]);return B.fine(agg=False),foglie(n+"_fo",C,D,mis,m_fo,seme,.55 if tipo!="pino" else .18)
def ciuffi(n,x0,x1,y0,y1,N,h,m,seme=0,z=0):
    """erba vera, fili piegati"""
    g=np.random.default_rng(seme);C=np.stack([g.uniform(x0,x1,N),g.uniform(y0,y1,N),np.full(N,z)],1);D=np.stack([g.normal(0,.35,N),g.normal(0,.35,N),np.ones(N)],1);return foglie(n,C,D,h,m,seme,.10)
# ---------- auto: stessa mesh, altra vernice
def ricolora(a,nome,tinta,met=.75,r=.32):
    c=bpy.data.collections.new(nome);ver=vernice(nome+"_v",tinta,met,r);vec=a["vernice"]
    for o in a["col"].objects:
        q=o.copy();c.objects.link(q)
        for i,s in enumerate(q.material_slots):
            if s.material==vec: s.link="OBJECT";s.material=ver
    for q in c.objects:
        if q.parent: q.parent=next((k for k in c.objects if k.data is q.parent.data and k.name.split(".")[0]==q.parent.name.split(".")[0]),q.parent)
    return dict(col=c,vernice=ver)
def leggero(max_det=3):
    for m in bpy.data.materials:
        if m.node_tree:
            em=False
            for n in m.node_tree.nodes:
                if n.type=="TEX_NOISE" and n.inputs["Detail"].default_value>max_det: n.inputs["Detail"].default_value=max_det
                em|=n.type=="EMISSION"
            if em: m.cycles.emission_sampling="NONE"
class Corsa:
    """camera su chiavi (t, da, verso, lente, diaframma, rollio) con passaggi morbidi, mai ferma"""
    def __init__(s,cam,K,mano=.004): s.cam=cam;s.K=K;s.mano=mano
    def val(s,t,f):
        T=s.K;t=max(T[0][0],min(T[-1][0],t));i=0
        while i<len(T)-2 and t>T[i+1][0]: i+=1
        P=[np.array(f(k),float).reshape(-1) for k in T];tt=[k[0] for k in T];d=[(P[j+1]-P[j])/(tt[j+1]-tt[j]) for j in range(len(P)-1)]
        def tg(j):
            if j==0: return d[0]*.7
            if j==len(P)-1: return d[-1]*.9
            a,b=d[j-1],d[j];return np.where(a*b>0,2*a*b/(a+b+1e-12*np.sign(a+b+1e-30)),0)
        h=tt[i+1]-tt[i];u=(t-tt[i])/h;return (2*u**3-3*u*u+1)*P[i]+(u**3-2*u*u+u)*tg(i)*h+(-2*u**3+3*u*u)*P[i+1]+(u**3-u*u)*tg(i+1)*h
    def __call__(s,t,fuoco=None):
        da=s.val(t,lambda k:k[1]);a=s.val(t,lambda k:k[2]);l,f,r=[float(s.val(t,lambda k,j=j:k[j])[0]) for j in(3,4,5)];da=da+np.array([math.sin(t*2.1),math.sin(t*1.7+1),math.sin(t*2.6+2)])*s.mano;mira(s.cam,Vector(da),Vector(a),l,f if f>0 else None,Vector(fuoco) if fuoco is not None else Vector(a),r)
def camera(S):
    c=bpy.data.cameras.new("c");o=link(bpy.data.objects.new("c",c));S.camera=o;c.clip_start=.01;c.clip_end=4000;c.dof.aperture_blades=8;return o
class Scatto:
    """base comune: chi eredita definisce muovi(t)->oggetti mossi, luci(t)"""
    svil={}
    def scatta(s,t,out,fps=30,**k):
        S=s.S
        if S.render.use_motion_blur:
            for f in(0,1,2):
                for o in s.muovi(t+(f-1)/fps): o.keyframe_insert("location",frame=f);o.keyframe_insert("rotation_quaternion" if o.rotation_mode=="QUATERNION" else "rotation_euler",frame=f);o.keyframe_insert("scale",frame=f)
            S.frame_set(1);S.render.motion_blur_position="CENTER"
        s.muovi(t);s.luci(t);kk=dict(seme=int(t*1000),esp=.15,bloom=.11);kk.update(s.svil);kk.update(k);return fotogramma(S,out,**kk)
    def togli_chiavi(s):
        for o in bpy.data.objects: o.animation_data_clear()
__all__=[n for n in dict(globals()) if not n.startswith("__")]
