"""imbianchini.py · soggiorno prima/dopo + 3 dettagli.
uso: ./blender.sh <questo file> prima,dopo,prof,prima_l,dopo_l,prof_l,d1,d2,d3 [scala=1] [campioni=28]  (scala<1 = prova in prove/imb/)"""
import sys,os
ND="/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d";sys.path[:0]=[ND+"/src",ND+"/motore"]
from am_casa import *
from PIL import Image
HD=ND+"/asset/hdri/";CACHE=ND+"/prove/imb/";OUT=ND+"/web/m/imbianchini/"
X0,X1,Y0,Y1,H=-1.45,3.2,-2.2,4.2,2.9;WY=(1.85,3.35);WH=2.42
TERRA=(.50,.225,.135)
# ------------------------------------------------ rumori e immagini
def nz(h,w,beta,seme,ax=1.,az=1.):
    g=np.random.default_rng(seme);f=np.sqrt((np.fft.fftfreq(h)[:,None]*h*az)**2+(np.fft.rfftfreq(w)[None,:]*h*ax)**2);f[0,0]=1;F=np.fft.rfft2(g.normal(size=(h,w)))*f**(-beta/2);F[0,0]=0;a=np.fft.irfft2(F,s=(h,w));return ((a-a.mean())/a.std()).astype(np.float32)
def ss(x,a,b): x=np.clip((x-a)/(b-a),0,1);return x*x*(3-2*x)
def imma(n,a,dati=False):
    """matrice h×w(×3) con riga 0 in basso; colori sRGB 0..1"""
    if a.ndim==2: a=np.repeat(a[...,None],3,2)
    h,w=a.shape[:2];i=bpy.data.images.new(n,w,h);q=np.ones((h,w,4),np.float32);q[...,:3]=np.clip(a,0,1)
    if dati: i.colorspace_settings.name="Non-Color"
    i.pixels.foreach_set(q.ravel());i.update();i.pack();return i
def s2(*c): return np.array(c,np.float32)/255
def mat_img(n,C,R,D,dist,o,wh,asse="x",forte=1.,coat=0,grana=0):
    """parete con mappe; o = angolo basso (u,z), wh = metri coperti"""
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];x=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g,x.inputs[0]);c=t.nodes.new("ShaderNodeCombineXYZ")
    t.links.new(_mat(t,"DIVIDE",_mat(t,"SUBTRACT",x.outputs[0 if asse=="x" else 1],o[0]),wh[0]),c.inputs[0]);t.links.new(_mat(t,"DIVIDE",_mat(t,"SUBTRACT",x.outputs[2],o[1]),wh[1]),c.inputs[1])
    def im(a,nome,dati):
        i=t.nodes.new("ShaderNodeTexImage");i.image=imma(n+nome,a,dati);i.interpolation="Cubic";t.links.new(c.outputs[0],i.inputs[0]);return i.outputs[0]
    t.links.new(im(C,"_c",False),b.inputs["Base Color"]);t.links.new(im(R,"_r",True),b.inputs["Roughness"]);bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=forte;bu.inputs["Distance"].default_value=dist;t.links.new(im(D,"_d",True),bu.inputs["Height"])
    if grana: b2=t.nodes.new("ShaderNodeBump");b2.inputs["Strength"].default_value=grana;b2.inputs["Distance"].default_value=.0015;t.links.new(rumore(t,170,3,.6,g).outputs[0],b2.inputs["Height"]);t.links.new(bu.outputs[0],b2.inputs["Normal"]);bu=b2
    t.links.new(bu.outputs[0],b.inputs["Normal"]);b.inputs["Coat Weight"].default_value=coat;return m
# ------------------------------------------------ parete scrostata
def scrostata():
    k=500;w=int((X1-X0)*k);h=int(H*k);z=(np.arange(h)/k)[:,None];x=(X0+np.arange(w)/k)[None,:]
    big=nz(h,w,3.0,11);med=nz(h,w,2.3,5);fin=nz(h,w,1.2,8);ver=nz(h,w,2.4,21,ax=1.,az=.12)
    bias=1.15*np.exp(-((x+.75)/.75)**2-((z-2.45)/.55)**2)+.95*np.exp(-((x-.95)/.55)**2-((z-1.25)/.42)**2)+.75*np.exp(-(z/.33)**2)+.6*np.exp(-((x+1.25)/.3)**2-((z-.9)/.5)**2)
    f=.62*big+.50*med+.03*fin+1.35*bias;A_=ss(f,1.36,1.39);B_=ss(f+.10*fin*0+.12*med,1.78,1.81)
    ocra=s2(214,190,136);C=np.ones((h,w,3),np.float32)*ocra;C*=(1+.035*med+.05*big)[...,None]
    fumo=ss(z,1.9,2.9)*.16+.05*np.clip(ver,0,3)*ss(z,.6,2.6);C*=1-np.stack([fumo*.8,fumo,fumo*1.35],2)
    for a,b,c,d in((.02,.84,1.42,2.02),(1.18,1.58,1.55,2.05)):   # ombre dei quadri staccati
        dx=np.maximum(a-x,x-b);dz=np.maximum(c-z,z-d);q=np.maximum(dx,dz)+.002*fin;C=C*(1-ss(-q,-.001,.004)[...,None])+(C*1.06+.035)*ss(-q,-.001,.004)[...,None];C*=(1-.16*np.exp(-(q/.010)**2))[...,None]
        q=((x-(a+b)/2)**2+(z-d+.04)**2)**.5;C*=(1-.8*ss(-q,-.006,-.003))[...,None]
    q=np.abs(((x+1.0)**2+((z-2.75)*1.2)**2)**.5-.62-.05*med);C*=1-(np.exp(-(q/.022)**2)*.20)[...,None]*np.array([.7,1.,1.5]);C*=1-(ss(-(((x+1.0)**2+((z-2.75)*1.2)**2)**.5-.62-.05*med),0,.3)*.10)[...,None]*np.array([.7,1.,1.4])
    verde=s2(158,170,146)*(1+.05*med+.03*fin)[...,None];gesso=s2(196,184,164)*(1+.06*big+.05*med+.035*fin)[...,None]
    C=C*(1-A_[...,None])+verde*A_[...,None];C=C*(1-B_[...,None])+gesso*B_[...,None]
    D=.62-.22*A_-.26*B_+.012*fin*(.4+B_)+.02*med;R=.62+.2*A_+.12*B_+.02*fin
    gy,gx=np.gradient(A_);bo=np.clip(np.hypot(gx,gy)*3,0,1);C=C*(1-.35*bo[...,None])+.35*bo[...,None]*s2(232,222,198)
    # crepe
    g=np.random.default_rng(4)
    def crepa(px,pz,ang,L,sp):
        n=int(L*k);a=ang;P=[]
        for i in range(n): a+=g.normal(0,.09)+(ang-a)*.03;px+=math.cos(a)/k;pz+=math.sin(a)/k;P.append((px,pz,sp*(1-i/n)**.6))
        for i,(a_,b_,s_) in enumerate(P):
            u,v=int((a_-X0)*k),int(b_*k)
            if 2<u<w-3 and 2<v<h-3: r=1 if s_>.6 else 0;C[v-r:v+r+1,u-r:u+r+1]*=.42;D[v-r:v+r+1,u-r:u+r+1]-=.22
            if i%170==60 and s_>.35: crepa(a_,b_,ang+g.choice((-1,1))*g.uniform(.5,1.1),L*.28,s_*.6)
    crepa(-.55,2.88,-1.2,1.7,1.);crepa(1.85,2.1,2.5,1.1,.9);crepa(-1.4,1.5,-.35,.8,.7)
    # stuccature fresche a spatola
    for cx,cz,rx,rz,an in((-.42,1.72,.17,.060,-1.0),(-.22,1.22,.13,.045,.3),(1.42,1.05,.15,.05,.7),(.60,2.33,.12,.045,-.2)):
        u=(x-cx)*math.cos(an)+(z-cz)*math.sin(an);v=-(x-cx)*math.sin(an)+(z-cz)*math.cos(an);q=((np.abs(u)/rx)**3+(np.abs(v)/rz)**3)**.33+.10*med+.03*fin;s_=ss(-q,-1.0,-.86)[...,None];st=(1+.02*np.sin(v*900+med*2))[...,None];C=C*(1-s_)+s2(238,235,228)*st*s_;D=D*(1-s_[...,0])+(.66+.03*np.sin(v*420+2*med))*s_[...,0]
    # tre prove di colore a pennello
    for i,(cx,c) in enumerate(((-.02,(222,186,150)),(.30,(192,132,103)),(.62,(150,98,80)))):
        hz=nz(h,w,1.6,40+i,ax=.05,az=1.);q=np.maximum(np.abs(x-cx)/.125+.05*hz,np.abs(z-1.02+.01*i)/.15+.012*med);s_=(ss(-q,-1.,-.95)*np.clip(1.15-.28*np.clip(hz*(np.abs(x-cx)/.125>.7),0,2),0,1))[...,None];C=C*(1-s_)+s2(*c)*(1+.03*hz[...,None])*s_;R=R*(1-s_[...,0])+.42*s_[...,0];D=D+.03*hz*s_[...,0]
    return mat_img("scrostata",C,R,D,.006,(X0,0),(X1-X0,H)),A_,f,k
def scaglie(A_,k,m,seme=1,n=620):
    """scaglie di pittura che si arricciano dal bordo delle zone nude"""
    gz,gx=np.gradient(np.asarray(A_));q=np.argwhere(np.hypot(gx,gz)>.28);g=np.random.default_rng(seme);q=q[g.permutation(len(q))[:n*3]];V=[];F=[];fatti=0
    for r,c in q:
        z=r/k;x=X0+c/k;d=np.array([gx[r,c],gz[r,c]]);d/=np.linalg.norm(d)+1e-9
        if 1.80<x<2.9 and z<2.25 or z<.14 or z>2.74 or fatti>=n: continue
        d=d+np.array([0,-.35]);d/=np.linalg.norm(d);tg=np.array([-d[1],d[0]]);grande=g.random()<.16;w=g.uniform(.03,.075) if grande else g.uniform(.008,.028);l=g.uniform(.025,.06) if grande else g.uniform(.007,.024);th=g.uniform(.5,2.1);R=l/th;nu,nv=7,6;b=len(V);sg=g.normal(0,.10,nu)
        for i in range(nu):
            u=i/(nu-1)-.5;ll=1-.55*abs(2*u)**2.2+sg[i]
            for j in range(nv):
                a=th*j/(nv-1)*ll;p_=-.003+R*math.sin(a);o_=R*(1-math.cos(a))+.0012;V.append((x+tg[0]*u*w+d[0]*p_,Y1-o_-.0004,z+tg[1]*u*w+d[1]*p_))
        F+=[(b+i*nv+j,b+(i+1)*nv+j,b+(i+1)*nv+j+1,b+i*nv+j+1) for i in range(nu-1) for j in range(nv-1)];fatti+=1
    o=mesh("scaglie",V,F,m,liscio=True);so=o.modifiers.new("s","SOLIDIFY");so.thickness=.0006;return o
# ------------------------------------------------ stoffe simulate
def telo(nome,lx,ly,nx,ny,loc,urti,m,fot=46,grinza=0.,seme=1,peso=.25,piega=.6,rz=0.):
    f=CACHE+f"telo_{nome}.npy";V0=[];g=np.random.default_rng(seme);N=nz(ny,nx,3.7,seme)+.55*nz(ny,nx,3.3,seme+9,ax=1.,az=.22)
    c_,s_=math.cos(rz),math.sin(rz)
    for j in range(ny):
        for i in range(nx): x,y=(i/(nx-1)-.5)*lx*(1-.10*(grinza>0)),(j/(ny-1)-.5)*ly*(1-.10*(grinza>0));V0.append((loc[0]+x*c_-y*s_,loc[1]+x*s_+y*c_,loc[2]+grinza*(N[j,i]+2)))
    F=[(j*nx+i,j*nx+i+1,(j+1)*nx+i+1,(j+1)*nx+i) for j in range(ny-1) for i in range(nx-1)]
    if not os.path.exists(f):
        S=bpy.context.scene;t0=time.time();tmp=[]
        for c,d in urti: q=box("urto",c,d,None,b=.04);tmp.append(q);q.modifiers.new("c","COLLISION");q.collision.thickness_outer=.008;q.collision.cloth_friction=12
        o=mesh("tl",V0,F,None);md=o.modifiers.new("cl","CLOTH");s=md.settings;s.quality=6;s.mass=peso;s.bending_stiffness=piega;s.tension_stiffness=s.compression_stiffness=18;s.shear_stiffness=8;s.air_damping=1.5;md.collision_settings.distance_min=.006;md.collision_settings.use_self_collision=True;md.collision_settings.self_distance_min=.004;md.point_cache.frame_start=1;md.point_cache.frame_end=fot+5
        for k in range(1,fot+1): S.frame_set(k)
        e=o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh();v=np.empty(len(e.vertices)*3,np.float32);e.vertices.foreach_get("co",v);np.save(f,v.reshape(-1,3));[bpy.data.objects.remove(q,do_unlink=True) for q in [o,*tmp]];S.frame_set(1);print("telo",nome,round(time.time()-t0,1),"s",flush=True)
    o=mesh("telo_"+nome,[tuple(map(float,q)) for q in np.load(f)],F,m,liscio=True);k=o.modifiers.new("s","SUBSURF");k.levels=k.render_levels=1;so=o.modifiers.new("t","SOLIDIFY");so.thickness=.0018;return o
def cotone(n,schizzi=True):
    m=tela(n,(.66,.62,.54),260,.95,.5,.006,.25);t=m.node_tree;b=t.nodes["Principled BSDF"];P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    if schizzi:
        c=b.inputs["Base Color"].links[0].from_socket
        for sc,l,col in((9,.13,(.50,.22,.13)),(17,.16,(.72,.70,.66)),(5,.09,(.30,.30,.28))):
            v=t.nodes.new("ShaderNodeTexVoronoi");v.inputs["Scale"].default_value=sc;t.links.new(P,v.inputs["Vector"]);a=_mat(t,"MULTIPLY",_mat(t,"LESS_THAN",_mat(t,"MULTIPLY_ADD",rumore(t,40,2,.5,P).outputs[0],.12,v.outputs["Distance"]),l+.06),_mat(t,"GREATER_THAN",rumore(t,1.7,2,.5,P).outputs[0],.50));c=_mix(t,"MIX",a,c,col)
        t.links.new(c,b.inputs["Base Color"])
    return m
# ------------------------------------------------ pezzi
def gruppo(n,fai,loc=(0,0,0),rot=(0,0,0),s=1):
    prima=set(bpy.data.objects);fai();P=vuoto(n,loc,rot,s=s)
    for o in set(bpy.data.objects)-prima-{P}:
        if o.parent is None: o.parent=P
    return P
def profilo(B,pts,a,b,nn,m):
    a,b,nn=Vector(a),Vector(b),Vector(nn);z=Vector((0,0,1))
    for (d0,z0),(d1,z1) in zip(pts,pts[1:]): B.quad(tuple(a+nn*d0+z*z0),tuple(b+nn*d0+z*z0),tuple(b+nn*d1+z*z1),tuple(a+nn*d1+z*z1),m)
def parquet(n,rot,polv=0.):
    m=legno(n,"Wood066",1.0,(1.0,.93,.84),3.0,rot=rot,r=.36,coat=.12,sat=.62,bump=.10);t=m.node_tree;b=t.nodes["Principled BSDF"];g=t.nodes.new("ShaderNodeNewGeometry");ra=g.outputs["Random Per Island"];mp=[q for q in t.nodes if q.type=="MAPPING"][0];src=mp.inputs[0].links[0].from_socket;cb=t.nodes.new("ShaderNodeCombineXYZ")
    for i,k in enumerate((7.3,3.1,0)): t.links.new(_mat(t,"MULTIPLY",ra,k),cb.inputs[i])
    ad=t.nodes.new("ShaderNodeVectorMath");t.links.new(src,ad.inputs[0]);t.links.new(cb.outputs[0],ad.inputs[1]);t.links.new(ad.outputs[0],mp.inputs[0])
    c=b.inputs["Base Color"].links[0].from_socket;c=_mix(t,"MULTIPLY",1.,c,rampa(t,ra,[(0.,(.70,.68,.66)),(.5,(.92,.90,.88)),(1.,(1.12,1.10,1.06))]).outputs[0])
    if polv: P=g.outputs["Position"];f=rampa(t,rumore(t,2.3,7,.7,P).outputs[0],[(.36,0.),(.72,1.)]).outputs[0];q=_mat(t,"MULTIPLY",f,polv);c=_mix(t,"MIX",q,c,(.50,.46,.40));t.links.new(_mat(t,"MULTIPLY_ADD",q,.7,.42),b.inputs["Roughness"])
    t.links.new(c,b.inputs["Base Color"]);return m
def alluminio(): 
    m,t,b=nodi("allu");P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];b.inputs["Metallic"].default_value=.9;b.inputs["Roughness"].default_value=.36;v=t.nodes.new("ShaderNodeTexVoronoi");v.inputs["Scale"].default_value=26;t.links.new(P,v.inputs["Vector"]);a=_mat(t,"LESS_THAN",_mat(t,"MULTIPLY_ADD",rumore(t,60,2,.5,P).outputs[0],.2,v.outputs["Distance"]),.27);c=_mix(t,"MIX",a,rampa(t,rumore(t,7,6,.6,P).outputs[0],[(.3,(.46,.46,.47)),(.7,(.70,.70,.71))]).outputs[0],(.78,.74,.68));t.links.new(c,b.inputs["Base Color"]);t.links.new(_mat(t,"MULTIPLY",_mat(t,"SUBTRACT",1.,a),.9),b.inputs["Metallic"]);return m
def scala(m,pl):
    B=Costr("scala");h=1.56;y=.40;L=math.hypot(h,y-.05);a=math.atan2(y-.05,h)
    for sx in(-.215,.215):
        for sg in(-1,1):
            B.box((sx*(1 if sg<0 else .92),sg*(y+.05)/2,h/2),(.024,.062 if sg<0 else .04,L),m,rx=sg*a);B.box((sx*(1 if sg<0 else .92),sg*y,.018),(.034,.075,.036),pl)
        B.box((sx*.96,0,.70),(.006,.44,.018),m)
    for i in range(5): z=.27+i*.262;yy=-(y-(y-.05)*z/h);B.box((0,yy,z),(.41,.085,.022),m);[B.box((0,yy-.036+.012*k,z+.0125),(.40,.004,.003),pl) for k in range(7)]
    for z in(.35,.95): B.box((0,y-(y-.05)*z/h,z),(.38,.022,.022),m)
    B.box((0,-.0,h+.012),(.45,.25,.030),pl);B.tubo([(-.205,.02,h),(-.205,.03,h+.44),(.205,.03,h+.44),(.205,.02,h)],.013,m,10);o=B.fine();k=o.modifiers.new("b","BEVEL");k.width=.0035;k.segments=2;return o
def pittura(n,col=TERRA,r=.09):
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];b.inputs["Base Color"].default_value=(*col,1);b.inputs["Roughness"].default_value=r;b.inputs["Coat Weight"].default_value=.6;b.inputs["Coat Roughness"].default_value=.04;bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.35;bu.inputs["Distance"].default_value=.004;t.links.new(rumore(t,28,2,.4,P).outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def fibre(n,C,D,mis,m,seme,larg): return link(foglie(n,np.array(C),np.array(D),mis,m,seme,larg))
def rullo(nap,ferro,man,n=26000,L=.25,r=.027,pelo=.011):
    """asse X centrato in 0; muro a y=+.034; manico verso il basso"""
    g=np.random.default_rng(3);o=cil("rul",(0,0,0),r,L,nap,48);o.rotation_euler.y=PI/2;x=g.uniform(-L/2,L/2,n);a=g.uniform(0,2*PI,n);C=np.stack([x,r*.96*np.cos(a),r*.96*np.sin(a)],1);D=np.stack([g.normal(0,.35,n)+1.2*(np.abs(x)>L/2-.006)*np.sign(x),np.cos(a)-.5*np.sin(a)+g.normal(0,.3,n),np.sin(a)+.5*np.cos(a)+g.normal(0,.3,n)],1);fibre("pelo",C,D,pelo,nap,1,.16)
    for s in(-1,1): q=cil("tappo",(s*(L/2+.001),0,0),r*.92,.004,man,32);q.rotation_euler.y=PI/2
    x=L/2;tubo("asta",cur([(x-.01,0,0),(x+.018,0,0),(x+.034,-.012,-.012),(x+.036,-.045,-.055),(x+.020,-.080,-.100),(.03,-.120,-.140),(.002,-.136,-.165),(0,-.150,-.215)],70),.0040,ferro)
    q=tor("manico",[(0,-.002),(.010,0),(.0135,.006),(.0145,.03),(.0125,.05),(.0155,.075),(.0165,.10),(.0150,.125),(.0175,.15),(.0165,.166),(.010,.172),(0,.172)],man,40);q.location=(0,-.206,-.372);d=Vector((0,-.150,-.215))-Vector((0,-.206,-.372));q.rotation_mode="QUATERNION";q.rotation_quaternion=d.to_track_quat("Z","Y")
def latta(n,c,m,pit,r=.082,h=.185,liv=.150,banda=None):
    tor(n,[(0,.002),(r-.004,.002),(r,0),(r+.0015,.003),(r,.007),(r,h-.010),(r+.0025,h-.006),(r+.0025,h-.001),(r+.001,h+.0005),(r-.004,h-.0005),(r-.006,h-.004),(r-.010,h-.004),(r-.011,h-.001),(r-.012,h-.004),(r-.0125,h-.012),(r-.002,h-.013),(r-.002,liv-.01)],m,72,c)
    if pit: tor(n+"_p",[(r-.0021,liv+.004),(r-.006,liv+.0012),(r-.014,liv),(0,liv)][::-1],pit,64,c)
    if banda: tor(n+"_b",[(r+.0006,.022),(r+.0009,.0225),(r+.0009,h-.030),(r+.0006,h-.0295)],banda,72,c)
    tubo(n+"_m",[(c[0]+(r+.004)*math.cos(a)*1.0,c[1]-(.075)*math.sin(a)-.01,c[2]+h-.035-.085*math.sin(a)) for a in np.linspace(0,PI,30)],.0017,m)
def secchio(m,pit,ferro):
    tor("secchio",[(0,.004),(.105,.004),(.112,0),(.115,.006),(.137,.235),(.143,.236),(.144,.246),(.139,.249),(.134,.246),(.111,.010),(0,.008)],m,72);tor("secchio_p",[(0,.165),(.118,.165),(.1275,.166),(.1285,.170)],pit,64);tubo("secchio_m",[(.142*math.cos(a),-.03-.12*math.sin(a),.225-.09*math.sin(a)) for a in np.linspace(0,PI,40)],.0024,ferro)
    g=random.Random(2)
    for i in range(7): a=g.uniform(-2.8,-.3);l=g.uniform(.03,.14);r0=.1405;P=[(r0*math.cos(a),r0*math.sin(a),.246),((r0+.004)*math.cos(a),(r0+.004)*math.sin(a),.240)]+[((.1375-.022*(j/6*l/.235))*math.cos(a+.01*math.sin(j)),(.1375-.022*(j/6*l/.235))*math.sin(a+.01*math.sin(j)),.232-j/6*l) for j in range(7)];tubo("colata",P,.0028,pit);sfera("goccia",P[-1],.0042,pit,12)
def vaschetta(m,pit):
    B=Costr("vasc");w,l=.30,.36;f=lambda y:.012+.05*max(0,(y+.02)/.2) if y>-.02 else .012
    ys=np.linspace(-l/2,l/2,13)
    for a,b in zip(ys,ys[1:]): B.quad((-w/2,a,f(a)),(w/2,a,f(a)),(w/2,b,f(b)),(-w/2,b,f(b)),m)
    for a in np.linspace(.0,.16,10): B.box((0,a,f(a)+.002),(w*.92,.004,.004),m)
    for s in(-1,1): B.box((s*w/2,0,.04),(.006,l,.08),m)
    for s in(-1,1): B.box((0,s*l/2,.04),(w,.006,.08),m)
    o=B.fine();q=o.modifiers.new("b","BEVEL");q.width=.002;sol("vasc_p",w-.01,.20,.006,.01,.002,pit,asse="z",c=(0,-.075,.024))
def pennello(leg,ferro,setola,pit,lar=.060,carico=True,n=5200):
    """disteso lungo +X: manico verso -X, setole verso +X, appoggiato a z=0 (asse a z=.008)"""
    q=tor("pen_m",[(0,-.165),(.006,-.163),(.0095,-.150),(.0085,-.115),(.0105,-.075),(.016,-.030),(.026,0),(.026,.004),(0,.004)],leg,56);q.rotation_euler=(0,PI/2,0);q.scale=(.33,1.1,1);sol("pen_f",.040,lar,.016,.004,.002,ferro,asse="z",c=(.022,0,0))
    for x in(.008,.036): sol("pen_r",.003,lar+.001,.0174,.004,.001,ferro,asse="z",c=(x,0,0))
    g=np.random.default_rng(5);y=g.uniform(-.5,.5,n)*lar*.95;z=g.uniform(-.5,.5,n)*.0135;C=np.stack([np.full(n,.040),y,z],1);D=np.stack([np.ones(n),y/lar*.10+g.normal(0,.03,n),-z*4+g.normal(0,.03,n)],1);fibre("set",C,D,.052,setola,2,.018)
    if carico: k=n;x=.040+g.uniform(.010,.026,k);C=np.stack([x,y*1.05,z*1.22+np.sign(z)*.0006],1);fibre("set_p",C,D,.038,pit,3,.045)
def quadro_astr():
    h,w=520,760;y,x=np.mgrid[0:h,0:w].astype(np.float32);C=np.ones((h,w,3),np.float32)*s2(236,227,210);t_=nz(h,w,1.4,3);b_=nz(h,w,2.6,4)
    def met(k,c): 
        nonlocal C
        k=np.clip(k*(1+.10*t_),0,1)[...,None];C=C*(1-k)+s2(*c)*(1+.05*b_[...,None])*k
    e=lambda cx,cy,r:np.hypot(x-cx,y-cy)-r+2.2*b_
    met(ss(-e(250,150,190),0,3)*(y>150),(176,98,66));met(ss(-e(500,330,120),0,3),(222,170,96));met(ss(-np.abs(e(430,40,250)),-16,-13),(52,66,68));met(ss(-e(620,120,95),0,3)*(x>560),(96,112,98));met(ss(-np.maximum(np.abs(y-148-2*b_),np.abs(x-380)-340),-2,-1),(52,46,42))
    m,t,b=nodi("tela_q");i=t.nodes.new("ShaderNodeTexImage");i.image=imma("tela_qi",C);t.links.new(t.nodes.new("ShaderNodeTexCoord").outputs["UV"],i.inputs[0]);t.links.new(i.outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.85;bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.3;bu.inputs["Distance"].default_value=.001;t.links.new(rumore(t,500,2,.6,t.nodes.new("ShaderNodeTexCoord").outputs["Object"]).outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def divano(boc,cs,leg):
    sol("div_b",1.00,2.66,.24,.10,.05,boc,asse="z",c=(0,0,.24));[sol("div_br",1.00,.26,.52,.10,.06,boc,asse="z",c=(0,a,.37),bs=6) for a in(-1.26,1.26)];sol("div_s",.30,2.60,.70,.12,.08,boc,asse="z",c=(.38,0,.48),bs=6)
    for a in(-.565,.565): cuscino("sed",(-.10,a,.42),1.12,.80,.22,(0,0,0),boc);cuscino("schie",(.20,a,.70),1.08,.50,.24,(0,1.32,0),boc)
    for y,mt,a in cs: cuscino("cusc",(.0,y,.70),.50,.50,.18,(0,1.10,a),mt)
    [cil("pie",(a,b,.06),.022,.12,leg,14,r2=.028) for a in(-.40,.40) for b in(-1.15,1.15)]
# ------------------------------------------------ soggiorno
def soggiorno(dopo):
    nero=mat("nero",(.02,.02,.02),.5);ott=mat("ottone",(.62,.42,.20),.28,1);ferro=mat("ferro",(.60,.60,.61),.25,1);pit=pittura("pit")
    if dopo:
        hero=intonaco("nuova",TERRA,1.3,.62,.22,.035);lat=intonaco("avorio",(.74,.69,.61),1.6,.7,.12,.03);sof=intonaco("soff",(.80,.79,.76),2,.85,.05,.02);leg=mat("smalto",(.80,.78,.74),.28,0,.25)
        for m_ in(hero,): [n.inputs.__getitem__("Distance").__setattr__("default_value",.004) for n in m_.node_tree.nodes if n.type=="BUMP"]
    else:
        hero,A_,f,k=scrostata();lat=intonaco("vecchia",(.52,.42,.25),1.4,.75,.35,.22);sof=intonaco("soffv",(.52,.47,.37),1.1,.9,.3,.20);leg=muro("smaltov",(.40,.34,.23),5,.5,.35)
        o=scaglie(A_,k,mat("scaglia",(.60,.49,.27),.6))
    stanza("stanza",X0,X1,Y0,Y1,H,{"x0":[(*WY,0,WH)]},dict(x0=lat,x1=lat,y0=lat,y1=hero),sof,.30)
    pv=0. if dopo else .85;spina("parquet",X0-.4,X1+.2,Y0,Y1+.1,parquet("pa",PI/4,pv),parquet("pb",-PI/4,pv),.095,6);box("sotto",(.9,1,-.04),(6.5,7.5,.06),nero)
    B=Costr("finiture");bat=[(.016,0),(.016,.105),(.013,.118),(.006,.124),(.006,.132),(0,.134)];cor=[(0,-.150),(.010,-.150),(.014,-.128),(.022,-.120)]+[(.022+.085*(1-math.cos(a)),-.120+.085*math.sin(a)) for a in np.linspace(.12,PI/2,8)]+[(.112,-.028),(.130,-.024),(.134,0)]
    for a,b,n in(((X0,Y1,0),(1.86,Y1,0),(0,-1,0)),((2.84,Y1,0),(X1,Y1,0),(0,-1,0)),((X0,Y0,0),(X0,WY[0]-.09,0),(1,0,0)),((X0,WY[1]+.09,0),(X0,Y1,0),(1,0,0)),((X1,Y0,0),(X1,Y1,0),(-1,0,0))): profilo(B,bat,a,b,n,leg)
    for a,b,n in(((X0,Y1,H),(X1,Y1,H),(0,-1,0)),((X0,Y0,H),(X0,Y1,H),(1,0,0)),((X1,Y0,H),(X1,Y1,H),(-1,0,0))): profilo(B,cor,a,b,n,sof)
    # porta a riquadri e cornici
    for x in(1.905,2.795): B.box((x,Y1-.016,1.08),(.09,.034,2.16),leg);B.box((x,Y1-.024,1.08),(.03,.034,2.16),leg)
    B.box((2.35,Y1-.016,2.185),(.98,.034,.09),leg);B.box((2.35,Y1-.026,2.215),(1.02,.05,.02),leg);B.box((2.35,Y1-.004,1.07),(.80,.012,2.14),leg)
    for z0,z1 in((.20,.86),(1.02,1.98)):
        for z in(z0,z1): B.box((2.35,Y1-.014,z),(.56,.014,.030),leg)
        for x in(2.07,2.63): B.box((x,Y1-.014,(z0+z1)/2),(.030,.014,z1-z0+.03),leg)
    for y in(WY[0]-.045,WY[1]+.045): B.box((X0+.012,y,WH/2),(.03,.09,WH+.0),leg)
    B.box((X0+.012,sum(WY)/2,WH+.045),(.03,WY[1]-WY[0]+.18,.09),leg);o=B.fine();q=o.modifiers.new("b","BEVEL");q.width=.0025;q.segments=2;q.limit_method="ANGLE"
    cil("mani",(2.02,Y1-.035,1.02),.024,.012,ott,28).rotation_euler.x=PI/2;tubo("maniglia",cur([(2.02,Y1-.03,1.02),(2.02,Y1-.075,1.02),(2.04,Y1-.085,1.02),(2.13,Y1-.083,1.018)],20),.008,ott)
    infisso("infisso",(X0,WY[0],0),(0,1,0),WY[1]-WY[0],WH,2,leg,vetro("vf",(.96,.98,1) if dopo else (.80,.80,.72),.0 if dopo else .10),(1,0,0),g=.06,trav=2,arretra=.13)
    sol("presa",.118,.078,.009,.006,.003,mat("pl_b",(.80,.79,.76) if dopo else (.55,.47,.30),.35),c=(1.62,Y1-.005,.30),rz=-PI/2);[cil("foro",(1.62+a,Y1-.0098,.30),.0055,.001,nero,14).__setattr__("rotation_euler",(PI/2,0,0)) for a in(-.028,0,.028)]
    B=Costr("ringhiera");[B.cil((X0-.42,y,0),(X0-.42,y,1.02),.007,nero,8) for y in np.arange(1.55,3.7,.115)];B.box((X0-.42,2.6,1.03),(.05,2.6,.02),nero);B.box((X0-.42,2.6,.06),(.03,2.6,.02),nero);B.box((X0-.5,2.6,-.06),(1.0,3,.1),mat("pietra",(.45,.43,.40),.8));B.fine()
    if dopo: arredo(ott,nero)
    else: cantiere(ferro,pit,nero)
    b=mondo(bpy.context.scene,HD+"park.exr",3.5 if dopo else 2.0,rz=1.2);w=bpy.context.scene.world;w.cycles_visibility.diffuse=False;w.cycles.sampling_method="NONE"
    c=(1,.93,.83) if dopo else (.86,.93,1.0);L_=[luce("finestra","AREA",(X0-.02,sum(WY)/2,1.25),150 if dopo else 150,c,1.35,2.2,guarda=(X0+3,sum(WY)/2+.15,1.05)),luce("riemp","AREA",(1.2,-1.9,1.9),48 if dopo else 24,(1,.95,.88) if dopo else (.92,.95,1),3.6,1.8,guarda=(.4,4,1.1)),luce("soffl","AREA",(.9,1.2,.35),16 if dopo else 9,(1,.93,.85),3,3,guarda=(.9,1.2,3))]
    for l in L_: l.visible_camera=False;l.visible_glossy=l.name.startswith("fin")
    if dopo: sole("sole",(1,.86,-.60),11,(1,.80,.56),.9)
def cantiere(ferro,pit,nero):
    cot=cotone("cotone");cp=cotone("cotone_p",False);al=alluminio();pl=mat("plast",(.03,.03,.032),.55);bia=mat("sec",(.78,.77,.74),.38)
    telo("terra2",3.6,3.0,120,100,(.30,2.45,.03),[((.4,2.4,-.10),(7,7,.20))],cot,34,.030,3,piega=3.,rz=.10)
    telo("poltrona",2.15,2.2,96,98,(1.95,3.22,1.02),[((1.95,3.05,.23),(.82,.80,.46)),((1.95,3.50,.47),(.86,.24,.94)),((1.52,3.12,.32),(.15,.80,.64)),((2.38,3.12,.32),(.15,.80,.64)),((2,3.2,-.10),(5,5,.2))],cp,60,0.,5,rz=.12)
    gruppo("scala_g",lambda:scala(al,pl),(.78,3.38,.016),(0,0,.42))
    gruppo("sec_g",lambda:secchio(bia,pit,ferro),(-.42,2.42,.020),(0,0,.5));gruppo("sec2",lambda:secchio(mat("sec_n",(.035,.035,.038),.45),mat("bia_p",(.78,.76,.72),.2),ferro),(.18,3.62,.016),(0,0,-.6),.9)
    gruppo("vas_g",lambda:vaschetta(pl,pit),(.22,2.12,.022),(0,0,-.35))
    nap=mat("nap",TERRA,.45);man=mat("man",(.55,.09,.03),.35,0,.3);gruppo("rul_g",lambda:rullo(nap,ferro,man,14000),(.265,2.21,.106),(-1.22,0,-.35+PI))
    m1=mat("latta",(.62,.62,.63),.28,1);gruppo("la1",lambda:latta("l1",(0,0,0),m1,pit,banda=mat("bd",(.75,.72,.66),.4)),(-.86,3.02,.018),(0,0,.4));gruppo("la2",lambda:latta("l2",(0,0,0),m1,None,banda=mat("bd2",TERRA,.4)),(-1.06,3.32,.014),(0,0,1.4));sol("cop",.001,.001,.001,.0004,.0001,m1)
    gruppo("la3",lambda:latta("l3",(0,0,0),m1,mat("bp",(.78,.74,.66),.2),r=.055,h=.12,liv=.09,banda=mat("bd3",(.72,.55,.38),.4)),(.78,3.38,1.605),(0,0,.4))
    leg=legno("leg_p","Wood066",.3,(1,.8,.6),3.2,r=.3,coat=.5);gruppo("pen_g",lambda:pennello(leg,ferro,mat("seto",(.16,.10,.05),.6),pit),(-.87,3.02,.018+.196),(0,0,-.5))
    nas=mat("nastro",(.72,.58,.28),.7)
    for q,c,r in(("n1",(.02,1.98,.022),0),("n2",(-1.02,2.78,.022),0)): tor(q,[(.038,0),(.052,0),(.0525,.001),(.0525,.024),(.052,.025),(.038,.025),(.038,0)],nas,48,c)
    # prolunga appoggiata al muro
    a,b=Vector((-.98,3.72,.02)),Vector((-.80,4.165,1.95));tubo("prol",[tuple(a),tuple(b)],.013,mat("prol_m",(.10,.20,.28),.4));tubo("prol2",[tuple(a),tuple(a.lerp(b,.16))],.016,pl)
    # pezzi di pittura caduti ai piedi del muro
    g=np.random.default_rng(9);V_=[];F_=[]
    for i in range(420):
        x=g.uniform(X0,1.8);y=Y1-.02-abs(g.normal(0,.16));s=g.uniform(.004,.022);a=g.uniform(0,6.28);b_=len(V_);n=5
        for j in range(n): q=a+j*6.28/n;r=s*g.uniform(.6,1.2);V_.append((x+r*math.cos(q),y+r*math.sin(q),.024+g.uniform(0,.008)))
        F_.append(tuple(range(b_,b_+n)))
    mesh("calcinacci",V_,F_,mat("calc",(.62,.54,.38),.8))
    # lampadina nuda
    tubo("filo",cur([(.55,2.7,H),(.552,2.7,2.65),(.548,2.7,2.40)],20),.003,nero);cil("port",(.548,2.7,2.375),.018,.055,nero,24);q=sfera("lampad",(.548,2.7,2.305),.032,mat("vl",(.86,.85,.80),.22,0,.6),32);q.scale.z=1.25
def arredo(ott,nero):
    boc=tela("boucle",(.70,.64,.55),170,.97,.9,.008);sab=tela("sabbia",(.55,.42,.29),500,.9,.3,.01);ros=tela("mattone",(.36,.11,.06),500,.9,.3,.01);oli=tela("oliva",(.20,.21,.12),500,.9,.3,.01);noce=legno("noce_a","Wood066",.8,(1,.86,.72),1.5,r=.3,coat=.25,sat=.8);rov=legno("rov_a","Wood066",.8,(1,.90,.78),3.0,r=.4,sat=.6);cer=mat("ceram",(.74,.70,.63),.35);tra=pbr("traver","Concrete036",1.1,(1.0,.88,.74),r=.4,bump=.2,mult=1.5)
    gruppo("div_g",lambda:divano(boc,((-.92,ros,.25),(-.58,sab,-.1),(.84,oli,-.28)),noce),(.22,3.62,0),(0,0,PI/2),.87)
    g=quadro_astr();P=vuoto("qu",(.22,Y1-.004,1.76),(0,0,-PI/2));figlio(piano("qu_t",1.22,.84,g),P).location.x=.030
    for a,b,w,h in((0,.435,1.29,.03),(0,-.435,1.29,.03),(.63,0,.03,.8398),(-.63,0,.03,.8398)): figlio(box("qu_c",(.02,a,b),(.04,w,h),rov,b=.002),P)
    ta=tela("tapp",(.62,.55,.45),90,.98,1.,.01);sol("tappeto",2.7,1.62,.018,.02,.006,ta,asse="z",c=(.25,2.72,.010));g_=np.random.default_rng(1)
    C=[(.25+s*1.35,2.72+y,.010) for s in(-1,1) for y in g_.uniform(-.80,.80,900)];D=[(s,g_.normal(0,.25),-.05) for s in(-1,1) for _ in range(900)];fibre("frange",C,D,.05,ta,3,.06)
    # tavolino rotondo e oggetti
    tx,ty=.02,2.42;tor("tav",[(0,0),(.20,0),(.215,.012),(.215,.02),(.17,.035),(.095,.12),(.080,.20),(.095,.28),(.19,.335),(.36,.345),(.375,.355),(.375,.378),(.365,.388),(0,.388)],tra,96,(tx,ty,.019));z=.407
    sol("lib1",.24,.31,.030,.004,.002,mat("lc1",(.42,.13,.07),.5),asse="z",c=(tx+.13,ty-.10,z+.015),rz=.45);sol("lib2",.20,.27,.024,.004,.002,mat("lc2",(.66,.60,.49),.5),asse="z",c=(tx+.13,ty-.10,z+.042),rz=.22);tz=tazzina("tz",cer);tz.location=(tx+.12,ty-.10,z+.0545)
    tor("vasetto",[(0,0),(.04,0),(.062,.03),(.070,.07),(.058,.115),(.030,.145),(.026,.165),(.032,.178),(.028,.178),(.022,.165),(0,.16)],mat("cer_t",(.30,.13,.08),.5),56,(tx-.14,ty+.06,z));gambi("rami",(tx-.14,ty+.06,z+.16),.36,(.13,.17,.10),11,4,.045,.55)
    r=random.Random(6);_pianta((-1.04,3.76,0),1.35,cer,mat("fogl",(.030,.085,.035),.35),r,30)
    # lampada da terra
    lx,ly=1.60,3.70;tor("lamp_b",[(0,0),(.13,0),(.135,.006),(.135,.018),(.02,.024),(0,.024)],ott,48,(lx,ly,0));tubo("lamp_a",[(lx,ly,.02),(lx,ly,1.45)],.009,ott);par=mat("para",(.80,.72,.58),.8,0,0,(1,.62,.32),2.2);tor("lamp_p",[(.19,1.32),(.191,1.32),(.150,1.62),(.149,1.62),(.19,1.32)],par,64,(lx,ly,0));luce("lamp_l","POINT",(lx,ly,1.50),14,(1,.66,.36),.05)
    te=lino_tenda("lino",(.80,.74,.64),.45);tenda("t1",.42,2.63,te,6,.042,(X0+.12,1.68,.02),0,1);tenda("t2",.40,2.63,te,6,.042,(X0+.12,3.56,.02),0,5);tubo("bast",[(X0+.12,1.38,2.67),(X0+.12,3.86,2.67)],.012,ott);[sfera("bast_s",(X0+.12,y,2.67),.022,ott,20) for y in(1.38,3.86)]
    # panca bassa in primo piano a destra (solo orizzontale)
    gruppo("polt_g",lambda:[sol("pl_b",.78,.80,.20,.16,.05,oli,asse="z",c=(0,0,.29),bs=6),sol("pl_s",.22,.86,.60,.10,.07,oli,asse="z",c=(-.36,0,.60),bs=6),*[sol("pl_br",.66,.17,.34,.08,.06,oli,asse="z",c=(.02,a,.44),bs=6) for a in(-.42,.42)],cuscino("pl_c",(.05,0,.43),.68,.66,.20,(0,0,0),oli),*[cil("pl_p",(a,b,.09),.018,.18,noce,12) for a in(-.3,.3) for b in(-.3,.3)]],(2.32,3.02,0),(0,0,-2.35),.92)
def cam_sogg(S,oriz):
    cam=bpy.data.objects.new("cam",bpy.data.cameras.new("cam"));link(cam);S.camera=cam;ang=math.radians(11.5);da=Vector((.90,-1.0,1.32));mira(cam,da,da+Vector((-math.sin(ang),math.cos(ang),0)));d=cam.data;d.sensor_fit="HORIZONTAL" if oriz else "VERTICAL";d.sensor_width=d.sensor_height=36
    d.lens=18/math.tan(math.radians(30.5 if oriz else 24.5));d.shift_y=-.045 if oriz else -.035;d.clip_start=.05;return cam
# ------------------------------------------------ dettagli
def cam_d(S,da,a,lens,f,fuoco):
    cam=bpy.data.objects.new("cam",bpy.data.cameras.new("cam"));link(cam);S.camera=cam;cam.data.sensor_fit="VERTICAL";cam.data.sensor_width=cam.data.sensor_height=36;cam.data.clip_start=.02;mira(cam,da,a,lens,f,fuoco)
def d1(S):
    k=1100;w,h=int(1.6*k),int(1.6*k);x=(-.8+np.arange(w)/k)[None,:];z=(np.arange(h)/k)[:,None];fin=nz(h,w,1.0,2);med=nz(h,w,2.2,3);str_=nz(h,w,1.5,4,ax=1.,az=.06);bu_=nz(h,w,.6,6);RZ=.80
    e=.006*str_+.003*fin;vec=ss(-(x+.075+e+.02*np.clip(str_,0,3)*ss(z,.8,1.4)),0,.002);col=ss(np.minimum(np.minimum(x+.125+e,.125-x+e),RZ-z+.012*str_),0,.002);sc=ss(z,RZ-.02,RZ-.30);sec=np.clip((str_*.55+fin*.35+1.9-1.3*sc*0),0,1);col=col*ss(sec,.05,.25)
    pz=np.maximum(vec,col);fr_=col;C=s2(226,221,211)*(1+.012*med+.01*fin)[...,None];tv=s2(190,128,98);tf=s2(170,102,74);C=C*(1-vec[...,None])+tv*(1+.02*med+.012*bu_)[...,None]*vec[...,None];C=C*(1-fr_[...,None])+tf*(1+.025*str_+.015*bu_)[...,None]*fr_[...,None]
    bordo=np.exp(-((x-.120+e)/.003)**2)+np.exp(-((x+.120+e)/.003)**2);D=.35+.02*fin*(1-pz)+pz*.10+pz*.060*nz(h,w,1.7,9)*(1+.9*fr_)+.14*bordo*fr_;R=.72*(1-pz)+.52*pz;R=R*(1-fr_)+(.20+.04*np.clip(med,-1,1))*fr_
    m=mat_img("fresca",C,R,D,.0035,(-.8,0),(1.6,1.6));mesh("muro",[(-.8,0,0),(.8,0,0),(.8,0,1.6),(-.8,0,1.6)],[(0,1,2,3)],m)
    nap=pittura("nap",tuple(np.array(TERRA)*.95),.30);fe=mat("ferro",(.66,.66,.67),.18,1);man=mat("man",(.03,.032,.035),.42,0,.2);gruppo("r",lambda:rullo(nap,fe,man,52000),(0,-.036,RZ))
    pit=pittura("pit",tuple(np.array(TERRA)*.8));g=random.Random(3)
    for i in range(70): r=g.choice((.0008,.0012,.0018,.0028))*g.uniform(.7,1.2);q=sfera("sch",(g.uniform(.13,.42),-.0004,RZ+g.gauss(0,.16)),r,pit,10);q.scale.y=.45
    for a,l in((.1235,.05),): zz=RZ-.05-g.random()*.1;tubo("col",[(a,-.001,zz),(a+.0006,-.0012,zz-l)],.0016,pit);sfera("cg",(a+.0006,-.0014,zz-l),.0027,pit,12)
    luce("chiave","AREA",(-1.5,-.62,1.55),30,(1,.90,.76),.7,1.2,guarda=(0,0,.72));luce("ri","AREA",(1.2,-1.8,.9),16,(.85,.92,1),1.6,1.6,guarda=(0,0,.7));luce("con","AREA",(.5,-.5,1.7),7,(1,.97,.92),.4,.4,guarda=(0,0,.75));mondo(S,HD+"apartment.exr",.35)
    cam_d(S,(-.40,-.80,.66),(.018,-.03,.715),62,5.6,(0,-.07,.80))
def d2(S):
    leg=intonaco("smalto",(.80,.78,.74),3,.3,.05,.02);mur=intonaco("nuova",TERRA,2.,.5,.25,.03);mesh("muro",[(-1.5,.42,0),(1.5,.42,0),(1.5,.42,1.5),(-1.5,.42,1.5)],[(0,1,2,3)],mur);B=Costr("bat");profilo(B,[(.016,0),(.016,.105),(.013,.118),(.006,.124),(.006,.132),(0,.134)],(-1.5,.42,0),(1.5,.42,0),(0,-1,0),leg);B.fine()
    nas=mat("nastro",(.10,.26,.42),.6);sol("nas",2.6,.032,.0010,.001,.0003,nas,c=(0,.42-.0165,.113),rz=-PI/2)
    spina("parquet",-1.6,1.6,-1.4,.45,parquet("pa",PI/4,.35),parquet("pb",-PI/4,.35),.09,5);box("sotto",(0,0,-.04),(4,4,.06),nas)
    n=150;N=nz(n,n,2.7,7);N2=nz(n,n,1.9,8,ax=1.,az=.3);V_=[];
    for j in range(n):
        for i in range(n): x,y=(i/(n-1)-.5)*1.9,(j/(n-1)-.5)*1.15;fo=1-.93*math.exp(-((x-.0)**2+(y+.09)**2)/.045);hh=(.013*abs(N[j,i])**1.1+.010*max(0,1-abs(N2[j,i])*2.2))*fo;V_.append((x+.05*N[j,i]*.3,y-.24+.02*N2[j,i]*.5,.004+hh))
    o=mesh("telo",V_,[(j*n+i,j*n+i+1,(j+1)*n+i+1,(j+1)*n+i) for j in range(n-1) for i in range(n-1)],cotone("cot"),liscio=True);k=o.modifiers.new("s","SUBSURF");k.levels=k.render_levels=1
    pit=pittura("pit",TERRA,.07);m1=metallo("latta",(.68,.68,.69),.24);latta("l",(0,-.32,.006),m1,pit,.082,.185,.158,mat("bd",(.80,.77,.71),.35))
    g=random.Random(8);cx,cy=0,-.32
    for a,l,rr in((-2.05,.105,.0036),(-1.90,.045,.0028),(-1.20,.075,.0032),(-.75,.035,.0025),(-2.6,.06,.003)):
        r=.0845;P=[((r-.010)*math.cos(a),cy+(r-.010)*math.sin(a),.1905),((r+.001)*math.cos(a),cy+(r+.001)*math.sin(a),.1925),((r+.0032)*math.cos(a),cy+(r+.0032)*math.sin(a),.187)]+[((r-.0003)*math.cos(a+.012*math.sin(j*.9)),cy+(r-.0003)*math.sin(a+.012*math.sin(j*.9)),.178-j/8*l) for j in range(9)];tubo("cola",cur(P,40),rr*.8,pit);q=sfera("cg",P[-1],rr*1.25,pit,16);q.scale.z=1.5
    q=tor("labbro",[(.0715,.1865),(.0725,.1895),(.076,.1893),(.0795,.1905),(.083,.1925),(.0848,.1915)],pit,72,(0,cy,0))
    leg2=legno("leg_p","Wood066",.35,(1,.78,.56),3.4,r=.25,coat=.8);fe=mat("fe",(.70,.68,.64),.2,1);gruppo("pen",lambda:pennello(leg2,fe,mat("set",(.12,.07,.035),.5),pit,.062,n=7500),(-.012,cy-.004,.2025),(0,0,-.62),1.12)
    P=[(.079,-.373,.196),(.0795,-.3733,.176)];tubo("goc",P,.0011,pit);q=sfera("gocc",(.0795,-.3733,.172),.0036,pit,16);q.scale.z=1.4
    na2=mat("nas2",(.12,.30,.46),.55);tor("rot",[(.038,0),(.050,0),(.0505,.001),(.0505,.029),(.050,.030),(.038,.030),(.038,0)],na2,64,(.20,-.42,.020));tor("rot_i",[(.0375,.0005),(.0382,.0005),(.0382,.0295),(.0375,.0295),(.0375,.0005)],mat("carto",(.42,.30,.18),.8),64,(.20,-.42,.020))
    latta("l2",(-.27,-.12,.012),m1,mat("cre",(.80,.74,.63),.1,0,.5),.062,.135,.11,mat("bd2",(.55,.36,.24),.35))
    for l in(luce("chiave","AREA",(-1.3,-.35,.95),46,(1,.86,.68),.45,.7,guarda=(0,-.3,.1)),luce("ri","AREA",(1.3,-1.5,.9),6,(.86,.93,1),1.4,1.2,guarda=(0,-.3,.1)),luce("alto","AREA",(.2,-.5,1.6),6,(1,.96,.9),.7,.7,guarda=(0,-.3,.1))): l.visible_camera=False
    mondo(S,HD+"apartment.exr",.4);cam_d(S,(.10,-1.02,.47),(.005,-.30,.128),58,5,(0,-.38,.19))
def d3(S):
    tav=legno("tavolo","Wood066",.42,(1,.90,.76),2.9,r=.38,coat=.15,sat=.62,bump=.12);sol("tav",2.0,1.6,.04,.01,.004,tav,asse="z",c=(0,.2,-.02))
    pal=[(240,226,204),(232,208,178),(224,188,150),(214,166,124),(202,146,108),(190,126,94),(176,104,76),(154,84,62),(128,66,52),(100,56,48),(120,104,84),(142,132,104),(168,160,134),(196,190,170)]
    lin=lambda c:tuple(((v/255+.055)/1.055)**2.4 for v in c);car=mat("cartoncino",(.82,.80,.76),.55);n=len(pal)
    def carta(i,c,rz,z,P0):
        def f():
            sol("ca",.060,.190,.0011,.004,.0003,car,asse="z",c=(0,.095,0))
            for j in range(4): k=1.12-.17*j;c2=[min(255,v*k+(14 if j==0 else 0)) for v in c];sol("cc",.054,.0385,.0004,.0015,.0001,mat(f"tin{i}{j}",lin(c2),.42),asse="z",c=(0,.034+.0415*j,.0007))
        gruppo("carta",f,(P0[0],P0[1],z),(0,.004*math.sin(i),rz))
    P0=(-.045,-.10)
    for i,c in enumerate(pal): carta(i,c,1.02-i*.150,.0012+.0016*i,P0)
    ot=mat("ottone",(.66,.46,.22),.22,1);cil("perno",(P0[0],P0[1]+.012,.0145),.0055,.028,ot,28);sfera("perno_s",(P0[0],P0[1]+.012,.0285),.0052,ot,20).scale.z=.4
    for (x,y),c in zip(((.122,-.128),(.150,.118),(.070,.172)),((190,126,94),(232,208,178),(120,104,84))): pm=pittura(f"pv{c[0]}",lin(c),.08);tor("vas",[(0,0),(.030,0),(.033,.003),(.033,.040),(.031,.043),(.0315,.050),(.0295,.050),(.0290,.043),(.0305,.040),(.0305,.004),(0,.003)],mat(f"vj{c[0]}",(.80,.78,.73),.2,0,.5),56,(x,y,.0005));tor("vas_p",[(0,.0035),(.0298,.0035),(.0302,.006),(.0302,.0335),(.029,.032),(0,.0315)],pm,56,(x,y,.0005))
    leg2=legno("leg_p","Wood066",.35,(1,.78,.56),3.4,r=.25,coat=.8);fe=mat("fe",(.70,.68,.64),.2,1);gruppo("pen",lambda:pennello(leg2,fe,mat("set",(.42,.30,.18),.5),pittura("pit"),.040,False,n=5000),(-.095,.170,.0095),(0,0,.33),.95)
    sole("sole",(.62,.38,-.62),7,(1,.80,.58),1.6);P=gambi("ombra",(-.98,-.50,.55),.62,(.08,.12,.06),12,4,.075,.9);P.visible_camera=False
    for l in(luce("ch","AREA",(-1.0,.9,1.0),12,(1,.93,.84),1,1,guarda=(0,0,0)),luce("ri","AREA",(1.2,-.6,1.0),7,(.88,.93,1),1,1,guarda=(0,0,0))): l.visible_camera=False
    mondo(S,HD+"apartment.exr",.4);cam_d(S,(.03,-.50,.50),(.0,.012,.0),50,7,(.0,.02,.015))
# ------------------------------------------------ resa
CHIAVE=dict(prima=.20,prima_l=.20,dopo=.27,dopo_l=.27,d1=.24,d2=.27,d3=.24);KB=dict(prima=230,dopo=230,prima_l=230,dopo_l=230)
def rifinisci(i):
    from PIL import ImageFilter,ImageEnhance
    return ImageEnhance.Contrast(i.filter(ImageFilter.UnsharpMask(1.6,70,2))).enhance(1.07)
def rendi(S,nome,wh,sc,sp):
    w,h=int(wh[0]*sc),int(wh[1]*sc);cicli(S,w,h,sp,4,False);c=S.cycles;c.diffuse_bounces=3;c.max_bounces=5;c.adaptive_threshold=.05;c.sample_clamp_indirect=4;c.use_light_tree=True;f=f"/dev/shm/imb_{os.getpid()}.exr";S.render.filepath=f;t=time.time();bpy.ops.render.render(write_still=True)
    im=bpy.data.images.load(f);im.colorspace_settings.name="Non-Color";a=np.empty(w*h*4,np.float32);im.pixels.foreach_get(a);bpy.data.images.remove(im);a=a.reshape(h,w,4)[...,:3];Y=np.clip(a@np.array([.2126,.7152,.0722],np.float32),1e-4,4);med=float(np.exp(np.log(Y).mean()));esp=math.log2(CHIAVE[nome]/med)
    i=sviluppa(f,esp=esp,bloom=.07,sat=1.10,contr=1.10,grana=.004,vign=.16);os.remove(f)
    if sc<1: i.save(CACHE+nome+".png")
    else:
        i.save(CACHE+nome+"_f.png");i=rifinisci(i);q=90
        while True:
            i.save(OUT+nome+".webp",quality=q,method=6);kb=os.path.getsize(OUT+nome+".webp")/1024
            if kb<KB.get(nome,160) or q<50: break
            q-=4
        print(nome,round(kb),"KB q",q)
    print(f"FOTO {nome} {w}x{h} {time.time()-t:.0f}s esp {esp:.2f}",flush=True)
def profondita(S,nome,wh):
    m=bpy.data.materials.new("Z");m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");t.links.new(t.nodes.new("ShaderNodeCameraData").outputs["View Z Depth"],e.inputs[0]);t.links.new(e.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE";V=bpy.context.view_layer;V.material_override=m;w,h=wh;cicli(S,w,h,4,0,False);S.cycles.use_denoising=False;S.cycles.use_adaptive_sampling=False
    f=f"/dev/shm/imbz_{os.getpid()}.exr";S.render.filepath=f;bpy.ops.render.render(write_still=True);V.material_override=None;im=bpy.data.images.load(f);im.colorspace_settings.name="Non-Color";a=np.empty(w*h*4,np.float32);im.pixels.foreach_get(a);bpy.data.images.remove(im);os.remove(f);z=np.clip(a.reshape(h,w,4)[::-1,:,0],1.2,12);d=1/z;lo,hi=np.percentile(d,.5),np.percentile(d,99.5);d=np.clip((d-lo)/(hi-lo),0,1);Image.fromarray((d*255+.5).astype(np.uint8)).save(OUT+nome+".webp",quality=88,method=6);print("PROF",nome,flush=True)
if __name__=="__main__":
    a=sys.argv[1:];cosa=a[0].split(",");sc=float(a[1]) if len(a)>1 else 1.;sp=int(a[2]) if len(a)>2 else 28
    V_,O_,D_=(864,1296),(1440,900),(864,1080)
    for gr,fai in((("prima","prima_l"),lambda:soggiorno(False)),(("dopo","prof","dopo_l","prof_l"),lambda:soggiorno(True)),(("d1",),None),(("d2",),None),(("d3",),None)):
        k=[c for c in cosa if c in gr]
        if not k: continue
        S=reset();t=time.time()
        if fai: fai()
        else: globals()[gr[0]](S)
        print("scena",gr[0],round(time.time()-t,1),"s",flush=True)
        for c in k:
            if fai: [bpy.data.objects.remove(o,do_unlink=True) for o in list(bpy.data.objects) if o.type=="CAMERA"];cam_sogg(S,c.endswith("_l"))
            if c.startswith("prof"): profondita(S,c,(960,600) if c.endswith("_l") else (540,810))
            else: rendi(S,c,D_ if c[0]=="d" and c[1].isdigit() else O_ if c.endswith("_l") else V_,sc,sp)
