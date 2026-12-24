"""set_comodino.py · s06 · le due di notte: comodino in noce accanto al letto, telefono sul caricatore, bicchiere d'acqua, sveglia, libro con gli occhiali, chiavi dell'auto, lampada spenta, finestra bagnata con la citta' sfocata.
from set_comodino import *  →  S=reset();cicli(S,w,h,sp);D=Comodino(S)     D.cam · D.schermi{telefono} · D.muovi(t) · D.luci(t,forza,colore)
Misure in src/volo_notte.py: origine sotto il telefono, +X verso chi guarda, legno a z=ZC. La stanza e' girata di RN attorno al telefono."""
import os,sys;_Q=os.path.dirname(os.path.abspath(__file__));sys.path[:0]=[] if _Q in sys.path else [_Q]
import set_scrivania as SC
from comune_v1 import *
from mondo import Costr,_mat,_mix
import volo_notte as VN
from volo_notte import ZC,T6
RN=-.20;TN=_Q+"/tex_notte"
def goccia(n="goccia_v"):
    m,t,b=nodi(n);b.inputs["Base Color"].default_value=(1,1,1,1);b.inputs["Transmission Weight"].default_value=1;b.inputs["Roughness"].default_value=0;b.inputs["IOR"].default_value=1.33;return m
def vetro_vero(n,ior=1.5,ombra=.80,tinta=(1,1,1)):
    """rifrange davvero; ai raggi d'ombra e' quasi trasparente (niente ombre nere sotto il vetro)"""
    m,t,b=nodi(n);b.inputs["Base Color"].default_value=(*tinta,1);b.inputs["Transmission Weight"].default_value=1;b.inputs["Roughness"].default_value=0;b.inputs["IOR"].default_value=ior
    o=next(x for x in t.nodes if x.type=="OUTPUT_MATERIAL");lp=t.nodes.new("ShaderNodeLightPath");tr=t.nodes.new("ShaderNodeBsdfTransparent");tr.inputs[0].default_value=(ombra,ombra,ombra,1);mx=t.nodes.new("ShaderNodeMixShader");t.links.new(lp.outputs["Is Shadow Ray"],mx.inputs[0]);t.links.new(b.outputs[0],mx.inputs[1]);t.links.new(tr.outputs[0],mx.inputs[2]);t.links.new(mx.outputs[0],o.inputs[0]);return m
def tela(n,col,sc=900,r=.9,bu_=.35,pieghe=0):
    """tessuto: trama fine e, se serve, grinze larghe"""
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];b.inputs["Roughness"].default_value=r;b.inputs["Sheen Weight"].default_value=.35;b.inputs["Specular IOR Level"].default_value=.2;f=rumore(t,sc,2,.6,P);t.links.new(rampa(t,f.outputs[0],[(.3,tuple(c*.72 for c in col)),(.7,tuple(min(1,c*1.15) for c in col))]).outputs[0],b.inputs["Base Color"]);bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=bu_;bu.inputs["Distance"].default_value=.0006;t.links.new(f.outputs[0],bu.inputs["Height"])
    if pieghe: b2=t.nodes.new("ShaderNodeBump");b2.inputs["Strength"].default_value=.8;b2.inputs["Distance"].default_value=pieghe;t.links.new(rumore(t,7,3,.5,P).outputs[0],b2.inputs["Height"]);t.links.new(b2.outputs[0],bu.inputs["Normal"])
    t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
class Comodino(SC.Scriv):
    def __init__(s,S):
        s.S=S;c=S.cycles;c.use_light_tree=True;c.max_bounces=8;c.transmission_bounces=8;c.glossy_bounces=3;c.diffuse_bounces=2;c.adaptive_threshold=.04;c.denoising_prefilter="FAST";c.sample_clamp_indirect=3
        mondo(S,None,1,(.0016,.0022,.0042));k=bpy.data.cameras.new("c");s.cam=link(bpy.data.objects.new("c",k));S.camera=s.cam;s.cam.rotation_mode="QUATERNION";k.clip_start=.004;k.clip_end=60;k.dof.aperture_blades=8;k.dof.aperture_rotation=.2
        s.X,s.Z=0,ZC;s.schermi={};s.pann={};s.mobili=[];s.materiali();s.R=vuoto("stanza",(0,0,0),(0,0,RN));s.vv=vetro_vero("vetro_b",1.5);s.ott=SC.metallo("ottone_c",(.62,.42,.20),.24,0)
        s.mobile();s.tel();s.bicchiere();s.sveglia();s.libro();s.chiavi();s.abat();s.finestra();s.letto();s.luci_()
    def L_(s,o): return figlio(o,s.R)
    def mobile(s):
        """comodino: piano in noce con spigolo tondo, cassetto con fuga e pomello"""
        m=s.m;uv=lambda V:np.stack([(V[:,1]+.62)/1.8,1-(V[:,0]+.475+(.02-V[:,2]))/.992],1)
        s.L_(SC.solido("piano_c",.46,.60,.026,.012,.0040,m["legno"],asse="z",c=(-.035,-.02,ZC-.013),bs=6,uvf=uv));s.L_(SC.solido("cassa",.42,.56,.46,.004,.002,m["legno"],asse="z",c=(-.04,-.02,ZC-.030-.23),uvf=uv));s.L_(SC.solido("cassetto",.545,.17,.018,.003,.002,m["legno"],c=(.179,-.02,ZC-.128),uvf=uv));s.L_(SC.tornio("pomo",[(0,.024),(.010,.0235),(.0135,.019),(.0125,.013),(.006,.008),(.006,0)],s.ott,32,(0,0,0)));o=bpy.data.objects["pomo"];o.location=(.189,-.02,ZC-.128);o.rotation_euler.y=math.pi/2
    def tel(s):
        al=s.m["alu"];s.m["alu"]=SC.metallo("base_ric",(.16,.165,.175),.34);s.telefono("tel",*T6);s.schermi["telefono"]=s.schermi.pop("tel");s.pann["telefono"]=s.pann.pop("tel");s.m["alu"]=al
        z=ZC+.0021;tubo("cavo_c",SC.curva([(-.030,-.004,ZC+.006),(-.055,-.010,z),(-.095,-.030,z),(-.135,-.020,z),(-.175,.020,z),(-.215,.030,z),(-.262,.034,ZC-.004),(-.266,.034,ZC-.10)],70),.0017,s.m["gomma"])
    def bicchiere(s):
        """bicchiere d'acqua vero: parete 2 mm, fondo spesso, acqua che bagna il vetro e fa il menisco"""
        c=(.034,.081,ZC);r0,r1,h=.0265,.0320,.112;R=lambda z:r0+(r1-r0)*z/h
        pr=[(0,.0004),(r0-.004,.0004),(r0-.0012,.0012),(r0,.0040)]+[(R(z),z) for z in np.linspace(.008,h-.002,12)]+[(R(h)-.0003,h-.0004),(R(h)-.0010,h),(R(h)-.0017,h-.0004)]+[(R(z)-.0020,z) for z in np.linspace(h-.002,.016,12)]+[(r0-.0040,.0118),(r0-.009,.0104),(0,.0100)]
        s.bic=SC.tornio("bicch",pr,s.vv,96,c);l=.074;a=vetro_vero("acqua",1.33,.92);SC.tornio("acqua",[(0,.0101),(r0-.009,.0105),(r0-.0041,.0119)]+[(R(z)-.00205,z) for z in np.linspace(.016,l+.0012,9)]+[(R(l)-.0030,l+.0002),(R(l)-.0055,l),(0,l)],a,96,c)
        r=np.random.default_rng(3);g=goccia("gocce_b")
        for i in range(26): z=r.uniform(l+.004,h-.012);b=r.uniform(-1.9,1.9);q=r.uniform(.0005,.0014);o=sfera("gb",(c[0]+(R(z)-.0021)*math.cos(b),c[1]+(R(z)-.0021)*math.sin(b),c[2]+z),1,g,10);o.scale=(q*.6,q,q*1.2);o.rotation_euler.z=b;o.visible_shadow=False
    def sveglia(s):
        """sveglia da comodino: cassa in ottone, quadrante avorio, le due in punto"""
        P=vuoto("svegl",(-.062,-.112,ZC+.0475),(0,-.10,.30));f=mat("avorio",(.62,.58,.49),.45);n=s.m["nero"]
        k=figlio(SC.tornio("sv_cassa",[(0,-.030),(.034,-.030),(.040,-.027),(.0425,-.020),(.0430,.004),(.0445,.008),(.0445,.0105),(.0430,.0120),(.0405,.0118),(.0395,.0095),(.0392,.0070)],s.ott,96),P);k.rotation_euler.y=math.pi/2;q=figlio(SC.tornio("sv_quad",[(.0394,.0068),(.02,.0070),(0,.0070)],f,64),P);q.rotation_euler.y=math.pi/2
        for i in range(60):
            a=math.radians(6*i);g=i%5==0;b=figlio(box("sv_t",(.00715,.0355*math.sin(a),.0355*math.cos(a)),(.0002,.0016 if g else .0005,.0052 if g else .0022),n),P);b.rotation_euler.x=-a
        for i in(12,3,6,9): a=math.radians(30*i);o=scritta("sv_n",str(i),.0095,n,700);figlio(o,P);o.location=(.0072,.0268*math.sin(a),.0268*math.cos(a))
        for g,l,w in((60,.0185,.0023),(0,.0290,.0015)): a=math.radians(g);b=figlio(box("sv_l",(.0080+.0004*(w<.002),(l/2-.003)*math.sin(a),(l/2-.003)*math.cos(a)),(.0004,w,l),n,.0002),P);b.rotation_euler.x=-a
        figlio(cil("sv_c",(.0084,0,0),.0022,.0016,s.ott,20),P).rotation_euler.y=math.pi/2;v=figlio(SC.tornio("sv_v",[(.0396,.0098),(.030,.0114),(.015,.0122),(0,.0125)],vetro("vetro_s"),64),P);v.rotation_euler.y=math.pi/2;v.visible_shadow=False
        for y in(-.022,.022): figlio(sfera("sv_p",(-.008,y,-.0425),.0058,s.ott,20),P)
        figlio(cil("sv_b",(-.010,0,.0465),.0052,.009,s.ott,24),P)
    def libro(s):
        """romanzo in brossura con segnalibro e occhiali posati sopra"""
        P=vuoto("libro",(-.075,.195,ZC),(0,0,.16+RN));cp=mat("copertina",(.060,.018,.016),.42,0,.25);pg,t,b=nodi("pagine");x=t.nodes.new("ShaderNodeTexCoord");mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(1,1,900);t.links.new(x.outputs["Object"],mp.inputs[0]);t.links.new(rampa(t,rumore(t,2,2,.6,mp.outputs[0]).outputs[0],[(.35,(.36,.31,.23)),(.65,(.66,.60,.49))]).outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.85
        SC.solido("lib_a",.142,.212,.0022,.002,.0007,cp,asse="z",c=(0,0,.0013),P=P);SC.solido("lib_p",.138,.206,.0225,.0012,.0004,pg,asse="z",c=(-.0005,0,.0136),P=P);SC.solido("lib_b",.142,.212,.0022,.002,.0007,cp,asse="z",c=(0,0,.0260),P=P);figlio(box("segn",(.0715,.03,.0145),(.012,.008,.0003),mat("raso",(.35,.03,.03),.4)),P)
        tt=mat("tartaruga",(.030,.014,.007),.16,0,.6);G=vuoto("occh",(.008,-.01,.0273),(0,0,-.35));figlio(G,P);lv=vetro("lente_o",(.95,.97,1),.02)
        for y in(-.033,.033):
            a=np.linspace(0,2*math.pi,49)[:-1];q=[(-.018,y+.0255*np.sign(math.cos(u))*abs(math.cos(u))**.82,.0225+.0205*np.sign(math.sin(u))*abs(math.sin(u))**.86) for u in a];figlio(tubo("oc_m",q,.0017,tt,chiuso=True),G);o=figlio(mesh("oc_v",[(-.018,p_[1],p_[2]) for p_ in q],[tuple(range(len(q)))],lv),G);o.visible_shadow=False
        figlio(tubo("oc_p",SC.curva([(-.018,-.0085,.028),(-.0195,0,.0315),(-.018,.0085,.028)],14),.0017,tt),G)
        for y in(-1,1): figlio(tubo("oc_a",SC.curva([(-.018,y*.0590,.030),(-.022,y*.0615,.030),(.03,y*.0605,.022),(.085,y*.058,.010),(.112,y*.056,.0030)],24),.0016,tt),G)
    def chiavi(s):
        """telecomando dell'auto con anello, laccetto in cuoio e la chiave di casa"""
        P=vuoto("chiavi",(.082,-.062,ZC),(0,0,.95));m=s.m;SC.solido("ch_c",.074,.036,.0125,.0155,.0052,m["lucido"],asse="z",c=(0,0,.0064),P=P,seg=10,bs=6);SC.solido("ch_f",.0755,.0375,.0022,.0162,.0010,s.m["tit"],asse="z",c=(0,0,.0060),P=P,seg=10)
        for x in(-.017,0,.017): SC.solido("ch_b",.0125,.0215,.0010,.0042,.0004,m["gomma"],asse="z",c=(x,0,.0128),P=P)
        an=lambda c,r,k,ro: figlio(tubo("ch_an",[(c[0]+r*math.cos(a),c[1]+r*math.sin(a),c[2]+k*math.sin(a+ro)) for a in np.linspace(0,2*math.pi,41)[:-1]],.0009,s.ott if r<.012 else m["tit"],chiuso=True),P)
        an((.046,0,.0062),.0098,.0035,0);an((.066,.006,.0040),.0150,.0022,1.);cu,t,b=nodi("cuoio_c");b.inputs["Base Color"].default_value=(.17,.062,.022,1);b.inputs["Roughness"].default_value=.48;bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.4;bu.inputs["Distance"].default_value=.0004;t.links.new(rumore(t,420,2,.6,t.nodes.new("ShaderNodeTexCoord").outputs["Object"]).outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"])
        SC.solido("ch_l",.062,.017,.0032,.0060,.0010,cu,asse="z",c=(.103,.021,.0022),rz=.42,P=P);k=vuoto("casa",(.088,-.022,.0020),(0,.04,-.75));figlio(k,P);SC.solido("ck_t",.022,.023,.0020,.0090,.0005,m["tit"],asse="z",c=(0,0,0),P=k);SC.solido("ck_g",.031,.0078,.0020,.0012,.0004,m["tit"],asse="z",c=(.025,0,0),P=k);[figlio(box("ck_d",(.017+.0052*i,.0042,0),(.0026,.0018+.0008*(i%2),.0018),m["tit"]),k) for i in range(5)]
    def abat(s):
        """lampada spenta: base in ceramica, paralume di lino"""
        c=(-.165,-.205,ZC);ce=mat("ceram",(.050,.075,.085),.18,0,.8);s.L_(SC.tornio("ab_b",[(0,0),(.050,0),(.054,.004),(.056,.012),(.068,.045),(.073,.085),(.066,.125),(.044,.155),(.024,.170),(.018,.178),(.018,.186)],ce,72,c));s.L_(cil("ab_a",(c[0],c[1],c[2]+.225),.0055,.09,s.ott,20));li=tela("lino",(.52,.46,.37),500,.95,.3)
        o=s.L_(SC.tornio("ab_p",[(.128,.235),(.127,.236),(.098,.424),(.097,.4245),(.0962,.424),(.1255,.2365)],li,96,c));[s.L_(SC.tornio("ab_o",[(r,z-.0035),(r+.0008,z-.003),(r+.0008,z+.003),(r,z+.0035)],s.ott,96,c)) for r,z in((.1284,.239),(.0976,.421))]
    def finestra(s):
        """parete intonacata, finestra in legno, vetro con le gocce, tende, citta' lontana"""
        Z=ZC;xw=-.285;y0,y1,z0,z1=-.17,.98,Z+.115,Z+1.55;mu=muro("intonaco_c",(.125,.118,.112),5,.88,.22);B=Costr("parete");sp=.16
        for a,b,c_,d in((-2.6,y0,0,2.9),(y1,2.6,0,2.9),(y0,y1,0,z0),(y0,y1,z1,2.9)): B.box((xw-sp/2,(a+b)/2,(c_+d)/2),(sp,b-a,d-c_),mu)
        s.L_(B.fine());w=mat("smalto",(.40,.385,.36),.32,0,.3);f=lambda n,cy,cz,l,h,p_=.055,x=xw-.075: s.L_(SC.solido(n,l,h,p_,.003,.0035,w,c=(x,cy,cz)))
        s.L_(SC.solido("davanzale",.215,y1-y0+.06,.026,.004,.005,mat("marmo_d",(.42,.40,.37),.22),asse="z",c=(xw-.070,(y0+y1)/2,z0+.008)));ym=(y0+y1)/2;g=.052
        for y in(y0+g/2,ym-.030,ym+.030,y1-g/2): f("mont",y,(z0+z1)/2,g if abs(y-ym)>.1 else .056,z1-z0)
        for z in(z0+.052,z1-g/2): f("trav",ym,z,y1-y0,g)
        xv=xw-.080;v=s.L_(mesh("vetro_f",[(xv,y0,z0),(xv,y1,z0),(xv,y1,z1),(xv,y0,z1)],[(0,1,2,3)],vetro("vetro_f",(.93,.96,1),.03)));v.visible_shadow=False
        # gocce di pioggia: piccole ferme, medie allungate, rivoli che scendono
        r=np.random.default_rng(5);g_=goccia();VV,FF=[],[];n0=0;NS,NR=10,3
        def cal(y,z,a,el,al):
            nonlocal n0
            for i in range(NR):
                u=i/NR;ra=math.cos(u*math.pi/2)**.8;h=al*math.sin(u*math.pi/2)
                for j in range(NS): b=2*math.pi*j/NS;VV.append((-h,a*ra*math.cos(b)*(1-.18*max(0,math.sin(b))*(el>1.2)),a*ra*el*math.sin(b)))
                for q in range(NS): p_=VV[-NS+q];VV[-NS+q]=(p_[0],p_[1]+y,p_[2]+z)
            VV.append((-al,y,z))
            for i in range(NR-1):
                for j in range(NS): c=(j+1)%NS;FF.append((n0+i*NS+c,n0+i*NS+j,n0+(i+1)*NS+j,n0+(i+1)*NS+c))
            FF.extend((n0+(NR-1)*NS+(j+1)%NS,n0+(NR-1)*NS+j,n0+NR*NS) for j in range(NS));n0+=NR*NS+1
        for i in range(2100): a=min(.0042,.0009*math.exp(r.normal(.15,.60)));cal(r.uniform(y0+.05,y0+.80),z0+.07+.80*r.random()**1.15,a,1+r.random()*.5*(a>.0016),a*.55)
        for i in range(16):      # rivoli: colonnine di goccioline
            y=r.uniform(y0+.07,y0+.75);z=z0+r.uniform(.35,.85)
            while z>z0+.1: a=r.uniform(.0006,.0017);cal(y,z,a,r.uniform(1.2,2.4),a*.5);z-=a*r.uniform(3,8);y+=r.normal(0,.0009)
        o=s.L_(mesh("gocce_f",VV,FF,g_,liscio=True));o.location.x=xv-.0006;o.visible_shadow=False;s.sci=[]
        for i in range(9):
            q=sfera("gocciola",(0,0,0),1,g_,14);q.scale=(.0016,.0026,.0044);q.visible_shadow=False;s.L_(q);s.sci.append((q,xv-.0008,y0+.10+.068*i+r.uniform(-.02,.02),z0+r.uniform(.45,.80),r.uniform(.05,.13),r.uniform(0,6)))
        # tende di lino a pieghe
        te=tela("tenda_c",(.30,.285,.26),420,.95,.3)
        for ya,yb,n in((y0-.17,y0+.055,5),(.62,1.12,9)):
            V_=[];F_=[];N=n*14
            for i in range(N+1):
                u=i/N;y=ya+(yb-ya)*u;x=xw+.052+.026*math.sin(u*n*2*math.pi+.5*math.sin(u*9))
                for j,z in enumerate((.02,Z+.3,Z+.8,2.75)): V_.append((x+.006*math.sin(u*23+j*1.7),y+.010*math.sin(j*2.1+u*5),z))
            for i in range(N):
                for j in range(3): a=i*4+j;F_.append((a,a+4,a+5,a+1))
            s.L_(mesh("tenda",V_,F_,te,liscio=True))
        # citta' fuori fuoco: gia' disegnata a dischi, niente rumore
        m=bpy.data.materials.new("citta_f");m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");i=SC.img(t,TN+"/citta.png",None,True,"EXTEND");q=_mix(t,"MULTIPLY",1.,i.outputs[0],i.outputs[0]);t.links.new(q,e.inputs[0]);e.inputs[1].default_value=1;s.ecit=e.inputs[1];t.links.new(e.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE";k=s.L_(piano("citta",4.6,4.6,m));k.location=(-2.6,.75,Z+.42);k.visible_shadow=False;k.visible_diffuse=False
    def letto(s):
        """testiera imbottita, guanciale e piumone: solo un angolo, sfocato"""
        Z=ZC;ve=tela("velluto",(.045,.055,.080),700,.8,.25);co=tela("cotone",(.50,.49,.48),1100,.92,.2,.010);n=22;V_=[];F_=[];y0,y1=-2.1,-.375;K=(n-1)*0+17*12
        for i in range(K+1):
            y=y0+(y1-y0)*i/K;x=-.225+.030*abs(math.sin(math.pi*17*i/K))**.55
            for z,d in((.2,0),(Z+.50,0),(Z+.535,-.010),(Z+.545,-.035)): V_.append((x+d,y,z))
        for i in range(K):
            for j in range(3): a=i*4+j;F_.append((a,a+4,a+5,a+1))
        s.L_(mesh("testiera",V_,F_,ve,liscio=True));s.L_(SC.solido("materasso",2.0,1.7,.24,.06,.05,co,asse="z",c=(.80,-1.24,Z-.20)))
        def cuscino(n,c,l,w,h,rot):
            N=40;vs=[];fs=[]
            for sg in(1,-1):
                for i in range(N+1):
                    for j in range(N+1): u,v=2*i/N-1,2*j/N-1;k=max(0,(1-u**4)*(1-v**4))**.42;vs.append((u*w/2*(1-.05*v*v),v*l/2*(1-.06*u*u),sg*h/2*k*(1+.05*math.sin(u*7+v*3)+.04*math.sin(v*11))))
            M=(N+1)**2
            for b,f in((0,1),(M,-1)):
                for i in range(N):
                    for j in range(N): a=b+i*(N+1)+j;q=(a,a+N+1,a+N+2,a+1);fs.append(q if f>0 else q[::-1])
            o=mesh(n,vs,fs,co,liscio=True);o.location=c;o.rotation_euler=rot;s.L_(o)
        cuscino("guanciale",(.02,-.78,Z+.045),.72,.46,.17,(0,-.28,.05));cuscino("piumone",(1.0,-1.20,Z-.02),1.72,1.5,.20,(0,0,.02))
    def luci_(s):
        g=lambda x,y,z:tuple(Matrix.Rotation(RN,3,"Z")@Vector((x,y,z)));Z=ZC
        s.lu=dict(lampione=luce("lampione_c","SPOT",g(-2.15,1.25,Z+1.55),0,(1,.60,.28),.022,guarda=(0,.02,Z+.02),spot=40,blend=.5),notte=luce("notte_c","AREA",g(-.36,.40,Z+.78),0,(.42,.58,1),1.05,1.25,guarda=g(.6,-.05,Z+.05)),camera=luce("cam_c","AREA",g(1.3,.9,Z+1.5),0,(.40,.52,1),1.6,1.0,guarda=(0,0,Z)),muro=luce("rimb_c","AREA",(.16,0,Z+.05),0,(1,1,1),.28,.22,guarda=g(-.29,-.12,Z+.30)))
        for l in s.lu.values(): l.visible_camera=False
        for n in("camera","muro"): s.lu[n].visible_glossy=False
        s.lu["notte"].visible_glossy=False
    def muovi(s,t):
        for q,x,y,z,v,f in s.sci: d=v*(t-21)+.030*math.sin((t+f)*1.9)+.012*math.sin((t+f)*4.3);q.location=(x,y+.004*math.sin(d*40+f),z-max(-.03,d)*.62)
        return [q[0] for q in s.sci]
    def luci(s,t,tel=0.,col=(.7,.82,1)):
        fl=1+.02*math.sin(t*5.1)+.015*math.sin(t*8.3+1)
        for n,e in dict(lampione=120*fl,notte=3.2,camera=.9).items(): s.lu[n].data.energy=e
        s.ecit.default_value=2.4;s.schermo_luce("telefono",tel*1.15,col);m=s.lu["muro"].data;m.energy=.09*tel;m.color=col
