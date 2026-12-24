"""set_dehors.py · tavolino all'aperto di un caffe' sulla via di set_strada, appena piovuto (agente ESTERNI 1).
from set_dehors import *  →  S=reset();cicli(S,w,h,sp);D=Dehors(S)     D.cam · D.schermi{monitor,telefono} · D.muovi(t) -> oggetti mossi · D.luci(t,…)
Posizioni nel sistema del tavolino: src/volo_dehors.py (W = tavolino -> via). Marmo nero bagnato di gocce, portatile sottile, telefono sul sostegno, tazzina, lume, tenda a righe, file di lampadine, fioriere, tram."""
import set_scrivania as SC
from set_strada import *
from mondo import _mat,_mix
import volo_dehors as VD
from volo_dehors import XT,YT,ZT,FI,MC,MR,TC,TR_,MW,MH
W=lambda *q:tuple(float(x) for x in VD.W(q))
def _goccia():
    m,t,b=nodi("goccia");b.inputs["Base Color"].default_value=(1,1,1,1);b.inputs["Transmission Weight"].default_value=1;b.inputs["Roughness"].default_value=0;b.inputs["IOR"].default_value=1.33;b.inputs["Specular IOR Level"].default_value=.9;return m
def _marmo():
    """marmo nero venato, velo d'acqua: a chiazze specchia, altrove e' satinato"""
    m,t,b=nodi("marmo");P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];K=lambda op,*a,c=False:_mat(t,op,*a,cl_=c)
    w=rumore(t,4.2,3,.6,P);vm=t.nodes.new("ShaderNodeVectorMath");vm.operation="MULTIPLY_ADD";t.links.new(w.outputs[1],vm.inputs[0]);vm.inputs[1].default_value=(.24,.24,.24);t.links.new(P,vm.inputs[2])
    v=lambda sc,l:K("SUBTRACT",1.,K("DIVIDE",K("ABSOLUTE",K("SUBTRACT",rumore(t,sc,2,.5,vm.outputs[0]).outputs[0],.5)),l),c=True)
    k=K("ADD",K("POWER",v(2.6,.020),2.),K("MULTIPLY",K("POWER",v(6.3,.012),2.),.45),c=True);k=K("MULTIPLY",k,rampa(t,rumore(t,3.1,2,.5,P).outputs[0],[(.40,0.),(.62,1.)]).outputs[0]);nu=rampa(t,rumore(t,7,3,.6,vm.outputs[0]).outputs[0],[(.35,(.010,.010,.012)),(.75,(.030,.030,.034))]);t.links.new(_mix(t,"MIX",k,nu.outputs[0],(.42,.41,.40)),b.inputs["Base Color"])
    r=rampa(t,rumore(t,7.5,2,.5,P).outputs[0],[(.43,.012),(.53,.13)]);t.links.new(r.outputs[0],b.inputs["Roughness"]);b.inputs["Specular IOR Level"].default_value=.75;return m
class Dehors(SC.Scriv):
    def __init__(s,S,**k):
        s.S=S;s.V=Via(S,x0=-104,x1=48,strisce=None,auto_no=((XT-17,XT+7),),festa_no=((XT+4,60),),**k);s.cam=s.V.cam;s.cam.rotation_mode="QUATERNION"
        s.X,s.Z=XT,ZT;s.schermi={};s.pann={};s.mobili=[];s.mossi=[];s.materiali();s.m["ott"]=SC.metallo("ottone_t",(.62,.42,.20),.26,0);s.m["port"]=SC.metallo("port_scuro",(.055,.057,.063),.36)
        s.tavolino();s.portatile();s.telefonino();s.tazzina();s.lume();s.tenda();s.lampadine();s.intorno();s.tram_();s.neon();s.luci_tavolo();s.V.fine_materiali()
        for m in bpy.data.materials:
            if m.name.split(".")[0] in("lampadina","fiamma","tram_vetri","tram_faro","tram_cart","tl_p"): m.cycles.emission_sampling="NONE"
    # ---------------------------------------------------- tavolino e gocce
    def tavolino(s):
        o=SC.tornio("piano_t",[(0,-.022),(.394,-.022),(.4,-.019),(.4,-.004),(.3985,-.0012),(.3955,0),(.38,0),(.2,0),(0,0)],_marmo(),128,W(0,0,0));o.rotation_euler.z=FI
        SC.tornio("bordo_t",[(.399,-.026),(.4035,-.026),(.4042,-.024),(.4042,-.0055),(.4035,-.0038),(.399,-.0034)],s.m["ott"],128,W(0,0,0));B=Costr("piede_t");x,y=XT,YT;f=s.V.M.fer
        B.giro([(.0,ZT-.022),(.10,ZT-.023),(.10,ZT-.035),(.032,ZT-.06),(.028,ZT-.3),(.040,ZT-.36),(.028,ZT-.42),(.030,.24),(.05,.20)],f,24,(x,y,0));[B.tubo([(x,y,.23),(x+.16*math.cos(a),y+.16*math.sin(a),.21),(x+.29*math.cos(a),y+.29*math.sin(a),.162)],.018,f,8) for a in(.4,.4+2.094,.4+4.189)];B.fine()
        # gocce: calotte vere, fitte dove il tavolo e' scoperto, mai sotto gli oggetti
        r=np.random.default_rng(7);V_,F=[],[];n0=0;pos=np.zeros((0,3));NS,NR=14,4;tent=0
        def libera(x,y,g):
            if math.hypot(x,y)>.392-g: return False
            if -.200-g<x<.102+g and abs(y-MC[1])<.186+g: return False
            if math.hypot(x-.045,y+.275)<.070+g or math.hypot(x+.005,y-.292)<.060+g or math.hypot(x+.235,y+.215)<.040+g: return False
            return True
        while len(pos)<1500 and tent<40000:
            tent+=1;g=min(.0064,.0011*math.exp(r.normal(.35,.62)));a=r.random()*2*math.pi;q=math.sqrt(r.random())*.39;x,y=q*math.cos(a),q*math.sin(a)
            if not libera(x,y,g*1.2) or (len(pos) and np.min(np.hypot(pos[:,0]-x,pos[:,1]-y)-pos[:,2])<g*1.12): continue
            pos=np.vstack([pos,(x,y,g)]);el,rz,al=1+r.random()*.35*(g>.0018),r.random()*math.pi,g*(.62 if g<.0015 else .42);f1,f2=r.random(2)*6.28
            for i in range(NR):
                u=i/NR;ra=math.cos(u*math.pi/2)**.75;z=al*math.sin(u*math.pi/2)
                for j in range(NS): b=2*math.pi*j/NS;k=g*ra*(1+(.09*math.sin(2*b+f1)+.06*math.sin(3*b+f2))*(g>.0016));px_,py_=k*math.cos(b)*el,k*math.sin(b);V_.append((x+px_*math.cos(rz)-py_*math.sin(rz),y+px_*math.sin(rz)+py_*math.cos(rz),z+.00004))
            V_.append((x,y,al))
            for i in range(NR-1):
                for j in range(NS): c=(j+1)%NS;F.append((n0+i*NS+j,n0+i*NS+c,n0+(i+1)*NS+c,n0+(i+1)*NS+j))
            F+=[(n0+(NR-1)*NS+j,n0+(NR-1)*NS+(j+1)%NS,n0+NR*NS) for j in range(NS)];n0+=NR*NS+1
        o=mesh("gocce",V_,F,_goccia(),liscio=True);o.location=W(0,0,0);o.rotation_euler.z=FI;o.visible_shadow=False;print("gocce",len(pos),flush=True)
    # ---------------------------------------------------- portatile
    def portatile(s):
        m=s.m;P=vuoto("P_port",W(*MC),(0,MR[1],FI));c=-.0050;sol=SC.solido
        sol("pcop",MW+.012,MH+.0275,.0042,.0095,.0009,m["port"],.0016,c=(-.0030,0,c),P=P,seg=10);sol("pvet",MW+.0095,MH+.0250,.0009,.0085,.0003,m["lucido"],c=(-.0004,0,c),P=P,seg=10)
        a=figlio(piano("pschermo",MW,MH,schermo("sc_port",f"{V}/cat/stock.jpg",1.45),.0055),P);a.location.x=.0008;s.schermi["monitor"]=a;s.luce_schermo("monitor",P,MW,MH,.0008);figlio(sfera("pcam",(.0003,0,MH/2+.0042),.0011,m["nero"],10),P)
        # base: cerniera al bordo basso del coperchio
        hz=-(MH/2+.0145);hx=MC[0]+(-hz)*math.sin(-MR[1]);B=vuoto("B_port",W(0,0,0),(0,0,FI));L=.243;x0=hx-.004;cx=x0+L/2;y=MC[1]
        sol("pbase",L,MW+.012,.0108,.0095,.0011,m["port"],.0032,asse="z",c=(cx,y,.0076),P=B,seg=10);[sol("ppied",.012,.10,.002,.004,.0005,m["gomma"],asse="z",c=(cx+a_,y+b_,.0011),P=B) for a_ in(-.105,.105) for b_ in(-.10,.10)]
        h=figlio(cil("pcern",(hx+.0010,y,.0132),.0046,.285,m["nero"],20),B);h.rotation_euler.x=math.pi/2
        ZB=.0130;kx=x0+.074;sol("ppozz",.0935,.2885,.0005,.0045,.0001,m["nero"],asse="z",c=(kx,y,ZB+.00005),P=B);s.m_tl=SC.sfuma("tl_p",[(.10,.30,1),(.16,.34,1),(.42,.24,1)],.45,1,YT-.14,YT+.14);figlio(box("tl_p",(kx,y,ZB+.0004),(.0900,.2850,.0001),s.m_tl),B)
        VV,FF,NN,UV=[],[],[],[];n0=0;K=.806
        for a_,ky,x,w in SC.tasti():
            d,w_=.0235-.0032,w-.0029;L_=[(d,w_,.0024,0,0,1),(d,w_,.0024,.0042,.12,1),(d-.0006,w_-.0006,.0022,.0050,.7,.7),(d-.0016,w_-.0016,.0020,.0052,1,.05),(d*.5,w_-.0031-d*.4,.002,.0051,1,0)];v,f,n,_=SC.anelli(L_,3,(False,True));v=v+np.array([x,ky,0]);UV.append(np.stack([v[:,1]/.36+.5,.5-v[:,0]/.132],1));VV.append(v*np.array([K,K,.34])+np.array([kx,y,ZB+.0005]));NN.append(n);FF+=[tuple(i+n0 for i in q) for q in f];n0+=len(v)
        kt,t,bs=nodi("tasto_p");bs.inputs["Base Color"].default_value=(.014,.015,.017,1);bs.inputs["Roughness"].default_value=.55;bs.inputs["Specular IOR Level"].default_value=.22;le=SC.img(t,"tasti.png",t.nodes.new("ShaderNodeTexCoord").outputs["UV"],True,"CLIP");t.links.new(_mix(t,"MIX",le.outputs[0],(0,0,0),(.62,.76,1)),bs.inputs["Emission Color"]);bs.inputs["Emission Strength"].default_value=1.1;kt.cycles.emission_sampling="NONE";s.m_leg=kt;figlio(SC.corpo("tasti_p",np.concatenate(VV),FF,np.concatenate(NN),kt,"z",uv=np.concatenate(UV)),B)
        sol("ppad0",.0800,.1300,.0004,.0060,.0001,m["nero"],asse="z",c=(x0+.1795,y,ZB),P=B);sol("ppad",.0790,.1290,.0005,.0056,.0002,m["port"],asse="z",c=(x0+.1795,y,ZB+.00005),P=B);s.x_base=(x0,x0+L)
    def telefonino(s):
        al=s.m["alu"];s.m["alu"]=SC.metallo("sostegno",(.20,.205,.22),.30);s.telefono("tel",W(*TC),(0,TR_[1],FI+TR_[2]));s.schermi["telefono"]=s.schermi.pop("tel");s.pann["telefono"]=s.pann.pop("tel");s.m["alu"]=al
    def tazzina(s):
        c=W(-.005,.292,0);cer=mat("cer_t",(.62,.60,.56),.16,0,.7);SC.tornio("piatt_t",[(0,.0030),(.026,.0030),(.029,.0015),(.031,.0018),(.045,.0060),(.0585,.0110),(.0592,.0118),(.0585,.0125),(.046,.0082),(.032,.0050),(.026,.0048),(0,.0048)],cer,72,c)
        s.TZ=c;z=.0045;SC.tornio("tazz_t",[(0,z),(.0165,z),(.0180,z+.0010),(.0215,z+.0065),(.0275,z+.018),(.0305,z+.034),(.0313,z+.0500),(.0309,z+.0514),(.0300,z+.0506),(.0288,z+.034),(.0258,z+.019),(.0195,z+.0080),(0,z+.0060)],cer,72,c)
        SC.tornio("caffe_t",[(.0298,z+.0432),(.0285,z+.0422),(.024,z+.0420),(0,z+.0420)][::-1],mat("caffe_c",(.20,.085,.025),.20),48,c)
        q=lambda x,y,h:W(-.005+x,.292+y,h);tubo("man_t",SC.curva([q(.006,.0280,.046),q(.009,.040,.0485),q(.011,.0475,.041),q(.010,.0440,.030),q(.007,.0285,.022)],26),.0033,cer)
        tubo("cucch",SC.curva([q(.050,-.022,.0135),q(.045,.004,.0115),q(.036,.026,.0105),q(.030,.038,.0108)],24),.0013,s.m["alu"]);p_=sfera("cucch_p",q(.027,.0435,.0106),1,s.m["alu"],24);p_.scale=(.0125,.0082,.0022);p_.rotation_euler.z=FI+2.0
        SC.Scriv.aria(s);no={o.name for o in s.pol};no|={o.name for o in bpy.data.objects if o.name.split(".")[0] in("po","po0")};[bpy.data.objects.remove(bpy.data.objects[n],do_unlink=True) for n in no];s.pol=[];s.mobili=[]
        for o in bpy.data.objects:
            if o.name.startswith("vapore"): o.scale=(.62,.62,.62);o.location.z=c[2]+.115;o.rotation_euler.z+=FI
    def lume(s):
        c=W(-.235,-.215,0);g=vetro("vetro_l",(1,.93,.84),.05);SC.tornio("lume_v",[(0,.0),(.029,.0),(.0325,.004),(.0345,.030),(.0350,.072),(.0344,.0725),(.0330,.071),(.0322,.030),(.0300,.007),(0,.006)],g,48,c).visible_shadow=False;SC.tornio("lume_c",[(0,.0065),(.0295,.0075),(.0310,.034),(.0290,.0345),(.010,.0325),(0,.0322)],mat("cera",(.75,.55,.34),.5,em=(1,.42,.12),es=.55),32,c)
        s.m_fia=emis("fiamma",(1,.52,.17),42);f=s.fia=sfera("fiamma",(c[0],c[1],c[2]+.046),1,s.m_fia,16);f.scale=(.0036,.0036,.0105);s.l_fia=luce("l_fiamma","POINT",(c[0],c[1],c[2]+.055),.5,(1,.50,.20),.012);s.l_fia.visible_camera=False
    # ---------------------------------------------------- tenda del locale e lampadine
    def tenda(s):
        a=mat("tenda_s1",(.020,.040,.085),.85);b=mat("tenda_s2",(.56,.52,.45),.85);B=Costr("tenda_l");x0,n,p_=XT-3.5,20,.29;ya,za,yb,zb=10.97,3.10,8.02,2.47;ns=6
        for i in range(n):
            m=(a,b)[i%2];xa,xb=x0+i*p_,x0+(i+1)*p_
            for j in range(ns): u,v=j/ns,(j+1)/ns;f=lambda q:(ya+(yb-ya)*q,za+(zb-za)*q-.10*math.sin(q*math.pi));(y0,z0),(y1,z1)=f(u),f(v);B.quad((xa,y1,z1),(xb,y1,z1),(xb,y0,z0),(xa,y0,z0),m)
            q=[(xb,yb,zb),(xa,yb,zb),(xa,yb,zb-.15)]+[(xa+p_/2-p_/2*math.cos(math.pi*k/9),yb-.004,zb-.15-.075*math.sin(math.pi*k/9)) for k in range(1,9)]+[(xb,yb,zb-.15)];B.facce(q,[tuple(range(len(q)))],m)
        f=s.V.M.fer;B.cil((x0-.02,yb+.02,zb+.015),(x0+n*p_+.02,yb+.02,zb+.015),.018,f,8);[B.cil((x,ya,2.50),(x,yb+.03,zb),.014,f,8) for x in(x0+.05,x0+n*p_/2,x0+n*p_-.05)];B.fine()
    def lampadine(s):
        ml=s.m_lamp=emis("lampadina",(1,.62,.28),30);v=s.V.M.fer;B=Costr("fili");me=sfera("lampadina0",(0,0,-50),.021,ml,14);me.hide_render=True;s.bulbi=[]
        def fila(a,b,sag,passo):
            L=math.dist(a,b);n=max(2,round(L/passo));P=[(a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n,a[2]+(b[2]-a[2])*i/n-4*sag*(i/n)*(1-i/n)) for i in range(n+1)];B.tubo(P,.0042,v,5)
            for q in P[1:-1]: B.cil((q[0],q[1],q[2]),(q[0],q[1],q[2]-.045),.011,v,8);o=inst(me,(q[0],q[1],q[2]-.062),n="lampadina");o.hide_render=False;o.scale=(1,1,1.2);o.visible_shadow=False;s.bulbi.append(o)
        yk=7.62;pa=[XT-14.6,XT-11.2,XT-7.8,XT-4.4,XT-1.0+.1-1.6,XT+2.6]
        for x in pa: B.cil((x,yk,.15),(x,yk,2.62),.020,v,10);B.giro([(.0,.16),(.12,.16),(.12,.19),(.03,.21)],v,18,(x,yk,0))
        for a,b in zip(pa,pa[1:]): fila((a,yk,2.60),(b,yk,2.60),.34,.30)
        for i,x in enumerate((XT-7.8,XT-4.4,XT-2.5)): fila((x,yk,2.60),(x-1.4+.5*i,10.9,3.35),.26,.32)
        B.fine()
    def intorno(s):
        """altri tavolini con sedie e lume, fioriere: servono sfocati"""
        M=s.V.M;f=M.fer;r=random.Random(5);pia=mat("marmo_f",(.030,.030,.034),.08);le=mat("listello",(.16,.075,.030),.42,0,.3)
        B=Costr("sedia")
        for x,y in((-.19,-.19),(-.19,.19),(.19,-.19),(.19,.19)): B.cil((x*1.1,y*1.05,0),(x,y,.45),.011,f,8)
        for i in range(6): B.box((-.18+i*.072,0,.462),(.060,.42,.016),le)
        for y in(-.19,.19): B.tubo([(-.19,y,.45),(-.235,y,.70),(-.265,y,.88)],.011,f,8)
        for z,x in((.66,-.232),(.76,-.248),(.86,-.262)): B.box((x,0,z),(.014,.42,.062),le)
        se=B.fine(agg=False);B=Costr("tavolo_f");B.giro([(.0,.72),(.33,.72),(.335,.725),(.335,.742),(.33,.745),(0,.745)],pia,40);B.cil((0,0,.02),(0,0,.72),.026,f,12);B.giro([(0,.03),(.20,.022),(.21,0)],f,24);tv=B.fine(agg=False);B=Costr("lume_f");B.giro([(.030,0),(.034,.07)],mat("vetro_f",(.8,.35,.10),.2,em=(1,.42,.12),es=3.2),16);lu=B.fine(agg=False);B=Costr("cop_f");B.giro([(0,.004),(.05,.006),(.055,.012)],M.cor,20);B.giro([(0,.01),(.02,.01),(.03,.055)],M.cor,16);cp_=B.fine(agg=False)
        for x,y,rz in((XT-2.75,9.85,.3),(XT-4.9,8.85,1.1),(XT-7.2,9.9,.7),(XT-9.6,8.8,2.)):
            inst(tv,(x,y,.15),rz);inst(lu,(x+.08,y-.05,.895));inst(cp_,(x-.14,y+.10,.895));[inst(se,(x-.58*math.cos(a),y-.58*math.sin(a),.15),a+r.uniform(-.2,.2)) for a in(rz,rz+math.pi)]
        a=FI+.15;x,y=W(-.78,-.12,0)[:2];inst(se,(x,y,.15),a)
        gr=mat("terra",(.02,.013,.008),.9);fo,t,b=nodi("foglie_s");b.inputs["Roughness"].default_value=.32;t.links.new(rampa(t,t.nodes.new("ShaderNodeNewGeometry").outputs["Random Per Island"],[(0,(.010,.035,.012)),(1,(.045,.10,.030))]).outputs[0],b.inputs["Base Color"])
        B=Costr("fioriera");B.box((0,0,.25),(1.10,.32,.50),f);B.box((0,0,.49),(1.04,.27,.04),gr);vs,fs=[],[]
        for i in range(1500):
            c=Vector((r.uniform(-.52,.52),r.uniform(-.17,.17),.52+.30*r.random()**.7));d=Vector((r.gauss(0,1),r.gauss(0,1),r.gauss(.4,1))).normalized();u=d.orthogonal().normalized();w_=d.cross(u);k=.022*r.uniform(.7,1.3);n=len(vs);vs+=[tuple(c+u*k*1.5),tuple(c+w_*k*.7),tuple(c-u*k*1.5),tuple(c-w_*k*.7)];fs.append((n,n+1,n+2,n+3))
        B.facce(vs,fs,fo);fi_=B.fine(agg=False);[inst(fi_,(x,7.66,.15),r.uniform(-.02,.02)) for x in(XT-3.45,XT-9.5,XT-12.8,XT+2.0)]
    # ---------------------------------------------------- tram
    def tram_(s):
        """vettura storica inventata, crema e verde scuro: muso +X, origine al centro della vettura sull'asfalto"""
        P=s.tram=vuoto("tram",(0,-1.55,0));L=13.6;w=1.16;B=Costr("tram_c");cr=mat("tram_crema",(.40,.27,.09),.22,0,.8);ve=mat("tram_verde",(.020,.060,.035),.22,0,.8);te=mat("tram_tetto",(.10,.10,.10),.5);ne=s.V.M.fer
        gl=s.m_tv=emis("tram_vetri",(1,.70,.38),1.15);om=mat("tram_ombra",(.020,.014,.010),.8)
        prof_=lambda x:w*(1-.42*max(0,(abs(x)-(L/2-1.7))/1.7)**2.2);xs=np.r_[np.linspace(-L/2,-L/2+1.7,7),np.linspace(-L/2+2.4,L/2-2.4,8),np.linspace(L/2-1.7,L/2,7)]
        fasce=[(.32,.95,ve),(.95,1.42,cr),(1.42,2.42,None),(2.42,2.72,cr)]
        for x,x2 in zip(xs,xs[1:]):
            for sg in(-1,1):
                a,b=prof_(x)*sg,prof_(x2)*sg;Q=lambda z0,z1,m,e=0.:B.quad((x+e,a,z0),(x2-e,b,z0),(x2-e,b,z1),(x+e,a,z1),m,[(0,0),(1,0),(1,1),(0,1)])
                for z0,z1,m in fasce:
                    if m: Q(z0,z1,m)
                    else: Q(z0,z1,cr);sc=1.004;B.quad((x+.13,a*sc,z0+.05),(x2-.13,b*sc,z0+.05),(x2-.13,b*sc,z1-.05),(x+.13,a*sc,z1-.05),gl)
                B.quad((x,a*1.006,.93),(x2,b*1.006,.93),(x2,b*1.006,.965),(x,a*1.006,.965),s.m["ott"])
            a,b=prof_(x),prof_(x2);B.quad((x,-a,2.72),(x2,-b,2.72),(x2,-b*.72,3.06),(x,-a*.72,3.06),te);B.quad((x,a,2.72),(x2,b,2.72),(x2,b*.72,3.06),(x,a*.72,3.06),te);B.quad((x,-a*.72,3.06),(x2,-b*.72,3.06),(x2,b*.72,3.06),(x,a*.72,3.06),te)
        r=random.Random(2)
        for i in range(15):   # chi viaggia: teste e spalle contro i finestrini
            x=r.uniform(-L/2+1.5,L/2-1.6)
            for sg in(-1,1): y=(w*1.006+.002)*sg;h=r.uniform(1.78,2.0);n=16;v=[(x+.10*math.cos(6.283*k/n),y,h+.13*math.sin(6.283*k/n)) for k in range(n)];B.facce(v,[tuple(range(n))],om);B.box((x,y,1.56),(.42,.002,.28),om)
        for q in(-1,1):
            x=q*L/2;b=prof_(L/2);B.box((x,0,1.18),(.06,2*b,1.74 if 0 else .50),cr);B.box((x,0,.63),(.10,2*b,.64),ve);B.box((x,0,1.92),(.03,2*b*.97,1.0),cr);B.box((x+q*.02,0,1.92),(.012,2*b*.86,.86),gl);B.box((x+q*.028,0,1.92),(.012,.05,.9),cr);B.box((x,0,2.75),(.10,2*b*.95,.70),te);B.box((x+q*.055,0,2.72),(.02,.92,.24),emis("tram_cart",(1,.70,.30),5));B.box((x+q*.05,0,.45),(.12,1.7,.20),ne)
        B.box((0,0,.30),(L-3,2.0,.36),ne)
        for x in(-4.4,-3.0,3.0,4.4): B.giro([(0,-1.0),(.33,-1.0),(.33,-.86),(.30,-.85),(.30,.85),(.33,.86),(.33,1.0),(0,1.0)],ne,24,(x,0,.33),"y")
        B.box((-.6,0,3.16),(3.6,1.1,.2),te);B.tubo([(-1.2,0,3.2),(-.1,0,4.6),(-1.0,0,6.05)],.028,ne,6);B.box((-1.0,0,6.07),(.10,1.5,.05),ne);figlio(B.fine(),P)
        s.m_fa=emis("tram_faro",(1,.86,.62),55)
        for y in(-.48,.48): o=figlio(sfera("tram_f",(L/2+.05,y,1.06),.095,s.m_fa,18),P);o.scale=(.5,1,1)
        s.lt=[];l=luce("tram_l","AREA",(0,1.35,1.95),0,(1,.72,.42),11.5,.9);l.rotation_euler=(math.radians(62),0,0);figlio(l,P);s.lt.append((l,190));l=luce("tram_s","SPOT",(L/2+.3,0,1.1),0,(1,.86,.62),.12,spot=64,blend=.8);l.rotation_mode="XYZ";l.rotation_euler=(0,-math.radians(80),0);figlio(l,P);s.lt.append((l,900))
        for l,_ in s.lt: l.visible_camera=False
        s.lt[0][0].visible_glossy=False;s.m_fas=fascio(P,[(L/2+.1,y,1.06) for y in(-.48,.48)],9.,(1,.88,.66),.35,1.3);s.LT=L
    def neon(s):
        """insegne al neon dall'altra parte della via, fuori fuoco: il blu e il viola di Jarvis"""
        f=s.V.M.fer;bl=emis("neon_b",(.10,.36,1),17);vi=emis("neon_v",(.50,.16,1),13);gh=emis("neon_g",(.62,.82,1),8)
        for m in(bl,vi,gh): m.cycles.emission_sampling="NONE"
        for x,z,h,m in((XT-13.2,4.9,3.4,bl),(XT-19.5,5.4,4.2,vi),(XT-31.,5.8,4.6,bl),(XT-8.0,5.2,2.8,vi)): box("neon_p",(x,-10.35,z),(.20,.80,h),f,.03);[box("neon_t",(x+a,-10.35+b,z),(.03,.055,h-.3),m) for a in(-.13,.13) for b in(-.25,.25)]
        box("neon_c",(XT-15.6,-10.80,3.62),(3.6,.05,.10),gh);box("neon_c",(XT-25.,-10.80,3.62),(4.2,.05,.10),bl)
        for x,c in((XT-13.2,(.12,.38,1)),(XT-19.5,(.46,.20,1))): l=luce("neon_l","AREA",(x,-10.0,4.2),240,c,.8,2.8,guarda=(x+1.5,-4.5,0));l.visible_camera=l.visible_glossy=False
    def luci_tavolo(s):
        """luce calda delle lampadine dalla tenda, controluce freddo della via (stacca i bordi e accende le gocce), un'insegna viola di lato"""
        g=lambda *q:W(*q);s.lu=dict(calda=luce("tv_calda","AREA",g(-.55,.75,1.25),0,(1,.66,.36),1.1,.35,guarda=g(0,.05,0)),fredda=luce("tv_fredda","AREA",g(-1.5,-.95,.95),0,(.40,.58,1),1.2,.30,guarda=g(0,0,.02)),viola=luce("tv_viola","AREA",g(-.5,-1.5,.65),0,(.46,.24,1),.8,.22,guarda=g(0,-.05,.03)),viso=luce("tv_viso","AREA",g(1.1,.35,1.15),0,(1,.80,.60),.9,.5,guarda=g(0,0,.05)),sopra=luce("tv_tenda","AREA",(XT-.6,9.2,1.9),0,(1,.66,.36),4.0,1.2,guarda=(XT-.6,9.4,3.0)))
        for l in s.lu.values(): l.visible_camera=False
    def muovi(s,t):
        s.tram.location.x=VD.tram(t)-s.LT/2
        for mp,fo,i in s.m_vap: mp.inputs["Location"].default_value=(.10*math.sin(t*.7+i),-t*(.42+.10*i),i*3.1+t*.06)
        q=math.sin(t*9.1)+.6*math.sin(t*14.7+1);s.fia.scale=(.0036,.0036,.0105*(1+.07*q));s.q=1+.07*q;return [s.tram]
    def luci(s,t,monitor=(.5,(.42,.60,1)),telefono=(.5,(.42,.60,1)),**k):
        k={**dict(palazzi=.78,lampioni=.85),**k};s.V.livelli(**k);L=s.lu
        for n,e in dict(calda=5,fredda=17,viola=8,viso=.7,sopra=15).items(): L[n].data.energy=e
        s.l_fia.data.energy=.55*s.q;forza(s.m_fia,42*s.q)
        for l,e in s.lt: l.data.energy=e
        s.schermo_luce("telefono",*telefono);s.schermo_luce("monitor",monitor[0]*.24,monitor[1])
