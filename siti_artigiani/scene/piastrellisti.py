"""piastrellisti · bagno demolito (prima) e gres + zellige con doccia a filo (dopo), stessa inquadratura + 3 dettagli.
TEMPO=480 ./blender.sh $PWD/rip/piastrellisti.py prima,dopo,prof [scala=1] [campioni=20]"""
import sys
sys.path.insert(0,"/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d/rip")
from pst_comune import *
X0,X1,Y0,Y1,H=0.,4.9,-1.6,1.6,2.7
FI=[(.75,2.05,.85,2.35),(2.55,3.85,.85,2.35)]          # finestre sulla parete destra
BU={"y1":FI};DX,DY=1.05,-.10                              # doccia: x 0..DX, y Y0..DY
NI=(-1.2,-.4,1.1,1.4)                                    # nicchia
PETROLIO=[(.010,.060,.078),(.014,.095,.118),(.022,.130,.155),(.040,.175,.195),(.012,.080,.100)]
CREMA,OCRA=(.66,.60,.50),(.52,.27,.07)
def cam_larga(cam,oriz):
    if oriz: mira(cam,(4.35,.22,1.36),(0,-.05,1.36),25.5);cam.data.shift_y=-.035
    else: mira(cam,(4.62,.16,1.38),(0,-.06,1.38),29.5);cam.data.shift_y=-.075
def cielo(S,basso,alto,forza):
    Cielo(S,basso,alto,forza);S.world.cycles.sampling_method="AUTOMATIC";mc=mat("cort_",(.12,.085,.06),.9)
    for i,(x,y,h_) in enumerate(((-3.5,9,6.5),(1.5,11,7.5),(6.,9.5,6.))):
        a,b=albero(f"alb{i}",h_,mc,foglia_m(f"alb_f{i}",(.045,.085,.020),(.13,.20,.05)),i+2,"tiglio",12000,.17)
        for q in(a,b): link(q);q.location=(x,y,-2.4);q.visible_shadow=False
# ------------------------------------------------------------ PRIMA
def prima(S,cam):
    cielo(S,(.66,.70,.74),(.50,.58,.68),1.);la=laterizio();ma=malta("malta_",(.37,.345,.31));rin=malta("rinzaffo",(.41,.39,.36),22,.9,.30);co=malta("colla_v",(.47,.45,.41),90,.5,.25);mas=malta("massetto",(.42,.405,.375),70,.45,.34)
    stanza("guscio",X0-.055,X1,Y0-.02,Y1+.02,H,BU,rin,muro("soff_v",(.47,.44,.38),1.3,.9,.25),.32)
    lastra("sottof",(-.6,-2.,-.075),(1,0,0),(0,1,0),6,4,ma);lastra("retro",(-.13,-2.,-.2),(0,1,0),(0,0,1),4,3.1,ma);[lastra("lato",(-.4,s_*1.625,-.2),(1,0,0),(0,0,1),.9,3.1,ma) for s_ in(-1,1)]
    r=random.Random(7);W=Y1-Y0;P_=.1525;TZ=14*P_
    tr=[(.62,.70,0,1.12),(2.40,2.52,0,.62),(1.18,1.26,1.05,2.20)]                    # tracce: doccia, lavabo
    mattoni("m0",(X0,Y0,0),(0,1,0),(1,0,0),W,H,tr,la,3)
    f_m=lambda U,V:fbm(U,V,1.15,21,5)
    # guasto: 0 = piastrella sana, 1 = tutto caduto
    N=fbm(np.linspace(0,W,64)[:,None]*np.ones((1,64)),np.ones((64,1))*np.linspace(0,H,64)[None],1.5,33,4)
    def guasto(u,v): return N[min(63,int(u/W*63)),min(63,int(v/H*63))]+.12*math.exp(-((u-1.0)/.55)**2-((v-1.35)/.6)**2)+.10*math.exp(-((u-2.45)/.4)**2-((v-.55)/.4)**2)-.06*(v<.3)
    manto("m0_m",(X0,Y0,0),(0,1,0),(0,0,1),(1,0,0),W,H,.016,lambda U,V:-.0125+.010*(fbm(U,V,9,2)-.45)+.014*ss(fbm(U,V,2.0,11),.44,.58),ma,tr)
    manto("m0_r",(X0,Y0,0),(0,1,0),(0,0,1),(1,0,0),W,H,.012,lambda U,V:-.030+.034*ss(f_m(U,V)-.13*np.exp(-((U-1.0)/.5)**2-((V-1.4)/.55)**2)-.10*np.exp(-((U-2.45)/.35)**2-((V-.5)/.4)**2),.42,.46)+.0016*np.sin((U*.6+V)*2*PI/.011)*ss(V,TZ,TZ-.03)+.003*(fbm(U,V,8,3)-.5),co,[(a-.02,b+.02,c-.02,d+.03) for a,b,c,d in tr])
    # pittura vecchia sopra le piastrelle, a scaglie
    manto("pitt",(X0,Y0,TZ),(0,1,0),(0,0,1),(1,0,0),W,H-TZ,.008,lambda U,V:-.014+.024*ss(fbm(U,V,2.6,45,6)-.10*ss(V,.10,0),.40,.415)+.0012*fbm(U,V,20,8),muro("pitt_v",(.56,.50,.38),1.6,.8,.12))
    m1,t,b=nodi("rosa_v");g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];a_,b_=uvr(t);v=spos(t,g,a_,b_);c=rampa(t,_mat(t,"MULTIPLY_ADD",rumore(t,3,3,.6,v).outputs[0],.5,_mat(t,"MULTIPLY",a_,.5)),[(.25,(.44,.235,.185)),(.75,(.58,.36,.29))]).outputs[0]
    sp=rampa(t,rumore(t,5,5,.7,g).outputs[0],[(.46,1.),(.72,.52)]).outputs[0];c=_mix(t,"MULTIPLY",1.,c,sp);cr=t.nodes.new("ShaderNodeTexVoronoi");cr.feature="DISTANCE_TO_EDGE";cr.inputs["Scale"].default_value=70;t.links.new(v,cr.inputs["Vector"]);c=_mix(t,"MULTIPLY",1.,c,rampa(t,cr.outputs[0],[(.0,.62),(.05,1.)]).outputs[0]);t.links.new(c,b.inputs["Base Color"]);t.links.new(_mat(t,"MULTIPLY_ADD",rumore(t,7,4,.65,g).outputs[0],.55,-.05),b.inputs["Roughness"]);b.inputs["Coat Weight"].default_value=.3
    dec=mat("rosa_d",(.20,.075,.045),.22,0,.4);bis=malta("biscotto",(.50,.28,.19),120,.3,.1);B=Costr("vecchie")
    for i in range(21):
        for j in range(14):
            u,v_=(i+.5)*P_,(j+.5)*P_;q=guasto(u,v_)+r.uniform(-.035,.035)
            if u>W or q>.60 or any(a-.05<u<b+.05 and c<v_<d+.05 for a,b,c,d in tr): continue
            s=P_/2-.0016;P=[(-s,-s),(s,-s),(s,s),(-s,s)]
            if q>.50:
                for _ in range(1 if q<.55 else 2): an=r.uniform(0,6.28);P=taglia(P,(r.uniform(-.035,.035),r.uniform(-.035,.035)),(math.cos(an),math.sin(an)))
                if len(P)>2: P=[(x+r.uniform(-.003,.003),y+r.uniform(-.003,.003)) if abs(x)<s-.001 and abs(y)<s-.001 else (x,y) for x,y in P]
            if len(P)<3: continue
            M=Matrix.Translation((X0+.0045+r.uniform(0,.0012),Y0+u,v_))@Euler((0,r.gauss(0,.010),r.gauss(0,.010))).to_matrix().to_4x4()@Matrix(((0,0,1,0),(1,0,0,0),(0,1,0,0),(0,0,0,1)));prisma(B,P,.0075,dec if j==13 else m1,M,bis,(r.random(),r.random()))
    smussa(B.fine(),.0011)
    # tubi nelle tracce
    blu,ros,gri,ner=[mat(n_,c_,.42) for n_,c_ in(("cb",(.03,.13,.50)),("cr",(.55,.03,.02)),("cg",(.42,.43,.44)),("cn",(.018,.018,.02)))];zin=metallo("zinco",(.50,.51,.52),.42);ott=metallo("ott_v",(.55,.40,.20),.35);pv=mat("pvc",(.50,.17,.045),.35)
    for y,m,z1 in((Y0+.645,ros,1.10),(Y0+.675,blu,1.10)): corrug("cor",[(1.2,y+.3,-.012),(.5,y+.10,.014),(.09,y,.016),(-.018,y,.10),(-.022,y,.5),(-.022,y,z1)],.0125,m)
    for y,m in((Y0+1.205,ros),(Y0+1.235,blu)): tubo("mult",[(-.02,y,1.05),(-.02,y,2.18)],.010,gri);corrug("cor2",[(-.02,y,1.62),(-.02,y,1.9),(-.02,y,2.16)],.0125,m)
    for y in(Y0+.65,Y0+1.22,Y0+2.43,Y0+2.49): z=1.12 if y<Y0+1 else 1.06 if y<Y0+2 else .60;cil("rac",(.010,y,z),.013,.05,ott,20).rotation_euler.y=PI/2;cil("tap",(.040,y,z),.011,.018,ros if y<Y0+2.45 else blu,16).rotation_euler.y=PI/2
    tubo("scar",cur([(-.03,Y0+2.46,0),(-.02,Y0+2.46,.30),(.0,Y0+2.46,.42),(.09,Y0+2.46,.44)],14),.021,pv);tubo("scar2",cur([(.42,-.95,.05),(.45,-.92,-.01),(.8,-.5,-.02),(1.1,.4,-.03)],20),.045,pv);cil("sif",(.40,-.96,.045),.055,.07,mat("sif_",(.55,.55,.53),.4),40)
    # pavimento: massetto, resti di vecchie piastrelle, cocci
    manto("mass",(X0-.05,Y0-.03,0),(1,0,0),(0,1,0),(0,0,1),X1-X0+.05,W+.06,.018,lambda U,V:-.004+.010*(fbm(U,V,4,8)-.5)+.004*(fbm(U,V,22,9)-.5)-.040*ss(.80*fbm(U,V,1.5,71,4)+.25*np.exp(-((U-.45)/.35)**2-((V-.65)/.5)**2),.60,.66),mas)
    pv1=marmo("pav_v",(.40,.30,.22),(.20,.13,.09),14,.35,.6,.6);B=Costr("pav_");s=.10
    for i in range(24):
        for j in range(16):
            x,y=.14+i*.2025,Y1-.10-j*.2025;q=(x-2.2)*.55-(y-.35)*1.25+r.uniform(-.22,.22)+1.1*(N[(i*5)%64,(j*7)%64]-.5)
            if q>-.40 or y<Y0: continue
            P=[(-s,-s),(s,-s),(s,s),(-s,s)]
            if q>-.75:
                for _ in range(2): an=r.uniform(0,6.28);P=taglia(P,(r.uniform(-.05,.05),r.uniform(-.05,.05)),(math.cos(an),math.sin(an)))
            if len(P)>2: prisma(B,P,.010,pv1,Matrix.Translation((x,y,-.003))@Euler((r.gauss(0,.012),r.gauss(0,.012),r.gauss(0,.01))).to_matrix().to_4x4(),bis,(r.random(),r.random()))
    B2=Costr("cocci")
    for i in range(330):
        if i<215: d=abs(r.gauss(0,.33));a=r.uniform(0,6.28);x,y=.42+abs(d*math.cos(a))*.95,-1.02+d*math.sin(a)*1.25;hh=max(0,.17*(1-d/.55))
        else: x,y,hh=r.uniform(.1,3.2),r.uniform(-1.5,1.2),0
        s=r.uniform(.018,.076)*(1 if i<215 else .6);P=[(-s,-s),(s,-s),(s,s),(-s,s)]
        for _ in range(2): an=r.uniform(0,6.28);P=taglia(P,(r.uniform(-.4,.4)*s,r.uniform(-.4,.4)*s),(math.cos(an),math.sin(an)))
        if len(P)<3 or y<Y0+.02: continue
        inc=.75 if hh>.02 else .06;prisma(B2,P,.0075,(m1 if r.random()<.62 else pv1 if r.random()<.5 else co),Matrix.Translation((x,y,.001+hh*r.uniform(.3,1.)))@Euler((r.gauss(0,inc)+PI*(r.random()<.25),r.gauss(0,inc),r.uniform(0,6.28))).to_matrix().to_4x4(),bis,(r.random(),r.random()))
    for k_,q in((.0012,B),(.0010,B2)): smussa(q.fine(),k_)
    mu=manto("mucchio",(.02,-1.58,0),(1,0,0),(0,1,0),(0,0,1),1.1,1.25,.02,lambda U,V:-.02+.15*np.clip(1-np.hypot((U-.30)/.62,(V-.56)/.68),0,1)+.03*(fbm(U,V,7,5)-.5),ma)
    B=Costr("sassi");[B.box((r.uniform(.1,4.2),r.uniform(-1.5,1.5),.004),(s_:=r.uniform(.004,.020),s_*.8,s_*.5),co if r.random()<.6 else bis,r.random()*3,r.random(),r.random()) for _ in range(460)];B.fine()
    # secchio con la colla, cazzuola, mazzetta e scalpello, sacchi, lastre nuove in attesa, livella
    bs=mat("secchio",(.60,.60,.57),.5);nr=mat("mastello",(.022,.022,.024),.6);leg=rov("abete",(.40,.27,.14),(.62,.46,.27),(26,1.3,26),r=.7)
    def sec(x,y,m,liv,k=1.):
        P=vuoto("sec",(x,y,0),(0,0,r.uniform(0,6)),s=k);figlio(tor("secchio_",[(0,.0),(.115,0),(.120,.005),(.150,.29),(.158,.292),(.158,.300),(.145,.300),(.115,.01),(0,.008)],m,56),P);figlio(tubo("manico",cur([(0,-.156,.285),(.10,-.13,.20),(.155,0,.15),(.10,.13,.20),(0,.156,.285)],24),.003,zin),P)
        q=figlio(manto("imp",(-.15,-.15,liv),(1,0,0),(0,1,0),(0,0,1),.30,.30,.008,lambda U,V:.035*fbm(U,V,9,4)+.02*np.sin(np.hypot(U-.1,V-.13)*70)*.25,malta("bagnata",(.36,.35,.33),60,.6)),P);rm=.118+.028*liv/.29
        for v_ in q.data.vertices: d=math.hypot(v_.co.x,v_.co.y);k_=min(1,rm/max(d,1e-6));v_.co.x*=k_;v_.co.y*=k_
        return P
    P=sec(2.30,-.62,bs,.20);fru=Costr("frusta");fru.cil((.02,.03,.20),(.10,.09,.52),.0055,zin,12);q=figlio(fru.fine(),P);sec(1.95,-1.10,nr,.12,1.)
    B=Costr("cazz");B.facce([(0,-.055,0),(0,.055,0),(.20,.012,0),(.20,-.012,0),(0,-.055,.002),(0,.055,.002),(.20,.012,.002),(.20,-.012,.002)],[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],zin);B.tubo([(.0,0,.002),(-.045,0,.012),(-.055,0,.05),(-.085,0,.055)],.005,zin,10);B.cil((-.08,0,.055),(-.20,0,.060),.015,leg,14,.013);q=B.fine();q.location=(2.62,-.18,.012);q.rotation_euler=(.05,.03,2.2)
    B=Costr("mazz");B.box((0,0,.026),(.11,.045,.045),mat("mazza",(.10,.10,.105),.45,.8));B.cil((0,-.02,.026),(0,.26,.018),.014,leg,16,.017);q=smussa(B.fine(),.004);q.location=(2.75,.42,.010);q.rotation_euler.z=.9
    B=Costr("scalp");B.cil((0,0,.012),(.20,0,.012),.010,zin,8);B.box((.225,0,.012),(.055,.032,.008),zin);q=B.fine();q.location=(2.98,.18,.010);q.rotation_euler.z=2.5
    ca=malta("carta_s",(.55,.50,.42),6,.25,.15);[cuscino(f"sacco{i}",(1.22+.02*i,1.26-.02*i,.07+.125*i),.56,.40,.15,(0,0,1.45+.10*(-1)**i),ca) for i in range(3)]
    gn=gres("gres_n",(.40,.355,.30),(.55,.50,.43),(.30,.24,.18));bo=mat("bordo_n",(.42,.38,.32),.7)
    for i in range(5):
        q=sol(f"last{i}",.60,1.20,.010,.002,.001,gn,c=(.085+.0125*i,1.24-.012*i,.604));q.rotation_euler=(0,-.10,0)
    B=Costr("liv");gi=mat("giallo_l",(.70,.42,.02),.4);B.box((0,0,.030),(1.0,.024,.058),gi);B.box((0,0,.030),(.06,.026,.034),mat("fiala",(.30,.62,.08),.1,0,1));q=smussa(B.fine(),.002);q.location=(3.02,-.92,.008);q.rotation_euler.z=1.12
    infi=mat("inf_v",(.56,.52,.43),.55);vt=vetro("vetro_v",(.86,.88,.84),.12);[infisso("inf",(b,Y1,c),(-1,0,0),b-a,d-c,2,infi,vt,(0,-1,0),.06,.06,1,arretra=.15) for a,b,c,d in FI]
    tubo("filo_l",cur([(1.35,.45,H),(1.36,.46,2.45),(1.35,.45,2.18)],10),.004,ner);cil("portal",(1.35,.45,2.155),.018,.06,ner,20);sfera("bulbo_",(1.35,.45,2.10),.032,emis("bulbo_e",(1,.72,.40),24),20);luce("lampadina","POINT",(1.35,.45,2.10),26,(1,.68,.38),.035).visible_camera=False
    sole("sole",(-.42,-1,-.62),2.6,(1,.88,.72),1.5)
    for i,(a,b,c,d) in enumerate(FI): area(f"f{i}",((a+b)/2,Y1-.03,1.6),(26,34)[i],(.82,.90,1),1.25,1.45,((a+b)/2-.5,-1.4,.6))
    area("riemp",(4.75,-.5,2.3),16,(.90,.94,1),1.8,1.2,(0,0,1))
# ------------------------------------------------------------ DOPO
def soffione(ot,sx,sy,sz,dalto=None):
    tor("soff_",[(0,.016),(.018,.016),(.022,.010),(.145,.007),(.150,.004),(.150,-.003),(.146,-.006),(0,-.006)],ot,96,(sx,sy,sz));g_=mat("ugelli",(.05,.05,.05),.5);B=Costr("ug");[B.cil((sx+q*.0125*math.cos(a),sy+q*.0125*math.sin(a),sz-.009),(sx+q*.0125*math.cos(a),sy+q*.0125*math.sin(a),sz-.005),.0020,g_,6) for q in range(1,11) for a in np.linspace(0,2*PI,q*6+1)[:-1]];B.fine()
    if dalto: tubo("braccio",[(sx,sy,sz+.01),(sx,sy,dalto)],.010,ot);cil("ros_b",(sx,sy,dalto-.006),.032,.012,ot,40)
def dopo(S,cam):
    cielo(S,(1.,.92,.80),(.45,.64,.95),1.25);mu=intonaco("parete",(.76,.715,.64),3,.85,.05,.035);so=intonaco("soff",(.82,.80,.76),3,.9,.02,.02);ot=metallo("ottone_",(.76,.54,.27),.20);ne=mat("bronzo",(.045,.036,.028),.38,.4)
    stanza("guscio",X0,X1,Y0,Y1,H,dict(BU,x0=[NI]),mu,so,.32);ze=smalto("zel",PETROLIO);fu=mat("fuga_z",(.30,.36,.36),.85)
    a,b,c,d=NI;zellige("zel_",(X0,Y0,0),(0,1,0),(0,0,1),(1,0,0),Y1-Y0,H,.10,.0022,ze,4,via=[(a-Y0,b-Y0,c,d)])
    # nicchia di marmo col filo di luce
    mar=marmo("mar_n",(.74,.70,.63),(.38,.30,.22),2.6,.16,.6,.9)
    B=Costr("fuga_b");B.parete((X0+.0045,Y0,0),(0,1,0),(-1,0,0),Y1-Y0,H,[(a-Y0,b-Y0,c,d)],fu,.0);x=-.11;[B.quad(*q,mar) for q in(((x,a,c),(x,b,c),(x,b,d),(x,a,d)),((.004,a,c),(.004,b,c),(x,b,c),(x,a,c)),((.004,a,d),(x,a,d),(x,b,d),(.004,b,d)),((.004,a,c),(x,a,c),(x,a,d),(.004,a,d)),((.004,b,c),(.004,b,d),(x,b,d),(x,b,c)))];B.fine()
    [box("cor_n",p_,s_,ot,.001) for p_,s_ in(((.007,(a+b)/2,c),(.014,b-a+.012,.006)),((.007,(a+b)/2,d),(.014,b-a+.012,.006)),((.007,a,(c+d)/2),(.014,.006,d-c)),((.007,b,(c+d)/2),(.014,.006,d-c)))]
    box("led_n",(-.095,(a+b)/2,d-.006),(.010,b-a-.03,.006),emis("led_ne",(1,.74,.44),20));area("led_nl",(-.05,(a+b)/2,d-.012),2.2,(1,.76,.48),.07,b-a-.04,(-.05,(a+b)/2,c))
    te=[mat("fl1",(.62,.57,.48),.4),mat("fl2",(.20,.09,.035),.08,0,1),mat("fl3",(.30,.33,.27),.4)]
    for i,(y,h_,k) in enumerate(((-1.10,.19,1),(-1.01,.14,0),(-.50,.17,2),(-.59,.12,0))): tor("flac",[(0,0),(.030,0),(.033,.004),(.033,h_*.72),(.026,h_*.80),(.012,h_*.83),(.012,h_*.92),(.016,h_*.93),(.016,h_),(0,h_)],te[k],40,(-.052,y,c+.001))
    # pavimento: gres 60x120 e piatto doccia a mosaico, tutto a filo
    gr=gres("gres",(.42,.365,.30),(.58,.52,.44),(.30,.235,.17),1.0,.20,.42,.35);fg=mat("fuga_g",(.34,.30,.25),.9);lastra("fuga_p",(X0,Y0,-.0015),(1,0,0),(0,1,0),X1,Y1-Y0,fg)
    posa("pav1",(DX,Y0,-.010),(1,0,0),(0,1,0),(0,0,1),X1-DX,Y1-Y0,.60,1.20,.0024,gr,x0=0.,y0=.30,seme=3);posa("pav2",(X0,DY,-.010),(1,0,0),(0,1,0),(0,0,1),DX,Y1-DY,.60,1.20,.0024,gr,x0=.45,y0=.0,seme=5)
    me=smalto("mos",[PETROLIO[1],PETROLIO[2],(.17,.27,.27),PETROLIO[0],(.40,.44,.40)],.10,chiazze=.15);esagoni("mosaico",X0+.12,DX-.018,Y0+.012,DY-.016,.030,.0024,me,-.0045,.0045,2,fini=False);[box("filo_o",p_,s_,ot) for p_,s_ in(((DX-.003,(Y0+DY)/2,-.004),(.004,DY-Y0,.010)),((DX/2,DY-.003,-.004),(DX,.004,.010)))]
    box("canale",(X0+.062,(Y0+DY)/2,-.001),(.070,DY-Y0-.06,.004),ot,.001);B=Costr("fess");[B.box((X0+.062,Y0+.06+.05*i,.0012),(.040,.034,.0006),mat("buio",(.01,.01,.01),.9) if i==0 else B.mat[0]) for i in range(28)];B.fine()
    posa("sin",(X0,Y0,0),(1,0,0),(0,0,1),(0,1,0),X1,H,1.20,2.40,.002,gres("gres_s",(.47,.42,.35),(.60,.545,.465),(.34,.27,.20),.8,.26,.35),sp=.008,x0=1.05,y0=0.)
    # cristallo a filo, soffione, comandi
    ve=vetro("crist",(.95,1,.985),.0);q=lastra("crist_",(DX,Y0+.008,.0),(0,1,0),(0,0,1),1.02,2.12,ve);q.visible_shadow=False;vb=mat("bordo_v",(.10,.34,.30),.08,0,1,(.12,.5,.42),.10);box("crist_b",(DX,Y0+1.03,1.06),(.010,.004,2.12),vb);box("crist_t",(DX,Y0+.52,2.121),(.010,1.02,.003),vb);box("prof_g",(DX,Y0+.012,1.06),(.022,.014,2.12),ot,.001);box("prof_b",(DX,Y0+.52,.004),(.022,1.02,.010),ot,.001);tubo("barra",[(.008,Y0+.86,2.10),(DX+.012,Y0+.86,2.10)],.0085,ot)
    soffione(ot,.50,-.82,2.18,H);sol("piastra",.11,.24,.008,.02,.003,ot,c=(.015,-.26,1.20));[cil("mano",(.038,-.26,z),.023,.045,ot,36).__setattr__("rotation_euler",(0,PI/2,0)) for z in(1.14,1.26)];[tubo("lev",[(.055,-.26,z),(.058,-.205,z)],.005,ot) for z in(1.14,1.26)]
    # mobile sospeso di rovere cannettato, piano e bacinella di travertino, specchio tondo
    VY0,VY1=.36,1.46;VC=(VY0+VY1)/2;rv=rov("rovere_v",(.34,.20,.105),(.55,.37,.22),(26,26,1.2));B=Costr("mob");B.box((.245,VC,.64),(.47,VY1-VY0-.03,.35),ne);r=random.Random(2);n=50
    for i in range(n): k=len(B.uv);y=VY0+.02+(i+.5)*(VY1-VY0-.04)/n;B.cil((.482,y,.468),(.482,y,.812),.0108,rv,10,tappi=False);B.uv[k:]=[(r.random()*.6+.2,r.random())]*(len(B.uv)-k)
    [B.box((.245,y,.64),(.48,.018,.35),rv) for y in(VY0+.009,VY1-.009)];B.box((.245,VC,.460),(.49,VY1-VY0,.016),rv);B.fine();tv=gres("trav",(.50,.43,.34),(.68,.61,.50),(.36,.28,.20),5.,.34,.6,.1);sol("piano_l",.52,VY1-VY0+.02,.040,.006,.004,tv,asse="z",c=(.26,VC,.835))
    tor("bacin",[(0,.0),(.13,0),(.165,.012),(.195,.060),(.205,.125),(.205,.135),(.200,.140),(.194,.137),(.183,.075),(.150,.030),(.03,.018),(0,.018)],tv,80,(.27,VC,.855));cil("pil",(.27,VC,.876),.022,.006,ot,30)
    tubo("bocca",cur([(.01,VC,1.13),(.12,VC,1.13),(.20,VC,1.128),(.215,VC,1.112),(.217,VC,1.085)],24),.0115,ot);[cil("ros",(.017,VC+k*.12,1.13),.026,.012,ot,40).__setattr__("rotation_euler",(0,PI/2,0)) for k in(-1,0,1)];[(cil("man",(.045,VC+k*.12,1.13),.015,.055,ot,32).__setattr__("rotation_euler",(0,PI/2,0)),tubo("raz",[(.060,VC+k*.12-.030,1.13),(.060,VC+k*.12+.030,1.13)],.0045,ot)) for k in(-1,1)]
    ZS=1.66;sp=mat("specchio",(.93,.94,.94),.008,1);cil("spec",(.052,VC,ZS),.405,.006,sp,128).rotation_euler.y=PI/2;tor("cor_s",[(.404,-.014),(.413,-.014),(.413,.010),(.404,.010),(.404,-.014)],ot,128,(.050,VC,ZS)).rotation_euler.y=PI/2;cil("spec_r",(.034,VC,ZS),.34,.02,ne,64).rotation_euler.y=PI/2
    L_=luce("alone","AREA",(.046,VC,ZS),16,(1,.80,.56),.84,guarda=(-1,VC,ZS));L_.data.shape="DISK";L_.visible_camera=False;L_.visible_glossy=False
    # oggetti sul lavabo, asciugamani, sgabello, pianta
    tor("disp",[(0,0),(.034,0),(.036,.004),(.036,.105),(.030,.118),(.010,.122),(.010,.140),(0,.140)],te[1],44,(.30,VY0+.12,.855));tubo("disp_p",cur([(.30,VY0+.12,.99),(.30,VY0+.12,1.03),(.325,VY0+.125,1.036),(.345,VY0+.13,1.028)],12),.004,ot);tor("vaso_l",[(0,0),(.030,0),(.052,.035),(.050,.080),(.022,.125),(.020,.150),(.026,.158),(.022,.158),(.016,.14),(0,.10)],mat("cer_l",(.72,.68,.60),.45),50,(.20,VY1-.13,.855));gambi("euca",(.20,VY1-.13,1.0),.34,(.10,.15,.10),7,5,.042,.55)
    asc=tela("asciug",(.72,.66,.55),320,.95,1.2,.004);as2=tela("asciug2",(.055,.16,.17),320,.95,1.2,.004);SG=(1.62,-1.00)
    tor("sgab",[(0,0),(.150,0),(.158,.006),(.152,.03),(.115,.13),(.105,.23),(.118,.34),(.160,.425),(.168,.440),(.165,.452),(0,.452)],tv,72,(*SG,0));telo_piegato("asc_",(SG[0],SG[1],.452),.24,.19,.040,2,asc,.25);telo_piegato("asc2_",(SG[0],SG[1],.530),.22,.18,.036,1,as2,.32);tor("cand",[(0,0),(.030,0),(.031,.003),(.031,.055),(.029,.055),(.028,.045),(0,.044)],te[1],36,(SG[0]+.02,SG[1]+.02,.566))
    tubo("gan",[(.50,.50,.70),(.535,.50,.70),(.535,.72,.70),(.50,.72,.70)],.0055,ot);N_=30;V=[];F=[]
    for s_ in range(2):
        for i in range(N_+1):
            for j in range(13): u=j/12;z=.705-.33*(i/N_) if s_ else .705-.26*(i/N_);V.append((.535+(1 if s_ else -1)*(.009+.0025*math.sin(u*9+s_)+.004*math.sin(u*17)*(i/N_)),.52+.18*u+.002*math.sin(i*.5),z+(.007 if i==0 else 0)))
        for i in range(N_):
            for j in range(12): e=s_*(N_+1)*13+i*13+j;F.append((e,e+1,e+14,e+13))
    for j in range(12): F.append((j,j+1,(N_+1)*13+j+1,(N_+1)*13+j))
    mesh("asc_app",V,F,as2,liscio=True)
    tor("vaso_p",[(0,0),(.15,0),(.165,.012),(.205,.30),(.212,.315),(.212,.335),(.198,.335),(.188,.29),(0,.28)],mat("terra_v",(.55,.49,.40),.7),64,(1.98,1.36,0));pianta("strel",(1.98,1.36,.28),.92,12,4,apre=.44,lam=.46);[infisso("inf",(b,Y1,c),(-1,0,0),b-a,d-c,2,ne,vetro("vetro_i",(.98,1,1),0),(0,-1,0),.045,.06,arretra=.16) for a,b,c,d in FI];[box("dav",((a+b)/2,Y1+.06,c-.012),(b-a+.06,.24,.024),tv,.003) for a,b,c,d in FI]
    box("porta",(X1-.02,-.55,1.05),(.045,.86,2.1),rv,.003);sfera("pom",(X1-.07,-.90,1.02),.024,ot,24);gambi("ramo",(3.2,Y1+.75,.9),1.5,(.05,.10,.03),22,9,.10,.75)
    # luci: gola lungo lo zellige, faretti, sole dalla finestra
    box("gola",(X0+.045,0,H-.004),(.05,Y1-Y0-.02,.010),emis("gola_e",(1,.78,.50),7));area("gola_l",(X0+.075,0,H-.02),24,(1,.80,.54),.035,Y1-Y0-.05,(X0+.045,0,0),True)
    for x,y in((1.6,-.8),(1.6,.8),(3.,-.8),(3.,.8)): cil("far",(x,y,H-.004),.038,.010,ne,36);cil("far_e",(x,y,H-.010),.026,.003,emis("far_em",(1,.85,.65),7),28)
    sole("sole",(-.42,-1,-.66),9.5,(1,.85,.66),.9)
    for i,(a,b,c,d) in enumerate(FI): area(f"f{i}",((a+b)/2,Y1-.03,1.6),(30,42)[i],(.94,.97,1),1.25,1.45,((a+b)/2-.5,-1.4,.5))
    area("riemp",(4.75,-.6,2.35),20,(1,.96,.90),1.8,1.1,(0,0,.9))
# ------------------------------------------------------------ DETTAGLI
def det1(S,cam):
    """fughe: zellige petrolio, stucco crema appena tirato col frattazzo di gomma"""
    mondo(S,A+"/hdri/apartment.exr",.35);ze=smalto("zel",PETROLIO,.055);st=malta("stucco",(.74,.70,.61),260,.22,.12);P_=.10
    zellige("z",(-.8,-.6,0),(1,0,0),(0,1,0),(0,0,1),1.6,1.6,P_,.0036,ze,9,inc=.013,K=(0,.006,.02,.06,.14,.28,.42,.58,.72,.86,.94,.98,.994,1),orlo=.0011)
    q=lambda U,V:(np.minimum(np.minimum(np.mod(U,P_),P_-np.mod(U,P_)),np.minimum(np.mod(V,P_),P_-np.mod(V,P_))))
    a=.62;ca,sa=math.cos(a),math.sin(a)                       # il frattazzo tira lungo (ca,sa)
    def f(U,V):
        x,y=U-.8,V-.6;s_=x*ca+y*sa;l=-x*sa+y*ca;fr=ss(s_,.030,.055)*ss(np.abs(l+.0),.150,.118);bordo=np.exp(-((s_-.062)/.018)**2)*ss(np.abs(l),.155,.10);str_=fbm(l*3.,s_*.25,9,4,4)
        nel=.0066-.0009*ss(q(U,V),.0018,.0)+.0005*(fbm(U,V,40,2)-.5);su=.0040+fr*(.0052+.0040*(fbm(U,V,9,6)-.35)+.010*bordo*(fbm(U,V,14,3)+.3))
        return np.where(q(U,V)<.0030,np.maximum(nel,su),su)
    manto("stucco_",(-.8,-.6,0),(1,0,0),(0,1,0),(0,0,1),1.35,1.35,.0019,f,st)
    P=vuoto("fratt",(.012*ca,.012*sa,.0125),(0,0,a));PP=figlio(vuoto("fr2",(0,0,0),(0,-.30,0)),P);go=mat("gomma",(.055,.15,.145),.62);al=metallo("al_",(.62,.63,.64),.30);le=rov("man_",(.42,.22,.10),(.64,.40,.20),(26,1.2,26),r=.35,coat=.5)
    figlio(sol("gom",.105,.25,.012,.003,.002,go,asse="z",c=(-.050,0,.007)),PP);figlio(sol("pia",.098,.243,.004,.003,.001,al,asse="z",c=(-.050,0,.015)),PP);B=Costr("staf");B.tubo(cur([(-.050,-.060,.018),(-.050,-.068,.038),(-.050,-.050,.056),(-.050,-.03,.060)],12),.0058,al,12);B.tubo(cur([(-.050,.060,.018),(-.050,.068,.038),(-.050,.050,.056),(-.050,.03,.060)],12),.0058,al,12);figlio(B.fine(),PP);q=figlio(tor("man",[(0,-.068),(.012,-.066),(.0165,-.05),(.0178,0),(.0165,.05),(.012,.066),(0,.068)],le,44),PP);q.location=(-.050,0,.060);q.rotation_euler=(PI/2,0,0)
    r=np.random.default_rng(5);N=70;C=np.stack([r.uniform(-.40,.10,N),r.uniform(-.42,-.02,N),np.full(N,.0088)],1);k=(np.abs(np.mod(C[:,0]+.8,P_)-.05)<.040)&(np.abs(np.mod(C[:,1]+.6,P_)-.05)<.040);gocce("goc",C[k],.0012+.0040*r.random(k.sum())**2.5,mat("acqua",(1,1,1),0,0,0,None,0,1,1.33),.5)
    mira(cam,(-.30,-.40,.36),(.012,.005,.012),50,4.5,(-.03,-.04,.01),-7);area("fin",(.70,.75,.55),10,(1,.90,.76),.45,.7,(0,0,0),True);area("fin2",(-.9,.7,.8),5.,(.80,.90,1),.5,1.1,(0,0,0),True);area("fr",(-.5,-1.2,1.1),2.2,(1,.95,.9),1.,1.,(0,0,0));luce("rad","SPOT",(1.0,.15,.42),16,(1,.84,.62),.03,guarda=(-.1,-.08,0),spot=50).visible_camera=False
def cementina(n):
    m,t,b=nodi(n);tc=t.nodes.new("ShaderNodeTexCoord");x=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(tc.outputs["UV"],x.inputs[0]);g=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];K=lambda op,*a,c=False:_mat(t,op,*a,cl_=c)
    w=K("MULTIPLY",K("SUBTRACT",rumore(t,60,3,.6,g).outputs[0],.5),.012);u=K("ABSOLUTE",K("SUBTRACT",K("ADD",x.outputs[0],w),.5));v=K("ABSOLUTE",K("SUBTRACT",K("SUBTRACT",x.outputs[1],w),.5));du,dv=K("SUBTRACT",.5,u),K("SUBTRACT",.5,v);dc=K("SQRT",K("ADD",K("MULTIPLY",du,du),K("MULTIPLY",dv,dv)));s_=K("ADD",u,v);mx=K("MAXIMUM",u,v);mn=K("MINIMUM",u,v)
    fa=lambda d,a,b_:K("MULTIPLY",K("GREATER_THAN",d,a),K("LESS_THAN",d,b_));pet,cr,oc,te=(.022,.105,.125),(.60,.55,.46),(.50,.27,.075),(.36,.13,.065)
    c=_mix(t,"MIX",fa(dc,.335,.455),cr,pet);c=_mix(t,"MIX",K("LESS_THAN",dc,.255),c,oc);c=_mix(t,"MIX",K("LESS_THAN",dc,.155),c,pet);c=_mix(t,"MIX",K("LESS_THAN",dc,.075),c,cr);st=K("MINIMUM",s_,K("MULTIPLY",mx,1.414));c=_mix(t,"MIX",K("LESS_THAN",st,.150),c,te);c=_mix(t,"MIX",K("LESS_THAN",st,.080),c,cr);c=_mix(t,"MIX",fa(K("ADD",mx,K("MULTIPLY",mn,1.6)),.47,.60),c,c)
    c=_mix(t,"MULTIPLY",1.,c,rampa(t,rumore(t,22,5,.7,g).outputs[0],[(.30,.78),(.66,1.08)]).outputs[0]);t.links.new(c,b.inputs["Base Color"]);t.links.new(K("MULTIPLY_ADD",rumore(t,30,4,.6,g).outputs[0],.35,.22),b.inputs["Roughness"]);bump(t,b,rumore(t,240,3,.6,g).outputs[0],.18,.0005);return m
def det2(S,cam):
    """posa: colla pettinata, cementine a disegno, distanziatori, spatola dentata, martello di gomma"""
    mondo(S,A+"/hdri/apartment.exr",.42);co=malta("colla",(.56,.545,.51),120,.30,.10);ce=cementina("cem");bo=malta("bordo",(.50,.47,.42),160,.3,.1);gi=mat("croce",(.78,.40,.02),.30,0,.3);ac=metallo("acc",(.62,.63,.64),.20);le=rov("manico",(.40,.21,.09),(.62,.38,.18),(26,1.2,26),r=.35,coat=.5)
    def f(U,V):
        x,y=U-.95,V-.75;ph=2*PI*np.hypot(x-1.5,y+2.3)/.0125;o=.0046*np.clip(.5+.80*np.sin(ph),0,1);return .002+o*(.75+.5*fbm(U,V,14,2))+.0012*(fbm(U,V,60,3)-.5)
    manto("colla_",(-.95,-.75,0),(1,0,0),(0,1,0),(0,0,1),1.75,1.75,.0021,f,co);box("massetto",(0,0,-.03),(6,6,.05),malta("mass_",(.40,.385,.36),70,.4));a,g=.20,.003;r=random.Random(2);uvf=lambda V:np.column_stack([V[:,0]/a+.5,V[:,1]/a+.5])
    def pezzo(c,rot=(0,0,0)):
        P=vuoto("pz",c,rot);figlio(solido("p_",a,a,.0045,.0012,.0010,ce,asse="z",c=(0,0,.0068),uvf=uvf),P);figlio(box("b_",(0,0,0),(a-.0008,a-.0008,.0095),bo),P);return P
    presa=lambda i,j: j>=1 or (j==0 and i<=-1) or (j<0 and i<=-2)
    for i in range(-6,4):
        for j in range(-3,7):
            if not presa(i,j): continue
            pezzo(((i+.5)*(a+g),(j+.5)*(a+g)-.10,.0112+r.uniform(-.0003,.0003)),(r.gauss(0,.0015),r.gauss(0,.0015),r.gauss(0,.0018)))
    pezzo((.110,.012,.0235),(.150,0,.03))                                       # l'ultima, appena appoggiata sul bordo
    B=Costr("croci")
    for i in range(-5,4):
        for j in range(-2,6):
            if not any(presa(i-p_,j-q_) for p_ in(0,1) for q_ in(0,1)): continue
            x=i*(a+g);y=j*(a+g)-.10;B.box((x,y,.0190),(.0028,.030,.011),gi);B.box((x,y,.0190),(.030,.0028,.011),gi)
    smussa(B.fine(),.0006)
    P=vuoto("spat",(.235,-.24,.0118),(.05,.02,.72));B=Costr("lama");B.box((0,0,0),(.122,.28,.0014),ac);[B.box((.0655,-.135+.0125*i,0),(.009,.0062,.0014),ac) for i in range(23)];B.box((-.01,0,.006),(.030,.17,.010),ac);B.tubo(cur([(-.01,-.06,.008),(-.01,-.070,.034),(-.01,-.048,.054),(-.01,-.03,.056)],12),.006,ac,12);B.tubo(cur([(-.01,.06,.008),(-.01,.070,.034),(-.01,.048,.054),(-.01,.03,.056)],12),.006,ac,12);figlio(B.fine(),P);q=figlio(tor("man_s",[(0,-.068),(.012,-.066),(.0165,-.05),(.0175,0),(.0165,.05),(.012,.066),(0,.068)],le,44),P);q.location=(-.01,0,.056);q.rotation_euler=(PI/2,0,0)
    q=manto("sporco",(-.055,-.13,0),(1,0,0),(0,1,0),(0,0,1),.09,.26,.004,lambda U,V:-.002+.016*np.clip(fbm(U,V,18,5)*1.5*np.sin(U/.09*PI)*np.sin(V/.26*PI)-.25,0,1),co);figlio(q,P);q.location.x+=.045
    P=vuoto("mart",(-.30,.055,.0205),(0,0,.95));go=mat("gomma",(.018,.018,.019),.55);q=figlio(tor("testa",[(0,-.052),(.028,-.052),(.032,-.048),(.033,-.03),(.030,0),(.033,.03),(.032,.048),(.028,.052),(0,.052)],go,56),P);q.location=(0,0,.033);q.rotation_euler=(PI/2,0,0);B=Costr("m_man");B.cil((.02,0,.033),(.34,0,.016),.0125,le,24,.0155);figlio(B.fine(),P)
    B=Costr("bric_");[B.box((r.uniform(-.8,.2),r.uniform(-.3,.9),.0212),(s_:=r.uniform(.0008,.0035),s_*.8,s_*.5),co,r.random()*3) for _ in range(90)];B.fine()
    mira(cam,(.40,-.76,.60),(-.035,-.010,.0),44,6.3,(.0,-.06,.02),-3);area("fin",(-1.7,.9,1.05),44,(1,.87,.70),.8,.9,(0,0,0),True);area("cielo",(.9,1.3,1.5),9,(.75,.86,1),1.4,1.4,(0,0,0),True);area("fr",(1.0,-1.4,1.3),5,(1,.95,.9),1.,1.,(0,0,0))
def det3(S,cam):
    """mosaico esagonale sotto un velo d'acqua, gocce che cadono, scarico d'ottone"""
    mondo(S,A+"/hdri/apartment.exr",.30);me=smalto("mos",[PETROLIO[0],PETROLIO[1],PETROLIO[2],(.10,.24,.25),PETROLIO[1],(.52,.50,.43),PETROLIO[3]],.05,chiazze=.06);fu=malta("fuga",(.50,.48,.43),300,.25,.15);ot=metallo("ott",(.78,.55,.27),.16);ac=mat("acqua",(1,1,1),0,0,0,None,0,1,1.333);L=.026;DR=(.075,.085)
    tor("fu",[(.0603,.0030),(.3,.0030),(2.6,.0030)],fu,96,(*DR,0));esagoni("mos_",-.62,.75,-.42,1.15,L,.0022,me,0,.0045,6,.010,salta=lambda x,y:math.hypot(x-DR[0],y-DR[1])<.066)
    tor("scar",[(.030,-.012),(.0545,-.012),(.0555,.0046),(.0575,.0052),(.0600,.0046),(.0605,-.004)],ot,96,(*DR,0));tor("fondo",[(0,-.018),(.056,-.018)],mat("buio",(.006,.006,.006),.7),48,(*DR,0));B=Costr("griglia")
    for k in range(-4,5):
        y=k*.0118;l=math.sqrt(max(0,.0535**2-y*y));B.box((DR[0],DR[1]+y,.0020),(2*l,.0056,.0044),ot)
    B.box((DR[0],DR[1],.0008),(.006,.106,.003),ot);smussa(B.fine(),.0009)
    C=[(-.085,-.085,1.),(-.02,.235,.7),(.21,-.045,.6)]
    def f(U,V):
        x,y=U-.45,V-.40;m=fbm(U,V,3.1,12,3)+.16*np.exp(-((x+.08)**2+(y+.07)**2)/.018)+.10*np.exp(-((x+.02)**2+(y-.23)**2)/.010)+.08*np.exp(-((x-.2)**2+(y+.05)**2)/.008);d=np.hypot(x-DR[0],y-DR[1]);m=m-.35*ss(d,.075,.058);h=.0026+.0036*ss(m,.50,.60)
        for a,b,k in C: q=np.hypot(x-a,y-b);h=h+k*.00085*np.sin(q*2*PI/.0125)*np.exp(-q/.030)*ss(q,.0,.006)*ss(m,.52,.58)
        return h+.00012*np.sin(x*90+y*60)
    q=manto("velo",(-.45,-.40,0),(1,0,0),(0,1,0),(0,0,1),1.1,1.35,.0016,f,ac);q.visible_shadow=False
    # corona e gocce in aria
    r=np.random.default_rng(8);cx,cy,_=C[0];B=Costr("corona");k=90;an=np.arange(k)*2*PI/k;alt=.0085+.0050*np.clip(np.sin(an*9+.8*np.sin(an*2)),-.2,1)+.0012*np.sin(an*3);V=[];F=[]
    for rr,z,q in((.0125,.0060,0),(.0145,.0085,0),(.0162,1.,.75),(.0180,1.,1.),(.0174,1.,.99),(.0152,1.,.72),(.0125,.0085,0),(.0105,.0060,0)): V+=[(cx+rr*math.cos(a),cy+rr*math.sin(a),(z if q==0 else .006+alt[i]*q)) for i,a in enumerate(an)]
    
    for x,y,z,s_ in[(cx,cy,.050,.0036),(-.02,.235,.085,.0034),(.21,-.045,.060,.0030),(.14,.16,.13,.0032)]: o=sfera("gc",(x,y,z),s_,ac,20);o.scale.z=1.12;o.visible_shadow=False
    N=1500;P=np.stack([r.uniform(-.42,.60,N),r.uniform(-.36,.85,N),np.full(N,.00445)],1);X_,Y_=P[:,0]+.45,P[:,1]+.40;h=f(X_,Y_);tieni=(h<.0036)&(np.hypot(P[:,0]-DR[0],P[:,1]-DR[1])>.068);P=P[tieni];gocce("goc",P,.0008+.0040*r.random(len(P))**3.2,ac,.52)
    mira(cam,(-.19,-.355,.235),(.012,.022,.004),52,5.0,(-.045,-.045,.006),4);area("fin",(.42,1.0,.62),6.5,(1,.92,.80),.20,.55,(0,0,0),True);area("fin2",(-.75,.75,.55),2.2,(.70,.86,1),.10,.7,(0,0,0),True);area("dif",(.3,.5,1.2),12,(1,.95,.88),.8,.8,(0,0,0));area("fr",(-.4,-1.0,1.1),2.5,(1,.93,.85),1.,.8,(0,0,0));luce("rad","SPOT",(.75,.35,.42),14,(1,.82,.58),.02,guarda=(0,0,0),spot=55).visible_camera=False
SV=dict(prima=(.105,dict(bloom=.11,sat=1.04,contr=1.17,vign=.34)),dopo=(.25,dict(bloom=.11,sat=1.13,contr=1.15,vign=.18)),d1=(.17,dict(bloom=.08,sat=1.12,contr=1.15)),d2=(.24,dict(bloom=.07,sat=1.12,contr=1.15)),d3=(.12,dict(bloom=.12,sat=1.14,contr=1.15)))
if __name__=="__main__": lancia("piastrellisti","pst",dict(prima=prima,dopo=dopo,d1=det1,d2=det2,d3=det3),cam_larga,SV)
