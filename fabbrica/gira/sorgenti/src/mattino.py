"""mattino.py · il salone all'alba, la scrivania del titolare e il protagonista (corpo vivo, tazza, orologio, chiavi)."""
import sys,os;QS=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));sys.path[:0]=[QS+"/pers",QS+"/../film3/src"]
import set_salone;_cost=set_salone.costruisci
def _giorno(S,**k):
    k.update(fuori=False);K=_cost(S,**k)
    for o in [o for o in bpy.data.objects if o.name.startswith("volta")]:bpy.data.objects.remove(o,do_unlink=True)
    return K
from set_scrivania import *
from set_scrivania import tornio
set_salone.costruisci=_giorno
from set_salone import scatto,tremolo,Insegna
import uomo,capelli
from uomo import Uomo,Moto,mescola,applica
def _foschia(m,k,col=(1.0,.66,.42)):
    """aria del mattino: mescola il materiale con la luce dell'orizzonte"""
    t=m.node_tree;o=[n for n in t.nodes if n.type=="OUTPUT_MATERIAL"][0];l=o.inputs[0].links[0].from_socket;e=t.nodes.new("ShaderNodeEmission");e.inputs[0].default_value=(*col,1);e.inputs[1].default_value=.72;x=t.nodes.new("ShaderNodeMixShader");x.inputs[0].default_value=k;t.links.new(l,x.inputs[1]);t.links.new(e.outputs[0],x.inputs[2]);t.links.new(x.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE";return m
def fuori_giorno(S):
    """quello che si vede dai vetri: piazzale, siepe, alberi veri a foglie, citta' lontana nella foschia dorata"""
    r=random.Random(5);asf=muro("asf_g",(.16,.155,.15),3,.42,.2);mesh("strada_g",[(-90,9.75,-.03),(130,9.75,-.03),(130,160,-.03),(-90,160,-.03)],[(0,1,2,3)],asf)
    ver=mat("prato_g",(.05,.085,.03),.9);box("aiuola",(6,25,0),(160,3.0,.20),ver);[box("riga_g",(x,16.5,-.022),(.12,5.0,.006),mat("riga_g",(.75,.74,.70),.7)) for x in range(-22,46,3)]
    tr=mat("tronco_g",(.045,.032,.024),.9);fm=[]
    for i,c in enumerate(((.075,.105,.030),(.115,.120,.032),(.050,.085,.028))):
        m,t,b=nodi(f"foglia_g{i}");b.inputs["Base Color"].default_value=(*c,1);b.inputs["Roughness"].default_value=.55;b.inputs["Transmission Weight"].default_value=0;tl=t.nodes.new("ShaderNodeBsdfTranslucent");tl.inputs[0].default_value=(c[0]*2.6,c[1]*2.3,c[2]*1.4,1);x=t.nodes.new("ShaderNodeMixShader");x.inputs[0].default_value=.45;o=[n for n in t.nodes if n.type=="OUTPUT_MATERIAL"][0];t.links.new(b.outputs[0],x.inputs[1]);t.links.new(tl.outputs[0],x.inputs[2]);t.links.new(x.outputs[0],o.inputs[0]);fm.append(m)
    rn=np.random.default_rng(4);C=[]
    for j in range(3):                                  # tre chiome diverse: 5200 foglie l'una, poi copiate
        n=5200;d=rn.normal(size=(n,3));d/=np.linalg.norm(d,axis=1)[:,None];R=.55+.45*rn.random(n)**.4;w=1+.28*np.sin(d[:,0]*5+j)+.22*np.sin(d[:,1]*7+j*2)+.18*np.cos(d[:,2]*6);P=d*(R*w)[:,None]*np.array([1.25,1.25,1.5]);a=rn.normal(size=(n,3));a/=np.linalg.norm(a,axis=1)[:,None];b_=np.cross(a,rn.normal(size=(n,3)));b_/=np.linalg.norm(b_,axis=1)[:,None];q=.085
        V=np.concatenate([P-a*q,P+b_*q*.55,P+a*q,P-b_*q*.55]).tolist();F=[(i,i+n,i+2*n,i+3*n) for i in range(n)];o=mesh("chioma_g",V,F,fm[j]);o.location=(0,0,-60);C.append(o.data)
    for x in range(-60,100,6):
        X=x+r.uniform(-1.2,1.2);h=r.uniform(3.1,3.9);cil("tr_g",(X,25+r.uniform(-.4,.4),h/2),.085,h,tr,8)
        o=link(bpy.data.objects.new("ch_g",r.choice(C)));o.location=(X,25,h+1.0);o.rotation_euler.z=r.uniform(0,6);k=r.uniform(.9,1.25);o.scale=(k,k,k*r.uniform(.95,1.2))
    from mondo import pbr
    for fila,(y0,h0,h1,fo) in enumerate(((74,12,24,.42),(118,20,48,.62),(175,34,86,.78))):
        pa=[_foschia(pbr(f"pal{fila}{i}","Facade018B",19.,c,r=.6,bump=.25,macchie=.15,sat=.12,mult=1.75),fo) for i,c in enumerate(((1.0,.92,.84),(.86,.86,.88),(1.0,.97,.92)))];gr=_foschia(mat(f"gron{fila}",(.16,.15,.14),.8),fo);x=-120
        while x<190:
            w=r.choice((19,19,38,28.5));h=round(r.uniform(h0,h1)/3.17)*3.17;y=y0+r.uniform(-5,5);box("pal_g",(x+w/2,y+6,h/2),(w,12,h),r.choice(pa));box("pal_c",(x+w/2,y+6,h+.35),(w+.5,12.5,.7),gr)
            if r.random()<.5: box("pal_t",(x+w*.4,y+7,h+1.9),(w*.3,5,2.6),gr)
            x+=w+r.choice((0,0,4,9))
    auto_=[mat(f"auto_g{i}",c,.18,.4,.8) for i,c in enumerate(((.55,.56,.58),(.04,.045,.055),(.34,.05,.04),(.08,.12,.22)))];ve_=mat("auto_v",(.02,.025,.03),.06)
    for i in range(11):                                                                              # auto parcheggiate lontane, solo sagome morbide
        x=-34+i*8.2+r.uniform(-.8,.8);m=r.choice(auto_);o=box("aut_g",(x,31.5,.62),(4.3,1.75,.72),m,.22);o=box("aut_g",(x-.15,31.5,1.18),(2.3,1.5,.55),ve_,.22);[cil("aut_r",(x+d,30.68,.33),.33,.2,ve_,20).__setattr__("rotation_euler",(math.pi/2,0,0)) for d in(-1.35,1.35)]
def cielo(S,rz=0.,forte=1.):
    """cupola vera col cielo dell'alba (la scena ha lo sfondo trasparente: serve un oggetto)"""
    m=bpy.data.materials.new("cielo_g");m.use_nodes=True;t=m.node_tree;t.nodes.clear();N=t.nodes.new;o=N("ShaderNodeOutputMaterial");e=N("ShaderNodeEmission");g=N("ShaderNodeNewGeometry");q=N("ShaderNodeVectorMath");q.operation="NORMALIZE";t.links.new(g.outputs["Position"],q.inputs[0]);z=N("ShaderNodeSeparateXYZ");t.links.new(q.outputs[0],z.inputs[0])
    ra=rampa(t,z.outputs[2],[(0,(1.0,.60,.34)),(.07,(1.0,.70,.48)),(.20,(.72,.70,.74)),(.5,(.30,.44,.70)),(1,(.13,.25,.52))]);n=rumore(t,3.2,5,.6,None);mp=N("ShaderNodeMapping");mp.inputs["Scale"].default_value=(1,1,5);t.links.new(q.outputs[0],mp.inputs[0]);t.links.new(mp.outputs[0],n.inputs["Vector"])
    r2=rampa(t,n.outputs[0],[(.48,(0,0,0)),(.70,(.55,.40,.32))]);ad=N("ShaderNodeMix");ad.data_type="RGBA";ad.blend_type="ADD";ad.inputs[0].default_value=.6;t.links.new(ra.outputs[0],ad.inputs[6]);t.links.new(r2.outputs[0],ad.inputs[7]);t.links.new(ad.outputs[2],e.inputs[0]);e.inputs[1].default_value=forte;t.links.new(e.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE"
    d=sfera("cupola",(0,0,-8),400,m,48);d.visible_shadow=False;d.visible_diffuse=False;return e
def arreda(K):
    """la parete dietro e la parete di fondo: pannelli con fughe, scaffale illuminato con libri, trofei e modellini, quadro, divani, piante"""
    r=random.Random(12);fu=mat("fuga_g",(.10,.09,.08),.9);leg=bpy.data.materials.get("noce") or mat("leg_g",(.12,.06,.03),.5);ne=mat("tel_g",(.02,.02,.022),.4,.5);cal=emis("strip_g",(1,.72,.42),1.5);cal.cycles.emission_sampling="NONE"
    for y in np.arange(-9.6,9.5,1.6): box("fuga",(23.892,y,2.7),(.006,.012,5.5),fu)
    for x in np.arange(-8.8,24,1.6): box("fuga",(x,-10.842,2.7),(.012,.006,5.5),fu)
    lib=[mat(f"lib{i}",c,.7) for i,c in enumerate(((.42,.10,.07),(.06,.12,.24),(.62,.56,.46),(.10,.20,.14),(.55,.33,.10),(.12,.12,.13),(.70,.68,.64)))];oro=mat("oro_g",(.80,.52,.18),.22,1);arg=mat("arg_g",(.7,.7,.72),.2,1);ver=[mat(f"mod{i}",c,.2,.3,1) for i,c in enumerate(((.6,.03,.02),(.03,.10,.35),(.75,.75,.76),(.02,.02,.022)))]
    def scaffale(x,y0,y1,verso):                                                                      # contro la parete x, guarda -X
        P=.42;xc=x-P/2;ny=int(round((y1-y0)/1.15));W_=(y1-y0)/ny
        box("sc_f",(x-.012,(y0+y1)/2,1.55),(.02,y1-y0,2.7),ne)
        for i in range(ny+1): box("sc_m",(xc,y0+i*W_,1.55),(P,.03,2.74),leg)
        for j in range(6):
            z=.20+j*.54;box("sc_r",(xc,(y0+y1)/2,z),(P,y1-y0,.032),leg)
            if j<5:
                box("sc_l",(x-.05,(y0+y1)/2,z+.50),(.012,y1-y0-.1,.010),cal)
                for i in range(ny):
                    y=y0+i*W_+.07;fine=y0+(i+1)*W_-.07;t_=r.random()
                    if t_<.50:
                        while y<fine-.05-(.25 if r.random()<.3 else 0):
                            w=r.uniform(.022,.05);h=r.uniform(.24,.38);box("libro",(xc-.04+r.uniform(-.02,.02),y+w/2,z+.016+h/2),(.24,w*.94,h),r.choice(lib),.003);y+=w
                            if r.random()<.04: break
                    elif t_<.68:                                                                       # modellino d'auto
                        c=(y+fine)/2;m=r.choice(ver);box("mod",(xc-.05,c,z+.085),(.16,.40,.07),m,.03);box("mod",(xc-.05,c+.02,z+.140),(.14,.22,.06),ver[3],.028);[cil("mod_r",(xc-.05+dx,c+dy,z+.055),.038,.03,ver[3],16).__setattr__("rotation_euler",(0,math.pi/2,0)) for dx in(-.075,.075) for dy in(-.125,.125)]
                    elif t_<.84:                                                                       # coppa
                        for k in range(r.choice((1,2,3))): c=y+.18+k*.26;m=r.choice((oro,arg));h=r.uniform(.20,.32);box("cop",(xc-.05,c,z+.04),(.09,.09,.05),ne,.004);tornio("coppa",[(0,0),(.035,.0),(.012,.02),(.010,h*.45),(.03,h*.55),(.062,h*.75),(.068,h),(.062,h),(0,h*.6)],m,32,(xc-.05,c,z+.065))
                    else:                                                                              # cornice
                        c=(y+fine)/2;box("cor",(xc+.05,c,z+.20),(.02,.46,.34),ne,.004);box("cor_i",(xc+.038,c,z+.20),(.004,.40,.28),r.choice(lib))
        l=luce("sc_luce","AREA",(x-.5,(y0+y1)/2,3.1),13,(1,.80,.58),y1-y0,.2,guarda=(x-.2,(y0+y1)/2,1.2));l.visible_camera=False
    scaffale(23.86,-3.6,1.0,-1);scaffale(23.86,2.6,7.2,-1)
    # quadro grande fra gli scaffali e divani di pelle con tavolino
    pel=mat("pelle_g",(.16,.075,.038),.42,0,.15);[ (box("div",(21.6,y,.30),(.95,2.1,.30),pel,.07),box("div",(22.02,y,.62),(.26,2.1,.62),pel,.09),box("div",(21.6,y-1.02,.47),(.92,.20,.36),pel,.08),box("div",(21.6,y+1.02,.47),(.92,.20,.36),pel,.08),[box("cusc",(21.52,y+d,.50),(.78,.92,.17),pel,.07) for d in(-.47,.47)]) for y in(-1.6,4.4)]
    box("tav",(20.2,1.4,.36),(.7,1.5,.035),leg,.01);[box("tav_g",(20.2+a,1.4+b,.17),(.03,.03,.34),ne) for a in(-.3,.3) for b in(-.68,.68)];[box("riv",(20.2,1.2+.33*i,.385+.006*i),(.21,.28,.010),r.choice(lib),.002) for i in range(3)]
    vd=bpy.data.materials.get("foglia_s") or mat("foglia_s",(.03,.09,.03),.4);va=mat("vaso_c",(.55,.50,.45),.6)
    for p_,h in(((22.9,1.8,0),2.3),((22.9,8.4,0),2.2),((14.6,8.6,0),2.0),((9.6,8.7,0),1.9),((7.6,-9.8,0),2.2),((17.5,-9.9,0),2.3)): set_salone._pianta(p_,h,va,vd,r,34)
    # stampe grandi sulla parete laterale
    for i,x in enumerate((9.4,12.2,15.0)): box("qua",(x,-10.83,2.35),(2.1,.05,1.35),ne,.006);box("qua_i",(x,-10.80,2.35),(2.0,.012,1.25),[lib[1],lib[5],lib[0]][i])
    [luce("qua_l","SPOT",(x,-9.9,4.5),40,(1,.86,.7),.05,spot=62,blend=.8,guarda=(x,-10.8,2.2)) for x in(9.4,12.2,15.0)]
def salone_chiaro(K):
    """materiali di giorno: gres chiaro lucido, pareti calde, soffitto bianco con listelli di rovere"""
    def cambia(nomi,m):
        for o in bpy.data.objects:
            if o.type=="MESH" and o.name.split(".")[0] in nomi: o.data.materials.clear();o.data.materials.append(m)
    p,t,b=nodi("pav_g");P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];w=rumore(t,.8,4,.6,P);w.inputs["Distortion"].default_value=1.2;r0=rampa(t,w.outputs[0],[(.35,(.27,.25,.23)),(.65,(.36,.34,.315))]);br=t.nodes.new("ShaderNodeTexBrick");br.offset=.5
    for k,v in(("Scale",1),("Brick Width",2.4),("Row Height",1.2),("Mortar Size",.0025),("Mortar Smooth",.2),("Color1",(1,1,1,1)),("Color2",(.93,.93,.94,1)),("Mortar",(.35,.34,.33,1))): br.inputs[k].default_value=v
    t.links.new(P,br.inputs["Vector"]);mm=t.nodes.new("ShaderNodeMix");mm.data_type="RGBA";mm.blend_type="MULTIPLY";mm.inputs[0].default_value=1;t.links.new(r0.outputs[0],mm.inputs[6]);t.links.new(br.outputs["Color"],mm.inputs[7]);t.links.new(mm.outputs[2],b.inputs["Base Color"]);r1=rampa(t,rumore(t,2.2,4,.6,P).outputs[0],[(.38,.06),(.66,.17)]);t.links.new(r1.outputs[0],b.inputs["Roughness"]);b.inputs["IOR"].default_value=1.6
    cambia(("pavimento",),p);cambia(("soffitto",),mat("soff_g",(.55,.52,.48),.9));cambia(("baffle",),mat("baffle_g",(.30,.19,.11),.6));from mondo import pbr
    mg=pbr("muro_g","PaintedPlaster017",2.6,(1.0,.93,.84),bump=.35,macchie=.06,sat=.35,mult=.86);cambia(("muro_d","muro_f"),mg);cambia(("col",),pbr("col_g","Concrete032",2.2,(1,.96,.9),bump=.4,macchie=.05,sat=.3,mult=2.6));arreda(K)
XC,XL_=11.10,12.50                                                    # porta: cerniera, serratura (y = 9.5)
def porta_vetro(s):
    """porta a vetri vera nella vetrata: s.porta (vuoto alla cerniera, rotation z negativa = apre verso dentro), serratura, chiave"""
    for o in [o for o in bpy.data.objects if o.name.split(".")[0]=="vetrata"]:bpy.data.objects.remove(o,do_unlink=True)
    v=vetro("vetrata_g",(.95,.98,1),.02);nero=mat("inf_g",(.012,.012,.013),.35,.6);ac=mat("acc_p",(.55,.55,.57),.22,1);ott=mat("cil_p",(.62,.60,.56),.28,1)
    pan=lambda x0,x1,z0,z1:mesh("vetr_g",[(x0,9.5,z0),(x1,9.5,z0),(x1,9.5,z1),(x0,9.5,z1)],[(0,1,2,3)],v)
    pan(-10.2,XC-.05,0,5.2);pan(XL_+.05,24,0,5.2);pan(XC-.05,XL_+.05,2.62,5.2);[box("stip",(x,9.5,1.31),(.06,.14,2.62),nero) for x in(XC-.05,XL_+.05)];box("arch_p",(.5*(XC+XL_),9.5,2.62),(1.55,.14,.06),nero)
    P=s.porta=vuoto("porta",(XC,9.5,0));w=XL_-XC-.012;[figlio(box("ant",c,d,nero,.004),P) for c,d in(((.030,0,1.30),(.055,.045,2.57)),((w-.030,0,1.30),(.055,.045,2.57)),((w/2,0,.055),(w,.045,.09)),((w/2,0,2.555),(w,.045,.06)))]
    figlio(mesh("vetro_p",[(.05,0,.1),(w-.05,0,.1),(w-.05,0,2.53),(.05,0,2.53)],[(0,1,2,3)],v),P)
    for sy in(-1,1):
        figlio(cil("man",(w-.030-.0,sy*.075,1.38),.0125,.62,ac,24),P)
        for z in(1.12,1.64):o=figlio(cil("man_a",(w-.030,sy*.045,z),.008,.06,ac,16),P);o.rotation_euler.x=math.pi/2
    x,z=w-.030,1.00;o=figlio(tornio("ros",[(0,0),(.0245,0),(.0255,-.001),(.0255,-.006),(.024,-.0075),(.0115,-.0078)],ac,64),P);o.location=(x,.030,z);o.rotation_euler.x=math.pi/2
    s.cil_p=C=vuoto("cilindro",(x,.0385,z));figlio(C,P);o=figlio(tornio("cilp",[(0,0),(.0080,0),(.0085,-.0008),(.0085,-.012)],ott,48),C);o.rotation_euler.x=math.pi/2
    # chiave: canna dentata, testa nera, portachiavi con anello, cinturino e chiave dell'auto
    figlio(box("canna",(0,.010,0),(.0085,.034,.0021),ott,.0004),C);[figlio(box("dent",(-.0036+.0008*(i%2),-.002+i*.0032,0),(.0022,.0016,.0022),nero),C) for i in range(5)]
    tk=mat("testa_k",(.018,.019,.022),.38,0,.4);solido_="";o=figlio(box("testa_k",(0,.0395,0),(.0235,.026,.0062),tk,.0030),C);
    a=figlio(anello_("anello",.0135,.0011,ac),C);a.location=(.0,.0605,0);a.rotation_euler=(0,.5,0);s.pend=E=vuoto("pend",(0,.0725,0));figlio(E,C);cu=mat("pelle_k",(.16,.055,.022),.5);figlio(box("cint_k",(0,.004,-.030),(.016,.0030,.058),cu,.001),E);figlio(box("telec",(0,.004,-.083),(.034,.012,.052),tk,.0055),E);figlio(cil("logo_k",(0,.0105,-.072),.0068,.0012,ac,32),E).rotation_euler.x=math.pi/2
    s.chiave=[C]
def anello_(n,R,r,m):
    v=[];f=[]
    for i in range(48):
        a=i*math.tau/48;v+=[((R+r*math.cos(b))*math.cos(a),(R+r*math.cos(b))*math.sin(a),r*math.sin(b)) for b in np.linspace(0,math.tau,9)[:-1]]
    for i in range(48):f+=[(i*8+j,((i+1)%48)*8+j,((i+1)%48)*8+(j+1)%8,i*8+(j+1)%8) for j in range(8)]
    return mesh(n,v,f,m,liscio=True)
class Persona:
    """il titolare. TR: lista di pezzi di movimento gia' campionati; a ogni istante: metti(posa, dove, giro) e poi correzioni (testa, sguardo, mani)"""
    def __init__(s,nome="Male_Adult_02",cart="Adults",tazza=True,chiavi=False,suddivisioni=2,**k):
        s.u=Uomo(nome,cart,suddivisioni);s.arm=s.u.arm
        if nome=="Male_Adult_02":capelli.pettina(s.u,**k)
        s.M={};s.base=s.moto("m_drink_idle").posa(0);applica(s.u,s.base);bpy.context.view_layer.update();s.ogg=[s.arm]
        if tazza:s.fai_tazza()
        s.fai_orologio()
        if chiavi:s.fai_chiavi()
    def moto(s,n):
        if n not in s.M:s.M[n]=Moto(n)
        return s.M[n]
    def osso(s,n,coda=False):
        b=s.arm.pose.bones["Bip01 "+n];return s.arm.matrix_world@(b.tail if coda else b.head)
    def lega(s,o,osso):
        M=o.matrix_world.copy();o.parent=s.arm;o.parent_type="BONE";o.parent_bone="Bip01 "+osso;bpy.context.view_layer.update();o.matrix_world=M
    def fai_tazza(s):
        a,b,c=s.osso("R Finger02"),s.osso("R Finger21"),s.osso("R Finger12");C=(a+(b+c)/2)/2;P=s.tazza=vuoto("tazza_a",(C.x,C.y,C.z-.052))
        car=mat("carta_tz",(.80,.78,.74),.62);mar=mat("manica_tz",(.32,.19,.10),.85);cop=mat("coper_tz",(.015,.015,.016),.35)
        for o in(tornio("tz_c",[(0,0),(.0285,0),(.0290,.002),(.0405,.108),(.0418,.1095),(.0405,.111)],car,64),tornio("tz_m",[(.0318,.024),(.0330,.0245),(.0385,.0785),(.0376,.079)],mar,64),tornio("tz_t",[(.0428,.105),(.0432,.108),(.0428,.1125),(.0405,.1145),(.0385,.1215),(.036,.1228),(.0345,.1195),(0,.1195)],cop,64)):figlio(o,P)
        bpy.context.view_layer.update();s.lega(P,"R Hand")
    def fai_orologio(s):
        w=s.osso("L Hand");d=(s.osso("L Finger2")-w).normalized();l=(s.osso("L Finger1")-s.osso("L Finger4")).normalized();n=d.cross(l).normalized()
        dorso=n if n.dot(s.osso("L Finger2",True)-s.osso("L Finger2")-d*(s.osso("L Finger2",True)-s.osso("L Finger2")).dot(d))<0 else -n
        z=dorso;x=d;y=z.cross(x).normalized();x=y.cross(z);R=Matrix((x,y,z)).transposed().to_4x4();P=s.orologio=vuoto("orol",(0,0,0));P.matrix_world=Matrix.Translation(w-d*.004)@R
        ac=metallo("acciaio_o",(.62,.63,.65),.22,0,.02) if False else mat("acciaio_o",(.62,.63,.65),.20,1);nero=mat("quadr_o",(.010,.014,.030),.15,0,1);cuo=mat("cint_o",(.10,.045,.022),.55);bia=mat("lanc_o",(.9,.9,.9),.3)
        A,B_=.0345,.0265;pts=[(0,math.cos(q)*A,math.sin(q)*B_) for q in np.linspace(0,6.283,33)[:-1]];vs=[];fs=[]
        for i,(xx,yy,zz) in enumerate(pts):
            for dx,k in((-.0095,1.),(-.0095,1.06),(.0095,1.06),(.0095,1.)):vs.append((dx,yy*k,zz*k))
        n_=len(pts);[fs.append((i*4+j,i*4+(j+1)%4,((i+1)%n_)*4+(j+1)%4,((i+1)%n_)*4+j)) for i in range(n_) for j in range(4)];figlio(mesh("cint",vs,fs,cuo),P)
        for o,h in((tornio("cassa",[(0,0),(.0185,0),(.0198,.002),(.0198,.0062),(.0185,.0082),(.0168,.0088),(.0162,.0080)],ac,64),0),(tornio("quad",[(0,.0078),(.0163,.0078)],nero,48),0)):figlio(o,P);o.location.z=B_-.001
        for a,L in((2.2,.0085),(.5,.0125)):o=figlio(box("lanc",(0,0,0),(L,.0009,.0004),bia),P);o.location=(math.cos(a)*L/2,math.sin(a)*L/2,B_+.0076);o.rotation_euler.z=a
        for i in range(12):a=i*math.pi/6;o=figlio(box("tacca",(0,0,0),(.0022,.0007,.0003),bia),P);o.location=(math.cos(a)*.0140,math.sin(a)*.0140,B_+.0073);o.rotation_euler.z=a
        bpy.context.view_layer.update();s.lega(P,"L Forearm")
    def metti(s,P,dove,giro): applica(s.u,P,dove,giro);bpy.context.view_layer.update()
    def gira_osso(s,n,q):
        """giro aggiunto in assi del mondo attorno alla testa dell'osso"""
        b=s.arm.pose.bones["Bip01 "+n];W=s.arm.matrix_world;h=W@b.head;M=Matrix.Translation(h)@q.to_matrix().to_4x4()@Matrix.Translation(-h);b.matrix=W.inverted()@M@W@b.matrix;bpy.context.view_layer.update()
    def guarda(s,punto,quanto=1.,occhi=1.,testa=.7,mx=62):
        """testa e occhi verso un punto del mondo"""
        punto=Vector(punto);h=s.osso("Head")+Vector((0,0,.07));av=(s.osso("REye")+s.osso("LEye"))/2-s.osso("Head");av.z=0
        av.normalize();d=(punto-h);y=math.atan2(av.x*d.y-av.y*d.x,av.x*d.x+av.y*d.y);y=max(-math.radians(mx),min(math.radians(mx),y));pi=math.atan2(d.z,math.hypot(d.x,d.y));lat=Vector((-av.y,av.x,0))
        for n,k in(("Neck",.3),("Head",.7)):s.gira_osso(n,Quaternion((0,0,1),y*testa*quanto*k)@Quaternion(lat,-pi*testa*quanto*k))
        if occhi:
            r=y*(1-testa)*quanto*occhi/math.radians(32);v=(pi+0)*(1-testa)*quanto*occhi/math.radians(26);f={}
            if r>0:f.update(EyeLookOutLeft=r,EyeLookInRight=r)
            else:f.update(EyeLookInLeft=-r,EyeLookOutRight=-r)
            if v>0:f.update(EyeLookUpLeft=v,EyeLookUpRight=v)
            else:f.update(EyeLookDownLeft=-v,EyeLookDownRight=-v)
            return {k:min(1.,x) for k,x in f.items()}
        return {}
    def faccia(s,**v): s.u.faccia(**v)
class Mattino(Scriv):
    """Scriv di giorno. s.sole / s.cielo / s.caldo regolano l'alba; s.jarvis 0..1 porta il blu"""
    def __init__(s,w,h,sp,persona=True,**k):
        k.setdefault("lampada",False);super().__init__(w,h,sp,**k);S=s.S;fuori_giorno(S);s.bg=mondo(S,QS+"/asset/hdri/sunrise.exr",1.,rz=k.get("rz",0));S.world.cycles.sampling_method="AUTOMATIC";salone_chiaro(s.K);s.sky=cielo(S,forte=1.)
        for k_,l_,z_,c_ in(("x4",(7.35,6.35,0),-.62,None),("sl",(12.3,2.6,0),2.75,None),("tt",(4.7,-4.9,0),.72,None)):
            P_,D_=getattr(set_salone.AU,k_)();P_.location=l_;P_.rotation_euler.z=z_;D_["sterza"](.2);s.K["m"][k_+"_b"]=(P_,D_)
        porta_vetro(s)
        s.sole=luce("sole","SUN",(0,0,20),3.2,(1,.66,.38),.02);s.sole.rotation_mode="QUATERNION";s.sole.rotation_quaternion=Vector((-.35,-1.,-.24)).to_track_quat("-Z","Y")
        s.telo_g=luce("telo_g","AREA",(9,9.1,2.8),0,(1,.80,.60),12,4.6,guarda=(8,0,1.));s.telo_g.visible_camera=False;s.telo_g.visible_glossy=False
        s.jarvis=0.;s.giorno=1.;s.p=Persona() if persona else None
        for m in bpy.data.materials:
            if m.name.startswith("pav") and m.node_tree:pass
    def luci(s,t):
        K,g,j=s.K,val(s.giorno,t),val(s.jarvis,t);i_=val(getattr(s,'interno',1.),t);a=val(getattr(s,"accese",1.),t) if not callable(getattr(s,"accese",1.)) else s.accese(t)
        set_salone.livelli(K,arch=a if callable(a) else .35*a,doghe=1.0*i_,citta=0,dietro=.6*i_,bordo=.5*i_,bordo2=.5*i_,fill=.5*i_,muso=.4*i_,terra=.7*j,ruote=.5*i_,totem=i_,banco=.6*i_,faretti=.8*i_,marchio=1.*i_)
        s.bg.inputs[1].default_value=.75*g;s.sole.data.energy=6.0*g;s.sky.inputs[1].default_value=2.2*g+.02;s.telo_g.data.energy=420*g
        for k,l in s.alt.items(): l.data.energy=dict(fredda=3+20*j,calda=5*i_,telo=(1.5+2*j)*(.25+.75*i_))[k]
        forza(s.m_led,5+9*j);[setattr(l.data,"energy",.8+2.5*j) for l in s.led];forza(s.m_tl,.5+j);forza(s.m_leg,.5+j)
        for n in s.pann: s.schermo_luce(n,val(getattr(s,"luce_"+n.rstrip("0123456789"),.6),t),val(getattr(s,"colore_"+n.rstrip("0123456789"),(.42,.60,1)),t))
# ------------------------------------------------------------ braccia guidate: spalla-gomito-polso verso un punto
def _due_ossa(s,lato,punto,polo=None,k=1.):
    """porta il polso (testa di 'L/R Hand') sul punto del mondo; polo = direzione del gomito"""
    if k<=0:return
    U,F,H=(f"{lato} UpperArm",f"{lato} Forearm",f"{lato} Hand");a,b,c=s.osso(U),s.osso(F),s.osso(H);T=c.lerp(Vector(punto),k);l1,l2=(b-a).length,(c-b).length;d=T-a;D=min(d.length,(l1+l2)*.999);d.normalize();T=a+d*D
    po=Vector(polo) if polo is not None else (b-a.lerp(c,.5));po=po-d*po.dot(d)
    if po.length<1e-5:po=Vector((0,0,-1))-d*Vector((0,0,-1)).dot(d)
    po.normalize();x=(l1*l1-l2*l2+D*D)/(2*D);y=math.sqrt(max(0,l1*l1-x*x));B=a+d*x+po*y
    s.gira_osso(U,(b-a).rotation_difference(B-a));b=s.osso(F);c=s.osso(H);s.gira_osso(F,(c-b).rotation_difference(T-b))
def _orienta(s,lato,dita,palmo,k=1.):
    """gira la mano: direzione delle dita e direzione in cui guarda il palmo (mondo)"""
    H=f"{lato} Hand";w=s.osso(H);d=(s.osso(f"{lato} Finger2")-w).normalized();l=(s.osso(f"{lato} Finger1")-s.osso(f"{lato} Finger4")).normalized();n=d.cross(l).normalized()
    if lato=="R":n=-n
    n=(n-d*n.dot(d)).normalized();D=Vector(dita).normalized();P=Vector(palmo);P=(P-D*P.dot(D)).normalized();A=Matrix((d,n,d.cross(n))).transposed();B=Matrix((D,P,D.cross(P))).transposed();q=(B@A.transposed()).to_quaternion()
    if k<1:q=Quaternion((1,0,0,0)).slerp(q,k)
    s.gira_osso(H,q)
def _dita(s,lato,chiuse,pollice=None,apri=0.):
    """chiusura delle dita 0..1 (numero o 4 numeri: indice..mignolo), pollice 0..1"""
    c=chiuse if isinstance(chiuse,(tuple,list)) else (chiuse,)*4;w=s.osso(f"{lato} Hand")
    for i in range(1,5):
        a=s.arm.pose.bones[f"Bip01 {lato} Finger{i}"]
        for j,am in(("",62),("1",85),("2",55)):
            n=f"{lato} Finger{i}{j}";b0=s.osso(n);l=(s.osso(f"{lato} Finger1")-s.osso(f"{lato} Finger4")).normalized();s.gira_osso(n,Quaternion(l,math.radians(am*c[i-1]+(apri if j=="" else 0))*(1 if lato=="R" else -1)))
Persona.braccio=_due_ossa;Persona.orienta=_orienta;Persona.dita=_dita
SOPRA=("Spine","Spine1","Spine2","Neck","Head","Clavicle","UpperArm","Forearm","Hand","Finger")
def unisci_corpo(gambe,busto,solo=None):
    """gambe e bacino da una posa, il resto da un'altra; solo='R' = solo il braccio destro"""
    P=dict(gambe)
    for n in busto:
        m=n[6:];q=m.split(" ")[-1]
        if solo: ok=m.startswith(solo+" ") and any(q.startswith(z) for z in("Clavicle","UpperArm","Forearm","Hand","Finger"))
        else: ok=any(q.startswith(z) for z in SOPRA)
        if ok:P[n]=busto[n]
    return P

import volo_s
import lastre as _la
def _metti(s,d,_o=_la.Lastra.metti):
    """una lastra nascosta va via davvero: il montaggio mette la schermata dovunque trovi il suo posto"""
    if not d["visibile"]: d=dict(d,c=Vector((0,0,-90)))
    return _o(s,d)
_la.Lastra.metti=_metti
def camera_volo(s,V,t):
    a,b,l,f,z,r=V(t);mira(s.cam,tuple(a),tuple(b),l,f,tuple(z),r)
def onda(t,t0,dur=1.4,x0=13.,x1=-10.):
    """file di luce che si accendono una dopo l'altra da chi entra verso il fondo"""
    def k(x):
        a=t0+dur*(x0-x)/(x0-x1);return .02+.98*scatto(t,a,.05,.28,.45) if t>a else .02
    return k
def mescola3(P,k):
    a,b,c=(np.array(q,float) for q in P);return (1-k)**2*a+2*(1-k)*k*(2*b-(a+c)/2)+k*k*c
def batti(t,L): return max([0.]+[math.exp(-((t-a)/.055)**2) for a in L])
# ------------------------------------------------------------ labiale: (inizio, fine, testo) -> forme della bocca
FRASI=[(10.95,12.25,"aspetta ma chi ha fatto tutto questo")]
VIS=dict(a=dict(JawOpen=.30,MouthLowerDownLeft=.25,MouthLowerDownRight=.25,MouthUpperUpLeft=.15,MouthUpperUpRight=.15),e=dict(JawOpen=.18,MouthStretchLeft=.3,MouthStretchRight=.3,MouthLowerDownLeft=.2,MouthLowerDownRight=.2),i=dict(JawOpen=.12,MouthSmileLeft=.35,MouthSmileRight=.35,MouthStretchLeft=.25,MouthStretchRight=.25),o=dict(JawOpen=.22,MouthFunnel=.55,MouthPucker=.2),u=dict(JawOpen=.14,MouthPucker=.65,MouthFunnel=.25),m=dict(MouthPressLeft=.5,MouthPressRight=.5,MouthRollLower=.25),f=dict(MouthRollLower=.5,JawOpen=.05,MouthUpperUpLeft=.2,MouthUpperUpRight=.2),c=dict(JawOpen=.12))
def parlato(t,frasi):
    r={}
    for a,b,tx in frasi:
        if a-.08<t<b+.12:
            L=[{"p":"m","b":"m","m":"m","f":"f","v":"f"}.get(x,x if x in "aeiou" else ("" if x==" " else "c")) for x in tx if x.isalpha() or x==" "];L=[x for x in L if x];pe=[1.5 if x in "aeiou" else .8 for x in L];T=a;D=(b-a)/sum(pe)
            for x,w in zip(L,pe):
                c=T+w*D/2;k=math.exp(-((t-c)/(w*D*.75))**2);T+=w*D
                for n,v in VIS[x].items(): r[n]=max(r.get(n,0),v*k)
    return r
JV=[]                                                                 # voce di Jarvis: (inizio, fine) — la riempie voce.py quando arriva
def voce_j(t):
    v=.12
    for a,b in JV or [(12.5,12.75),(13.0,13.7)]:
        if a-.05<t<b+.1:v=.55+.35*math.sin(t*23)*math.sin(t*9.1)
    return v
from volo_sal import molla
# ------------------------------------------------------------ salone di giorno senza scrivania (Classe G al centro)
class Sala(set_salone.Salone):
    def __init__(s,w,h,sp,altre=True,**k):
        k.setdefault("ruote",False);super().__init__(w,h,sp,blur=sp>5,**k);S=s.S;s.S.cycles.use_light_tree=True;fuori_giorno(S);s.bg=mondo(S,QS+"/asset/hdri/sunrise.exr",1.);S.world.cycles.sampling_method="AUTOMATIC";salone_chiaro(s.K);s.sky=cielo(S)
        if altre:
            for k_,l_,z_ in(("x4",(13.0,-3.5,0),2.55),("sl",(16.8,4.4,0),-2.5)):
                P_,D_=getattr(set_salone.AU,k_)();P_.location=l_;P_.rotation_euler.z=z_;D_["sterza"](.2);s.K["m"][k_+"_b"]=(P_,D_)
        s.sole=luce("sole","SUN",(0,0,20),3.2,(1,.66,.38),.02);s.sole.rotation_mode="QUATERNION";s.sole.rotation_quaternion=Vector((-.35,-1.,-.24)).to_track_quat("-Z","Y")
        s.telo_g=luce("telo_g","AREA",(6,9.1,2.8),0,(1,.80,.60),16,4.6,guarda=(5,0,1.));s.telo_g.visible_camera=False;s.telo_g.visible_glossy=False;s.giorno=1.;s.jarvis=0.;s.accese=1.;s.schermi={};s.LA={}
    def lastra(s,n,w,h,r=.03):
        from lastre import Lastra
        L=s.LA[n]=Lastra(n,w,h,r=r);s.schermi[n]=L.sch;return L
    def posa_l(s,n,c,rz=0,ry=0,scala=1,visibile=True,bordo=1,luce=.8):
        d=dict(c=Vector(c),r=(0,ry,rz),scala=max(1e-3,scala),visibile=visibile and scala>.01,bordo=bordo,luce=luce);s.LA[n].metti(d);s.LA[n].d=d;return s.LA[n].P
    def luci(s,t):
        from lastre import vela
        K=s.K;g,j=val(s.giorno,t),val(s.jarvis,t);a=s.accese(t) if callable(s.accese) else s.accese
        set_salone.livelli(K,arch=a if callable(a) else .35*a,doghe=1.0,citta=0,dietro=.6,bordo=.5,bordo2=.5,fill=.5,muso=.4,terra=.7*j,ruote=.5,totem=1,banco=.6,faretti=.8,marchio=1.)
        s.bg.inputs[1].default_value=.75*g;s.sole.data.energy=6.0*g;s.sky.inputs[1].default_value=2.2*g+.02;s.telo_g.data.energy=520*g
        for L in s.LA.values():L.accendi(L.d,1.2)
        if s.LA:vela(s.LA.values(),.9985)
def buio_dietro(s,t,k,quanto=.62):
    """quando arriva una scheda l'ambiente si abbassa: k 0..1"""
    s.S.cycles.film_exposure=1-quanto*k
def vola(t,t0,d=.9): return p(t,t0,t0+d)
def verso(c,cam):
    """giro in piano di una lastra perche' guardi la telecamera"""
    return math.atan2(cam[1]-c[1],cam[0]-c[0])
FRASI8=[(50.25,51.65,"scusa e io adesso che faccio")]
