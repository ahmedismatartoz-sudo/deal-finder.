"""climatizzatori · lo stesso soggiorno: pomeriggio afoso, luce gialla, ventilatore -> ora blu, lampade calde, split acceso che muove la tenda.
TEMPO=1800 ./blender.sh $PWD/rip/climatizzatori.py tutti      (oppure: prova | prima dopo prima_l dopo_l prof prof_l d1 d2 d3)"""
import sys;sys.path.insert(0,"/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d/rip")
from inf_base import *
X0,X1,Y0,H=-2.7,2.7,-6.2,2.80;FA,FB,HF=-1.50,-.44,2.34;SX,SZ=.66,2.06
def griglia(B,c,R,r0,m,raggi=40,anelli=5,asse="y",bomb=.03,f=.0016):
    """griglia tonda di filo: raggi e cerchi, bombata verso -Y"""
    P=lambda a,r:(c[0]+r*math.cos(a),c[1]-bomb*(1-(r/R)**2),c[2]+r*math.sin(a))
    for i in range(raggi): a=i*2*PI/raggi;B.tubo([P(a,r0+(R-r0)*u) for u in(0,.35,.7,1)],f,m,6)
    for j in range(anelli+1): r=r0+(R-r0)*j/anelli;B.tubo([P(a,r) for a in np.linspace(0,2*PI,49)],f*(1.0 if j<anelli else 2.6),m,6)
def pale(n,c,R,m,k=4,larg=.9,inc=.5,rot=.3):
    V=[];F=[]
    for q in range(k):
        for i in range(9):
            for j in range(9):
                u,v=i/8,j/8-.5;r=R*(.14+.86*u);a=rot+q*2*PI/k+v*larg*(.55+.45*u)+.25*u;V.append((r*math.cos(a),v*inc*R*.55*(1-.35*u),r*math.sin(a)))
        b=q*81;F+=[(b+i*9+j,b+(i+1)*9+j,b+(i+1)*9+j+1,b+i*9+j+1) for i in range(8) for j in range(8)]
    o=mesh(n,V,F,m,liscio=True);o.location=c;return o
class Cli(Scena):
    def costruisci(s):
        S,m,d=s.S,s.m,s.dopo
        if s.det=="d2": return s.esterno()
        if d: s.ci=Cielo(S,(.40,.36,.52),(.030,.085,.32),.80)
        else: s.ci=Cielo(S,(1.0,.86,.55),(.85,.80,.62),1.5)
        mu=intonaco("muro",(.58,.555,.50),2.4,.88,.12,.05);sof=intonaco("soff",(.78,.76,.71),4,.92,.05);B=Costr("stanza");B.parete((X0,0,0),(1,0,0),(0,-1,0),X1-X0,H,[(FA-X0,FB-X0,0,HF)],mu,.30)
        for a,b in(((X0,Y0),(X0,0)),((X1,Y0),(X1,0)),((X0,Y0),(X1,Y0))): B.quad((*a,0),(*b,0),(*b,H),(*a,H),mu)
        B.quad((X0,Y0,H),(X1,Y0,H),(X1,0,H),(X0,0,H),sof);B.quad((X0-1,Y0-1,H+.05),(X1+1,Y0-1,H+.05),(X1+1,.29,H+.05),(X0-1,.29,H+.05),sof);ba=mat("batt",(.74,.72,.67),.45)
        for a,b in((X0,FA-.01),(FB+.01,X1)): B.box(((a+b)/2,-.008,.055),(b-a,.016,.11),ba)
        for x in(X0+.008,X1-.008): B.box((x,Y0/2,.055),(.016,-Y0,.11),ba)
        B.fine();pa,pb=[legno(f"p{i}","Planks021",1.5,((.92,.70,.50),(.84,.62,.43))[i],(.80,.68)[i],rot=(PI/4,-PI/4)[i],r=.28,coat=.2,sat=.9) for i in(0,1)];spina("parquet",X0,X1,Y0,0,pa,pb,.105,6);box("sotto",(0,-3,-.05),(6,7,.06),m["nero"]);box("soglia",((FA+FB)/2,.15,-.012),(FB-FA,.32,.03),marmo("msog"))
        # infisso bianco, balcone, citta'
        bi=mat("bi_inf",(.74,.73,.70),.35,0,.3);gom=mat("gomma",(.012,.012,.013),.7);fe=metallo("ferram",(.62,.60,.57),.24);ve=vetro("vetro_f",(.96,.98,.98),0);B=Costr("infisso");V=Costr("vetri");y=.10
        giro_telaio(B,FA,FB,0,HF,[(0,y+.01),(.045,y+.01),(.045,y+.08),(0,y+.08)],bi);mx=(FA+FB)/2
        for a,b in((FA+.036,mx-.001),(mx+.001,FB-.036)):
            giro_telaio(B,a,b,.035,HF-.036,[(0,y-.004),(.055,y-.004),(.066,y+.012),(.066,y+.055),(0,y+.055)],bi);giro_telaio(B,a,b,.035,HF-.036,[(.064,y+.012),(.070,y+.014),(.070,y+.022),(.064,y+.022)],gom,.0005);V.quad((a+.06,y+.03,.095),(b-.06,y+.03,.095),(b-.06,y+.03,HF-.1),(a+.06,y+.03,HF-.1),ve)
        B.fine();v=V.fine();v.visible_shadow=False;s.via.append(v);P=vuoto("man",(mx+.03,y-.005,1.05),(0,0,-PI/2));sol("ros",.026,.14,.008,.012,.003,fe,c=(.004,0,0),P=P);figlio(cil("collo",(.024,0,.028),.009,.036,fe,24),P).rotation_euler.y=PI/2;sol("leva",.019,.13,.012,.009,.004,fe,c=(.045,0,-.028),P=P)
        box("balc",(mx,.95,-.10),(5,1.4,.12),pbr("terr","PavingStones128",1.0,(1,.92,.82)));B=Costr("ringh");ng=mat("ringh",(.03,.03,.032),.4,.5)
        for z in(.12,1.02): B.box((mx,1.58,z),(5,.045,.022),ng)
        for i in range(44): B.cil((mx-2.4+i*.112,1.58,.12),(mx-2.4+i*.112,1.58,1.02),.0065,ng,8)
        B.fine();s.ct=Citta("citta",quartiere(5,98,38,170,85,(12,26),.8,-19,(9,17)),(1.7,3.0),((.42,.36,.33),(.36,.34,.38),(.48,.40,.34)));
        if d: s.ct.metti(.10,1.25,.10,(.60,.74,1.25),(.17,.19,.34),.6)
        else: s.ct.metti(1.0,0,.55,(1.25,1.0,.62),(1.0,.84,.52),.9)
        cot=mat("cotto",(.42,.19,.10),.8);tor("vaso_b",[(0,0),(.14,0),(.17,.03),(.20,.28),(.22,.30),(.22,.34),(.19,.34),(.18,.29),(0,.28)],cot,40,(-1.18,1.15,-.04));gambi("pb",(-1.18,1.15,.24),.80,(.03,.07,.02) if d else (.10,.11,.03),26,3,.075,.55)
        # tende: ferme e pesanti nell'afa, gonfie d'aria dopo
        li=velo("lino",(.80,.77,.71),.22);tenda2("t1",-2.02,-1.44,-.12,2.755,li,6,.042,.02 if not d else .05,2);tenda2("t2",-.66,-.10,-.12,2.755,li,6,.042,.30 if d else .0,7,spinta=-.20 if d else 0);box("binario",(-1.0,-.12,2.785),(2.4,.05,.022),mat("bin",(.76,.74,.70),.5))
        # divano, tavoli, tappeto, lampade
        ott=m["ottone"];boc=tela("divano_t",(.50,.45,.37),220,.97,.8,.006);pet=tela("petrolio",(.028,.105,.125),520,.9,.3,.01);avo=tela("avorio_t",(.68,.64,.56),420,.95,.5,.010);Q=vuoto("div",(.98,-.62,0),(0,0,PI/2));l=2.0;L=[sol("div_b",.92,l,.22,.10,.05,boc,asse="z",c=(0,0,.22)),sol("div_s",.26,l,.62,.11,.08,boc,asse="z",c=(.34,0,.44),bs=6)]+[sol("div_br",.92,.22,.46,.09,.07,boc,asse="z",c=(0,a,.33),bs=6) for a in(-l/2+.09,l/2-.09)]
        for a in(-.40,.40): L+=[cuscino("sed",(-.09,a,.40),.86,.80,.22,(0,0,0),boc,32),cuscino("schie",(.18,a,.64),.78,.46,.22,(0,1.32,0),boc,32)]
        L+=[cil("pie",(a,b,.055),.016,.11,ott,14) for a in(-.36,.36) for b in(-.85,.85)]
        L+=[cuscino("c1",(-.02,.62,.66),.46,.46,.16,(0,1.10,.2),pet),cuscino("c2",(-.03,.22,.62),.40,.40,.15,(0,1.05,-.15),avo),cuscino("c3",(-.02,-.62,.66),.46,.46,.16,(0,1.10,-.25),pet)] if d else [cuscino("c1",(-.12,.50,.53),.46,.46,.15,(.1,.25,.6),pet),cuscino("c3",(-.02,-.62,.66),.46,.46,.16,(.35,1.0,-.35),pet)]
        [figlio(o,Q) for o in L];sol("tap",3.0,2.1,.014,.03,.005,tela("tappeto",(.40,.36,.30),110,.98,1.),asse="z",c=(.55,-1.55,.007))
        tra=pbr("trav","Concrete036",.9,(1.0,.88,.74),r=.35,bump=.2,mult=1.05);TX,TY,TZ=.42,-1.78,.40;tor("tav",[(0,0),(.26,0),(.27,.01),(.27,.03),(.10,.05),(.08,.20),(.10,.34),(.36,.365),(.385,.372),(.385,.392),(.378,.40),(0,.40)],tra,80,(TX,TY,.012));z=TZ+.012;s.tz=z
        tor("tl",[(0,0),(.13,0),(.13,.012),(.015,.02),(.012,.50),(.19,.505),(.20,.51),(.20,.525),(0,.525)],m["noce"],56,(-.27,-.52,0));s.op=mat("paral",(.80,.72,.58),.6,0,0,(1,.60,.28),3.4 if d else 0);tor("lb",[(0,0),(.055,0),(.085,.04),(.09,.09),(.05,.17),(.018,.20),(.014,.25)],mat("cer_v",(.05,.13,.14),.14,0,.7),56,(-.27,-.52,.525));tor("lp",[(.150,.21),(.149,.211),(.105,.41),(.104,.41),(.148,.215)],s.op,64,(-.27,-.52,.525))
        tor("fl_b",[(0,0),(.14,0),(.145,.008),(.145,.02),(0,.024)],ott,48,(2.28,-.42,0));tubo("fl",[(2.28,-.42,.02),(2.28,-.42,1.52)],.010,ott);tor("fl_p",[(.20,0),(.199,.001),(.15,.27),(.149,.27),(.198,.004)],s.op,64,(2.28,-.42,1.42));_pianta((-2.28,-.55,0),1.35,mat("vz",(.50,.45,.38),.7),mat("fogl",(.022,.070,.030),.42) if d else mat("fogl",(.085,.095,.030),.5),random.Random(4),22)
        quadro("q1",(1.98,-.004,1.42) if 0 else (2.22,-.004,1.50),.60,.80,(.03,.12,.15),(.50,.34,.20),m["noce"],-PI/2,5)
        vb=bpy.data.materials.new("vetro_b");vb.use_nodes=True;t=vb.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");tr=t.nodes.new("ShaderNodeBsdfTransparent");tr.inputs[0].default_value=(.95,.97,.97,1);gl=t.nodes.new("ShaderNodeBsdfGlossy");gl.inputs["Roughness"].default_value=.02;lw=t.nodes.new("ShaderNodeLayerWeight");lw.inputs[0].default_value=.25;x=t.nodes.new("ShaderNodeMixShader");t.links.new(_mat(t,"MULTIPLY_ADD",_mat(t,"POWER",lw.outputs[1],3.),.45,.03),x.inputs[0]);t.links.new(tr.outputs[0],x.inputs[1]);t.links.new(gl.outputs[0],x.inputs[2]);t.links.new(x.outputs[0],o.inputs[0]);m["vetro"]=vb
        def bicchiere(x,y,liv,col=(.62,.70,.72)): tor("bic",[(0,.001),(.028,.001),(.031,.006),(.036,.118),(.0350,.1185),(.0295,.010),(0,.009)],m["vetro"],48,(x,y,z)).visible_shadow=False;tor("acqua",[(0,.0095),(.0294,.0105),(.029+.055*liv,liv),(0,liv)],mat("acqua",col,.03,0,.4),40,(x,y,z))
        if d:
            s.split(ott);s.telecomando(TX-.10,TY-.10,z);bicchiere(TX+.16,TY+.04,.075);sol("lib",.17,.24,.026,.004,.002,mat("lc",(.55,.50,.42),.6),asse="z",c=(TX-.10,TY+.12,z+.0131),rz=.25);sol("lib2",.15,.21,.020,.004,.002,mat("lc2",(.04,.12,.14),.55),asse="z",c=(TX-.10,TY+.12,z+.0365),rz=.05)
            s.L("lam","POINT",(-.27,-.52,.83),20,(1,.58,.27),.07);s.L("lam2","POINT",(2.28,-.42,1.56),24,(1,.58,.27),.08);s.L("fin","AREA",(mx,.36,1.25),70,(.34,.55,1),1.0,2.2,guarda=(mx+.8,-3,.7),lucida=False);s.L("soffo","AREA",(.2,-3.4,2.75),17,(.60,.74,1),4,3,guarda=(.3,-1.6,0),lucida=False);s.L("calda","AREA",(1.4,-4.6,1.9),8,(1,.72,.46),2,1.4,guarda=(.5,0,1.0),lucida=False)
            s.L("fresco","AREA",(SX,-.30,SZ-.05),4.2,(.62,.86,1),.70,.10,guarda=(SX-.1,-1.0,0),lucida=False)
        else:
            s.sole=sole("sole",(.50,-1,-.80),15,(1,.64,.27),.7);s.ventilatore();bicchiere(TX+.05,TY-.12,.03);v=tor("caraffa",[(0,.001),(.045,.001),(.052,.01),(.058,.10),(.045,.17),(.040,.20),(.050,.235),(.0488,.2355),(.0385,.20),(.0435,.17),(.056,.10),(.050,.013),(0,.012)],m["vetro"],56,(TX+.20,TY+.06,z));v.visible_shadow=False;tor("acq2",[(0,.0125),(.0498,.0135),(.0555,.085),(0,.085)],mat("acq2",(.66,.66,.55),.03,0,.4),48,(TX+.20,TY+.06,z))
            V=[];n=16
            for i in range(n+1): a=-1.15+2.3*i/n;[V.append((TX-.16+r*math.sin(a),TY-.06+r*math.cos(a)-.12,z+.004+.010*(i%2)*(r/.2))) for r in(.02,.20)]
            mesh("ventaglio",V,[(2*i,2*i+2,2*i+3,2*i+1) for i in range(n)],mat("vent_c",(.48,.12,.06),.7));cuscino("plaid",(-.05,-1.10,.05),.55,.75,.09,(.05,0,.5),avo)
            s.L("fin","AREA",(mx,.36,1.25),80,(1,.76,.40),1.0,2.2,guarda=(mx+.8,-3,.7),lucida=False);s.L("soffo","AREA",(.2,-3.4,2.75),52,(1,.74,.40),4,3,guarda=(.3,-1.6,0),lucida=False)
    def split(s,ott):
        """unita' interna: corpo a sezione vera, aletta aperta, alette verticali, bocca scura, cifre dietro il frontale"""
        m=s.m;bi=mat("abs",(.80,.81,.81),.26,0,.35);sc=mat("bocca",(.020,.022,.025),.6);gr=mat("alette_v",(.34,.36,.38),.45);W=.88;x0,x1=SX-W/2,SX+W/2
        fr=cur([(-.004,.292),(-.10,.294),(-.165,.286),(-.196,.262),(-.206,.215),(-.207,.14),(-.202,.085),(-.186,.052)],40);sez=[(0,.292)]+[tuple(q[:2]) for q in [(a,b) for a,b in fr]]+[(-.180,.050),(-.140,.088),(-.098,.084),(-.074,.004),(0,.0)];n=len(sez);st=[(0,.955),(.0025,.978),(.007,.992),(.014,1.)];X=[(x0+a,k) for a,k in st]+[(x1-a,k) for a,k in st[::-1]];V=[(x,y_*k,SZ+.146+(z-.146)*k) for x,k in X for y_,z in sez];F=[(i*n+j,(i+1)*n+j,(i+1)*n+(j+1)%n,i*n+(j+1)%n) for i in range(len(X)-1) for j in range(n)]+[tuple(range(n)),tuple(range((len(X)-1)*n,len(X)*n))]
        o=mesh("split",V,F,bi);o.data.polygons.foreach_set("use_smooth",[True]*len(F));o.data.set_sharp_from_angle(angle=.6);B=Costr("spl")
        for a,b in((x0+.0136,x0+.031),(x1-.031,x1-.0136)): estr(B,[(-.1855,SZ+.0522),(-.150,SZ+.022),(-.0745,SZ+.0008),(-.05,SZ+.02),(-.06,SZ+.12),(-.15,SZ+.12)],a,b,bi)
        for a,b in(((-.181,.0495),(-.140,.0872)),((-.140,.0872),(-.098,.0832)),((-.098,.0832),(-.0745,.004))): B.quad((x0+.03,a[0],SZ+a[1]-.0012),(x1-.03,a[0],SZ+a[1]-.0012),(x1-.03,b[0],SZ+b[1]-.0012),(x0+.03,b[0],SZ+b[1]-.0012),sc)
        for i in range(17): x=x0+.075+i*(W-.15)/16;B.facce([(x+.006,-.158,SZ+.040),(x-.010,-.095,SZ+.030),(x-.010,-.104,SZ+.080),(x+.004,-.140,SZ+.084)],[(0,1,2,3)],gr)
        B.box((SX,-.120,SZ+.052),(W-.10,.006,.010),gr);B.box((SX,-.2068,SZ+.078),(W-.012,.0016,.0016),sc);B.box((SX,-.1905,SZ+.2715),(W-.012,.0020,.0018),sc);B.fine()
        for (ya,za,ang,cr,g) in((-.178,.047,.62,.078,bi),(-.112,.030,.80,.040,gr)):
            q=[];N=12
            for k in range(N+1): u=k/N;q.append((ya-cr*math.sin(ang)*u*.75,za-cr*math.cos(ang)*u-.008*math.sin(PI*u)))
            r=[(a-.0035*(.4+.6*math.sin(PI*(.15+.7*k/N))),b-.0022) for k,(a,b) in enumerate(q)];B=Costr("aletta");estr(B,[(a,SZ+b) for a,b in q+r[::-1]],x0+.028,x1-.028,g);o=B.fine();k=o.modifiers.new("b","BEVEL");k.width=.0008;k.segments=2;k.limit_method="ANGLE"
        e=emis("cifre",(.72,.90,1),2.6 if s.det else 3.2);t=scritta("gradi","22°",.040,e,500);t.location=(SX+.30,-.2082,SZ+.150);t.rotation_quaternion=Euler((PI/2,0,0)).to_quaternion();q=sfera("spia",(SX+.385,-.2068,SZ+.150),1,emis("spia",(.25,1,.55),3),12);q.scale=(.0022,.0008,.0022)
        if s.det=="d1":
            s.L("boc","AREA",(SX,-.135,SZ+.070),.9,(.62,.86,1),.76,.03,guarda=(SX,-.175,SZ-.10));s.L("chiave","AREA",(SX-1.3,-1.7,2.15),13,(.74,.88,1),.8,.8,guarda=(SX,-.2,SZ+.1),lucida=True);s.en(soffo=10);s.VP=[Vapore(f"a{i}",(0,0,0),.30,.55,.10,(.62,.82,1.0)) for i in range(4)]
    def telecomando(s,x,y,z):
        m=s.m;bi=mat("abs_t",(.78,.785,.785),.32,0,.2);gr=mat("tasto",(.52,.54,.56),.5);az=mat("tasto_b",(.05,.30,.42),.45);P=vuoto("tele",(x,y,z+.041),(.42,0,-.30));s.TP=P
        sol("tc",.052,.158,.017,.013,.005,bi,.004,asse="z",c=(0,0,0),P=P,seg=12,bs=6);sol("tcg",.0442,.0500,.0010,.005,.0004,m["lucido"],asse="z",c=(0,.0445,.0086),P=P);sol("tl",.0405,.0460,.0004,.004,.0001,emis("lcd",(.42,.72,.80),.85),asse="z",c=(0,.0445,.0093),P=P)
        nr=mat("lcd_n",(.004,.010,.014),.5)
        def tx(q,mi,a,b): o=scritta("t_"+q,q,mi,nr,700);o.rotation_quaternion=(1,0,0,0);o.location=(a,b,.0099);figlio(o,P)
        tx("22°",.0205,0,.0470);
        for i in range(5): figlio(box("tacca",(-.0125+i*.0040,.0290,.0098),(.0026,.0026+.0016*i,.0002),nr),P)
        tubo_=[(.0105+.0032*math.cos(a),.0300+.0032*math.sin(a),.0098) for a in np.linspace(0,2*PI,20)[:-1]];figlio(tubo("sole_t",tubo_,.0005,nr,chiuso=True),P)
        q=figlio(tor("on",[(0,.0),(.0082,0),(.0088,.0006),(.0084,.0016),(0,.0021)],az,40,(0,.0045,.0083)),P)
        for a,b,w,h in((-.0145,.0045,.0115,.0075),(.0145,.0045,.0115,.0075),(0,-.0140,.017,.0085),(0,-.0265,.017,.0085),(-.0155,-.0200,.0095,.018),(.0155,-.0200,.0095,.018),(-.0125,-.0445,.015,.0075),(.0125,-.0445,.015,.0075),(-.0125,-.0570,.015,.0075),(.0125,-.0570,.015,.0075)): sol("tb",w,h,.0024,.0034,.0008,gr,asse="z",c=(a,b,.0092),P=P,seg=6,bs=3)
        sol("lib3",.19,.13,.030,.004,.002,mat("lc3",(.46,.40,.32),.6),asse="z",c=(x+.012,y+.052,z+.0151),rz=-.30)
    def ventilatore(s):
        c=(-.10,-1.02,1.12);bi=mat("abs_v",(.62,.57,.44),.4);cr=mat("filo",(.70,.68,.62),.25,.8);B=Costr("vent");B.giro([(0,0),(.20,0),(.21,.012),(.19,.030),(.03,.045),(0,.045)],bi,48,(c[0],c[1]+.10,0));B.cil((c[0],c[1]+.10,.04),(c[0],c[1]+.10,1.02),.013,cr,16);B.cil((c[0],c[1]+.10,.55),(c[0],c[1]+.10,.62),.020,bi,16);B.giro([(0,-.045),(.05,-.04),(.062,0),(.058,.08),(.03,.12),(0,.125)],bi,32,(c[0],c[1]+.075,c[2]),"y")
        griglia(B,(c[0],c[1]-.045,c[2]),.215,.035,cr,44,5,bomb=.035);griglia(B,(c[0],c[1]-.03,c[2]),.215,.05,cr,30,2,bomb=-.04);B.giro([(0,-.09),(.034,-.088),(.036,-.080),(0,-.078)],bi,32,(c[0],c[1],c[2]),"y");o=B.fine();p=pale("pale",(c[0],c[1]-.012,c[2]),.185,mat("pala",(.16,.30,.34),.3,0,.3),3,1.5,.55)
    def esterno(s):
        """d2: unita' esterna su staffe, muro d'intonaco, sole di taglio della sera, canalina e tubi"""
        S,m=s.S,s.m;s.ci=Cielo(S,(.95,.72,.52),(.22,.36,.68),.85);mu=intonaco("muro_e",(.56,.40,.27),2.2,.92,.45,.12);box("m",(0,.15,1),(9,.3,7),mu);bi=mat("lam",(.70,.70,.67),.36,.0,.25);sc=mat("sc",(.018,.019,.021),.6);gr=mat("gr",(.62,.62,.60),.38,0,.2);zi=metallo("zinc",(.55,.55,.54),.38);W,D_,Hh=.84,.31,.60;yc=-.10-D_/2;z0=1.0;fy=yc-D_/2
        # corpo: guscio col foro tondo davanti
        cx,cz,Rr=-.115,z0+Hh/2,.247;B=Costr("est");N=96;pr=[]
        for i in range(N):
            a=2*PI*i/N;dx,dz=math.cos(a),math.sin(a);k=min(((W/2-cx) if dx>0 else (W/2+cx))/max(1e-6,abs(dx)),(Hh/2)/max(1e-6,abs(dz)));pr.append(((cx+dx*k,fy,cz+dz*k),(cx+dx*Rr,fy,cz+dz*Rr),(cx+dx*(Rr-.012),fy+.030,cz+dz*(Rr-.012))))
        V=[q for p_ in pr for q in p_];B.facce(V,[(i*3+j,((i+1)%N)*3+j,((i+1)%N)*3+j+1,i*3+j+1) for i in range(N) for j in(0,1)],bi)
        # angoli del frontale
        for sx in(-1,1):
            for sz in(-1,1):
                c=(sx*W/2,fy,cz+sz*Hh/2);pp=[p_[0] for p_ in pr];q1=min((p_ for p_ in pp if abs(p_[0]-c[0])<1e-4),key=lambda p_:abs(p_[2]-c[2]));q2=min((p_ for p_ in pp if abs(p_[2]-c[2])<1e-4),key=lambda p_:abs(p_[0]-c[0]));B.facce([c,q1,q2],[(0,1,2)],bi)
        for x in(-W/2,W/2): B.quad((x,fy,z0),(x,fy+D_,z0),(x,fy+D_,z0+Hh),(x,fy,z0+Hh),bi)
        B.quad((-W/2,fy,z0),(W/2,fy,z0),(W/2,fy+D_,z0),(-W/2,fy+D_,z0),bi);B.fine();sol("coperchio",W+.016,D_+.016,.022,.018,.006,bi,asse="z",c=(0,yc,z0+Hh+.006));sol("base_e",W+.006,D_+.006,.03,.012,.004,bi,asse="z",c=(0,yc,z0+.004))
        for x,z,h in((-W/2+.008,cz,Hh),(W/2-.008,cz,Hh)): sol("spig",.018,h,.012,.006,.004,bi,c=(x,fy+.004,z),rz=-PI/2)
        B=Costr("est2");box("dentro",(cx,fy+.17,cz),(.55,.02,.55),sc);griglia(B,(cx,fy-.004,cz),Rr+.004,.045,gr,72,9,bomb=.022,f=.0018);B.giro([(0,-.030),(.046,-.029),(.050,-.022),(.048,-.016),(0,-.016)],gr,40,(cx,fy-.002,cz),"y")
        for i in range(11): B.box((W/2-.092,fy-.0015,z0+.09+i*.0125),(.10,.003,.0045),sc)
        B.box((W/2-.158,fy-.0008,cz),(.0016,.0016,Hh-.05),sc)
        for i in range(34): B.box((-W/2-.001,yc+.02,z0+.05+i*.0148),(.003,D_*.78,.0055),sc)
        for x in(-.30,.30):
            for q in((x-.0,fy+.03,z0-.045),): B.box((x,yc-.0,z0-.047),(.042,D_+.06,.040),zi);B.box((x,-.012,z0-.20),(.042,.010,.36),zi);B.cil((x,fy+.05,z0-.06),(x,-.02,z0-.34),.011,zi,14);B.cil((x,yc-.06,z0-.027),(x,yc-.06,z0-.010),.022,sc,18)
        B.fine();pale("elica",(cx,fy+.055,cz),.222,mat("elica",(.085,.088,.095),.42),3,1.65,.62,.9)
        ca=mat("canal",(.72,.71,.67),.4);sol("canalina",.075,2.6,.055,.010,.006,ca,c=(.63,-.028,2.05),rz=-PI/2);sol("curva_c",.085,.10,.062,.012,.008,ca,c=(.63,-.031,1.09),rz=-PI/2);iso=mat("isol",(.60,.60,.57),.8);ram=mat("rame",(.72,.33,.17),.25,1)
        for i,(r_,dz) in enumerate(((.016,.13),(.012,.09))): tubo("tubi",cur([(.62+.02*i,-.03,1.06),(.62+.02*i,-.05,.98+.02*i),(.56,-.14,z0+dz-.02),(W/2+.03,yc+.05,z0+dz),(W/2-.005,yc+.05,z0+dz)],40),r_,iso);cil("dado",(W/2+.012,yc+.05,z0+dz),.013,.022,ram,6).rotation_euler.y=PI/2
        sole("sole",(.80,1.0,-.62),6.5,(1,.74,.46),.8);s.L("cd","AREA",(1.6,-2.6,2.2),18,(.70,.82,1),2,2,guarda=(0,-.2,1.3),lucida=True)
def camere(s,b):
    s.svil=dict(s.svil,esp=.5,contr=1.3,sat=1.22) if s.dopo else dict(s.svil,esp=.75,contr=1.25,sat=1.15)
    if b=="v": s.cam_((.10,-5.15,1.36),0,42,(0,-.030))
    elif b=="l": s.cam_((.10,-5.15,1.36),0,33.5,(0,-.02))
    elif b=="d1":
        s.svil=dict(s.svil,esp=.45,contr=1.3);s.cam_((SX-.84,-1.02,1.74),lens=50,mirino=(SX-.20,-.13,SZ+.095),f=5.6,fuoco=(SX-.25,-.20,SZ+.06))
        for i,v in enumerate(s.VP): v.vai(1.3+i*2.1,s.cam,1,(SX-.30+i*.20,-.27-.02*i,SZ-.50))
    elif b=="d2": s.cam_((-.95,-2.05,1.22),lens=57,mirino=(.01,-.25,1.265),f=8);s.svil=dict(s.svil,esp=.0)
    elif b=="d3": s.svil=dict(s.svil,esp=.6);s.cam_((.18,-2.24,.70),lens=52,mirino=(.335,-1.84,.485),f=3.2,fuoco=(.32,-1.86,.46))
if __name__=="__main__": lavora("climatizzatori",Cli,camere,1.6,14,sys.argv[1:])
