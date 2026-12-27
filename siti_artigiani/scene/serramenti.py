"""serramenti · la stessa apertura: vecchia portafinestra scrostata sotto un cielo grigio -> grande infisso antracite, colline e luce del mattino.
TEMPO=1800 ./blender.sh $PWD/rip/serramenti.py tutti      (oppure: prova | prima dopo prima_l dopo_l prof prof_l d1 d2 d3)"""
import sys;sys.path.insert(0,"/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d/rip")
from inf_base import *
X0,X1,Y0,H=-2.7,2.7,-6.2,2.80;W2,HF=1.05,2.42   # stanza e buco
GY=.118
class Ser(Scena):
    def costruisci(s):
        S,m,d=s.S,s.m,s.dopo
        if d: s.ci=Cielo(S,(1.0,.76,.52),(.13,.34,.85),1.1)
        else: s.ci=Cielo(S,(.50,.53,.56),(.36,.40,.45),.75)
        muro_=intonaco("muro",(.74,.70,.63) if d else (.50,.47,.38),2.4,.88,.12,.05 if d else .16);sof=intonaco("soff",(.80,.78,.74) if d else (.52,.50,.44),4,.92,.05)
        if not d:
            def umido(t,P):
                x=xyz(t,P);dx=_mat(t,"MAXIMUM",_mat(t,"SUBTRACT",_mat(t,"ABSOLUTE",x[0]),W2),0.);dz=_mat(t,"MAXIMUM",_mat(t,"SUBTRACT",x[2],HF),0.);q=_mat(t,"SQRT",_mat(t,"ADD",_mat(t,"MULTIPLY",dx,dx),_mat(t,"MULTIPLY",dz,dz)));n=rumore(t,5,6,.7,P).outputs[0]
                a=rampa(t,_mat(t,"SUBTRACT",n,_mat(t,"MULTIPLY",q,.75)),[(.30,0.),(.50,1.)]).outputs[0];b=rampa(t,_mat(t,"SUBTRACT",n,_mat(t,"MULTIPLY",x[2],.55)),[(.30,0.),(.48,.8)]).outputs[0];return _mat(t,"MAXIMUM",a,b)
            macchia(muro_,umido,(.40,.36,.24));macchia(muro_,lambda t,P:rampa(t,_mat(t,"SUBTRACT",rumore(t,16,6,.75,P).outputs[0],_mat(t,"MULTIPLY",_mat(t,"ABSOLUTE",_mat(t,"SUBTRACT",_mat(t,"ABSOLUTE",xyz(t,P)[0]),W2+.06)),.9)),[(.47,0.),(.60,.9)]).outputs[0],(.16,.17,.12))
        B=Costr("stanza");B.parete((X0,0,0),(1,0,0),(0,-1,0),X1-X0,H,[(X0*-1-W2,X0*-1+W2,0,HF)],muro_,.34);B.quad((X0,Y0,0),(X0,0,0),(X0,0,H),(X0,Y0,H),muro_);B.quad((X1,Y0,0),(X1,0,0),(X1,0,H),(X1,Y0,H),muro_);B.quad((X0,Y0,0),(X1,Y0,0),(X1,Y0,H),(X0,Y0,H),muro_);B.quad((X0,Y0,H),(X1,Y0,H),(X1,0,H),(X0,0,H),sof)
        for q in((X0,.36,H+.02,0),): B.quad((X0-1,Y0-1,H+.05),(X1+1,Y0-1,H+.05),(X1+1,.33,H+.05),(X0-1,.33,H+.05),sof)
        ba=mat("batt",(.78,.76,.71) if d else (.36,.32,.25),.45)
        for a,b in((X0,-W2-.01),(W2+.01,X1)): B.box(((a+b)/2,-.008,.055),(b-a,.016,.11),ba)
        for x in(X0+.008,X1-.008): B.box((x,Y0/2,.055),(.016,-Y0,.11),ba)
        B.fine();ti=((1.0,.80,.60),(.93,.73,.54)) if d else ((.50,.44,.38),(.42,.37,.32))
        pa,pb=[legno(f"p{i}","Planks021",1.5,ti[i],(.92,.80)[i] if d else .62,rot=(PI/4,-PI/4)[i],r=(.30 if d else .75),coat=.18 if d else 0,sat=.85 if d else .5) for i in(0,1)];spina("parquet",X0,X1,Y0,0,pa,pb,.105,6);box("sotto",(0,-3,-.05),(6,7,.06),m["nero"]);box("soglia",(0,.17,-.012),(W2*2,.36,.03),marmo("msog") if d else pbr("sog","Concrete036",.8,(.8,.76,.68)))
        s.fuori();(s.nuovo if d else s.vecchio)()
        s.L("fin","AREA",(0,.40 if d else -.09,1.25),100 if d else 62,(.80,.88,1) if d else (.74,.86,1),2.0,2.3,guarda=(0,-3,.9),lucida=False);s.L("soffo","AREA",(.2,-3.6,2.75),27 if d else 30,(1,.90,.78) if d else (.80,.88,1),4,3.4,guarda=(.1,-2.2,0),lucida=False)
        if d: s.L("ret","AREA",(-.3,-5.6,1.6),15,(1,.92,.82),3,2,guarda=(0,0,1.2),lucida=False)
    def fuori(s):
        d=s.dopo;s.sole=sole("sole",(-.50,-1,-.50),11 if d else 0,(1,.78,.52),.8)
        pav=pbr("terr","PavingStones128",1.2,(1,.92,.80) if d else (.55,.57,.58),mult=1.1);box("terrazza",(0,2.0,-.07),(9,3.4,.08),pav);fo=((1,.80,.60),(.62,.66,.70))[0 if d else 1];K=.75 if d else .62
        colline("col1",26,-6,5.4,(.10,.13,.035),(.20,.20,.07),(fo,.06 if d else .35,K),3,120,filari=True);colline("col2",70,-9,15,(.05,.09,.03),(.12,.15,.06),(fo,.22 if d else .72,K),8,240);colline("col3",190,-14,40,(.05,.08,.05),(.08,.12,.07),(fo,.48 if d else .90,K),14,500)
        co=mat("cort",(.06,.045,.03),.9);fm=foglia_m("fcip",(.012,.032,.012),(.03,.065,.022));tr,ch=albero("cip",7.5,co,fm,2,"cipresso",16000,.15);r=random.Random(4)
        for x,y,k in((3.0,21,1.0),(4.3,24,1.15),(5.6,27,.95),(7.2,31,1.1),(-5.4,30,1.05),(-7.2,36,1.2),(9.4,36,1.1)):
            for o in(tr,ch): inst(o,(x,y,-4.2),r.uniform(0,6),k)
        ul=foglia_m("ful",(.07,.10,.05),(.16,.20,.12));tr,ch=albero("uli",3.0,co,ul,5,"tiglio",15000,.075)
        for o in(tr,ch): inst(o,(-1.85,3.0,.35),1.,.62)
        cot=mat("cotto",(.42,.19,.10),.8);tor("vaso",[(0,0),(.20,0),(.24,.05),(.30,.36),(.33,.38),(.33,.44),(.29,.44),(.27,.38),(0,.37)],cot,48,(-1.85,3.0,-.03));s.lav=foglie("lav",*(lambda g:(np.stack([g.uniform(-3.4,3.4,5200),g.normal(3.62,.13,5200),g.uniform(.05,.52,5200)],1),np.stack([g.normal(0,.35,5200),g.normal(0,.35,5200),np.ones(5200)],1)))(np.random.default_rng(3)),.13,foglia_m("flav",(.05,.09,.035),(.16,.12,.26)),2,.16);link(s.lav);box("fioriera",(0,3.62,.0),(7.2,.42,.22),pbr("cem","Concrete036",1.,(.95,.90,.82)))
    # ------------------------------------------------ nuovo
    def nuovo(s):
        S,m=s.S,s.m;an=metallo("antracite",(.060,.063,.068),.42);an2=mat("ant_v",(.032,.034,.037),.42,.15,.15);gom=mat("gomma",(.010,.010,.011),.7);can=mat("canalina",(.035,.036,.038),.55,.2);fe=metallo("ferram",(.62,.60,.57),.24);ve=vetro("vetro_n",(.965,.985,.975),.0);B=Costr("infisso")
        giro_telaio(B,-W2,W2,0,HF,[(0,GY+.012),(.050,GY+.012),(.050,GY+.050),(.062,GY+.050),(.062,GY+.090),(0,GY+.090)],an2);g=.0045;L=[(-W2+.044,-.0015),(.0015,W2-.044)];V=Costr("vetri")
        for k,(a,b) in enumerate(L):
            z0,z1=.040,HF-.044;giro_telaio(B,a,b,z0,z1,[(0,GY-.004),(.052,GY-.004),(.052,GY+.066),(.010,GY+.066),(0,GY+.050)],an2,.0022);giro_telaio(B,a+.052,b-.052,z0+.052,z1-.052,[(-.001,GY+.003),(.010,GY+.003),(.016,GY+.014),(.016,GY+.022),(-.001,GY+.022)],an2,.0015)
            giro_telaio(B,a+.052,b-.052,z0+.052,z1-.052,[(.0145,GY+.017),(.0200,GY+.018),(.0195,GY+.026),(.0145,GY+.026)],gom,.0008);giro_telaio(B,a+.052,b-.052,z0+.052,z1-.052,[(.010,GY+.030),(.0215,GY+.030),(.0215,GY+.046),(.010,GY+.046)],can,.0006);giro_telaio(B,a-.0035,b+.0035,z0-.0035,z1+.0035,[(0,GY+.004),(.004,GY+.004),(.004,GY+.03),(0,GY+.03)],gom,.0004)
            for y in(GY+.026,GY+.050): V.quad((a+.056,y,z0+.056),(b-.056,y,z0+.056),(b-.056,y,z1-.056),(a+.056,y,z1-.056),ve)
            for z in(.30,2.10): x=a-.006 if not k else b+.006;B.cil((x,GY-.010,z-.045),(x,GY-.010,z+.045),.0075,fe,20);B.cil((x,GY-.010,z-.002),(x,GY-.010,z+.002),.0082,gom,20)
        B.box((0,GY-.009,HF/2),(.030,.011,HF-.09),an2);B.fine();v=V.fine();v.visible_shadow=False;s.via.append(v)
        # maniglia
        x,z,y=.034,1.06,GY-.0045;P=vuoto("man",(x,y,z),(0,0,-PI/2));sol("ros",.030,.150,.0085,.0148,.003,fe,c=(.0042,0,0),P=P,seg=14,bs=4);q=cil("collo",(.026,0,.030),.0098,.040,fe,40);q.rotation_euler.y=PI/2;figlio(q,P);sol("leva",.0215,.142,.0125,.0100,.0050,fe,.004,c=(.050,0,-.030),P=P,seg=14,bs=6);figlio(tor("anello_m",[(.0098,0),(.0130,0),(.0130,.0018),(.0098,.0018)],m["nero"],40),P).rotation_euler.y=PI/2
        # tapparella nuova (solo d3 abbassata)
        al=mat("tapp",(.30,.29,.27),.40,.3);B=Costr("tapparella");n0=2.42;zb=1.02 if s.det=="d3" else 2.30;z=zb;k=0;ps=.043
        while z<n0+.05:
            sez=[(.262+.0085*math.sin(PI*u),z+.0015+(ps-.0075)*u) for u in np.linspace(0,1,8)]+[(.262-.003,z+.0015+(ps-.0075)*u) for u in(1,0)];estr(B,sez,-W2+.012,W2-.012,al)
            for x in np.arange(-W2+.05,W2-.03,.034): B.box((x,.2625,z+ps-.0030),(.012,.0022,.0066),al)
            z+=ps;k+=1
        estr(B,[(.254,zb-.05),(.276,zb-.05),(.276,zb),(.254,zb)],-W2+.012,W2-.012,al,.002)
        for x in(-W2+.006,W2-.006): B.box((x,.262,HF/2),(.030,.044,HF),an2)
        B.fine()
        # arredo
        li=velo("lino",(.86,.81,.72),.24);L=[tenda2("te1",-1.86,-1.00,-.11,2.755,li,8,.040,.02,1),tenda2("te2",.93,1.80,-.11,2.755,li,8,.040,.05,5,spinta=-.05)];box("binario",(0,-.11,2.785),(4.6,.05,.022),mat("bin",(.78,.76,.72),.5))
        ott=m["ottone"];boc=tela("boucle",(.66,.58,.46),190,.97,.9,.006);rug=tela("ruggine",(.40,.14,.05),520,.9,.3,.01);tap=tela("tappeto",(.50,.42,.32),110,.98,1.)
        if s.det!="d1": poltrona(boc,m["noce"],(-.62,-1.42,.012),-.95);cuscino("cu",(-.60,-1.50,.66),.44,.42,.16,(0,1.05,-.95),rug)
        sol("tap",2.7,2.0,.014,.03,.005,tap,asse="z",c=(-.25,-1.75,.007));tra=pbr("trav","Concrete036",.9,(1.0,.88,.74),r=.4,bump=.2,mult=1.2)
        tor("tav",[(0,0),(.15,0),(.155,.01),(.05,.05),(.04,.25),(.05,.42),(.20,.455),(.215,.462),(.215,.485),(.205,.492),(0,.492)],tra,72,(.30,-1.70,.014));tz=tazzina("tz",m["cer"],scala=1.25);tz.location=(.36,-1.76,.506);sol("lib",.15,.21,.020,.004,.002,mat("lc",(.55,.50,.42),.6),asse="z",c=(.22,-1.66,.517),rz=.5)
        quadro("quad",(-2.24,-.004,1.60),.62,.92,(.42,.20,.10),(.52,.42,.28),m["noce"],-PI/2,3)
        sol("mad",.42,1.0,.50,.02,.006,m["noce"],asse="z",c=(2.22,-.24,.42),rz=PI/2);[cil("mg",(2.22+a,-.24+b,.085),.013,.17,ott,14) for a in(-.42,.42) for b in(-.14,.14)];tor("vs",[(0,0),(.06,0),(.10,.07),(.105,.14),(.06,.24),(.035,.28),(.045,.31),(.036,.31),(.026,.28),(0,.26)],m["cer"],56,(2.02,-.24,.67));gambi("rami",(2.02,-.24,.95),.62,(.06,.10,.045),11,4,.055,.6);[sol("lb",.17,.24,h,.004,.002,mat("lb%d"%i,c,.6),asse="z",c=(2.42,-.24,z),rz=a) for i,(h,z,c,a) in enumerate(((.03,.685,(.30,.12,.06),.1),(.024,.712,(.62,.56,.46),.3)))]
        _pianta((-2.25,-.75,0),1.35,mat("vz",(.60,.54,.46),.7),mat("fogl",(.030,.090,.035),.42),random.Random(4),22)
        if s.det=="d1": s.campione()
    def campione(s):
        """angolo del profilo tagliato: camere, taglio termico, guarnizioni, triplo vetro"""
        m=s.m;al=metallo("al_t",(.70,.70,.69),.30);an=mat("an_t",(.030,.032,.036),.40,.2,.2);bi=mat("bi_t",(.78,.76,.71),.35,0,.3);ny=mat("ny",(.012,.012,.013),.6);sc=mat("schiuma",(.55,.60,.62),.95);gm=mat("gm",(.008,.008,.009),.75);ca=mat("ca",(.42,.43,.44),.35,.8);vd=mat("vd",(.20,.52,.42),.08,0,1);vt=vetro("vt",(.93,.985,.965),0)
        P=vuoto("camp",(-.10,-2.42,.792),(0,0,-.62),s=1.55)
        def pezzo(n,cont,fori,mt,r=.0012,L=(.30,.27),bev=.0):
            for vert,LL in((0,L[0]),(1,L[1])):
                c=bpy.data.curves.new(n,"CURVE");c.dimensions="2D";c.fill_mode="BOTH";c.extrude=LL/2
                for Q in [smussa(cont,r)]+[smussa(f,.0007) for f in fori]:
                    q=c.splines.new("POLY");q.points.add(len(Q)-1);q.use_cyclic_u=True
                    for a,b in zip(q.points,Q): a.co=(b[0],b[1],0,1)
                o=bpy.data.objects.new(n,c);link(o);me=bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()));bpy.data.objects.remove(o,do_unlink=True);me.materials.clear();me.materials.append(mt)
                for v in me.vertices:
                    a,dd,z=v.co;z=z+LL/2;z=a+(LL-a)*(z/LL) if z<LL*.5 else z;v.co=(a,dd,z) if vert else (z,dd,a)
                me.update();o=link(bpy.data.objects.new(n,me));figlio(o,P)
        t=.0019;R=lambda a0,a1,d0,d1:[(a0,d0),(a1,d0),(a1,d1),(a0,d1)]
        pezzo("f_int",R(0,.046,0,.026),[R(t,.046-t,t,.026-t)],bi);pezzo("f_est",R(0,.060,.052,.080),[R(t,.030,.052+t,.080-t),R(.030+t,.060-t,.052+t,.080-t)],an)
        for a in(.005,.036): pezzo("f_ny",R(a,a+.0028,.0255,.0525),[],ny,.0004)
        pezzo("f_sc",R(.0085,.0355,.0275,.0505),[],sc,.002)
        pezzo("s_int",R(.050,.092,-.012,.022),[R(.050+t,.070,-.012+t,.022-t),R(.070+t,.092-t,-.012+t,.022-t)],bi);pezzo("s_est",R(.0635,.100,.050,.074),[R(.0635+t,.100-t,.050+t,.074-t)],an)
        for a in(.0665,.0845): pezzo("s_ny",R(a,a+.0028,.0215,.0505),[],ny,.0004)
        pezzo("s_sc",R(.070,.0838,.0235,.0485),[],sc,.002)
        pezzo("bead",[(.0925,-.008),(.104,-.004),(.110,.004),(.110,.0095),(.0925,.0095)],[[(.0945,-.0055),(.103,-.0025),(.108,.0045),(.108,.0075),(.0945,.0075)]],bi);pezzo("g1",[(.098,.0095),(.1115,.0095),(.1125,.0125),(.110,.0148),(.098,.0140)],[],gm,.001);pezzo("g2",[(.090,.0465),(.1035,.0468),(.1045,.0505),(.090,.0505)],[],gm,.001);pezzo("g3",[(.0465,.030),(.0500,.026),(.0640,.030),(.0650,.036),(.0520,.038),(.0480,.046),(.0455,.044)],[[(.0500,.0290),(.0610,.0315),(.0615,.0345),(.0510,.0355)]],gm,.0012);pezzo("g4",R(.0455,.0505,-.002,.0035),[],gm,.0012)
        for d0 in(.0145,.0285,.0425): 
            B=Costr("lastra");a,X,Z=.094,.285,.255;f=[(a,a),(X,a),(X,Z),(a,Z)]
            for y in(d0,d0+.004): B.quad(*[(x,y,z) for x,z in f],vt)
            for (x,z),(x2,z2) in zip(f,f[1:]+f[:1]): B.quad((x,d0,z),(x2,d0,z2),(x2,d0+.004,z2),(x,d0+.004,z),vd)
            o=B.fine();o.visible_shadow=False;figlio(o,P)
        for d0 in(.0187,.0327): pezzo("canal",R(.101,.1085,d0,d0+.0096),[R(.1025,.107,d0+.0015,d0+.0081)],ca,.0006,(.284,.254));pezzo("sigil",R(.0945,.101,d0,d0+.0096),[],gm,.0006,(.284,.254))
        sol("piano_c",1.5,.62,.035,.02,.006,marmo("mc",(.66,.62,.56),(.34,.30,.25),2.2),asse="z",c=(.10,-2.36,.772));box("sost",(.10,-2.30,.38),(1.2,.4,.74),m["noce"]);s.L("cd","AREA",(.55,-3.5,1.75),17,(1,.93,.84),.9,.7,guarda=(.1,-2.4,.95));s.L("cd2","AREA",(-1.0,-2.9,1.3),6,(.80,.90,1),.5,.8,guarda=(.1,-2.4,.95))
    # ------------------------------------------------ vecchio
    def vecchio(s):
        m=s.m;sc=nodi("scrostata")[0];t=sc.node_tree;b=t.nodes["Principled BSDF"];P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(1.7,1.7,.55);t.links.new(P,mp.inputs[0]);z=xyz(t,P)[2]
        k=rampa(t,_mat(t,"ADD",rumore(t,13,7,.72,mp.outputs[0]).outputs[0],_mat(t,"MULTIPLY",_mat(t,"SUBTRACT",1.,z,cl_=True),.10)),[(.585,0.),(.605,1.)]).outputs[0];ve=_mix(t,"MULTIPLY",1.,(.50,.47,.37),rampa(t,rumore(t,3,5,.6,P).outputs[0],[(.3,.62),(.7,1.)]).outputs[0]);mw=t.nodes.new("ShaderNodeMapping");mw.inputs["Scale"].default_value=(40,40,2.2);t.links.new(P,mw.inputs[0]);le=rampa(t,rumore(t,2,5,.6,mw.outputs[0]).outputs[0],[(.3,(.050,.036,.026)),(.7,(.20,.15,.11))]).outputs[0]
        t.links.new(_mix(t,"MIX",k,ve,le),b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.62;bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.9;bu.inputs["Distance"].default_value=.0025;t.links.new(_mat(t,"SUBTRACT",1.,k),bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"])
        sp=bpy.data.materials.new("vetro_sporco");sp.use_nodes=True;t=sp.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(26,1,1.3);t.links.new(P,mp.inputs[0]);a=rumore(t,1,5,.65,mp.outputs[0]).outputs[0];c=rumore(t,4,6,.7,P).outputs[0];f=_mat(t,"MULTIPLY_ADD",rampa(t,a,[(.42,0.),(.70,.40)]).outputs[0],1.,rampa(t,c,[(.35,.10),(.70,.46)]).outputs[0],cl_=True)
        df=t.nodes.new("ShaderNodeBsdfDiffuse");df.inputs[0].default_value=(.42,.42,.36,1);tl=t.nodes.new("ShaderNodeBsdfTranslucent");tl.inputs[0].default_value=(.62,.64,.60,1);x=t.nodes.new("ShaderNodeMixShader");x.inputs[0].default_value=.7;t.links.new(df.outputs[0],x.inputs[1]);t.links.new(tl.outputs[0],x.inputs[2]);tr=t.nodes.new("ShaderNodeBsdfTransparent");tr.inputs[0].default_value=(.80,.84,.80,1);gl=t.nodes.new("ShaderNodeBsdfGlossy");gl.inputs["Roughness"].default_value=.08;y=t.nodes.new("ShaderNodeMixShader");y.inputs[0].default_value=.06;t.links.new(tr.outputs[0],y.inputs[1]);t.links.new(gl.outputs[0],y.inputs[2]);w=t.nodes.new("ShaderNodeMixShader");t.links.new(f,w.inputs[0]);t.links.new(y.outputs[0],w.inputs[1]);t.links.new(x.outputs[0],w.inputs[2]);t.links.new(w.outputs[0],o.inputs[0])
        B=Costr("tel_v");y=.12
        for x in(-W2+.035,W2-.035): B.box((x,y+.03,HF/2),(.07,.09,HF),sc)
        B.box((0,y+.03,HF-.035),(W2*2-.14,.09,.07),sc);q=B.fine();k=q.modifiers.new("b","BEVEL");k.width=.004;k.segments=2
        ru=pbr("rugg","Rust002",.3,met=.4);fr_=mat("filo",(.75,.78,.76),.3)
        for i in(0,1):
            w=W2-.075;P=vuoto("anta",((-W2+.072) if not i else (W2-.072),y,0),(0,.007 if i else -.003,-.10 if i else 0));sg=1 if not i else -1;B=Costr("anta_v");V=Costr("vetro_v")
            for a in(.045,w-.045): B.box((sg*a,0,1.17),(.09,.045,2.31),sc)
            for z,h in((.085,.15),(.80,.11),(2.285,.09)): B.box((sg*w/2,0,z),(w-.18,.045,h),sc)
            B.box((sg*w/2,.004,.45),(w-.18,.018,.62),sc);B.box((sg*w/2,-.010,.45),(w-.32,.020,.44),sc);B.box((sg*w/2,0,1.55),(.028,.034,1.40),sc);[B.box((sg*w/2,0,z),(w-.18,.034,.028),sc) for z in(1.32,1.78)]
            for j,(z0,z1) in enumerate(((.855,1.306),(1.334,1.766),(1.794,2.24))):
                for h in(0,1):
                    a,b_=(.09,w/2-.014) if not h else (w/2+.014,w-.09)
                    if (i,j,h)==(1,0,1): 
                        B.box((sg*(a+b_)/2,-.004,(z0+z1)/2),(b_-a+.02,.005,z1-z0+.02),pbr("cart","Cardboard004",.6,(.72,.76,.80),mult=.75))
                        for zz in(z0+.01,z1-.01): B.box((sg*(a+b_)/2,-.0075,zz),(b_-a+.05,.001,.05),mat("nastro",(.40,.28,.13),.25,0,.6))
                        continue
                    V.quad((sg*a,.006,z0),(sg*b_,.006,z0),(sg*b_,.006,z1),(sg*a,.006,z1),sp)
                    if (i,j,h)==(0,1,1): c=(sg*(a+.11),z0+.17);r=random.Random(2);[figlio(tubo("crepa",[(c[0],.003,c[1])]+[(c[0]+math.cos(an+r.uniform(-.12,.12))*l,.003,c[1]+math.sin(an+r.uniform(-.12,.12))*l) for l in(.05,.10,.15)],.0009,fr_),P) for an in(.4,1.5,2.6,3.7,4.6,5.5)]
            for z in(.35,1.15,2.05): B.cil((0,-.026,z-.05),(0,-.026,z+.05),.009,ru,14)
            if i: B.box((sg*(w-.045),-.026,1.10),(.034,.006,.17),ru);B.cil((sg*(w-.045),-.026,1.12),(sg*(w-.045),-.065,1.12),.008,ru,14);B.cil((sg*(w-.045),-.062,1.13),(sg*(w-.045)+sg*.02,-.066,1.01),.010,ru,14)
            for o in(B.fine(),V.fine()):
                figlio(o,P)
                if o.name.startswith("vetro"): o.visible_shadow=False;s.via.append(o)
                else: k=o.modifiers.new("b","BEVEL");k.width=.003;k.segments=2
        tp=mat("tapp_v",(.40,.36,.26),.6);macchia(tp,lambda t,P:rampa(t,rumore(t,7,5,.7,P).outputs[0],[(.4,0.),(.7,.8)]).outputs[0],(.35,.33,.28));B=Costr("tapp_v")
        for k in range(12): z=1.93+k*.048;t_=.030*max(0,1-k/9);dz=-.055 if k==0 else 0;B.box((0,.262+.006*(k%2),z+dz),(W2*2-.06,.013,.044),tp,ry=t_+(.03 if k==0 else 0))
        B.fine();tubo("cinghia",cur([(1.24,-.02,2.30),(1.243,-.022,1.6),(1.238,-.024,1.05)],12),.007,mat("cin",(.34,.30,.22),.9));sol("avv",.05,.17,.018,.01,.004,mat("avvp",(.52,.46,.33),.5),c=(1.24,-.010,1.0),rz=-PI/2)
        te=lino_tenda("te_v",(.46,.40,.27),.35);o=tenda2("tv1",-1.74,-1.12,-.10,2.52,te,5,.045,0,3,z0=.10);tubo("bast",[(-1.95,-.10,2.55),(0,-.10,2.535),(1.75,-.10,2.55)],.011,ru);[tubo("an",[(x+.0,-.10+.02*math.cos(a),2.545+.02*math.sin(a)) for a in np.linspace(0,2*PI,18)[:-1]],.002,ru,chiuso=True) for x in(1.2,1.42,1.6)]
        q=sedia("sedia_v",sc,sc);P=vuoto("sd",(-.60,-1.15,0),(0,0,-1.9));[figlio(o,P) for o in q];zi=mat("zinco",(.36,.38,.39),.38,.9);tor("secchio",[(0,.004),(.105,.004),(.110,0),(.112,.01),(.150,.27),(.156,.275),(.152,.28),(.146,.272),(.108,.012),(0,.010)],zi,48,(.46,-.62,0));tor("acq",[(0,.17),(.130,.17)],mat("acq",(.10,.11,.11),.03),40,(.46,-.62,0));tubo("man_s",cur([(.31,-.62,.262),(.33,-.70,.32),(.46,-.76,.35),(.59,-.70,.32),(.61,-.62,.262)],20),.004,zi)
        po=mat("pozza",(.045,.042,.038),.04,0,.5);V=[(.10+(.42+.10*math.sin(3*a)+.05*math.sin(5*a+1))*math.cos(a),-.40+(.22+.05*math.sin(4*a))*math.sin(a),.0016) for a in np.linspace(0,2*PI,60)[:-1]];mesh("pozza",V,[tuple(range(len(V)))],po)
        B=Costr("termo");gh=mat("ghisa",(.44,.42,.36),.5)
        for i in range(9): B.cil((1.62+i*.075,-.13,.16),(1.62+i*.075,-.13,.80),.030,gh,14)
        for z in(.18,.78): B.cil((1.58,-.13,z),(2.26,-.13,z),.024,gh,14)
        B.fine();box("scat",(-2.15,-.62,.20),(.55,.42,.40),pbr("cartb","Cardboard004",.7,mult=.8),0,rz=.25)
def camere(s,b):
    s.svil=dict(s.svil,esp=.5,contr=1.25,sat=1.22) if s.dopo else dict(s.svil,esp=1.0,contr=1.28,sat=1.05)
    if b=="v": s.cam_((.12,-5.15,1.32),0,42,(0,-.035))
    elif b=="l": s.cam_((.12,-5.15,1.32),0,33.5,(0,-.025))
    elif b=="d1": s.svil=dict(s.svil,esp=.1);s.cam_((.62,-3.50,1.62),lens=52,mirino=(.09,-2.50,.965),f=5.6,fuoco=(.10,-2.60,1.0))
    elif b=="d2": s.cam_((.34,-.42,1.17),lens=58,mirino=(.045,.10,1.045),f=2.8,fuoco=(.034,.07,1.06))
    elif b=="d3": s.cam_((-.62,-1.25,1.18),lens=34,mirino=(.30,.20,1.42),f=4,fuoco=(.20,.24,1.4));s.svil=dict(s.svil,esp=.6)
if __name__=="__main__": lavora("serramenti",Ser,camere,1.6,14,sys.argv[1:] if not sys.argv[1:2]==["--"] else sys.argv[2:])
