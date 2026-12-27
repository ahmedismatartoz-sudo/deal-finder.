"""sgomberi · la stessa cantina a volta: prima stipata di roba vecchia, dopo vuota e pulita con la porta aperta sulla luce.
./blender.sh $PWD/rip/sgomberi.py prova|prima|dopo|prima_l|dopo_l|prof|d1|d2|d3 …   (piu' nomi insieme = una scena sola)"""
import sys;sys.path.insert(0,"/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d/src")
from am_ts_base import *
OUT=N3D+"/web/m/sgomberi/";os.makedirs(OUT,exist_ok=True)
AX,Y0,Y1,ZS,FR=1.95,-2.2,5.6,1.72,1.02;R_=(AX*AX+FR*FR)/(2*FR);arco=lambda x:ZS+math.sqrt(max(0,R_*R_-x*x))-(R_-FR)
PX0,PX1,PZ=.10,1.08,1.96
VISTA=((-.30,-1.55,1.42),(.12,3.4,1.08),29,None,None,0);VISTA_L=((-.22,-1.75,1.40),(.10,3.4,1.12),23,None,None,0)
@robusto
def guscio(S,stato):
    pul=stato=="dopo";m={};inn=pbr("sg_int","PaintedPlaster015",1.9,(1.0,.92,.80),r=.92,bump=.5,macchie=.30 if not pul else .14,mult=.95 if not pul else 1.18,sat=.75);m["int"]=inn
    # umido e salnitro in basso
    t=inn.node_tree;K=K_(t);b=t.nodes["Principled BSDF"];g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];x=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g,x.inputs[0]);f=rumore(t,2.2,3,.65,g).outputs[0];s=b.inputs["Base Color"].links[0].from_socket;t.links.new(_mix(t,"MULTIPLY",rampa(t,K("MULTIPLY_ADD",f,.9,x.outputs[2]),[(.50,.85 if not pul else .35),(.95,0.)]).outputs[0],s,(.42,.36,.28)),b.inputs["Base Color"])
    if pul: s=b.inputs["Base Color"].links[0].from_socket;t.links.new(_mix(t,"MIX",.62,s,(.78,.71,.60)),b.inputs["Base Color"])   # calce fresca
    mt=mattoni_m("sg_mat",(.40,.155,.080),(.27,.105,.060),(.40,.35,.28),.27,.068,.011,1.,.75,.5 if not pul else .3);pav=pbr("sg_pav","Concrete036",2.4,(.78,.72,.64),r=.86,bump=.35,macchie=.5,mult=.62) if not pul else pbr("sg_pav","Concrete032",3.0,(1.0,.93,.82),r=.30,bump=.06,macchie=.10,mult=3.1,sat=.6)
    B=Costr("volta");N=26;xs=[AX*math.sin((i/N-.5)*PI) for i in range(N+1)];P=[(x_,arco(x_)) for x_ in xs];u=[0]
    for a,c in zip(P,P[1:]): u.append(u[-1]+math.hypot(c[0]-a[0],c[1]-a[1]))
    ys=np.linspace(Y0,Y1,12)
    B.facce([(x_,y,z) for x_,z in P for y in ys],[(i*12+j,i*12+j+1,(i+1)*12+j+1,(i+1)*12+j) for i in range(N) for j in range(11)],mt,[[(ys[j],u[i]),(ys[j+1],u[i]),(ys[j+1],u[i+1]),(ys[j],u[i+1])] for i in range(N) for j in range(11)],True)
    for y in(1.0,3.6):   # sottarchi di mattoni
        q=[(x_,arco(x_)-.13) for x_ in xs];q[0]=(-AX,ZS-.05);q[-1]=(AX,ZS-.05);L=.38
        for i in range(N):
            (a,b_),(c,d)=q[i],q[i+1];U=[(0,u[i]),(L,u[i]),(L,u[i+1]),(0,u[i+1])];B.quad((a,y,b_),(a,y+L,b_),(c,y+L,d),(c,y,d),mt,U)
            for yy in(y,y+L): e,h=P[i],P[i+1];B.quad((a,yy,b_),(c,yy,d),(h[0],yy,h[1]+.02),(e[0],yy,e[1]+.02),mt,[(0,u[i]),(0,u[i+1]),(.13,u[i+1]),(.13,u[i])])
        for sx in(-1,1): B.box((sx*(AX-.05),y+L/2,(ZS+.05)/2),(.14,L+.024,ZS+.05),inn)
    B.quad((-AX,Y0,0),(-AX,Y1,0),(-AX,Y1,ZS),(-AX,Y0,ZS),inn);B.quad((AX,Y0,0),(AX,Y1,0),(AX,Y1,ZS),(AX,Y0,ZS),inn);B.quad((-AX,Y0,0),(AX,Y0,0),(AX,Y0,3),(-AX,Y0,3),inn);B.quad((-AX,Y0,0),(AX,Y0,0),(AX,Y1,0),(-AX,Y1,0),pav);B.quad((-.2,Y1+.419,.0),(1.4,Y1+.419,0),(1.4,Y1+.66,0),(-.2,Y1+.66,0),pav)
    B.parete((-AX,Y1,0),(1,0,0),(0,-1,0),2*AX,2.9,[(PX0+AX,PX1+AX,0,PZ),(-1.28+AX,-.52+AX,1.42,1.90)],inn,.42)
    # vano scala verso la luce
    sc=pbr("sg_sc","Concrete036",1.3,(.95,.88,.76),r=.8,bump=.3,macchie=.2)
    for i in range(12): B.box(((PX0+PX1)/2,Y1+.62+i*.27,.095+i*.19-(i*.19+.095)/2),(PX1-PX0+.5,.27,.19+i*.19),sc)
    for x_ in(PX0-.16,PX1+.16): B.quad((x_,Y1+.4,0),(x_,Y1+4.2,0),(x_,Y1+4.2,5),(x_,Y1+.4,5),inn)
    B.box(((PX0+PX1)/2,Y1+.40,2.6),(1.4,.05,1.28),inn);B.fine()
    fe=mat("sg_fe",(.06,.048,.040),.55,.6);le=legno("sg_leg","Wood066",1.0,(.72,.60,.48),1.15,rot=PI/2,r=.62,coat=0,sat=.45,bump=.5);m["fe"]=fe;m["le"]=le
    B=Costr("telaio");[B.box((x_,Y1-.02,PZ/2),(.09,.10,PZ),le) for x_ in(PX0-.03,PX1+.03)];B.box(((PX0+PX1)/2,Y1-.02,PZ+.05),(1.22,.12,.13),le);[B.cil((x_,Y1+.10,1.42),(x_,Y1+.10,1.90),.011,fe,8) for x_ in np.linspace(-1.20,-.60,6)];B.cil((-1.28,Y1+.10,1.66),(-.52,Y1+.10,1.66),.009,fe,8)
    for y in(.55,3.05): B.giro([(0,-.0),(.10,0),(.10,-.03),(0,-.03)],fe,24,(0,y,arco(0)-.0))
    B.cil((.03,Y0,arco(.03)-.018),(.03,Y1,arco(.03)-.018),.010,fe,8);B.fine()
    # porta di tavole, cerniera a destra, si apre verso di noi
    D=vuoto("porta",(PX1-.02,Y1-.06,0));C=Costr("anta");[C.box((-.075-i*.157,0,PZ/2),(.151,.036,PZ-.05),le) for i in range(6)];[C.box((-.47,-.030,z),(.90,.026,.13),le) for z in(.32,1.62)];C.box((-.47,-.030,.97),(1.52,.026,.11),le,ry=.985);[C.box((-.20,-.047,z),(.42,.007,.045),fe) for z in(.32,1.62)];C.cil((-.86,-.02,1.02),(-.86,-.085,1.02),.010,fe,10);C.cil((-.86,-.085,1.02),(-.75,-.085,1.02),.010,fe,10);C.box((-.86,-.024,1.0),(.045,.010,.17),fe);figlio(C.fine(),D);D.rotation_euler.z=math.radians(96 if pul else 40);m["porta"]=D
    m["lamp"]=emis("sg_lamp",(1,.74,.44),0);[cil("tarta",(0,y,arco(0)-.055),.075,.07,m["lamp"],24,r2=.088) for y in(.55,3.05)]
    q=mesh("cielo_p",[(-3,Y1+4.3,-1),(4,Y1+4.3,-1),(4,Y1+4.3,7),(-3,Y1+4.3,7)],[(0,1,2,3)],emis("sg_cielo",(1,.93,.80),9 if pul else 6));buio_(q);q=mesh("cielo_f",[(-1.4,Y1+.5,1.2),(-.4,Y1+.5,1.2),(-.4,Y1+.5,2.1),(-1.4,Y1+.5,2.1)],[(0,1,2,3)],emis("sg_cielo2",(.86,.94,1),7 if pul else 4.5));buio_(q)
    def L(n,tipo,c,e,col,sx,sy=None,g=None,**k): o=luce(n,tipo,c,e,col,sx,sy,guarda=g,**k);o.visible_camera=o.visible_glossy=False;return o
    cx=(PX0+PX1)/2
    L("sole_p","SPOT",(cx+.35,Y1+4.1,4.75),5200 if pul else 4200,(1,.83,.58),.10,g=(cx-.62,3.0,0),spot=34,blend=.3);L("porta_l","AREA",(cx,Y1+.36,1.05),150 if pul else 46,(1,.90,.74),.95,1.85,(cx-.4,2,.8));L("fin_l","AREA",(-.90,Y1-.02,1.66),30 if pul else 16,(.80,.90,1),.72,.46,(-.6,2.6,.2));L("scala_l","AREA",(cx,Y1+3.0,4.6),260,(1,.92,.78),1.,2.,(cx,Y1+1.4,.4))
    L("soglia","POINT",(cx,Y1+.30,1.35),9 if pul else 4,(1,.90,.74),.12)
    if pul: forza(m["lamp"],10);[L("tar_l","POINT",(0,y,arco(0)-.22),44,(1,.78,.50),.08) for y in(.55,3.05)];L("davanti","AREA",(0,Y0+.2,1.7),34,(1,.88,.72),2.6,1.6,(0,3,.9))
    else: forza(m["lamp"],2.2);L("tar_l","POINT",(0,.55,arco(0)-.22),15,(1,.66,.34),.08);L("davanti","AREA",(-.6,Y0+.2,1.9),16,(.72,.82,1),2.4,1.4,(0,3,.5))
    # luce nell'aria
    ra=raggio_m("sg_raggio",(1,.84,.60),.30 if pul else .020)
    for i,dx in enumerate((-.34,-.12,.10,.32) if pul else np.linspace(-.40,.36,11)): velo_l("velo",(cx+dx-.05,Y1-.02,PZ-.05-(.05 if pul else .012)*i),(cx+dx+.05,Y1-.02,.55),(cx+dx-1.05,1.7,-.35),(cx+dx-1.25,1.7,.75),ra)
    r2=raggio_m("sg_raggio2",(.80,.90,1),.10 if pul else .05);[velo_l("velo",(-1.15+i*.22,Y1-.02,1.88),(-1.15+i*.22,Y1-.02,1.45),(-.95+i*.30,2.7,-.2),(-.95+i*.30,2.7,.7),r2) for i in range(3)]
    pulviscolo("polvere",((-1.2,1.1),(.2,5.4),(.2,2.2)) if pul else ((-1.0,1.1),(1.6,5.4),(.3,2.0)),340 if not pul else 150,emis("sg_pol",(1,.88,.68),2.2 if pul else .55),(.0007,.0021));return m
def buio_(o): o.visible_diffuse=False;o.visible_shadow=False;return o
@robusto
def scaffale(m,pieno):
    """scaffale di ferro a destra"""
    zi=laccato2("sg_scaf",(.19,.235,.25) if not pieno else (.17,.19,.19));x0,x1,y0,y1=1.36,1.80,1.52,3.36;B=Costr("scaffale");zs=(.16,.62,1.08,1.54)
    for y in(y0,(y0+y1)/2,y1):
        for x in(x0,x1): B.box((x,y,.83),(.04,.004,1.66),zi);B.box((x+(.018 if x==x0 else -.018),y+.018,.83),(.004,.038,1.66),zi);[B.box((x,y-.0026,z),(.012,.001,.026),m["fe"]) for z in np.arange(.10,1.64,.075)]
    for z in zs: B.box(((x0+x1)/2,(y0+y1)/2,z),(x1-x0-.01,y1-y0,.006),zi);[B.box((x,(y0+y1)/2,z-.018),(.004,y1-y0,.038),zi) for x in(x0+.004,x1-.004)]
    B.fine();return zs
def laccato2(n,c):
    m=intonaco(n,c,3,.40,.03,.07);m.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value=.25;return m
@robusto
def prima(m):
    r=random.Random(21);fe,le=m["fe"],m["le"];ca=cartone_m("sg_ca",(.66,.52,.40),.86,.85,.40);cb=cartone_m("sg_cb",(.58,.47,.37),.80,.7,.36);na=nastro_m("sg_na",(.20,.105,.035));ik=mat("sg_ink",(.05,.035,.025),.7);Lg=[legno(f"sg_l{i}","Wood066",1.0,c,ml,r=.5,coat=0,sat=.48,bump=.35) for i,(c,ml) in enumerate((((.70,.52,.38),.9),((.95,.72,.50),1.3),((.50,.36,.27),.8)))];pt=[mat(f"sg_t{i}",c,.5) for i,c in enumerate(((.32,.05,.035),(.06,.13,.17),(.10,.17,.11),(.52,.44,.30),(.55,.54,.50)))]
    mis=((.60,.42,.40),(.48,.38,.34),(.64,.46,.46),(.42,.34,.28));P=[cartone(f"vec{i}",mis[i],(ca,cb)[i%2],na,i*7+2,cedi=.32+.10*i,pancia=.006,ink=ik if i in(0,2) else None) for i in range(4)];[o.__setattr__("location",(0,0,-30)) for o in P];I=lambda k,x,y,z=0,rz=0,rot=None:inst(P[k],(x,y,z),rz,rot=rot)
    # sinistra, dal fondo: armadio con l'anta storta, materasso, pila di cartoni
    A_=vuoto("arm",(-1.52,4.55,0),(0,0,.05));B=Costr("armadio");L0=Lg[0];B.box((0,0,.06),(.62,1.24,.12),L0);B.box((-.29,0,.92),(.03,1.2,1.62),L0);[B.box((0,y,.92),(.60,.03,1.62),L0) for y in(-.60,.60)];B.box((0,0,1.74),(.68,1.30,.07),L0);B.box((0,.02,1.2),(.56,1.16,.022),L0);B.box((.31,.31,.92),(.026,.56,1.56),Lg[2]);[B.box((.326,.31,z),(.010,.40,.60),L0) for z in(.52,1.28)];figlio(B.fine(),A_);C=Costr("anta2");C.box((0,-.28,.78),(.026,.56,1.54),Lg[2]);[C.box((.016,-.28,z),(.010,.40,.58),L0) for z in(.40,1.14)];q=figlio(C.fine(),A_);q.location=(.32,-.02,.12);q.rotation_euler=(.045,0,.9);I(3,-1.50,4.75,1.78,.4);I(1,-1.55,4.25,1.78,-.2)
    G=vuoto("G_telo",(-1.02,2.55,0),(0,0,.35));te=coperta_m("sg_telo",(.20,.175,.135),(.30,.27,.21),.5);panno("telo",te,G,.004)
    I(2,-1.55,3.55,0,.1);I(0,-1.52,3.52,.44,-.2);I(1,-1.58,3.55,.82,.3)
    # sedie accatastate sul telo e a terra
    c1=in_col("sg_sed",lambda:sedia("sed",Lg[1]));q=copia(c1,"s1",(-1.02,2.35,1.80),2.2);q.rotation_euler=(PI*.93,.16,2.2);q=copia(c1,"s2",(-.38,3.70,0),-1.0);q=copia(c1,"s3",(-.40,3.68,.93),-.4);q.rotation_euler=(PI,0,-.4)
    # primo piano a sinistra: cartoni sfondati, giornali, valigia, sacchi
    I(2,-1.42,1.15,0,-.15);I(0,-1.45,1.18,.43,.22);a=cartone_aperto("aperta",(.52,.40,.34),ca,5,(2.3,1.7,2.5,2.0));a.location=(-1.38,1.12,.82);a.rotation_euler=(.03,.05,-.1);gi=mat("sg_gio",(.36,.31,.235),.9)
    B=Costr("giornali");[B.box((-.66+r.uniform(-.012,.012),1.02+r.uniform(-.012,.012),.006+i*.011),(.29,.39,.0095),gi,rz=.4+r.uniform(-.07,.07)) for i in range(30)];[B.box((-.60+r.uniform(-.012,.012),1.42+r.uniform(-.01,.01),.006+i*.011),(.30,.40,.0095),gi,rz=-.2+r.uniform(-.08,.08)) for i in range(16)];B.box((-.66,1.02,.17),(.294,.010,.345),pt[4],rz=.4);B.fine();[carta("cart",(-1.38+dx,1.12+dy,1.10),.10,gi,k) for k,(dx,dy) in enumerate(((-.1,.05),(.1,-.05),(.02,.1)),2)]
    mv=mat("sg_bot",(.05,.10,.06),.10,0,1);va=tela("sg_val",(.105,.050,.026),400,.55,.3,.004,.05);sol("valigia",.62,.42,.19,.05,.03,va,asse="z",c=(-.60,1.42,.275),rz=-.1);B=Costr("val2");[B.box((-.60+math.cos(-.1)*x-math.sin(-.1)*y,1.42+math.sin(-.1)*x+math.cos(-.1)*y,.275),(.07,.07,.194),Lg[0],rz=-.1) for x in(-.277,.277) for y in(-.177,.177)];[B.box((-.60+x,1.42,.275),(.035,.426,.196),Lg[2],rz=-.1) for x in(-.13,.13)];[B.box((-.60+x,1.21,.275),(.05,.012,.05),fe,rz=-.1) for x in(-.2,.2)];B.tubo(cur([(-.68,1.20,.275),(-.66,1.16,.275),(-.54,1.15,.275),(-.52,1.18,.275)],10),.010,fe);B.fine()
    sn=sacco_m("sg_sac",(.010,.010,.011),.28);sacco("sacco",(-.12,2.55,0),.33,.66,sn,3);sacco("sacco",(.30,3.05,0),.30,.58,sn,9);sacco("sacco",(-1.25,.30,0),.34,.70,sn,14);sacco("sacco",(-.72,.38,0),.27,.52,sn,5)
    # destra: scaffale pieno, bici, gomme, damigiane, tv, tappeti
    zs=scaffale(m,True);vt=mat("sg_vet",(.10,.17,.12),.12,0,.6);v2=mat("sg_ve2",(.32,.24,.13),.15,0,.6);la=mat("sg_lat",(.34,.33,.31),.38,.7)
    for k,z in enumerate(zs):
        y=1.60
        while y<3.24:
            w=r.uniform(.10,.17);x=1.56+r.uniform(-.05,.06);q=r.random()
            if q<.34: h=r.uniform(.14,.24);tor("baratt",[(0,0),(w*.42,0),(w*.44,.01),(w*.44,h*.82),(w*.33,h*.92),(w*.34,h),(0,h)],r.choice((v2,vt)),20,(x,y+w/2,z+.004));cil("tappo",(x,y+w/2,z+h+.006),w*.36,.02,r.choice(pt),18)
            elif q<.62: h=w*r.uniform(.9,1.2);cil("latta",(x,y+w/2,z+.004+h/2),w*.46,h,la,24);cil("latta_e",(x,y+w/2,z+.004+h*.5),w*.465,h*.6,r.choice(pt),24)
            elif q<.80 and k<3: w=.36;inst(P[3],(1.58,y+w/2,z+.004),PI/2+r.uniform(-.1,.1),(.95,.92,1.0))
            else: h=.27;tor("bott",[(0,0),(.036,0),(.038,.01),(.038,.17),(.014,.22),(.014,.27),(0,.27)],vt,18,(x,y+w/2,z+.004))
            y+=w+r.uniform(.005,.05)
    go=mat("sg_gom",(.020,.020,.021),.72);B=Costr("gomma");B.giro([(.19,-.08),(.26,-.095),(.29,-.085),(.302,-.05),(.302,.05),(.29,.085),(.26,.095),(.19,.08),(.18,.05),(.18,-.05),(.19,-.08)],go,40);[B.box((.302*math.cos(i*PI/22+.03*e),.302*math.sin(i*PI/22+.03*e),e*.045),(.010,.026,.052),go,i*PI/22) for i in range(44) for e in(-1,1)];T=B.fine();T.location=(0,0,-30);[inst(T,(1.42+dx,.62+dy,.097+k*.19),k) for k,(dx,dy) in enumerate(((0,0),(.02,.03),(-.03,.01)))];inst(T,(.93,.92,.29),rot=(1.32,0,.5))
    gv=mat("sg_dam",(.055,.13,.075),.07,0,1);pa=tela("sg_pag",(.42,.28,.13),60,.9,1.)
    for x,y,k in((.98,3.95,1.),(1.08,1.52,.86)): o=tor("dami",[(0,0),(.17,0),(.21,.05),(.225,.16),(.20,.30),(.13,.40),(.045,.46),(.038,.54),(.048,.55),(.048,.565),(0,.565)],gv,48,(x,y,0));o.scale=(k,)*3;o=tor("dami_p",[(.175,.0),(.222,.05),(.236,.16),(.228,.24),(.222,.24),(.228,.16)],pa,48,(x,y,0));o.scale=(k,)*3;cil("sughero",(x,y,.58*k),.03,.05,Lg[1],16)
    TV=vuoto("tv",(1.42,.66,.665),(0,0,2.75));o=sol("tv_c",.60,.46,.36,.03,.02,Lg[2],c=(0,0,.23),P=TV);sol("tv_s",.44,.36,.03,.07,.012,mat("sg_crt",(.035,.045,.042),.06,0,1),c=(.18,.06,.24),P=TV);[figlio(cil("tv_m",(.19,-.23,z),.024,.03,la,20),TV).__setattr__("rotation_euler",(0,PI/2,0)) for z in(.36,.28)];I(3,1.50,.62,1.13,.6)
    for i,(x,y,l,c,a) in enumerate(((1.62,3.72,1.75,0,.10),(1.50,3.84,1.60,1,.14),(1.36,3.74,1.45,3,.18))): o=cil("tappeto",(x,y,l/2),.085,l,tela(f"sg_tap{i}",tuple(q*.8 for q in pt[c].node_tree.nodes["Principled BSDF"].inputs[0].default_value[:3]),90,.95),32);o.rotation_euler=(-.08,a*.6,0)
    # bicicletta appoggiata alla catasta
    BI=vuoto("bici",(.62,2.42,.335),(0,.22,1.25));C=Costr("bici");ros=mat("sg_bic",(.10,.19,.24),.4,.2,.4);cr=metallo("sg_cr",(.40,.38,.35),.4,0)
    for x in(-.52,.52):
        for rr,rt,mt in((.330,.016,go),(.308,.009,cr)): pt_=[(x+rr*math.cos(a),0,rr*math.sin(a)) for a in np.linspace(0,2*PI,41)];C.tubo(pt_,rt,mt,8)
        [C.cil((x,.02*(-1)**i,0),(x+.305*math.cos(i*PI/12),0,.305*math.sin(i*PI/12)),.0012,cr,4) for i in range(24)];C.cil((x,-.04,0),(x,.04,0),.018,cr,12)
    S_,H_,M_,F_=(-.16,0,.50),(.36,0,.52),(-.08,0,-.03),(.40,0,.40)
    for a,b,q in((S_,H_,.015),(M_,F_,.017),(M_,(-.19,0,.60),.015),(M_,(-.52,.045,0),.009),(M_,(-.52,-.045,0),.009),(S_,(-.52,.045,0),.008),(S_,(-.52,-.045,0),.008),(F_,(.52,.05,0),.011),(F_,(.52,-.05,0),.011),(F_,(.335,0,.62),.016)): C.cil(a,b,q,ros,10)
    C.tubo(cur([(.40,.27,.60),(.42,.20,.66),(.335,.04,.64),(.335,-.04,.64),(.42,-.20,.66),(.40,-.27,.60)],24),.010,cr,8);C.cil((-.08,-.03,-.03),(-.08,-.045,-.03),.09,cr,28);figlio(C.fine(),BI);o=figlio(sfera("sella",(-.20,0,.63),1,go,24),BI);o.scale=(.13,.065,.035)
    # assi, scala, secchi, detriti
    B=Costr("assi");[B.box((-.30+i*.05+r.uniform(-.03,.03),4.86+i*.06,.95),(.11,.022,1.9+r.uniform(-.3,.2)),Lg[i%3],ry=.10+r.uniform(-.05,.05),rx=-.16) for i in range(5)];B.fine();B=Costr("secchi");[B.giro([(0,.004),(.10,0),(.135,.25),(.142,.255),(.135,.258),(.098,.012),(0,.012)],mt,32,c) for mt,c in((la,(.02,1.42,0)),(pt[1],(-.10,1.78,0)),(pt[3],(.40,.95,0)))];B.fine()
    I(2,.20,4.02,0,.12);I(0,.18,4.05,.44,-.15);I(3,.24,4.0,.82,.4);I(1,-.36,4.30,0,.3);I(2,1.22,4.62,0,-.1);I(1,1.25,4.6,.44,.2);I(2,.62,.86,0,.42);a2=cartone_aperto("aperta2",(.44,.34,.26),cb,8,(2.4,1.8,2.2,2.5));a2.location=(.60,.90,.452);a2.rotation_euler.z=.28;[tor("bott2",[(0,0),(.036,0),(.038,.01),(.038,.19),(.014,.24),(.014,.30),(.017,.302),(.017,.315),(0,.315)],mv,20,(.60+x,.90+y,.46)) for x,y in((-.12,.05),(-.04,-.06),(.06,.07),(.13,-.04))];sacco("sacco",(.62,3.72,0),.27,.52,sn,21);sacco("sacco",(-.30,1.02,0),.22,.42,sn,31)
    de=mat("sg_det",(.13,.105,.08),.95);B=Costr("detriti");[(lambda q:B.box((r.uniform(-.6,.9),r.uniform(.3,4.8),q*.3),(q*r.uniform(.6,2),q,q*.5),r.choice((de,de,de,gi)),rz=r.uniform(0,3)))(r.uniform(.003,.013)) for _ in range(420)];B.fine()
    for q in bpy.data.materials:
        if q.name.startswith("sg_") and q.name.split(".")[0] not in("sg_int","sg_mat","sg_pav","sg_leg","sg_fe","sg_sc","sg_bic","sg_scaf","sg_telo","sg_sac","sg_gom","sg_na","sg_val","sg_ink","sg_bot","sg_cielo","sg_pol") and q.node_tree: polveroso(q,.46)
    for n,k in(("sg_sac",.10),("sg_gom",.32),("sg_bic",.25),("sg_scaf",.34),("sg_telo",.3),("sg_val",.22),("sg_bot",.30),("sg_na",.15)): polveroso(bpy.data.materials[n],k)
@robusto
def dopo(m):
    scaffale(m,False);le2=legno("sg_man","Planks021",.9,(.95,.75,.52),1.1,r=.45);B=Costr("scopa");B.cil((-1.62,3.42,.16),(-1.86,3.47,1.55),.012,le2,12);B.box((-1.612,3.42,.15),(.07,.32,.05),mat("sg_sco",(.45,.05,.035),.4,0,.3),ry=-.17);se=mat("sg_set",(.55,.42,.22),.9);r=random.Random(2);[B.cil((-1.605+r.uniform(-.03,.03),3.42+r.uniform(-.15,.15),.135),(-1.60+r.uniform(-.045,.045),3.42+r.uniform(-.18,.18),.004),.0018,se,4) for _ in range(420)];B.fine()
    tor("secchio",[(0,.004),(.105,0),(.14,.26),(.148,.266),(.140,.27),(.10,.012),(0,.012)],metallo("sg_sec",(.55,.56,.57),.3,0),48,(-1.50,2.98,0));tubo("manico",cur([(-1.50,2.84,.262),(-1.40,2.86,.20),(-1.36,2.98,.17),(-1.40,3.10,.20),(-1.50,3.12,.262)],20),.0035,m["fe"])
VD=dict(d1=((-.08,.25,1.36),(1.36,2.35,.84),30,5.,(1.1,1.7,.9),0),d2=((-.55,2.55,1.02),(.60,Y1,1.06),31,5.6,(.75,5.2,1.0),0),d3=((.42,1.12,1.30),(1.66,2.72,.86),33,3.5,(1.45,2.05,1.1),0))
def vai(a):
    teli("telo")
    for stato,nomi in(("prima",("prima","prima_l","d1")),("dopo",("prof","dopo","dopo_l","d2","d3"))):
        L=[x for x in nomi if x in a]+([stato] if "prova" in a else [])
        if not L: continue
        t0=time.time();S=avvia(13);mondo(S,None,.25,(.55,.68,.9));m=guscio(S,stato);globals()[stato](m);sistema();print("SCENA",stato,round(time.time()-t0,1),"s",flush=True);ml=.082 if stato=="prima" else .25
        if "prova" in a:
            S.cycles.samples=10;scatta(S,VISTA,360,540,"x.jpg",mira_l=ml).save(f"{N3D}/prove/ts_sg_{stato}.jpg");scatta(S,VISTA_L,480,300,"x.jpg",mira_l=ml).save(f"{N3D}/prove/ts_sg_{stato}_l.jpg")
            for d in(("d1",) if stato=="prima" else ("d2","d3")): scatta(S,VD[d],288,360,"x.jpg",mira_l=.11 if d=="d1" else .16).save(f"{N3D}/prove/ts_sg_{d}.jpg")
            continue
        for x in L:
            if x==stato: scatta(S,VISTA,864,1296,OUT+x+".webp",mira_l=ml)
            elif x==stato+"_l": scatta(S,VISTA_L,1440,900,OUT+x+".webp",mira_l=ml)
            elif x=="prof": profondita(S,VISTA,540,810,OUT+"prof.webp",("polvere","velo","cielo"));profondita(S,VISTA_L,960,600,OUT+"prof_l.webp",("polvere","velo","cielo"))
            else: scatta(S,VD[x],864,1080,OUT+x+".webp",155,mira_l=.12 if x=="d1" else .23)
vai(sys.argv[1:])
