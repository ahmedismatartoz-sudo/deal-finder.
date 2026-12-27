"""el_base.py · pezzi comuni di elettricisti e antennisti (esposizione automatica, tubi a due colori, scala, corrugati)"""
from inf_base import *
def leggi(f):
    im=bpy.data.images.load(f);im.colorspace_settings.name="Non-Color";w,h=im.size;a=np.empty(w*h*4,np.float32);im.pixels.foreach_get(a);bpy.data.images.remove(im);return a.reshape(h,w,4)[::-1,:,:3]
class Auto(Scena):
    """come Scena, ma l'esposizione si regola da sola: s.tg = tono medio (media geometrica) voluto"""
    tg=.18
    def rendi(s,w,h,k=1.,tieni=None):
        S=s.S;S.cycles.time_limit=130 if s.det else 195;S.render.resolution_x=int(w*k);S.render.resolution_y=int(h*k);f=f"/dev/shm/el_{os.getpid()}.exr";S.render.filepath=f;t=time.time();bpy.ops.render.render(write_still=True);a=leggi(f);g=np.exp(np.log(np.clip(a@np.array([.2126,.7152,.0722],np.float32),2e-3,20)).mean());e=float(np.log2(s.tg/g));im=sviluppa(f,**dict(s.svil,esp=e));(__import__("shutil").move(f,tieni) if tieni else os.remove(f));print(f"RESA {S.render.resolution_x}x{S.render.resolution_y} {time.time()-t:.0f}s esp {e:+.2f}",flush=True);return im
def tubi(n,L,r,mats,seg=10,settori=None):
    """tanti tubi in una mesh sola: L=[(punti,indice materiale o (a,b) per i due colori)]"""
    V=[];F=[];M=[];b=0
    for P,mi in L:
        P=np.array(P,float);T=np.gradient(P,axis=0);T/=np.linalg.norm(T,axis=1)[:,None]+1e-9;u=np.cross(T[0],[.3,.5,.81]);u/=np.linalg.norm(u);N=len(P);a=np.arange(seg)*2*PI/seg
        for i in range(N):
            u=u-T[i]*np.dot(u,T[i]);u/=np.linalg.norm(u)+1e-9;w=np.cross(T[i],u);V.append(P[i]+r*(np.cos(a)[:,None]*u+np.sin(a)[:,None]*w))
        i,j=np.meshgrid(np.arange(N-1),np.arange(seg),indexing="ij");i,j=i.ravel(),j.ravel();k=(j+1)%seg;F.append(b+np.stack([i*seg+j,i*seg+k,(i+1)*seg+k,(i+1)*seg+j],1));M.append(np.where((j%5)<2,mi[1],mi[0]) if isinstance(mi,tuple) else np.full(len(i),mi));b+=N*seg
    o=mesh_np(n,np.concatenate(V),np.concatenate(F),mats[0],liscio=True)
    for m in mats[1:]: o.data.materials.append(m)
    o.data.polygons.foreach_set("material_index",np.concatenate(M).astype(np.int32));return o
def corrug(n,P,r,m,passo=.0085,k=26,seg=10,liscia=True):
    P=np.array(cur(P,max(20,len(P)*k)) if liscia else P,float);d=np.r_[0,np.cumsum(np.linalg.norm(np.diff(P,axis=0),axis=1))];N=int(d[-1]/passo*2);s=np.linspace(0,d[-1],N);C=np.stack([np.interp(s,d,P[:,i]) for i in range(3)],1);T=np.gradient(C,axis=0);T/=np.linalg.norm(T,axis=1)[:,None]+1e-9
    U=np.cross(T,np.array([.31,.52,.79]));U/=np.linalg.norm(U,axis=1)[:,None]+1e-9;W=np.cross(T,U);R=r*(1-.16*(np.arange(N)%2));an=np.arange(seg)*2*PI/seg;V=(C[:,None]+R[:,None,None]*(U[:,None]*np.cos(an)[None,:,None]+W[:,None]*np.sin(an)[None,:,None])).reshape(-1,3);i,j=np.meshgrid(np.arange(N-1),np.arange(seg),indexing="ij");i,j=i.ravel(),j.ravel();k_=(j+1)%seg
    return mesh_np(n,V,np.stack([i*seg+j,i*seg+k_,(i+1)*seg+k_,(i+1)*seg+j],1),m,liscio=True)
def matassa(n,c,R,r,giri,m,vera=True,seme=0):
    """rotolo di tubo o cavo a terra"""
    g=random.Random(seme);P=[];N=giri*30
    for i in range(N+1): u=i/30;a=u*2*PI;k=int(u);f=u-k;q=lambda j:(R+(j%2)*r*1.9+g.uniform(-.003,.003),r+(j//2)*r*1.75);x,y=q(k),q(k+1);w=ss_(f,.8,1.);P.append((c[0]+math.cos(a)*(x[0]+(y[0]-x[0])*w),c[1]+math.sin(a)*(x[0]+(y[0]-x[0])*w),c[2]+x[1]+(y[1]-x[1])*w))
    P+=[(c[0]+R*1.25,c[1]+.12,c[2]+r),(c[0]+R*1.6,c[1]+.35,c[2]+r)];return corrug(n,P,r,m,liscia=False) if vera else tubo(n,P,r,m)
def ss_(x,a,b): x=max(0,min(1,(x-a)/(b-a)));return x*x*(3-2*x)
def scala_(m,pl,loc,rz,s=1.):
    B=Costr("scala");h=1.56;y=.40;L=math.hypot(h,y-.05);a=math.atan2(y-.05,h)
    for sx in(-.215,.215):
        for sg in(-1,1): B.box((sx*(1 if sg<0 else .92),sg*(y+.05)/2,h/2),(.024,.062 if sg<0 else .04,L),m,rx=sg*a);B.box((sx*(1 if sg<0 else .92),sg*y,.018),(.034,.075,.036),pl)
        B.box((sx*.96,0,.70),(.006,.44,.018),m)
    for i in range(5): z=.27+i*.262;yy=-(y-(y-.05)*z/h);B.box((0,yy,z),(.41,.085,.022),m);[B.box((0,yy-.036+.012*k,z+.0125),(.40,.004,.003),pl) for k in range(7)]
    for z in(.35,.95): B.box((0,y-(y-.05)*z/h,z),(.38,.022,.022),m)
    B.box((0,0,h+.012),(.45,.25,.030),pl);B.tubo([(-.205,.02,h),(-.205,.03,h+.44),(.205,.03,h+.44),(.205,.02,h)],.013,m,10);o=B.fine();k=o.modifiers.new("b","BEVEL");k.width=.0035;k.segments=2;o.location=loc;o.rotation_euler.z=rz;o.scale=(s,)*3;return o
def valigia(loc,rz):
    ne=mat("val_n",(.016,.016,.017),.45);ro=mat("val",(.36,.035,.018),.42);B=Costr("valig");B.box((0,0,.085),(.46,.22,.17),ro);B.box((0,0,.178),(.47,.23,.018),ne);B.box((0,.0,.215),(.26,.028,.024),ne);[B.box((a,0,.197),(.024,.028,.04),ne) for a in(-.12,.12)];[B.box((a,-.113,.150),(.045,.012,.05),mat("fib",(.55,.55,.53),.35,.6)) for a in(-.13,.13)];q=B.fine();b=q.modifiers.new("b","BEVEL");b.width=.008;b.segments=3;q.location=loc;q.rotation_euler.z=rz;return q
def rami(n,c,h,m,ms,k=7,apre=.35,l=.050,seme=0,passo=.020):
    """rametti veri: gambo curvo e foglie d'ulivo attaccate, piegate lungo la nervatura"""
    g=np.random.default_rng(seme);V=[];F=[];b=0
    for i in range(k):
        a=i*2.4+g.uniform(-.3,.3);inc=apre*g.uniform(.35,1.);hh=h*g.uniform(.65,1.);P=np.array(cur([(0,0,-.05),(.004*math.cos(a),.004*math.sin(a),0),(inc*hh*.35*math.cos(a),inc*hh*.35*math.sin(a),hh*.45),(inc*hh*math.cos(a+.2),inc*hh*math.sin(a+.2),hh*.95)],60))+np.array(c);tubo(n+"_g",[tuple(q) for q in P],.0011,ms);d=np.r_[0,np.cumsum(np.linalg.norm(np.diff(P,axis=0),axis=1))];t=np.gradient(P,axis=0);t/=np.linalg.norm(t,axis=1)[:,None];w0=g.uniform(0,6);s_=.075
        while s_<=d[-1]:
            j=min(59,int(np.searchsorted(d,s_)));T=t[j];u=np.cross(T,[math.cos(w0),math.sin(w0),.2]);u/=np.linalg.norm(u);v=np.cross(T,u);w0+=1.45
            for sg in((-1,1) if s_<d[-1]-.012 else (0,)):
                D=u*sg*.85+T*(.62 if sg else 1.)+g.normal(0,.13,3);D/=np.linalg.norm(D);S=np.cross(D,v);S/=np.linalg.norm(S)+1e-9;Nn=np.cross(S,D);L=l*g.uniform(.7,1.1)*(1-.35*s_/d[-1]);W=L*.15;q=P[j];nn=9
                for r in range(nn): e=r/(nn-1);wd=W*math.sin(PI*min(1,e*.94+.05))**.8;ce=q+D*L*e-Nn*L*.16*e*e*g.uniform(.9,1.1);V+=[ce+S*wd+Nn*wd*.35,ce,ce-S*wd+Nn*wd*.35]
                F+=[(b+r*3+x,b+r*3+x+1,b+r*3+x+4,b+r*3+x+3) for r in range(nn-1) for x in(0,1)];b+=nn*3
            s_+=passo*g.uniform(.85,1.15)
    return mesh_np(n,np.array(V),np.array(F),m,liscio=True)
def immagine(n,a):
    """matrice h×w×3 sRGB 0..1, riga 0 in alto"""
    h,w=a.shape[:2];i=bpy.data.images.new(n,w,h);q=np.ones((h,w,4),np.float32);q[...,:3]=np.clip(a,0,1)[::-1];i.pixels.foreach_set(q.ravel());i.update();i.pack();return i
def schermo_m(n,img,s,r=.03,ior=1.45):
    """schermo acceso: immagine emessa + riflesso di vetro"""
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");i=t.nodes.new("ShaderNodeTexImage");i.image=img;i.interpolation="Cubic";i.extension="EXTEND";t.links.new(i.outputs[0],e.inputs[0]);e.inputs[1].default_value=s;gl=t.nodes.new("ShaderNodeBsdfGlossy");gl.inputs["Roughness"].default_value=r;f=t.nodes.new("ShaderNodeFresnel");f.inputs[0].default_value=ior;x=t.nodes.new("ShaderNodeMixShader");t.links.new(f.outputs[0],x.inputs[0]);t.links.new(e.outputs[0],x.inputs[1]);t.links.new(gl.outputs[0],x.inputs[2]);t.links.new(x.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE";return m
import inf_base as _IB,traceback
def lavora(nome,Cl,camere,vic,lon,argv):
    """come inf_base.lavora ma ogni vista e' salvata subito e un errore non ferma le altre; prova = foglio piccolo"""
    if argv and argv[0]=="prova":
        for v in argv[1:]:
            try:
                det=v if v[0]=="d" and v[1:].isdigit() else None;t=time.time();s=Cl(det is not None or v.startswith("dopo"),det,12);b=det or ("l" if v.endswith("_l") else "v");camere(s,b);t1=time.time()-t;s.rendi(*MIS["d" if det else b],.42).save(f"{R_}/prove/{nome}_{v}.jpg",quality=92);print("PROVA",v,f"scena {t1:.0f}s tot {time.time()-t:.0f}s",flush=True)
            except Exception: print("ERRORE",v,flush=True);traceback.print_exc(file=sys.stdout);sys.stdout.flush()
        return
    G={}
    for v in argv or ["prima","dopo","prof"]: det=v if v in("d1","d2","d3") else None;G.setdefault((det is not None or not v.startswith("prima"),det),[]).append(v)
    for k,L in G.items():
        try: _IB.lavora(nome,Cl,camere,vic,lon,L)
        except Exception: print("ERRORE",L,flush=True);traceback.print_exc(file=sys.stdout);sys.stdout.flush()
__all__=[k for k in globals() if not k.startswith("__")]
