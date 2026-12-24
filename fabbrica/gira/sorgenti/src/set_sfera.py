"""set_sfera.py · LA SFERA DI JARVIS dentro Blender (Cycles), senza rumore anche con 4-6 campioni.
    from set_sfera import *
    s.sf=Sfera(.095,(X+.06,.02,Z+.71))                 # raggio in metri, centro nel mondo. Facoltativi: nome, luce=1 (quanta luce getta), particelle=1500
    in muovi(t):  s.sf.stato(t,forma,voce,colore); return [s.cam]+s.sf.mossi
        forma  0..1   0 = non c'e' ancora (invisibile), 0->1 si forma da particelle e onde di luce, 1 = sfera intera
        voce   0..1   livello della voce: l'energia si accende, pulsa, onde concentriche, piu' luce attorno
        colore 0 blu Jarvis .. 1 verde conferma; oppure un nome "blu" "verde" "ghiaccio"; oppure ("blu","ghiaccio",.4)
    s.sf.P  = vuoto padre: si puo' spostare (location) e scalare (scale) come si vuole, l'immagine si rifa' da sola a ogni fotogramma dalla telecamera della scena
    s.sf.luce_k = moltiplicatore della luce gettata (anche a fotogramma) · s.sf.forza_k = luminosita' della sfera stessa · s.sf.nascondi(True)
Il fluido e' calcolato in C (sfera_nucleo.c) subito prima di ogni resa e steso sulla palla vera: riflessi della scena, sfocato e scia di movimento restano quelli di Cycles."""
import os,sys;_Q=os.path.dirname(os.path.abspath(__file__));sys.path[:0]=[] if _Q in sys.path else [_Q]
from comune_v1 import *
import sfera_nucleo as SN
_VIVE=[]
def _nodo(t,tipo,op=None,**ing):
    n=t.nodes.new(tipo)
    if op: n.operation=op
    for k,v in ing.items():
        k=int(k[1:]) if k[0]=="i" and k[1:].isdigit() else k
        if hasattr(v,"links") or isinstance(v,bpy.types.NodeSocket): t.links.new(v,n.inputs[k])
        else: n.inputs[k].default_value=v
    return n
class Sfera:
    def __init__(s,raggio=.095,pos=(0,0,0),nome="sfera",luce=1.,particelle=1500,seme=5):
        s.r,s.nome,s.luce_k,s.forza_k,s.rifl_k,s.n,s.quale=raggio,nome,luce,1.,.85,particelle,0;s.t,s.forma,s.voce,s.colore=0,1,0,0;s._h={};s.nas=False
        P=s.P=vuoto(nome,pos);s.corpo=figlio(sfera(nome+"_corpo",(0,0,0),raggio,s._materia(),192),P);s.corpo.visible_shadow=False;s.corpo.visible_diffuse=False
        s.lampada=figlio(s._lampada(),P)
        # onde di luce: anelli sottili che si stringono attorno mentre nasce
        s.mo=emis(nome+"_onda",(.10,.42,1.),0);s.mo.cycles.emission_sampling="NONE";s.anelli=[]
        for i in range(3):
            v=[];f=[];n=160
            for k in range(n):
                a=2*math.pi*k/n;w=.0052*max(.02,(k/n))**1.6*(1-max(0,(k/n-.985)/.015));v+=[(math.cos(a)*(1+w*math.cos(b)),math.sin(a)*(1+w*math.cos(b)),w*math.sin(b)) for b in(0,2.0944,4.1888)];q=(k+1)%n;f+=[(k*3+j,q*3+j,q*3+(j+1)%3,k*3+(j+1)%3) for j in range(3)]
            o=figlio(mesh("gr",v,f,s.mo,liscio=True),P);o.rotation_euler=((.5,1.1,0),(-.7,.5,1.),(1.35,-.3,2.))[i];o.visible_shadow=o.visible_diffuse=False;s.anelli.append(o)
        s._alone();s.onde_k=.45;s.alone_k=1.
        s._semina(seme);s.mossi=[P]+s.anelli;s._k=0;_VIVE.append(s)
        if _prima not in bpy.app.handlers.render_pre: bpy.app.handlers.render_pre.append(_prima)
        s.stato(0)
    # ---- materia
    def _materia(s):
        m=bpy.data.materials.new(s.nome+"_vetro");m.use_nodes=True;t=m.node_tree;t.nodes.clear();N=lambda tipo,op=None,**k:_nodo(t,tipo,op,**k);VM,MA="ShaderNodeVectorMath","ShaderNodeMath"
        g=N("ShaderNodeNewGeometry");s.nC,s.nR,s.nU,s.nA=[N("ShaderNodeCombineXYZ") for _ in range(4)]
        d=N(VM,"SUBTRACT",i0=g.outputs["Position"],i1=s.nC.outputs[0]);a=N(VM,"DOT_PRODUCT",i0=d.outputs[0],i1=s.nA.outputs[0]);uv=[]
        for q in(s.nR,s.nU): x=N(VM,"DOT_PRODUCT",i0=d.outputs[0],i1=q.outputs[0]);x=N(MA,"DIVIDE",i0=x.outputs["Value"],i1=a.outputs["Value"]);uv.append(N(MA,"MULTIPLY_ADD",i0=x.outputs[0],i1=.5,i2=.5).outputs[0])
        c=N("ShaderNodeCombineXYZ",i0=uv[0],i1=uv[1]);s.im=N("ShaderNodeTexImage",Vector=c.outputs[0]);s.im.interpolation="Cubic";s.im.extension="EXTEND"
        s.em=N("ShaderNodeEmission",Color=s.im.outputs[0]);lp=N("ShaderNodeLightPath");fr=N("ShaderNodeFresnel",IOR=1.5);s.kr=N(MA,"MULTIPLY",i0=fr.outputs[0],i1=.85);k=N(MA,"MULTIPLY",i0=s.kr.outputs[0],i1=lp.outputs["Is Camera Ray"])
        gl=N("ShaderNodeBsdfGlossy",Roughness=0.);t.links.new(k.outputs[0],gl.inputs["Color"]);ad=N("ShaderNodeAddShader",i0=s.em.outputs[0],i1=gl.outputs[0]);tr=N("ShaderNodeBsdfTransparent");s.mx=N("ShaderNodeMixShader",i0=s.im.outputs[1],i1=tr.outputs[0],i2=ad.outputs[0])
        o=N("ShaderNodeOutputMaterial");t.links.new(s.mx.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE";return m
    def _lampada(s):
        """luce dell'energia: veli chiari e scuri che scorrono sul legno come le caustiche del vetro"""
        o=luce(s.nome+"_luce","POINT",(0,0,0),1,(1,1,1),s.r*.5);o.visible_camera=o.visible_glossy=o.visible_transmission=False;l=o.data;l.use_nodes=True;t=l.node_tree;t.nodes.clear();N=lambda tipo,op=None,**k:_nodo(t,tipo,op,**k);VM,MA="ShaderNodeVectorMath","ShaderNodeMath"
        g=N("ShaderNodeNewGeometry");s.l1,s.l2=N("ShaderNodeCombineXYZ"),N("ShaderNodeCombineXYZ");v=N(VM,"MULTIPLY_ADD",i0=g.outputs["Incoming"],i1=(1.7,)*3,i2=s.l1.outputs[0]);w=N("ShaderNodeTexNoise",Vector=v.outputs[0],Scale=1.,Detail=0.)
        q=N(VM,"MULTIPLY_ADD",i0=w.outputs[1],i1=(1.5,)*3,i2=v.outputs[0]);q=N(VM,"ADD",i0=q.outputs[0],i1=s.l2.outputs[0]);n=N("ShaderNodeTexNoise",Vector=q.outputs[0],Scale=1.55,Detail=0.)
        x=N(MA,"SUBTRACT",i0=n.outputs[0],i1=.5);x=N(MA,"MULTIPLY",i0=x.outputs[0],i1=14.);x=N(MA,"MULTIPLY_ADD",i0=x.outputs[0],i1=x.outputs[0],i2=1.);x=N(MA,"DIVIDE",i0=1.15,i1=x.outputs[0]);s.lk=N(MA,"ADD",i0=x.outputs[0],i1=.52)
        s.lr=N("ShaderNodeMix");s.lr.data_type="RGBA";t.links.new(N("ShaderNodeMapRange",Value=w.outputs[0],i1=.40,i2=.62).outputs[0],s.lr.inputs[0]);s.le=N("ShaderNodeEmission",Color=s.lr.outputs[2],Strength=s.lk.outputs[0]);u=N("ShaderNodeOutputLight");t.links.new(s.le.outputs[0],u.inputs[0]);return o
    def _alone(s):
        """alone dell'aria attorno e onde della voce: cerchi sottili che si allargano e svaniscono (disco sempre girato verso la telecamera)"""
        m=bpy.data.materials.new(s.nome+"_alone");m.use_nodes=True;t=m.node_tree;t.nodes.clear();N=lambda tipo,op=None,**k:_nodo(t,tipo,op,**k);MA="ShaderNodeMath";tc=N("ShaderNodeTexCoord");l=N("ShaderNodeVectorMath","LENGTH",i0=tc.outputs["Object"]).outputs["Value"]
        r1=N(MA,"SUBTRACT",i0=l,i1=1.).outputs[0];g=N(MA,"MULTIPLY",i0=r1,i1=-2.6);g=N(MA,"EXPONENT",i0=g.outputs[0]);s.a0=N(MA,"MULTIPLY",i0=g.outputs[0],i1=.05);somma=s.a0.outputs[0];s.ar=[]
        for j in range(4):
            d=N(MA,"SUBTRACT",i0=l,i1=1.5);q=N(MA,"MULTIPLY",i0=d.outputs[0],i1=60.);q=N(MA,"MULTIPLY",i0=q.outputs[0],i1=q.outputs[0]);q=N(MA,"MULTIPLY",i0=q.outputs[0],i1=-1.);q=N(MA,"EXPONENT",i0=q.outputs[0]);f=N(MA,"MULTIPLY",i0=q.outputs[0],i1=0.);somma=N(MA,"ADD",i0=somma,i1=f.outputs[0]).outputs[0];s.ar.append((d.inputs[1],f.inputs[1]))
        bo=N("ShaderNodeMapRange",Value=l,i1=3.0,i2=3.55,i3=1.,i4=0.);k=N(MA,"MULTIPLY",i0=somma,i1=bo.outputs[0]);s.ac=N("ShaderNodeMix");s.ac.data_type="RGBA";t.links.new(N("ShaderNodeMapRange",Value=l,i1=1.,i2=2.8).outputs[0],s.ac.inputs[0]);e=N("ShaderNodeEmission",Color=s.ac.outputs[2],Strength=k.outputs[0]);tr=N("ShaderNodeBsdfTransparent");a=N("ShaderNodeAddShader",i0=e.outputs[0],i1=tr.outputs[0]);o=N("ShaderNodeOutputMaterial");t.links.new(a.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE"
        n=64;s.al=figlio(mesh("gr",[(3.6*math.cos(2*math.pi*i/n),3.6*math.sin(2*math.pi*i/n),0) for i in range(n)],[tuple(range(n))],m),s.P);s.al.scale=(s.r,)*3;s.al.rotation_mode="QUATERNION";s.al.visible_shadow=s.al.visible_diffuse=s.al.visible_glossy=False
    def _semina(s,seme):
        R=np.random.default_rng(seme);n=s.n;d=R.normal(size=(n,3));d/=np.linalg.norm(d,axis=1)[:,None];s.d=d;s.rit=R.uniform(0,.42,n)**1.15;s.lon=R.uniform(2.2,7.5,n);s.gir=R.uniform(1.2,3.6,n)*np.where(R.random(n)<.88,1,-1);s.fin=R.uniform(.80,1.02,n);s.gro=R.uniform(.45,1.35,n)**2;s.fas=R.uniform(0,6.28,n);s.alz=R.uniform(-.8,.8,n)
        m=s.mp=[emis(f"{s.nome}_part{i}",c,0) for i,c in enumerate(((.10,.38,1.),(.55,.80,1.),(.36,.16,1.)))]
        for q in m: q.cycles.emission_sampling="NONE"
        F=np.arange(n)[:,None,None]*5+np.array([[0,1,2],[0,2,3],[0,3,1],[4,2,1],[4,3,2],[4,1,3]])[None];me=bpy.data.meshes.new(s.nome+"_part");me.from_pydata(np.zeros((n*5,3)).tolist(),[],F.reshape(-1,3).tolist());[me.materials.append(q) for q in m];me.polygons.foreach_set("material_index",np.repeat(R.choice(3,n,p=(.55,.30,.15)),6).astype(np.int32));me.update()
        s.part=figlio(link(bpy.data.objects.new("gr",me)),s.P);s.part.visible_shadow=s.part.visible_diffuse=False
    def _punti(s,f,t):
        k=np.clip((f*1.02-s.rit)/.58,0,1);u=k*k*(3-2*k);u=u*.55+.45*(1-(1-k)**3);R=s.r*(s.fin+(s.lon-s.fin)*(1-u)**1.7);a=s.gir*(1-u)**1.4+t*.35;c,b=np.cos(a),np.sin(a);d=s.d;x=d[:,0]*c-d[:,1]*b;y=d[:,0]*b+d[:,1]*c;z=d[:,2]*(.35+.65*u)+s.alz*(1-u)*.45;return np.stack([x,y,z],1)*R[:,None],k
    # ---- comandi
    def stato(s,t,forma=1,voce=0,colore=0):
        """leggero: si puo' chiamare a ogni istante; il conto pesante si fa solo un attimo prima della resa"""
        s.t,s.forma,s.voce,s.colore=float(t),max(0.,min(1.,forma)),max(0.,min(1.5,voce)),colore;s._h[round(s.t,4)]=s.forma
        if len(s._h)>12: s._h.pop(next(iter(s._h)))
        for i,o in enumerate(s.anelli):
            q=max(0,min(1,(s.forma-.10*i)/.72));R=s.r*(1.0+(5.2-i*.9)*(1-q)**1.8);o.scale=(R,R,R);o.rotation_euler.z=t*(.9-.7*i)+i
        return s.mossi
    def nascondi(s,si=True): s.nas=si
    def _prepara(s,S):
        t,f,v=s.t,s.forma,s.voce;via=s.nas or f<=.002;cam=S.camera
        if via:
            for o in(s.corpo,s.part,s.lampada,s.al,*s.anelli): o.hide_render=True
            return
        bpy.context.view_layer.update();M=s.corpo.matrix_world;C=M.translation;r=s.r*max(M.to_scale());K=cam.matrix_world.translation;D=max((C-K).length,r*1.03);tan=18/cam.data.lens;pxs=S.render.resolution_y*S.render.resolution_percentage/100*(r/D)/tan
        N=int(max(128,min(1100,pxs*1.12))//16*16);vel=max(0,min(1,(f-.42)/.5));vel=vel*vel*(3-2*vel);T=SN.tinta(s.colore);ph=2*math.pi*t/SN.PERIODO
        a,B,DD=SN.rendi(N,tuple(K),r,tuple(C),tinte=T,phi=ph,voce=v,onda=t*2.6,rifl=.55,guad=SN.BASE["guad"]*(1+2.2*(1-vel)),forma=f)
        a=_vera(a,N,t,v)
        if vel<1: # la pelle di vetro si chiude a macchie, con l'orlo acceso
            y,x=np.mgrid[1:-1:N*1j,-1:1:N*1j];q=.5+.25*np.sin(x*5.1+y*3.2+1)+.25*np.sin(x*2.7-y*6.3+t*2)+.18*np.sin(x*11+y*9);h=vel*1.35-.12-q*.95;al=np.clip(h/.16+.5,0,1)*np.clip(vel*4,0,1);or_=np.exp(-(h/.055)**2)*(1-vel)**.6*min(1,vel*5);a[...,:3]=a[...,:3]*(al[...,None]**.5)+or_[...,None]*T[4]*1.1;a[...,3]=np.maximum(al,or_*.6)
        s._k+=1;im=bpy.data.images.new(f"{s.nome}_i{s._k}",N,N,alpha=True,float_buffer=True);im.colorspace_settings.name="Non-Color";im.alpha_mode="CHANNEL_PACKED";im.pixels.foreach_set(np.ascontiguousarray(a[::-1]).ravel());im.update();vec=s.im.image;s.im.image=im
        if vec: bpy.data.images.remove(vec)
        k=1/math.sqrt(max(DD*DD-1,1e-4))
        for n,x in((s.nC,K),(s.nR,B[0]/k),(s.nU,B[1]/k),(s.nA,B[2])):
            for i in range(3): n.inputs[i].default_value=float(x[i])
        s.em.inputs[1].default_value=s.forza_k*(1+.25*v);s.kr.inputs[1].default_value=s.rifl_k;s.corpo.hide_render=vel<=0
        # alone e onde della voce
        s.al.hide_render=False;s.al.rotation_quaternion=s.P.matrix_world.to_quaternion().inverted()@(K-C).to_track_quat("Z","Y");s.a0.inputs[1].default_value=s.alone_k*(.045+.06*v)*f;s.ac.inputs[6].default_value=(*[float(x)/float(max(T[2])) for x in T[2]*(1,1.3,1)],1);s.ac.inputs[7].default_value=(*[float(x)/float(max(T[3])) for x in T[3]],1)
        for j,(ra,fo_) in enumerate(s.ar): u=(t*.80+j/4)%1.;ra.default_value=1.02+1.9*u**.85;fo_.default_value=s.onde_k*1.5*min(1.,v)**1.2*(1-u)**2.2*min(1,u*7)*f
        # luce gettata attorno
        pul=1+.05*math.sin(t*2.3)+1.15*v;e=s.luce_k*560*s.r*s.r*(max(M.to_scale())**2)*pul*(.15+.85*f)*(1+1.4*math.exp(-((f-.8)/.12)**2)*(f<1));s.lampada.data.energy=e;s.lampada.hide_render=e<=0
        c=2*math.pi*t/SN.PERIODO;s.l1.inputs[0].default_value,s.l1.inputs[1].default_value,s.l1.inputs[2].default_value=.7*math.cos(c),.7*math.sin(c),.4*math.sin(c+1);s.l2.inputs[0].default_value,s.l2.inputs[1].default_value,s.l2.inputs[2].default_value=.5*math.sin(c),.3*math.cos(c+2),.5*math.cos(c)
        nor=lambda q,m=.16:tuple(float(x)/max(q)*(1-m)+m*.8 for x in q)+(1,);s.lr.inputs[6].default_value=nor(T[2]*(.6,3.4,1));s.lr.inputs[7].default_value=nor(T[3]*(.75,7.,1))
        # onde e particelle
        for i,o in enumerate(s.anelli): o.hide_render=not(.02<f<.985)
        forza(s.mo,26*math.sin(math.pi*min(1,f*1.02))**.7);s.part.hide_render=f>=.999;am=min(1,f*7)*(1-max(0,(f-.80)/.2)**2)
        if f<.999:
            ts=[(b,g) for b,g in s._h.items() if abs(b-t)<.05];dt=.55/30/2;prima=[g for b,g in ts if b<t-1e-4];dopo=[g for b,g in ts if b>t+1e-4];df=((dopo[-1]-f) if dopo else (f-prima[-1]) if prima else .02)*(dt*30)
            A,k0=s._punti(f-df,t-dt);Bp,k1=s._punti(f+df,t+dt);d=Bp-A;l=np.linalg.norm(d,axis=1);u=d/np.maximum(l,1e-6)[:,None];g=s.r*.0105*s.gro*(.35+.65*np.minimum(1,(1-k1)*5+.12))*np.minimum(1,(k1+f*.6)*9);l2=np.maximum(l/2,g*1.2);c0=(A+Bp)/2;e1=np.cross(u,np.where(np.abs(u[:,2:3])<.9,[[0,0,1.]],[[1.,0,0]]));e1/=np.linalg.norm(e1,axis=1)[:,None]+1e-9;e2=np.cross(u,e1)
            V=np.stack([c0-u*l2[:,None]]+[c0+(e1*math.cos(b)+e2*math.sin(b))*g[:,None] for b in(0,2.0944,4.1888)]+[c0+u*l2[:,None]],1).astype(np.float32);s.part.data.vertices.foreach_set("co",V.ravel());s.part.data.update()
            for q,w in zip(s.mp,(9,16,11)): forza(q,w*am*(1+v))
            tq=[(T[2]*(.4,1,1)),T[4],T[3]]
            for q,w in zip(s.mp,tq): q.node_tree.nodes["Emission"].inputs[0].default_value=(*[float(x)/max(w) for x in w],1)
        s.lampada.hide_render=False
_VC={}
def _vera(a,N,t,v):
    """la sfera nera del gestionale vero (sfera_vera/NNN.png: fotogrammi del suo stesso disegno) al posto della pelle azzurra; luce lineare"""
    from PIL import Image
    x=(t*30)%152;i=int(x);u=x-i
    def q(i):
        i%=152
        if i not in _VC:
            if len(_VC)>6: _VC.pop(next(iter(_VC)))
            _VC[i]=Image.open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"sfera_vera",f"{i:03d}.png")).convert("RGBa").crop((30,30,610,610))
        return np.asarray(_VC[i].resize((N,N),Image.LANCZOS),np.float32)/255
    p=q(i)*(1-u)+q(i+1)*u;c=np.clip(p[...,:3]/np.maximum(p[...,3:],1e-3),0,1);lin=np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)
    y,x=np.mgrid[1:-1:N*1j,-1:1:N*1j];ro=np.sqrt(x*x+y*y);orlo=np.exp(-((ro-.93)/.055)**2)*(.5+.5*np.clip(y*.8-x*.5+.2,0,1))
    o=a.copy();o[...,:3]=(lin**1.12*(.42+.40*v)+orlo[...,None]*np.array((.10,.26,.75),np.float32)*(.10+.16*v))*p[...,3:];o[...,3]=p[...,3];return o.astype(np.float32)
def _prima(S,*a):
    if S.name=="prof" or S.view_layers[0].material_override: return
    for s in list(_VIVE):
        try: s._prepara(S)
        except ReferenceError: _VIVE.remove(s)
