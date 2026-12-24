from comune import *
rnd=random.Random(7)
def costruisci(S,sfondo_auto=True):
    """salone di notte. Auto in (0,0) muso +X. Ritorna i comandi."""
    K={}
    H=4.9
    pav=pavimento("pav",(.020,.021,.023),2.0)
    mesh("pavimento",[(-13,-11,0),(24,-11,0),(24,13,0),(-13,13,0)],[(0,1,2,3)],pav)
    scu=muro("cemento",(.055,.057,.062));nero=mat("metnero",(.012,.012,.013),.42,.6);sof=muro("soffitto",(.014,.014,.015),3,.9)
    mesh("soffitto",[(-13,-11,H+.5),(-13,13,H+.5),(24,13,H+.5),(24,-11,H+.5)],[(0,1,2,3)],sof)
    # parete di fondo: doghe di noce + fascia luminosa
    leg,t,b=nodi("noce");g=t.nodes.new("ShaderNodeNewGeometry");mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(9,9,.7);t.links.new(g.outputs["Position"],mp.inputs[0]);f=rumore(t,3,8,.65,mp.outputs[0]);r0=rampa(t,f.outputs[0],[(.3,(.035,.017,.009)),(.7,(.13,.066,.033))]);t.links.new(r0.outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.45
    box("fondo",(-10.2,1,2.7),(.1,24,5.4),nero)
    vs=[];fs=[]
    for i in range(150):
        y=-10.8+i*.16;n=len(vs);x0,x1=-10.15,-10.03
        vs+=[(x0,y,.35),(x1,y,.35),(x1,y+.09,.35),(x0,y+.09,.35),(x0,y,4.3),(x1,y,4.3),(x1,y+.09,4.3),(x0,y+.09,4.3)];fs+=[(n,n+1,n+5,n+4),(n+1,n+2,n+6,n+5),(n+2,n+3,n+7,n+6),(n+4,n+5,n+6,n+7)]
    mesh("doghe",vs,fs,leg)
    caldo=emis("fascia",(1,.62,.32),0);box("fascia_b",(-10.0,1,.28),(.03,22,.05),caldo);box("fascia_a",(-10.0,1,2.72),(.03,22,.045),caldo)
    # parete destra (y=-11): cemento con ruote in mostra e nicchie
    box("muro_d",(5,-10.9,2.7),(38,.2,5.4),scu)
    # vetrata a sinistra (y=+9.5) con montanti, e la strada fuori
    for x in np.arange(-10,22,2.4): box("mont",(x,9.5,2.7),(.07,.16,5.4),nero)
    for z in(.12,3.3,5.0): box("trav",(5.5,9.5,z),(33,.14,.08),nero)
    ve=vetro("vetrata",(.93,.97,1),.03);o=mesh("vetrata",[(-11,9.5,0),(22,9.5,0),(22,9.5,5.2),(-11,9.5,5.2)],[(0,1,2,3)],ve)
    asf=pavimento("asfalto",(.012,.012,.013),2,giunti=False);mesh("strada",[(-40,9.8,-.05),(50,9.8,-.05),(50,60,-.05),(-40,60,-.05)],[(0,1,2,3)],asf)
    pal=muro("palazzo",(.03,.028,.027),.6)
    fin=[emis(f"fin{i}",c,s) for i,(c,s) in enumerate([((1,.62,.30),2.2),((1,.78,.5),1.4),((.7,.84,1),1.1)])];buio=mat("finbuia",(.01,.012,.016),.08,0)
    x=-38
    while x<50:
        w=rnd.uniform(7,12);h=rnd.uniform(8,17);y=33+rnd.uniform(-2,3);box("casa",(x+w/2,y+4,h/2),(w-.15,8,h),pal)
        for zz in np.arange(1.6,h-1.4,3):
            for xx in np.arange(x+.9,x+w-1.2,1.9): mesh("fi",[(xx,y-.03,zz),(xx+1.05,y-.03,zz),(xx+1.05,y-.03,zz+1.6),(xx,y-.03,zz+1.6)],[(0,1,2,3)],rnd.choice(fin) if rnd.random()<.38 else buio)
        x+=w
    lam=emis("lampione",(1,.66,.34),38);ross=emis("rosso",(1,.03,.02),14);bia=emis("bianco",(.9,.95,1),22);ver=emis("semaforo",(.1,1,.45),18)
    for x in range(-34,48,9): cil("palo",(x,18,2.7),.06,5.4,nero,12);sfera("lamp",(x,17.6,5.4),.19,lam,12)
    for i in range(16): x=rnd.uniform(-34,46);y=rnd.choice((21,25));m=ross if y==21 else bia;[sfera("aut",(x+d,y,.75),.10,m,8) for d in(0,1.35)]
    sfera("sem",(9,20,3.4),.13,ver,12);sfera("sem",(-12,20,3.4),.13,ross,12)
    luce("cielo","AREA",(5,24,16),500,(.35,.5,1),30,18,guarda=(5,20,0))
    # colonne e travi, canaline, faretti a binario
    for x in(-6.5,8.8): box("col",(x,-7.2,2.7),(.55,.55,5.4),scu,.02);box("col",(x,7.6,2.7),(.55,.55,5.4),scu,.02)
    for x in np.arange(-9,20,3.6): box("trave",(x,1,H+.32),(.16,24,.28),nero)
    for y in(-6.2,-3.3,5.6): box("binario",(3,y,H-.02),(26,.05,.05),nero)
    tubo("condotta",[(-10,-8.6,4.5),(20,-8.6,4.5)],.24,mat("zinco",(.4,.41,.42),.35,.9))
    # soffitto: grande telo luminoso da studio auto + barre lineari + faretti
    K_al=mat("allum",(.03,.03,.032),.35,.8);K["faretti"]=emis("faretti",(1,.86,.68),0)
    # barre lunghe a soffitto, solo davanti all'insegna: corrono lungo l'auto e si leggono pulite sulla carrozzeria
    K["barre"]=[emis(f"barra{i}",(.90,.95,1),0) for i in range(5)]
    for i,y in enumerate((-3.3,-1.75,0,1.75,3.3)): box("barra",(5.1,y,H-.80),(8.2,.075,.02),K["barre"][i]);box("barrac",(5.1,y,H-.755),(8.26,.115,.07),nero);[cil("cavo",(x,y,H-.2),.004,1.1,nero,6) for x in(1.6,5.0,8.4)]
    # lame a pavimento ai lati dell'auto + faretti a incasso
    K["terra"]=[emis(f"terra{i}",(.45,.68,1) if i<4 else (1,.66,.36),0) for i in range(8)]
    for s_,k in((-1,0),(1,4)):
        for i in range(4): box("lama_t",(-6.3+i*3.2,s_*1.95,.003),(3.14,.035,.008),K["terra"][k+i]);
        box("canal",(-1.5,s_*1.95,.0012),(12.9,.085,.003),nero)
    K["inc"]=emis("incasso",(.95,.97,1),0);K["su"]=[]
    for s_ in(-1,1):
        for x in(-2.4,-.9,.6,2.1): cil("inc",(x,s_*2.35,.003),.055,.006,K["inc"],24);cil("inca",(x,s_*2.35,.002),.075,.005,K_al,24)
        for x in(-1.6,1.2): K["su"].append(luce("su","SPOT",(x,s_*2.35,.03),0,(.80,.89,1) if s_<0 else (1,.80,.60),.05,spot=75,blend=.9,guarda=(x*.8,s_*.7,.75)))
    # parete: colonne di LED che si accendono in fila
    K["col"]=[emis(f"colled{i}",(1,.70,.42) if i%2 else (.62,.80,1),0) for i in range(14)]
    for i in range(14): box("colled",(-9.98,-9.0+i*1.44,1.52),(.03,.035,2.2),K["col"][i])
    # controluce ai lati (blu a sinistra, caldo a destra) e luce sulle auto di fondo
    K["blu"]=luce("ctr_blu","AREA",(-4.6,-3.6,2.7),0,(.16,.38,1),3.2,.5,guarda=(.2,-.6,.8));K["cal"]=luce("ctr_cal","AREA",(-4.4,3.7,2.6),0,(1,.55,.24),3.2,.5,guarda=(.2,.6,.8))
    K["dietro"]=[luce("dietro","AREA",(x,y,3.6),0,c,1.8,.5,guarda=(x,y,0)) for x,y,c in((-6.3,-4.3,(1,.93,.85)),(-5.5,3.6,(.85,.92,1)),(5.0,6.7,(.9,.95,1)),(4.6,-7.2,(1,.93,.85)))]
    for y in(-6.2,-3.3,5.6):
        for x in np.arange(-8,14,2.2): o=cil("far",(x,y,H-.2),.055,.2,nero,16);o.rotation_euler=(.5 if y<0 else -.5,.15,0);d=cil("farl",(x+.02,y+(.055 if y<0 else -.055),H-.305),.045,.01,K["faretti"],16);d.rotation_euler=o.rotation_euler
    # ruote alla parete + banco + monitor + pianta + colonnine prezzo
    K["auto"]=au=auto("volvo_v60_polestar_2013","A",(.030,.036,.046))
    targa(au)
    ru=bpy.data.objects.get("Wheel_0_0")
    if ru:
        for i in range(7):
            for z in(1.15,2.15,3.15): o=bpy.data.objects.new("ruota_muro",ru.data);link(o);o.location=(-5+i*1.25,-10.55,z);o.rotation_euler=(rnd.uniform(0,6),0,0);o.rotation_mode="XYZ";o.matrix_world=Matrix.Translation(o.location)@Matrix.Rotation(rnd.uniform(0,6),4,"Y")@Matrix.Rotation(0,4,"Z")
        box("mens",(-1.2,-10.65,.62),(9.6,.35,.05),nero);K["led_ruote"]=emis("led_ruote",(.8,.9,1),0);[box("ledr",(-1.2,-10.72,z),(9.6,.03,.03),K["led_ruote"]) for z in(.72,1.72,2.72,3.72)]
    banc=mat("bancone",(.02,.02,.022),.18,0,.6);box("banco",(-6.6,6.0,.55),(1.0,3.2,1.1),banc,.02);box("banco_top",(-6.6,6.0,1.12),(1.12,3.3,.04),leg,.01);K["ban_led"]=emis("banled",(.4,.65,1),0);box("ban_led",(-6.05,6.0,.09),(.02,3.0,.03),K["ban_led"])
    # altre auto, in fila, nella penombra
    if sfondo_auto:
        for mod,n,c,loc,rz in(("bmw_x1_2016","B",(.32,.33,.35),(-6.2,-4.6,0),.42),("tesla_model3_2017","C",(.24,.008,.012),(-5.6,3.6,0),-.40),("toyota_corolla_2014","D",(.02,.06,.17),(5.0,6.7,0),-2.2),("mini_countryman_2016","E",(.55,.56,.58),(4.6,-7.2,0),2.35)):
            a=auto(mod,n,c,True,vedi=False);copia(a["col"],"auto_"+n,loc,rz);K["auto_"+n]=a
    # totem col prezzo accanto alle auto di fondo
    K["tot"]=emis("totem",(1,1,1),0)
    for (x,y,p,yaw) in((-3.9,-2.9,"18.900 €",-.45),(-3.6,2.3,"16.400 €",.35)):
        e=vuoto("tot",(x,y,0),(0,0,yaw));figlio(box("pal",(0,0,.62),(.05,.46,1.24),nero,.01),e);pl=figlio(piano("plh",.40,.62,mat("nerov",(.006,.006,.007),.08)),e);pl.location=(.028,0,.88)
        s=figlio(scritta("pr",p,.082,K["tot"]),e);s.location=(.031,0,1.02);s=figlio(scritta("pr2","in salone",.045,K["tot"],500),e);s.location=(.031,0,.90)
    # luci di servizio (radenti blu sul fondo, sagome)
    K["fill"]=luce("riemp","AREA",(-7,-1,4.2),0,(.45,.62,1),6,1.5,guarda=(0,0,.6))
    K["bordo"]=luce("bordo","AREA",(-3.6,-5.2,3.4),0,(.85,.92,1),3.5,.6,guarda=(0,0,.8))
    K["bordo2"]=luce("bordo2","AREA",(3.0,5.4,2.6),0,(1,.72,.45),3.0,.5,guarda=(.6,0,.8))
    K["muso"]=luce("muso","AREA",(5.6,1.9,3.3),0,(.9,.95,1),2.6,.8,guarda=(1.9,0,.5))
    K["lampade"]=[caldo]
    # fari
    fa=[]
    for s in(-1,1):
        P=(2.10,.76*s,.70);l=luce("faro","SPOT",(2.42,.74*s,.665),0,(.88,.94,1),.05,spot=52,blend=.75,guarda=(9.4,.95*s,-.10));fa.append(l)
    K["fari"]=fa
    # coni di luce nella polvere: gusci trasparenti che sfumano
    K["fili"]=fanali(au)
    vo=bpy.data.materials.new("nebbia");vo.use_nodes=True;t=vo.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");n=t.nodes.new("ShaderNodeVolumeScatter");n.inputs["Density"].default_value=.006;K["dens"]=n.inputs["Density"];n.inputs["Anisotropy"].default_value=.45;t.links.new(n.outputs[0],o.inputs["Volume"]);K["neb"]=box("nebbia",(3.6,0,1.45),(17,10,2.88),vo);K["neb"].visible_shadow=False
    # polvere
    pm=emis("polvere",(.8,.9,1),0);K["polvere"]=pm;me=sfera("gr0",(0,0,-5),1,pm,6);pol=[]
    for i in range(420):
        x,y,z=rnd.uniform(-1,8),rnd.uniform(-4,3.5),rnd.uniform(.05,3.4);o=bpy.data.objects.new("gr",me.data);link(o);r=.0016*rnd.uniform(.6,2.0);o.scale=(r,r,r);o.location=(x,y,z);o.visible_shadow=False;o.visible_glossy=False;pol.append((o,x,y,z,rnd.uniform(0,6),rnd.uniform(.5,1.5)))
    K["gr"]=pol
    return K
def fanali(au):
    """dentro il faro vero: due lenti e una lama diurna che segue la forma del vetro"""
    fr=[o for o in au["ob"] if o.name.startswith("Frontlights")][0];P=[fr.matrix_world@v.co for v in fr.data.vertices];lama=emis("lama",(.88,.94,1),0);lente=emis("lente",(.92,.96,1),0);an=mat("anello",(.6,.62,.65),.1,1)
    for s in(-1,1):
        Q=[p for p in P if p.y*s>0];y0,y1=min(abs(p.y) for p in Q),max(abs(p.y) for p in Q);pt=[]
        for k in range(9):
            y=y0+(y1-y0)*(.07+.82*k/8);v=[p for p in Q if abs(abs(p.y)-y)<.035] or Q;zb=min(p.z for p in v);zt=max(p.z for p in v);xx=max(p.x for p in v);pt.append((xx-.022-.030*k/8,y*s,zb+(zt-zb)*.17))
        c=tubo("lama",pt,.0055,lama)
        for k,rr in((2.4,.030),(4.6,.026)):
            i=int(k);f=k-i;q=[pt[i][j]*(1-f)+pt[i+1][j]*f for j in range(3)];sfera("lente",(q[0]-.050,q[1],q[2]+.062),rr,lente,24);t=[(q[0]-.046,q[1]+math.cos(a)*(rr+.009),q[2]+.062+math.sin(a)*(rr+.009)) for a in np.linspace(0,2*math.pi,28)[:-1]];tubo("anello",t,.0035,an,chiuso=True)
    return dict(lama=lama,lente=lente)
def targa(au):
    b=mat("targa_b",(.62,.63,.62),.35,0,.3);bl=mat("targa_blu",(.01,.04,.35),.3);ne=mat("targa_n",(.01,.01,.012),.4)
    P=vuoto("targa",(2.352,0,.40));figlio(box("tg",(0,0,0),(.012,.52,.112),b,.004),P);[figlio(box("tgb",(.0065,s*.24,0),(.002,.038,.108),bl),P) for s in(-1,1)];s=figlio(scritta("tgt","GH 314 LK",.093,ne,700,sp=1.0),P);s.location=(.0085,0,-.002);figlio(box("tgc",(-.006,0,0),(.01,.545,.135),mat("tgcor",(.01,.01,.01),.4),.006),P);au["targa"]=P
