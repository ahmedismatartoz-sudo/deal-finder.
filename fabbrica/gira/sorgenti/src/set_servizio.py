"""set_servizio.py · s07 · servizio fotografico vero in strada: Classe G ferma sulla via bagnata (set_strada), due softbox su stativo, telefono su treppiede che la inquadra, portatile aperto su due bauli da attrezzatura.
from set_servizio import *  →  S=reset();cicli(S,w,h,sp);D=Servizio(S)     D.cam · D.schermi{telefono,monitor} · D.muovi(t) · D.luci(t,…)
Posizioni nel sistema del set: src/volo_notte.py (W = set -> via)."""
import os,sys;_Q=os.path.dirname(os.path.abspath(__file__));sys.path[:0]=[] if _Q in sys.path else [_Q]
import set_dehors as SD
from set_dehors import *
from set_auto import classe_g
import volo_notte as VN
from volo_notte import CAR,T7,ZB
FS=VN.FI;WS=lambda *q:tuple(float(x) for x in VN.W(q))
class Servizio(SD.Dehors):
    def __init__(s,S,foto=False,**k):
        s.S=S;s.V=Via(S,x0=-104,x1=30,strisce=None,auto_no=((CAR[0]-9,CAR[0]+13),),festa_no=((CAR[0]-3,60),),lampioni_no=((-3,3),),luci=(-40,14),**k);s.cam=s.V.cam;s.cam.rotation_mode="QUATERNION";s.X,s.Z=VN.O[0],ZB;s.schermi={};s.pann={};s.mobili=[];s.mossi=[];s.materiali();s.m["port"]=SC.metallo("port_scuro",(.055,.057,.063),.36);s.m["ott"]=SC.metallo("ottone_t",(.62,.42,.20),.26,0)
        s.auto_();s.softbox();s.vicini=set(bpy.data.objects)
        SD.W,SD.MC,SD.MR,SD.FI,SD.YT=WS,(VN.MC[0],VN.MC[1],VN.MC[2]-ZB),VN.MR,FS,VN.W(VN.MC)[1]
        SD.W=lambda x,y,z:WS(x,y,z+ZB);s.portatile();SD.W=W
        s.treppiede();s.baule();s.luci_set();s.vicini=[o for o in bpy.data.objects if o not in s.vicini];s.neon_();s.V.fine_materiali();S.cycles.adaptive_threshold=.09;S.cycles.use_light_tree=False
        if foto: [setattr(o,"hide_render",True) for o in list(s.vicini)+[x for x in bpy.data.objects if x.name.startswith(('sb_','stativo'))] if o.type!="LIGHT"]
    def neon_(s):
        """insegne sfocate in fondo, dalla parte del portatile e dietro l'auto"""
        f=s.V.M.fer;bl=emis("neon_b",(.10,.36,1),15);vi=emis("neon_v",(.50,.16,1),11)
        for m in(bl,vi): m.cycles.emission_sampling="NONE"
        for x,y,z,h,m in((-11.5,10.3,4.9,3.2,bl),(-24.,10.3,5.4,4.0,vi),(-30.,-10.3,5.6,4.4,bl),(-17.,-10.3,5.2,3.0,vi)): box("neon_p",(x,y,z),(.20,.80,h),f,.03);[box("neon_t",(x+a,y+b,z),(.03,.055,h-.3),m) for a in(-.13,.13) for b in(-.25,.25)]
    def auto_(s):
        s.P,s.D=classe_g();s.P.location=(CAR[0],CAR[1],0);s.P.rotation_euler.z=CAR[2];s.D["sterza"](-.30);[setattr(q.rotation_euler,"y",a) for q,a in zip(s.D["ruote"],(.4,1.0,.8,.2))]      # stessa posa di g1.jpg
        # acqua che la macchina ha portato: strisce bagnate gia' nell'asfalto, un cono e il nastro a terra per la posizione
        B=Costr("nastro");m=mat("nastro_c",(.62,.60,.10),.5)
        for x,y in((2.75,1.05),(2.75,-1.05)): p=Vector((CAR[0],CAR[1],0))+Matrix.Rotation(CAR[2],3,"Z")@Vector((x,y,.005));B.box(p,(.30,.05,.002),m);B.box(p,(.05,.30,.0025),m)
        B.fine()
    def softbox(s):
        """due softbox rettangolari 90×120 con telo bianco rientrato, stecche, testa del flash, stativo con sacchetto di sabbia e cavo"""
        f=s.V.M.fer;ne=mat("telo_nero",(.012,.012,.013),.75);s.pan=emis("diffusore",(1,.95,.88),0);s.pan.cycles.emission_sampling="NONE";s.lp=[];C=Vector((CAR[0],CAR[1],.95));sab=mat("sabbia_s",(.16,.045,.012),.8)
        for lx,ly,z,W_ in((-5.55,-2.30,2.25,1.),(-5.95,3.05,2.40,.62)):
            x,y,_=WS(lx,ly,0);d=C-Vector((x,y,z));P=vuoto("sb",(x,y,z),(0,math.atan2(-d.z,math.hypot(d.x,d.y)),math.atan2(d.y,d.x)));l,h=1.20,.90
            figlio(piano("sb_dif",l-.05,h-.05,s.pan,.02),P).location.x=-.035
            v=[(0,a*l/2,b*h/2) for a,b in((-1,-1),(1,-1),(1,1),(-1,1))]+[(-.46,a*.10,b*.10) for a,b in((-1,-1),(1,-1),(1,1),(-1,1))];figlio(mesh("sb_telo",v,[(i,(i+1)%4,4+(i+1)%4,4+i) for i in range(4)]+[(4,5,6,7)],ne),P)
            for i in range(4): figlio(tubo("sb_st",[v[i],v[i+4]],.006,f),P);figlio(tubo("sb_bo",[v[i],v[(i+1)%4]],.008,ne),P)
            t_=figlio(cil("sb_testa",(-.62,0,0),.065,.34,ne,28),P);t_.rotation_euler.y=math.pi/2;figlio(box("sb_man",(-.60,0,-.10),(.05,.04,.12),f,.006),P)
            L_=luce("sb_l","AREA",(.03,0,0),0,(1,.93,.84),l,h,guarda=(5,0,0));figlio(L_,P);L_.rotation_mode="XYZ";L_.rotation_euler=(0,-math.pi/2,0);L_.data.size,L_.data.size_y=h,l;L_.data.spread=math.radians(130);L_.visible_camera=L_.visible_glossy=False;s.lp.append((L_,W_))
            B=Costr("stativo");b=P.location+Matrix.Rotation(P.rotation_euler.z,3,"Z")@Vector((-.58,0,-.12));b=Vector((b.x,b.y,b.z));B.cil((b.x,b.y,.25),(b.x,b.y,1.15),.017,f,12);B.cil((b.x,b.y,1.1),(b.x,b.y,b.z),.012,f,12);[B.cil((b.x,b.y,.72),(b.x+.52*math.cos(a),b.y+.52*math.sin(a),.02),.010,f,8) for a in(.4,.4+2.094,.4+4.189)];[B.cil((b.x,b.y,zz),(b.x,b.y,zz+.05),.024,f,12) for zz in(.70,1.12)]
            a=.4+2.094;B.box((b.x+.24*math.cos(a),b.y+.24*math.sin(a),.30),(.13,.30,.17),sab);B.fine();r=[(b.x-.02,b.y,b.z-.1),(b.x-.05,b.y+.03,1.2),(b.x-.03,b.y+.02,.4),(b.x+.1,b.y-.3,.012),(b.x+.9,b.y-.7,.012),(b.x+2.2,b.y-.5,.012)];tubo("sb_cavo",SC.curva(r,40),.0055,ne)
    def treppiede(s):
        """telefono in verticale nella morsa, testa a sfera, colonna e tre gambe in carbonio"""
        prima=set(bpy.data.objects);P=s.telefono("tel",WS(*T7[0]),(0,T7[1][1],FS));s.schermi["telefono"]=s.schermi.pop("tel");s.pann["telefono"]=s.pann.pop("tel")
        for o in list(bpy.data.objects):
            if o not in prima and o.name.split(".")[0] in("dock","tbraccio","G_tel"): bpy.data.objects.remove(o,do_unlink=True)
        m=s.m;g=m["gomma"];ne=mat("nero_m",(.016,.016,.017),.38,0,.2);sol=SC.solido;z0=-.022
        sol("mo_p",.046,.066,.010,.005,.002,ne,c=(-.0145,0,z0),P=P);sol("mo_b",.096,.018,.007,.004,.002,ne,c=(-.0150,0,z0),P=P)
        for q in(-1,1): sol("mo_g",.0085,.052,.0185,.0035,.0022,ne,c=(-.0055,q*.0425,z0),P=P);sol("mo_r",.0020,.046,.0100,.0008,.0005,g,c=(-.0043,q*.0379,z0),P=P)
        figlio(cil("mo_v",(-.030,0,z0),.0125,.022,ne,28),P).rotation_euler.y=math.pi/2
        x,y,z=T7[0];p0=Vector((x-.022,y,z+z0-.034));B=Costr("trep");ca=mat("carbonio",(.020,.021,.023),.30,.2,.6);al=SC.metallo("anod",(.30,.31,.33),.28);w=lambda v:Vector(WS(*v));zt=p0.z
        c=(p0.x,p0.y);B.cil(w((*c,zt-.012)),w((*c,zt+.010)),.019,ne,28);sfera("tr_sf",WS(*c,zt-.026),.0165,al,28);B.cil(w((*c,zt-.080)),w((*c,zt-.028)),.022,ne,28);k=cil("tr_po",WS(c[0]+.004,c[1]+.031,zt-.052),.0095,.022,al,20);k.rotation_euler=(math.pi/2,0,FS)
        B.cil(w((*c,zt-.40)),w((*c,zt-.080)),.0135,ca,24);B.cil(w((*c,zt-.345)),w((*c,zt-.295)),.031,ne,28);zs=zt-.32
        for a in(math.radians(150),math.radians(270),math.radians(30)):
            u=Vector((math.cos(a),math.sin(a),0));A_=Vector((c[0],c[1],zs))+u*.030;E=Vector((c[0],c[1],.012))+u*.43;d=E-A_
            for (f0,f1,r) in((0,.36,.0140),(.36,.70,.0112),(.70,1,.0086)): B.cil(w(A_+d*f0),w(A_+d*f1),r,ca,18)
            for f0 in(.35,.69): B.cil(w(A_+d*(f0-.016)),w(A_+d*(f0+.016)),.0175-.003*(f0>.5),ne,18)
            sfera("tr_pi",WS(*E),.013,g,16)
        B.fine()
    def baule(s):
        """due bauli da attrezzatura impilati: laminato nero, profili d'alluminio, angolari a sfera, chiusure a farfalla incassate, ruote; sopra un panno in microfibra, il cavo e un disco esterno"""
        lam,t,b=nodi("laminato");b.inputs["Base Color"].default_value=(.018,.019,.021,1);P_=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];f=rumore(t,300,2,.6,P_);g=rumore(t,6,3,.7,P_);t.links.new(rampa(t,g.outputs[0],[(.40,.30),(.72,.55)]).outputs[0],b.inputs["Roughness"]);bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.5;bu.inputs["Distance"].default_value=.0006;t.links.new(f.outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"])
        al=SC.metallo("prof_al",(.52,.53,.55),.30);cr=SC.metallo("zincato",(.60,.60,.61),.24);ne=s.m["gomma"];cx,cy=-.085,.56;L,D_=.80,.56;P=vuoto("bauli",WS(cx,cy,0),(0,0,FS));z=.115;sol=SC.solido
        for H in(ZB-.115-.400-.004,.400):
            c=z+H/2;figlio(box("ba_c",(0,0,c),(D_-.006,L-.006,H-.006),lam),P)
            for a in(-1,1):
                for b_ in(-1,1): sol("ba_v",.030,.030,H-.03,.004,.002,al,asse="z",c=(a*(D_/2-.013),b_*(L/2-.013),c),P=P,seg=3,bs=2);figlio(sfera("ba_a",(a*(D_/2-.016),b_*(L/2-.016),z+.022),.026,cr,20),P);figlio(sfera("ba_a",(a*(D_/2-.016),b_*(L/2-.016),z+H-.022),.026,cr,20),P)
            for zz in(z+.013,z+H-.013,z+H-.115,z+H-.093):
                e=.026 if zz in(z+.013,z+H-.013) else .017
                for a in(-1,1): figlio(box("ba_o",(a*(D_/2-.012),0,zz),(.030,L-.05,e),al,.002),P);figlio(box("ba_o",(0,a*(L/2-.012),zz),(D_-.05,.030,e),al,.002),P)
            for y in(-.24,.24): sol("ba_f",.105,.118,.004,.008,.0012,cr,c=(D_/2+.002,y,z+H-.104),P=P);sol("ba_n",.080,.092,.002,.006,.0008,ne,c=(D_/2+.0040,y,z+H-.104),P=P);sol("ba_k",.050,.022,.006,.008,.002,cr,c=(D_/2+.0070,y,z+H-.108),P=P)
            z+=H+.004
        for a in(-1,1):
            for b_ in(-1,1): o=figlio(cil("ba_r",(a*.21,b_*.32,.050),.050,.032,ne,28),P);o.rotation_euler.x=math.pi/2;figlio(box("ba_rf",(a*.21,b_*.32,.092),(.07,.05,.045),cr,.004),P)
        Q=lambda x,y,h=0.:WS(x,y,ZB+h);SC.solido("ssd",.052,.098,.0095,.007,.0018,s.m["alu"],asse="z",c=Q(.105,.285,.0050),rz=FS+.35);tubo("cavo_ssd",SC.curva([Q(.112,.335,.005),Q(.110,.355,.0035),Q(.070,.352,.0022),Q(.050,.335,.0022),Q(.030,.330,.006),Q(.030,.338,.0075)],36),.0016,ne)
        SC.tornio("tappo",[(0,.0002),(.0335,.0002),(.0345,.0012),(.0345,.0085),(.0338,.0095),(.031,.0095),(.0300,.0082),(0,.0082)],mat("tappo_n",(.014,.014,.015),.42),56,Q(.120,.745,0))
        # gocce di pioggia gia' cadute sul bordo del baule
        r=np.random.default_rng(9);g_=SD._goccia();q0=sfera("goc",(0,0,-9),1,g_,12);q0.hide_render=True
        for i in range(230):
            x,y=r.uniform(-.34,.185),r.uniform(.175,.945)
            if -.20<x<.13 and .31<y<.69 or math.hypot(x-.105,y-.285)<.07 or math.hypot(x-.12,y-.745)<.042: continue
            a=min(.0042,.0011*math.exp(r.normal(.4,.55)));o=link(bpy.data.objects.new("goc",q0.data));o.location=Q(x,y,0);o.scale=(a,a*r.uniform(.85,1.25),a*.45);o.rotation_euler.z=r.uniform(0,3);o.visible_shadow=False
    def luci_set(s):
        g=WS;s.lu=dict(calda=luce("sv_calda","AREA",g(-1.3,-1.3,2.5),0,(1,.66,.36),.9,.4,guarda=g(0,.25,1.2)),fredda=luce("sv_fredda","AREA",g(-1.1,1.9,2.1),0,(.44,.62,1),1.0,.4,guarda=g(0,.3,1.1)),viso=luce("sv_viso","AREA",g(1.6,.9,2.5),0,(.80,.88,1),1.4,.8,guarda=g(0,.35,1.1)))
        for l in s.lu.values(): l.visible_camera=False
    def muovi(s,t): return []
    def luci(s,t,telefono=(.5,(.8,.88,1)),monitor=(.5,(.6,.72,1)),flash=0.,**k):
        s.V.livelli(**{**dict(palazzi=.80,lampioni=.90),**k})
        for n,e in dict(calda=9,fredda=11,viso=2.4).items(): s.lu[n].data.energy=e
        for l,w in s.lp: l.data.energy=150*w*(1+5*flash)
        forza(s.pan,7.5*(1+3*flash));s.D["accendi"](.0,.75);[setattr(x.data,"energy",0) for x in s.D["fari"]["luci"]];forza(s.D["fari"]["lente"],8)
        s.schermo_luce("telefono",*telefono);s.schermo_luce("monitor",monitor[0]*.24,monitor[1])
