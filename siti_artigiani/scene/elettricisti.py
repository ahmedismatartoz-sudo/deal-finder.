"""elettricisti · soggiorno-cucina di sera: penombra con lampadina nuda e fili -> luci calde a incasso, LED, sospensioni.
TEMPO=480 ./blender.sh $PWD/rip/elettricisti.py prima dopo prof | d1 d2 d3 | prima_l dopo_l prof_l | prova …"""
import sys;sys.path.insert(0,"/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d/rip")
from el_base import *
X0,X1,Y0,H,HC=-2.95,2.95,-7.2,2.80,2.64      # HC = controsoffitto, lascia la gola sul muro di fondo
PX,PY=.72,-3.0                                # spalla con quadretto e applique
WX=(-2.12,-1.14);LX=-.985                     # portafinestra, taglio di luce
CAL=(1,.77,.52);FAR=[(x,y) for y in(-.98,-2.62,-3.72) for x in(-.42,.62)];PEN=[(-.50,-1.68),(.20,-1.68),(.90,-1.68)];ZP=1.60
def nastro(B,x,za,zb,w,m,seme,y):
    """bordo di intonaco grezzo, frastagliato, attorno a una traccia verticale"""
    r=random.Random(seme);n=int((zb-za)/.035);
    for sg in(-1,1):
        q=[(x+sg*w/2,za+(zb-za)*i/n,x+sg*(w/2+.012+.030*r.random()**1.6)) for i in range(n+1)]
        for a,b in zip(q,q[1:]): B.quad((a[0],y,a[1]),(a[2],y,a[1]),(b[2],y,b[1]),(b[0],y,b[1]),m)
class Ele(Auto):
    tg=.13
    svil=dict(esp=0,bloom=.11,sat=1.06,contr=1.24,vign=.22,grana=.004)
    def costruisci(s):
        if s.det=="d1": return s.quadro_el()
        S,m,d=s.S,s.m,s.dopo;s.ci=Cielo(S,(.36,.30,.42),(.035,.075,.24),.42 if d else .36);s.fuori()
        mu=intonaco("muro",(.70,.655,.585),2.6,.9,.10,.05);so=intonaco("soff",(.76,.735,.69),4,.92,.04,.03);ne=s.ne=mat("nero_op",(.016,.016,.017),.42);ot=s.ot=metallo("ottone_",(.70,.47,.22),.24)
        arg=s.arg=intonaco("argilla",(.30,.205,.145),2.6,.93,.16,.15)
        B=Costr("stanza");B.parete((X0,0,0),(1,0,0),(0,-1,0),X1-X0,H,[(WX[0]-X0,WX[1]-X0,0,2.34)],mu,.32);B.quad((X0,Y0,0),(X0,0,0),(X0,0,H),(X0,Y0,H),mu);B.quad((X1,Y0,0),(X1,0,0),(X1,0,H),(X1,Y0,H),mu);B.quad((X0,Y0,0),(X1,Y0,0),(X1,Y0,H),(X0,Y0,H),mu);B.quad((X0-1,Y0-1,H),(X1+1,Y0-1,H),(X1+1,.33,H),(X0-1,.33,H),so)
        # controsoffitto con il taglio per il profilo di luce
        g=.0125
        for a,b in((X0,LX-g),(LX+g,X1)): B.box(((a+b)/2,(Y0-.17)/2,HC+.03),(b-a,-Y0-.17,.06),so)
        B.box((LX,(Y0-.17)/2,HC+.05),(2*g,-Y0-.17,.02),ne);B.fine()
        pav=pbr("gres","Concrete036",2.6,(.62,.52,.42) if d else (.50,.45,.40),r=.21 if d else .55,bump=.10,mult=.78,macchie=.22);box("pav",(0,Y0/2,-.03),(X1-X0,-Y0+.7,.06),pav);fu=mat("fuga",(.10,.085,.07),.8);B=Costr("fughe")
        for i in range(-2,3): B.box((-.10+1.2*i,Y0/2,.0002),(.0028,-Y0,.0006),fu)
        for i in range(7): B.box((0,-.62-1.2*i,.0002),(X1-X0,.0028,.0006),fu)
        ba=mat("batt",(.62,.58,.51),.5);B.box(((WX[1]+-.86)/2,-.007,.04),(-.86-WX[1],.014,.08),ba);B.box(((X0+WX[0])/2,-.007,.04),(WX[0]-X0,.014,.08),ba);B.fine()
        infisso("inf",(WX[0],0,0),(1,0,0),WX[1]-WX[0],2.34,1,ne,None,(0,-1,0),.055,.07,arretra=.14);v=mesh("vetro_f",[(WX[0],.14,0),(WX[1],.14,0),(WX[1],.14,2.34),(WX[0],.14,2.34)],[(0,1,2,3)],vetro("vetro_inf",(.95,.98,1),0));v.visible_shadow=False;s.via.append(v)
        s.cucina(mu,so);s.spalla(arg,mu)
        (s.acceso if d else s.spento)()
    def fuori(s):
        s.ct=Citta("citta",quartiere(5,100,48,150,80,(8,19),.8,-9,(9,16)),(2.1,2.9),((.40,.33,.27),(.33,.33,.36),(.47,.41,.35)));s.ct.metti(.055,1.5 if s.dopo else .42,.05,(.55,.66,1.),(.10,.12,.24),.75);box("terr",(-1.6,1.4,-.05),(4,2.2,.08),mat("terr_m",(.10,.10,.11),.35));B=Costr("ring");ne=mat("ring",(.012,.012,.013),.5)
        for i in range(34): B.box((-3.4+i*.11,2.3,.5),(.012,.012,1.0),ne)
        B.box((-1.6,2.3,1.0),(3.9,.04,.03),ne);B.fine();fo=foglia_m("fo_t",(.02,.05,.02),(.05,.10,.04));tor("vaso_t",[(0,0),(.17,0),(.22,.38),(.20,.38),(0,.34)],mat("vaso_tm",(.05,.05,.052),.6),40,(-1.95,1.7,-.01));gambi("oliv_t",(-1.95,1.7,.36),.95,(.05,.09,.04),18,2,.07,.55)
    # -------------------------------------------- cucina: uguale prima e dopo
    def cucina(s,mu,so):
        d=s.dopo;ve=s.ve=mat("verde",(.040,.058,.046),.42);noc=s.noc=legno("noce_c","Wood066",1.0,(.70,.60,.52),1.45,r=.36,coat=.12,sat=.62);mar=s.mar=marmo("marmo_c",(.66,.60,.52),(.30,.21,.14),1.1,.10,.75,.88);ne=s.ne;ot=s.ot;K0,K1,KC=-.86,X1,.80
        B=Costr("basi");B.box(((K0+KC)/2,-.29,.05),(KC-K0,.50,.10),ne);B.box(((K0+KC)/2+.001,-.29,.47),(KC-K0-.002,.56,.76),ne);xs=np.linspace(K0,KC,4)
        for i in range(3):
            for a,b in(((.105,.47),(.476,.835)) if i==1 else ((.105,.835),)): B.box(((xs[i]+xs[i+1])/2,-.581,(a+b)/2),(xs[i+1]-xs[i]-.005,.022,b-a),ve)
        B.box((K0-.010,-.30,.44),(.020,.60,.88),ve)
        # colonne di noce col forno
        B.box(((KC+K1)/2,-.29,HC/2+.05),(K1-KC-.01,.56,HC-.10),ne);x=KC
        for i,w in enumerate((.60,.55,.5,.48)):
            for a,b in(((.10,.735),(1.965,HC-.012)) if i==0 else ((.10,HC-.012),)): B.box((x+w/2,-.592,(a+b)/2),(w-.004,.022,b-a),noc)
            x+=w
        B.box((KC-.009,-.30,HC/2),(.018,.60,HC-.02),noc);q=B.fine();b=q.modifiers.new("b","BEVEL");b.width=.0015;b.segments=2
        vn=s.vn=mat("vetro_n",(.006,.006,.007),.05,0,1)
        for z in(1.045,1.66): sol("forno",.592,.598,.022,.004,.003,vn,c=(KC+.30,-.592,z),rz=-PI/2);tubo("man",[(KC+.07,-.642,z+.215),(KC+.53,-.642,z+.215)],.0065,ot);[tubo("man_",[(x,-.60,z+.215),(x,-.642,z+.215)],.0045,ot) for x in(KC+.10,KC+.50)]
        sol("piano_f",KC-K0+.01,.63,.030,.004,.003,mar,asse="z",c=((K0+KC)/2-.006,-.315,.897));box("alzata",((K0+KC)/2,-.010,1.205),(KC-K0,.020,.59),mar);sol("mensola",KC-K0-.02,.27,.040,.004,.003,noc,asse="z",c=((K0+KC)/2-.01,-.135,1.52));sol("induz",.56,.48,.004,.01,.0015,vn,asse="z",c=(.42,-.30,.914))
        tubo("rub",cur([(-.45,-.12,.912),(-.45,-.12,1.12),(-.45,-.14,1.22),(-.45,-.24,1.25),(-.45,-.31,1.19),(-.45,-.315,1.12)],36),.0115,ot);cil("rub_b",(-.45,-.12,.925),.023,.025,ot,36);box("vasca",(-.45,-.32,.9125),(.44,.34,.002),mat("vasca",(.02,.02,.02),.3))
        # isola: lastra, corpo cannettato, sottile stacco per il LED
        ix0,ix1,iy0,iy1=-.86,1.26,-2.06,-1.28;sol("isola_p",ix1-ix0,iy1-iy0,.045,.004,.003,mar,asse="z",c=((ix0+ix1)/2,(iy0+iy1)/2,.9025));B=Costr("isola");yb=iy0+.24;B.box(((ix0+ix1)/2,(yb+iy1)/2,.05),(ix1-ix0-.16,iy1-yb-.10,.10),ne);B.box(((ix0+ix1)/2,(yb+iy1)/2,.475),(ix1-ix0-.04,iy1-yb-.03,.75),noc);n=62;x_=np.linspace(ix0+.03,ix1-.03,n)
        for x in x_: B.cil((x,yb+.006,.105),(x,yb+.006,.845),.0150,noc,12,tappi=True)
        B.fine();s.isy=yb
    def sospeso(s,x,y,zb,acceso,vic=False):
        """sospensione: campana di vetro cannettato fume', portalampada d'ottone, globo con filamento. zb = quota del centro del globo"""
        ot,ne=s.ot,s.ne;N=288 if vic else 144;kk=36;pr=np.array([(.026,.165),(.034,.163),(.052,.150),(.078,.125),(.101,.088),(.117,.045),(.127,.000),(.133,-.050),(.136,-.092),(.137,-.100),(.1355,-.104),(.1335,-.100)]);u=np.linspace(0,len(pr)-1,34 if vic else 22);R=np.interp(u,range(len(pr)),pr[:,0]);Z=np.interp(u,range(len(pr)),pr[:,1]);k3=np.ones(5)/5
        if vic: P2=np.array(cur([(a,0,b) for a,b in pr],60));R,Z=P2[:,0],P2[:,2]
        a=np.arange(N)*2*PI/N;am=.0022*np.clip((R-.035)/.03,0,1)*np.clip((.0+Z+.098)/.02,0,1);RR=R[:,None]+am[:,None]*np.cos(kk*a)[None];V=np.stack([x+RR*np.cos(a),y+RR*np.sin(a),np.repeat(zb+Z[:,None],N,1)],-1).reshape(-1,3);n=len(R);i,j=np.meshgrid(np.arange(n-1),np.arange(N),indexing="ij");i,j=i.ravel(),j.ravel();q=(j+1)%N
        ve=bpy.data.materials.get("fume") or vetro("fume",(.93,.80,.62),.0,1.52);o=mesh_np("campana",V,np.stack([i*N+j,i*N+q,(i+1)*N+q,(i+1)*N+j],1)[:,::-1],ve,liscio=True);o.visible_shadow=False;s.via.append(o)
        tor("cappuccio",[(0,.245),(.006,.245),(.010,.238),(.012,.226),(.024,.218),(.028,.210),(.028,.176),(.036,.170),(.036,.158),(.028,.154),(.0215,.150),(.0215,.098),(.019,.094),(0,.094)],ot,64,(x,y,zb));tubo("cavo",[(x,y,zb+.24),(x,y,HC)],.0027,ne);tor("rosone",[(0,-.024),(.045,-.024),(.050,-.020),(.050,0),(0,0)],ot,56,(x,y,HC))
        for z in(.182,.190,.198): tor("zig",[(.0282,z-.0012),(.0290,z),(.0282,z+.0012)],ot,48,(x,y,zb))
        # globo
        gl=bpy.data.materials.get("globo")
        if not gl:
            gl=vetro("globo",(1,.90,.72),0,1.5)
            if acceso:
                t=gl.node_tree;o_=next(k for k in t.nodes if k.type=="OUTPUT_MATERIAL");x0=o_.inputs[0].links[0].from_node;lw=t.nodes.new("ShaderNodeLayerWeight");e=t.nodes.new("ShaderNodeEmission");e.inputs[0].default_value=(1,.50,.17,1);f=_mat(t,"POWER",_mat(t,"SUBTRACT",1.,lw.outputs[1]),2.2);t.links.new(_mat(t,"MULTIPLY",f,.55 if vic else 5.),e.inputs[1]);ad=t.nodes.new("ShaderNodeAddShader");t.links.new(x0.outputs[0],ad.inputs[0]);t.links.new(e.outputs[0],ad.inputs[1]);t.links.new(ad.outputs[0],o_.inputs[0]);gl.cycles.emission_sampling="NONE"
        gp=[(.013,.098),(.0135,.080),(.017,.062),(.030,.044)]+[(.0475*math.sin(q),.0475*math.cos(q)) for q in np.linspace(.62,PI,26)];g=tor("globo",[(max(1e-5,a_),b_) for a_,b_ in gp][::-1],gl,56,(x,y,zb));g.visible_shadow=False;s.via.append(g)
        fi=bpy.data.materials.get("filam") or (emis("filam",(1,.50,.16),38 if vic else 60) if acceso else mat("filam",(.30,.20,.08),.4));st=bpy.data.materials.get("stelo") or mat("stelo",(.55,.45,.35),.1,0,1);B=Costr("fila");B.cil((x,y,zb+.092),(x,y,zb+.030),.0045,st,12,.0025)
        for k in range(6):
            a0=k*PI/3+.2;P=[(x+.0065*math.cos(a0),y+.0065*math.sin(a0),zb+.030)]+[(x+(.0065+.011*math.sin(PI*u_))*math.cos(a0+.9*u_),y+(.0065+.011*math.sin(PI*u_))*math.sin(a0+.9*u_),zb+.030-.056*u_) for u_ in np.linspace(.05,1,14)];B.tubo(P,.00115 if vic else .0016,fi,8)
        B.fine()
    def spalla(s,arg,mu):
        """spalla di muro verso la camera: tracce e scatole aperte prima, applique e placca dopo"""
        d=s.dopo;T=.12;B=Costr("spalla");w=X1-PX;xi=s.xi=1.0-PX
        bu=[] if d else [(xi-.024,xi+.024,1.148,1.70),(xi-.024,xi+.024,1.86,HC),(xi-.10,xi+.10,1.70,1.86),(xi-.055,xi+.055,1.072,1.148)]
        B.parete((PX,PY,0),(1,0,0),(0,-1,0),w,HC,bu,arg,.035,mat("grezzo",(.20,.17,.14),.95) if bu else None);B.quad((PX,PY,0),(PX,PY+T,0),(PX,PY+T,HC),(PX,PY,HC),arg);B.quad((PX,PY+T,0),(X1,PY+T,0),(X1,PY+T,HC),(PX,PY+T,HC),arg)
        if bu:
            ma=malt("fondo",(.24,.21,.18));B.quad((PX+xi-.12,PY+.034,1.0),(PX+xi+.12,PY+.034,1.0),(PX+xi+.12,PY+.034,HC),(PX+xi-.12,PY+.034,HC),ma);gz=malt("rasante",(.52,.50,.46));nastro(B,1.0,1.150,1.70,.048,gz,2,PY-.0012);nastro(B,1.0,1.86,HC,.048,gz,5,PY-.0012);nastro(B,1.0,1.69,1.87,.20,gz,7,PY-.0010);nastro(B,1.0,1.066,1.154,.11,gz,9,PY-.0010)
        B.box(((PX+X1)/2,PY-.006,.04),(w,.012,.08),arg);B.fine()
    def acceso(s):
        m=s.m;ot,ne=s.ot,s.ne;le=emis("led",(1,.74,.46),14);lk=emis("led_k",(1,.80,.56),9)
        # taglio di luce: corre sul soffitto e scende sul muro
        box("tl_s",(LX,(Y0-.17)/2,HC+.012),(.024,-Y0-.18,.004),lk);box("tl_b",(LX,-.0035,(HC+H)/2-.0),(.030,.006,.30),ne);box("tl_m",(LX,-.004,1.36),(.024,.007,2.56),lk);s.L("tl_a","AREA",(LX,-2.9,HC-.01),22,CAL,.03,5.2,guarda=(LX,-2.9,0),lucida=False);s.L("tl_c","AREA",(LX,-.03,1.4),5,CAL,.03,2.4,guarda=(LX,-3,1.4),lucida=False);s.lu["tl_a"].rotation_mode="XYZ";s.lu["tl_a"].rotation_euler=(0,0,0)
        # gola sul muro di fondo, sottomensola, sotto isola, zoccolo
        s.L("gola","AREA",(0,-.085,HC+.06),32,(1,.76,.50),X1-X0-.1,.05,guarda=(0,-.03,0));box("gola_e",(0,-.155,HC+.075),(X1-X0,.012,.012),le)
        box("sm",(-.03,-.235,1.497),(1.60,.010,.004),le);s.L("sm_l","AREA",(-.03,-.20,1.49),13,(1,.78,.54),1.6,.05,guarda=(-.03,-.10,.9))
        box("si",(.20,-1.845,.874),(2.0,.010,.004),le);s.L("si_l","AREA",(.20,-1.86,.868),9,(1,.68,.38),2.0,.05,guarda=(.20,-1.84,0));box("zo",(.20,-1.80,.098),(1.9,.010,.004),le);s.L("zo_l","AREA",(.20,-1.86,.085),4,(1,.66,.36),1.9,.04,guarda=(.20,-2.0,0));s.L("zk_l","AREA",(-.03,-.60,.085),2.5,(1,.66,.36),1.6,.04,guarda=(-.03,-.8,0))
        # faretti a incasso
        fe=emis("far_e",(1,.80,.56),24)
        for i,(x,y) in enumerate(FAR): tor("ghiera",[(.030,.012),(.031,0),(.044,-.003),(.046,0),(.046,.004)],ne,44,(x,y,HC));cil("far",(x,y,HC-.0010),.0305,.0016,fe,32);s.L(f"f{i}","SPOT",(x,y,HC-.02),(26,26,22,22,26,26)[i],(1,.82,.60),.03,guarda=(x,y,0),spot=74,blend=.75,lucida=False)
        for i,(x,y) in enumerate(PEN): s.sospeso(x,y,ZP,True,vic=s.det=="d3" and i==0);s.L(f"p{i}","POINT",(x,y,ZP),11,(1,.62,.30),.045,lucida=False)
        # applique e placca sulla spalla
        ax,az=1.0,1.78;sol("appl",.085,.21,.050,.010,.004,ot,c=(ax,PY-.030,az),rz=-PI/2);sol("appl_p",.05,.10,.012,.004,.002,ot,c=(ax,PY-.006,az),rz=-PI/2)
        for sg in(-1,1): box("appl_e",(ax,PY-.030,az+sg*.1055),(.060,.032,.002),emis("ap_e",(1,.74,.46),30));s.L(f"a{sg}","SPOT",(ax,PY-.040,az+sg*.112),15 if s.det!="d2" else 11,(1,.70,.40),.012,guarda=(ax,PY-.022,az+sg*2),spot=96,blend=.55,lucida=False)
        s.placca(1.0,1.11)
        # soggiorno: tappeto, poltrona, tavolino, lampade
        noc=s.noc;cog=tela("cognac",(.205,.088,.042),300,.62,.5,.006,sheen=.15);boc=tela("boucle",(.56,.49,.40),190,.97,.9,.006);tor("tap",[(0,0),(.97,0),(.985,.004),(.98,.012),(0,.012)],tela("tappeto",(.36,.31,.25),110,.98,1.),128,(-.42,-3.12,.001))
        if s.det is None:
            poltrona(cog,noc,(-.90,-3.10,.015),.55);cuscino("cu",(-.92,-3.09,.66),.42,.40,.15,(0,1.05,.62),boc)
        lx,ly=(-1.13,-2.30) if s.det=="d2" else (-1.42,-2.55);tor("lt_b",[(0,0),(.13,0),(.135,.006),(.135,.016),(.02,.022),(0,.022)],ne,48,(lx,ly,0));tubo("lt_a",[(lx,ly,.02),(lx,ly,1.42)],.008,ot);pa=mat("paral",(.80,.70,.55),.85,0,0,(1,.60,.29),1.9);tor("lt_p",[(.185,1.27),(.186,1.27),(.155,1.56),(.154,1.56),(.184,1.275)],pa,64,(lx,ly,0));s.L("lt","POINT",(lx,ly,1.44),13,(1,.64,.34),.05,lucida=False)
        tx,ty=.16,-3.36;tor("tav",[(0,0),(.19,0),(.20,.01),(.195,.03),(.10,.07),(.075,.16),(.075,.25),(.13,.345),(.34,.365),(.35,.372),(.35,.392),(.342,.40),(0,.40)],noc,96,(tx,ty,.015));z=.416
        op=mat("opale",(.85,.74,.58),.30,0,.4,(1,.62,.30),2.6);tor("fu_b",[(0,0),(.055,0),(.058,.006),(.030,.022),(.016,.05),(.014,.17),(0,.17)],ot,56,(tx-.11,ty+.09,z));tor("fu_c",[(.014,.150),(.050,.152),(.092,.160),(.104,.172),(.101,.192),(.080,.222),(.045,.242),(0,.248)],op,64,(tx-.11,ty+.09,z));s.L("fu","POINT",(tx-.11,ty+.09,z+.13),3.5,(1,.62,.30),.05,lucida=False)
        sol("lib1",.24,.31,.028,.004,.002,mat("lc1",(.05,.09,.075),.5),asse="z",c=(tx+.10,ty-.09,z+.014),rz=.5);sol("lib2",.19,.26,.022,.004,.002,mat("lc2",(.52,.46,.37),.5),asse="z",c=(tx+.10,ty-.09,z+.039),rz=.28);tz=tazzina("tz",m["cer"]);tz.location=(tx+.09,ty-.09,z+.0505)
        # oggetti in cucina
        ce=[mat("ce0",(.62,.57,.49),.35),mat("ce1",(.27,.125,.065),.5),mat("ce2",(.14,.145,.14),.45),mat("ce3",(.06,.085,.065),.3,0,.4)];zz=1.5405
        for i,(x,k) in enumerate(((-.74,0),(-.62,3),(-.46,1),(-.28,2),(-.12,0),(.10,1),(.28,3),(.46,2),(.62,0))):
            q=ce[(i*3+1)%4]
            if k==0: [tor("pila",[(0,j*.013),(.05,j*.013),(.080,j*.013+.011),(.078,j*.013+.012),(0,j*.013+.004)],q,40,(x,-.13,zz)) for j in range(6)]
            elif k==1: tor("vs",[(0,0),(.045,0),(.062,.04),(.058,.10),(.030,.155),(.028,.20),(.034,.215),(.028,.215),(.022,.19),(0,.15)],q,44,(x,-.13,zz))
            elif k==2: [tor("cio",[(0,j*.03),(.03,j*.03),(.062,j*.03+.045),(.059,j*.03+.045),(.03,j*.03+.006),(0,j*.03+.005)],q,40,(x,-.13,zz)) for j in range(3)]
            else: tor("br",[(0,0),(.042,0),(.048,.05),(.040,.13),(.044,.16),(.040,.16),(.036,.13),(0,.12)],q,40,(x,-.13,zz))
        gambi("ram",(.10,-.13,zz+.20),.30,(.09,.12,.05),9,4,.045,.6);sol("tagl",.28,.40,.022,.05,.004,noc,c=(-.12,-.055,1.115),rz=-PI/2).rotation_euler.y=-.0;mk=moka("mok",metallo("mk_a",(.62,.63,.65),.22),ne);mk.location=(.44,-.30,.918);mk.rotation_euler.z=2.2
        o=tor("ciot",[(0,.006),(.05,.006),(.055,0),(.062,.006),(.13,.055),(.158,.092),(.153,.093),(.125,.060),(.05,.014),(0,.012)],ce[2],72,(-.18,-1.62,.925));lm=mat("arancia",(.72,.26,.02),.42,0,.12);[sfera("ar",(-.18+a,-1.62+b,.925+c),.040,lm,28) for a,b,c in((-.055,-.03,.060),(.05,-.04,.060),(.0,.055,.060),(.005,-.005,.118))]
        tor("vg",[(0,0),(.05,0),(.085,.06),(.088,.13),(.045,.20),(.034,.24),(.040,.265),(.034,.265),(.028,.235),(0,.21)],ce[1],64,(.72,-1.58,.925));gambi("ramg",(.72,-1.58,1.16),.52,(.075,.105,.05),13,8,.05,.55)
        s.sgabelli(noc,boc)
        s.fondo_l(True)
        s.L("fin","AREA",(-1.63,.30,1.25),16,(.30,.46,1),.9,2.1,guarda=(-1.2,-3,.7),lucida=False);s.L("soffio","AREA",(.0,-5.6,2.5),11,(1,.80,.60),3,1.6,guarda=(0,-3,.6),lucida=False)
    def sgabelli(s,leg,pa):
        for i,x in enumerate((-.42,.24,.90)):
            P=vuoto("sg",(x,-2.12,0),(0,0,PI/2+.10*(i-1)));B=Costr("sgab");[B.cil((a*.19,b*.18,0),(a*.150,b*.145,.62),.0125,s.ne,12,.015) for a in(-1,1) for b in(-1,1)];[B.cil((a*.178,-.168,.20),(a*.178,.168,.20),.008,s.ot,10) for a in(-1,1)];[B.cil((-.175,b*.165,.26),(.175,b*.165,.26),.008,s.ot,10) for b in(-1,1)];figlio(B.fine(),P);figlio(sol("sed_",.38,.38,.060,.08,.024,pa,asse="z",c=(0,0,.65)),P);n=15;V=[];F=[]
            for k in range(n): a=PI-1.0+2.0*k/(n-1);V+=[(r_*math.cos(a),r_*math.sin(a),z_) for r_,z_ in((.195,.72),(.195,.88),(.170,.88),(.170,.72))]
            for k in range(n-1): F+=[(k*4+j,k*4+(j+1)%4,k*4+4+(j+1)%4,k*4+4+j) for j in range(4)]
            F+=[(0,1,2,3),((n-1)*4+3,(n-1)*4+2,(n-1)*4+1,(n-1)*4)];o=mesh("spal",V,F,pa,liscio=False);b=o.modifiers.new("b","BEVEL");b.width=.009;b.segments=3;figlio(o,P);[figlio(tubo("sp_t",[(-.150,y_,.62),(-.182,y_,.80)],.007,s.ne),P) for y_ in(-.07,.07)]
    def fondo_l(s,d):
        """libreria sulla parete sinistra: si vede solo nelle viste larghe"""
        noc=s.noc;B=Costr("libr");y0,y1=-4.2,-.55;x=X0+.15
        for z in(.42,.86,1.30,1.74,2.18): B.box((x,(y0+y1)/2,z),(.30,y1-y0,.032),noc)
        for y in np.linspace(y0,y1,5): B.box((x,y,1.10),(.30,.032,2.20),noc)
        B.box((X0+.012,(y0+y1)/2,1.10),(.02,y1-y0,2.2),s.ve);B.box((x,(y0+y1)/2,.21),(.32,y1-y0+.03,.42),s.ve);B.fine()
        if d:
            le=bpy.data.materials["led"]
            for i,z in enumerate((.86,1.30,1.74,2.18)): box("lb_e",(X0+.045,(y0+y1)/2,z-.020),(.010,y1-y0-.06,.005),le);s.L(f"lb{i}","AREA",(X0+.07,(y0+y1)/2,z-.024),4.5,(1,.70,.42),y1-y0,.05,guarda=(X0+.09,(y0+y1)/2,0));s.lu[f"lb{i}"].rotation_mode="XYZ";s.lu[f"lb{i}"].rotation_euler=(0,0,PI/2)
            ys=np.linspace(y0,y1,5)
            for i,(k,z) in enumerate(((0,.436),(1,.436),(2,.876),(3,.876),(0,1.316),(1,1.316),(3,1.316),(2,1.756),(0,1.756))): libri(f"li{i}",X0+.05,ys[k]+.05,ys[k]+(.75 if i%2 else .5),z,i,.17,(.17,.27))
    def placca(s,x,z):
        """placca di vetro nero satinato con tre tasti d'ottone spazzolato e una lucina"""
        ot=metallo("ott_sp",(.60,.42,.22),.30);t=ot.node_tree;b=t.nodes["Principled BSDF"];mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(60,60,1400);t.links.new(t.nodes.new("ShaderNodeNewGeometry").outputs["Position"],mp.inputs[0]);n=rumore(t,1,2,.5,mp.outputs[0]).outputs[0];t.links.new(_mat(t,"MULTIPLY_ADD",n,.30,.14),b.inputs["Roughness"]);bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.25;bu.inputs["Distance"].default_value=.0002;t.links.new(n,bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"])
        nv=mat("pl_n",(.014,.013,.012),.22,0,.6);y=PY;sol("pl",.128,.086,.0080,.0065,.0026,nv,c=(x,y-.0040,z),rz=-PI/2,seg=12,bs=6);sol("pl_in",.0725,.0500,.0012,.0010,.0004,s.ne,c=(x,y-.0084,z),rz=-PI/2)
        for i in range(3):
            o=sol("tasto",.0226,.0480,.0052,.0011,.0009,ot,c=(x+(i-1)*.0236,y-.0102,z),rz=-PI/2,bs=5);o.rotation_euler=(0,(.045,-.045,.045)[i],-PI/2)
            if i!=1: cil("spia",(x+(i-1)*.0236,y-.0134,z-.0175),.0009,.0014,emis("spia",(.95,.98,1),9),16).rotation_euler.x=PI/2
        if s.det=="d2": s.L("cp","AREA",(.62,-3.42,1.62),2.6,(1,.90,.76),.16,.30,guarda=(x,y,z));s.L("cq","AREA",(1.75,-3.30,1.0),.9,(.62,.76,1),.10,.5,guarda=(x,y,z))
    # -------------------------------------------- prima
    def spento(s):
        m=s.m;ne,ot=s.ne,s.ot;C=[mat("cb",(.03,.14,.52),.4),mat("cm",(.17,.065,.028),.4),mat("cn",(.016,.016,.018),.4),mat("cg",(.40,.41,.42),.4),mat("cgv",(.06,.38,.07),.4),mat("cgi",(.72,.55,.03),.4),mat("cr",(.45,.03,.02),.4)];ram=metallo("rame",(.80,.36,.18),.25);W=[];Wr=[];r=random.Random(5)
        def filo(P,k,sp=True):
            W.append((cur(P,22),k))
            if sp: a,b=Vector(W[-1][0][-2]),Vector(W[-1][0][-1]);e=(b-a).normalized();Wr.append(([tuple(b-e*.001),tuple(b+e*.012)],0))
        COL=(0,1,(4,5),2,3,6,0,1)
        # fori dei faretti e delle sospensioni, con i fili che pendono
        for x,y in FAR:
            cil("foro",(x,y,HC-.0006),.042,.0014,mat("buio",(.004,.004,.004),1),32)
            for k in range(3): a=r.uniform(0,6.28);l=r.uniform(.16,.27);filo([(x,y,HC+.02),(x+.01*math.cos(a),y+.01*math.sin(a),HC-.04),(x+.05*math.cos(a),y+.05*math.sin(a),HC-l*.6),(x+.045*math.cos(a+.5),y+.045*math.sin(a+.5),HC-l)],COL[k])
        for x,y in(PEN[0],PEN[2]):
            cil("foro",(x,y,HC-.0006),.018,.0014,bpy.data.materials["buio"],24)
            for k in range(3): a=k*2.1+x;l=.44+.07*k;filo([(x,y,HC+.02),(x+.006*math.cos(a),y+.006*math.sin(a),HC-.1),(x+.012*math.cos(a),y+.012*math.sin(a),HC-l*.75),(x+.035*math.cos(a),y+.035*math.sin(a),HC-l)],COL[k])
        for k in range(3): filo([(LX+.004*(k-1),-.9,HC+.03),(LX+.004*(k-1),-.86,HC-.05),(LX-.03+.03*k,-.84,HC-.22-.04*k)],COL[k])
        for k in range(3): filo([(LX+.02*(k-1),-.004,1.20),(LX+.02*(k-1),-.05,1.21),(LX+.03*(k-1),-.09,1.12),(LX+.035*(k-1),-.08,1.0-.03*k)],COL[k])
        # lampadina nuda al centro
        x,y=PEN[1];z=1.93;P=cur([(x,y,HC),(x+.008,y,2.40),(x-.006,y,2.12),(x,y,z+.075)],16);tubo("cav",P,.0032,ne);cil("ptl",(x,y,z+.060),.0185,.052,ne,28);tor("lamp",[(max(1e-5,.0315*math.sin(q)),.0315*math.cos(q)) for q in np.linspace(.45,PI,22)][::-1]+[(.0135,.040)],emis("lamp_e",(1,.56,.22),24),40,(x,y,z));s.L("bulbo","POINT",(x,y,z),64,(1,.62,.32),.032,lucida=False).visible_camera=False
        # spalla: corrugati nella traccia, scatole aperte, fili fuori
        co=[mat("cor_n",(.022,.022,.024),.5),mat("cor_v",(.04,.27,.10),.5),mat("cor_b",(.03,.12,.42),.5)];X=1.0
        for i in range(3): x=X+(i-1)*.0155;corrug(f"tr{i}",[(x,PY+.014,1.14),(x+.002,PY+.013,1.4),(x-.001,PY+.014,1.71)],.0078,co[i],.006);corrug(f"tu{i}",[(x,PY+.014,1.85),(x-.002,PY+.013,2.2),(x,PY+.014,HC+.02)],.0078,co[(i+1)%3],.006)
        ar=mat("arancio",(.62,.17,.02),.45);gr=mat("scat_g",(.50,.50,.48),.5);B=Costr("scat")
        for z,w,h,mt in((1.11,.106,.072,ar),(1.78,.194,.154,gr)):
            B.box((X,PY+.030,z),(w,.003,h),mt);[B.box((X+sg*w/2,PY+.012,z),(.003,.042,h),mt) for sg in(-1,1)];[B.box((X,PY+.012,z+sg*h/2),(w,.042,.003),mt) for sg in(-1,1)]
        q=B.fine();b=q.modifiers.new("b","BEVEL");b.width=.0008;b.segments=1
        for k in range(15):
            u=(k%5-2)*.032;v=(k//5-1)*.035;a=r.uniform(-.09,.09);l=r.uniform(.12,.34);z=1.78+v;filo([(X+u*.7,PY+.026,z),(X+u,PY-.03,z+.01),(X+u+a*.4,PY-.085-r.uniform(0,.03),z-l*.25),(X+u+a*.8,PY-.075,z-l*.65),(X+u+a,PY-.045-r.uniform(0,.03),z-l)],COL[k%8])
        for k in range(6): u=(k-2.5)*.014;l=r.uniform(.07,.15);filo([(X+u,PY+.024,1.11),(X+u*1.2,PY-.03,1.12),(X+u*1.8,PY-.062,1.10-l*.4),(X+u*2.1,PY-.05,1.11-l)],COL[k])
        tubi("fili",W,.0019,C,8);tubi("rame_",Wr,.0010,[ram],6);mor=mat("mors",(.70,.68,.62),.35);[box("mor",(X+a,PY-.058,b),(.020,.014,.016),mor,.002,rz=.3) for a,b in((-.045,1.70),(.03,1.66))]
        # cantiere: scala, matasse, valigetta, scatoloni
        al=metallo("allu",(.58,.59,.60),.34);pl=mat("plas",(.45,.07,.03),.5);scala_(al,pl,(-.80,-3.02,0),.42,1.12)
        matassa("mat1",(.25,-3.45,.004),.165,.0125,11,ar,seme=1);matassa("mat2",(.25,-3.45,.100),.160,.0105,6,co[0],seme=3);matassa("mat3",(-.02,-3.92,.002),.105,.0065,12,C[0],False,5)
        car=pbr("cart","Cardboard004",.7,(1,.92,.82),mult=.85);box("sc1",(-1.55,-1.05,.20),(.62,.44,.40),car,.002,rz=.18);box("sc2",(-1.50,-1.02,.52),(.44,.36,.24),car,.002,rz=-.12);na=mat("nas",(.42,.29,.13),.3,0,.6);box("na1",(-1.55,-1.05,.4008),(.62,.055,.001),na,rz=.18)
        valigia((.74,-3.62,0),-.45)
        # sull'isola: bobina, forbici isolate, sospensioni ancora in scatola
        box("sc3",(.88,-1.62,1.035),(.34,.30,.22),car,.002,rz=.12);tor("bob",[(.022,0),(.085,0),(.085,.006),(.036,.006),(.036,.064),(.085,.064),(.085,.070),(.022,.070)],mat("bob_m",(.10,.10,.11),.5),48,(-.45,-1.70,.925));cil("bob_f",(-.45,-1.70,.960),.068,.056,C[1],48)
        for a in(-1,1): tubo("pin",cur([(.12,-1.82,.932),(.17,-1.80+.004*a,.934),(.23,-1.79+.024*a,.934),(.31,-1.77+.030*a,.934)],16),.0085,pl)
        s.fondo_l(False)
        s.L("fin","AREA",(-1.63,.30,1.25),26,(.34,.48,1),.9,2.1,guarda=(-.9,-3,.6),lucida=False);s.L("soffio","AREA",(.4,-6.0,2.4),13,(.55,.66,1),3,1.6,guarda=(0,-2.4,.8),lucida=False)
    # -------------------------------------------- d1: il quadro
    def quadro_el(s):
        S,m=s.S,s.m;mondo(S,A+"/hdri/studio.exr",.16);bi=mat("bianco_q",(.72,.72,.70),.34,0,.15);bi2=mat("bianco_q2",(.56,.565,.56),.42);ner=mat("lev_n",(.016,.017,.019),.34);blu=mat("lev_b",(.018,.075,.30),.32);ard=mat("test",(.62,.20,.03),.35);vit=metallo("vite",(.62,.60,.56),.26);buc=mat("buco",(.006,.006,.006),.9);et=mat("etic",(.80,.80,.78),.25,0,.6);gri=mat("canal",(.20,.215,.23),.48);la=mat("lamiera",(.30,.31,.32),.45,.1);zin=metallo("din",(.62,.62,.60),.30)
        C=[mat("cb",(.022,.12,.48),.32,0,.2),mat("cm",(.17,.062,.025),.32,0,.2),mat("cn",(.014,.014,.016),.3,0,.2),mat("cg",(.33,.34,.35),.32,0,.2),mat("cgv",(.05,.36,.06),.32,0,.2),mat("cgi",(.76,.60,.03),.32,0,.2),mat("pun",(.60,.60,.58),.4),mat("pub",(.05,.16,.55),.4)]
        PR=[(0,-.0425),(-.0435,-.0425),(-.0435,-.0232),(-.0600,-.0222),(-.0610,.0222),(-.0435,.0232),(-.0435,.0425),(0,.0425)];w=.0178
        def modulo(n,poli,lev,test=False):
            B=Costr(n);W=w*poli;estr(B,PR,.0002,W-.0002,bi,.0011);
            for p_ in range(poli):
                x=(p_+.5)*w
                for z in(-.0335,.0335): B.cil((x,-.0430,z),(x,-.0439,z),.0044,buc,20);B.cil((x,-.0430,z),(x,-.0441,z),.0036,vit,20);B.box((x,-.0442,z),(.0058,.0004,.0009),buc,ry=.5+x*40);B.box((x,-.0442,z),(.0009,.0004,.0058),buc,ry=.5+x*40)
                for z in(-.0428,.0428): B.box((x,-.026,z),(.0085,.010,.0010),buc)
                if p_: B.box((p_*w,-.0607,0),(.0005,.0010,.0440),bi2)
            a,b=(.0022,min(W,2.4*w)-.0022) if not test else (.0022,w*1.05);B.box(((a+b)/2,-.0607,.004),(b-a,.0010,.0205),buc)
            B.fine_l=None;q=B
            q.box(((a+b)/2,-.0650,.0075),(b-a-.0024,.0125,.0085),lev,rx=.42);q.box(((a+b)/2,-.0612,.0035),(b-a-.0016,.0060,.0165),lev)
            B.box((W/2,-.0609,-.0135),(W-.0042,.0008,.0078),et);B.box((W/2,-.0610,.0185),(W-.0050,.0006,.0010),blu if test else bi2)
            if test: B.box((w*1.52,-.0618,.0060),(.0075,.0040,.0075),ard)
            o=B.fine();k=o.modifiers.new("b","BEVEL");k.width=.0005;k.segments=2;k.limit_method="ANGLE";o.hide_render=False;o.location=(0,5,0);return o
        A1=modulo("mt1",1,ner);A2=modulo("mt2",2,ner);R2=modulo("rcd",2,blu,True);G4=modulo("gen",4,ner);A1b=modulo("mt1b",1,blu)
        def metti(o,x,z): inst(o,(x,-.006,z))
        ZR=(.20,0,-.20);righe=[[(G4,4),(R2,2),(A1,1),(A1,1),(A1,1),(A1,1),(A1,1),(R2,2),(A1,1),(A1,1),(A1,1)],[(R2,2),(A1,1),(A1,1),(A1,1),(A1,1),(A1,1),(A1,1),(R2,2),(A1,1),(A1,1),(A1b,1),(A1b,1),(A1,1),(A1,1)],[(R2,2),(A1,1),(A1,1),(A1,1),(R2,2),(A1,1),(A1,1),(A1,1),(A1,1),(A1,1),(A2,2),(A1,1)]];W=[];FE=[];r=random.Random(3);LW=17*w;xa=-LW/2
        B=Costr("fondo_q");B.quad((-.5,0,-.6),(.5,0,-.6),(.5,0,.6),(-.5,0,.6),la)
        for z in ZR: B.box((0,-.004,z),(.44,.006,.035),zin);B.box((0,-.0075,z+.0165),(.44,.003,.0025),zin);B.box((0,-.0075,z-.0165),(.44,.003,.0025),zin)
        hc=.040
        for z in(.30,.10,-.10,-.30):
            B.box((0,-.024,z),(.46,.046,hc-.004),buc);B.box((0,-.0555,z),(.46,.0030,hc+.006),gri);[B.box((0,-.052,z+sg*(hc/2+.0022)),(.46,.008,.0016),gri) for sg in(-1,1)]
            for i in range(37):
                for sg in(-1,1): B.box((-.225+i*.0125,-.027,z+sg*hc/2),(.0078,.050,.0016),gri)
        q=B.fine();k=q.modifiers.new("b","BEVEL");k.width=.0006;k.segments=2;k.limit_method="ANGLE"
        for ri,(z,R) in enumerate(zip(ZR,righe)):
            x=xa
            for o,n in R:
                metti(o,x,z)
                for p_ in range(n):
                    xc=x+(p_+.5)*w
                    for sg in(-1,1):
                        zc=z+sg*.0425;zd=z+sg*(.10-hc/2-.004);cop=((0,),(1,)) if n>1 else (((1,) if p_%2==0 else (0,)),)
                        k=[1,0,2,3][p_%4] if n>1 else (1 if sg>0 else (0 if (int(xc*1000)%3==0) else (2 if int(xc*1000)%3==1 else 1)));fan=.0010*math.sin(xc*180+sg)
                        P=[(xc,-.0315,zc-sg*.004),(xc,-.0325,zc+sg*.006),(xc+fan,-.0385-.0018*math.sin(xc*90),zc+sg*.018),(xc+fan*1.4,-.0365,zd-sg*.004),(xc+fan*1.2,-.030,zd+sg*.012)];W.append((cur(P,20),k));FE.append(([(xc,-.0315,zc-sg*.002),(xc,-.0322,zc+sg*.0062)],6 if k!=0 else 7));FE.append(([(xc+fan*.6,-.0368,zc+sg*.0128),(xc+fan*.8,-.0380,zc+sg*.0162)],6))
                x+=n*w
        # terre: morsettiera giallo-verde in basso
        B=Costr("terre");zt=-.395
        for i in range(20):
            x=xa+.006+i*.0152;B.box((x,-.024,zt),(.0064,.046,.052),C[4]);B.box((x+.0066,-.024,zt),(.0062,.044,.050),C[5]);B.cil((x+.003,-.047,zt),(x+.003,-.0482,zt),.0038,vit,18);W.append((cur([(x+.003,-.026,zt+.020),(x+.003,-.027,zt+.034),(x+.003,-.034,zt+.048),(x+.003,-.030,zt+.066),(x+.003,-.026,zt+.080)],16),(4,5)))
        q=B.fine();k=q.modifiers.new("b","BEVEL");k.width=.0007;k.segments=2;tubi("fili",W,.00235,C,12);tubi("punt",FE,.00290,C,12)
        # bordo della cassetta a sinistra, luce
        box("fianco",(-.262,-.055,0),(.004,.115,1.3),la,.001);box("fianco2",(.262,-.055,0),(.004,.115,1.3),la,.001)
        s.L("k","AREA",(-.60,-.45,.62),11,(1,.88,.72),.35,.35,guarda=(0,0,0));s.L("st","AREA",(.62,-.42,.10),3.2,(.80,.90,1),.10,.9,guarda=(0,-.03,0));s.L("ca","AREA",(.05,-.30,-.72),1.6,(1,.62,.34),.5,.15,guarda=(0,0,-.1))
def malt(n,col):
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];f=rumore(t,70,4,.7,g).outputs[0];t.links.new(rampa(t,f,[(.3,tuple(k*.7 for k in col)),(.7,tuple(k*1.2 for k in col))]).outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.95;bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.8;bu.inputs["Distance"].default_value=.003;t.links.new(f,bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def camere(s,b):
    s.svil=dict(Ele.svil);s.tg=.125 if s.dopo else .058
    if b=="v": s.cam_((.0,-6.95,1.38),0,38,(0,-.045))
    elif b=="l": s.tg*=.88 if s.dopo else 1;s.cam_((.0,-6.95,1.38),0,29.5,(0,-.045))
    elif b=="d1": s.tg=.155;s.svil.update(bloom=.06,vign=.24,contr=1.36,sat=1.20);s.cam_((-.17,-.56,.135),lens=46,mirino=(-.012,-.04,-.034),f=5.0,fuoco=(-.03,-.06,.0))
    elif b=="d2": s.tg=.135;s.svil.update(contr=1.40,sat=1.08,bloom=.09);s.cam_((1.25,-3.265,1.175),lens=40,mirino=(.917,PY,1.128),f=3.5,fuoco=(.99,PY-.012,1.11))
    elif b=="d3": s.tg=.105;s.cam_((-1.19,-2.08,1.60),lens=50,mirino=(-.47,-1.68,1.655),f=2.4,fuoco=(-.53,-1.70,1.60))
if __name__=="__main__": lavora("elettricisti",Ele,camere,1.7,9.,sys.argv[1:] if not sys.argv[1:2]==["--"] else sys.argv[2:])
