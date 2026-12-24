"""monete.py: orologio vero (acciaio, vetro, ingranaggi d'ottone) che si frantuma in monete d'oro e d'argento. Copione 100-104 (scena 9); ripresa vera 101,9-103,9. Unita' = decimetri circa, piano a z=0, orologio in piedi che guarda -Y"""
from mondo import *
class Monete(Scatto):
    svil=dict(esp=.40,bloom=.11,sat=1.12,contr=1.12,grana=.002)
    T0=102.22
    def __init__(s,w,h,sp,blur=True):
        t0=time.time();S=s.S=reset();cicli(S,w,h,sp,blur=blur);S.cycles.max_bounces=6;S.cycles.glossy_bounces=4;S.cycles.transparent_max_bounces=14;rn=random.Random(3);s.cam=camera(S);mondo(S,A+"/hdri/studio.exr",.16,rz=1.2)
        acc=s.acc=mat("acciaio",(.62,.63,.65),.13,1);spz=mat("spazzolato",(.50,.51,.53),.32,1);ott=mat("ottone",(.86,.58,.22),.18,1);ott2=mat("ottone2",(.72,.44,.15),.28,1);nero=mat("nero",(.010,.011,.013),.22,.2,.6);smalto=mat("smalto",(.78,.77,.73),.22,0,.8);blu=mat("blu_acc",(.02,.10,.55),.12,1);rub=mat("rubino",(.45,.01,.05),.05,0,1);bia=emis("lume",(.85,.93,1),2.2)
        m,t,b=nodi("oro");ob=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];f=rumore(t,16,4,.65,ob).outputs[0];b.inputs["Metallic"].default_value=1;b.inputs["Base Color"].default_value=(1.,.62,.20,1);t.links.new(_mat(t,"MULTIPLY_ADD",f,.22,.08,cl_=True),b.inputs["Roughness"]);bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.03;bu.inputs["Distance"].default_value=.001;t.links.new(rumore(t,60,3,.6,ob).outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);oro=m;arg=m.copy();arg.name="argento";arg.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value=(.86,.87,.89,1)
        # piano di noce scuro laccato, polvere, bordo e sfondo di studio con palline di luce
        m,t,b=nodi("piano");g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(.16,)*3;t.links.new(g,mp.inputs[0]);c=_mix(t,"MULTIPLY",1.,_img(t,"Wood066_C.jpg",vec=mp.outputs[0]).outputs[0],(.16,.13,.12));t.links.new(c,b.inputs["Base Color"]);f=rumore(t,1.6,5,.65,g).outputs[0];t.links.new(_mat(t,"MULTIPLY_ADD",f,.34,.02,cl_=True),b.inputs["Roughness"]);b.inputs["Coat Weight"].default_value=.7;b.inputs["Coat Roughness"].default_value=.06;mesh("piano",[(-30,-20,0),(30,-20,0),(30,14,0),(-30,14,0)],[(0,1,2,3)],m)
        mesh("fondo",[(-60,40,-10),(60,40,-10),(60,40,40),(-60,40,40)],[(0,1,2,3)],mat("fon",(.004,.004,.005),.8))
        for i in range(46): x=rn.uniform(-20,20);sfera("bokeh",(x,rn.uniform(20,36),rn.uniform(.5,17)),rn.uniform(.08,.20),emis("bk",rn.choice(((1,.62,.30),(1,.75,.48),(.70,.82,1))),rn.uniform(8,26)),10)
        luce("chiave","AREA",(-5.5,-4.5,8.5),900,(1,.96,.90),2.4,5,guarda=(0,0,1.8));luce("taglio","AREA",(6.5,2.5,5),750,(.60,.76,1),1.2,5,guarda=(0,0,1.6));luce("caldo","AREA",(-6,4.5,2.6),420,(1,.58,.26),3,1.2,guarda=(0,0,1.2));l=luce("striscia","AREA",(0,-1,9),260,(1,1,1),.5,7,guarda=(0,0,1))
        # --- orologio: centro a z=R+.35, raggio 2
        R=s.R=2.0;cz=s.cz=R+.42;s.pez=[]
        def gira(n,prof,mt,seg=96,a0=0,a1=2*math.pi):
            """settore di solido di rotazione attorno a Y; prof=[(r,y)], chiuso"""
            vs=[];k=len(prof);tot=abs(a1-a0)>6.28;N=seg if tot else seg+1
            for i in range(N):
                a=a0+(a1-a0)*i/seg
                for r,y in prof: vs.append((r*math.cos(a),y,r*math.sin(a)))
            fs=[(i*k+j,i*k+(j+1)%k,((i+1)%N)*k+(j+1)%k,((i+1)%N)*k+j) for i in range(seg) for j in range(k)]
            if not tot: fs+=[tuple(range(k)),tuple(range((N-1)*k+k-1,(N-1)*k-1,-1))]
            o=mesh(n,vs,fs,mt,liscio=True);o.modifiers.new("e","EDGE_SPLIT").split_angle=math.radians(32);return o
        def pezzo(o,r,a,v=1.,tipo="p"): s.pez.append(dict(o=o,r=r,a=a,v=v*rn.uniform(.7,1.3),rx=rn.uniform(-9,9),ry=rn.uniform(-9,9),rz=rn.uniform(-7,7),vy=rn.uniform(-3.2,1.4),tipo=tipo,b=Vector((0,0,cz))))
        cassa=[(1.86,-.30),(1.92,-.38),(2.02,-.36),(2.12,-.22),(2.16,0),(2.12,.24),(2.0,.36),(1.80,.38),(1.80,.30),(1.86,.10)];ghi=[(1.70,-.40),(1.74,-.46),(1.90,-.45),(1.95,-.38),(1.86,-.30),(1.70,-.32)]
        for i in range(12): a,b_=i*math.pi/6,(i+1)*math.pi/6;pezzo(gira("cassa",cassa,spz,10,a,b_),2,(a+b_)/2);pezzo(gira("ghiera",ghi,acc,10,a+.2,b_+.2),1.8,(a+b_)/2+.2,1.2)
        # quadrante ad anello, minuteria in rilievo, indici, numeri
        for i in range(8): a,b_=i*math.pi/4,(i+1)*math.pi/4;pezzo(gira("quad",[(.98,-.02),(1.80,-.02),(1.80,.03),(.98,.03)],smalto,12,a,b_),1.4,(a+b_)/2,1.1)
        for i in range(60):
            a=i*math.pi/30;h=i%5==0;l_=.26 if h else .10;o=box("ind",(0,0,0),(.055 if h else .014,.035,l_),nero,.006 if h else 0);o.location=((1.66-l_/2)*math.sin(a),-.045,cz+(1.66-l_/2)*math.cos(a));o.rotation_euler=(0,a,0);s.pez.append(dict(o=o,r=1.5,a=math.pi/2-a,v=rn.uniform(.9,1.9),rx=rn.uniform(-14,14),ry=rn.uniform(-14,14),rz=rn.uniform(-9,9),vy=rn.uniform(-4,1),tipo="i",b=o.location.copy()))
        for i in range(9): a,b_=i*2*math.pi/9,(i+1)*2*math.pi/9;pezzo(gira("fondello",[(.02,.20),(1.84,.20),(1.84,.26),(.02,.26)],ott2,10,a,b_),1.1,(a+b_)/2,1.1);s.pez[-1]["vy"]=rn.uniform(1,4)
        for i,(r0,r1) in enumerate(((.98,1.03),(.60,.62))): o=gira(f"anello{i}",[(r0,-.05),(r1,-.05),(r1,.04),(r0,.04)],ott,64);pezzo(o,.4,i*2.,1.)
        # ingranaggi veri: denti, razze, perno, rubino
        s.ing=[]
        def ingr(n,x,z,r,den,y,mt,vel,razze=5):
            B=Costr(n);k=den*4;d=.08;e=[r*(1.0 if (i%4) in(1,2) else .90) for i in range(k)];an=[2*math.pi*i/k for i in range(k)];ri=r*.72
            for y0 in(-d/2,d/2): B.facce([(e[i]*math.cos(an[i]),y0,e[i]*math.sin(an[i])) for i in range(k)]+[(ri*math.cos(q),y0,ri*math.sin(q)) for q in an],[(i,(i+1)%k,k+(i+1)%k,k+i) for i in range(k)],mt)
            B.facce([(e[i]*math.cos(an[i]),y0,e[i]*math.sin(an[i])) for y0 in(-d/2,d/2) for i in range(k)],[(i,(i+1)%k,k+(i+1)%k,k+i) for i in range(k)],mt);B.facce([(ri*math.cos(q),y0,ri*math.sin(q)) for y0 in(-d/2,d/2) for q in an],[(i,(i+1)%k,k+(i+1)%k,k+i) for i in range(k)],mt)
            for i in range(razze): a=2*math.pi*i/razze;B.box((ri*.5*math.cos(a),0,ri*.5*math.sin(a)),(ri*1.04,d*.7,r*.10),mt,ry=-a)
            B.cil((0,-.09,0),(0,.09,0),r*.20,mt,20);B.cil((0,-.13,0),(0,.02,0),r*.075,acc,14);B.giro([(0,-.10),(r*.12,-.10),(r*.13,-.06)],rub,16,asse="y") if False else None;o=B.fine();o.location=(x,y,cz+z);s.ing.append((o,vel));s.pez.append(dict(o=o,r=.5+rn.random()*.4,a=math.atan2(z,x+.001),v=rn.uniform(.9,1.4),rx=rn.uniform(-9,9),ry=rn.uniform(-9,9),rz=rn.uniform(-6,6),vy=rn.uniform(-3.5,.5),tipo="g",vel=vel,b=o.location.copy()));sfera("rub",(x,y-.12,cz+z),r*.07,rub,12).parent=None
        ingr("g1",0,0,.46,36,.02,ott,.8);ingr("g2",.60,.30,.27,20,.05,acc,-1.36);ingr("g3",-.52,.42,.36,28,.08,ott,1.0,4);ingr("g4",-.30,-.56,.30,24,.04,ott2,-1.2);ingr("g5",.44,-.46,.36,30,.10,acc,1.0,6);ingr("g6",.10,.72,.20,16,.11,ott,-1.8,3);ingr("g7",-.80,-.10,.20,16,.12,acc,1.8,3);ingr("g8",.82,-.10,.18,14,.02,ott,2.,3)
        for q in [o for o in bpy.data.objects if o.name.startswith("rub")]: pezzo(q,.4,rn.uniform(0,6.2),1.4);s.pez[-1]["b"]=q.location.copy()
        for i in range(14): a=rn.uniform(0,6.28);r=rn.uniform(.2,.9);o=cil("vite",(r*math.cos(a),-.02,cz+r*math.sin(a)),.035,.03,blu,14);o.rotation_euler=(math.pi/2,0,0);pezzo(o,r,a,1.6);s.pez[-1]["b"]=o.location.copy();s.pez[-1]["rb"]=math.pi/2
        # lancette sfaccettate
        s.lan=[]
        for n,l_,w_,mt,y in(("ore",1.02,.17,nero,-.13),("min",1.52,.12,nero,-.17),("sec",1.60,.022,blu,-.21)):
            o=mesh(n,[(-w_/2,0,-.22),(0,-.035,-.26),(w_/2,0,-.22),(w_*.62,0,l_*.55),(0,-.035,l_*.55),(-w_*.62,0,l_*.55),(0,-.01,l_)],[(0,1,4,5),(1,2,3,4),(5,4,6),(4,3,6)],mt);o.location=(0,y,cz);s.lan.append(o);pezzo(o,.8,rn.uniform(.5,2.6),1.3,"l");s.pez[-1]["b"]=o.location.copy()
        cil("perno",(0,-.22,cz),.07,.05,ott,24).rotation_euler=(math.pi/2,0,0);pezzo(bpy.data.objects["perno"],.1,1.,1.6);s.pez[-1]["b"]=Vector((0,-.22,cz));s.pez[-1]["rb"]=math.pi/2
        # vetro bombato in schegge (celle attorno al punto d'urto)
        gl=vetro("vetro",(.95,.98,1),.0,1.55);gl2=vetro("vetro_s",(.90,.96,1),.02,1.9);P0=Vector((.35,.30));an=sorted(rn.uniform(0,6.283) for _ in range(17));rg=[0,.28,.75,1.35,2.6]
        def lim(a,r): q=P0+Vector((math.cos(a),math.sin(a)))*r;return q if q.length<1.72 else q.normalized()*1.72
        for i in range(17):
            a,b_=an[i],an[(i+1)%17]+(6.283 if i==16 else 0)
            for j in range(4):
                ja=rn.uniform(-.05,.05);q=[lim(a,rg[j]),lim(b_,rg[j]),lim(b_,rg[j+1]),lim((a+b_)/2,rg[j+1]*(1+ja)),lim(a,rg[j+1])];c=sum(q,Vector((0,0)))/5
                if max((k-c).length for k in q)<.05: continue
                y=lambda v:-.40-.10*(1-(v.length/1.72)**2);vs=[(k.x-c.x,y(k),k.y-c.y) for k in q]+[(k.x-c.x,y(k)+.035,k.y-c.y) for k in q];o=mesh("vetro",vs,[(0,1,2,3,4),(9,8,7,6,5)]+[(k,5+k,5+(k+1)%5,(k+1)%5) for k in range(5)],gl2);o.location=(c.x,0,cz+c.y);o.visible_shadow=False;s.pez.append(dict(o=o,r=c.length+.2,a=math.atan2(c.y,c.x),v=rn.uniform(1.,2.2),rx=rn.uniform(-12,12),ry=rn.uniform(-12,12),rz=rn.uniform(-9,9),vy=rn.uniform(-7,-1.5),tipo="v",b=o.location.copy()))
        vs=[];[vs.append((r*1.72*math.cos(a),-.40-.10*(1-r*r),r*1.72*math.sin(a))) for r in np.linspace(.0,1,9)[1:] for a in np.linspace(0,2*math.pi,65)[:-1]];vs.append((0,-.50,0));s.cup=mesh("cupola",vs,[(j*64+i,j*64+(i+1)%64,(j+1)*64+(i+1)%64,(j+1)*64+i) for j in range(7) for i in range(64)]+[(512,(i+1)%64,i) for i in range(64)],gl,liscio=True);s.cup.location.z=cz;s.cup.visible_shadow=False
        l=luce("quadr","AREA",(-1.5,-5.5,6.2),330,(1,.97,.92),2.2,1.2,guarda=(0,0,2.3));l.visible_glossy=False
        # corona, piedini
        B=Costr("corona");B.giro([(0,0),(.20,0),(.22,.04),(.22,.24),(.18,.28),(0,.28)],acc,28,asse="x");[B.box((.14,.215*math.cos(a),.215*math.sin(a)),(.20,.03,.03),spz,rx=a) for a in np.linspace(0,6.283,25)[:-1]];o=B.fine();o.location=(2.14,0,cz);pezzo(o,2.1,0,1.);s.pez[-1]["b"]=o.location.copy()
        for sg in(-1,1): o=cil("piede",(sg*1.05,.05,.32),.10,.66,acc,20,r2=.15);o.rotation_euler=(0,sg*-.42,0);pezzo(o,2,-math.pi/2+sg*.5,.7);s.pez[-1]["b"]=o.location.copy();s.pez[-1]["rb2"]=sg*-.42
        # --- monete: tondello zigrinato, perline, stella di raggi e € in rilievo
        def moneta(n,mc,mb,D=.62,sp=.085):
            B=Costr(n);r=D/2;h=sp/2;seg=120
            B.giro([(r*.70,h*.62),(r*.71,h*.70),(r*.86,h*.70),(r*.88,h*.96),(r*.955,h),(r*.985,h*.8)],mb,60);B.giro([(r*.985,-h*.8),(r*.955,-h),(r*.88,-h*.96),(r*.86,-h*.70),(r*.71,-h*.70),(r*.70,-h*.62)],mb,60);B.giro([(0,h*.62),(r*.70,h*.62)],mc,60);B.giro([(r*.70,-h*.62),(0,-h*.62)],mc,60)
            vs=[(r*(.985 if i%2 else .965)*math.cos(2*math.pi*i/(2*seg)),r*(.985 if i%2 else .965)*math.sin(2*math.pi*i/(2*seg)),z) for z in(-h*.8,h*.8) for i in range(2*seg)];B.facce(vs,[(i,(i+1)%(2*seg),2*seg+(i+1)%(2*seg),2*seg+i) for i in range(2*seg)],mb)
            for sg in(-1,1):
                [B.giro([(r*.016,h*.70),(r*.012,h*.86),(0,h*.90)],mb,8,(r*.79*math.cos(a),r*.79*math.sin(a),0)) if sg>0 else None for a in np.linspace(0,6.283,37)[:-1]];[B.box((r*.60*math.cos(a),r*.60*math.sin(a),sg*h*.66),(r*.13,r*.012,h*.12),mc,rz=a) for a in np.linspace(0,6.283,49)[:-1]]
            c=bpy.data.curves.new("e","FONT");c.body="€";c.font=bpy.data.fonts.load(f"{A}/inter700.ttf",check_existing=True);c.size=r*1.12;c.align_x="CENTER";c.align_y="CENTER";c.extrude=h*.14;c.bevel_depth=r*.012;c.bevel_resolution=1;c.resolution_u=6;e=link(bpy.data.objects.new("e",c));dg=bpy.context.evaluated_depsgraph_get();me=bpy.data.meshes.new_from_object(e.evaluated_get(dg));bpy.data.objects.remove(e)
            V_=[v.co for v in me.vertices];F_=[tuple(q.vertices) for q in me.polygons];B.facce([(v.x,v.y,v.z+h*.68) for v in V_],F_,mc);B.facce([(v.x,-v.y,-v.z-h*.68) for v in V_],F_,mc);o=B.fine(agg=False);o.data.polygons.foreach_set("use_smooth",[False]*len(o.data.polygons)) if False else None;return o
        tipi=[moneta("m_oro",oro,oro),moneta("m_bic",oro,arg),moneta("m_arg",arg,oro),moneta("m_arg2",arg,arg,.56)];s.mon=[];n=0
        pile=[(-1.62,.10,3),(-.92,-.12,6),(-.16,.06,9),(.62,-.10,13),(1.44,.08,18),(-1.25,.95,8),(-.35,1.05,12),(.55,.98,10),(1.75,1.10,15),(-2.35,.75,5),(2.45,.35,9)]
        for c,(x,y,k) in enumerate(pile):
            for i in range(k): tp=tipi[(0,1,0,2,0,3)[(i*5+c*3)%6]];s._m(rn,tp,Vector((x+rn.uniform(-.035,.035),y+rn.uniform(-.035,.035),.0425+i*.086)),(0,0,rn.uniform(0,6.28)),102.30+c%5*.06+i*.032+rn.uniform(0,.03),rn)
        for i in range(70):
            a,q=rn.uniform(0,6.28),rn.uniform(1.,5.4);x,y=q*math.cos(a)*.95,-1.5+q*.62*math.sin(a)
            if any((x-u)**2+(y-v)**2<.42 for u,v,_ in pile) or y<-3.6: continue
            inc=rn.random()<.22;s._m(rn,tipi[rn.randrange(4)],Vector((x,y,.045 if not inc else .12)),(rn.uniform(-.28,.28) if inc else (math.pi if rn.random()<.4 else 0),rn.uniform(-.25,.25) if inc else 0,rn.uniform(0,6.28)),102.35+rn.uniform(0,.75),rn)
        for i in range(26): s._m(rn,tipi[rn.randrange(4)],Vector((rn.uniform(-6,6),rn.uniform(-4,3),-3)),(rn.uniform(-3,3),rn.uniform(-3,3),0),102.24+rn.uniform(0,.55),rn,alto=rn.uniform(2.,4.6))
        s.lam=luce("lampo","POINT",(0,-.5,cz),0,(1,.70,.34),.4);s.lam.visible_camera=False
        s.sci=[];sm=emis("scint",(1,.60,.22),30);g0=sfera("sc0",(0,0,-9),1,sm,6)
        for i in range(90): o=bpy.data.objects.new("scin",g0.data);link(o);a=rn.uniform(0,6.28);s.sci.append((o,Vector((math.cos(a)*rn.uniform(2,9),rn.uniform(-8,3),math.sin(a)*rn.uniform(2,9)+3)),rn.uniform(.006,.016)))
        s.corsa=Corsa(s.cam,[(100.0,(-1.9,-4.6,3.5),(.3,0,2.35),40,2.8,-5),(101.2,(.7,-6.9,2.7),(.05,0,2.75),34,4,-1),(102.2,(1.3,-7.6,2.35),(0,0,2.80),33,4,1),(102.7,(.8,-7.3,1.7),(0,-.2,2.05),32,4,0),(103.3,(-.9,-5.2,.95),(.1,-.1,1.35),32,3.2,-2),(103.9,(-2.0,-3.7,.62),(.25,0,1.0),32,2.8,-3)],.012)
        leggero(4);print("COSTRUITA",round(time.time()-t0,1),"s, oggetti",len(bpy.data.objects),flush=True)
    def _m(s,rn,o,fine,rot,t,r2,alto=None): q=inst(o,(0,0,0));q.rotation_mode="XYZ";a=rn.uniform(0,6.28);s.mon.append(dict(o=q,da=Vector((rn.uniform(-.8,.8),rn.uniform(-.4,.2),s.cz+rn.uniform(-.8,.8))),a=fine,rot=rot,t=t,d=rn.uniform(.55,.78),h=(alto or rn.uniform(.9,2.6)),g=(rn.choice((-2,-1,1,2)),rn.choice((-1,0,1)))))
    def muovi(s,t):
        s.corsa(t,(0,-.3,s.cz) if t<102.3 else (0,-.25,1.0));M=[s.cam];u=t-s.T0;gi=t-100;vel=gi*gi*1.6+gi*1.2;tr=math.sin(t*85)*.012*p(t,101.75,102.2,"i")*(u<0)
        for q in s.pez:
            o=q["o"]
            if u<=0:
                o.location=q["b"]+Vector((tr,0,0));o.rotation_euler=(q.get("rb",0),q.get("rb2",0),0)
                if q["tipo"]=="g": o.rotation_euler=(0,-q["vel"]*vel*.5,0)
                if q["tipo"]=="i": o.rotation_euler=(0,math.pi/2-q["a"],0)
            else:
                k=(1-math.exp(-u*3.2))/3.2*7.*q["v"];o.location=q["b"]+Vector((math.cos(q["a"])*k*(.35+q["r"]*.5),q["vy"]*(1-math.exp(-u*3))/3*1.6,math.sin(q["a"])*k*(.35+q["r"]*.5)+1.4*u-6.5*u*u));e=(q["rx"]*u,q["ry"]*u+(math.pi/2-q["a"] if q["tipo"]=="i" else 0)+q.get("rb2",0),q["rz"]*u);o.rotation_euler=(e[0]+q.get("rb",0),e[1],e[2])
            M.append(o)
        if u<=0:
            for o,k in zip(s.lan,(5,62,240)): o.rotation_euler=(0,math.radians((vel*(k if k<100 else k)+(300,50,0)[k>10 and (2 if k>100 else 1)])%360),0)
        for m in s.mon:
            x=(t-m["t"])/m["d"];o=m["o"];y=cl(x);e=y*y*(3-2*y)*.35+y*.65;pos=m["da"].lerp(m["a"],e);pos.z=m["da"].z+(m["a"].z-m["da"].z)*y*y+m["h"]*4*y*(1-y)*.55
            if y>=1: r=t-m["t"]-m["d"];pos.z+=abs(math.exp(-r*13)*math.sin(r*30))*.13;o.rotation_euler=m["rot"]
            else: o.rotation_euler=(m["rot"][0]+(1-y)*m["g"][0]*2*math.pi,m["rot"][1]+(1-y)*m["g"][1]*2*math.pi,m["rot"][2])
            o.location=pos;M.append(o)
        for o,v,r in s.sci: k=(1-math.exp(-max(0,u)*3))/3;o.location=Vector((0,-.3,s.cz))+v*k*1.6+Vector((0,0,-5*u*u));q=r*max(0.001,1-u/1.1);o.scale=(q,)*3;M.append(o)
        return M
    def luci(s,t):
        u=t-s.T0;s.lam.data.energy=2600*math.exp(-u*7) if u>0 else 0
        for m in s.mon: m["o"].hide_render=t<m["t"]
        for o,_,_ in s.sci: o.hide_render=not 0<u<1.1
        s.cup.hide_render=u>0
        for q in s.pez: q["o"].hide_render=q["o"].location.z<-2 or (q["tipo"]=="v" and u<=0)
