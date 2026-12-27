"""antennisti · mansarda con tv grande e finestra sui tetti: schermo a neve e antenna storta -> paesaggio nitido, parabola e antenna dritte.
TEMPO=480 ./blender.sh $PWD/rip/antennisti.py prima dopo prof | d1 d2 d3 | prima_l dopo_l prof_l | prova …"""
import sys;sys.path.insert(0,"/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d/rip")
from el_base import *
X0,X1,Y0=-2.7,2.55,-6.6;SOF=lambda x:3.22-(x+2.7)*.165      # soffitto inclinato
FX=(.42,1.86,.62,2.12);TV=(-.80,1.36,1.50)                    # finestra (x0,x1,z0,z1), tv (x,z,larghezza)
PNG=R_+"/resa/ant_paesaggio.png"
def cielo_foto(S,rz,forza,tinta=(1,1,1),sat=1.):
    """cielo vero con nuvole; tinta = colore moltiplicato"""
    w=bpy.data.worlds.new("cielo_f");S.world=w;w.use_nodes=True;t=w.node_tree;b=t.nodes["Background"];e=t.nodes.new("ShaderNodeTexEnvironment");e.image=bpy.data.images.load(R_+"/asset/tex/cielo_tramonto.hdr",check_existing=True);mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Rotation"].default_value[2]=math.radians(rz);tc=t.nodes.new("ShaderNodeTexCoord").outputs["Generated"];t.links.new(tc,mp.inputs[0]);t.links.new(mp.outputs[0],e.inputs[0]);h=t.nodes.new("ShaderNodeHueSaturation");h.inputs["Saturation"].default_value=sat;t.links.new(e.outputs[0],h.inputs["Color"])
    x=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(tc,x.inputs[0]);k=rampa(t,x.outputs[2],[(.0,tinta),(.5,tuple(.35+.65*c for c in tinta))]).outputs[0];t.links.new(_mix(t,"MULTIPLY",1.,h.outputs[0],k),b.inputs[0]);b.inputs[1].default_value=forza;w.cycles.sampling_method="AUTOMATIC";w.cycles.sample_map_resolution=512;return w
# ------------------------------------------------------------ il paesaggio per lo schermo
def fbm(U,V,seed,ott=6,cresta=False,g=.5):
    r=np.random.default_rng(seed);G=r.random((128,128));o=0;k=1.;t=0
    for i in range(ott):
        x=U*2**i+i*7.3;y=V*2**i+i*3.1;a=np.floor(x).astype(int);b=np.floor(y).astype(int);f=x-a;q=y-b;f=f*f*(3-2*f);q=q*q*(3-2*q);G_=lambda i_,j_:G[i_%128,j_%128];n=(G_(a,b)*(1-f)+G_(a+1,b)*f)*(1-q)+(G_(a,b+1)*(1-f)+G_(a+1,b+1)*f)*q
        if cresta: n=(1-np.abs(2*n-1))**2*(1 if i==0 else np.clip(.35+o/t,0,1))
        o=o+k*n;t+=k;k*=g
    return o/t
def paesaggio():
    """lago di montagna all'alba, 1280x720: monti a rilievo vero, neve, abeti, mongolfiere"""
    S=reset();cicli(S,1280,720,20,blur=False);c=S.cycles;c.max_bounces=3;c.adaptive_threshold=.06;c.time_limit=70;cam=link(bpy.data.objects.new("c",bpy.data.cameras.new("c")));S.camera=cam;cam.data.clip_end=9000;S.render.film_transparent=False
    cielo_foto(S,-119+38,.9,(1.25,.98,.86),1.25);sole("sole",(-.90,.12,-.42),5.2,(1,.76,.52),.6)
    nx,ny=760,520;X=np.linspace(-900,900,nx);Y=np.linspace(60,1500,ny);Xg,Yg=np.meshgrid(X,Y,indexing="ij");d=np.clip((Yg-330)/620,0,1);val=np.exp(-((Xg-40)/(150+.10*Yg))**2);M=fbm(Xg/420+3.2,Yg/420+1.7,8,8,True,.52);Z=d**1.1*(60+560*M**1.25)*(1-.62*val)+np.clip((np.abs(Xg)-160-.12*Yg)/300,0,1)*150*fbm(Xg/170,Yg/170,3,6)-9+7*fbm(Xg/60,Yg/60,5,4)
    V=np.stack([Xg,Yg,Z],-1).reshape(-1,3);i,j=np.meshgrid(np.arange(nx-1),np.arange(ny-1),indexing="ij");i,j=i.ravel(),j.ravel()
    m,t,b=nodi("monte");g=t.nodes.new("ShaderNodeNewGeometry");x=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g.outputs["Position"],x.inputs[0]);n=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g.outputs["Normal"],n.inputs[0]);r1=rumore(t,.035,5,.65,g.outputs["Position"]).outputs[0];roc=rampa(t,r1,[(.3,(.075,.070,.075)),(.7,(.22,.195,.18))]).outputs[0];pra=rampa(t,r1,[(.3,(.028,.060,.018)),(.7,(.085,.12,.032))]).outputs[0]
    q=_mat(t,"ADD",_mat(t,"DIVIDE",x.outputs[2],170.),_mat(t,"MULTIPLY",r1,.8));c1=_mix(t,"MIX",rampa(t,q,[(.62,0.),(.95,1.)]).outputs[0],pra,roc);ne=_mat(t,"MULTIPLY",rampa(t,_mat(t,"MULTIPLY_ADD",r1,.35,_mat(t,"DIVIDE",x.outputs[2],520.)),[(.50,0.),(.60,1.)]).outputs[0],rampa(t,n.outputs[2],[(.42,0.),(.60,1.)]).outputs[0]);c2=_mix(t,"MIX",ne,c1,(.82,.85,.90));t.links.new(c2,b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.9;b.inputs["Specular IOR Level"].default_value=.1
    def nebbia(m,k=3600.,col=(.40,.50,.70)):
        t=m.node_tree;o=next(q for q in t.nodes if q.type=="OUTPUT_MATERIAL");a=o.inputs[0].links[0].from_node;e=t.nodes.new("ShaderNodeEmission");e.inputs[0].default_value=(*col,1);x=t.nodes.new("ShaderNodeMixShader");t.links.new(_mat(t,"SUBTRACT",1.,_mat(t,"POWER",2.718,_mat(t,"DIVIDE",t.nodes.new("ShaderNodeCameraData").outputs["View Distance"],-k))),x.inputs[0]);t.links.new(a.outputs[0],x.inputs[1]);t.links.new(e.outputs[0],x.inputs[2]);t.links.new(x.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE"
    nebbia(m);mesh_np("monti",V,np.stack([i*ny+j,(i+1)*ny+j,(i+1)*ny+j+1,i*ny+j+1],1),m,liscio=True)
    a,t,b=nodi("lago");b.inputs["Base Color"].default_value=(.006,.030,.034,1);b.inputs["Roughness"].default_value=.03;b.inputs["IOR"].default_value=1.33;mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(.12,.5,1);t.links.new(t.nodes.new("ShaderNodeNewGeometry").outputs["Position"],mp.inputs[0]);bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.10;bu.inputs["Distance"].default_value=.5;t.links.new(rumore(t,1.2,3,.5,mp.outputs[0]).outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);mesh("lago_",[(-3000,-50,0),(3000,-50,0),(3000,3000,0),(-3000,3000,0)],[(0,1,2,3)],a)
    # riva vicina con prato e abeti
    U,W=np.meshgrid(np.linspace(-60,60,240),np.linspace(4,75,140),indexing="ij");zz=3.6*np.clip((np.abs(U+6)-13-W*.18)/16,0,1)**.8*(1.2-W/75)-.6+1.1*fbm(U/9,W/9,4,5);nz_=140;i,j=np.meshgrid(np.arange(239),np.arange(139),indexing="ij");i,j=i.ravel(),j.ravel();pr=mat("prato_v",(.05,.085,.022),.95);macchia(pr,lambda t,P:rampa(t,rumore(t,.8,4,.6,P).outputs[0],[(.35,0.),(.7,.8)]).outputs[0],(.42,.36,.22));mesh_np("riva",np.stack([U,W,zz],-1).reshape(-1,3),np.stack([i*nz_+j,(i+1)*nz_+j,(i+1)*nz_+j+1,i*nz_+j+1],1),pr,liscio=True)
    fm=foglia_m("abf",(.010,.030,.016),(.025,.060,.028));co=mat("abc",(.05,.035,.025),.9);r=random.Random(3);ab=[]
    for k in range(3):
        g=np.random.default_rng(k);N=9000;z=g.random(N)**.75;la=np.floor(z*17)/17;R=(1-z)**.9*(.55+.45*(1-(z-la)*17))*.23*(1+.15*np.sin(z*60+k));a_=g.random(N)*6.283;q=R*g.random(N)**.45;C=np.stack([q*np.cos(a_),q*np.sin(a_),.06+z*.94-q*.35],1);D=np.stack([np.cos(a_),np.sin(a_),-.35+0*a_],1)+g.normal(0,.3,(N,3));ab.append(foglie(f"abete{k}",C,D,.045,fm,k,.4))
    for k in range(150):
        sg=r.choice((-1,1));y=r.uniform(14,72);x=-6+sg*(20+y*.20+r.uniform(0,34));h=r.uniform(7,14);inst(r.choice(ab),(x,y,.2+2.4*min(1,(abs(x+6)-13-y*.18)/16)),r.uniform(0,6),(h*.95,h*.95,h))
    for k in range(900):
        y=r.uniform(330,470);x=r.uniform(-480,480);h=r.uniform(12,22);ii=int((x+900)/1800*(nx-1));jj=int((y-60)/1440*(ny-1))
        if Z[ii,jj]>.4: inst(r.choice(ab),(x,y,Z[ii,jj]-1),r.uniform(0,6),(h*1.1,h*1.1,h))
    # mongolfiere
    for k,(x,y,z,s_,cc) in enumerate(((-22,120,33,1.,((.72,.10,.03),(.85,.55,.08))),(24,190,58,1.,((.03,.22,.42),(.80,.74,.62))),(6,330,78,1.1,((.62,.05,.10),(.80,.70,.55))))):
        ma=[mat(f"mg{k}{i}",c_,.55) for i,c_ in enumerate(cc)];pf=[(.8,-7.5),(1.6,-6.4),(3.4,-4.0),(5.0,-1.2),(5.6,1.2),(5.2,3.4),(3.7,5.2),(1.8,6.1),(.02,6.4)];P=cur([(a,0,b) for a,b in pf],24);V=[];F=[[],[]];N=96
        for a,_,b in P: V+=[(max(0,a)*(1+.018*abs(math.sin(8*q)))*math.cos(q),max(0,a)*(1+.018*abs(math.sin(8*q)))*math.sin(q),b) for q in np.arange(N)*2*PI/N]
        B=Costr("mong");
        for w in(0,1): B.facce(V,[(i_*N+j_,i_*N+(j_+1)%N,(i_+1)*N+(j_+1)%N,(i_+1)*N+j_) for i_ in range(23) for j_ in range(N) if (j_//6)%2==w],ma[w],liscio=True)
        B.box((0,0,-10.2),(1.5,1.5,1.1),mat("vim",(.22,.12,.05),.8));[B.cil((a*.7,b*.7,-9.7),(a*.8,b*.8,-7.2),.03,co,5) for a in(-1,1) for b in(-1,1)];o=B.fine();o.location=(x,y,z);o.scale=(s_,)*3
    mira(cam,(-3,-6,4.6),(4,200,35.),30);f=f"/dev/shm/pa_{os.getpid()}.exr";S.render.filepath=f;t0=time.time();bpy.ops.render.render(write_still=True);a=leggi(f);g=np.exp(np.log(np.clip(a.mean(2),3e-3,20)).mean());im=sviluppa(f,esp=float(np.log2(.17/g)),bloom=.05,sat=1.42,contr=1.34,grana=0,vign=.05);im.save(PNG);os.remove(f);print("PAESAGGIO",round(time.time()-t0),"s",flush=True)
def neve():
    r=np.random.default_rng(7);h,w=360,640;a=r.random((h,w))**1.5;a=(a+np.roll(a,1,1)*.7)/1.7;f=np.asarray(Image.open(PNG).convert("L").resize((w,h)),np.float32)/255;f=np.stack([np.roll(f[y],int(9*math.sin(y*.05)+22*(120<y<150)+14*r.normal()*(200<y<214))) for y in range(h)]);y=np.arange(h)[:,None];ba=.82+.18*np.sin(y*.028+1)+.35*np.exp(-((y-135)/9.)**2)-.30*np.exp(-((y-232)/16.)**2);c=(a*.86+.10+(f-.4)*.17)*ba;c=np.repeat(np.repeat(c,2,0),2,1);c[1::2]*=.80;return np.clip(np.stack([c*.93,c*.97,c*1.05],-1),0,1)
# ------------------------------------------------------------ tetti, antenne
def coppi(n,x0,x1,A_,B_,m,L=.36,W=.205,seme=0,fuori=.0):
    """falda di coppi veri: A_=(y,z) gronda, B_=(y,z) colmo; colore per tegola nell'UV"""
    r=np.random.default_rng(seme);lu=math.hypot(B_[0]-A_[0],B_[1]-A_[1]);ny=int(lu/L);nc=int((x1-x0)/W);t_=np.array([(B_[0]-A_[0])/lu,(B_[1]-A_[1])/lu]);nn=np.array([-t_[1],t_[0]]);nn=nn*(1 if nn[1]>0 else -1);k=11;u=np.linspace(0,1,k);co=np.where(u<.62,np.sqrt(np.clip(1-((u/.62)*2-1)**2,0,1))*.062+.012,.012-.022*np.sin(np.clip((u-.62)/.38,0,1)*PI))
    V=[];F=[];UV=[];b=0
    I,J=np.meshgrid(np.arange(nc),np.arange(ny),indexing="ij");I,J=I.ravel(),J.ravel();N=len(I);jx=r.normal(0,.004,N);jz=r.normal(0,.0035,N);js=r.normal(0,.010,N);c=r.random((N,2))
    s=np.array([0,0,1.]);h=np.array([-.03,.0,-.016])   # tre linee: fronte, bordo alto, coda
    P=np.zeros((N,3,k,3));xx=x0+(I[:,None]+u[None])*W+jx[:,None]
    for q in range(3):
        a_=(J+s[q]*1.06)*L+js;hh=co[None]*(1-.10*(q==2))+(.018 if q<2 else -.004)+jz[:,None];hh=hh if q else hh-.020
        P[:,q,:,0]=xx;P[:,q,:,1]=A_[0]+t_[0]*a_[:,None]+nn[0]*hh;P[:,q,:,2]=A_[1]+t_[1]*a_[:,None]+nn[1]*hh
    q,j=np.meshgrid(np.arange(2),np.arange(k-1),indexing="ij");q,j=q.ravel(),j.ravel();f=np.stack([q*k+j,q*k+j+1,(q+1)*k+j+1,(q+1)*k+j],1);F=(np.arange(N)[:,None,None]*3*k+f[None]).reshape(-1,4);o=mesh_np(n,P.reshape(-1,3),F,m,liscio=True);l=o.data.uv_layers.new();l.data.foreach_set("uv",np.repeat(c,len(f)*4,0).astype(np.float32).ravel());return o
def coppo_m(n,tono=1.,sat=1.):
    m,t,b=nodi(n);x=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(t.nodes.new("ShaderNodeTexCoord").outputs["UV"],x.inputs[0]);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];K=lambda *c:tuple(k*tono for k in c);c=rampa(t,x.outputs[0],[(0.,K(.27,.105,.055)),(.30,K(.40,.165,.085)),(.62,K(.52,.245,.135)),(.86,K(.60,.36,.22)),(1.,K(.23,.13,.09))]).outputs[0];f=rumore(t,22,4,.65,g).outputs[0];c=_mix(t,"MULTIPLY",1.,c,rampa(t,f,[(.3,.62),(.7,1.12)]).outputs[0]);li=rampa(t,rumore(t,3.2,5,.7,g).outputs[0],[(.54,0.),(.70,.62)]).outputs[0];c=_mix(t,"MIX",li,c,K(.27,.255,.19))
    if sat!=1: h=t.nodes.new("ShaderNodeHueSaturation");h.inputs["Saturation"].default_value=sat;t.links.new(c,h.inputs["Color"]);c=h.outputs[0]
    t.links.new(c,b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.88;bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.5;bu.inputs["Distance"].default_value=.006;t.links.new(f,bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def fascetta(B,z,m,r=.021):
    """collare a U con piastra e dadi attorno al palo"""
    B.cil((0,0,z-.016),(0,0,z+.016),r+.005,m,24);B.box((0,-r-.010,z),(.085,.008,.060),m)
    for sg in(-1,1): B.tubo([(sg*.030,r*.2,z),(sg*.030,-r-.030,z)],.0042,m,10);B.cil((sg*.030,-r-.014,z),(sg*.030,-r-.021,z),.0085,m,6)
def parabola(P,z,az,el,me,zi,ne,R=.42,seg=96):
    """disco offset che guarda -Y locale: az attorno al palo, el = inclinazione all'indietro"""
    Q=vuoto("parab",(0,0,z),(0,0,az));figlio(Q,P);D=vuoto("disco",(0,-.150,.02),(-el,0,0));figlio(D,Q);n=22;V=[];F=[];f=.50
    for fac in(0,1):
        for i in range(n+1):
            q=i/n*R
            for a in np.arange(seg)*2*PI/seg: x,zz=q*.93*math.cos(a),q*math.sin(a);V.append((x,-(q*q/(4*f))-.0+(.0022 if fac else 0),zz))
    for fac in(0,1):
        o=fac*(n+1)*seg
        for i in range(n):
            for j in range(seg): k=(j+1)%seg;t=(o+i*seg+j,o+i*seg+k,o+(i+1)*seg+k,o+(i+1)*seg+j);F.append(t if not fac else t[::-1])
    figlio(mesh("disco_",V,F,me,liscio=True),D);dz=-(R*R/(4*f));figlio(tubo("orlo",[(R*.93*math.cos(a),dz+.002,R*math.sin(a)) for a in np.arange(72)*2*PI/72],.0058,me,chiuso=True),D)
    B=Costr("nerv")
    for a in np.arange(6)*PI/3+PI/6: B.cil((.07*math.cos(a),.010,.07*math.sin(a)),(R*.80*math.cos(a),dz*.62+.012,R*.86*math.sin(a)),.006,zi,8)
    B.box((0,.018,0),(.19,.020,.19),zi);B.box((0,.060,0),(.075,.085,.12),zi)
    # braccio e convertitore
    a0=(0,dz*.9,-R*.985);fu=(0,-.505,-R*.40);B.tubo(cur([(0,.012,-R*.55),(0,dz-.010,-R*1.03),(0,-.30,-R*.86),(0,-.47,-R*.60)],14),.0115,zi,12)
    for sg in(-1,1): B.cil((sg*.30,dz*.60-.004,-R*.52),(sg*.012,-.44,-R*.63),.0045,zi,8)
    figlio(B.fine(),D);d=(Vector((0,-.05,.0))-Vector(fu)).normalized();c=Vector(fu);B=Costr("lnb");gr=bpy.data.materials.get("lnb_g") or mat("lnb_g",(.56,.565,.56),.42);ca=bpy.data.materials.get("lnb_c") or mat("lnb_c",(.64,.62,.56),.35)
    B.cil(c+d*.010,c+d*.052,.031,gr,32);B.cil(c+d*.052,c+d*.060,.0325,ca,32);B.cil(c-d*.045,c+d*.010,.0215,gr,28);u=Vector((0,-d.z,d.y));e=c-d*.052;B.cil(e,e+d*.012,.030,gr,28);B.cil(e+d*.004,e+d*.004-Vector((0,0,.075)),.024,gr,24);[B.cil(e+Vector((a,0,-.075)),e+Vector((a,0,-.092)),.0055,zi,12) for a in(-.011,.011)];q=B.fine();k=q.modifiers.new("b","BEVEL");k.width=.002;k.segments=2;k.limit_method="ANGLE";figlio(q,D)
    for a in(-.011,.011): figlio(tubo("cx",cur([tuple(e+Vector((a,0,-.09))),tuple(e+Vector((a*1.2,.01,-.15))),(a,-.40,-R*.75),(a*.6,-.28,-R*.93),(a*.5,dz-.02,-R*1.09),(a,.05,-R*.95),(a,.13,-R*.55),(a,.150,-.35)],44),.0034,ne),D)
    return Q
SP=[1.]
def yagi(P,z,az,zi,ne,L=1.15,nd=15,rotti=(),hv=0,seme=1,grid=True):
    """direttiva: trave quadra lungo X locale, elementi lungo Y, dipolo nella scatola nera, riflettore a libro"""
    Q=vuoto("yagi",(0,0,z),(0,0,az));figlio(Q,P);B=Costr("yagi_");B.box((L*.5-.28,0,0),(L,.016*SP[0]**.5,.016*SP[0]**.5),zi);r=random.Random(seme)
    for i in range(nd):
        x=-.02+(L-.30)*i/(nd-1);l=.150-.045*i/(nd-1)
        if i in rotti:
            if rotti[i]=="via": continue
            a=rotti[i];B.tubo([(x,-l*.8,.012),(x,0,.012),(x+.03,l*.4,.02-a*.02),(x+.08*a,l*.9,.012-.09*a)],.0032*SP[0],zi,8);continue
        B.cil((x,-l,.012),(x,l,.012),.0036*SP[0],zi,8);B.box((x,0,.011),(.018,.022,.014),ne)
    B.box((-.095,0,.006),(.075,.060,.050),ne)
    for sg in(-1,1): B.tubo([(-.095,sg*.02,.012),(-.095,sg*.155,.012),(-.095,sg*.155,.034),(-.095,sg*.02,.034)],.0045,zi,10)
    if grid:
        for sg in(-1,1):
            for k in range(6): u=k/5;B.cil((-.215+.075*u,-.19,sg*(.018+.165*u)),(-.215+.075*u,.19,sg*(.018+.165*u)),.0030*SP[0]**.7,zi,8)
            for y in(-.10,.10): B.cil((-.215,y,sg*.012),(-.140,y,sg*.185),.0036,zi,8)
        B.box((-.215,0,0),(.03,.05,.03),ne)
    B.box((0.04,0,-.022),(.06,.036,.032),zi);figlio(B.fine(),Q);return Q
def antenna(loc,storta,me,zi,ne,H=2.35,rz=0,par=True,az=-.42):
    """palo con tutto sopra. storta = la vecchia"""
    P=vuoto("palo",loc,(math.radians(5),math.radians(15),rz) if storta else (0,0,rz));B=Costr("palo_");B.cil((0,0,-.3),(0,0,H),.019*SP[0]**.4 if not storta else .015*SP[0]**.6,zi,24)
    if not storta: tor_=[(.0,H),(.020,H),(.020,H+.012),(0,H+.016)];B.giro(tor_,ne,20)
    if storta:
        yagi(P,H-.12,.35,zi,ne,1.25,13,{2:"via",4:.9,5:-.6,8:"via",10:1.2,11:.7},grid=False);Q=yagi(P,H-.75,-.5,zi,ne,.95,7,{1:.8,3:"via",5:-1.},2,grid=False);Q.rotation_euler=(.5,.35,-.5);figlio(B.fine(),P)
        for k in range(3): figlio(tubo("cavo_l",cur([(.02,-.01,H-.2),(.10+.05*k,-.06,H-.75),(.02,-.03,H-1.25),(.14-.09*k,-.10,H-1.75),(-.10+.12*k,-.12,H-2.30)],26),.005,ne),P)
    else:
        fascetta(B,H-.10,zi,.019);fascetta(B,H-.62,zi,.019);figlio(B.fine(),P);yagi(P,H-.05,.18,zi,ne);Q=yagi(P,H-.60,.18,zi,ne,.75,9,grid=False)
        if par: parabola(P,.98,az,.20,me,zi,ne)
        figlio(tubo("cavo_d",[(.024,-.004,H-.08),(.024,-.004,0)],.0034,ne),P);[figlio(cil("fas",(.004,-.001,z),.0265,.010,ne,20),P) for z in np.arange(.30,H-.2,.33)]
    return P
def ant_mat(vecchia):
    if vecchia: return mat("disco_m",(.4,.4,.4),.5),pbr("ferro_v","Rust002",.35,(.80,.74,.70),r=.7,met=.45),mat("nero_a",(.05,.048,.045),.7)
    return mat("disco_m",(.56,.555,.54),.42,0,.12),metallo("zincato",(.60,.61,.62),.34),mat("nero_a",(.016,.016,.017),.45)
def comignolo(x,y,z,h,m1,m2,co):
    B=Costr("comi");B.box((x,y,z+h/2),(.56,.46,h),m1);B.box((x,y,z+h+.03),(.68,.58,.06),m2);[B.box((x+a,y+b,z+h+.17),(.09,.09,.22),m1) for a in(-.22,.22) for b in(-.17,.17)];B.box((x,y,z+h+.30),(.70,.60,.05),m2);q=B.fine();k=q.modifiers.new("b","BEVEL");k.width=.006;k.segments=2
    c=coppi("com_t",x-.36,x+.36,(y-.32,z+h+.34),(y,z+h+.46),co,.30,.18,3);d=coppi("com_t2",x-.36,x+.36,(y+.32,z+h+.34),(y,z+h+.46),co,.30,.18,4)
class Ant(Auto):
    tg=.16
    svil=dict(esp=0,bloom=.10,sat=1.12,contr=1.15,vign=.18,grana=.004)
    def costruisci(s):
        SP[0]=1.
        if s.det=="d1": return s.tetto_vicino()
        if s.det=="d2": return s.citofono()
        if s.det=="d3": return s.coassiale()
        s.stanza()
    # ------------------------------------------------ fuori dalla finestra
    def tetti(s,d):
        S=s.S;cop=coppo_m("coppo",1. if d else .72,1. if d else .62);cop2=coppo_m("coppo2",.92 if d else .66,.9 if d else .5);into=intonaco("int_f",(.62,.45,.29) if d else (.40,.36,.30),1.4,.92,.25,.22);int2=intonaco("int_f2",(.68,.58,.44) if d else (.44,.42,.38),1.4,.92,.25,.2);pie=pbr("pietra_f","Concrete036",.8,(.8,.74,.66),r=.8)
        G,C=(6.4,-1.05),(9.4,1.18);coppi("falda",-5.6,10.6,G,C,cop,seme=1)
        B=Costr("colmo")
        for i in range(44): x=-5.6+i*.37;B.cil((x,C[0],C[1]+.018),(x+.40,C[0],C[1]+.030),.098,cop,16,.085)
        q=B.fine();n=len(q.data.loops);uv=np.random.default_rng(2).random((44,2)).repeat(n//44,0).astype(np.float32);q.data.uv_layers.active.data.foreach_set("uv",uv.ravel())
        box("casa_a",(2.5,8.4,-3.6),(16,3.6,4.9),into);comignolo(3.62,8.75,.55,1.25,into,pie,cop)
        # altri tetti piu' lontani
        for i,(x0,x1,y,z,w,m_,c_) in enumerate(((-9,1.7,14.5,.55,3.2,int2,cop2),(3.4,12.5,17,1.35,3.6,into,cop2),(-14,-1,22,1.2,4,into,cop2),(6,20,27,2.1,4.5,int2,cop2),(-4,7,30,1.9,4.5,into,cop2))): coppi(f"fal{i}",x0,x1,(y,z-w*.62),(y+w,z),c_,.40,.23,i+5);box(f"casa{i}",((x0+x1)/2,y+w/2+.7,z-w*.62-2.2),(x1-x0-.4,w,4.4),m_)
        comignolo(9.2,18.2,1.0,1.2,int2,pie,cop2);comignolo(.2,16.2,.2,1.1,into,pie,cop2)
        fo=((1.,.72,.50),(.55,.58,.62))[0 if d else 1];K=.62 if d else .55;colline("col1",60,-9,13,(.05,.09,.03),(.12,.15,.06),(fo,.30 if d else .6,K),7,200);colline("col2",150,-14,34,(.05,.08,.05),(.08,.12,.07),(fo,.58 if d else .82,K),11,420)
        co=mat("cort",(.06,.045,.03),.9);tr,ch=albero("cip",8.,co,foglia_m("fcip",(.012,.032,.012),(.03,.065,.022)),2,"cipresso",12000,.16)
        for x,y,k in((2.4,33,1.),(3.6,35,1.15),(11.5,33,1.1),(-3,34,1.2)): [inst(o,(x,y,-4.4),x,k) for o in(tr,ch)]
        me,zi,ne=ant_mat(not d);SP[0]=2.2;antenna((1.80,8.95,.80),not d,me,zi,ne,2.14 if d else 2.20,.0)
        if not d:  # tegole smosse
            r=random.Random(3);B=Costr("rotte");[B.box((r.uniform(1.4,3.0),r.uniform(7.6,8.7),0),(.15,.30,.02),cop,r.uniform(-.9,.9)) for _ in range(0)]
        s.lu["sole"]=sole("sole",(1,.42,-.44),3.3 if d else 0,(1,.68,.42),.8)
    def stanza(s):
        S,m,d=s.S,s.m,s.dopo;s.svil=dict(Ant.svil)
        if d: cielo_foto(S,62,.25,(1.25,.74,.50),1.35)
        else: s.ci=Cielo(S,(.52,.55,.58),(.36,.40,.45),.62)
        s.tetti(d);pet=muro("calce",(.105,.150,.150) if d else (.120,.145,.145),1.5,.93,.10);
        for q in pet.node_tree.nodes:
            if q.type=="VALTORGB":
                for e,k in zip(q.color_ramp.elements,(.80,1.22)): e.color=(*[c*k for c in ((.105,.150,.150) if d else (.120,.145,.145))],1)
        chi=intonaco("chiaro",(.70,.655,.585),2.6,.9,.10,.05);B=Costr("stanza");x0,x1,z0,z1=FX;n=26;xs=sorted(set(list(np.linspace(X0,X1,n))+[x0,x1]))
        for a,b in zip(xs,xs[1:]):
            if a>=x0-1e-6 and b<=x1+1e-6: B.quad((a,0,0),(b,0,0),(b,0,z0),(a,0,z0),pet);B.quad((a,0,z1),(b,0,z1),(b,0,SOF(b)),(a,0,SOF(a)),pet)
            else: B.quad((a,0,0),(b,0,0),(b,0,SOF(b)),(a,0,SOF(a)),pet)
        P_=.34;[B.quad(*q,chi) for q in(((x0,0,z0),(x0,P_,z0),(x0,P_,z1),(x0,0,z1)),((x1,0,z0),(x1,0,z1),(x1,P_,z1),(x1,P_,z0)),((x0,0,z1),(x0,P_,z1),(x1,P_,z1),(x1,0,z1)))];B.quad((X0,Y0,0),(X0,0,0),(X0,0,SOF(X0)),(X0,Y0,SOF(X0)),chi);B.quad((X1,Y0,0),(X1,0,0),(X1,0,SOF(X1)),(X1,Y0,SOF(X1)),chi);B.quad((X0,Y0,0),(X1,Y0,0),(X1,Y0,SOF(X1)),(X0,Y0,SOF(X0)),chi);B.fine()
        # soffitto di tavole chiare e travi
        tav=legno("tavole","Planks021",1.6,(1.,.86,.70) if d else (.72,.66,.58),1.25 if d else .95,rot=0,r=.6,coat=0,sat=.75);an=math.atan(.165);L=(X1-X0+.6)/math.cos(an);c=((X0+X1)/2,Y0/2+.10,SOF((X0+X1)/2)+.03);q=box("soff",c,(L,-Y0+.5,.05),tav);q.rotation_euler=(0,an,0);tr=legno("trave_m","Wood066",1.1,(.66,.56,.47) if d else (.52,.47,.42),1.25,rot=0,r=.6,coat=0,sat=.60)
        for x in(-2.35,-1.30,-.25,.80,1.85): q=box("trave",(x,Y0/2,SOF(x)-.075),(.13,-Y0,.18),tr,.008);q.rotation_euler=(0,an,0)
        # pavimento a tavole larghe
        r=random.Random(5);PA=[legno(f"pv{i}","Wood066",1.15,t_,1.75 if d else 1.3,rot=0,r=.30 if d else .6,coat=.12 if d else 0,sat=.66 if d else .45) for i,t_ in enumerate(((.86,.74,.62),(.74,.63,.52),(.95,.82,.68)))];B=Costr("pavim");x=X0;w=.172
        while x<X1:
            y=0-r.uniform(0,1.6)
            y0=0.
            while y0>Y0: B.box((x+w/2,(y0+max(Y0,y))/2,-.01),(w-.0016,y0-max(Y0,y)-.0016,.02),PA[r.randrange(3)]);y0=y;y-=r.uniform(1.3,2.3)
            x+=w
        B.fine();box("sotto",(0,Y0/2,-.03),(X1-X0,-Y0,.03),mat("fug",(.02,.014,.01),.9));ba=mat("batt",(.62,.58,.51),.5);B=Costr("batt_");B.box((0,-.007,.045),(X1-X0,.014,.09),pet);B.fine()
        # finestra di legno verniciato e davanzale
        bi=mat("inf_b",(.66,.62,.54) if d else (.46,.43,.36),.42);B=Costr("infisso_l");giro_telaio(B,x0,x1,z0,z1,[(0,.135),(.030,.135),(.030,.150),(.040,.150),(.040,.205),(0,.205)],bi,.003);xm=(x0+x1)/2
        for a_,b_ in((x0+.036,xm-.003),(xm+.003,x1-.036)): giro_telaio(B,a_,b_,z0+.036,z1-.036,[(0,.142),(.040,.142),(.047,.152),(.047,.190),(0,.190)],bi,.003)
        B.box((xm,.139,(z0+z1)/2),(.030,.012,z1-z0-.075),bi);B.box((xm,.165,(z0+z1)/2),(.02,.03,z1-z0-.08),bi);B.fine();v=mesh("vetro_f",[(x0,.17,z0),(x1,.17,z0),(x1,.17,z1),(x0,.17,z1)],[(0,1,2,3)],vetro("vetro_inf",(.97,.99,1) if d else (.80,.83,.80),0));v.visible_shadow=False;s.via.append(v);sol("davanz",x1-x0+.14,.42,.035,.006,.005,marmo("dav",(.62,.57,.50)),asse="z",c=((x0+x1)/2,.12,z0-.004))
        # tv, mobile
        ne=mat("nero_op",(.014,.014,.015),.38);noc=legno("noce_c","Wood066",1.0,(.72,.61,.52),1.5,r=.36,coat=.12,sat=.62);ot=metallo("ottone_",(.68,.46,.22),.25);tx,tz,tw=TV
        im=bpy.data.images.load(PNG) if d else immagine("neve",neve());P=vuoto("tv",(tx,-.055,tz),(0,0,-PI/2));H=tw*9/16;sol("tv_c",tw+.016,H+.016,.030,.006,.002,ne,.003,c=(-.017,0,0),P=P);a=figlio(piano("tv_s",tw,H,schermo_m("tv_m",im,.52 if d else .40),.002),P);a.location.x=.0005;box("tv_st",(tx,-.02,tz),(.45,.04,.35),ne)
        s.L("tv_l","AREA",(tx,-.09,tz),15 if d else 17,(.80,.88,1) if not d else (.95,.86,.86),tw,H,guarda=(tx,-3,tz-.4),lucida=False)
        mx0,mx1=-1.98,.20;B=Costr("mob");B.box(((mx0+mx1)/2,-.225,.355),(mx1-mx0,.43,.030),noc);B.box(((mx0+mx1)/2,-.215,.20),(mx1-mx0-.004,.40,.29),noc);xs=np.linspace(mx0,mx1,5)
        for a,b in zip(xs,xs[1:]):
            B.box(((a+b)/2,-.423,.20),(b-a-.006,.018,.268),noc)
            for i in range(27): u=a+.012+(b-a-.024)*(i+.5)/27;B.box((u,-.435,.20),(.0115,.010,.262),noc)
        q=B.fine();b=q.modifiers.new("b","BEVEL");b.width=.0018;b.segments=2;box("mob_z",((mx0+mx1)/2,-.19,.03),(mx1-mx0-.2,.30,.06),ne);z=.370
        (s.arredo if d else s.guasto)(ne,noc,ot,z)
    def arredo(s,ne,noc,ot,z):
        m=s.m;tx,tz,tw=TV
        # luce dietro la tv, barra audio, piccolo ricevitore
        for zz in(-1,1): s.L(f"dt{zz}","AREA",(tx,-.012,tz+zz*.36),5,(1,.70,.42),tw*.9,.016,guarda=(tx,-.002,tz+zz*.9),lucida=False)
        sol("barra",.92,.062,.085,.020,.008,mat("tess_n",(.030,.030,.032),.85),c=(tx,-.21,z+.034),rz=-PI/2);sol("ricev",.17,.17,.026,.02,.004,ne,asse="z",c=(-.08,-.22,z+.013));cil("spia",(-.13,-.3056,z+.013),.0022,.002,emis("spia_e",(.4,1,.6),6),12).rotation_euler.x=PI/2
        ce=[mat("ce0",(.64,.59,.51),.35),mat("ce1",(.36,.15,.07),.5),mat("ce2",(.16,.17,.16),.45)];tor("vb",[(0,0),(.07,0),(.105,.08),(.110,.16),(.065,.25),(.042,.29),(.048,.32),(.040,.32),(.034,.29),(0,.27)],ce[0],64,(-1.80,-.21,z));gambi("ram",(-1.80,-.21,z+.29),.62,(.085,.115,.055),13,4,.055,.5)
        # tappeto, tavolino, poltrona, lampada
        boc=tela("boucle",(.60,.53,.44),190,.97,.9,.006);rug=tela("ruggine",(.42,.145,.055),520,.9,.3,.01);ta=tela("tappeto",(.27,.225,.17),110,.98,1.);sol("tap",2.3,1.5,.014,.03,.005,ta,asse="z",c=(-.35,-2.20,.007));g=np.random.default_rng(1);C=[(-.35+q*1.15,-2.20+y,.008) for q in(-1,1) for y in g.uniform(-.73,.73,900)];D=[(q,g.normal(0,.25),-.05) for q in(-1,1) for _ in range(900)];link(foglie("frange",np.array(C),np.array(D,float),.05,ta,3,.06))
        poltrona(boc,noc,(1.16,-2.10,.0),PI-.72);cuscino("cu",(1.20,-2.05,.66),.44,.42,.16,(0,1.05,PI-.72),rug)
        tra=pbr("trav","Concrete036",.9,(1.0,.88,.74),r=.4,bump=.2,mult=1.25);cx,cy=-.42,-2.30;o=tor("tavl",[(0,0),(.20,0),(.215,.012),(.215,.02),(.17,.035),(.10,.12),(.085,.20),(.10,.28),(.20,.325),(.43,.335),(.445,.345),(.445,.368),(.435,.378),(0,.378)],tra,96,(cx,cy,.014));zt=.393
        sol("lib1",.25,.33,.032,.004,.002,mat("lc1",(.05,.11,.115),.5),asse="z",c=(cx+.14,cy-.10,zt+.016),rz=.45);sol("lib2",.20,.27,.024,.004,.002,mat("lc2",(.60,.52,.41),.5),asse="z",c=(cx+.14,cy-.10,zt+.044),rz=.2);tz_=tazzina("tz",m["cer"],scala=1.1);tz_.location=(cx+.13,cy-.10,zt+.0565)
        T_=vuoto("telec",(cx-.15,cy-.17,zt),(0,0,.5));figlio(sol("tel_c",.045,.175,.016,.020,.006,ne,asse="z",c=(0,0,.008)),T_);[figlio(cil("tel_b",(a,b,.0165),.0052,.002,mat("tasto_t",(.12,.12,.125),.5),16),T_) for a in(-.012,0,.012) for b in(-.06,-.045,-.03,-.015)];figlio(tor("tel_r",[(.009,0),(.016,0),(.016,.0012),(.009,.0012)],mat("tel_rr",(.10,.10,.105),.3),32,(0,.035,.0162)),T_)
        tor("cioc",[(0,.006),(.05,.006),(.055,0),(.062,.006),(.115,.055),(.130,.085),(.126,.086),(.108,.060),(.05,.014),(0,.012)],ce[2],64,(cx-.14,cy+.15,zt))
        # lampada ad arco dietro la poltrona
        lx,ly=1.98,-1.05;tor("lt_b",[(0,0),(.14,0),(.145,.006),(.145,.018),(.02,.026),(0,.026)],ne,48,(lx,ly,0));tubo("lt_a",[(lx,ly,.02),(lx,ly,1.46)],.009,ot);pa=mat("paral",(.80,.70,.55),.85,0,0,(1,.62,.32),1.7);tor("lt_p",[(.195,1.30),(.196,1.30),(.150,1.60),(.149,1.60),(.194,1.305)],pa,64,(lx,ly,0));s.L("lt","POINT",(lx,ly,1.47),11,(1,.66,.36),.05,lucida=False)
        _pianta((-2.32,-.42,0),1.5,mat("vz",(.60,.54,.46),.7),mat("fogl",(.030,.085,.035),.42),random.Random(4),24);tor("vd",[(0,0),(.05,0),(.075,.05),(.078,.10),(.05,.16),(.035,.18),(.030,.18),(0,.15)],ce[1],56,(1.62,.06,FX[2]+.016));gambi("rd",(1.62,.06,FX[2]+.17),.30,(.09,.12,.05),9,9,.045,.6)
        # luci: finestra al tramonto, macchia di sole, riempimento
        s.L("fin","AREA",((FX[0]+FX[1])/2,.30,1.40),46,(1,.86,.74),1.35,1.4,guarda=(-.2,-3,.5),lucida=False);s.L("sole_s","SPOT",(3.75,4.05,3.62),2600,(1,.66,.36),.035,guarda=(.25,-1.65,.2),spot=34,blend=.2,lucida=False);s.L("soffio","AREA",(-.4,-5.4,2.4),30,(1,.86,.70),3.2,1.8,guarda=(-.2,-1.6,.7),lucida=False)
    def guasto(s,ne,noc,ot,z):
        m=s.m;tx,tz,tw=TV;r=random.Random(4);gr=mat("cx_b",(.50,.49,.45),.5);cx=[ne,gr,mat("cx_m",(.12,.06,.035),.5)]
        # cavi penzolanti dietro e sotto la tv, cavo che corre alla finestra
        for i in range(8):
            x=tx+r.uniform(-.42,.45);x2=x+r.uniform(-.35,.35);l=r.uniform(.05,.22);tubo("cv",cur([(x,-.035,tz-.36),(x+.02,-.05,tz-.52),((x+x2)/2+r.uniform(-.1,.1),-.10-r.uniform(0,.05),z+l+.05),(x2,-.12,z+.012),(x2+r.uniform(-.2,.2),-.30,z+.010),(x2+r.uniform(-.3,.3),-.36,z+.010)],30),.0036,cx[i%3])
        tubo("cv_f",cur([(tx+.62,-.03,tz-.30),(tx+.80,-.04,.80),(tx+.98,-.03,.66),(.50,-.02,.63),(.70,.05,.645),(.86,.16,.66)],40),.0038,gr);tubo("cv_t",cur([(-.1,-.34,z+.01),(.12,-.46,z+.005),(.22,-.52,.12),(.35,-.75,.006),(.10,-1.15,.006),(.45,-1.45,.006),(.75,-1.10,.006),(.50,-.80,.012),(.20,-1.0,.012),(.55,-1.75,.006),(1.0,-1.9,.006)],110),.0040,gr);tubo("cv_t2",cur([(-.5,-.40,z+.005),(-.42,-.47,.2),(-.55,-.60,.006),(-.95,-.95,.006),(-.60,-1.25,.006),(-.15,-1.02,.006),(-.45,-.75,.012),(-.9,-1.35,.006)],90),.0036,ne)
        # antennina a baffo e vecchio ricevitore sul mobile
        sol("dec",.30,.20,.05,.006,.004,mat("dec",(.055,.055,.058),.45,.3),asse="z",c=(-.12,-.22,z+.026),rz=.12);box("dec_f",(-.105,-.323,z+.026),(.12,.002,.018),mat("dec_v",(.10,.008,.004),.2,0,0,(1,.08,.02),1.2),rz=.12)
        tor("baf",[(0,0),(.055,0),(.058,.008),(.040,.030),(.015,.042),(0,.044)],ne,40,(-.14,-.21,z+.052));cr=mat("cromo_b",(.62,.62,.63),.18,1);tubo("bf1",[(-.14,-.21,z+.09),(-.36,-.19,z+.40),(-.52,-.18,z+.60)],.0022,cr);tubo("bf2",[(-.14,-.21,z+.09),(-.02,-.24,z+.36),(.16,-.26,z+.52)],.0022,cr)
        # telo sul mobile no: attrezzi, scala, scatola di cartone, poltrona con plaid
        boc=tela("boucle",(.44,.41,.36),190,.97,.9,.006);poltrona(boc,noc,(1.16,-2.10,.0),PI-.72);sol("tap",2.3,1.5,.014,.03,.005,tela("tappeto",(.34,.31,.27),110,.98,1.),asse="z",c=(-.35,-2.20,.007),rz=.06)
        al=metallo("allu",(.56,.57,.58),.36);pl=mat("plas",(.45,.07,.03),.5);valigia((-1.02,-1.55,0),.35);car=pbr("cart","Cardboard004",.7,(1,.92,.82),mult=.85);box("sc1",(-.30,-2.45,.19),(.52,.40,.34),car,.002,rz=.35);[box("lembo",(-.30+a*math.cos(.35)-b*math.sin(.35),-2.45+a*math.sin(.35)+b*math.cos(.35),.372),(w,h,.004),car,rz=.35).__setattr__("rotation_euler",(rx,ry,.35)) for a,b,w,h,rx,ry in((-.33,0,.16,.40,0,-.5),(.33,0,.16,.40,0,.45),(0,.26,.52,.14,.6,0),(0,-.26,.52,.14,-.7,0))]
        matassa("mat1",(.50,-2.95,.014),.13,.0040,14,gr,False,2)
        s.L("fin","AREA",((FX[0]+FX[1])/2,.30,1.40),62,(.78,.88,1),1.35,1.4,guarda=(-.2,-3,.5),lucida=False);s.L("soffio","AREA",(-.4,-5.4,2.4),17,(.76,.86,1),3.2,1.8,guarda=(-.2,-1.6,.7),lucida=False)
    # ------------------------------------------------ d1 parabola sul tetto
    def tetto_vicino(s):
        S=s.S;cielo_foto(S,-50,.85,(1.32,.84,.60),1.25);cop=coppo_m("coppo",1.1);into=intonaco("int_f",(.62,.45,.29),1.4,.92,.25,.22);pie=pbr("pietra_f","Concrete036",.8,(.8,.74,.66),r=.8);coppi("falda",-4,4.4,(-2.2,-1.75),(1.0,.42),cop,seme=1);coppi("falda2",-4,4.4,(4.2,-1.75),(1.0,.42),cop,seme=2)
        B=Costr("colmo")
        for i in range(23): x=-4+i*.37;B.cil((x,1.0,.44),(x+.40,1.0,.452),.100,cop,24,.086)
        q=B.fine();n=len(q.data.loops);q.data.uv_layers.active.data.foreach_set("uv",np.random.default_rng(2).random((23,2)).repeat(n//23,0).astype(np.float32).ravel());comignolo(-1.62,1.35,-.4,1.45,into,pie,cop)
        me,zi,ne=ant_mat(False);antenna((.05,.72,.12),False,me,zi,ne,2.35,.0,az=.36)
        co=mat("cort",(.05,.04,.03),.9);colline("col1",70,-22,15,(.04,.07,.03),(.09,.11,.05),((1.,.62,.40),.34,.55),7,200);colline("col2",170,-34,44,(.05,.07,.05),(.08,.10,.07),((1.,.60,.42),.62,.60),11,420);colline("col3",330,-40,86,(.05,.07,.06),(.08,.10,.08),((.95,.58,.48),.80,.62),15,700)
        c2=coppo_m("coppo2",.9)
        for i,(x0,x1,y,z,w) in enumerate(((-13,-3,13,-3.2,4),(2,13,17,-3.0,4),(-9,4,25,-3.8,5),(7,22,31,-3.4,5))): coppi(f"fal{i}",x0,x1,(y,z-w*.62),(y+w,z),c2,.40,.23,i+5);box(f"casa{i}",((x0+x1)/2,y+w/2+.7,z-w*.62-2.2),(x1-x0-.4,w,4.4),into)
        tr,ch=albero("cip",9.,co,foglia_m("fcip",(.012,.032,.012),(.03,.065,.022)),2,"cipresso",12000,.16);[inst(o,(x,y,-10.5),x,k) for x,y,k in((-6,30,1.),(-7.6,31,1.15),(5.2,27,.95),(9.5,38,1.2)) for o in(tr,ch)]
        s.lu["sole"]=sole("sole",(-.90,-.35,-.30),6.5,(1,.60,.32),.8);s.L("fr","AREA",(-2.2,-3.4,2.2),130,(.72,.80,1),2.4,2.4,guarda=(0,.6,1.1))
    # ------------------------------------------------ d2 videocitofono
    def citofono(s):
        S,m=s.S,s.m;mondo(S,A+"/hdri/apartment.exr",.10);pet=muro("calce",(.42,.33,.25),2.2,.93,.22)
        for q in pet.node_tree.nodes:
            if q.type=="VALTORGB":
                for e,k in zip(q.color_ramp.elements,(.86,1.12)): e.color=(.46*k,.37*k,.28*k,1)
        ne=mat("nero_op",(.012,.012,.013),.40);ot=metallo("ottone_",(.68,.46,.22),.24);noc=legno("noce_c","Wood066",.8,(.80,.57,.42),1.35,r=.34,coat=.12,sat=.9);chi=intonaco("chiaro",(.62,.57,.50),2.6,.9,.10,.05)
        B=Costr("muri");B.quad((-.24,0,0),(2.6,0,0),(2.6,0,2.8),(-.24,0,2.8),pet);B.quad((-.24,0,0),(-.24,.14,0),(-.24,.14,2.8),(-.24,0,2.8),pet);B.quad((-4.5,3.2,0),(3,3.2,0),(3,3.2,2.8),(-4.5,3.2,2.8),chi);B.quad((-4.5,-3,0),(-4.5,3.2,0),(-4.5,3.2,2.8),(-4.5,-3,2.8),chi);B.quad((-5,-4,2.8),(3,-4,2.8),(3,3.4,2.8),(-5,3.4,2.8),chi);B.quad((-5,-4,0),(3,-4,0),(3,3.4,0),(-5,3.4,0),noc);B.fine()
        # apparecchio
        z=1.50;al=metallo("allu_c",(.60,.60,.59),.26);vn=mat("vetro_n",(.004,.004,.005),.045,0,1);P=vuoto("cit",(0,0,z),(0,0,-PI/2));sol("c_b",.222,.146,.0155,.010,.0030,al,c=(.0080,0,0),P=P,seg=12,bs=6);sol("c_v",.2165,.1405,.0030,.0082,.0011,vn,c=(.0166,0,0),P=P,seg=12,bs=5)
        g=Image.open(R_+"/web/m/giardinieri/dopo.webp").convert("RGB");w,h=g.size;cw=int(w*.97);chh=int(cw*9.6/16);y=int(h*.30);g=g.crop((int(w*.015),y,int(w*.015)+cw,y+chh)).resize((960,576),Image.LANCZOS);a=np.asarray(g,np.float32)/255;yy,xx=np.mgrid[-1:1:576j,-1:1:960j];a=np.clip((a-.5)*1.10+.52,0,1)*(1-.22*np.clip(xx**2+yy**2-.5,0,1))[...,None];scr=figlio(piano("c_s",.1500,.0900,schermo_m("c_m",immagine("cam",a),1.25,.04),.0012),P);scr.location=(.01865,.0265,.0135) if False else (.01865,0,.0140)
        an=emis("anello",(.92,.96,1),2.4);ver=emis("anello_v",(.25,1,.50),3.2)
        for i in range(5): o=figlio(tor("tst",[(.0044,0),(.0052,0),(.0052,.0002),(.0044,.0002),(.0044,0)],ver if i==2 else an,40),P);o.rotation_euler.y=PI/2;o.location=(.0182,(i-2)*.030,-.0505)
        o=figlio(cil("obt",(.0184,0,-.0505),.0022,.0003,ver,24),P);o.rotation_euler.y=PI/2
        # piano sotto: mensola con ciotola di chiavi e ramo
        sol("mens",1.3,.24,.030,.004,.003,noc,asse="z",c=(.415,-.122,1.205));ce=mat("ce0",(.60,.54,.46),.35);tor("vb",[(0,0)]+[(a_,c_) for a_,_,c_ in cur([(.042,0,.001),(.066,0,.028),(.078,0,.072),(.066,0,.118),(.042,0,.148),(.031,0,.168),(.036,0,.186)],40)]+[(.030,.186),(.025,.168),(0,.15)],mat("ce1",(.36,.15,.07),.5),64,(-.165,-.10,1.22));fo=mat("ulivo",(.075,.115,.060),.48);fo.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value=.0;rami("rm",(-.165,-.10,1.385),.30,fo,mat("gambo",(.16,.12,.07),.7),8,.55,.056,4);tor("cio",[(0,.004),(.035,.004),(.040,0),(.045,.004),(.075,.030),(.088,.048),(.085,.049),(.070,.033),(.035,.010),(0,.009)],ce,64,(.03,-.115,1.22));[tubo("an",[(.03+dx+.014*math.cos(a),-.12+.014*math.sin(a)*math.cos(t),1.262+.014*math.sin(a)*math.sin(t)+dz) for a in np.linspace(0,2*PI,28)[:-1]],.0014,ot,chiuso=True) for dx,dz,t in((0,0,1.),(.022,.004,.5))]
        for k in range(3): q=sol("chi",.012,.052,.0022,.003,.0006,ot if k else m["cromo"],asse="z",c=(.01+.03*k,-.105-.012*k,1.262+.004*k),rz=.9*k);q.rotation_euler=(.35,.2*k,.9*k+.4);q=cil("chi_t",(.01+.03*k+.018*math.sin(.9*k+.4),-.105-.012*k-.02,1.266+.004*k),.0115,.0024,ot if k else m["cromo"],28);q.rotation_euler=(.35,.2*k,0)
        # fondo sfocato: lampada, porta a vetri illuminata, pianta, quadro
        pa=mat("paral",(.80,.70,.55),.85,0,0,(1,.60,.29),5.);tor("lt_p",[(.17,1.42),(.171,1.42),(.13,1.68),(.129,1.68),(.169,1.425)],pa,48,(-2.5,1.4,0));tubo("lt_a",[(-2.5,1.4,.0),(-2.5,1.4,1.5)],.011,ot);s.L("lt","POINT",(-2.5,1.4,1.56),22,(1,.62,.32),.05,lucida=False);box("cons",(-4.2,2.2,.42),(.42,1.9,.84),noc);_pianta((-3.5,1.55,0),1.7,ce,mat("fogl",(.030,.085,.035),.42),random.Random(4),24);quadro("quad",(-4.49,2.45,1.62),.80,1.0,(.42,.20,.10),(.05,.13,.14),noc,0,3)
        s.L("k","AREA",(1.7,-1.3,2.45),20,(1,.90,.78),.5,.5,guarda=(0,0,1.45));s.L("rad","SPOT",(.06,-.13,2.72),34,(1,.74,.48),.02,guarda=(.03,.0,1.35),spot=62,blend=.6,lucida=False);s.L("fr","AREA",(-1.0,-1.9,1.7),6,(.72,.84,1),1.,1.4,guarda=(0,0,1.45),lucida=False);s.L("sala","AREA",(-2.0,.8,2.7),26,(1,.80,.58),2.5,2.,guarda=(-2,2,0),lucida=False)
    # ------------------------------------------------ d3 cavo coassiale (scala 10:1, 1 cm = 0,1)
    def coassiale(s):
        S,m=s.S,s.m;mondo(S,A+"/hdri/studio.exr",.22);noc=legno("banco","Wood066",3.4,(.80,.62,.46),1.5,rot=.5,r=.62,coat=0,sat=.80,bump=.05);box("banco",(0,0,-.05),(16,16,.1),noc);gb=mat("guaina",(.70,.69,.66),.40,0,.06);gn=mat("guaina_n",(.018,.018,.019),.42);ram=metallo("rame",(.86,.40,.20),.17);arg=metallo("argento",(.74,.74,.73),.22);fog=metallo("foglio",(.80,.80,.82),.12);nic=metallo("nichel",(.70,.67,.60),.16);die=mat("schiuma",(.80,.80,.77),.62);die.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value=.25;die.node_tree.nodes["Principled BSDF"].inputs["Subsurface Radius"].default_value=(.02,.02,.02)
        RG,RT,RF,RD,RC=.0345,.0272,.0243,.0236,.0052;g=random.Random(2)
        def cavo(n,loc,rz,ry,gu,coda,conn=False,seme=1):
            """asse +X = verso la punta; coda = punti (x,y,z) all'indietro"""
            P=vuoto(n,loc,(0,ry,rz));co=cur([(q[0],q[1],q[2]) for q in coda],80)+[(0,0,0)];figlio(tubo(n+"_g",co,RG,gu),P).data.bevel_resolution=8
            q=figlio(tor(n+"_or",[(RT,-.004),(RG-.003,-.004),(RG,-.007),(RG,-.03)][::-1]+[(RT-.003,-.004)],gu,48),P);q.rotation_euler.y=PI/2;q.location.x=.0035
            if conn: return P
            r=np.random.default_rng(seme);L=.205;T=[]
            for verso in(1,-1):
                for c in range(9):
                    for f in range(6):
                        a0=c*2*PI/9+(f-2.5)*.082+(0 if verso>0 else .35);N=44;fr=f*.35+c+(0 if verso>0 else 1);p1=L*(1+r.uniform(-.05,.04));xs=np.linspace(-.02,p1,N);a=a0+verso*xs*11.5;we=.0012*np.sin(9*(a*1.0-0)+verso*PI/2)
                        sf=np.clip((xs-L*.72)/(L*.28),0,1)**2;R=RT-.0010+we*verso+sf*r.uniform(.004,.030);a=a+sf*r.uniform(-.25,.25);T.append((np.stack([xs,R*np.cos(a),R*np.sin(a)],1),0))
            figlio(tubi(n+"_tr",T,.00105,[arg],6),P)
            x1,x2,x3=.275,.400,.545;q=figlio(tor(n+"_fo",[(0,-.02),(RF,-.02)]+[(RF+.00035*math.sin(k*2.1),-.02+k*(x1+.02)/40) for k in range(1,40)]+[(RF+.0004,x1),(RF-.0010,x1)],fog,64),P);q.rotation_euler.y=PI/2;sp=[(.10+.0008*0+k*(x1-.10)/40,(RF+.0005)*math.cos(k*.16),(RF+.0005)*math.sin(k*.16)) for k in range(41)];figlio(tubo(n+"_sp",sp,.0005,fog),P)
            q=figlio(tor(n+"_di",[(0,.1),(RD,.1),(RD,x2-.002),(RD-.002,x2),(0,x2)],die,64),P);q.rotation_euler.y=PI/2;q=figlio(tor(n+"_ra",[(0,.3),(RC,.3),(RC,x3-.004),(RC-.002,x3),(0,x3+.0005)],ram,40),P);q.rotation_euler.y=PI/2;return P
        def connettore(P):
            """connettore F a compressione: corpo, collare zigrinato, dado esagonale, dielettrico e rame"""
            B=Costr("conn");B.giro([(RG+.001,-.10),(RG+.008,-.10),(RG+.010,-.094),(RG+.010,.02),(RG+.005,.026),(RG+.005,.050),(RG+.012,.056),(RG+.012,.085),(RG+.004,.090),(RG+.004,.105)],nic,72,asse="x");
            for k in range(44): a=k*2*PI/44;B.box((.0,(RG+.0105)*math.cos(a),(RG+.0105)*math.sin(a)),(.024,.0026,.0026),nic,rx=a)
            B.fine_=0;ex=[(.0555*math.cos(k*PI/3+.62),.0555*math.sin(k*PI/3+.62)) for k in range(6)];c0=B
            nn=smussa(ex,.004,3);n=len(nn);c0.facce([(x,a*k,b*k) for x,k in((.105,.94),(.111,1.),(.196,1.),(.202,.94)) for a,b in nn],[(i*n+j,i*n+(j+1)%n,(i+1)*n+(j+1)%n,(i+1)*n+j) for i in range(3) for j in range(n)],nic);c0.facce([(.105,a*.94,b*.94) for a,b in nn],[tuple(range(n))[::-1]],nic)
            c0.facce([(.202,a*.94,b*.94) for a,b in nn]+[(.202,.041*math.cos(2*PI*j/n+.62),.041*math.sin(2*PI*j/n+.62)) for j in range(n)],[(j,(j+1)%n,n+(j+1)%n,n+j) for j in range(n)],nic)
            pr=[(.041,.202)]
            for k in range(9): pr+=[(.038,.199-.009*k),(.041,.1945-.009*k)]
            c0.giro(pr+[(.041,.115),(.027,.115),(.027,.112),(0,.112)],nic,72,asse="x");figlio(c0.fine(),P);q=figlio(tor("cd",[(0,.1),(RD,.1),(RD,.122),(0,.122)],die,48),P);q.rotation_euler.y=PI/2;q=figlio(tor("cr",[(0,.1),(RC,.1),(RC,.243),(RC-.0025,.246),(0,.246)],ram,32),P);q.rotation_euler.y=PI/2
        cavo("c1",(-.03,.02,.078),-.42,-.075,gb,[(-3.2,-1.4,.1965),(-2.2,-.9,.1215),(-1.3,-.35,.054),(-.65,-.06,.004),(-.3,0,-.014)],seme=1)
        P=cavo("c2",(.12,.31,.060),-.16,0,gb,[(-3.4,1.9,-.0255),(-2.2,1.0,-.0255),(-1.2,.25,-.0255),(-.5,.0,-.020),(-.2,0,-.004)],True);connettore(P)
        # matassa dietro, pinza spelacavi sfocata, truciolini di guaina e foglio
        M=vuoto("mat_",(-.62,1.62,0));N=420;figlio(tubo("mt",[((.72+.035*(k%60)/60+.074*((k//60)%3))*math.cos(k*2*PI/60),(.72+.074*((k//60)%3))*math.sin(k*2*PI/60),.036+.066*(k//180)+.010*math.sin(k*.05)) for k in range(N)],RG,gb),M);M2=vuoto("mat2",(1.75,1.95,0));figlio(tubo("mt2",[((.60+.074*((k//60)%3))*math.cos(k*2*PI/60),(.60+.074*((k//60)%3))*math.sin(k*2*PI/60),.036+.066*(k//180)) for k in range(360)],RG,gn),M2)
        ro=mat("manico",(.50,.045,.02),.45);ac=metallo("acc",(.55,.55,.56),.22);Q=vuoto("pinza",(.46,.86,.0),(0,0,.75));[figlio(tubo("mn",cur([(.0,sg*.03,.07),(.35,sg*.10,.07),(.85,sg*.17,.07),(1.5,sg*.14,.07)],40),.060,ro),Q) for sg in(-1,1)];figlio(sol("te1",.42,.20,.07,.05,.01,ac,asse="z",c=(-.12,0,.07)),Q);figlio(cil("pe",(0,0,.115),.055,.03,ac,40),Q)
        r=random.Random(5)
        for k in range(16): a=r.uniform(-.25,.62);b=r.uniform(-.28,.16);tubo("tr_",[(a+.010*math.cos(q)*(1+.2*k%3),b+.010*math.sin(q),.002+.0006*q) for q in np.linspace(0,r.uniform(2,6),14)],.0010,ram if k%4==0 else arg)
        q=tor("anel",[(RT,0),(RG,0),(RG,.055),(RT,.055),(RT,0)],gb,48,(.42,-.20,.0345));q.rotation_euler=(PI/2,0,.6)
        s.L("k","AREA",(-1.5,.2,2.2),46,(1,.88,.74),1.8,1.8,guarda=(.1,0,0));s.L("st","AREA",(1.7,-.7,1.3),16,(.78,.88,1),.25,1.8,guarda=(.1,0,.05));s.L("co","AREA",(.4,2.6,.9),30,(1,.68,.40),1.6,.4,guarda=(.1,0,.05))
def camere(s,b):
    s.svil=dict(Ant.svil,contr=1.30);s.tg=.150 if s.dopo else .118
    if s.dopo and b in 'vl': s.svil.update(sat=1.0)
    if not s.dopo: s.svil.update(sat=1.0,contr=1.18,vign=.28)
    if b=="v": s.cam_((.10,-5.65,1.30),0,33.5,(0,-.030))
    elif b=="l": s.cam_((.10,-5.65,1.30),0,27.5,(0,-.040))
    elif b=="d1": s.tg=.20;s.svil.update(sat=1.16);s.cam_((-1.02,-1.72,.92),lens=40,mirino=(.02,.70,1.30),f=5.6,fuoco=(-.05,.45,1.12))
    elif b=="d2": s.tg=.185;s.cam_((.42,-.50,1.525),lens=44,mirino=(-.065,.0,1.452),f=3.2,fuoco=(.01,-.018,1.5))
    elif b=="d3": s.tg=.17;s.svil.update(bloom=.07);s.cam_((.50,-1.02,.66),lens=55,mirino=(.215,.055,.050),f=1.9,fuoco=(.22,-.07,.08))
if __name__=="__main__":
    V=sys.argv[1:] if not sys.argv[1:2]==["--"] else sys.argv[2:]
    if "paesaggio" in V or not os.path.exists(PNG): paesaggio();V=[v for v in V if v!="paesaggio"]
    if V: lavora("antennisti",Ant,camere,1.6,14.,V)
