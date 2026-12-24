"""lastre.py · lastre di vetro sottili col gestionale dentro (agente SFERA). Tutto senza rumore: riflessi letti dalla mappa del salone, bordo illuminato di taglio che si disegna da solo.
  L=Lastra("v1",.204,.272)  ->  L.P padre · L.sch piano dello schermo (va in F.schermi) · L.metti(dict di volo3.lastre) · L.accendi(luce,bordo,t)
  vela(lastre): da chiamare in luci(t), rida' allo schermo la sua leggera trasparenza dopo che gira_bl l'ha bucato
  Filo(nome,punti,raggio): filo di luce che cresce dalla sfera (k 0..1) con un impulso che corre."""
from comune_v1 import *
import sfera_nucleo as SN
T_=.006
def _n(t,tipo,op=None,**k):
    n=t.nodes.new(tipo)
    if op: n.operation=op
    for a,v in k.items():
        a=int(a[1:]) if a[0]=="i" and a[1:].isdigit() else a
        if isinstance(v,bpy.types.NodeSocket): t.links.new(v,n.inputs[a])
        else: n.inputs[a].default_value=v
    return n
_im=None
def mappa():
    """la stanza vista dal centro della scena, come immagine per i riflessi del vetro"""
    global _im
    try: _im.name;return _im
    except Exception: pass
    a=SN.ambiente();h,w=a.shape[:2];_im=bpy.data.images.new("stanza",w,h,alpha=False,float_buffer=True);_im.colorspace_settings.name="Non-Color";q=np.ones((h,w,4),np.float32);q[...,:3]=np.minimum(a[::-1],14);_im.pixels.foreach_set(q.ravel());_im.update();return _im
def _contorno(w,h,r,seg=9):
    """giro del rettangolo tondo dal centro in alto, in senso orario visto da +X; torna punti e ascissa 0..1 (0 in alto al centro, 1 in basso al centro, uguale dai due lati)"""
    P=[(0.,h/2)]
    for cx,cy,a0 in((w/2-r,h/2-r,90),(w/2-r,-h/2+r,0),(-w/2+r,-h/2+r,-90),(-w/2+r,h/2-r,180)):
        for i in range(seg+1): a=math.radians(a0-90*i/seg);P.append((cx+r*math.cos(a),cy+r*math.sin(a)))
        if a0==0: P.append((0.,-h/2))
    P=np.array(P);d=np.linalg.norm(np.diff(np.vstack([P,P[:1]]),axis=0),axis=1);s=np.concatenate([[0],np.cumsum(d)[:-1]])/d.sum()*2;return P,np.where(s>1,2-s,s)
def mat_vetro():
    m=bpy.data.materials.new("lastra_vetro");m.use_nodes=True;t=m.node_tree;t.nodes.clear();N=lambda a,op=None,**k:_n(t,a,op,**k);MA,VM="ShaderNodeMath","ShaderNodeVectorMath"
    tc=N("ShaderNodeTexCoord");v=N(VM,"MULTIPLY",i0=tc.outputs["Reflection"],i1=(-1,-1,1));e=N("ShaderNodeTexEnvironment",Vector=v.outputs[0]);e.image=mappa();fr=N("ShaderNodeFresnel",IOR=1.5);k=N(MA,"MULTIPLY",i0=fr.outputs[0],i1=1.15)
    uv=N("ShaderNodeSeparateXYZ",i0=tc.outputs["UV"]);g=N(MA,"MULTIPLY",i0=uv.outputs[1],i1=-5.5);g=N(MA,"EXPONENT",i0=g.outputs[0]);oi=N("ShaderNodeObjectInfo");g=N(MA,"MULTIPLY",i0=g.outputs[0],i1=oi.outputs["Alpha"]);g=N(MA,"MULTIPLY",i0=g.outputs[0],i1=.16)
    e1=N("ShaderNodeEmission",Color=e.outputs[0],Strength=k.outputs[0]);e2=N("ShaderNodeEmission",Color=(.10,.36,1,1),Strength=g.outputs[0]);tr=N("ShaderNodeBsdfTransparent",Color=(.86,.92,.985,1));a=N("ShaderNodeAddShader",i0=e1.outputs[0],i1=e2.outputs[0]);a=N("ShaderNodeAddShader",i0=a.outputs[0],i1=tr.outputs[0])
    o=N("ShaderNodeOutputMaterial");t.links.new(a.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE";return m
def mat_filo():
    """bordo lucidato: la luce del LED esce solo di taglio. Colore oggetto: (testa 0..1, forza finale, testa forte)"""
    m=bpy.data.materials.new("lastra_filo");m.use_nodes=True;t=m.node_tree;t.nodes.clear();N=lambda a,op=None,**k:_n(t,a,op,**k);MA="ShaderNodeMath"
    tc=N("ShaderNodeTexCoord");u=N("ShaderNodeSeparateXYZ",i0=tc.outputs["UV"]).outputs[0];oi=N("ShaderNodeObjectInfo");c=N("ShaderNodeSeparateColor",i0=oi.outputs["Color"]);k=c.outputs[0]
    d=N(MA,"SUBTRACT",i0=k,i1=u);on=N(MA,"MULTIPLY",i0=d.outputs[0],i1=60.);on.use_clamp=True;h=N(MA,"MULTIPLY",i0=d.outputs[0],i1=-16.);h=N(MA,"EXPONENT",i0=h.outputs[0]);h=N(MA,"MINIMUM",i0=h.outputs[0],i1=1.);h=N(MA,"MULTIPLY",i0=h.outputs[0],i1=c.outputs[2]);h=N(MA,"MULTIPLY_ADD",i0=h.outputs[0],i1=9.,i2=c.outputs[1]);s=N(MA,"MULTIPLY",i0=h.outputs[0],i1=on.outputs[0])
    r=rampa(t,u,[(0,(.42,.72,1.)),(.45,(.10,.36,1.)),(1,(.34,.18,1.))]);e=N("ShaderNodeEmission",Color=r.outputs[0],Strength=s.outputs[0]);tr=N("ShaderNodeBsdfTransparent",Color=(.7,.75,.8,1));a=N("ShaderNodeAddShader",i0=e.outputs[0],i1=tr.outputs[0]);o=N("ShaderNodeOutputMaterial");t.links.new(a.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE";return m
def mat_velo(q=.90):
    """schermo: buco quasi pieno, lascia intravedere un'ombra di cio' che sta dietro"""
    m=bpy.data.materials.new("lastra_velo");m.use_nodes=True;t=m.node_tree;t.nodes.clear();a=_n(t,"ShaderNodeBsdfTransparent");b=_n(t,"ShaderNodeHoldout");x=_n(t,"ShaderNodeMixShader",i0=q,i1=a.outputs[0],i2=b.outputs[0]);o=_n(t,"ShaderNodeOutputMaterial");t.links.new(x.outputs[0],o.inputs[0]);return m
_M={}
def _m(k,f):
    try: _M[k].name
    except Exception: _M[k]=f()
    return _M[k]
class Lastra:
    def __init__(s,nome,w,h,bv=.013,r=.021):
        s.nome=nome;P=s.P=vuoto("L_"+nome);P.rotation_mode="XYZ";W,H=w+2*bv,h+2*bv;C,u=_contorno(W,H,r);n=len(C);f=.0013
        def anello(a,b,xa,xb,va,vb,m,nm):
            A,_=_contorno(W-2*a,H-2*a,max(r-a,.002));B,_=_contorno(W-2*b,H-2*b,max(r-b,.002));vs=[(xa,*p) for p in A]+[(xb,*p) for p in B];fs=[];uv=[]
            for i in range(n):
                j=(i+1)%n;fs.append((i,n+i,n+j,j));uv+=[(u[i],va),(u[i],vb),(u[j],vb),(u[j],va)]
            o=figlio(mesh(nm,vs,fs,m,uv=uv),P);o.visible_shadow=o.visible_diffuse=False;return o
        ve,fi=_m("vetro",mat_vetro),_m("filo",mat_filo);g=bv+.003
        s.fili=[anello(0,f,T_/2-f,T_/2,0,0,fi,"lsmusso_"+nome),anello(0,0,-T_/2,T_/2-f,0,0,fi,"lorlo_"+nome)]
        s.vetri=[anello(f,g,T_/2,T_/2,0,1,ve,"lvetro_"+nome),anello(0,g,-T_/2,-T_/2,0,1,ve,"lretro_"+nome)]
        s.sch=figlio(piano("schermo_"+nome,w,h,mat("nero_"+nome,(0,0,0),.2),.0105),P);s.sch.location.x=.0036;s.sch.visible_shadow=s.sch.visible_diffuse=False;s.tutti=s.fili+s.vetri+[s.sch]
    def metti(s,d):
        s.P.location=Vector(d["c"]);s.P.rotation_euler=d["r"];k=d["scala"];s.P.scale=(k,k,k)
        for o in s.tutti: o.hide_render=not d["visibile"]
        return s.P
    def accendi(s,d,forza_=1.,eco=0.):
        """d da volo3.lastre: bordo 0..1 (giro del disegno), luce 0..1; eco = colpo di luce"""
        b=d["bordo"];te=max(0,min(1,(1-b)*6)) if b<1 else 0
        for o in s.fili: o.color=(b*1.06,(.35+.75*d["luce"]+3*eco)*forza_,te,1)
        for o in s.vetri: o.color=(1,1,1,(.25*b+.75*d["luce"]+1.5*eco)*forza_)
def vela(L,q=.975):
    m=_m(f"velo{q}",lambda:mat_velo(q))
    for l in L:
        if l.sch.data.materials[0] is not m: l.sch.data.materials[0]=m
class Filo:
    """filo di luce sottile: cresce lungo il suo giro (k) e porta un impulso (q 0..1) verso la fine"""
    def __init__(s,nome,pts,r=.0011,n=70,seg=6):
        P=np.array(pts,float);s.n,s.seg,s.r=n,seg,r;m=bpy.data.materials.new("filo_"+nome);m.use_nodes=True;t=m.node_tree;t.nodes.clear();N=lambda a,op=None,**k:_n(t,a,op,**k);MA="ShaderNodeMath"
        u=N("ShaderNodeSeparateXYZ",i0=N("ShaderNodeTexCoord").outputs["UV"]).outputs[0];oi=N("ShaderNodeObjectInfo");c=N("ShaderNodeSeparateColor",i0=oi.outputs["Color"]);d=N(MA,"SUBTRACT",i0=c.outputs[0],i1=u);on=N(MA,"MULTIPLY",i0=d.outputs[0],i1=40.);on.use_clamp=True;h=N(MA,"MULTIPLY",i0=d.outputs[0],i1=-14.);h=N(MA,"EXPONENT",i0=h.outputs[0]);h=N(MA,"MINIMUM",i0=h.outputs[0],i1=1.);h=N(MA,"MULTIPLY",i0=h.outputs[0],i1=16.)
        q=N(MA,"SUBTRACT",i0=u,i1=c.outputs[1]);q=N(MA,"MULTIPLY",i0=q.outputs[0],i1=13.);q=N(MA,"MULTIPLY",i0=q.outputs[0],i1=q.outputs[0]);q=N(MA,"MULTIPLY",i0=q.outputs[0],i1=-1.);q=N(MA,"EXPONENT",i0=q.outputs[0]);q=N(MA,"MULTIPLY_ADD",i0=q.outputs[0],i1=20.,i2=1.6);z=N(MA,"ADD",i0=q.outputs[0],i1=h.outputs[0]);z=N(MA,"MULTIPLY",i0=z.outputs[0],i1=on.outputs[0]);z=N(MA,"MULTIPLY",i0=z.outputs[0],i1=c.outputs[2])
        r_=rampa(t,u,[(0,(.36,.68,1.)),(.6,(.08,.32,1.)),(1,(.30,.20,1.))]);e=N("ShaderNodeEmission",Color=r_.outputs[0],Strength=z.outputs[0]);tr=N("ShaderNodeBsdfTransparent");a=N("ShaderNodeAddShader",i0=e.outputs[0],i1=tr.outputs[0]);o=N("ShaderNodeOutputMaterial");t.links.new(a.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE"
        fs=[];uv=[]
        for i in range(n-1):
            for j in range(seg): k=(j+1)%seg;fs.append((i*seg+j,i*seg+k,(i+1)*seg+k,(i+1)*seg+j));uv+=[(i/(n-1),0),(i/(n-1),0),((i+1)/(n-1),0),((i+1)/(n-1),0)]
        s.o=mesh("gr",[(0,0,0)]*(n*seg),fs,m,uv=uv);s.o.visible_shadow=s.o.visible_diffuse=False;s.stendi(P)
    def stendi(s,P):
        """rifa' il giro da 4 punti (curva di Bezier): si puo' chiamare a ogni fotogramma"""
        P=np.asarray(P,float);u=np.linspace(0,1,s.n)[:,None];C=(1-u)**3*P[0]+3*(1-u)**2*u*P[1]+3*(1-u)*u*u*P[2]+u**3*P[3];T=np.gradient(C,axis=0);T/=np.linalg.norm(T,axis=1)[:,None]+1e-9;a=np.cross(T,[0,.2,1.]);a/=np.linalg.norm(a,axis=1)[:,None]+1e-9;b=np.cross(T,a);g=np.arange(s.seg)*2*np.pi/s.seg;V=C[:,None]+s.r*(a[:,None]*np.cos(g)[None,:,None]+b[:,None]*np.sin(g)[None,:,None]);s.o.data.vertices.foreach_set("co",V.astype(np.float32).ravel());s.o.data.update()
    def accendi(s,k,impulso=-1.,forza_=1.): s.o.color=(k*1.05,impulso,forza_,1);s.o.hide_render=k<=0 or forza_<=0
