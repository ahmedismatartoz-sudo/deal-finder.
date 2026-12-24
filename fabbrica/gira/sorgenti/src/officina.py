"""officina.py: officina vera di notte. Copione 62-76 (scena 6). Auto in (0,0) muso +X, fiancata destra (y negativa) verso la camera; scaffale ricambi e banco sulla parete x=-6,6.
Ripresa vera: 64,55-67,1 (scansione, riquadri rossi, portiera che si stacca). Fondali: t=62.6 larga, t=69 scaffale, t=72.8 banco col monitor"""
from mondo import *
R_=random.Random(11)
def laser():
    """riga di luce proiettata dallo scanner, aggiunta a TUTTI i materiali: segue la forma vera. Ritorna i nodi da muovere"""
    N=[]
    for m in bpy.data.materials:
        if not m.node_tree or m.get("e"): continue
        t=m.node_tree;o=next((n for n in t.nodes if n.type=="OUTPUT_MATERIAL"),None)
        if not o or not o.inputs[0].links or any(n.type in("EMISSION","BSDF_TRANSPARENT","VOLUME_SCATTER") for n in t.nodes): continue
        s=o.inputs[0].links[0].from_socket;sx=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(t.nodes.new("ShaderNodeNewGeometry").outputs["Position"],sx.inputs[0]);v=t.nodes.new("ShaderNodeValue");v.outputs[0].default_value=-99;d=_mat(t,"SUBTRACT",v.outputs[0],sx.outputs[0])
        riga=_mat(t,"SUBTRACT",1.,_mat(t,"DIVIDE",_mat(t,"ABSOLUTE",d),.012),cl_=True);scia=_mat(t,"MULTIPLY",_mat(t,"POWER",_mat(t,"SUBTRACT",1.,_mat(t,"DIVIDE",d,.55),cl_=True),2.2),_mat(t,"GREATER_THAN",d,0.))
        q=lambda s_:_mat(t,"MULTIPLY",_mat(t,"GREATER_THAN",_mat(t,"FRACT",_mat(t,"MULTIPLY",s_,14.)),.92),scia)
        tot=_mat(t,"MULTIPLY",_mat(t,"LESS_THAN",sx.outputs[1],1.2),_mat(t,"MULTIPLY_ADD",riga,28.,_mat(t,"MULTIPLY_ADD",scia,.10,_mat(t,"MULTIPLY",_mat(t,"MAXIMUM",q(sx.outputs[0]),q(sx.outputs[2])),1.2))))
        e=t.nodes.new("ShaderNodeEmission");e.inputs[0].default_value=(.16,.48,1,1);t.links.new(tot,e.inputs[1]);a=t.nodes.new("ShaderNodeAddShader");t.links.new(s,a.inputs[0]);t.links.new(e.outputs[0],a.inputs[1]);t.links.new(a.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE";N.append(v)
    return N
def graffiata(ver,nome,cx,cz,w,h):
    """copia della vernice con i graffi (texture nostra) proiettati di lato"""
    m=ver.copy();m.name=nome;t=m.node_tree;b=t.nodes["Principled BSDF"];sx=t.nodes.new("ShaderNodeSeparateXYZ");um=t.nodes.new("ShaderNodeUVMap");um.uv_map="graffi";t.links.new(um.outputs[0],sx.inputs[0]);cb=t.nodes.new("ShaderNodeCombineXYZ")
    t.links.new(_mat(t,"MULTIPLY_ADD",sx.outputs[0],1/w,.5-cx/w),cb.inputs[0]);t.links.new(_mat(t,"MULTIPLY_ADD",sx.outputs[1],1/h,.5-cz/h),cb.inputs[1]);i=_img(t,"graffi.png",True,cb.outputs[0],False);i.extension="CLIP";s=t.nodes.new("ShaderNodeSeparateColor");t.links.new(i.outputs[0],s.inputs[0]);a,pr,al=s.outputs
    c0=tuple(b.inputs["Base Color"].default_value)[:3];c=_mix(t,"MIX",a,c0,(.66,.67,.68));c=_mix(t,"MIX",pr,c,(.50,.47,.42));t.links.new(c,b.inputs["Base Color"])
    t.links.new(_mat(t,"MULTIPLY_ADD",_mat(t,"MAXIMUM",a,al,cl_=True),.35,b.inputs["Roughness"].default_value,cl_=True),b.inputs["Roughness"]);t.links.new(_mat(t,"SUBTRACT",1.,_mat(t,"MULTIPLY",a,1.3),cl_=True),b.inputs["Coat Weight"]);t.links.new(_mat(t,"MULTIPLY",_mat(t,"SUBTRACT",1.,a,cl_=True),.75),b.inputs["Metallic"])
    bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.9;bu.inputs["Distance"].default_value=.0025;bu.invert=True;t.links.new(a,bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);t.links.new(bu.outputs[0],b.inputs["Coat Normal"]);return m
def pavimento_off(n):
    """cemento verniciato grigio, consumato, macchie d'olio lucide, polvere"""
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(1/2.6,)*3;t.links.new(g,mp.inputs[0]);v=mp.outputs[0];c=_mix(t,"MULTIPLY",1.,_img(t,"Concrete036_C.jpg",vec=v).outputs[0],(.40,.41,.42))
    cons=rampa(t,rumore(t,.8,6,.7,g).outputs[0],[(.46,0.),(.60,1.)]).outputs[0];ep=_mix(t,"MIX",cons,(.060,.066,.070),c);ol=rampa(t,rumore(t,1.35,5,.6,g).outputs[0],[(.585,0.),(.625,1.)]).outputs[0];ep=_mix(t,"MIX",_mat(t,"MULTIPLY",ol,.86),ep,(.010,.009,.008));t.links.new(ep,b.inputs["Base Color"])
    r=_mat(t,"MULTIPLY_ADD",cons,.30,_mat(t,"MULTIPLY_ADD",rumore(t,7,4,.6,g).outputs[0],.22,.02));t.links.new(_mat(t,"MULTIPLY",r,_mat(t,"SUBTRACT",1.,_mat(t,"MULTIPLY",ol,.78)),cl_=True),b.inputs["Roughness"])
    bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.35;bu.inputs["Distance"].default_value=.01;t.links.new(_img(t,"Concrete036_D.jpg",True,v).outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);b.inputs["IOR"].default_value=1.55;return m
def chiave(B,c,l,m,asse="x"):
    """chiave inglese appesa; asse = normale del pannello"""
    n=(lambda a,b:(c[0],c[1]+a,c[2]+b)) if asse=="x" else (lambda a,b:(c[0]+a,c[1],c[2]+b));w=l*.075
    def bx(a,b,da,db,g=.012): B.box(n(a,b),(g,da,db) if asse=="x" else (da,g,db),m)
    bx(0,0,w,l*.8);bx(-w*.9,l*.46,w*.8,l*.14);bx(w*.9,l*.46,w*.8,l*.14);bx(0,l*.40,w*2.4,l*.05);B.giro([(w*.55,-.006),(w*1.25,-.006),(w*1.25,.006),(w*.55,.006)],m,12,n(0,-l*.46),asse)
def usato(n,col,r=.42,met=.05,coat=.25,sporco=.55):
    """vernice industriale vissuta: aloni, unto, bordi scuri"""
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];f=rumore(t,4.5,4,.7,g).outputs[0];k=rumore(t,.9,3,.6,g).outputs[0];a=rampa(t,f,[(.30,1-sporco),(.62,1.)]).outputs[0];c=_mix(t,"MULTIPLY",1.,_mix(t,"MULTIPLY",1.,col,a),rampa(t,k,[(.3,.55),(.65,1.)]).outputs[0]);t.links.new(c,b.inputs["Base Color"]);t.links.new(_mat(t,"MULTIPLY_ADD",f,.45,r-.2,cl_=True),b.inputs["Roughness"]);b.inputs["Metallic"].default_value=met;b.inputs["Coat Weight"].default_value=coat;return m
class Officina(Scatto):
    svil=dict(esp=.60,bloom=.08,sat=1.12,contr=1.10,grana=.002)
    def __init__(s,w,h,sp,blur=True,scanner=True):
        t0=time.time();S=s.S=reset();cicli(S,w,h,sp,blur=blur);S.cycles.max_bounces=5;S.cycles.diffuse_bounces=2;rn=R_;rn.seed(11);mondo(S,None,.02,(.10,.14,.22));s.cam=camera(S);s.ambiente(rn);s.auto_(rn);s.scaffale(rn);s.banco(rn);s.oggetti();leggero();s.las=laser() if scanner else []
        s.corsa=Corsa(s.cam,[(62.0,(3.5,-6.9,1.05),(.25,.6,1.75),24,8,-2),(62.6,(2.6,-6.3,1.25),(.35,.3,1.55),25,8,0),(64.5,(2.2,-4.3,.95),(.15,-.7,1.02),25,4,-2),(65.25,(-1.0,-4.0,1.05),(.25,-.8,.92),25,4,1),(65.66,(1.55,-3.0,.92),(.55,-.93,.78),35,3.2,-3),(66.34,(.80,-2.85,.74),(.52,-.93,.76),36,3.2,0),(67.1,(.75,-5.3,1.35),(.42,-1.7,1.12),27,5.6,1),(69.0,(-3.05,.15,1.70),(-6.3,1.05,1.70),24,8,0),(72.8,(-3.75,-2.55,1.72),(-6.35,-2.75,1.50),25,8,0),(76,(-3.7,-2.6,1.72),(-6.35,-2.75,1.50),25,8,0)],.006)
        print("COSTRUITA",round(time.time()-t0,1),"s, oggetti",len(bpy.data.objects),flush=True)
    def ambiente(s,rn):
        s.pf=s.forato();H=5.2;x0,x1,y0,y1=-6.7,6.4,-8.5,6.0;mesh("pav",[(x0,y0,0),(x1,y0,0),(x1,y1,0),(x0,y1,0)],[(0,1,2,3)],pavimento_off("pav"))
        s.nero=nero=mat("nero_m",(.014,.014,.015),.42,.5);s.acc=acc=mat("acciaio",(.55,.56,.57),.24,1);s.zin=zin=mat("zinco",(.40,.41,.42),.42,.95);s.ros=ros=usato("rosso_l",(.27,.016,.011));s.gia=gia=usato("giallo",(.50,.27,.02));s.blu=blu=usato("blu_ind",(.045,.062,.085));s.gom=gom=mat("gomma",(.014,.014,.015),.7);s.ver=ver=usato("verde",(.03,.10,.055));ara=mat("arancio",(.55,.12,.015),.4,0,.3);s.carte=[pbr(f"cartone{i}","Cardboard004",.9,c,r=.85,bump=.25,macchie=.5,sat=.75) for i,c in enumerate(((.66,.55,.45),(.50,.42,.35),(.78,.70,.62),(.58,.46,.35)))];s.leg=leg=pbr("legno_b","Planks021",1.0,(.42,.33,.24),bump=.4,macchie=.5,rk=.8)
        alto=pbr("muro_a","PaintedPlaster015",3.2,(.66,.67,.66),bump=.5,macchie=.45,r=.85);basso=pbr("muro_b","PaintedPlaster015",2.7,(.15,.20,.21),bump=.4,macchie=.4,r=.5);B=Costr("stanza")
        for a,b in(((x0,y1),(x1,y1)),((x0,y0),(x0,y1)),((x1,y0),(x1,y1))):
            for z0,z1,m in((0,1.55,basso),(1.55,H,alto)): B.quad((*a,z0),(*b,z0),(*b,z1),(*a,z1),m)
            lx,ly=b[0]-a[0],b[1]-a[1];c=((a[0]+b[0])/2,(a[1]+b[1])/2);B.box((*c,1.57),(lx+.03,ly+.03,.05),gia);B.box((*c,.07),(lx+.05,ly+.05,.14),nero)
        lam=pbr("grecata","Concrete032",3,(.5,.5,.52),r=.5,met=.5,bump=.1);n=int((y1-y0)/.12);vs=[];[vs.extend([(x0,y0+i*.12,H+.05*(i%4<2)),(x1,y0+i*.12,H+.05*(i%4<2))]) for i in range(n+1)];B.facce(vs,[(2*i,2*i+1,2*i+3,2*i+2) for i in range(n)],lam)
        for x in(-4.4,-1.2,2.0,5.2):
            for zz in(H-.08,H-.62): B.box((x,(y0+y1)/2,zz),(.09,y1-y0,.07),nero)
            for i in range(24): a=y0+i*.62;B.cil((x,a,H-.08 if i%2 else H-.62),(x,a+.62,H-.62 if i%2 else H-.08),.016,nero,5,tappi=False)
        for y in(-5.5,-2.2,1.1,4.4): B.box(((x0+x1)/2,y,H-.02),(x1-x0,.06,.10),nero)
        B.tubo([(x0,5.7,3.9),(x1,5.7,3.9)],.055,zin,10);B.tubo([(x0,5.82,3.62),(x1,5.82,3.62)],.024,ros,8);B.tubo([(x0,5.86,3.45),(x1,5.86,3.45)],.016,zin,8);B.tubo([(-6.55,y0,3.75),(-6.55,y1,3.75)],.045,zin,10);B.tubo([(-6.6,y0,3.5),(-6.6,y1,3.5)],.02,ros,8)
        for x in(-5.2,-2.6,1.9,4.6): B.tubo([(x,5.82,3.62),(x,5.82,1.35)],.018,ros,8);B.box((x,5.90,1.30),(.16,.14,.24),nero);B.cil((x,5.84,1.18),(x,5.78,1.10),.014,acc,8)
        for i in range(8): B.box((x1-.06,-3.0,.32+i*.54),(.06,4.4,.52),zin);[B.box((x1-.10,-5.0+j*.36,.32+i*.54),(.015,.02,.46),nero) for j in range(12)]
        no=emis("notte",(.10,.17,.30),.35)
        for x in(-4.4,-1.2,2.0): B.quad((x-1.1,5.985,2.62),(x+1.1,5.985,2.62),(x+1.1,5.985,3.35),(x-1.1,5.985,3.35),no);[B.box((x+k,5.97,2.98),(.05,.06,.80),nero) for k in(-1.1,-.37,.37,1.1)];[B.box((x,5.97,q),(2.25,.06,.05),nero) for q in(2.60,3.0,3.37)]
        gi=pbr("riga_gialla","PaintedPlaster015",1.1,(.80,.50,.05),r=.5,bump=.2,macchie=.6)
        for x in(-3.1,3.2): B.quad((x-.05,-3.4,.003),(x+.05,-3.4,.003),(x+.05,1.75,.003),(x-.05,1.75,.003),gi)
        B.quad((-3.1,-3.45,.003),(3.2,-3.45,.003),(3.2,-3.35,.003),(-3.1,-3.35,.003),gi);B.box((.0,-2.75,.004),(5.2,.24,.012),nero);[B.box((-2.55+i*.06,-2.75,.012),(.030,.22,.010),zin) for i in range(86)]
        # fondo: pannello attrezzi, banco lungo, armadio, estintore
        B.box((-.2,5.93,1.98),(3.0,.04,1.0),s.pf)
        for i in range(17): chiave(B,(-1.55+i*.105,5.88,2.12),.42-.015*i,acc,"y")
        for i in range(9): x=.38+i*.095;c=(ros,gia,nero,blu,ara)[i%5];B.cil((x,5.88,2.30),(x,5.88,2.16),.017,c,8);B.cil((x,5.88,2.16),(x,5.88,1.92-.02*(i%3)),.005,acc,6)
        for i in range(5): x=-1.45+i*.26;B.box((x,5.88,1.66),(.03,.03,.24),(leg,ros,leg,gia,nero)[i]);B.box((x,5.87,1.78),(.13,.045,.05),acc)
        for i in range(7): x=.0+i*.17;[B.box((x+k*.018,5.88,1.64),(.016,.025,.16),(ros,blu,gia)[i%3]) for k in(-1,1)];[B.box((x+k*.010,5.88,1.77),(.014,.02,.09),acc) for k in(-1,1)]
        B.box((-.2,5.62,.92),(3.1,.70,.07),leg);[B.box((x,5.62,.45),(.07,.62,.90),nero) for x in(-1.65,-.2,1.25)];B.box((-.95,5.62,.52),(1.3,.6,.66),ros);[B.box((-.95,5.31,.28+i*.20),(1.24,.02,.17),ros) for i in range(3)];[B.box((-.95,5.285,.33+i*.20),(.7,.025,.02),acc) for i in range(3)]
        B.box((.55,5.55,1.05),(.24,.18,.18),blu);B.box((.55,5.38,1.08),(.18,.06,.10),acc);B.cil((.55,5.36,1.04),(.55,5.16,1.04),.012,acc,8);[B.cil((-1.45+i*.17,5.72,.955),(-1.45+i*.17,5.72,1.10+.05*(i%3)),.045,(ros,gia,blu,ver,nero,zin)[i%6],12) for i in range(9)]
        B.box((3.35,5.70,1.05),(1.1,.5,2.1),blu);B.box((3.35,5.44,1.05),(.01,.01,2.0),nero);[B.box((3.35+k,5.43,1.05),(.02,.03,.22),acc) for k in(-.06,.06)]
        for ex,ey in((2.42,5.80),(-6.52,2.75)): B.cil((ex,ey,.75),(ex,ey,1.22),.085,ros,16);B.cil((ex,ey,1.22),(ex,ey,1.34),.03,nero,10);B.box((ex,ey,1.75),(.24 if ey>5 else .01,.01 if ey>5 else .24,.24),ros)
        # compressore, fusti
        B.cil((-4.4,5.3,.62),(-3.1,5.3,.62),.30,ros,24);B.box((-3.8,5.3,1.08),(.7,.36,.30),nero);B.cil((-3.95,5.3,1.22),(-3.95,5.3,1.42),.10,zin,14);[B.cil((x,5.3+k,.0),(x,5.3+k,.4),.02,nero,6) for x in(-4.2,-3.3) for k in(-.2,.2)]
        for x,y,m in((4.7,5.35,blu),(5.35,5.25,ros),(5.0,4.65,ver),(-6.2,4.9,blu),(-6.25,4.2,ros)):
            B.cil((x,y,0),(x,y,.88),.29,m,28);[B.giro([(.29,z-.02),(.305,z),(.29,z+.02)],m,28,(x,y,0)) for z in(.02,.30,.59,.87)];B.cil((x+.14,y-.1,.88),(x+.14,y-.1,.91),.035,nero,10)
        # carrello attrezzi rosso
        cx,cy=2.55,-1.75;B.box((cx,cy,.56),(.72,.46,.78),ros);[B.box((cx,cy-.235,.26+i*.115),(.66,.02,.10),ros) for i in range(6)];[B.box((cx,cy-.255,.295+i*.115),(.60,.022,.014),acc) for i in range(6)];B.box((cx,cy,.97),(.76,.50,.035),gom);[B.cil((cx+i*.28,cy+j*.17-.02,.06),(cx+i*.28,cy+j*.17+.02,.06),.06,gom,14) for i in(-1,1) for j in(-1,1)];B.tubo([(cx+.36,cy-.2,.86),(cx+.45,cy-.2,.92),(cx+.45,cy+.2,.92),(cx+.36,cy+.2,.86)],.013,acc,8)
        [B.cil((cx-.28+i*.055,cy-.15,.995),(cx-.28+i*.055,cy-.15,1.03+.006*i),.010+.0018*i,acc,12) for i in range(8)];B.box((cx+.1,cy+.05,1.0),(.30,.035,.022),acc,rz=.4);B.cil((cx-.2,cy+.1,1.0),(cx+.02,cy+.17,1.0),.013,ara,8);B.cil((cx+.25,cy-.12,.99),(cx+.25,cy-.12,1.16),.035,gia,14)
        B.box((-2.55,-2.15,.10),(.62,.22,.10),ros);[B.cil((-2.55+i*.25,-2.15+k*.13-.02,.05),(-2.55+i*.25,-2.15+k*.13+.02,.05),.05,nero,12) for i in(-1,1) for k in(-1,1)];B.cil((-2.80,-2.15,.14),(-3.35,-2.15,.75),.016,ros,8);B.cil((-2.36,-2.15,.12),(-2.36,-2.15,.20),.07,nero,14)
        B.tubo([(3.5-.8*math.cos(a*.5)*(1+.05*math.sin(a*2))-a*.10,-4.0+.55*math.sin(a),.016+.004*math.sin(a*9)) for a in np.linspace(0,11,120)],.013,gia,6)
        B.tubo([(1.9+.10*math.cos(a),1.9+.10*math.sin(a),4.9-a*.019) for a in np.linspace(0,100,420)],.010,ara,5);B.cil((1.9,1.9,2.98),(1.9,1.9,2.8),.022,acc,8)
        for i in range(26): a,q=rn.uniform(0,6.28),rn.uniform(.4,3.5);X,Y=q*math.cos(a),-2.4+q*.4*math.sin(a);B.cil((X,Y,.006),(X+.012,Y,.006),.007,acc,6)
        B.fine();s.neon=[];NB=Costr("plafoniera");NB.box((0,0,.055),(.26,1.55,.05),zin);NB.box((0,0,.03),(.18,1.50,.02),mat("bianco_p",(.8,.8,.8),.3));[NB.box((k,q,.0),(.05,.03,.05),nero) for k in(-.055,.055) for q in(-.735,.735)];pl=NB.fine(agg=False)
        for i,(x,y) in enumerate(((1.25,-3.2),(-1.6,-3.2),(1.25,.2),(-1.6,.2),(-4.6,-2.2),(-4.6,1.3),(1.25,3.9),(-1.6,3.9),(4.3,-1.6))):
            z=3.95;inst(pl,(x,y,z));m=emis(f"neon{i}",(.90,.97,1),0)
            for k in(-.055,.055): cil("tn",(x+k,y,z),.017,1.44,m,10).rotation_euler=(math.pi/2,0,0)
            [cil("cav",(x,y+k,4.55),.004,1.15,nero,5) for k in(-.6,.6)];l=luce(f"ln{i}","AREA",(x,y,z-.03),0,(.88,.95,1),.24,1.45);l.visible_camera=False;l.visible_glossy=False;s.neon.append(dict(m=m,l=l,i=i))
        s.calda=luce("calda","POINT",(.7,2.55,1.55),0,(1,.62,.30),.05);s.fred=luce("bordo","AREA",(-1.5,-5.6,2.6),0,(.72,.86,1),2.6,.9,guarda=(0,-.8,.8));s.fred.visible_camera=False
    def forato(s):
        """lamiera forata porta attrezzi, grigio scuro"""
        m,t,b=nodi("forato");g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];sx=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g,sx.inputs[0]);k=[_mat(t,"POWER",_mat(t,"SUBTRACT",_mat(t,"FRACT",_mat(t,"MULTIPLY",q,1/.05)),.5),2.) for q in(_mat(t,"ADD",sx.outputs[0],sx.outputs[1]),sx.outputs[2])];h=_mat(t,"LESS_THAN",_mat(t,"ADD",*k),.035);f=rumore(t,3,4,.7,g).outputs[0];c=_mix(t,"MIX",h,_mix(t,"MULTIPLY",1.,(.095,.10,.105),rampa(t,f,[(.3,.5),(.65,1.)]).outputs[0]),(.004,.004,.004));t.links.new(c,b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.5;b.inputs["Metallic"].default_value=.4;return m
    def auto_(s,rn):
        au=s.au=auto("toyota_corolla_2014","A",(.030,.036,.046));tb=mat("tg_b",(.60,.61,.60),.35,0,.3);box("tgp",(2.315,0,.46),(.012,.52,.112),tb,.003);g1=graffiata(au["vernice"],"graffi_porta",.36,.70,.98,.49);g2=graffiata(au["vernice"],"graffi_para",1.32,.80,.62,.24);s.g1=g1;s.port=vuoto("porta");s.pezzi=[]
        for o in au["ob"]:
            dr=o.name.startswith(("Door_Right_0","Mirror_Side_Right_0"))
            if dr: s.pezzi.append(o)
            if dr or o.name=="Body":
                me=o.data;co=np.empty(len(me.vertices)*3,np.float32);me.vertices.foreach_get("co",co);Mw=np.array(o.matrix_world);co=co.reshape(-1,3)@Mw[:3,:3].T+Mw[:3,3];li=np.empty(len(me.loops),np.int32);me.loops.foreach_get("vertex_index",li);q=co[li];q[q[:,1]>-.3]=-50;ul=me.uv_layers.new(name="graffi");ul.data.foreach_set("uv",q[:,[0,2]].astype(np.float32).ravel())
                for k in o.material_slots:
                    if k.material==au["vernice"]: k.material=g1 if dr else g2
        c=s.cp=Vector((.39,-.80,.82));s.port.location=c;bpy.context.view_layer.update()
        for o in s.pezzi: M=o.matrix_world.copy();o.parent=s.port;o.matrix_parent_inverse=Matrix.Translation(-c);o.matrix_world=M
        # auto sul ponte a due colonne, sullo sfondo
        b=auto("bmw_x1_2016","B",(.34,.35,.37),True,vedi=False);x,y,z=.35,3.05,1.92;copia(b["col"],"auto_su",(x,y,z),math.pi);B=Costr("ponte");m=s.blu;g=s.gia
        for sg in(-1,1):
            yy=y+sg*1.62;B.box((x,yy,1.95),(.34,.22,3.9),m);B.box((x,yy-sg*.09,1.95),(.16,.06,3.8),s.nero);B.box((x,yy,.03),(.62,.50,.06),m);B.box((x,yy-sg*.12,z+.02),(.26,.18,.5),g)
            for k in(-1,1): e=(x+k*1.05,y+sg*.62,z+.16);B.box(((x+e[0])/2,(yy-sg*.1+e[1])/2,z+.08),(1.12,.10,.10),g,rz=math.atan2(e[1]-(yy-sg*.1),e[0]-x));B.cil((e[0],e[1],z+.10),(e[0],e[1],z+.22),.07,s.gom,14)
        B.box((x,y,3.92),(.30,3.5,.14),m);B.box((x+.22,y-1.62,1.35),(.10,.20,.34),s.nero);B.box((x,y-1.735,1.0),(.34,.006,.5),g);[B.box((x-.13+i*.13,y-1.74,1.0),(.05,.006,.5),s.nero,ry=.5) for i in range(3)]
        B.giro([(0,.95),(.06,.95),(.24,1.08),(.25,1.10)],s.nero,20,(.8,2.8,0));B.cil((.8,2.8,.1),(.8,2.8,.95),.03,s.zin,10);B.cil((.8,2.8,.06),(.8,2.8,.36),.20,s.ros,20);B.fine()
        ru=[o for o in b["ob"] if o.name.startswith("Wheel_0_0")][0];c0=sum((Vector(k) for k in ru.bound_box),Vector())/8;c0=ru.matrix_world@c0
        pn=mat("gomma_p",(.02,.02,.02),.6)
        for x_,y_,n in((4.9,2.9,4),(5.35,3.65,3),(-3.0,4.4,3),(-6.1,3.4,4)):
            for i in range(n): q=bpy.data.objects.new("gomma",ru.data);link(q);q.matrix_world=Matrix.Translation((x_+rn.uniform(-.03,.03),y_+rn.uniform(-.03,.03),.14+i*.27))@Matrix.Rotation(rn.uniform(0,6),4,"Z")@Matrix.Rotation(math.pi/2,4,"X")@Matrix.Translation(-c0)@ru.matrix_world
    def scatola(s,n,d,eti=True):
        """cartone vero: nastro, etichetta con righe e codice a barre. origine in basso al centro, fronte +X"""
        B=Costr(n);x,y,z=d;B.box((0,0,z/2),d,s.carte[sum(map(ord,n))*7%4 if n!="pacco" else 0]);na=bpy.data.materials.get("nastro") or mat("nastro",(.50,.33,.15),.22,0,.8);bi=bpy.data.materials.get("eti") or mat("eti",(.80,.80,.78),.5);ne=s.nero;B.box((0,0,z+.0015),(x*1.004,.055,.002),na);B.box((0,.0285,z+.0005),(x,.003,.001),ne);B.box((x/2+.001,0,z*.80),(.002,.055,z*.40),na)
        if eti:
            w,h=min(.26,y*.34),min(.17,z*.4);ey,ez=y*.24,z*.46;B.box((x/2+.002,ey,ez),(.002,w,h),bi);[B.box((x/2+.0036,ey-w*.10,ez+h*(.32-.13*i)),(.001,w*(.66-.12*i),h*.045),ne) for i in range(3)];k=ey-w*.40;r=random.Random(len(n)*7)
            while k<ey+w*.36: q=r.choice((.002,.003,.006));B.box((x/2+.0036,k+q/2,ez-h*.24),(.001,q,h*.30),ne);k+=q+r.choice((.002,.003,.005))
            for j in(-1,1): B.box((x/2+.0022,-y*.30+j*.035,z*.30),(.001,.010,.075),ne);B.box((x/2+.0022,-y*.30+j*.035,z*.30+.045),(.001,.032,.012),ne)
            B.box((x/2+.0022,-y*.30,z*.30-.05),(.001,.13,.007),ne)
        return B.fine()
    def scaffale(s,rn):
        X=-6.28;B=Costr("scaffale");y0,y1=-.35,2.45
        for y in(y0,y1):
            for x in(X-.30,X+.30): B.box((x,y,1.65),(.05,.05,3.3),s.blu);[B.box((x,y,.2+k*.1),(.055,.012,.03),s.nero) for k in range(31)]
        piani=(.12,.92,1.72,2.52,3.24)
        for z in piani: B.box((X,(y0+y1)/2,z-.03),(.62,y1-y0,.035),s.zin);[B.box((X+k*.31,(y0+y1)/2,z-.045),(.03,y1-y0,.085),s.gia) for k in(-1,1)]
        B.fine();k=0
        for z in piani[:-1]:
            y=y0+.06;grande=.5<z<3
            while y<y1-.16:
                if grande and y>.3: w,h,q=1.18,.62,0.;grande=False
                else: w=rn.choice((.16,.22,.30,.38));h=rn.choice((.14,.20,.28,.36,.46));q=rn.random()
                w=min(w,y1-.06-y)
                if w<.1: break
                if q<.66: o=s.scatola(f"sc{k}",(rn.uniform(.38,.50),w-.02,h),eti=q<.5);o.location=(X+rn.uniform(-.02,.05),y+w/2,z);o.rotation_euler.z=rn.uniform(-.05,.05)*(w<1)
                else:
                    C=Costr("lat");m=rn.choice((s.ros,s.gia,s.blu,s.ver,s.nero,s.zin))
                    for j in range(max(1,int(w/.13))):
                        for e in range(2): c=(X+.14-e*.16,y+.065+j*.13);C.cil((*c,z),(*c,z+.19),.055,m,16);C.cil((*c,z+.19),(*c,z+.225),.02,s.nero,10)
                    C.fine()
                y+=w+.015;k+=1
        for i in range(5): o=s.scatola(f"su{i}",(.45,.42,.30+.05*(i%2)));o.location=(X,-.1+i*.52,3.24);o.rotation_euler.z=rn.uniform(-.08,.08)
        s.luce_sc=luce("scaf","AREA",(-4.6,1.0,3.5),0,(.90,.95,1),2.2,.3,guarda=(-6.4,1.0,2.2));s.luce_sc.visible_glossy=False
    def banco(s,rn):
        X=-6.25;B=Costr("banco");y0,y1=-4.6,-.75;B.box((X,(y0+y1)/2,.93),(.82,y1-y0,.08),s.leg);[B.box((X+k*.34,y,.45),(.07,.07,.9),s.nero) for k in(-1,1) for y in(y0+.1,(y0+y1)/2,y1-.1)];B.box((X,(y0+y1)/2,.22),(.7,y1-y0-.1,.04),s.leg)
        for i in range(4): B.box((X+.05,y0+.55+i*.9,.70),(.72,.62,.36),s.ros);B.box((X+.415,y0+.55+i*.9,.76),(.02,.40,.018),s.acc)
        B.box((-6.66,-2.6,2.10),(.04,3.9,1.75),s.pf);lx=-6.61
        for i in range(12): chiave(B,(lx,-1.75+i*.085,2.42),.40-.018*i,s.acc);chiave(B,(lx,-4.35+i*.085,2.62),.24+.012*i,s.acc)
        for i in range(8): y=-1.72+i*.10;c=(s.ros,s.gia,s.nero,s.blu)[i%4];B.cil((lx+.02,y,1.96),(lx+.02,y,1.82),.017,c,8);B.cil((lx+.02,y,1.82),(lx+.02,y,1.60),.005,s.acc,6)
        for i in range(6): y=-3.15+i*.22;B.box((lx+.02,y,2.60),(.03,.03,.24),(s.leg,s.ros,s.nero)[i%3]);B.box((lx+.03,y,2.72),(.045,.12,.05),s.acc)
        B.cil((X+.1,-1.0,.97),(X+.1,-1.0,1.22),.05,s.gia,14);B.cil((X-.1,-.92,.97),(X-.1,-.92,1.16),.045,s.blu,14);[B.cil((X+.28,-1.02-.05*i,.985),(X+.10,-1.05-.05*i,.985),.006+.001*i,s.acc,8) for i in range(6)]
        B.giro([(0,0),(.09,.0),(.09,.02),(0,.03)],s.nero,18,(X-.2,-4.05,.97));B.tubo([(X-.2,-4.05,1.0),(X-.28,-4.15,1.45),(X+.02,-3.95,1.80)],.012,s.acc,8);B.giro([(.03,.10),(.05,.06),(.12,-.04)],s.ros,18,(X+.04,-3.93,1.76));s.lamb=emis("lamb",(1,.78,.50),0);B.giro([(0,-.02),(.08,-.03)],s.lamb,14,(X+.04,-3.93,1.76));s.lbl=luce("banco_l","SPOT",(X+.04,-3.93,1.70),0,(1,.72,.42),.05,spot=110,blend=.7,guarda=(X+.1,-3.7,.9));B.box((X+.10,-3.75,.975),(.22,.30,.008),mat("carta",(.75,.74,.70),.7),rz=.2);B.cil((X+.20,-3.65,.985),(X+.08,-3.56,.985),.005,s.blu,8)
        bo=mat("scocca",(.010,.010,.011),.28,.2,.4);W,H=1.42,1.42*1080/1920;my=-2.80;B.box((-6.442,my,1.60),(.035,W+.022,H+.022),bo);B.box((-6.52,my,1.10),(.03,.07,.30),bo);B.box((-6.44,my,.977),(.24,.34,.014),bo)
        B.box((X+.16,my,.982),(.14,.44,.016),bo);[B.box((X+.11+a*.024,my-.19+b*.027,.993),(.020,.022,.008),s.nero) for a in range(5) for b in range(15)];B.box((X+.18,my+.34,.985),(.10,.06,.025),bo);B.fine();s.sche={}
        for i,k in enumerate(("officina","agenda")): m=schermo("mon_"+k,f"{V}/cat/{k}.jpg",0);o=piano("mp_"+k,W,H,m);o.location=(-6.422+.0004*i,my,1.60);s.sche[k]=(o,m)
        s.pac=s.scatola("pacco",(.52,.92,.40));s.pac.location=(X+.05,-1.42,.97);s.pac.rotation_euler.z=.10
        s.polm=emis("polv",(.8,.88,1),0);g0=sfera("gr0",(0,0,-5),1,s.polm,6);s.gr=[]
        for i in range(160): x,y,z=rn.uniform(-3,3),rn.uniform(-4.5,-.5),rn.uniform(.2,3.4);o=bpy.data.objects.new("gr",g0.data);link(o);r=.0015*rn.uniform(.6,1.8);o.scale=(r,)*3;o.location=(x,y,z);o.visible_shadow=False;o.visible_glossy=False;s.gr.append((o,x,y,z,rn.uniform(0,6),rn.uniform(.5,1.5)))
    def oggetti(s):
        ro=s.rosso=emis("dan",(1,.055,.030),0);s.dan=[]
        for nome,(x,z),(w,h) in(("Portiera",(.36,.70),(.98,.46)),("Parafango",(1.33,.82),(.42,.22))):
            P=vuoto("dan_"+nome,(x,-.985,z));q=.05;pt=[]
            for cx,cy,a0 in((w/2-q,h/2-q,0),(-w/2+q,h/2-q,90),(-w/2+q,-h/2+q,180),(w/2-q,-h/2+q,270)): pt+=[(cx+q*math.cos(math.radians(a0+18*k)),0,cy+q*math.sin(math.radians(a0+18*k))) for k in range(6)]
            figlio(tubo("dt",pt,.0042,ro,chiuso=True),P);s.dan.append(P)
        # foglio di luce dello scanner
        m=bpy.data.materials.new("lama_l");m["e"]=1;m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");a=t.nodes.new("ShaderNodeAddShader");sx=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(t.nodes.new("ShaderNodeTexCoord").outputs["Object"],sx.inputs[0]);e.inputs[0].default_value=(.16,.46,1,1);t.links.new(_mat(t,"MULTIPLY",_mat(t,"POWER",_mat(t,"DIVIDE",sx.outputs[2],2.9,cl_=True),1.6),.45),e.inputs[1]);t.links.new(e.outputs[0],a.inputs[0]);t.links.new(t.nodes.new("ShaderNodeBsdfTransparent").outputs[0],a.inputs[1]);t.links.new(a.outputs[0],o.inputs[0])
        s.lama=mesh("lama",[(0,0,2.9),(0,-2.6,0),(0,2.2,0)],[(0,1,2)],m);s.lama.visible_shadow=False;s.lama.visible_diffuse=False;s.barra=box("barra_sc",(0,0,2.93),(.07,.5,.05),s.nero,.01);s.bl=emis("barra_l",(.35,.62,1),40);s.barl=figlio(box("barra_e",(0,0,-.03),(.02,.46,.012),s.bl),s.barra);s.lsc=luce("lsc","AREA",(0,0,-.05),0,(.25,.52,1),.05,.5);figlio(s.lsc,s.barra)
    def xs(s,t): return -2.7+5.3*p(t,64.62,65.4,"io")
    def muovi(s,t):
        s.corsa(t);M=[s.cam]
        for o,x,y,z,f,v in s.gr: o.location=(x+.05*math.sin(t*.5*v+f)+.03*(t-62)*v,y+.05*math.cos(t*.4*v+f),z+.04*math.sin(t*.6+f));M.append(o)
        x=s.xs(t);on=64.55<t<65.45;s.lama.location=(x,0,0);s.barra.location=(x,0,2.93 if on else 9);s.lama.hide_render=s.barra.hide_render=s.barl.hide_render=not on;M+=[s.lama,s.barra]
        st=p(t,66.42,67.05,"io") if t<68 else 0;scu=math.sin(t*70)*.006*(66.30<t<66.45);s.port.location=s.cp.lerp(Vector((.42,-2.75,1.13)),st)+Vector((scu,0,0));s.port.rotation_euler=(0,0,-.45*math.sin(st*math.pi*.8));M.append(s.port)
        for P,k in zip(s.dan,(0,.3)): q=p(t,65.4+k,65.62+k,"o");P.scale=(1+1.4*(1-q),1,1+1.4*(1-q));[setattr(o,"hide_render",not(65.4+k<t<66.55)) for o in P.children];M.append(P)
        return M
    def luci(s,t):
        def neon(u): return 0 if u<0 else .8 if u<.05 else .12 if u<.10 else 1. if u<.16 else .35 if u<.20 else .75 if u<.26 else .55 if u<.29 else 1.
        ord_=(0,2,1,3,5,6,4,7,8)
        for n in s.neon: k=neon(t-62.03-.05*ord_[n["i"]]);forza(n["m"],15*k);n["l"].data.energy=(62 if n["i"]<4 else 50)*k*(1-.45*p(t,64.45,64.62)*(1-p(t,66.5,66.9)))
        a=p(t,62.2,62.5);s.calda.data.energy=70*a;s.fred.data.energy=60*a;forza(s.lamb,26*a);s.lbl.data.energy=55*a;s.luce_sc.data.energy=40*a;forza(s.polm,1.6*a);x=s.xs(t) if 64.55<t<65.45 else -99
        for v in s.las: v.outputs[0].default_value=x
        s.lsc.data.energy=26 if x>-90 else 0;forza(s.rosso,9*(1+.25*math.sin(t*16)))
        for k,(o,m) in s.sche.items(): forza(m,1.05*a);o.hide_render=k!=("officina" if t<70 else "agenda")
class Aperta(Officina):
    """stessa officina, portiera gia' tolta (fondale per la giostra delle portiere, copione 67,1-68,2)"""
    def muovi(s,t):
        M=super().muovi(t)
        for o in s.pezzi: o.hide_render=True
        return M
