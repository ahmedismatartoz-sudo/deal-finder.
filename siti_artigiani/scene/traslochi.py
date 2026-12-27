"""traslochi · la stessa sala: prima piena di scatoloni e mobili fasciati, dopo casa in ordine col sole.
./blender.sh $PWD/rip/traslochi.py prova|prima|dopo|prima_l|dopo_l|prof|d1|d2|d3 …   (piu' nomi insieme = una scena sola)"""
import sys;sys.path.insert(0,"/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d/src")
from am_ts_base import *
OUT=N3D+"/web/m/traslochi/";os.makedirs(OUT,exist_ok=True)
X0,X1,Y0,Y1,H=-2.6,2.6,-2.4,5.2,3.1
VISTA=((-.62,-1.55,1.42),(.10,3.2,1.12),30,None,None,0);VISTA_L=((-.45,-1.75,1.42),(.02,3.2,1.16),23,None,None,0)
@robusto
def guscio(S):
    m=dict(bianco=mat("tr_bi",(.80,.79,.76),.42,0,.2),ott=metallo("tr_ott",(.66,.44,.20),.24,0),nero=mat("tr_ne",(.015,.015,.016),.45));cal=intonaco("tr_cal",(.72,.665,.585),2.2,.88,.12,.05);sal=intonaco("tr_sal",(.36,.40,.335),2.0,.88,.12,.07);sof=intonaco("tr_sof",(.80,.78,.74),4,.9,.05,.03);m["cal"]=cal
    stanza("stanza",X0,X1,Y0,Y1,H,{"x0":[(1.0,2.5,.0,2.55)],"y1":[(-1.75,.35,0,2.62)]},dict(x0=cal,x1=cal,y0=cal,y1=sal),sof,.34)
    spina("parquet",X0,X1,Y0,Y1,legno("tr_pa","Planks021",1.5,(.84,.66,.49),.80,rot=PI/4,r=.30,coat=.22,sat=.72),legno("tr_pb","Planks021",1.5,(.76,.59,.43),.74,rot=-PI/4,r=.34,coat=.22,sat=.72),.10,6);box("sotto",(0,1.4,-.04),(6.4,9,.05),m["nero"])
    B=Costr("cornici")
    for z,d in((H-.05,.12),(H-.14,.05)): B.box((X0+d/2,1.4,z),(d,Y1-Y0,.09),sof);B.box((X1-d/2,1.4,z),(d,Y1-Y0,.09),sof);B.box((0,Y1-d/2,z),(X1-X0,d,.09),sof)
    for a,b in((X0,-1.86),(.46,X1)): B.box(((a+b)/2,Y1-.011,.07),(b-a,.022,.14),m["bianco"]);B.box(((a+b)/2,Y1-.015,.145),(b-a,.03,.012),m["bianco"])
    for a,b in((Y0,.9),(2.6,Y1)): B.box((X0+.011,(a+b)/2,.07),(.022,b-a,.14),m["bianco"])
    B.box((X1-.011,(Y0+Y1)/2,.07),(.022,Y1-Y0,.14),m["bianco"])
    for x in(-1.80,.40): B.box((x,Y1-.012,1.33),(.10,.03,2.66),m["bianco"])
    B.box((-.70,Y1-.015,2.68),(2.32,.038,.10),m["bianco"]);B.box((-.70,Y1-.02,2.73),(2.40,.05,.03),m["bianco"])
    for y in(.95,2.55): B.box((X0+.012,y,1.3),(.03,.10,2.6),m["bianco"])
    B.box((X0+.015,1.75,2.62),(.038,1.72,.10),m["bianco"]);B.fine()
    v=vetro("tr_v",(.96,.98,1),.0);infisso2("inf",(-1.75,Y1,0),(1,0,0),2.10,2.62,2,m["bianco"],v,(0,-1,0),g=.075,p_=.06,trav=2,arretra=.16);infisso2("inf2",(X0,2.5,0),(0,-1,0),1.5,2.55,2,m["bianco"],v,(1,0,0),g=.07,p_=.06,trav=2,arretra=.16)
    so=pbr("tr_sog","Concrete036",1.1,(1.0,.93,.84),r=.4,bump=.1,mult=1.2);box("soglia",(X0-.165,1.75,.004),(.35,1.52,.016),so);box("soglia",(-.70,Y1+.165,.004),(2.12,.35,.016),so)
    # balcone e fuori
    B=Costr("balcone");pi_=pbr("tr_bal","Concrete036",1.2,(.9,.87,.8),r=.8,bump=.2);B.box((-.7,Y1+.95,-.06),(4.2,1.25,.10),pi_);[B.box((x,Y1+1.45,.50),(.014,.014,.98),m["nero"]) for x in np.arange(-2.7,1.4,.115)];[B.box((-.7,Y1+1.45,z),(4.2,.035,.03),m["nero"]) for z in(.06,1.0)];B.fine()
    r=random.Random(4);fm=foglia_m("tr_fo",(.045,.11,.025),(.13,.24,.055),.45);tr=mat("tr_tro",(.06,.045,.03),.9)
    for x,y,h,s_ in((-3.3,11.5,6.0,2),(.9,13.0,6.6,5),(4.6,12.5,5.6,8)):
        for o in albero(f"alb{s_}",h,tr,fm,s_,foglie_n=20000,mis=.15): link(o);o.location=(x,y,-3.2)
    fc=[intonaco(f"tr_f{i}",c,1.,.9,.1,.1) for i,c in enumerate(((.66,.47,.30),(.70,.62,.48)))];B=Costr("case");vb=mat("tr_fin",(.05,.07,.09),.08);pe=mat("tr_per",(.07,.13,.10),.6)
    for k,(x,w) in enumerate(((-7.5,9),(3.0,9.5))):
        B.box((x,25,3.5),(w,4,16),fc[k])
        for i in range(4):
            for j in range(5): xx=x-w/2+1.2+i*(w-2.2)/3;zz=-2.6+j*3.0;B.box((xx,22.98,zz),(.95,.06,1.6),vb);[B.box((xx+e*.72,22.93,zz),(.46,.05,1.62),pe) for e in(-1,1)]
    B.fine()
    s=Cielo(S,(.86,.92,1.),(.28,.50,.92),1.2);m["cielo"]=s;S.world.cycles_visibility.diffuse=False;S.world.cycles_visibility.glossy=True
    L={};a=lambda n,c,sx,sy,g:L.__setitem__(n,area(n,c,sx,sy,g))
    def area(n,c,sx,sy,g): o=luce(n,"AREA",c,1,(1,1,1),sx,sy,guarda=g);o.visible_camera=False;o.visible_glossy=False;return o
    L["fin"]=area("fin",(-.7,Y1+.02,1.35),2.0,2.5,(-.6,0,1.0));L["fin2"]=area("fin2",(X0-.02,1.75,1.3),1.4,2.4,(1.0,1.75,.9));L["dietro"]=area("dietro",(.2,Y0+.1,2.0),3.6,1.8,(.2,4,1.0));L["sole"]=sole("sole",(.60,-.70,-.52),1,(1,.80,.56),.7);L["esterno"]=sole("esterno",(.3,.8,-.6),1,(1,.95,.85),4);m["L"]=L
    return m
def scatole(m):
    na,na2=nastro_m(),nastro_m("nastro_b",(.60,.58,.54));ink=mat("tr_ink",(.035,.028,.022),.7);c1,c2=cartone_m("tr_c1",sat=.46),cartone_m("tr_c2",(.72,.58,.45),sat=.42);bl=[mat(f"tr_bl{i}",c,.5) for i,c in enumerate(((.05,.30,.42),(.75,.33,.05),(.60,.09,.07)))]
    mis=((.60,.42,.42),(.50,.38,.34),(.62,.46,.52),(.42,.34,.28),(.70,.45,.36),(.46,.40,.46));P=[cartone(f"scat{i}",mis[i],(c1,c2)[i%2],na if i!=4 else na2,i*5+3,ink=ink if i in(0,2,5) else None,bollo=bl[i%3] if i in(1,2,4) else None) for i in range(6)]
    for o in P: o.location=(0,0,-30)
    m.update(na=na,na2=na2,ink=ink,c1=c1);return P,mis
@robusto
def prima(m):
    P,mis=scatole(m);r=random.Random(8);I=lambda k,x,y,z=0,rz=0:inst(P[k],(x,y,z),rz)
    zz=lambda *k:sum(mis[i][2]+.004 for i in k)
    # pila alta a sinistra, davanti alla finestra laterale
    I(2,-2.18,3.95,0,.05);I(0,-2.15,3.97,zz(2),-.06);I(1,-2.2,3.95,zz(2,0),.12);I(3,-2.17,3.98,zz(2,0,1),-.2);I(4,-2.10,3.22,0,-.04);I(5,-2.18,3.20,zz(4),.10);I(3,-2.12,3.24,zz(4,5),.3)
    # gruppo in primo piano
    I(2,-1.62,1.45,0,.22);I(1,-1.60,1.47,zz(2),.05);I(0,-1.02,2.05,0,-.12);I(3,-1.05,2.06,zz(0),.35);I(5,-1.72,2.25,0,.08);I(4,-1.75,2.24,zz(5),-.10)
    I(4,.52,4.55,0,.03);I(2,.55,4.58,zz(4),-.09);I(1,.52,4.56,zz(4,2),.14);I(0,1.20,4.62,0,.06);I(5,1.17,4.65,zz(0),-.2)
    a=cartone_aperto("aperta",(.62,.44,.40),m["c1"],3,(1.95,2.3,2.05,2.5));a.location=(-.30,1.30,0);a.rotation_euler.z=.30;pc=mat("tr_carta",(.72,.70,.66),.85);[carta("palla",(-.30+dx,1.30+dy,z),ra,pc,k) for k,(dx,dy,z,ra) in enumerate(((-.16,.05,.34,.13),(.13,-.06,.33,.14),(.02,.10,.36,.12),(.20,.09,.32,.10)),1)];carta("palla_t",(.30,.30,.055),.085,pc,9);carta("palla_t",(-.98,.92,.05),.07,pc,12)
    # divano fasciato: coperta, pellicola, giri di nastro
    G=vuoto("G_div",(1.92,2.55,0),(0,0,-PI/2));tess=tela("tr_div",(.60,.53,.43),260,.95,.7,.006);nuovi=gruppo(lambda:divano(G,tess,m["nero"]));cop=coperta_m("tr_cop");c=panno("divano",cop,G);bpy.context.view_layer.update();pe=pellicola_m("tr_pel");g=involucro("film_d",[o for o in nuovi if o.type=="MESH"]+[c],pe,ogni=5)
    for y in(1.75,2.5,3.25): fascia("giro",g,(0,y,0),(0,1,.05*(y-2.5)),.05,m["na"],.003)
    fascia("giro",g,(0,0,.30),(.02,.02,1),.05,m["na"],.0035)
    # comò con coperta e cinghie, poltrona di scatole sopra
    N=legno("tr_noce","Wood066",1.1,(.75,.62,.52),r=.36);K=vuoto("G_com",(1.98,4.35,0),(0,0,-PI/2-.02));C=Costr("como");C.box((0,0,.52),(1.10,.46,.78),N);[C.box((x,y,.065),(.05,.05,.13),N) for x in(-.48,.48) for y in(-.17,.17)];[C.box((0,-.236,.26+i*.255),(1.04,.016,.235),N) for i in range(3)];[C.cil((x,-.244,.26+i*.255),(x,-.268,.26+i*.255),.014,m["ott"],14) for x in(-.3,.3) for i in range(3)];o=C.fine();figlio(o,K);cg=panno("como",coperta_m("tr_cop2",(.13,.13,.135),(.42,.40,.36)),K);bpy.context.view_layer.update();h=involucro("nas_c",[o,cg],pe,gonfia=.002,ogni=4);h.hide_render=True;ci=tela("tr_cin",(.55,.20,.03),900,.7,.4);[fascia("cinghia",h,(0,y,0),(0,1,0),.045,ci,.003) for y in(4.02,4.68)]
    # materasso in plastica contro il muro di fondo, tappeto arrotolato, quadri in carta, lampada
    q=sol("mater",1.45,1.95,.20,.09,.05,tela("tr_mat",(.70,.68,.64),160,.9,.8,.01),c=(0,0,0),bs=6);q.location=(X0+.27,.42,.98);q.rotation_euler=(0,-.10,0);involucro("film_m",[q],pellicola_m("tr_pel2",.12,1.3),gonfia=.006,ogni=2)
    ta=mat("tr_tap",(.42,.12,.07),.95);B=Costr("rotolo");sp=[(.030+.0042*a/6.28*2.6,a) for a in np.linspace(0,2*PI*8,220)];vs=[];[vs.extend([(rr*math.cos(a),-1.0,rr*math.sin(a)),(rr*math.cos(a),1.0,rr*math.sin(a))]) for rr,a in sp];B.facce(vs,[(2*i,2*i+2,2*i+3,2*i+1) for i in range(len(sp)-1)],ta,liscio=True);R=B.fine();k=R.modifiers.new("s","SOLIDIFY");k.thickness=.007;R.location=(.44,.84,.125);R.rotation_euler.z=-1.02;[cil("spago",(.44+math.sin(1.02)*d,.84+math.cos(1.02)*d,.125),.1215,.012,m["bianco"],40).__setattr__("rotation_euler",(PI/2,0,-1.02)) for d in(-.6,-.585,.6,.615)]
    # carrello a mano con tre scatole
    ro=laccato_("tr_ros",(.50,.035,.02));Z=vuoto("G_car",(-.28,3.05,0),(0,0,.35));B=Costr("carrello");al=m["nero"]
    for x in(-.17,.17): B.tubo(cur([(x,.02,.06),(x,.06,.6),(x,.10,1.18),(x*.8,.16,1.27)],14),.013,ro,12);B.cil((x*1.45-.03,.10,.12),(x*1.45+.03,.10,.12),.12,al,30);B.cil((x*1.45-.034,.10,.12),(x*1.45+.034,.10,.12),.055,m["bianco"],20)
    B.cil((-.25,.10,.12),(.25,.10,.12),.010,al,10);[B.cil((-.17,.03+z*.055,z),(.17,.03+z*.055,z),.010,ro,10) for z in(.25,.55,.85,1.12)];B.cil((-.136,.16,1.27),(.136,.16,1.27),.015,al,12);B.box((0,-.14,.035),(.42,.30,.008),ro);figlio(B.fine(),Z)
    for k,z,d in((0,.042,.03),(1,.042+zz(0),-.05),(3,.042+zz(0,1),.12)): o=inst(P[k],(0,-.20,z),d);figlio(o,Z)
    # nastratrice e rotoli a terra, lampadina nuda
    rot=lambda x,y,z=0,mt=m["na"]:tornio("rotolo_n",[(.038,0),(.066,0),(.0665,.002),(.0665,.046),(.066,.048),(.038,.048),(.0375,.046),(.0375,.002),(.038,0)],mt,48,(x,y,z));rot(-.72,.86);rot(-.70,.87,.0485,m["na2"]);cil("filo_l",(.1,2.2,H-.35),.004,.7,m["bianco"],8);cil("porta_l",(.1,2.2,H-.73),.022,.07,m["nero"],20);sfera("bulbo",(.1,2.2,H-.81),.045,emis("tr_bulbo",(1,.72,.42),5),24)
    pulviscolo("polvere",((-1.8,1.8),(.2,4.6),(.3,2.5)),260,emis("tr_pol",(1,.9,.75),1.3),(.0008,.002))
def laccato_(n,c): return mat(n,c,.3,0,.5)
@robusto
def dopo(m):
    ott=m["ott"];G=vuoto("G_div2",(1.92,2.55,0),(0,0,-PI/2));tess=tela("tr_div2",(.60,.53,.43),260,.95,.7,.006);divano(G,tess,m["nero"]);pl=panno("plaid",tela("tr_pl",(.52,.20,.085),300,.95,.8,.004),G,.007)
    ru,ve,cr=tela("tr_ru",(.50,.18,.07),500,.9,.3,.01),tela("tr_ve",(.12,.17,.10),500,.9,.3,.01),tela("tr_cr",(.70,.62,.50),240,.95,.9,.008)
    for x,mt,a in((-.78,ve,.25),(-.52,cr,-.12),(.60,ru,.1)): o=figlio(cuscino("cusc",(0,0,0),.46,.46,.16,(0,0,0),mt),G);o.location=(x,.02,.70);o.rotation_euler=(1.22,0,a)
    sol("tappeto",2.5,3.0,.016,.03,.005,tela("tr_tapp",(.62,.55,.45),90,.98,1.),asse="z",c=(.35,2.55,.008));[sol("tap_r",2.5,.03,.003,.005,.001,ru,asse="z",c=(.35,2.55+a,.0165)) for a in(-1.38,-1.30,1.30,1.38)]
    N=legno("tr_noce2","Wood066",1.1,(.80,.64,.52),r=.34);tra=pbr("tr_trav","Concrete036",1.1,(1.0,.88,.74),r=.4,bump=.2,mult=1.2)
    tor("tav",[(0,0),(.30,0),(.31,.01),(.30,.27),(.44,.30),(.46,.31),(.46,.345),(.45,.355),(0,.355)],tra,72,(.35,2.55,.016));tor("tav2",[(0,0),(.19,0),(.20,.008),(.02,.02),(.018,.44),(.24,.45),(.25,.455),(.25,.475),(0,.475)],ott,56,(-.12,3.05,.016))
    sol("lib1",.26,.34,.03,.004,.002,mat("tr_l1",(.55,.48,.38),.5),asse="z",c=(.48,2.42,.387),rz=.3);sol("lib2",.22,.29,.024,.004,.002,mat("tr_l2",(.10,.20,.22),.5),asse="z",c=(.48,2.42,.414),rz=.12);tz=tazzina("tz",mat("tr_cer",(.78,.76,.72),.16,0,.6));tz.location=(.24,2.38,.371);tor("vasT",[(0,0),(.05,0),(.085,.06),(.09,.12),(.06,.19),(.035,.215),(.045,.235),(.038,.232),(.028,.21),(0,.20)],mat("tr_vs",(.13,.20,.16),.25,0,.5),48,(.22,2.74,.371));gambi("ramT",(.22,2.74,.58),.42,(.06,.12,.05),11,3,.05,.6)
    # madia bassa a sinistra della porta finestra? no: a destra, col quadro sopra
    B=Costr("madia");B.box((1.55,Y1-.25,.44),(1.75,.42,.50),N);[B.box((x,Y1-.462,.44),(.418,.012,.45),N) for x in(.90,1.333,1.766,2.2)];[B.cil((x,Y1-a,0),(x,Y1-a,.19),.014,ott,12) for x in(.78,2.32) for a in(.10,.40)];[B.cil((x,Y1-.472,.44),(x,Y1-.49,.44),.011,ott,12) for x in(1.08,1.15,1.95,2.02)];B.fine()
    q=quadro("quadro",(1.50,Y1-.004,1.62),1.0,1.25,(.46,.18,.08),(.13,.22,.20),ott,-PI/2,5);tor("lamp_b",[(0,0),(.075,0),(.095,.08),(.10,.17),(.06,.27),(.018,.31),(.018,.35)],mat("tr_lb",(.62,.52,.40),.5),48,(2.22,Y1-.25,.69));pa=mat("tr_par",(.80,.72,.58),.6,0,0,(1,.62,.30),1.6);tor("lamp_p",[(.17,.34),(.169,.341),(.12,.56),(.118,.56),(.167,.345)],pa,56,(2.22,Y1-.25,.69));o=vuoto("rl",(.80,Y1-.25,.69),(0,0,PI/2));L=libri("libri",0,-.34,0,0,5,.18,(.18,.27),tinte=[(.55,.48,.36),(.62,.60,.55),(.30,.13,.08),(.16,.22,.20),(.42,.26,.12)],verso=-1);L.parent=o
    te=lino_tenda("tr_lino",(.80,.74,.64),.55);tenda("t1",.62,2.86,te,7,.040,(-2.02,Y1-.13,.02),PI/2,1);tenda("t2",.52,2.86,te,6,.040,(.62,Y1-.13,.02),PI/2,5);tubo("bast",[(-2.42,Y1-.13,2.90),(.98,Y1-.13,2.90)],.012,ott);tenda("t3",.42,2.82,te,5,.036,(X0+.13,2.78,.02),0,3);tenda("t4",.42,2.82,te,5,.036,(X0+.13,.72,.02),0,8);tubo("bast",[(X0+.13,.4,2.86),(X0+.13,3.1,2.86)],.012,ott)
    # poltrona verde accanto alla finestra, pianta, lampada a sospensione
    q=vuoto("polt",(-1.45,3.55,0),(0,0,-.55));ver=tela("tr_pol",(.10,.155,.105),420,.9,.6,.006);L=[sol("pl_b",.76,.78,.20,.16,.05,ver,asse="z",c=(0,0,.29),bs=6),sol("pl_s",.20,.84,.60,.10,.07,ver,asse="z",c=(-.36,0,.58),bs=6)]+[sol("pl_br",.64,.16,.34,.08,.06,ver,asse="z",c=(.02,a,.43),bs=6) for a in(-.41,.41)]+[cuscino("pl_c",(.05,0,.43),.66,.64,.20,(0,0,0),ver),cuscino("pl_k",(-.16,.05,.62),.40,.40,.14,(0,1.15,0),cr)]+[cil("pl_p",(a,b,.09),.016,.18,ott,12) for a in(-.3,.3) for b in(-.3,.3)];[figlio(o,q) for o in L]
    _pianta((-2.18,4.62,0),1.75,tra,mat("tr_fg",(.020,.075,.030),.36),random.Random(6),30)
    tor("sosp",[(.03,.20),(.05,.195),(.12,.16),(.24,.06),(.27,0),(.264,0),(.235,.055),(.11,.15),(.03,.18)],mat("tr_sos",(.70,.64,.54),.5),64,(.35,2.55,1.98));cil("filo",(.35,2.55,2.64),.003,.92,m["nero"],8);sfera("bulbo",(.35,2.55,2.05),.055,emis("tr_b2",(1,.70,.42),9),24)
    pulviscolo("polvere",((-1.8,1.6),(.6,4.8),(.3,2.4)),120,emis("tr_pol2",(1,.85,.6),1.6),(.0006,.0014))
def luci(m,stato):
    L=m["L"]
    if stato=="prima":   # mattina velata, stanza spenta
        m["cielo"].metti((.80,.85,.90),(.50,.60,.72),1.5)
        for n,e,c in(("fin",150,(.84,.91,1)),("fin2",95,(.84,.91,1)),("dietro",22,(1,.86,.70)),("sole",1.6,(1,.92,.82)),("esterno",5.5,(.95,.97,1))): L[n].data.energy=e;L[n].data.color=c
    else:
        m["cielo"].metti((1.0,.90,.74),(.42,.62,.95),2.2)
        for n,e,c in(("fin",120,(1,.90,.76)),("fin2",70,(1,.90,.76)),("dietro",26,(1,.84,.66)),("sole",17,(1,.76,.48)),("esterno",11,(1,.88,.70))): L[n].data.energy=e;L[n].data.color=c
@robusto
def furgone_scena(S):
    """cassone del furgone aperto e carico, in strada, luce del mattino"""
    import importlib;OB=importlib.import_module("am_off_base");P,D=OB.auto_m("ducato",(.70,.71,.72),targa="");bpy.context.view_layer.update();ver=D["vernice"]
    D["accendi"](0)
    [o.__setattr__("hide_render",True) for o in bpy.data.objects if o.type=="LIGHT"]
    for q in[o for o in bpy.data.objects if "targa" in o.name.lower()]: [k.__setattr__("hide_render",True) for k in(q,*q.children_recursive)]
    for q in[q for q in D["ob"] if q.name.startswith(("Exterior","Interior")) and q.type=="MESH"]:
        bm=bmesh.new();me=q.data.copy();q.data=me;bm.from_mesh(me);M=q.matrix_world;via=[f for f in bm.faces if (lambda c:(c.x<-2.12 and .66<c.z<2.10 and abs(c.y)<.86) or (q.name.startswith("Interior") and c.x<.55))(M@f.calc_center_median())];bmesh.ops.delete(bm,geom=via,context="FACES");bm.to_mesh(me);bm.free()
    com=legno("compens","Wood066",1.3,(1.0,.80,.58),1.9,r=.5,sat=.7);zi=metallo("zinco_t",(.42,.43,.45),.35,0);ne=mat("gom_t",(.02,.02,.021),.6);bi=mat("bia_t",(.70,.70,.69),.5);C=Costr("vano");x0,x1,w,z0,z1=-2.33,.62,.86,.64,2.07
    C.quad((x0,-w,z0),(x1,-w,z0),(x1,w,z0),(x0,w,z0),com);C.quad((x1,-w,z0),(x1,w,z0),(x1,w,z1),(x1,-w,z1),com);C.quad((x0,-w,z1),(x0,w,z1),(x1,w,z1),(x1,-w,z1),bi)
    for e in(-1,1): C.quad((x0,e*w,z0),(x1,e*w,z0),(x1,e*w,z1),(x0,e*w,z1),com);[C.box((x0+.4+i*.62,e*(w-.012),(z0+z1)/2),(.05,.02,z1-z0),zi) for i in range(5)];C.box((x0-.005,e*(w+.005),(z0+z1)/2),(.05,.03,z1-z0+.04),ne)
    C.box((x0-.005,0,z1+.01),(.05,2*w,.03),ne);C.box((x0-.02,0,z0-.01),(.09,2*w,.03),zi);figlio(C.fine(),P)
    for e in(-1,1):
        H_=vuoto("batt",(x0-.03,e*.87,0));figlio(H_,P);solido("batt_l",.855,1.44,.045,.05,.014,ver,c=(0,-e*.43,(z0+z1)/2),P=H_);solido("batt_i",.74,1.28,.010,.04,.003,bi,c=(.026,-e*.43,(z0+z1)/2),P=H_);H_.rotation_mode="XYZ";H_.rotation_euler.z=-e*math.radians(150)
    m=dict(nero=ne);PP,mis=scatole(m);r=random.Random(3);zf=z0+.002;y=-.84;I=lambda k,x,y,z,rz=0:inst(PP[k],(x,y,z),PI/2+rz)
    I(2,-2.02,-.58,zf,.02);I(0,-2.02,-.60,zf+.525,-.03);I(1,-2.0,-.62,zf+.95,.05);I(5,-2.05,-.13,zf,-.02);I(3,-2.02,-.14,zf+.465,.06);I(4,-1.35,-.58,zf);I(2,-1.35,-.55,zf+.37);I(0,-1.35,-.05,zf);I(1,-1.35,-.05,zf+.43);I(3,-1.4,-.05,zf+.78);I(5,-1.4,-.58,zf+.9)
    # poltrona fasciata a destra del vano
    cop=coperta_m("tr_cop");G=vuoto("G_como",(-1.62,.50,zf),(0,0,PI/2));C=Costr("com");C.box((0,0,.47),(1.10,.46,.92),com);o=figlio(C.fine(),G);c=panno("como",cop,G);bpy.context.view_layer.update();pe=pellicola_m("tr_pel");h=involucro("nas",[o,c],pe,gonfia=.002,ogni=4);ci=tela("tr_cin",(.60,.22,.03),900,.7,.4);[fascia("cinghia",h,(x,0,0),(1,0,0),.045,ci,.004) for x in(-1.95,-1.35)];h.hide_render=True;ta=tela("tr_tapr",(.42,.12,.07),120,.95);o=cil("rot_t",(-1.35,.50,zf+1.12),.12,1.75,ta,40);o.rotation_euler=(0,PI/2,0)
    # rampa? no: scatole a terra e carrello, strada
    I(2,-3.05,-1.02,0,.25);I(1,-3.05,-1.0,.525,.1);I(0,-3.25,.98,0,-.2)
    gr=pbr("lastre","PavingStones109",2.2,(.92,.88,.82),r=.75,bump=.5);mesh("strada",[(-14,-14,0),(16,-14,0),(16,14,0),(-14,14,0)],[(0,1,2,3)],gr);mu=intonaco("facc",(.60,.475,.27),1.2,.9,.25,.14);B=Costr("facciata");B.box((1,5.2,4),(26,.5,8),mu);zo=pbr("zocc","Concrete036",1.3,(.8,.76,.7),r=.8,bump=.3);B.box((1,4.93,.45),(26,.08,.9),zo);pe_=mat("persi",(.05,.11,.085),.5);vb=mat("vf_t",(.04,.05,.06),.06)
    for x in(-6.,-2.6,1.4,5.): B.box((x,4.93,2.55),(1.05,.05,1.7),vb);[B.box((x+e*.80,4.90,2.55),(.52,.05,1.74),pe_) for e in(-1,1)];B.box((x,4.90,1.66),(1.3,.16,.07),zo)
    m2=intonaco("facc2",(.58,.40,.27),1.2,.9,.25,.12);B.box((15.2,-1.5,4.6),(.5,14,9.2),m2);B.box((14.92,-1.5,.45),(.08,14,.9),zo)
    for y_ in(-6.,-3.6,-1.2,1.2,3.4):
        for z_ in(2.55,5.6): B.box((14.93,y_,z_),(.05,1.0,1.7),vb);[B.box((14.90,y_+e*.76,z_),(.05,.50,1.74),pe_) for e in(-1,1)];B.box((14.90,y_,z_-.89),(.16,1.25,.07),zo)
    B.fine();mondo(S,A+"/hdri/park.exr",.55,rz=1.2);t=S.world.node_tree;bg=t.nodes["Background"];h=t.nodes.new("ShaderNodeHueSaturation");h.inputs["Saturation"].default_value=.42;t.links.new(bg.inputs[0].links[0].from_socket,h.inputs["Color"]);t.links.new(h.outputs[0],bg.inputs[0]);S.world.cycles.sampling_method="AUTOMATIC";sole("sole_f",(.62,.42,-.55),5.,(1,.84,.62),1.);l=luce("riemp","AREA",(-4.6,-.6,2.2),40,(1,.93,.84),1.6,1.6,guarda=(-1.6,0,1.1));l.visible_camera=l.visible_glossy=False
    return ((-5.15,-1.55,1.62),(-1.6,.10,1.13),36,5.6,(-2.2,0,1.2),0)
VD=dict(d1=((-1.08,.62,1.44),(-1.50,1.62,.70),38,4.,(-1.5,1.35,.85),0),d2=((.62,.88,1.12),(1.78,2.35,.50),34,4.,(1.45,2.0,.5),0))
def vai(a):
    teli("divano","como","plaid")
    if "d3" in a: S=avvia(12);v=furgone_scena(S);sistema();scatta(S,v,864,1080,OUT+"d3.webp",155,mira_l=.20);a=[x for x in a if x!="d3"]
    for stato,nomi in(("prima",("prima","prima_l","d1","d2")),("dopo",("prof","dopo","dopo_l"))):
        L=[x for x in nomi if x in a]+([stato] if "prova" in a else [])
        if not L: continue
        t0=time.time();S=avvia(12);m=guscio(S);globals()[stato](m);luci(m,stato);sistema();print("SCENA",stato,round(time.time()-t0,1),"s",flush=True);ml=.115 if stato=="prima" else .22
        if "prova" in a:
            S.cycles.samples=10;scatta(S,VISTA,360,540,f"{N3D}/prove/ts_tr_{stato}.jpg",mira_l=ml).save(f"{N3D}/prove/ts_tr_{stato}.jpg");scatta(S,VISTA_L,480,300,"x.jpg",mira_l=ml).save(f"{N3D}/prove/ts_tr_{stato}_l.jpg")
            if stato=="prima": [scatta(S,VD[d],288,360,"x.jpg",mira_l=.15).save(f"{N3D}/prove/ts_tr_{d}.jpg") for d in VD]
            continue
        for x in L:
            if x==stato: scatta(S,VISTA,864,1296,OUT+x+".webp",mira_l=ml)
            elif x==stato+"_l": scatta(S,VISTA_L,1440,900,OUT+x+".webp",mira_l=ml)
            elif x=="prof": profondita(S,VISTA,540,810,OUT+"prof.webp",("polvere",));profondita(S,VISTA_L,960,600,OUT+"prof_l.webp",("polvere",))
            else: scatta(S,VD[x],864,1080,OUT+x+".webp",155,mira_l=.16)
vai(sys.argv[1:])
