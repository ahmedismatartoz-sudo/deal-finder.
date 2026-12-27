"""parrucchieri · salone: sala spenta e consumata -> archi verdi cannettati, specchi tondi retroilluminati, poltrone di cuoio, graniglia, piante.
TEMPO=480 ./blender.sh $PWD/rip/parrucchieri.py prova | prima dopo prof | d1 d2 d3 | prima_l dopo_l prof_l"""
import sys;sys.path.insert(0,"/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d/rip")
from pt_base import *
X0,X1,Y0,H=-3.5,2.9,-5.2,2.90;PX=(.75,-.85,-2.45);ZS=1.60;FIN=(-3.55,-.80,.06,2.52)
def guscio(n,m,P,a=.300,b=.285,z0=.40,za=.655,zs=.965,sp=.058,apre=116,canne=17,gonfio=.012):
    """schienale avvolgente con braccioli, a canne cucite; sezione arrotondata tirata attorno alla seduta"""
    Q,Nn=SC._rr(1,1,.499,9);N=canne*11+1;th=np.radians(np.linspace(-apre,apre,N));n_=len(Q);V=[]
    for i,q in enumerate(th):
        u=abs(q)/math.radians(apre);k=(.5+.5*math.cos(PI*min(1,u*1.12)))**1.15;zt=za+(zs-za)*k;e=math.sqrt(max(.03,1-max(0,(u-.90)/.10)**2));h=(zt-z0)*(.80+.20*e);t_=sp*(.45+.55*e);f=PI+q;c,s_=math.cos(f),math.sin(f);w=(i/(N-1)*canne)%1*2-1;g=gonfio*math.sqrt(max(0,1-w*w))
        S,Nk=SC._rr(t_,h,t_*.49,9);pw=.80;ex=b*math.copysign(abs(c)**pw,c);ey=a*math.copysign(abs(s_)**pw,s_);nv=Vector((c/b,s_/a)).normalized()
        for (r_,z_),(nr,nz) in zip(S,Nk):
            z=z0+(zt-z0)/2+z_;rr=r_+g*nr*(1 if nr<0 else .5);zz=z+g*.6*max(0,nz);le=.115*max(0,-c)**1.5*max(0,zz-z0)/.55*(1+.35*max(0,zz-.75));V.append((ex+nv.x*rr-le,ey+nv.y*rr,zz))
    i,j=np.meshgrid(np.arange(N-1),np.arange(n_),indexing="ij");i,j=i.ravel(),j.ravel();k=(j+1)%n_;F=[tuple(x) for x in np.stack([i*n_+j,i*n_+k,(i+1)*n_+k,(i+1)*n_+j],1)]+[tuple(range(n_))[::-1],tuple(range((N-1)*n_,N*n_))];return figlio(mesh(n,V,F,m,liscio=True),P)
def poltrona_s(loc,rz,pe,me,ne,z=0):
    P=vuoto("poltrona_s",loc,(0,0,rz));A=lambda o:figlio(o,P)
    A(tor("ba",[(0,.024),(.06,.024),(.10,.021),(.24,.016),(.285,.011),(.292,.005),(.290,0),(0,0)],me,96));A(tor("co",[(.058,.02),(.055,.03),(.040,.036),(.040,.20),(.034,.205),(.034,.36),(0,.36)],me,48));A(tubo("leva",cur([(.03,.03,.225),(.05,.12,.225),(.055,.20,.215),(.055,.255,.200)],16),.007,me));A(sol("lev_p",.030,.075,.012,.012,.004,ne,asse="z",c=(.055,.275,.196)))
    A(sol("sotto",.40,.42,.045,.08,.012,ne,asse="z",c=(.01,0,.372)));A(sol("sed",.55,.50,.135,.13,.050,pe,asse="z",c=(.045,0,.462),seg=14,bs=8));A(tubo("bordino",[tuple(q)+(.462,) for q in SC._rr(.553,.503,.13,14)[0]+np.array([.045,0])],.0045,pe,chiuso=True));guscio("tub",pe,P,z0=.395)
    for s_ in(-1,1): A(tubo("pog",cur([(.10,s_*.11,.36),(.27,s_*.115,.33),(.36,s_*.12,.22),(.40,s_*.12,.15)],20),.010,me))
    A(tubo("pog_t",[(.40,-.16,.15),(.40,.16,.15)],.012,me));A(sol("pog_p",.115,.34,.014,.02,.005,me,asse="z",c=(.405,0,.158)));return P
def phon(n,loc,rot,m,ne,ot,P=None):
    """asciugacapelli: bocchetta verso -Z locale, manico verso +X"""
    q=vuoto(n,loc,rot);figlio(tor("ph_c",[(0,.100),(.020,.100),(.030,.094),(.038,.080),(.043,.050),(.044,.015),(.041,-.030),(.034,-.060),(.031,-.075),(.0285,-.075),(.0285,-.04),(0,-.04)],m,56),q);figlio(tor("ph_b",[(.0275,-.070),(.0285,-.085),(.0275,-.118),(.0255,-.120),(.0250,-.118),(.0255,-.07)],ne,48),q);figlio(tor("ph_a",[(.0432,.040),(.0448,.042),(.0448,.050),(.0430,.052)],ot,56),q)
    figlio(tubo("ph_m",cur([(.030,0,.030),(.075,0,.022),(.125,0,.006),(.158,0,-.012)],20),.0165,m),q);figlio(sfera("ph_t",(.158,0,-.012),.0165,ne,24),q);figlio(sol("ph_k",.012,.034,.006,.005,.002,ne,c=(.085,0,.036)),q).rotation_euler=(0,-PI/2+.12,0)
    figlio(tubo("ph_f",cur([(.165,0,-.016),(.21,0,-.06),(.20,.03,-.20),(.10,.05,-.36),(-.02,.06,-.38),(-.08,.06,-.20)],40),.0038,ne),q)
    if P: figlio(q,P)
    return q
def forbici(loc,rot,ac,ac2,apre=.15,s=1.,anello=None):
    """forbici da taglio vere: due lame piatte, vite, anelli e poggiadito"""
    P=vuoto("forbici",loc,rot,s=s)
    for k in(0,1):
        sg=1 if not k else -1;R=vuoto("lama",(0,0,.0022+.0030*k),(0,0,-sg*apre));figlio(R,P)
        O=[(.0004,.0900),(-.0010,.060),(-.0022,.030),(-.0030,.004),(-.0040,-.008),(-.0085,-.026),(-.0135,-.042),(-.0180,-.0530),(-.0110,-.0560),(-.0065,-.046),(-.0010,-.030),(.0050,-.014),(.0082,.000),(.0084,.012),(.0076,.034),(.0052,.062),(.0022,.084)];O=smussa(O,.004,4);c=bpy.data.curves.new("la","CURVE");c.dimensions="2D";c.fill_mode="BOTH";c.extrude=.0008;c.bevel_depth=.00055;c.bevel_resolution=3;q=c.splines.new("POLY");q.points.add(len(O)-1);q.use_cyclic_u=True
        for a,b in zip(q.points,O): a.co=(sg*b[0],b[1],0,1)
        c.materials.append(ac);figlio(link(bpy.data.objects.new("la",c)),R)
        # filo affilato (faccetta lucida) lungo la lama
        figlio(mesh("filo",[(sg*-.0010,.060,.00142),(sg*.0012,.060,.00146),(sg*.0009,.0885,.00140),(sg*.0004,.0895,.00138),(sg*-.0030,.006,.00142),(sg*.0002,.006,.00146)],[(4,5,1,0),(0,1,2,3)],ac2),R)
        cx,cy=-.0215,-.0655;an=[(sg*(cx+.0118*math.cos(a)+.0012*math.sin(2*a)),cy+.0148*math.sin(a),0) for a in np.linspace(0,2*PI,60)[:-1]];figlio(tubo("anello",an,.0026,ac,chiuso=True),R)
        if anello: figlio(tubo("gomma",[(sg*(cx+.0100*math.cos(a)),cy+.0130*math.sin(a),0) for a in np.linspace(0,2*PI,60)[:-1]],.0019,anello,chiuso=True),R)
        if k: figlio(tubo("dito",cur([(sg*(cx-.002),cy-.0148,0),(sg*(cx-.005),cy-.022,0),(sg*(cx-.013),cy-.0285,.001),(sg*(cx-.021),cy-.029,.002)],18),.0021,ac),R);figlio(sfera("dito_p",(sg*(cx-.021),cy-.029,.002),.0028,ac,20),R)
    figlio(tor("vite",[(0,.0088),(.0010,.0088),(.0030,.0086),(.0040,.0078),(.0042,.0064),(.0042,.0040),(0,.0040)],ac2,40),P);t=figlio(box("taglio_v",(0,0,.0089),(.0062,.0008,.0006),bpy.data.materials.get("nero_t") or mat("nero_t",(.01,.01,.01),.6)),P);t.rotation_euler.z=.6;return P
def pettine(loc,rot,m,s=1.,L=.18):
    P=vuoto("pettine",loc,rot,s=s);figlio(sol("dorso",L,.0095,.0042,.0040,.0016,m,asse="z",c=(0,.0165,.0024)),P);B=Costr("denti");x=-L/2+.0055
    B.box((-L/2+.0022,.002,.0024),(.0036,.030,.0034),m);B.box((L/2-.0022,.002,.0024),(.0036,.030,.0034),m)
    while x<L/2-.005:
        f=x<0;w=.00105 if f else .0019
        B.facce([(x-w/2,.013,.0008),(x+w/2,.013,.0008),(x+w/2,.013,.0040),(x-w/2,.013,.0040),(x-w*.30,-.0125,.0016),(x+w*.30,-.0125,.0016),(x+w*.30,-.0125,.0032),(x-w*.30,-.0125,.0032)],[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],m);x+=.00185 if f else .0034
    q=B.fine();k=q.modifiers.new("b","BEVEL");k.width=.00025;k.segments=2;figlio(q,P);return P
def globo(x,y,z,e,ot,em):
    sfera("globo",(x,y,z),.105,em,40);tor("coppa",[(0,.128),(.030,.126),(.046,.112),(.050,.092),(.046,.090),(0,.098)],ot,48,(x,y,z));tubo("asta",[(x,y,z+.12),(x,y,H)],.005,ot);tor("rosone",[(0,0),(.055,0),(.058,.004),(.058,.018),(0,.018)],ot,48,(x,y,H-.018));o=luce("globo_l","POINT",(x,y,z),e,(1,.78,.52),.10);o.visible_camera=False;o.visible_glossy=False
class Par(Base):
    ACCESI=("alone","filo_led");svil=dict(bloom=.10,sat=1.08,contr=1.20,vign=.18,grana=.004)
    def costruisci(s):
        if s.det=="d1": return s.macro_forbici()
        if s.det=="d3": return s.macro_flaconi()
        S,m,d=s.S,s.m,s.dopo
        verde_fuori(S,PI,1.15 if d else .75,(1,.88,.72) if d else (.62,.66,.70),(.45,.64,.95) if d else (.44,.50,.56),1.15 if d else .7,1.2)
        if d: mu=intonaco("calce",(.665,.590,.500),2.2,.86,.12,.10);so=intonaco("soff",(.84,.82,.79),4,.9,.03,.02);fo=intonaco("fondo_v",(.075,.125,.098),3,.7,.05,.10)
        else:
            mu=intonaco("vecchio",(.42,.375,.285),2.2,.9,.20,.16);so=intonaco("soff_v",(.50,.47,.41),3,.92,.12,.10);fo=mu
            macchia(mu,lambda t,P:rampa(t,_mat(t,"SUBTRACT",rumore(t,1.9,6,.72,P).outputs[0],_mat(t,"MULTIPLY",xyz(t,P)[2],.05)),[(.44,0.),(.60,.85)]).outputs[0],(.52,.47,.36));macchia(mu,lambda t,P:rampa(t,rumore(t,5,7,.75,P).outputs[0],[(.575,0.),(.60,.85)]).outputs[0],(.62,.58,.50),"MIX")
        stanza("stanza",X0,X1,Y0,0,H,{"x0":[FIN]},{"x0":mu,"x1":mu,"y0":fo,"y1":mu},so,.30)
        if d: pav=graniglia("terrazzo",(.56,.525,.475),((.24,.12,.065),(.13,.175,.14),(.74,.70,.63),(.40,.33,.26),(.16,.145,.13),(.50,.39,.29)),.11,(46,105))
        else:
            pav=piastrelle("pav_v",(.36,.32,.25),(.30,.27,.21),.30,.30,(.13,.12,.10),"z",.42,0.,.35);macchia(pav,lambda t,P:rampa(t,rumore(t,1.4,6,.7,P).outputs[0],[(.40,0.),(.66,.9)]).outputs[0],(.42,.38,.31))
        box("pavim",((X0+X1)/2,Y0/2,-.05),(X1-X0+.6,-Y0+.6,.10),pav)
        ne=mat("nero_s",(.016,.016,.017),.40);ot=metallo("ottone_s",(.74,.52,.26),.20);inf=ne if d else mat("alu_v",(.40,.40,.38),.5,.6);infisso("vetrina",(X0,FIN[1],FIN[2]),(0,-1,0),FIN[1]-FIN[0],FIN[3]-FIN[2],3,inf,vetro("vetro_v",(.98,1,.99),0 if d else .25),(1,0,0),.045,.06,arretra=.20)
        ba=mat("batti",(.74,.60,.50) if d else (.20,.17,.13),.5);B=Costr("batt");B.box(((X0+X1)/2,-.008,.05),(X1-X0,.016,.10),ba);B.box((X1-.008,Y0/2,.05),(.016,-Y0,.10),ba);B.fine()
        (s.nuovo if d else s.vecchio)(ne,ot)
    def nuovo(s,ne,ot):
        S,m=s.S,s.m;cu=cuoio("cognac",(.225,.078,.028),.31,forte=.45,rughe=.40,coat=.22,var=.30);nc=rov("noce_s",(.085,.038,.017),(.21,.105,.050),(1.2,26,26),r=.34,coat=.15);cr=metallo("cromo_s",(.74,.72,.69),.14)
        ve=mat("verde_ar",(.052,.098,.074),.46,0,.1);vf=mat("verde_fo",(.030,.058,.044),.6);al=emis("alone",(1,.74,.46),34);fb=emis("bordo_l",(1,.86,.68),3.4);sp=specchio_m("specchio")
        for i,x in enumerate(PX):
            W=.62;zc=1.86;B=Costr("arco");c=[(x-W,0),(x+W,0)]+[(x+W*math.cos(a),zc+W*math.sin(a)) for a in np.linspace(0,PI,49)];n=len(c);B.facce([(p_,y,z) for y in(-.001,-.022) for p_,z in c],[tuple(range(n))[::-1],tuple(range(n,2*n))]+[(j,(j+1)%n,n+(j+1)%n,n+j) for j in range(n)],vf);k=31
            for j in range(k):
                u=-W+.020+(2*W-.040)*j/(k-1);zt=zc+math.sqrt(max(0,(W-.004)**2-u*u));B.cil((x+u,-.024,.0),(x+u,-.024,zt-.006),.0192,ve,16)
            B.fine();tubo("bordo_a",[(x-W,-.026,0)]+[(x+W*math.cos(a),-.026,zc+W*math.sin(a)) for a in np.linspace(PI,0,60)]+[(x+W,-.026,0)],.0085,ot)
            # specchio tondo: alone dietro, filo di luce, cornice d'ottone
            R=.445;y=-.092;tor("alone_",[(R-.045,-.018),(R-.045,.018)],al,96,(x,y+.030,ZS)).rotation_euler.x=PI/2;q=tor("dietro",[(0,-.006),(R-.02,-.006),(R-.02,-.022),(0,-.022)],ne,96,(x,y+.010,ZS));q.rotation_euler.x=PI/2
            for n_,pr,mt in(("sp",[(0,.0),(R-.016,.0)],sp),("filo_l",[(R-.0165,.0008),(R-.0055,.0008)],fb),("corn",[(R-.0055,-.012),(R-.0055,.006),(R-.002,.010),(R+.004,.010),(R+.007,.006),(R+.007,-.014)],ot)): tor(n_,pr,mt,128,(x,y,ZS)).rotation_euler.x=PI/2
            # mensola con cassetto
            sol("mens",1.06,.33,.042,.155,.006,nc,asse="z",c=(x,-.205,.845),seg=16);sol("cass",.56,.25,.115,.03,.004,nc,asse="z",c=(x,-.165,.764));box("cass_f",(x,-.2905,.764),(.50,.003,.002),ne);tor("pom",[(0,.022),(.008,.021),(.010,.016),(.005,.010),(.005,0)],ot,28,(x,-.292,.748)).rotation_euler.x=PI/2
            z=.8665;r=random.Random(i)
            tz=mat("terrac",(.36,.13,.065),.6);cre=mat("crema_s",(.70,.62,.50),.35,0,.3);am=ambra("ambra_s",(.40,.13,.025))
            flacone(0,(x-.33,-.14,z),.19,am,ne,cre,-1.9);flacone(4,(x-.245,-.12,z),.20,mat("oliva_s",(.16,.18,.10),.35),ot,None,-1.2);flacone(1,(x-.29,-.215,z),.11,am,ne,cre)
            tor("bicc",[(0,0),(.034,0),(.037,.004),(.039,.10),(.036,.10),(.034,.01),(0,.01)],cre,48,(x+.30,-.13,z));B=Costr("pennelli")
            for j in range(4): a=j*1.7+i;p0=Vector((x+.30+.010*math.cos(a),-.13+.010*math.sin(a),z+.012));p1=p0+Vector((.030*math.cos(a),.022*math.sin(a),.20+.02*(j%2)));B.cil(p0,p1,.0045,(nc,ne)[j%2],12,.0062);B.cil(p1,p1+(p1-p0).normalized()*.055,.012,ne if j%2 else cre,14,.016)
            B.fine();asciug("telo",(x+.155,-.27,z),.17,.13,.010,tela("spugna_c",(.76,.68,.57),300,.95,1.2),i,rz=-.12);cb=pettine((x+.0,-.225,z),(0,0,.35),ne);forbici((x-.09,-.245,z),(0,0,-1.1),cr,cr,.12)
            # phon nel suo anello
            tubo("an_ph",[(x+.60+.036*math.cos(a),-.20+.036*math.sin(a),.80) for a in np.linspace(0,2*PI,40)[:-1]],.0045,ot,chiuso=True);tubo("br_ph",[(x+.515,-.20,.845),(x+.545,-.20,.80),(x+.566,-.20,.80)],.0055,ot);phon("phon",(x+.60,-.20,.872),(0,0,-1.15-.2*i),mat("phon_c",(.60,.50,.40),.30,.1,.5),ne,ot)
            poltrona_s((x+.02,-1.12,0),(-1.62,-1.72,-1.66)[i],cu,cr,ne)
        for x in(-.05,-1.65,1.56): globo(x,-.42,2.28,13,ot,emis("opale",(1,.86,.68),5.5))
        gm=mat("fo_ficus",(.030,.085,.035),.36,0,.15);cot=mat("cotto_s",(.46,.21,.11),.75);r=random.Random(7);_pianta((-3.02,-.48,0),1.55,cot,gm,r,26);_pianta((2.35,-.42,0),1.25,mat("vaso2",(.62,.55,.45),.7),gm,random.Random(3),22);gambi("rami_s",(PX[1]+.42,-.13,1.03),.42,(.08,.11,.055),12,5,.05,.5);tor("vs",[(0,0),(.035,0),(.058,.05),(.052,.11),(.022,.16),(.026,.185),(.021,.185),(.017,.15),(0,.14)],mat("vs_m",(.62,.54,.43),.55),48,(PX[1]+.42,-.13,.8665))
        li=lino_tenda("lino_s",(.86,.78,.67),.6);tenda("t1",.55,2.72,li,7,.036,(X0+.15,-.50,.012),0,1);tenda("t2",.60,2.72,li,8,.036,(X0+.15,-3.78,.012),0,4);tubo("bin",[(X0+.15,-.15,2.75),(X0+.15,-4.3,2.75)],.011,ot)
        # parete di fronte (si vede negli specchi): scaffali illuminati, lavatesta, quadro
        le=emis("filo_led",(1,.74,.44),16);r=random.Random(5);tq=[(.40,.13,.025),(.70,.62,.50),(.16,.18,.10),(.36,.13,.065)]
        for k in range(3):
            z=.98+.46*k;sol("scaf",1.75,.24,.035,.004,.002,nc,asse="z",c=(-1.55,Y0+.13,z));box("led_s",(-1.55,Y0+.03,z-.022),(1.68,.010,.006),le);x=-2.34
            while x<-.78: flacone(r.choice((0,4,2,1,3)),(x,Y0+.13,z+.0175),r.uniform(.14,.24),mat("fq%d"%r.randrange(4),tq[r.randrange(4)],.3,0,.4),ot if r.random()<.4 else ne);x+=r.uniform(.085,.15)
        for x in(.6,1.7): box("lava_b",(x,Y0+.42,.45),(.56,.55,.90),nc,.01);tor("lava",[(.02,.80),(.16,.82),(.235,.93),(.255,.98),(.245,.99),(.215,.94),(.0,.86)],ne,56,(x,Y0+.45,0))
        s.sole=sole("sole",(.80,.30,-.50),15,(1,.84,.64),.8)
        s.L("fin","AREA",(X0+.30,-2.2,1.35),70,(1,.96,.90),2.6,2.3,guarda=(0,-1.6,1.0),lucida=False);s.L("soffo","AREA",(-.2,-2.6,2.86),34,(1,.94,.86),4.6,3.2,guarda=(-.2,-2.5,0),lucida=False);s.L("ret","AREA",(2.6,-4.6,2.0),20,(1,.96,.91),1.6,1.6,guarda=(-.4,-.8,.8),lucida=False)
    def vecchio(s,ne,ot):
        S,m=s.S,s.m;sk=cuoio("sky",(.115,.095,.085),.46,forte=.5,rughe=.9,var=.45);macchia(sk,lambda t,P:rampa(t,rumore(t,11,6,.8,P).outputs[0],[(.635,0.),(.65,.9)]).outputs[0],(.46,.40,.31),"MIX");cr=metallo("cromo_v",(.40,.39,.37),.42);la=pbr("lamin","Wood066",1.0,(.62,.56,.50),r=.55,mult=.9,sat=.5);ru=pbr("rugg_s","Rust002",.4,met=.3);sp=specchio_m("specchio_o",1.);pl=mat("plast",(.50,.48,.43),.5)
        for i,x in enumerate(PX):
            R=.445;y=-.030
            for n_,pr,mt in(("sp",[(0,.0),(R-.004,.0)],sp),("corn",[(R-.004,-.028),(R-.004,.008),(R+.012,.008),(R+.016,.0),(R+.016,-.028)],ru)):
                q=tor(n_,pr,mt,128,(x,y,ZS));q.rotation_euler=(PI/2,(0,.0,0)[i],0)
            q=box("mens_v",(x,-.19,.845),(1.06,.33,.035),la,.002);q.rotation_euler.y=(0,.012,-.03)[i];[box("staffa",(x+a,-.15,.75),(.03,.26,.16),la,.002) for a in(-.42,.42)]
            # tubo al neon spento sopra lo specchio
            box("neon_b",(x,-.035,2.26),(.66,.05,.05),pl,.006);q=cil("neon",(x,-.075,2.245),.013,.60,mat("neon_s",(.62,.63,.60),.25),20);q.rotation_euler=(0,PI/2,0)
            if i!=1: poltrona_s((x+(.10,0,-.10)[i],(-1.02,0,-1.25)[i],0),(1.05,0,-2.5)[i],sk,cr,ne)
        poltrona_s((PX[1]-.02,-1.42,0),2.35,sk,cr,ne)
        # nastro sul cuoio rotto, telo lasciato, cavi
        dr=tela("spugna_v",(.40,.36,.30),300,.95,1.2,.004);drappo("telo_v",(PX[1]-.05,-1.42,1.00),.44,.20,.40,dr,3,rz=2.35-PI/2+PI,r=.055);straccio("st1",(.05,-1.55,0),.62,.50,dr,4,.13,.5);straccio("st2",(-2.55,-2.15,0),.50,.42,tela("spugna_g",(.26,.29,.29),300,.95,1.2,.004),9,.11,-.4)
        ca=pelo_m("capelli",(.030,.016,.009),(.16,.085,.040),.2,20,.35,.1);ciocche("cioc",[(.75,-1.65,1.4),(1.15,-1.35,.8),(.25,-1.15,.8),(-.70,-2.05,1.5),(-1.35,-1.70,.8),(.55,-2.25,.6),(-.15,-2.55,.35),(-2.2,-1.8,.8),(1.45,-2.15,.5),(1.7,-1.55,.3)],15000,ca,.17,.085,2,.00030)
        ka=pbr("cart_s","Cardboard004",.8,mult=.8);box("sc1",(2.12,-.46,.19),(.56,.44,.38),ka,rz=.12);box("sc2",(2.16,-.44,.52),(.42,.36,.28),ka,rz=-.18);box("na",(2.12,-.46,.3812),(.055,.445,.0015),mat("nas",(.42,.30,.15),.25,0,.5),rz=.12)
        # scopa appoggiata, secchio, pianta secca
        le=legno("manico_s","Planks021",.9,(.75,.60,.42),r=.6);p0,p1=Vector((1.62,-.34,.10)),Vector((1.50,-.03,1.42));tubo("scopa",[p0,p1],.0115,le);box("scopa_t",(1.62,-.345,.105),(.30,.055,.045),mat("scopa_r",(.36,.06,.04),.5),.01);g=np.random.default_rng(1);N=2600;a=np.stack([g.uniform(1.48,1.76,N),g.uniform(-.367,-.323,N),np.full(N,.088)],1);e=a+np.stack([(a[:,0]-1.62)*.22+g.normal(0,.004,N),(a[:,1]+.345)*.9-.012+g.normal(0,.005,N),np.full(N,-.083)],1);capelli("setole",a[:,None]*(1-np.linspace(0,1,5)[None,:,None])+e[:,None]*np.linspace(0,1,5)[None,:,None],.0010,mat("setola",(.10,.10,.095),.6),.8)
        cot=mat("cotto_v",(.24,.17,.13),.9);tor("vaso_v",[(0,0),(.14,0),(.19,.32),(.20,.32),(.20,.36),(.175,.36),(.165,.30),(0,.29)],cot,48,(-3.02,-.48,0));_pianta((-3.02,-.48,-.15),.95,mat("nasc",(.1,.1,.1),.9),mat("fo_secca",(.19,.135,.06),.8),random.Random(5),13)
        # mensole: flaconi alla rinfusa
        r=random.Random(3);cs=[mat("fv%d"%i,c,.4) for i,c in enumerate(((.36,.34,.30),(.10,.10,.10),(.28,.17,.10),(.20,.24,.25)))]
        for i,x in enumerate(PX):
            for j in range(4):
                q=flacone(r.choice((0,3,4,2)),(x+r.uniform(-.46,.44),r.uniform(-.28,-.10),.864+(.0,.0,.006)[i]),r.uniform(.13,.22),cs[r.randrange(4)],ne,None,r.uniform(0,6))
                if j==2: q.rotation_euler=(PI/2,0,r.uniform(-.8,.8));q.location.z+=.030
        phon("phon_v",(PX[0]-.22,-.20,.908),(PI/2,0,.4),mat("ph_v",(.05,.05,.055),.4),ne,cr)
        # lampadina spenta che pende, veneziana mezza abbassata
        tubo("cavo",cur([(-.05,-1.0,H),(-.04,-1.0,2.55),(-.06,-1.01,2.24)],12),.0035,ne);cil("port",(-.06,-1.01,2.215),.018,.06,ne,20);sfera("bulbo",(-.06,-1.01,2.155),.034,mat("bulbo_s",(.55,.55,.50),.08,0,1),24)
        B=Costr("venez");ve=mat("ven",(.44,.42,.36),.5);z=2.50;k=0
        while z>.95: B.box((X0+.05,(FIN[0]+FIN[1])/2,z),(.042,FIN[1]-FIN[0]+.05,.0016),ve,0,.75+.05*math.sin(k*2.3),.008*math.sin(k*.9)+(.05 if k>34 else 0));z-=.038;k+=1
        B.fine();[tubo("cor",[(X0+.075,y,2.52),(X0+.075,y,1.0)],.0012,pl) for y in(-3.2,-2.2,-1.2)]
        s.L("fin","AREA",(X0+.30,-2.2,1.2),70,(.76,.87,1),2.6,1.9,guarda=(0,-1.6,.8),lucida=False);s.L("soffo","AREA",(-.2,-2.8,2.86),20,(.82,.90,1),4.4,3.2,guarda=(-.2,-2.5,0),lucida=False);s.L("ret","AREA",(2.6,-4.6,2.0),9,(.90,.94,1),1.6,1.6,guarda=(-.4,-.8,.8),lucida=False)
    # ------------------------------------------------ macro
    def macro_forbici(s):
        S=s.S;mondo(S,A+"/hdri/apartment.exr",.38);ma=marmo("verde_m",(.050,.098,.074),(.42,.50,.43),5.5,.13,.55,.55);cu=cuoio("cu_m",(.30,.108,.037),.44,900,.45,.05,.30);ac=metallo("acc_f",(.78,.77,.75),.13);ac2=metallo("acc_l",(.86,.85,.83),.05,0);ot=metallo("ot_m",(.78,.55,.27),.16);ta,t,b=nodi("tartaruga");P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];t.links.new(rampa(t,rumore(t,55,4,.6,P).outputs[0],[(.40,(.016,.006,.003)),(.50,(.15,.045,.010)),(.64,(.62,.27,.055))]).outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.10;b.inputs["Coat Weight"].default_value=1;b.inputs["Transmission Weight"].default_value=.15
        box("piano_m",(0,0,-.02),(3,3,.04),ma)
        # astuccio di cuoio con cucitura
        W,L=.235,.300;Q=vuoto("astuccio",(.012,.0,0),(0,0,-.30));figlio(sol("cu_",W,L,.0034,.016,.0014,cu,asse="z",c=(0,0,.0017)),Q);B=Costr("cuci");pr=SC._rr(W-.012,L-.012,.011,8)[0];pr=np.vstack([pr,pr[:1]]);dd=np.r_[0,np.cumsum(np.linalg.norm(np.diff(pr,axis=0),axis=1))];k=int(dd[-1]/.0052)
        fi=mat("filo_c",(.80,.68,.48),.6)
        for i in range(k):
            a,b_=[np.array([np.interp(dd[-1]*(i+e)/k,dd,pr[:,j]) for j in(0,1)]) for e in(.10,.80)];B.tubo([(a[0],a[1],.0031),((a[0]+b_[0])/2,(a[1]+b_[1])/2,.0041),(b_[0],b_[1],.0031)],.00042,fi,6)
        figlio(B.fine(),Q);tasca=figlio(sol("tasca",W-.004,.095,.0030,.012,.0013,cu,asse="z",c=(0,-L/2+.0475+.002,.0048)),Q)
        forbici((.044,.022,.0068),(0,0,-.50),ac,ac2,.19,1.0,mat("gomma_f",(.012,.012,.013),.5));pettine((-.058,.018,.0070),(0,.0,PI/2-.42),ta)
        # ciocca castana legata col filo
        g=np.random.default_rng(4);N=5200;s_=np.linspace(0,1,40);c=np.array(cur([(.092,-.062,.0095),(.060,-.088,.0100),(.016,-.086,.0098),(-.030,-.104,.0092),(-.086,-.094,.0085)],40));T=np.gradient(c,axis=0);T/=np.linalg.norm(T,axis=1)[:,None];U=np.cross(T,[0,0,1.]);U/=np.linalg.norm(U,axis=1)[:,None];a=g.uniform(0,6.28,N);q=np.sqrt(g.random(N));R=.0052*(.30+1.0*np.clip(np.abs(s_-.16)/.45,0,1)**.8);on=onde(np.column_stack([q*np.cos(a)*3,q*np.sin(a)*3,0*q]),1.2,3)
        P=c[None]+(q*np.cos(a))[:,None,None]*R[None,:,None]*1.35*U[None]+np.array([0,0,1.])*(q*np.sin(a))[:,None,None]*R[None,:,None]*.62+U[None]*(.0042*np.sin(s_*13+on[:,:1]*3.0)*s_)[...,None];P[...,2]=np.maximum(P[...,2],.0066)+.0;l=g.uniform(.90,1.,N);X=np.stack([np.stack([np.interp(s_*k_,s_,p_[:,j]) for j in range(3)],1) for k_,p_ in zip(l,P)]);capelli("ciocca",X,.000075*1.9,pelo_m("castano",(.018,.007,.003),(.50,.235,.095),.05,220,.24,.10,.6),.7);i=6
        tubo("lega",[(tuple(Vector(c[i])+Vector(U[i])*.0050*math.cos(a)*1.1+Vector((0,0,1))*.0040*math.sin(a)+Vector(T[i])*.0011*a/6.28)) for a in np.linspace(0,8*PI,120)],.00065,fi)
        # mollette d'ottone
        for x,y,rz in((-.112,.088,.5),(-.092,.108,.62)):
            q=vuoto("moll",(x,y,.0),(0,0,rz));figlio(tubo("mo",[(-.028,0,.0030),(-.024,-.0032,.0030),(.018,-.0032,.0036),(.028,0,.0036),(.018,.0032,.0036),(-.024,.0032,.0030)],.00085,ot,chiuso=True),q);figlio(tubo("mo2",cur([(-.028,0,.0030),(-.010,0,.0062),(.010,0,.0058),(.026,0,.0045)],16),.0011,ot),q)
        s.L("sole_m","SPOT",(-.95,.70,.95),62,(1,.80,.56),.018,guarda=(.0,.0,0),spot=30,blend=.35);B=Costr("traversi");nn=mat("gobo",(.02,.02,.02),1);[B.box((-.52+.0,.38+.055*i,.52),(.02,.012,.5),nn,.63) for i in(-2,0,2)];q=B.fine();q.visible_camera=False
        s.L("cielo_m","AREA",(.55,.75,.70),7.5,(.80,.90,1),.7,.5,guarda=(0,0,0));s.L("fr_m","AREA",(.3,-.8,.6),2.6,(1,.93,.84),.5,.5,guarda=(0,0,0))
    def macro_flaconi(s):
        S=s.S;mondo(S,A+"/hdri/apartment.exr",.30);ot=metallo("ot_m",(.78,.55,.27),.17);ne=mat("ne_m",(.014,.014,.015),.38);tr=marmo("travert",(.72,.62,.50),(.46,.36,.26),3.2,.34,.4,.86);ve=mat("ve_m",(.052,.098,.074),.44,0,.1);B=Costr("doghe")
        for i in range(46): B.cil((-.92+i*.0400,.150,-.3),(-.92+i*.0400,.150,1.),.0205,ve,20)
        B.fine();box("fo",(0,.17,.3),(3,.02,2),ve);sol("mens",1.9,.30,.038,.004,.0025,tr,asse="z",c=(0,0,-.019));sol("mens2",1.9,.24,.038,.004,.0025,tr,asse="z",c=(0,.03,.415));box("led",(0,.125,.392),(1.8,.008,.006),emis("filo_led",(1,.74,.44),20))
        am=ambra("am_m",(.62,.20,.030));eti=mat("eti_m",(.76,.69,.58),.75);sa=mat("salvia_m",(.23,.27,.19),.42);cr=mat("crema_m",(.74,.65,.53),.40);te=mat("terr_m",(.30,.095,.042),.5)
        for tp,x,y,h,m_,mt,e,rz in((0,-.205,.020,.215,am,ne,eti,-1.9),(4,-.112,.050,.250,sa,ot,None,0),(1,-.062,-.040,.135,am,ne,eti,0),(0,.028,.030,.200,cr,ot,None,-1.2),(3,.105,-.012,.170,te,ne,None,0),(2,.190,-.030,.105,am,ot,eti,0),(4,.215,.062,.225,cr,ne,None,0),(0,-.300,.055,.190,sa,ne,None,-1.5),(3,.300,.02,.19,sa,ot,None,0)): flacone(tp,(x,y,0),h,m_,mt,e,rz)
        gambi("eucal",(.02,-.085,.006),.28,(.085,.12,.085),7,3,.026,.13).rotation_euler=(1.50,0,-1.25)
        s.L("sole_m","SPOT",(-1.3,-1.2,.85),105,(1,.80,.56),.02,guarda=(0,.05,.10),spot=34,blend=.5);B=Costr("trav");nn=mat("gobo",(.02,.02,.02),1);B.box((-.66,-.56,.50),(.02,.02,1.2),nn,.75);B.box((-.66,-.56,.52),(.4,.02,.022),nn,-.85);q=B.fine();q.visible_camera=False
        s.L("led_l","AREA",(0,.10,.385),2.6,(1,.76,.47),.06,.1,guarda=(0,.08,0),lucida=False).data.size=1.6;s.L("cielo_m","AREA",(.9,-.9,.75),8,(.84,.91,1),.35,.9,guarda=(0,0,.1));s.L("sx","AREA",(-1.0,-.5,.5),4,(1,.92,.82),.18,.9,guarda=(0,0,.1))
def camere(s,b):
    s.tg=.165 if s.dopo else .118
    if not s.dopo: s.svil=dict(s.svil,sat=1.0,contr=1.2,bloom=.09,vign=.32)
    if b=="v": s.cam_((2.20,-3.62,1.34),38.5,28,(0,-.040))
    elif b=="l": s.cam_((2.20,-3.62,1.34),41,22.5,(0,-.035))
    elif b=="d1": s.tg=.105;s.cam_((.112,-.305,.340),lens=58,mirino=(.018,-.008,.0),f=5.6,fuoco=(.012,.02,.006))
    elif b=="d2": s.tg=.145;s.cam_((1.72,-2.72,1.10),lens=44,mirino=(.76,-1.02,.76),f=2.4,fuoco=(.80,-1.20,.70))
    elif b=="d3": s.tg=.105;s.cam_((-.10,-.86,.175),lens=62,mirino=(-.005,.0,.112),f=4,fuoco=(-.03,-.02,.1))
if __name__=="__main__": lavora2("parrucchieri",Par,camere,1.9,8.5,[a for a in sys.argv[1:] if a!="--"])
