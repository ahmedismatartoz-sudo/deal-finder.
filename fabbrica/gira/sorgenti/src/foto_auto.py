"""foto_auto.py nomi larghezza campioni cartella : foto g1..g5 (Classe G nel cortile di casa a Monza). Es: ./blender.sh $PWD/src/foto_auto.py g1,g4 1600 48 $PWD/foto_nuove"""
import sys,os;Q=os.path.dirname(os.path.abspath(__file__));sys.argv.insert(1,Q);sys.path.insert(0,Q)
from mondo import *
from set_auto import *
from set_auto_geo import *
nomi,w,sp,out=sys.argv[2].split(","),int(sys.argv[3]),int(sys.argv[4]),sys.argv[5];h=round(w*10/16);os.makedirs(out,exist_ok=True)
S=reset();cicli(S,w,h,sp,blur=False);c=S.cycles;c.max_bounces=6;c.diffuse_bounces=3;c.glossy_bounces=4;c.transparent_max_bounces=14;c.sample_clamp_indirect=4
r=random.Random(5)
def foglie(n,centri,mis,m,piatte=False):
    """tante foglioline vere (6 lati, piegate) in una mesh sola; centri = funzione → (posizione, normale)"""
    V=[];F=[]
    for i in range(n):
        p,n_=centri();p=Vector(p);n_=(Vector(n_)+Vector((r.uniform(-.7,.7),r.uniform(-.7,.7),r.uniform(-.5,.8)))*(.25 if piatte else .8)).normalized();a=n_.orthogonal().normalized();a.rotate(Quaternion(n_,r.uniform(0,6.28)));b=n_.cross(a);l=mis*r.uniform(.6,1.3);k=len(V)
        V+=[p-a*l,p-a*l*.3+b*l*.42+n_*l*.16,p+a*l*.45+b*l*.34+n_*l*.14,p+a*l,p+a*l*.45-b*l*.34+n_*l*.14,p-a*l*.3-b*l*.42+n_*l*.16];F+=[(k,k+1,k+2,k+3),(k,k+3,k+4,k+5)]
    return mesh("foglie",V,F,m,liscio=True)
def verde(n,c1,c2):
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry");rr=rampa(t,g.outputs["Random Per Island"],[(0,c1),(1,c2)]);t.links.new(rr.outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.42;b.inputs["Subsurface Weight"].default_value=0;return m
def cortile():
    mondo(S,A+"/hdri/park.exr",1.05,rz=2.2);t=S.world.node_tree;bg=t.nodes["Background"];sr=bg.inputs[0].links[0].from_socket;hs=t.nodes.new("ShaderNodeHueSaturation");hs.inputs["Saturation"].default_value=.30;t.links.new(sr,hs.inputs["Color"]);ca=t.nodes.new("ShaderNodeMix");ca.data_type="RGBA";ca.blend_type="MULTIPLY";ca.inputs[0].default_value=1;ca.inputs[7].default_value=(1.10,1.0,.88,1);t.links.new(hs.outputs[0],ca.inputs[6]);lp=t.nodes.new("ShaderNodeLightPath");mx=t.nodes.new("ShaderNodeMix");mx.data_type="RGBA";t.links.new(lp.outputs["Is Camera Ray"],mx.inputs[0]);t.links.new(ca.outputs[2],mx.inputs[6]);t.links.new(sr,mx.inputs[7]);t.links.new(mx.outputs[2],bg.inputs[0])
    so=luce("sole","SUN",(6.5,-8.5,5.2),3.4,(1,.86,.70),.2,guarda=(0,0,0));so.data.angle=math.radians(1.1)
    pav=pbr("autobloccanti","PavingStones109",2.4,(.74,.71,.66),r=.80,bump=.7,macchie=.35);mesh("corte",[(-26,-22,0),(26,-22,0),(26,20,0),(-26,20,0)],[(0,1,2,3)],pav)
    into=pbr("intonaco","PaintedPlaster017",3.0,(.83,.74,.58),bump=.35,macchie=.22,r=.88);zoc=pbr("zoccolo","Concrete032",1.6,(.46,.45,.43),r=.85,bump=.5);leg=pbr("portone","Planks021",1.5,(.62,.36,.20),r=.45,bump=.25);teg=pbr("coppi","RoofingTiles013B",2.0,(.62,.36,.26),r=.85,bump=.9)
    bia=mat("bianco_s",(.72,.71,.68),.5);per=mat("persiana",(.018,.060,.040),.42,0,.25);ram=mat("lattoneria",(.20,.115,.075),.38,.85);fer=mat("ferro",(.018,.019,.02),.45,.6);vt=mat("vetro_c",(.02,.025,.03),.04,0,1);cot=pbr("cotto","PaintedPlaster015",.6,(.56,.24,.13),r=.85,bump=.3);pie=mat("pietra",(.42,.41,.39),.7);Y=4.3;p=Pz("casa")
    def B(c,s,m,rr=.004,n=2,rot=None): q=scat(c,s,rr,n,rot);p.metti(q[0],q[1],m,q[2])
    B((-1.0,Y+3,2.95),(17.0,6,5.9),into,.01);B((-1.0,Y-.025,.30),(17.08,.09,.60),zoc,.012);B((-1.0,Y-.035,.615),(17.10,.11,.03),pie,.008);B((-1.0,Y+2.6,6.02),(18.4,7.0,.16),leg,.02);B((-1.0,Y-.95,6.09),(18.4,.10,.26),leg,.01)
    for i in range(31): B((-9.9+i*.6,Y-.55,5.90),(.10,.95,.12),leg,.008)
    B((-1.0,Y+2.55,6.55),(18.6,7.4,.10),teg,.01,2,Euler((.24,0,0)));p.metti(*tubetto(np.array([(-10.2,Y-1.06,5.98),(8.2,Y-1.06,5.98)]),.075,16),ram);[p.metti(*tubetto(np.array([(x,Y-1.02,5.92),(x,Y-.5,5.75),(x,Y-.075,5.55),(x,Y-.075,.05)]),.045,16),ram) for x in(.55,7.2)];[B((x,Y-.05,z),(.13,.05,.025),ram) for x in(.55,7.2) for z in(1.2,3.0,4.8)]
    # portone del garage a sezioni
    gx=-2.35;B((gx,Y-.03,1.20),(3.05,.10,2.52),bia,.01);B((gx,Y-.045,1.15),(2.76,.10,2.32),fer,.004);[B((gx,Y-.075,.245+i*.460),(2.72,.07,.450),leg,.010,3) for i in range(5)];[B((gx-.90+j*.60,Y-.113,.245+i*.460),(.50,.012,.31),leg,.006,2) for i in range(5) for j in range(4)];B((gx,Y-.125,.98),(.16,.04,.030),fer,.008);B((gx,Y-.18,.012),(3.1,.40,.024),pie,.005)
    def finestra(x,z,l=1.10,a=1.45):
        B((x,Y+.02,z),(l+.12,.12,a+.12),bia,.01);B((x,Y-.02,z),(l-.06,.10,a-.06),vt,.003);[B((x+k*(l/2-.05),Y-.05,z),(.07,.08,a),bia,.008) for k in(-1,1)];[B((x,Y-.05,z+k*(a/2-.035)),(l,.08,.07),bia,.008) for k in(-1,1)];B((x,Y-.055,z),(.09,.08,a),bia,.008);B((x,Y-.10,z-a/2-.07),(l+.30,.26,.06),pie,.01)
        for k in(-1,1):
            cx=x+k*(l+.02);w2=l/2-.02;[B((cx+j*(w2/2-.03),Y-.055,z),(.060,.045,a),per,.006) for j in(-1,1)];[B((cx,Y-.055,z+j*(a/2-.035)),(w2,.045,.07),per,.006) for j in(-1,0,1)];[B((cx,Y-.055,z-a/2+.10+i*(a-.2)/25),(w2-.10,.030,.030),per,.003,1,Euler((.65,0,0))) for i in range(26)];[B((x+k*(l/2+.035),Y-.075,z+j*a*.33),(.07,.03,.04),fer,.004) for j in(-1,1)]
    for x,z in((2.35,1.72),(5.4,1.72),(-6.6,1.72),(-6.6,4.25),(-2.35,4.25),(2.35,4.25),(5.4,4.25)): finestra(x,z)
    B((-4.25,Y-.06,2.05),(.12,.10,.20),fer,.02);B((-4.25,Y-.14,2.05),(.10,.12,.16),emis("lume",(1,.72,.42),5),.03);p.fine()
    # muretto, siepe, cancello, vasi, foglie cadute
    fo=verde("siepe_f",(.010,.030,.007),(.055,.110,.022));bu=mat("siepe_b",(.004,.009,.003),.9);sec=verde("secche",(.16,.060,.012),(.42,.22,.040))
    for x0,x1,y0,y1 in((-15.5,-14.6,-9,10),(9.4,10.3,-1.5,12),(-15,-9.6,8.8,9.7)):
        cx,cy,lx,ly=(x0+x1)/2,(y0+y1)/2,x1-x0,y1-y0;q=Pz("mur");k=scat((cx,cy,.42),(lx+.05,ly+.05,.84),.01,2);q.metti(k[0],k[1],into,k[2]);k=scat((cx,cy,.87),(lx+.15,ly+.15,.07),.01,2);q.metti(k[0],k[1],pie,k[2]);k=scat((cx,cy,1.62),(lx-.12,ly-.12,1.42),.05,2);q.metti(k[0],k[1],bu,k[2]);q.fine()
        def cen(cx=cx,cy=cy,lx=lx,ly=ly):
            f=r.random()
            if f<.18: return (cx+r.uniform(-.5,.5)*lx,cy+r.uniform(-.5,.5)*ly,2.34+r.uniform(-.05,.07)),(0,0,1)
            if lx<ly: s=r.choice((-1,1));return (cx+s*lx/2+r.uniform(-.06,.04),cy+r.uniform(-.5,.5)*ly,r.uniform(.92,2.36)),(s,0,.3)
            s=r.choice((-1,1));return (cx+r.uniform(-.5,.5)*lx,cy+s*ly/2+r.uniform(-.06,.04),r.uniform(.92,2.36)),(0,s,.3)
        foglie(int(1500*max(lx,ly)),cen,.034,fo)
    for x in(-.10,4.0,-4.75):
        q=Pz("vaso");q.metti(*giro([(0,.0),(.17,.0),(.185,.02),(.235,.36),(.262,.365),(.265,.425),(.235,.43),(.225,.38),(0,.37)],40,(x,Y-.42,0),(0,0,1)),cot);q.fine();sfera("bosso",(x,Y-.42,.74),.30,bu,20);foglie(2600,lambda x=x:(lambda d:((x+d.x*.335,Y-.42+d.y*.335,.74+d.z*.335),d))(Vector((r.gauss(0,1),r.gauss(0,1),r.gauss(0,1))).normalized()),.020,fo)
    foglie(230,lambda:((r.uniform(-9,9),r.choice((r.uniform(2.2,4.1),r.uniform(-7,4))),.012),(0,0,1)),.036,sec,True)
VI=dict(g1=((5.05,-3.95,1.52),(.32,-.05,.84),32,(1.9,-.75,.9),1.2),g2=((.15,-7.1,1.42),(-.02,0,.92),36,(0,-.8,.9),-.5),g3=((-5.05,-3.75,1.58),(-.30,-.05,.88),32,(-1.8,-.7,.9),-1.0),g4=((3.62,-1.62,1.12),(2.02,-.26,.83),32,(2.2,-.60,.87),1.5),g5=((-.66,.03,1.46),(.55,.05,1.115),18.5,(.45,.2,1.15),.6))
cortile();P,D=classe_g();D["sterza"](-.30);[setattr(q.rotation_euler,"y",a) for q,a in zip(D["ruote"],(.4,1.0,.8,.2))];D["accendi"](0,.0);forza(D["tav"].ros,.0)
cam=link(bpy.data.objects.new("c",bpy.data.cameras.new("c")));S.camera=cam;cam.data.clip_start=.02;fi=luce("dentro","AREA",(-.20,0,1.80),0,(1,.95,.88),1.3,.95,guarda=(-.20,0,0));fi.visible_camera=False;fi.visible_glossy=False;print("PRONTA",len(bpy.data.objects),flush=True)
for n in nomi:
    d,a,l,f,ro=VI[n];D["sterza"](0 if n in("g2","g5") else -.30);D["accendi"](.0,.75 if n in("g1","g4") else 0);[setattr(x.data,"energy",0) for x in D["fari"]["luci"]];forza(D["fari"]["lente"],8 if n in("g1","g4") else 0)
    fi.data.energy=11 if n=="g5" else 1.2;mira(cam,d,a,l,11 if n!="g4" else 7,f,ro);fotogramma(S,f"{out}/{n}.jpg",esp=.32 if n!="g5" else 1.25,bloom=.035,sat=1.08,contr=1.10,grana=.004,vign=.10,q=94)
