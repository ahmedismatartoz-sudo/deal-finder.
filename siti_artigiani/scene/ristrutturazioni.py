"""ristrutturazioni · grezzo (prima) e cucina finita (dopo), stessa inquadratura + 3 dettagli.
./blender.sh $PWD/rip/ristrutturazioni.py prima,dopo,prima_l,dopo_l,prof,prof_l,d1,d2,d3 [scala=1] [campioni=30]
Tiene gli .exr in resa/ris_*.exr: SOLO=1 rifa' soltanto lo sviluppo (niente resa). Scala <1 scrive in prove/."""
import sys,os
Q="/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d";ARG=sys.argv[1:];sys.argv=[sys.argv[0],Q+"/src"];sys.path[:0]=[Q+"/src",Q+"/rip"]
from am_casa import *
X0,X1,Y0,Y1,H,H2=-3.8,3.9,-2.7,2.7,2.95,2.82
BU={"y0":[(-3.1,-1.1,0,2.4),(-.3,2.1,0,2.4)]}
# ------------------------------------------------------------ attrezzi
def fbm(U,V,sc,seed,ott=4):
    r=np.random.default_rng(seed);G=r.random((64,64));o=0;k=1.;t=0
    for i in range(ott):
        x=U*sc*2**i+i*7.3;y=V*sc*2**i+i*3.1;a=np.floor(x).astype(int);b=np.floor(y).astype(int);f=x-a;g=y-b;f=f*f*(3-2*f);g=g*g*(3-2*g);q=lambda i_,j_:G[i_%64,j_%64]
        o=o+k*((q(a,b)*(1-f)+q(a+1,b)*f)*(1-g)+(q(a,b+1)*(1-f)+q(a+1,b+1)*f)*g);t+=k;k*=.5
    return o/t
def ss(x,a,b): x=np.clip((x-a)/(b-a),0,1);return x*x*(3-2*x)
def manto(n,o,u,v,nn,w,h,st,f,m,via=()):
    """superficie a rilievo: f(U,V) = metri fuori dal piano; via = rettangoli tolti (u0,u1,v0,v1)"""
    nu,nv=int(w/st)+1,int(h/st)+1;U,V_=np.meshgrid(np.linspace(0,w,nu),np.linspace(0,h,nv),indexing="ij");D=f(U,V_);o,u,v,nn=[np.array(q,float) for q in(o,u,v,nn)]
    P=(o+U[...,None]*u+V_[...,None]*v+D[...,None]*nn).reshape(-1,3);i,j=np.meshgrid(np.arange(nu-1),np.arange(nv-1),indexing="ij");i,j=i.ravel(),j.ravel();cu,cv=(i+.5)*w/(nu-1),(j+.5)*h/(nv-1);k=np.ones(len(i),bool)
    for a,b,c,d in via: k&=~((cu>a)&(cu<b)&(cv>c)&(cv<d))
    i,j=i[k],j[k];F=np.stack([i*nv+j,(i+1)*nv+j,(i+1)*nv+j+1,i*nv+j+1],1)
    if np.dot(np.cross(u,v),nn)<0: F=F[:,::-1]
    return mesh_np(n,P,F,m,liscio=True)
def uvr(t):
    x=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(t.nodes.new("ShaderNodeTexCoord").outputs["UV"],x.inputs[0]);return x.outputs[0],x.outputs[1]
def rov(n,c1=(.36,.215,.115),c2=(.56,.38,.225),asse=(1.3,26,26),rot=0,r=.42,var=.35,coat=0):
    """rovere: fibra allungata, ogni tavola (numero a caso nell'UV) con la sua vena e il suo tono"""
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];a,b_=uvr(t);m1=t.nodes.new("ShaderNodeMapping");m1.inputs["Rotation"].default_value[2]=rot;t.links.new(g,m1.inputs[0]);c=t.nodes.new("ShaderNodeCombineXYZ");[t.links.new(_mat(t,"MULTIPLY",k,q),c.inputs[i]) for i,(k,q) in enumerate(((a,17.),(b_,23.),(a,31.)))]
    ad=t.nodes.new("ShaderNodeVectorMath");t.links.new(m1.outputs[0],ad.inputs[0]);t.links.new(c.outputs[0],ad.inputs[1]);m2=t.nodes.new("ShaderNodeMapping");m2.inputs["Scale"].default_value=asse;t.links.new(ad.outputs[0],m2.inputs[0]);v=m2.outputs[0]
    f=rumore(t,1.,4,.62,v).outputs[0];p_=rumore(t,5.,2,.6,v).outputs[0];l=rumore(t,.22,2,.5,v).outputs[0];k=_mat(t,"MULTIPLY_ADD",f,.60,_mat(t,"MULTIPLY_ADD",l,.55,_mat(t,"MULTIPLY",p_,.22)))
    col=rampa(t,k,[(.50,c1),(.86,c2)]).outputs[0];to=_mat(t,"MULTIPLY_ADD",a,var,1-var/2);cc=t.nodes.new("ShaderNodeCombineColor");[t.links.new(q,cc.inputs[i]) for i,q in enumerate((to,_mat(t,"MULTIPLY_ADD",to,.94,.05),_mat(t,"MULTIPLY_ADD",to,.86,.12)))]
    t.links.new(_mix(t,"MULTIPLY",1.,col,cc.outputs[0]),b.inputs["Base Color"]);t.links.new(_mat(t,"MULTIPLY_ADD",p_,.16,r-.08),b.inputs["Roughness"]);b.inputs["Coat Weight"].default_value=coat
    bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.25;bu.inputs["Distance"].default_value=.0012;t.links.new(k,bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def laterizio(n="later"):
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];a,b_=uvr(t);col=rampa(t,a,[(0.,(.27,.095,.052)),(.35,(.41,.160,.085)),(.7,(.49,.215,.122)),(1.,(.56,.31,.20))]).outputs[0]
    f=rumore(t,16,4,.65,g).outputs[0];col=_mix(t,"MULTIPLY",1.,col,rampa(t,f,[(.3,.66),(.7,1.12)]).outputs[0]);d=rampa(t,rumore(t,4.5,4,.65,g).outputs[0],[(.46,0.),(.76,.80)]).outputs[0];col=_mix(t,"MIX",d,col,(.50,.45,.39));t.links.new(col,b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.93;b.inputs["Specular IOR Level"].default_value=.2
    x=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g,x.inputs[0]);w=_mat(t,"PINGPONG",x.outputs[2],.0095);w=_mat(t,"MULTIPLY",_mat(t,"MINIMUM",w,.0035),260.);h=_mat(t,"MULTIPLY_ADD",f,.7,w);bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.75;bu.inputs["Distance"].default_value=.0035;t.links.new(h,bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def malta(n,col=(.36,.335,.30),sc=40,bu_=.7,macchie=.35):
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];f=rumore(t,sc,4,.7,g).outputs[0];l=rumore(t,1.7,4,.6,g).outputs[0];c=rampa(t,f,[(.3,tuple(k*.78 for k in col)),(.7,tuple(k*1.15 for k in col))]).outputs[0];t.links.new(_mix(t,"MULTIPLY",1.,c,rampa(t,l,[(.35,1-macchie),(.65,1.)]).outputs[0]),b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.92;b.inputs["Specular IOR Level"].default_value=.25
    bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=bu_;bu.inputs["Distance"].default_value=.004;t.links.new(f,bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def mattoni(n,o,u,nn,w,h,via,m,seme=0,L=.25,A=.125,g=.011,sp=.07,cima=None):
    """muro di laterizi VERI uno per uno (via = tracce e finestre); cima(u)->quota massima"""
    r=random.Random(seme);o,u,nn=Vector(o),Vector(u),Vector(nn);rz=math.atan2(u.y,u.x);B=Costr(n)
    for k in range(int(h/A)+1):
        z0=k*A+g/2;z1=min(h,(k+1)*A-g/2);x=-(k%2)*L/2+r.uniform(-.01,.01)
        if z1-z0<.02: continue
        while x<w:
            pz=[(max(0,x+g/2),min(w,x+L-g/2))];x+=L
            for a,b,c,d in via:
                if z1>c+.02 and z0<d-.02:
                    q=[]
                    for s,e in pz:
                        if e<=a or s>=b: q.append((s,e));continue
                        if s<a: q.append((s,a-r.uniform(0,.022)*(b-a<.4)))
                        if e>b: q.append((b+r.uniform(0,.022)*(b-a<.4),e))
                    pz=q
            for s,e in pz:
                if e-s<.025 or (cima and z1>cima((s+e)/2)+r.uniform(-.05,.05)): continue
                c=o+u*(s+e)/2+Vector((0,0,(z0+z1)/2))+nn*(r.uniform(-.003,.003)-sp/2);i=len(B.uv);B.box(tuple(c),(e-s,sp,z1-z0),m,rz+r.uniform(-.006,.006),0 if cima is None else r.uniform(-.008,.008));B.uv[i:]=[(r.random(),r.random())]*(len(B.uv)-i)
    q=B.fine();b=q.modifiers.new("b","BEVEL");b.width=.0035;b.segments=2;return q
def corrug(n,P,r,m,passo=.0085,k=26,seg=10):
    """tubo corrugato: anelli veri lungo una curva"""
    P=np.array(cur(P,max(20,len(P)*k)));d=np.r_[0,np.cumsum(np.linalg.norm(np.diff(P,axis=0),axis=1))];N=int(d[-1]/passo*2);s=np.linspace(0,d[-1],N);C=np.stack([np.interp(s,d,P[:,i]) for i in range(3)],1);T=np.gradient(C,axis=0);T/=np.linalg.norm(T,axis=1)[:,None]+1e-9
    a=np.array([.31,.52,.79]);U=np.cross(T,a);U/=np.linalg.norm(U,axis=1)[:,None]+1e-9;W=np.cross(T,U);R=r*(1-.16*(np.arange(N)%2));an=np.arange(seg)*2*PI/seg;V=(C[:,None]+R[:,None,None]*(U[:,None]*np.cos(an)[None,:,None]+W[:,None]*np.sin(an)[None,:,None])).reshape(-1,3);i,j=np.meshgrid(np.arange(N-1),np.arange(seg),indexing="ij");i,j=i.ravel(),j.ravel();k_=(j+1)%seg
    return mesh_np(n,V,np.stack([i*seg+j,i*seg+k_,(i+1)*seg+k_,(i+1)*seg+j],1),m,liscio=True)
def fuori(S,forza,basso,alto,verde=1.):
    c=Cielo(S,basso,alto,forza);S.world.cycles.sampling_method="AUTOMATIC";box("terr",(0,-5.0,-.06),(26,4.6,.08),pbr("terrazza","PavingStones128",2.6,(1,.95,.88),r=.7,mult=1.1));box("prato",(0,-22,-.10),(80,30,.08),pbr("prato_m","Prato",2.,(1,1,.9),r=.9,mult=.9*verde))
    from mondo import siepe
    o=link(siepe("siepe_",28,1.5,.8,foglia_m("si_f",(.035,.075,.020),(.10,.17,.045)),900,.09,3));o.rotation_euler.z=PI/2;o.location=(-6,-8.6,-.1);mc=mat("cort_",(.12,.085,.06),.9);O=[o]
    for i,(x,y,h_) in enumerate(((-10.2,-11,6.2),(-15.5,-13,7.5),(-6,-13,7),(-1.0,-12,6.4))):
        a,b=albero(f"alb{i}",h_,mc,foglia_m(f"alb_f{i}",(.045,.085,.020),(.13,.20,.05)),i+2,"tiglio",16000,.16)
        for q in(a,b): link(q);q.location=(x,y,-.1);O.append(q)
    for q in O: q.visible_shadow=False
    return c
def avvia(w,h,sp):
    S=reset();cicli(S,w,h,sp,blur=False);c=S.cycles;c.use_light_tree=True;c.adaptive_threshold=.05;c.diffuse_bounces=3;c.max_bounces=6;c.transmission_bounces=6;c.transparent_max_bounces=12;c.sample_clamp_indirect=4;S.render.use_persistent_data=False
    k=bpy.data.cameras.new("c");cam=link(bpy.data.objects.new("c",k));S.camera=cam;k.clip_start=.01;k.clip_end=900;k.dof.aperture_blades=8;return S,cam
def area(n,c,e,col,a,b,g,lucida=False): o=luce(n,"AREA",c,e,col,a,b,guarda=g);o.visible_camera=False;o.visible_glossy=lucida;return o
def cam_larga(cam,oriz):
    if oriz: mira(cam,(3.55,1.35,1.36),(-3.8,-.50,1.36),20.5);cam.data.shift_y=-.02
    else: mira(cam,(3.45,1.25,1.36),(-3.8,-.17,1.36),22.5);cam.data.shift_y=-.075
# ------------------------------------------------------------ PRIMA: il grezzo
def prima(S,cam):
    fuori(S,1.0,(.62,.68,.74),(.42,.54,.70),.8);la=laterizio();ma=malta("malta_");rin=malta("rinzaffo",(.40,.385,.36),22,.9,.30);cls=pbr("cls","Concrete036",2.2,(.92,.90,.86),r=.88,bump=.35,mult=.95);mas=malta("massetto",(.44,.425,.395),70,.45,.32);sc=mat("arancio",(.72,.17,.02),.45)
    stanza("guscio",X0-.055,X1,Y0-.055,Y1+.055,H,BU,ma,ma,.36)
    blu,ver,ner,gri,ros,bl2=[mat(n_,c,.42) for n_,c in(("cb",(.03,.13,.50)),("cv",(.04,.32,.10)),("cn",(.018,.018,.02)),("cg",(.42,.43,.44)),("cr",(.55,.03,.02)),("cb2",(.02,.10,.42)))]
    # pareti: tracce, mattoni, malta, rinzaffo a chiazze
    tx=[(1.10,1.24,0,1.06),(3.22,3.32,1.10,3),(2.0,3.25,1.10,1.20),(.45,.54,1.55,3)];ty=[(2.35,2.45,.34,3),(4.5,4.6,1.1,3),(2.4,4.55,1.36,1.45)];wy=[(a-X0,b-X0,c,d) for a,b,c,d in BU["y0"]]
    for n_,o,u,nn,w,via,ch,sg,soglia in(("mx0",(X0,Y0,0),(0,1,0),(1,0,0),Y1-Y0,tx,1,1,.60),("my1",(X0,Y1,0),(1,0,0),(0,-1,0),X1-X0,ty,-1,2,.40),("my0",(X0,Y0,0),(1,0,0),(0,1,0),X1-X0,wy,1,3,.50)):
        mattoni(n_,o,u,nn,w,H,via,la,sg);manto(n_+"_m",o,u,(0,0,1),nn,w,H,.018,lambda U,V,s_=sg:-.0085+.012*(fbm(U,V,9,s_)-.45)+.010*ss(fbm(U,V,2.2,s_+9),.55,.75),ma,via)
        manto(n_+"_r",o,u,(0,0,1),nn,w,H,.020,lambda U,V,s_=sg,q=soglia:-.022+.034*ss(fbm(U,V,.85,s_+20,5)-.10*ss(V,2.0,2.9)+.05*ss(V,.9,.2),q,q+.05)+.004*(fbm(U,V,7,s_+3)-.5),rin,[(a-.03,b+.03,c-.03,d+.03) for a,b,c,d in via])
    B=Costr("archit");[B.box(((a+b)/2,Y0-.12,2.52),(b-a+.5,.27,.24),cls) for a,b,_,_ in BU["y0"]];B.fine()
    # solaio a travetti e pignatte
    r=random.Random(4);B=Costr("pign");y=Y0+.06
    while y<Y1:
        B.box(((X0+X1)/2,y,H-.035),(X1-X0,.115,.09),cls);x=X0
        while x<X1: i=len(B.uv);B.box((x+.125,y+.25,H-.03+r.uniform(-.004,.004)),(.243,.375,.06),la);B.uv[i:]=[(r.random(),r.random())]*(len(B.uv)-i);x+=.25
        y+=.5
    q=B.fine();b=q.modifiers.new("b","BEVEL");b.width=.004;b.segments=2
    B=Costr('zocc');B.box((X0-.03,0,-.05),(.05,Y1-Y0+.3,.16),ma);[B.box(((X0+X1)/2,s_*(Y1+.03),-.05),(X1-X0,.05,.14),ma) for s_ in(-1,1)];B.fine()
    # massetto davanti, soletta con i tubi dietro
    box("soletta",((X0+X1)/2,0,-.075),(X1-X0,Y1-Y0+.1,.05),cls);manto("massetto_",(X0,Y0-.05,0),(1,0,0),(0,1,0),(0,0,1),X1-X0,Y1-Y0+.1,.022,lambda U,V:-.055+.055*ss(U+1.0*(fbm(U,V,1.1,31)-.5)-.35*np.sin(V*1.1),3.05,3.22)+.004*(fbm(U,V,5,8)-.5),mas)
    F=X0
    for i,(y0,y1,m,rr) in enumerate(((-1.62,-1.40,ros,.014),(-1.56,-1.47,bl2,.014),(-1.50,-1.53,ros,.014),(-1.44,-1.35,gri,.012),(-.20,.52,ver,.0125),(-.12,.56,blu,.0125),(-.05,.60,ner,.0125),(.05,.55,blu,.0125))):
        yy=Y0+1.17+(i-1.5)*.027 if i<4 else Y0+3.27+(i-5.5)*.022;z=.78+.06*(i%3) if i<4 else 1.16
        corrug(f"cor{i}",[(F+3.3,y0-.5,-.10),(F+2.2,y0-.25+.05*math.sin(i*2),-.036),(F+1.1,y0+.12*math.sin(i),-.036),(F+.35,yy+.03*(i%2),-.034),(F+.03,yy,.05),(F-.012,yy,.35),(F-.012,yy,z)]+([(F+.10,yy,z+.03)] if i<4 else []),rr,m)
    for i,(y_,m) in enumerate(((3.235,ver),(3.262,blu),(3.288,ner),(3.310,blu))): corrug(f"cs{i}",[(F-.010,Y0+y_,1.18),(F-.012,Y0+y_+.006,2.0),(F-.010,Y0+y_,2.86),(F+.06,Y0+y_-.02,2.84),(F+.5,Y0+y_-.10-.05*i,2.70-.05*i),(F+.95,Y0+y_-.2+.04*i,2.86)],.0125,m)
    for i,m in enumerate((blu,ner,ver)): corrug(f"co{i}",[(F-.014,Y0+2.05,1.128+.026*i),(F-.012,Y0+2.6,1.13+.026*i),(F-.012,Y0+3.2,1.128+.026*i)],.012,m);corrug(f"cd{i}",[(X0+2.375+.025*i,Y1+.012,.42),(X0+2.375+.025*i,Y1+.014,1.6),(X0+2.38+.025*i,Y1+.012,2.86),(X0+2.40+.03*i,Y1-.10,2.78),(X0+2.55+.1*i,Y1-.5,2.55-.13*i),(X0+2.65+.1*i,Y1-.62,2.05-.2*i)],.0125,m);corrug(f"ce{i}",[(X0+2.45,Y1+.012,1.38+.025*i),(X0+3.5,Y1+.014,1.385+.025*i),(X0+4.52,Y1+.012,1.38+.025*i)],.0115,m)
    pv=mat("pvc",(.50,.17,.045),.35);tubo("scarico",[(F-.01,Y0+1.17,.0),(F+.02,Y0+1.17,.42),(F+.10,Y0+1.17,.44)],.026,pv);tubo("scarico2",cur([(F+.15,.0+Y0+1.0,-.03),(F+1.3,Y0+.9,-.028),(F+2.6,Y0+.6,-.028)],20),.05,pv)
    def scat(c,nn,w=.125,h=.085):
        n_=Vector(nn);t_=Vector((-n_.y,n_.x,0));B=Costr("scat");rz=math.atan2(t_.y,t_.x);c=Vector(c);B.box(tuple(c-n_*.035),(w,.004,h),sc,rz);[B.box(tuple(c+t_*s_*w/2-n_*.012),(.005,.05,h),sc,rz) for s_ in(-1,1)];[B.box(tuple(c+Vector((0,0,s_*h/2))-n_*.012),(w,.05,.005),sc,rz) for s_ in(-1,1)];B.fine()
        for i,m in enumerate((blu,ner,ros,gri)): p0=c-n_*.03+t_*(i-1.5)*.018;tubo("filo",cur([tuple(p0),tuple(p0+n_*.06+Vector((0,0,-.01))),tuple(p0+n_*.09+t_*.02*(i-1)+Vector((0,0,-.05-.012*i))),tuple(p0+n_*.075+t_*.03*(i-1)+Vector((0,0,-.10)))],14),.0018,m)
    [scat((X0,Y0+y_,z_),(1,0,0)) for y_,z_ in((1.98,1.15),(3.27,1.13),(2.6,1.15),(.495,1.52))];[scat((X0+x_,Y1,z_),(0,-1,0)) for x_,z_ in((2.4,.36),(4.55,1.12),(4.55,1.40))]
    # tramezzo in demolizione, macerie
    mattoni("tramezzo",(-1.72,Y1,0),(0,-1,0),(1,0,0),1.75,H,[],la,8,sp=.10,cima=lambda u:2.95-1.78*max(0,u-.12)**.8+.22*math.sin(u*9));r=random.Random(12);B=Costr("macerie");C=[]
    for i in range(210):
        d=abs(r.gauss(0,.40));a=r.uniform(0,6.28);x=-1.38+d*math.cos(a)*.75;y=1.35+d*math.sin(a)*1.1;hh=max(0,.30*(1-d/.62));s=r.uniform(.03,.13) if r.random()<.75 else .22;i_=len(B.uv);B.box((x,y,.02+hh*r.uniform(.4,1.)+s*.15),(s,s*r.uniform(.5,.9),min(.09,s*.6)),la if r.random()<.72 else ma,r.uniform(0,3),r.uniform(-.6,.6),r.uniform(-.5,.5));B.uv[i_:]=[(r.random(),r.random())]*(len(B.uv)-i_)
    q=B.fine();b=q.modifiers.new("b","BEVEL");b.width=.004;b.segments=1
    # puntelli
    gia=mat("giallo_p",(.62,.33,.02),.5,.2);zin=metallo("zinco",(.50,.51,.52),.42);rug=pbr("ruggine","Rust002",.6,(.9,.7,.6),r=.75)
    for x,y in((-2.55,-.75),(-2.55,.55)): B=Costr("punt");B.cil((x,y,0),(x,y,1.65),.030,rug,20);B.cil((x,y,1.55),(x,y,H-.21),.023,zin,20);B.cil((x,y,1.52),(x,y,1.68),.040,gia,20);B.cil((x-.09,y-.02,1.60),(x+.09,y+.02,1.60),.008,zin,10);B.box((x,y,.004),(.14,.14,.008),rug);B.box((x,y,H-.205),(.14,.14,.008),rug);B.fine()
    leg=rov("abete",(.40,.27,.14),(.62,.46,.27),(26,1.3,26),r=.75);box("trave_l",(-2.55,-.1,H-.14),(.16,2.6,.12),leg,.004)
    # bancale di mattoni a destra, sacchi, mastello, secchio, scala
    def banc(cx,cy,rz=0):
        P=vuoto("banc",(cx,cy,0),(0,0,rz));B=Costr("bancale");[B.box((0,-.36+.18*i,.128),(1.0,.11,.02),leg) for i in range(5)];[B.box((a,b_,.06),(.12,.10,.09),leg) for a in(-.42,0,.42) for b_ in(-.34,0,.34)];[B.box((0,b_,.010),(1.0,.10,.02),leg) for b_ in(-.34,0,.34)];figlio(B.fine(),P);return P
    P=banc(.55,1.95,.10);B=Costr("pila_m");r=random.Random(3)
    for k in range(5):
        for i in range(4):
            for j in range(5):
                if k==4 and (i+j*2)%5>2 or k==3 and i==0 and j<2: continue
                i_=len(B.uv);B.box((-.375+.25*i+r.uniform(-.006,.006),-.30+.15*j+r.uniform(-.004,.004),.205+.127*k),(.243,.142,.122),la,r.uniform(-.03,.03));B.uv[i_:]=[(r.random(),r.random())]*(len(B.uv)-i_)
    q=figlio(B.fine(),P);b=q.modifiers.new("b","BEVEL");b.width=.004;b.segments=2
    ca=malta("carta_s",(.52,.47,.39),6,.25,.15);cb=mat("fascia_s",(.05,.16,.24),.7);[cuscino(f"sacco{i}",(-.42+.03*(i%2),-1.95+.03*i%.05,.075+.125*i),.62,.42,.15,(0,0,.12*(-1)**i),ca) for i in range(3)];cuscino("sacco9",(.18,-2.10,.075),.60,.42,.15,(0,0,-.5),ca)
    nr=mat("mastello",(.022,.022,.024),.6);tor("mastello_",[(0,.012),(.235,.012),(.24,0),(.245,.0),(.30,.29),(.318,.292),(.318,.300),(.294,.300),(.240,.018),(0,.018)],nr,56,(1.12,-.10,0));im=manto("impasto",(.84,-.38,.215),(1,0,0),(0,1,0),(0,0,1),.56,.56,.014,lambda U,V:.05*fbm(U,V,5,4)-1.6*np.clip(np.hypot(U-.28,V-.28)-.262,0,.09),malta("bagnata",(.23,.22,.205),45,.6))
    for v in im.data.vertices:
        q=math.hypot(v.co.x-1.12,v.co.y+.10);k=min(1,.268/max(q,1e-6));v.co.x=1.12+(v.co.x-1.12)*k;v.co.y=-.10+(v.co.y+.10)*k;v.co.z=max(v.co.z,.205)
    # cazzuola infilata, frattazzo
    B=Costr("cazz");B.facce([(0,-.055,0),(0,.055,0),(.20,.012,0),(.20,-.012,0),(0,-.055,.002),(0,.055,.002),(.20,.012,.002),(.20,-.012,.002)],[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],zin);B.tubo([(.0,0,.002),(-.045,0,.012),(-.055,0,.05),(-.085,0,.055)],.005,zin,10);B.cil((-.08,0,.055),(-.20,0,.060),.015,leg,14,.013);q=B.fine();q.location=(1.17,.02,.30);q.rotation_euler=(.5,.55,2.5)
    bs=mat("secchio",(.60,.60,.57),.5);tor("secchio_",[(0,.0),(.115,0),(.120,.005),(.150,.29),(.158,.292),(.158,.300),(.145,.300),(.115,.01),(0,.008)],bs,48,(.62,.62,0));tubo("manico",cur([(.62,.47,.28),(.70,.50,.18),(.77,.62,.13),(.70,.74,.18),(.62,.77,.28)],20),.003,zin)
    al=metallo("alluminio",(.60,.61,.62),.32);B=Costr("scala");[B.box((.21*s_,0,1.35),(.026,.066,2.7),al) for s_ in(-1,1)];[B.box((0,0,.28+.28*i),(.40,.034,.030),al) for i in range(9)];q=B.fine();q.location=(-.62,2.02,0);q.rotation_euler=(-.235,0,.03)
    # faro da cantiere e lampadina
    B=Costr("faro");c=(-.35,-1.35);
    for i in range(3): a=i*2.09+.4;B.cil((c[0],c[1],.55),(c[0]+.38*math.cos(a),c[1]+.38*math.sin(a),.005),.011,ner,10)
    B.cil((c[0],c[1],.5),(c[0],c[1],1.45),.012,ner,12);B.box((c[0],c[1],1.55),(.07,.26,.19),gia,-.25);B.fine();fa=emis("faro_e",(1,.80,.52),16);box("faro_v",(c[0]-.040,c[1]+.010,1.55),(.004,.20,.13),fa,rz=-.25)
    luce("faro_l","SPOT",(c[0]-.07,c[1]+.02,1.55),150,(1,.72,.42),.08,guarda=(-3.8,.9,1.25),spot=120,blend=.8);tubo("filo_l",cur([(.0,.55,H-.08),(.01,.56,2.6),(0,.55,2.28)],10),.004,ner);sfera("bulbo_",(0,.55,2.20),.032,emis("bulbo_e",(1,.72,.40),22),20);cil("portal",(0,.55,2.255),.018,.06,ner,20);luce("lampadina","POINT",(0,.55,2.20),38,(1,.68,.38),.035).visible_camera=False
    # telo di plastica sulla finestra di fondo
    tl=lino_tenda("telo",(.80,.84,.86),.75);[tenda(f"telo{i}",l_,2.45,tl,p_,.018,(x_,Y0-.20,.0),PI/2,i) for i,(x_,l_,p_) in enumerate(((-2.72,.80,3),))];r=random.Random(7);B=Costr("sassi");[B.box((r.uniform(-1.5,3.4),r.uniform(-2.4,2.4),.005),(s_:=r.uniform(.006,.030),s_*.8,s_*.5),la if r.random()<.4 else ma,r.random()*3,r.random(),r.random()) for _ in range(420)];B.fine()
    box("tavola",(1.75,1.55,.018),(1.7,.20,.035),leg,.003,rz=.35)
    sole("sole",(.38,1,-.52),3.2,(1,.86,.68),1.2);area("fA",(-2.1,Y0+.05,1.3),70,(.80,.90,1),1.9,2.2,(-1.8,2,.9));area("fB",(.9,Y0+.05,1.3),95,(.80,.90,1),2.3,2.2,(.6,2,.9));area("riemp",(3.6,.4,2.3),34,(.88,.93,1),2.,1.4,(-1,0,1))
# ------------------------------------------------------------ DOPO: cucina finita
def dopo(S,cam):
    fuori(S,1.25,(1.,.90,.76),(.45,.64,.95),1.15);mu=intonaco("parete",(.80,.765,.70),3,.85,.04,.03);so=intonaco("soff",(.84,.83,.80),3,.9,.02,.02);ne=mat("nero_op",(.018,.018,.019),.42);ot=metallo("ottone_",(.72,.50,.24),.22);mar=marmo("calacatta",(.80,.775,.735),(.36,.29,.21),.85,.12,.75,.94);cre=mat("crema",(.60,.555,.475),.38);sal=mat("salvia_o",(.105,.125,.092),.40)
    rv=rov("rovere_v",asse=(26,26,1.2));ro=rov("rovere_o",asse=(26,1.2,26));rx=rov("rovere_x",asse=(1.2,26,26));cer=mat("cer_o",(.74,.71,.66),.22,0,.4);vt=vetro("vetro_i",(.98,1,1),0)
    stanza("stanza",X0,X1,Y0,Y1,H2,BU,mu,so,.34)
    # pavimento: spina ungherese vera, tavola per tavola
    A_=rov("sp_a",(.33,.20,.105),(.55,.375,.225),(1.3,24,24),-PI/4,.34,.42,.05);B_=rov("sp_b",(.33,.20,.105),(.55,.375,.225),(1.3,24,24),PI/4,.34,.42,.05);q=spina("spina",X0,X1,Y0-.3,Y1,A_,B_,.10,6);u=q.data.uv_layers.active.data;n=len(u)//4;v=np.random.default_rng(3).random((n,2)).repeat(4,0).astype(np.float32);u.foreach_set("uv",v.ravel());box("sotto",((X0+X1)/2,0,-.03),(X1-X0,Y1-Y0+.8,.05),mat("fuga_p",(.06,.035,.02),.8))
    B=Costr("batti");B.box(((X0+X1)/2,Y1-.007,.05),(X1-X0,.014,.10),so);[B.box(((a+b)/2,Y0+.007,.05),(b-a,.014,.10),so) for a,b in((X0,-3.1),(-1.1,-.3),(2.1,X1))];B.fine()
    for a,b,_,z in BU["y0"]: infisso("inf",(a,Y0,0),(1,0,0),b-a,z,2,ne,vt,(0,1,0),.045,.06,arretra=.16)
    li=lino_tenda("lino",(.80,.76,.68),.55);[tenda(f"ten{i}",l_,H2-.03,li,p_,.040,(x_,Y0+.13,.015),PI/2,i) for i,(x_,l_,p_) in enumerate(((-3.36,.62,7),(-.72,.80,9),(2.45,.75,8)))];tubo("binario",[(X0+.05,Y0+.13,H2-.012),(X1,Y0+.13,H2-.012)],.010,ne)
    # fondo: basi crema, alzata di marmo, mensola di rovere, cappa in muratura, colonne di rovere col forno
    B=Costr("basi");B.box((X0+.27,(-2.45+.92)/2,.05),(.50,3.37,.10),ne);B.box((X0+.29,(-2.45+.92)/2,.47),(.56,3.37,.76),ne);x=X0+.585
    ys=np.linspace(-2.45,.92,6)
    for i in range(5):
        for c,d in(((.105,.48),(.486,.835)) if i in(1,3) else ((.105,.835),)): B.box((x,(ys[i]+ys[i+1])/2,(c+d)/2),(.022,ys[i+1]-ys[i]-.005,d-c),sal)
    q=B.fine();b=q.modifiers.new("b","BEVEL");b.width=.0015;b.segments=2
    sol("piano_f",.64,3.40,.035,.004,.003,mar,asse="z",c=(X0+.32,-.765,.902));box("alzata",(X0+.010,-.765,1.26),(.020,3.40,.68),mar);sol("mensola",.26,1.42,.045,.004,.003,ro,asse="z",c=(X0+.14,-1.74,1.63));sol("mens2",.26,.98,.045,.004,.003,ro,asse="z",c=(X0+.14,.42,1.63))
    box("cappa_m",(X0+.22,-.55,2.22),(.44,.92,1.22),mu,.012);box("cappa_f",(X0+.22,-.55,1.618),(.40,.86,.012),ne);sol("induz",.50,.76,.006,.012,.002,mat("vetro_n",(.008,.008,.009),.06,0,1),asse="z",c=(X0+.32,-.55,.922))
    B=Costr("colonne");yy=(.94,1.53,2.12,2.69)
    for i in range(3):
        a,b_=yy[i]+.002,yy[i+1]-.002
        for c,d in(((.10,.745),(1.98,2.55)) if i==0 else ((.10,2.55),)): k=len(B.uv);B.box((X0+.605,(a+b_)/2,(c+d)/2),(.022,b_-a,d-c),rv);B.uv[k:]=[(.2+.3*i,.1+.37*i+c*.1)]*(len(B.uv)-k)
    B.box((X0+.30,1.815,1.33),(.585,1.75,2.46),ne);B.box((X0+.30,1.815,2.69),(.60,1.75,.26),mu);B.box((X0+.27,1.815,.05),(.5,1.75,.10),ne);B.fine()
    vn=bpy.data.materials["vetro_n"];
    for z,h_ in((1.055,.60),(1.67,.60)): sol("forno",.575,h_-.012,.022,.004,.003,vn,c=(X0+.606,1.235,z));tubo("man",[(X0+.655,.99,z+h_/2-.085),(X0+.655,1.48,z+h_/2-.085)],.007,ot);[tubo("man_",[(X0+.61,y,z+h_/2-.085),(X0+.655,y,z+h_/2-.085)],.005,ot) for y in(1.02,1.45)]
    tubo("man_c",[(X0+.645,2.085,.95),(X0+.645,2.085,1.75)],.007,ot);tubo("man_c",[(X0+.645,2.155,.95),(X0+.645,2.155,1.75)],.007,ot)
    led=emis("led",(1,.72,.42),14);box("led1",(X0+.03,-1.74,1.604),(.012,1.36,.005),led);box("led2",(X0+.03,.42,1.604),(.012,.94,.005),led);area("led_a",(X0+.12,-1.74,1.595),11,(1,.74,.46),.12,1.3,(X0+.10,-1.74,.9));area("led_b",(X0+.12,.42,1.595),8,(1,.74,.46),.12,.9,(X0+.10,.42,.9));area("led_c",(X0+.25,-.55,1.60),6,(1,.80,.55),.3,.6,(X0+.3,-.55,.9))
    # stoviglie sulle mensole e sul piano
    tq=[cer,mat("terra_o",(.42,.19,.095),.6),mat("grigio_c",(.26,.25,.235),.5),mat("verde_c",(.13,.17,.11),.3,0,.4)];r=random.Random(6)
    for i,y in enumerate((-2.34,-2.18,-1.98,-1.76,-1.56,-1.36,-1.14,.10,.28,.50,.70,.84)):
        k=i%4;m=tq[(i*3+1)%4];z=1.6535;xx=X0+.15
        if k==0: [tor("pila",[(0,j*.013),(.05,j*.013),(.082,j*.013+.011),(.080,j*.013+.012),(0,j*.013+.004)],cer,40,(xx,y,z)) for j in range(6)]
        elif k==1: tor("vaso_",[(0,0),(.045,0),(.062,.04),(.058,.10),(.030,.155),(.028,.20),(.034,.215),(.028,.215),(.022,.19),(0,.15)],m,44,(xx,y,z))
        elif k==2: [tor("cio",[(0,j*.03),(.03,j*.03),(.062,j*.03+.045),(.059,j*.03+.045),(.03,j*.03+.006),(0,j*.03+.005)],m,40,(xx,y,z)) for j in range(3)]
        else: tor("bric",[(0,0),(.042,0),(.048,.05),(.040,.13),(.044,.16),(.040,.16),(.036,.13),(0,.12)],m,40,(xx,y,z))
    gambi("basil",(X0+.15,-1.16,1.80),.22,(.05,.10,.03),16,4,.040,.6)
    sol("tagl1",.30,.44,.022,.05,.004,rv,c=(X0+.055,-1.55,1.145)).rotation_euler.y=-.10;sol("tagl2",.22,.34,.020,.11,.004,rov("noce_t",(.10,.045,.02),(.24,.125,.06),(26,26,1.2)),c=(X0+.09,-1.36,1.095)).rotation_euler.y=-.12
    tor("olio",[(0,0),(.034,0),(.036,.005),(.036,.16),(.014,.20),(.013,.25),(.016,.255),(0,.255)],mat("vetro_ol",(.10,.13,.02),.06,0,1),40,(X0+.20,-1.10,.92));[tor("mac",[(0,0),(.026,0),(.028,.03),(.018,.08),(.026,.14),(.020,.17),(0,.175)],tq[2] if i else rx,32,(X0+.20,-1.02+.075*i,.92)) for i in range(2)];mk=moka("moka_",metallo("moka_a",(.62,.63,.65),.22),ne);mk.location=(X0+.30,-.40,.926);mk.rotation_euler.z=2.4
    tor("pentola",[(0,0),(.095,0),(.105,.010),(.105,.12),(.109,.122),(.109,.127),(.02,.142),(0,.143)],mat("ghisa",(.45,.13,.055),.25,0,.7),56,(X0+.30,-.70,.926));sfera("pomolo",(X0+.30,-.70,1.082),.016,ot,20);gambi("rami",(X0+.24,.62,1.12),.55,(.07,.10,.045),12,8,.05,.45);tor("vaso_g",[(0,0),(.055,0),(.085,.07),(.080,.15),(.035,.21),(.040,.235),(.034,.235),(.028,.20),(0,.18)],tq[1],56,(X0+.24,.62,.92))
    # isola: lastra a cascata, fianco cannettato di rovere, lavello e rubinetto d'ottone
    IX,IY=-1.30,-.20;ip=sol("isola_p",1.0,2.40,.045,.004,.003,mar,asse="z",c=(IX,IY,.9025));[box("cascata",(IX,IY+s_*1.177,.44),(1.0,.046,.88),mar,.002) for s_ in(-1,1)];ic=box("isola_c",(IX-.12,IY,.47),(.70,2.30,.82),ne);tg=box("taglio",(IX-.12,-.88,.86),(.40,.54,.34),mar);tg.hide_render=True
    for q in(ip,ic): b=q.modifiers.new("t","BOOLEAN");b.object=tg;b.operation="DIFFERENCE";b.solver="EXACT"
    B=Costr("doghe");n=76
    for i in range(n): k=len(B.uv);B.cil((IX+.235,IY-1.14+(i+.5)*2.28/n,.02),(IX+.235,IY-1.14+(i+.5)*2.28/n,.878),.0142,rv,12,tappi=False);B.uv[k:]=[(r.random()*.6+.2,r.random())]*(len(B.uv)-k)
    B.fine();vs_=mat("vasca",(.62,.60,.56),.30,0,.3);B=Costr("vasca_");lx,ly,la_,lb=IX-.12,-.88,.20,.27;zz,zf=.885,.70
    c4=[(lx-la_,ly-lb),(lx+la_,ly-lb),(lx+la_,ly+lb),(lx-la_,ly+lb)];[B.quad((*c4[i],zz),(*c4[(i+1)%4],zz),(*c4[(i+1)%4],zf),(*c4[i],zf),vs_) for i in range(4)];B.quad(*[(*c,zf) for c in c4],vs_);B.fine();cil("piletta",(lx,ly,zf+.003),.045,.006,ot,40)
    tubo("rub_",cur([(IX+.16,-.88,.925),(IX+.16,-.88,1.18),(IX+.15,-.88,1.27),(IX+.06,-.88,1.335),(IX-.04,-.88,1.28),(IX-.055,-.88,1.20)],40),.0125,ot);cil("rub_b",(IX+.16,-.88,.935),.025,.022,ot,40);cil("rub_t",(IX-.0555,-.88,1.185),.0155,.035,ot,32);tubo("rub_l",[(IX+.16,-.868,.99),(IX+.16,-.815,1.01)],.006,ot)
    o=tor("ciotola_",[(0,.006),(.05,.006),(.055,0),(.062,.006),(.13,.055),(.158,.092),(.153,.093),(.125,.060),(.05,.014),(0,.012)],tq[2],72,(IX+.08,-.20,.925));lm=mat("limone_",(.78,.50,.02),.42,0,.12)
    n_=lm.node_tree;bu=n_.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.35;bu.inputs["Distance"].default_value=.002;n_.links.new(rumore(n_,160,2,.5,n_.nodes.new("ShaderNodeTexCoord").outputs["Object"]).outputs[0],bu.inputs["Height"]);n_.links.new(bu.outputs[0],n_.nodes["Principled BSDF"].inputs["Normal"])
    for i,(a,b,c) in enumerate(((-.062,-.04,.062),(.058,-.045,.062),(.0,.066,.062),(.004,-.005,.118),(-.075,.05,.075))): tor("limo",[(0,-.047),(.006,-.044),(.012,-.038),(.024,-.026),(.031,-.008),(.031,.010),(.024,.027),(.012,.037),(.007,.043),(0,.046)],lm,36,(IX+.08+a,-.20+b,.925+c)).rotation_euler=(1.2+i,.4*i,i*1.3)
    sol("tagl3",.26,.42,.022,.02,.004,ro,asse="z",c=(IX+.05,.34,.936),rz=.18);cr=mat("crosta_",(.40,.185,.065),.85);q=sfera("pane_",(IX+.05,.36,.985),1,cr,40);q.scale=(.075,.135,.045);q.rotation_euler.z=.25;[tor("bicch",[(0,.004),(.028,.004),(.033,.10),(.0315,.10),(.027,.007),(0,.007)],vetro("v_b",(.95,.98,1),.02),40,(IX-.10+.10*i,.68+.05*i,.925)) for i in range(2)]
    # sgabelli e lampade
    pa=tela("paglia_",(.52,.37,.20),300,.9,1.);
    for i,y in enumerate((-.98,-.24,.50)):
        P=vuoto("sg",(IX+.80,y,0),(0,0,.10*(i-1)));B=Costr("sgab");[B.cil((a*.19,b*.18,0),(a*.150,b*.145,.62),.0125,ro,12,.017) for a in(-1,1) for b in(-1,1)];[B.cil((a*.178,-.168,.20),(a*.178,.168,.20),.009,ro,10) for a in(-1,1)];[B.cil((-.175,b*.165,.26),(.175,b*.165,.26),.009,ro,10) for b in(-1,1)];figlio(B.fine(),P);figlio(sol("sed_",.36,.36,.055,.07,.022,pa,asse="z",c=(0,0,.645)),P)
    lam=mat("lampada_e",(.74,.70,.63),.45);
    for y in(-.95,-.20,.55): tor("camp",[(.022,.165),(.030,.160),(.040,.13),(.085,.085),(.135,.045),(.165,0),(.162,0),(.130,.043),(.080,.080),(.03,.12)],lam,64,(IX,y,1.78));cil("camp_o",(IX,y,1.955),.024,.035,ot,32);tubo("cavo",[(IX,y,1.96),(IX,y,H2)],.003,ne);cil("ros_",(IX,y,H2-.012),.045,.022,ot,40);sfera("bulb",(IX,y,1.83),.036,emis("bulb_e",(1,.76,.48),9),24);luce("pend","SPOT",(IX,y,1.80),16,(1,.76,.48),.05,guarda=(IX,y,0),spot=125,blend=.9).visible_camera=False
    for y in(-1.62,1.72):
        box("bin_s",(-.4,y,H2-.004),(5.6,.034,.010),ne)
        for x in(-2.6,-1.5,-.4,.7,1.8): cil("faretto",(x,y,H2-.075),.024,.10,ne,28);cil("far_g",(x,y,H2-.014),.007,.03,ne,12);cil("far_e",(x,y,H2-.1255),.018,.002,emis("far_em",(1,.85,.65),5),24)
    # tavolo tondo con sedie, ulivo, quadro
    TX_,TY=.85,-1.12;tor("tavolo",[(0,.705),(.55,.705),(.60,.722),(.60,.735),(.592,.742),(0,.742)],rx,96,(TX_,TY,0));tor("gamba_t",[(0,0),(.26,0),(.27,.012),(.24,.03),(.10,.10),(.075,.25),(.075,.55),(.13,.705),(0,.705)],ne,64,(TX_,TY,0));tor("vaso_t",[(0,0),(.05,0),(.085,.05),(.092,.12),(.055,.20),(.032,.24),(.036,.275),(.030,.275),(.026,.24),(0,.22)],cer,64,(TX_-.02,TY+.02,.742));gambi("ulivo_t",(TX_-.02,TY+.02,.98),.55,(.085,.115,.055),14,3,.052,.55)
    cs=in_col("sed_c",lambda:sedia("sd_",ro,pa));[copia(cs,f"s_{i}",(TX_+.70*math.cos(a),TY+.70*math.sin(a),0),a+PI) for i,a in enumerate((.9,2.5,4.2))];tor("tz_",[(0,.0),(.03,.0),(.036,.05),(.034,.05),(.028,.006),(0,.005)],tq[1],36,(TX_+.10,TY+.33,.742))
    tor("vaso_ul",[(0,0),(.15,0),(.17,.02),(.225,.33),(.235,.34),(.235,.37),(.215,.37),(.20,.33),(0,.32)],tq[1],64,(-.55,2.22,0));tubo("tronco",cur([(-.55,2.22,.30),(-.53,2.20,.60),(-.57,2.23,.90),(-.55,2.20,1.15)],20),.020,mat("cort2",(.22,.16,.11),.9));gambi("chioma",(-.55,2.20,.98),.95,(.075,.105,.05),46,5,.058,.62);gambi("chioma2",(-.55,2.18,1.10),.70,(.085,.115,.055),36,15,.055,.9)
    quadro("quad",(.95,Y1-.002,1.62),.80,1.05,(.40,.17,.08),(.16,.19,.13),ro,-PI/2,2)
    sole("sole",(.38,1,-.52),11,(1,.84,.64),.8);area("fA",(-2.1,Y0+.30,1.3),78,(.93,.97,1),1.8,2.2,(-1.8,2,.9));area("fB",(.9,Y0+.30,1.3),100,(.93,.97,1),2.2,2.2,(.6,2,.9));area("riemp",(3.6,.6,2.4),36,(.95,.97,1),2.2,1.2,(-1.5,0,1))
# ------------------------------------------------------------ DETTAGLI
def det1(S,cam):
    """posa: colla pettinata, gres effetto pietra, crocette rosse, cunei, spatola dentata"""
    mondo(S,A+"/hdri/apartment.exr",.45);w=S.world;co=malta("colla",(.46,.45,.43),120,.30,.10);gr=marmo("gres",(.62,.57,.50),(.40,.33,.26),3.2,.26,.55,.86);bo=mat("bordo",(.50,.45,.38),.7);ro=mat("crocetta",(.70,.022,.012),.32,0,.2);ac=metallo("acc",(.62,.63,.64),.20);le=rov("manico",(.40,.21,.09),(.62,.38,.18),(26,1.2,26),r=.4,coat=.5)
    def f(U,V):
        x,y=U-.95,V-.75;ph=np.where(fbm(U,V,.9,5,2)>.5,0,0)+2*PI*(np.hypot(x-1.25,y+1.9))/.0125;o=.0045*np.clip(.5+.75*np.sin(ph),0,1);return .002+o*(.75+.5*fbm(U,V,14,2))+.0012*(fbm(U,V,60,3)-.5)
    manto("colla_",(-.95,-.75,0),(1,0,0),(0,1,0),(0,0,1),1.75,1.75,.0021,f,co);box("massetto",(0,0,-.03),(6,6,.05),malta("mass_",(.40,.385,.36),70,.4))
    a,b,g=.30,.60,.003;r=random.Random(2)
    for i in range(-5,3):
        for j in range(-1,4):
            if i==0 and j<=0 or i>0 and j<=0+(i>1): continue
            x=(i-.5)*(a+g);y=(j-.15)*(b+g);T_=solido("p_",a,b,.010,.0015,.0012,gr,asse="z",c=(x,y,.0125+r.uniform(-.0002,.0002)));box("b_",(x,y,.0110),(a-.0012,b-.0012,.0085),bo)
    # crocette negli incroci, cunei livellanti sui giunti
    B=Costr("croci")
    for i in range(-3,3):
        for j in range(0,4): x=i*(a+g);y=(j-.65)*(b+g);B.box((x,y,.0145),(.0028,.034,.012),ro);B.box((x,y,.0145),(.034,.0028,.012),ro)
    for x,y,rz in((-.303,.02,0),(-.303,-.28,0),(0,.40,0),(-.606,.10,0),(-.15,.2110,PI/2),(-.45,.2110,PI/2)):
        c,s_=math.cos(rz),math.sin(rz);K=lambda u,v,z:(x+u*c-v*s_,y+u*s_+v*c,z);w_=.013
        B.box((x,y,.030),(.0025,.030,.030),ro,rz);B.box((x,y,.046),(.012,.034,.005),ro,rz);B.facce([K(-.036,-w_,.0182),K(.040,-w_,.0182),K(.040,w_,.0182),K(-.036,w_,.0182),K(-.036,-w_,.022),K(.040,-w_,.040),K(.040,w_,.040),K(-.036,w_,.022)],[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],ro)
        [B.box(K(-.024+.009*i,0,.0262+.0021*i),(.0016,.024,.0016),ro,rz) for i in range(7)]
    q=B.fine();m=q.modifiers.new("b","BEVEL");m.width=.0007;m.segments=2
    # spatola dentata appoggiata sulla colla
    P=vuoto("spat",(.235,-.12,.0105),(.06,.03,.62));B=Costr("lama");B.box((0,0,0),(.122,.28,.0014),ac);[B.box((.0655,-.135+.0125*i,0),(.009,.0062,.0014),ac) for i in range(23)];[B.box((-.137+.0125*0,0,0),(.0,.0,.0),ac)];B.box((-.01,0,.006),(.030,.17,.010),ac);B.tubo([(-.01,-.06,.008),(-.01,-.065,.04),(-.01,-.045,.052)],.006,ac,12);B.tubo([(-.01,.06,.008),(-.01,.065,.04),(-.01,.045,.052)],.006,ac,12);figlio(B.fine(),P);q=figlio(tor("man_s",[(0,-.068),(.012,-.066),(.0165,-.05),(.0175,0),(.0165,.05),(.012,.066),(0,.068)],le,40),P);q.location=(-.01,0,.054);q.rotation_euler=(PI/2,0,0)
    r=random.Random(5);B=Costr("bric_");[B.box((r.uniform(-.8,.1),r.uniform(-.4,.9),.0185),(s_:=r.uniform(.0008,.004),s_*.8,s_*.5),co,r.random()*3) for _ in range(140)];B.fine()
    mira(cam,(.47,-.66,.50),(-.06,.045,.0),46,5.6,(-.02,-.02,.02),-3);area("fin",(-1.9,.9,1.1),42,(1,.88,.72),.9,1.0,(0,0,0),True);area("cielo",(.9,1.3,1.5),9,(.75,.86,1),1.4,1.4,(0,0,0),True);area("fr",(1.0,-1.4,1.3),4,(1,.95,.9),1.,1.,(0,0,0))
def det2(S,cam):
    dopo(S,cam);mira(cam,(-.36,.62,1.27),(-1.32,-.62,1.03),40,2.8,(-1.24,-.24,.99),0)
def det3(S,cam):
    """doccia: piastrelle verticali verdi, nicchia illuminata, soffione d'ottone con l'acqua, cristallo con gocce"""
    mondo(S,A+"/hdri/apartment.exr",.25);ze=piastrelle("zel_y",(.055,.115,.088),(.115,.195,.150),.20,.066,(.50,.47,.41),"x",.09,0.,1.);zy=piastrelle("zel_x",(.055,.115,.088),(.115,.195,.150),.20,.066,(.50,.47,.41),"y",.09,0.,1.);ot=metallo("ot_d",(.74,.52,.26),.18);mar=marmo("mar_d",(.78,.75,.71),(.38,.31,.24),1.6,.14,.7,.94);ne=mat("ne_d",(.015,.015,.016),.35);ac=mat("acqua",(1,1,1),.0,0,0,None,0,1,1.33);so=mat("so_d",(.80,.77,.71),.8)
    B=Costr("doc");B.parete((0,-1.3,0),(0,1,0),(-1,0,0),2.5,2.7,[(1.02,1.68,1.12,1.42)],ze,.0)
    y0,y1,z0,z1=-.28,.38,1.12,1.42;[B.quad(*q,mar) for q in(((-.11,y0,z0),(-.11,y1,z0),(-.11,y1,z1),(-.11,y0,z1)),((0,y0,z0),(0,y1,z0),(-.11,y1,z0),(-.11,y0,z0)),((0,y0,z1),(-.11,y0,z1),(-.11,y1,z1),(0,y1,z1)),((0,y0,z0),(-.11,y0,z0),(-.11,y0,z1),(0,y0,z1)),((0,y1,z0),(0,y1,z1),(-.11,y1,z1),(-.11,y1,z0)))]
    B.quad((0,1.2,0),(3.,1.2,0),(3.,1.2,2.7),(0,1.2,2.7),zy);B.quad((0,-1.3,2.7),(0,1.2,2.7),(3,1.2,2.7),(3,-1.3,2.7),so);B.quad((0,-1.3,0),(3,-1.3,0),(3,1.2,0),(0,1.2,0),mar);B.fine();[box("prof_n",c,d,ot) for c,d in(((.002,.05,1.12),(.010,.68,.008)),((.002,.05,1.42),(.010,.68,.008)),((.002,-.28,1.27),(.010,.008,.30)),((.002,.38,1.27),(.010,.008,.30)))]
    box("led_n",(-.095,.05,1.412),(.010,.62,.006),emis("led_ne",(1,.74,.44),22));area("led_nl",(-.05,.05,1.405),3.2,(1,.76,.48),.07,.6,(-.05,.05,1.1))
    te=[mat("fl1",(.62,.58,.50),.4),mat("fl2",(.20,.09,.035),.08,0,1),mat("fl3",(.10,.12,.09),.4)]
    for i,(y,h_,k) in enumerate(((-.17,.17,1),(-.08,.13,0),(.27,.15,2))): tor("flac",[(0,0),(.030,0),(.033,.004),(.033,h_*.72),(.026,h_*.80),(.012,h_*.83),(.012,h_*.92),(.016,h_*.93),(.016,h_),(0,h_)],te[k],44,(-.055,y,1.121))
    tel=tela("asciug",(.70,.65,.56),320,.95,1.2);[sol("asc",.085,.20,.032,.014,.013,tel,asse="z",c=(-.055,.12,1.139+.033*i)) for i in range(2)]
    # soffione, braccio, miscelatore, doccetta
    sx,sy,sz=.52,.05,2.13;tubo("braccio",cur([(0,sy,2.27),(.30,sy,2.27),(.46,sy,2.265),(.515,sy,2.24),(sx,sy,2.15)],30),.011,ot);cil("ros_b",(.006,sy,2.27),.032,.012,ot,40).rotation_euler.y=PI/2;tor("soff_",[(0,.016),(.018,.016),(.022,.010),(.145,.007),(.150,.004),(.150,-.003),(.146,-.006),(0,-.006)],ot,96,(sx,sy,sz));g_=mat("ugelli",(.05,.05,.05),.5);B=Costr("ug");U_=[(q*.0125*math.cos(a),q*.0125*math.sin(a)) for q in range(1,11) for a in np.linspace(0,2*PI,q*6+1)[:-1]];[B.cil((sx+a,sy+b,sz-.009),(sx+a,sy+b,sz-.005),.0020,g_,8) for a,b in U_];B.fine()
    r=np.random.default_rng(4);V=[];F=[];n8=8
    for a,b in U_[::2]:
        z=sz-.012
        while z>.1:
            v=math.sqrt(2*9.8*(sz-z)+2.);l=min(.10,.012*v)*r.uniform(.5,1.5);q=min(.0014,.0017/v**.35)*r.uniform(.7,1.2);x_=sx+a*(1+.12*(sz-z))+r.normal(0,.0012);y_=sy+b*(1+.12*(sz-z))+r.normal(0,.0012);k0=len(V)
            for u_,rr in((0,.15),(.2,.9),(.6,1.),(1.,.15)): V+=[(x_+q*rr*math.cos(c),y_+q*rr*math.sin(c),z-l*u_) for c in np.arange(n8)*2*PI/n8]
            F+=[(k0+i*n8+j,k0+i*n8+(j+1)%n8,k0+(i+1)*n8+(j+1)%n8,k0+(i+1)*n8+j) for i in range(3) for j in range(n8)];z-=l+r.uniform(.010,.05)*v*.55
    q=mesh_np("getti",np.array(V),np.array(F)[:,::-1],ac,liscio=True);q.visible_shadow=False
    sol("piastra",.12,.26,.008,.02,.003,ot,c=(.005,.72,1.18));[cil("mano",(.030,.72,z),.024,.045,ot,40).__setattr__("rotation_euler",(0,PI/2,0)) for z in(1.12,1.24)];[tubo("lev",[(.045,.72,z),(.050,.78,z)],.0055,ot) for z in(1.12,1.24)];tubo("asta",[(.045,.95,1.0),(.045,.95,1.85)],.009,ot);[tubo("ast_",[(0,.95,z),(.045,.95,z)],.007,ot) for z in(1.03,1.82)];tubo("docc",cur([(.06,.95,1.62),(.10,.945,1.70),(.13,.94,1.78)],12),.011,ot);cil("docc_t",(.145,.94,1.79),.040,.018,ot,40).rotation_euler.y=1.0;tubo("fless",cur([(.06,.95,1.62),(.10,.93,1.2),(.09,.86,.80),(.05,.80,.86),(.02,.76,1.02)],40),.0065,ot)
    # cristallo con gocce
    gx=1.18;ve=vetro("crist",(.97,1,.99),.0);q=mesh("crist_",[(gx,.42,0),(gx,1.2,0),(gx,1.2,2.2),(gx,.42,2.2)],[(0,1,2,3)],ve);q.visible_shadow=False;box("prof_c",(gx,.42,1.1),(.022,.016,2.2),ne);box("prof_c2",(gx,.81,2.2),(.022,.79,.018),ne);r=random.Random(3);B=Costr("gocce")
    for i in range(420): rr=.0014+.0042*r.random()**3;y,z=r.uniform(.44,1.1),r.uniform(.7,2.15);B.giro([(0,-rr*.55),(rr*.55,-rr*.45),(rr*.92,-rr*.12),(rr,0)][::-1],ac,10,(gx+.001,y,z),"x")
    q=B.fine();q.visible_shadow=False
    mira(cam,(2.55,.02,1.50),(0,.16,1.555),42,5.6,(.35,.05,1.6),0);area("fin",(1.5,-1.25,1.9),52,(1,.95,.88),2.2,2.4,(.2,.2,1.2),True);area("alto",(.25,-.2,2.66),22,(1,.86,.66),.10,2.2,(.10,-.2,0),True);area("fr",(2.9,.9,2.),7,(.85,.93,1),1.,1.4,(0,0,1.3));luce("contro","SPOT",(.10,-1.0,2.5),60,(1,.93,.82),.05,guarda=(.55,.1,1.4),spot=60).visible_camera=False
# ------------------------------------------------------------ profondita', sviluppo, comando
def profondita(S,out,w,h):
    from PIL import Image
    for o in bpy.data.objects:
        if any(s.material and s.material.node_tree and any(q.type=="BSDF_TRANSPARENT" for q in s.material.node_tree.nodes) for s in o.material_slots): o.hide_render=True
    m=bpy.data.materials.new("z");m.use_nodes=True;t=m.node_tree;t.nodes.clear();e=t.nodes.new("ShaderNodeEmission");o=t.nodes.new("ShaderNodeOutputMaterial");t.links.new(_mat(t,"DIVIDE",1.,t.nodes.new("ShaderNodeCameraData").outputs["View Z Depth"]),e.inputs[1]);t.links.new(e.outputs[0],o.inputs[0]);bpy.context.view_layer.material_override=m;c=S.cycles;c.samples=6;c.use_denoising=False;c.max_bounces=0;S.render.resolution_x=w;S.render.resolution_y=h;f=f"/dev/shm/ris_z{os.getpid()}.exr";S.render.filepath=f;bpy.ops.render.render(write_still=True)
    a=leggi(f)[...,0];os.remove(f);lo=1/11.;hi=np.percentile(a,99.7);a=np.clip((a-lo)/(hi-lo),0,1)**.75;Image.fromarray((a*255+.5).astype(np.uint8)).save(out,"WEBP",quality=86,method=6);print("PROF",out,flush=True)
def leggi(f):
    im=bpy.data.images.load(f);im.colorspace_settings.name="Non-Color";w,h=im.size;a=np.empty(w*h*4,np.float32);im.pixels.foreach_get(a);bpy.data.images.remove(im);return a.reshape(h,w,4)[::-1,:,:3]
SV=dict(prima=(.095,dict(bloom=.12,sat=1.02,contr=1.18,vign=.36)),dopo=(.33,dict(bloom=.10,sat=1.12,contr=1.16,vign=.14)),d1=(.24,dict(bloom=.06,sat=1.14,contr=1.15)),d2=(.29,dict(bloom=.10,sat=1.14,contr=1.13)),d3=(.165,dict(bloom=.12,sat=1.12,contr=1.14)))
FA=dict(prima=prima,dopo=dopo,d1=det1,d2=det2,d3=det3);MIS=dict(v=(864,1296),l=(1440,900),d=(864,1080))
def sviluppo(n,exr,out,kb):
    a=leggi(exr);g=np.exp(np.log(np.maximum(a@np.array([.2126,.7152,.0722],np.float32),1e-3)).mean());b=n.split("_")[0];tg,k=SV[b];esp=float(np.log2(tg/g));im=sviluppa(exr,esp=esp,grana=.004,**k);q=82
    if out.endswith("webp"):
        while True:
            im.save(out,"WEBP",quality=q,method=6)
            if os.path.getsize(out)<kb*1024 or q<50: break
            q-=5
    else: im.save(out,quality=90)
    print("FOTO",out,im.size,f"esposizione {esp:+.2f} q{q} {os.path.getsize(out)//1024} KB",flush=True)
def toppa(S,exr,x0,x1,y0,y1):
    """rifa' solo un rettangolo (frazioni, y dall'alto) e lo cuce nell'exr gia' reso"""
    R_=S.render;R_.use_border=True;R_.use_crop_to_border=False;R_.border_min_x,R_.border_max_x,R_.border_min_y,R_.border_max_y=x0,x1,1-y1,1-y0;t=exr+".t.exr";R_.filepath=t;bpy.ops.render.render(write_still=True);a,b=leggi(exr).copy(),leggi(t);h,w=a.shape[:2];Y,X=np.mgrid[0:h,0:w];m=np.minimum(np.minimum(X-x0*w,x1*w-X) if x0>0 else x1*w-X,np.minimum(Y-y0*h,y1*h-Y));m=np.clip((m-4)/14,0,1)[...,None];a=a*(1-m)+b*m;q=np.ones((h,w,4),np.float32);q[...,:3]=a;i=bpy.data.images.new("cucita",w,h,float_buffer=True,alpha=False);i.colorspace_settings.name="Non-Color";i.pixels.foreach_set(q[::-1].ravel());i.filepath_raw=exr;i.file_format="OPEN_EXR";i.save();os.remove(t)
if __name__=="__main__":
    k=float(ARG[1]) if len(ARG)>1 else 1.;sp=int(ARG[2]) if len(ARG)>2 else 30;D=Q+"/web/m/ristrutturazioni";os.makedirs(D,exist_ok=True)
    TP=Q+"/resa/ris_toppa.txt"
    if ARG[0].startswith("d2") and k==1 and os.path.exists(TP):
        S,cam=avvia(*MIS["v"],20);prima(S,cam);cam_larga(cam,False)
        for m in bpy.data.materials:
            if m.node_tree and any(q.type=="EMISSION" for q in m.node_tree.nodes): m.cycles.emission_sampling="NONE"
        S.cycles.time_limit=60;toppa(S,Q+"/resa/ris_prima.exr",0,.36,.635,.83);sviluppo("prima",Q+"/resa/ris_prima.exr",D+"/prima.webp",230);os.remove(TP)
    for n in ARG[0].split(","):
        t0=time.time();pr=n.startswith("prof");l=n.endswith("_l");b="dopo" if pr else n.split("_")[0];w,h=[int(round(q*k)) for q in MIS["d" if b[0]=="d" and b!="dopo" else "l" if l else "v"]];exr=f"{Q}/resa/ris_{n}{'' if k==1 else '_p'}.exr";out=f"{D}/{n}.webp" if k==1 else f"{Q}/prove/ris_{n}.jpg"
        if not(os.environ.get("SOLO") and os.path.exists(exr)):
            S,cam=avvia(w,h,sp);FA[b](S,cam)
            if b in("prima","dopo"): cam_larga(cam,l)
            for m in bpy.data.materials:
                if m.node_tree and any(q.type=="EMISSION" for q in m.node_tree.nodes): m.cycles.emission_sampling="NONE"
            print(n,"scena",round(time.time()-t0,1),"s",flush=True)
            if pr: profondita(S,out,*((960,600) if l else (540,810)));continue
            S.cycles.time_limit=190 if n in('prima','dopo') else 160 if l else 100
            S.render.filepath=exr;bpy.ops.render.render(write_still=True);print(n,"resa",round(time.time()-t0,1),"s",flush=True)
        sviluppo(n,exr,out,160 if b[0]=="d" and b!="dopo" else 230)
