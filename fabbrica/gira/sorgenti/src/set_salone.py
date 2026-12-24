"""set_salone.py · showroom premium di notte (agente SALONE): doghe di noce e lame calde, vetrata sulla citta', file di luce a soffitto che si accendono in sequenza, pavimento lucido, Classe G, Q7, TT.
USO  from set_salone import *
     K=costruisci(S)          stessa firma e stesse voci di salone_v1.costruisci: per metterlo dietro la scrivania basta, PRIMA di creare la scena:
                              import apertura_v1,set_salone; apertura_v1.costruisci=set_salone.costruisci
     livelli(K,arch=1,doghe=1,citta=1,…)   tutte le luci del salone; arch puo' essere una funzione di x (onda di accensione)
     Insegna("nome","−1.500 €",.5,…)       lettere scatolate vere: fianchi di metallo, faccia opalina incassata, luce che cade davvero
     Traccia([(t,(…canali…)),…])           curva liscia per la telecamera (nessuno scatto di velocita')
Assi: auto protagonista in (0,0) muso +X · parete di doghe x=-10 · vetrata y=+9.5 · parete delle ruote y=-11 · soffitto z 4.9"""
from apertura_v1 import *
import bmesh
try: import set_auto as AU
except Exception as e: AU=None;print("set_auto non c'e':",e)
XL=[-9.2+i*2.05 for i in range(11)]           # centri dei tratti di luce, dal fondo verso chi guarda
YL=(-4.75,-1.60,1.60,4.75);ZL=4.30
import volo_sal as vs
from volo_sal import Traccia,mj,g3,molla
def metti(cam,q):
    """posa di volo_sal/volo/cam2/volo3 -> telecamera"""
    M=Matrix([list(q["de"]),list(q["su"]),list(-q["av"])]).transposed().to_quaternion();M=M if M.w>=0 else -M;cam.location=Vector(q["da"]);cam.rotation_mode="QUATERNION";cam.rotation_quaternion=M;cam.data.lens=q["lente"];d=cam.data.dof;d.use_dof=True;d.aperture_fstop=q["f"];d.focus_distance=q["fuoco"];cam.data.shift_x,cam.data.shift_y=q.get("sx",0.),q.get("sy",0.)
# ------------------------------------------------------------ accensioni
def scatto(t,a,su=.05,giu=.28,pic=.45):
    """accensione di un tratto di luce: sale di colpo, supera, si assesta"""
    d=t-a
    if d<=0: return 0.
    return min(1,d/su)*(1+pic*math.exp(-max(0,d-su)/giu*2.2))
def spegne(t,a,giu=.16):
    d=t-a;return 1. if d<=0 else math.exp(-d/giu*2.2)*(1 if d<giu*2.4 else 0)
def tremolo(t,a,seme=0):
    """insegna che si accende: tre colpi irregolari e poi piena, con una punta di piu' all'inizio"""
    d=t-a-.012*math.sin(seme*2.7)
    if d<0: return 0.
    for b,v in((.035,.85),(.075,.05),(.115,1.1),(.150,.22),(.185,.9),(.215,.45)):
        if d<b: return v
    return 1+.35*math.exp(-(d-.215)/.16)
# ------------------------------------------------------------ insegne fisiche
def opale(n,col,fumo=.030):
    """plexiglas fume': spento e' un nero lucido appena azzurrato (la cifra si intuisce soltanto), acceso diventa luce piena"""
    m,t,b=nodi(n);b.inputs["Base Color"].default_value=(fumo*.85,fumo*.95,fumo*1.15,1);b.inputs["Roughness"].default_value=.22;b.inputs["Coat Weight"].default_value=1;b.inputs["Coat Roughness"].default_value=.03;b.inputs["Emission Color"].default_value=(*col,1);b.inputs["Emission Strength"].default_value=0;m.cycles.emission_sampling="NONE";return m
class Insegna:
    """origine del vuoto P = centro delle maiuscole. s.lettere=[(vuoto, y, larghezza)] · s.alt = altezza vera delle cifre"""
    def __init__(s,nome,txt,mis,col=(.80,.90,1),est=.06,sp=.93,bis=.004,lato=None,cavi=0,luce_e=1.,barra=True,verso=(1,0,-.15)):
        s.mis=mis;s.P=vuoto(nome);av,s.W=avanzi(txt,mis,sp);s.m=[];s.lettere=[];lat=lato or mat(nome+"_lato",(.020,.021,.024),.22,.9,.4);zz=[];M=[]
        for i,(ch,(x,w)) in enumerate(zip(txt,av)):
            if ch==" ": continue
            E=figlio(vuoto(f"{nome}_l{i}",(0,x,0)),s.P);m=opale(f"{nome}_m{i}",col);f=figlio(scritta(f"{nome}_f{i}",ch,mis,m,est=.003),E);f.location.x=est-mis*.012
            g=figlio(scritta(f"{nome}_g{i}",ch,mis,lat,est=est,bis=bis),E);g.data.fill_mode="BACK";g.data.offset=bis*.5;s.m.append(m);s.lettere.append((E,x,w));M+=[f,g]
            if ch.isdigit() or not any(q.isdigit() for q in txt): zz.append(f)
        bpy.context.view_layer.update();ys=[c[1] for o in zz for c in o.bound_box];z0,z1=min(ys),max(ys);s.alt=z1-z0
        for o in M: o.location.z=-(z0+z1)/2
        l=s.luce=luce(nome+"_luce","AREA",(0,0,0),0,col,s.W,mis*.55);l.parent=s.P;l.rotation_mode="QUATERNION";l.location=(est+.03,0,0);l.rotation_quaternion=Vector(verso).to_track_quat("-Z","Y");l.visible_camera=False;l.visible_glossy=False;s.e=luce_e;s.col=col
        if barra: figlio(box(nome+"_barra",(-est-.02,0,mis*.20),(.022,s.W*.97,.030),lat,.004),s.P);figlio(box(nome+"_barra2",(-est-.02,0,-mis*.20),(.022,s.W*.97,.030),lat,.004),s.P)
        if cavi: [figlio(cil(nome+"_cavo",(-est-.02,y,mis*.20+cavi/2),.0035,cavi,lat,8),s.P) for y in(-s.W*.44,s.W*.44)]
    def accendi(s,v,forte=9.):
        """v = numero o elenco per lettera (0 spenta, 1 piena)"""
        n=len(s.m);v=[v]*n if isinstance(v,(int,float)) else v
        for m,k in zip(s.m,v): forza(m,forte*k)
        s.luce.data.energy=s.e*sum(v)/n
    def nascondi(s,k):
        for o in s.P.children_recursive: o.hide_render=k
# ------------------------------------------------------------ citta' oltre il vetro
def _facciata(n,tinta,acc,seme,f=1.):
    m,t,b=nodi(n);b.inputs["Base Color"].default_value=(*tinta,1);b.inputs["Roughness"].default_value=.5;g=t.nodes.new("ShaderNodeNewGeometry");q=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g.outputs["Position"],q.inputs[0]);nn=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g.outputs["True Normal"],nn.inputs[0])
    def M(op,a,b_=None):
        k=t.nodes.new("ShaderNodeMath");k.operation=op
        for i,v in enumerate((a,b_)):
            if v is None: continue
            if isinstance(v,(int,float)): k.inputs[i].default_value=v
            else: t.links.new(v,k.inputs[i])
        return k.outputs[0]
    u=M("ADD",M("MULTIPLY",q.outputs[0],M("ABSOLUTE",nn.outputs[1])),M("MULTIPLY",q.outputs[1],M("ABSOLUTE",nn.outputs[0])));uu=M("DIVIDE",u,1.55);vv=M("DIVIDE",q.outputs[2],3.1);fu,fv=M("FRACT",uu),M("FRACT",vv)
    d=M("MULTIPLY",M("MULTIPLY",M("GREATER_THAN",fu,.22),M("LESS_THAN",fu,.80)),M("MULTIPLY",M("GREATER_THAN",fv,.30),M("LESS_THAN",fv,.78)));d=M("MULTIPLY",d,M("LESS_THAN",M("ABSOLUTE",nn.outputs[2]),.5))
    cb=t.nodes.new("ShaderNodeCombineXYZ");t.links.new(M("FLOOR",uu),cb.inputs[0]);t.links.new(M("FLOOR",vv),cb.inputs[1]);t.links.new(M("ADD",M("MULTIPLY",M("ABSOLUTE",nn.outputs[0]),37.),seme),cb.inputs[2]);wn=t.nodes.new("ShaderNodeTexWhiteNoise");t.links.new(cb.outputs[0],wn.inputs[0])
    sc=t.nodes.new("ShaderNodeSeparateColor");t.links.new(wn.outputs[1],sc.inputs[0]);ra=rampa(t,sc.outputs[1],[(0,(1,.52,.20)),(.5,(1,.70,.38)),(.75,(1,.86,.66)),(1,(.55,.74,1))]);t.links.new(ra.outputs[0],b.inputs["Emission Color"])
    t.links.new(M("MULTIPLY",M("MULTIPLY",d,M("LESS_THAN",wn.outputs[0],acc)),M("ADD",M("MULTIPLY",M("MULTIPLY",sc.outputs[2],sc.outputs[2]),2.2*f),.10*f)),b.inputs["Emission Strength"]);m.cycles.emission_sampling="NONE";return m
def _volta():
    cie=bpy.data.materials.new("cielo_notte");cie.use_nodes=True;t=cie.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");g=t.nodes.new("ShaderNodeNewGeometry");q=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g.outputs["Position"],q.inputs[0]);k=t.nodes.new("ShaderNodeMath");k.operation="DIVIDE";k.inputs[1].default_value=300;t.links.new(q.outputs[2],k.inputs[0])
    ra=rampa(t,k.outputs[0],[(0,(.075,.060,.075)),(.10,(.030,.036,.075)),(.35,(.008,.014,.040)),(1,(.002,.004,.012))]);t.links.new(ra.outputs[0],e.inputs[0]);e.inputs[1].default_value=1.;t.links.new(e.outputs[0],o.inputs[0]);cie.cycles.emission_sampling="NONE";d=sfera("volta",(0,0,-5),420,cie,48);d.visible_shadow=False;return d
def _citta(K,nero):
    r=random.Random(21)
    fac=[_facciata(f"fac{i}",c,a,i*7.,f) for i,(c,a,f) in enumerate((((.030,.027,.025),.34,1.),((.022,.024,.030),.46,1.),((.036,.031,.026),.24,1.),((.016,.020,.028),.60,.8)))];tet=mat("tetto",(.010,.010,.012),.8)
    asf=pavimento("asfalto",(.010,.010,.012),2,giunti=False);mesh("strada",[(-160,9.8,-.12),(160,9.8,-.12),(160,300,-.12),(-160,300,-.12)],[(0,1,2,3)],asf);box("marciapiede",(0,12.0,-.06),(120,3.6,.12),muro("marc",(.05,.05,.052),3,.7))
    for fila,(y0,h0,h1,w0,w1) in enumerate(((36,9,20,9,15),(62,16,38,12,20),(105,26,74,14,26),(170,40,120,18,34))):
        x=-60-fila*45
        while x<70+fila*45:
            w=r.uniform(w0,w1);h=r.uniform(h0,h1)*(1 if r.random()>.2 else 1.35);y=y0+r.uniform(-3,6);box("casa",(x+w/2,y+7,h/2),(w-r.uniform(.4,2.5),14,h),r.choice(fac));x+=w+r.choice((0,0,2,5))
            if fila>1 and h>60: sfera("faro_rosso",(x-w/2,y+7,h+3),.55,K["citta_r"],8)
    pa=sfera("lamp0",(0,0,-50),1,K["citta_l"],12).data;bi=sfera("bia0",(0,0,-50),1,K["citta_b"],10).data;ro=sfera("ros0",(0,0,-50),1,K["citta_r"],10).data
    def pt(d,x,y,z,s): o=bpy.data.objects.new("pt",d);o.location=(x,y,z);o.scale=(s,)*3;link(o)
    for x in range(-52,60,8): cil("palo",(x,17.5,3.1),.05,6.2,nero,10);pt(pa,x,17.1,6.2,.17);pt(pa,x+4,31.5,6.2,.15)
    for i in range(22):
        x=r.uniform(-52,56);v=r.choice((0,1));y=(21.5,26.5)[v];[pt(ro if v==0 else bi,x+d,y+r.uniform(-.3,.3),.72,.085 if v==0 else .10) for d in(0,1.4)]
    for i in range(7): x=-44+i*15+r.uniform(-3,3);box("ins",(x,35.0,3.5),(r.uniform(3,6),.2,r.uniform(.5,.9)),r.choice(K["citta_i"]))
    # alberi del viale: tronco e chioma scura che taglia le luci
    fo=mat("chioma",(.010,.016,.009),.8)
    for x in range(-48,56,8):
        cil("tronco",(x+3.6,14.2,1.4),.07,2.9,nero,8)
        for j in range(5): s=sfera("chioma",(x+3.6+r.uniform(-.6,.6),14.2+r.uniform(-.5,.5),3.4+r.uniform(-.5,.9)),r.uniform(.5,.85),fo,10);s.scale=(1,1,r.uniform(.7,1.1))
# ------------------------------------------------------------ il salone
def _pav(n):
    """lastre grandi di gres grafite lucidato: riflesso netto, fughe sottilissime, venature e aloni appena visibili"""
    m,t,b=nodi(n);g=t.nodes.new("ShaderNodeNewGeometry");P=g.outputs["Position"];a=rumore(t,.45,4,.6,P);f=rumore(t,5.5,4,.65,P)
    mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Rotation"].default_value[2]=.6;mp.inputs["Scale"].default_value=(.5,2.6,1);t.links.new(P,mp.inputs[0]);w=rumore(t,.9,4,.7,mp.outputs[0]);w.inputs["Distortion"].default_value=1.6
    r0=rampa(t,w.outputs[0],[(.44,(.013,.0135,.0155)),(.50,(.030,.031,.034)),(.56,(.015,.0155,.0175))])
    r1=rampa(t,a.outputs[0],[(.38,.030),(.66,.105)]);ma=t.nodes.new("ShaderNodeMath");ma.operation="MULTIPLY_ADD";ma.inputs[1].default_value=.05;t.links.new(f.outputs[0],ma.inputs[0]);t.links.new(r1.outputs[0],ma.inputs[2])
    br=t.nodes.new("ShaderNodeTexBrick");br.offset=.5;br.inputs["Scale"].default_value=1;br.inputs["Brick Width"].default_value=2.8;br.inputs["Row Height"].default_value=1.4;br.inputs["Mortar Size"].default_value=.0028;br.inputs["Mortar Smooth"].default_value=.2;br.inputs["Color1"].default_value=(1,1,1,1);br.inputs["Color2"].default_value=(.80,.81,.83,1);br.inputs["Mortar"].default_value=(.10,.10,.10,1);t.links.new(P,br.inputs["Vector"])
    mm=t.nodes.new("ShaderNodeMix");mm.data_type="RGBA";mm.blend_type="MULTIPLY";mm.inputs[0].default_value=1;t.links.new(r0.outputs[0],mm.inputs[6]);t.links.new(br.outputs["Color"],mm.inputs[7]);t.links.new(mm.outputs[2],b.inputs["Base Color"]);t.links.new(ma.outputs[0],b.inputs["Roughness"]);b.inputs["IOR"].default_value=1.75
    return m
def _pianta(pos,h,vaso,vd,r,n=26):
    """pianta alta da interni: ciuffo di foglie lunghe che si aprono"""
    x0,y0,z0=pos;cil("vaso_g",(x0,y0,z0+.24),.20,.48,vaso,40,r2=.24);vv=[];ff=[]
    for i in range(n):
        a=i*2.4+r.uniform(-.3,.3);hh=h*(.55+.45*r.random());inc=.18+.42*r.random();b=len(vv)
        for k in range(10):
            u=k/9;rr=.03+inc*hh*u*u*.8;wd=.040*math.sin(math.pi*min(1,u*.92+.08))**.7+.002;cx,cy=math.cos(a)*rr,math.sin(a)*rr;z=hh*(u-.18*u*u*u*inc*2.2);vv+=[(cx-math.sin(a)*wd,cy+math.cos(a)*wd,z),(cx-math.cos(a)*.010,cy-math.sin(a)*.010,z-.004),(cx+math.sin(a)*wd,cy-math.cos(a)*wd,z)]
            if k: q=b+k*3;ff+=[(q-3,q-2,q+1,q),(q-2,q-1,q+2,q+1)]
    o=mesh("fogliame",vv,ff,vd,liscio=True);o.location=(x0,y0,z0+.44);return o
def costruisci(S,sfondo_auto=True,protagonista=True,ruote=True,marchio=True,fuori=True):
    K={};H=4.9;r=random.Random(7);nero=mat("metnero",(.012,.012,.013),.42,.6);al=mat("allum",(.030,.030,.032),.35,.8);K["lat"]=mat("lato_s",(.015,.016,.018),.25,.8,.5)
    for k,c,s in(("citta_l",(1,.62,.30),30),("citta_r",(1,.03,.02),12),("citta_b",(.95,.95,1),22)): K[k]=emis(k,c,s);K[k].cycles.emission_sampling="NONE"
    K["citta_i"]=[emis(f"citta_i{i}",c,5) for i,c in enumerate(((.12,.36,1),(1,.85,.7),(.55,.25,1)))]
    for m in K["citta_i"]: m.cycles.emission_sampling="NONE"
    mesh("pavimento",[(-10.2,-11,0),(24,-11,0),(24,9.62,0),(-10.2,9.62,0)],[(0,1,2,3)],_pav("pav"))
    scu=muro("cemento",(.040,.041,.045),2.2,.6,.18);sof=mat("soffitto",(.006,.006,.0065),.9);mesh("soffitto",[(-13,-11,H+.55),(-13,9.6,H+.55),(24,9.6,H+.55),(24,-11,H+.55)],[(0,1,2,3)],sof);box("muro_d",(5,-10.95,2.7),(38,.2,5.6),scu);box("muro_f",(24,-1,2.7),(.2,22,5.6),scu)
    # doghe di noce con la fascia calda sopra e sotto (piacciono al cliente: restano loro)
    leg,t,b=nodi("noce");g=t.nodes.new("ShaderNodeNewGeometry");mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(9,9,.7);t.links.new(g.outputs["Position"],mp.inputs[0]);f=rumore(t,3,4,.65,mp.outputs[0]);r0=rampa(t,f.outputs[0],[(.3,(.040,.019,.010)),(.7,(.150,.076,.038))]);t.links.new(r0.outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.42
    box("fondo",(-10.2,-.7,2.75),(.1,20.6,5.6),nero);vs=[];fs=[]
    for i in range(127):
        y=-10.8+i*.16;n=len(vs);x0,x1=-10.15,-10.02;w=.092;vs+=[(x0,y,.35),(x1,y,.35),(x1,y+w,.35),(x0,y+w,.35),(x0,y,4.36),(x1,y,4.36),(x1,y+w,4.36),(x0,y+w,4.36)];fs+=[(n,n+1,n+5,n+4),(n+1,n+2,n+6,n+5),(n+2,n+3,n+7,n+6),(n+4,n+5,n+6,n+7)]
    mesh("doghe",vs,fs,leg);caldo=emis("fascia",(1,.60,.30),0);caldo.cycles.emission_sampling="NONE";K["lampade"]=[caldo];box("fascia_b",(-9.99,-.7,.27),(.03,20.4,.045),caldo);box("fascia_a",(-9.99,-.7,4.44),(.03,20.4,.045),caldo);box("cassf",(-10.03,-.7,4.52),(.16,20.4,.10),nero);box("cassb",(-10.03,-.7,.12),(.16,20.4,.24),nero)
    K["wash"]=[luce("wash_a","AREA",(-9.80,-.7,4.40),0,(1,.58,.28),20.2,.07,guarda=(-10.10,-.7,1.2)),luce("wash_b","AREA",(-9.80,-.7,.32),0,(1,.58,.28),20.2,.07,guarda=(-10.10,-.7,3.2))]
    # vetrata a tutta altezza: montanti sottili ogni 3 m, citta' vera dietro
    for x in np.arange(-10,24,3.0): box("mont",(x,9.5,2.7),(.055,.14,5.5),nero)
    for z in(.05,4.98): box("trav",(7,9.5,z),(34,.16,.10),nero)
    mesh("vetrata",[(-10.2,9.5,0),(24,9.5,0),(24,9.5,5.2),(-10.2,9.5,5.2)],[(0,1,2,3)],vetro("vetrata",(.90,.95,1),.02));_volta()
    if fuori: _citta(K,nero)
    # soffitto: baffle neri che danno profondita' e quattro file di luce a tratti (si accendono in sequenza)
    vs=[];fs=[]
    for i in range(46):
        y=-10.6+i*.44;n=len(vs);vs+=[(x,y+d,z) for x in(-10,23.5) for d in(0,.035) for z in(H-.10,H+.22)];fs+=[(n,n+1,n+5,n+4),(n+2,n+3,n+7,n+6),(n,n+2,n+6,n+4),(n,n+1,n+3,n+2)]
    mesh("baffle",vs,fs,mat("baffle",(.013,.013,.014),.7));K["arch"]=[emis(f"arch{i}",(.90,.95,1),0) for i in range(len(XL))]
    for m in K["arch"]: m.cycles.emission_sampling="NONE"
    for y in YL:
        box("prof",(XL[5],y,ZL+.035),(22.6,.075,.060),nero,.004)
        for i,x in enumerate(XL): box("tratto",(x,y,ZL),(1.99,.045,.020),K["arch"][i])
        for x in XL[::2]: cil("cavo",(x+1,y,ZL+.33),.0035,.56,nero,6)
    K["lin"]=[luce("lin","AREA",(0,y,ZL-.03),0,(.90,.95,1),20,.10,guarda=(0,y*.9,0)) for y in(-1.6,1.6)]
    for l in K["lin"]: l.rotation_quaternion=Quaternion((1,0,0,0));l.data.size=22;l.data.size_y=.10
    K["faretti"]=emis("faretti",(1,.86,.68),0)
    for y in(-7.6,-3.2,3.2,6.9):
        box("binario",(3,y,H-.16),(25,.04,.04),nero)
        for x in np.arange(-8.6,13,2.6): o=cil("far",(x,y,H-.30),.045,.17,nero,16);o.rotation_euler=(.42 if y<0 else -.42,.12,0);d=cil("farl",(x+.012,y+(.038 if y<0 else -.038),H-.387),.037,.008,K["faretti"],16);d.rotation_euler=o.rotation_euler
    # lame a pavimento ai lati della protagonista
    K["terra"]=emis("terra",(.30,.50,1),0);K["terra"].cycles.emission_sampling="NONE";K["terral"]=[]
    for s in(-1,1): box("lama_t",(0,s*1.50,.002),(5.6,.026,.006),K["terra"]);box("canal",(0,s*1.50,.001),(5.66,.055,.003),nero);K["terral"].append(luce("terral","AREA",(0,s*1.50,.02),0,(.32,.52,1),5.6,.05,guarda=(0,s*.95,.6)))
    # colonne
    for x in(-6.6,8.8): box("col",(x,-7.9,2.7),(.50,.50,5.5),scu,.015);box("col",(x,8.3,2.7),(.50,.50,5.5),scu,.015)
    # auto
    K["auto"]=None;K["m"]={}
    def porta(k,loc,rz,**o):
        P,D=getattr(AU,k)(**o);P.location=loc;P.rotation_euler.z=rz;K["m"][k]=(P,D);return P,D
    if protagonista: P,D=porta("classe_g",(0,0,0),0);D["sterza"](-.32);[setattr(q.rotation_euler,"y",.6) for q in D["ruote"]];K["auto"]=dict(P=P,D=D,ob=D["ob"],col=D["col"])
    if sfondo_auto: P,D=porta("q7",(-4.0,-3.05,0),.34);D["sterza"](.25);P,D=porta("tt",(-3.1,3.35,0),-.42);D["sterza"](-.25)
    # luci sulle auto di fondo + servizio (stesse voci del vecchio salone)
    K["dietro"]=[luce("dietro","AREA",(-3.0,-3.0,4.1),0,(1,.95,.88),3.4,.8,guarda=(-4.0,-3.05,0)),luce("dietro2","AREA",(-2.5,3.0,4.1),0,(.92,.96,1),3.2,.8,guarda=(-3.1,3.35,0))]
    K["fill"]=luce("riemp","AREA",(-7,-1,4.2),0,(.45,.62,1),6,1.5,guarda=(0,0,.6));K["bordo"]=luce("bordo","AREA",(-3.6,-5.2,3.4),0,(.85,.92,1),3.5,.6,guarda=(0,0,.8));K["bordo2"]=luce("bordo2","AREA",(3.0,5.4,2.6),0,(1,.72,.45),3.0,.5,guarda=(.6,0,.8));K["muso"]=luce("muso","AREA",(5.6,1.9,3.3),0,(.9,.95,1),2.6,.8,guarda=(1.9,0,.5))
    K["fianco"]=luce("fianco","AREA",(.7,-3.7,1.35),0,(.90,.95,1),6.4,.16,guarda=(.9,-.8,.55))
    # parete delle ruote (solo riflessi e bordo sinistro): mensole illuminate
    K["led_ruote"]=emis("led_ruote",(.80,.90,1),0);K["led_ruote"].cycles.emission_sampling="NONE"
    if ruote:
        q=next((o for o in(K["auto"]["ob"] if K["auto"] else []) if o.name.startswith("Wheel_0_0")),None);box("mens",(-1.2,-10.68,.62),(9.6,.35,.05),nero)
        for z in(.72,1.72,2.72,3.72): box("ledr",(-1.2,-10.80,z),(9.6,.03,.03),K["led_ruote"])
        if q:
            for i in range(7):
                for z in(1.18,2.18,3.18): o=bpy.data.objects.new("ruota_muro",q.data);link(o);o.matrix_world=Matrix.Translation((-5+i*1.25,-10.58,z))@Matrix.Rotation(r.uniform(0,6),4,"Y")@Matrix.Scale(.92,4)
    # accoglienza: bancone, poltrone, piante
    K["ban_led"]=emis("banled",(.35,.58,1),0);K["ban_led"].cycles.emission_sampling="NONE";box("banco",(-7.6,7.4,.55),(.9,2.6,1.1),mat("bancone",(.02,.02,.022),.18,0,.6),.02);box("banco_top",(-7.6,7.4,1.12),(1.0,2.7,.04),leg,.01);box("ban_led",(-7.13,7.4,.09),(.02,2.4,.03),K["ban_led"])
    vd=mat("foglia_s",(.020,.060,.024),.36);va=mat("vaso_s",(.045,.046,.050),.55)
    for pos,h in(((-9.1,1.55,0),1.7),((-9.1,-7.6,0),1.9),((-9.2,8.6,0),2.0),((2.6,8.7,0),1.8)): _pianta(pos,h,va,vd,r)
    # colonnine col prezzo accanto alle auto di fondo
    K["tot"]=emis("totem",(1,1,1),0);K["tot"].cycles.emission_sampling="NONE"
    for (x,y,p_,yaw) in((-1.55,-3.95,"27.900 €",-.30),(-1.35,4.05,"19.800 €",.30)):
        e=vuoto("tot",(x,y,0),(0,0,yaw));figlio(box("pal",(0,0,.62),(.05,.46,1.24),nero,.01),e);pl=figlio(piano("plh",.40,.62,mat("nerov",(.006,.006,.007),.08)),e);pl.location=(.028,0,.88);s=figlio(scritta("pr",p_,.082,K["tot"]),e);s.location=(.031,0,1.02);s=figlio(scritta("pr2","in salone",.045,K["tot"],500),e);s.location=(.031,0,.90)
    # marchio Skovo retroilluminato sulle doghe
    K["marchio"]=emis("marchio",(.93,.96,1),0);K["marchio"].cycles.emission_sampling="NONE";K["marchio_ob"]=[]
    if marchio:
        k=.030;E=vuoto("marchio",(-9.93,0,3.35))
        for q in([(9,5),(34,5),(30,13),(5,13)],[(7,16),(32,16),(28,24),(3,24)],[(5,27),(30,27),(26,35),(1,35)]):
            pt=[((x-17.5)*k-1.62,(20-y)*k) for x,y in q];n=4;vs=[(d,a,b_) for d in(-.03,.03) for a,b_ in pt];o=figlio(mesh("mk",vs,[(4,7,6,5),(0,1,2,3)]+[(i,(i+1)%4,(i+1)%4+4,i+4) for i in range(4)],K["marchio"]),E);K["marchio_ob"].append(o)
        o=figlio(scritta("mk_t","Skovo",1.12,K["marchio"],700,est=.03,al="LEFT"),E);o.location=(0,-.92,.01);K["marchio_ob"].append(o)
    # voci del vecchio salone che altri accendono: qui innocue o rimandate alle luci nuove
    K["telo"]=emis("telo",(1,1,1),0);K["barre"]=[emis(f"barra{i}",(1,1,1),0) for i in range(4)];K["fari"]=K["auto"]["D"]["fari"]["luci"] if K["auto"] else [];K["fili"]=dict(lama=K["auto"]["D"]["fari"]["anello"],lente=K["auto"]["D"]["fari"]["lente"]) if K["auto"] else dict(lama=emis("lama",(1,1,1),0),lente=emis("lente",(1,1,1),0))
    vo=bpy.data.materials.new("nebbia");vo.use_nodes=True;t=vo.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");n=t.nodes.new("ShaderNodeVolumeScatter");n.inputs["Density"].default_value=.0;K["dens"]=n.inputs["Density"];t.links.new(n.outputs[0],o.inputs["Volume"]);K["neb"]=box("nebbia",(3.6,0,1.45),(.01,.01,.01),nero);K["neb"].hide_render=True
    pm=emis("polvere",(.8,.9,1),0);pm.cycles.emission_sampling="NONE";K["polvere"]=pm;K["gr"]=[]
    for m in(K["faretti"],K["fili"]["lama"],K["fili"]["lente"],K["telo"],*K["barre"]): m.cycles.emission_sampling="NONE"
    for l in [*K["wash"],*K["lin"],*K["terral"],*K["dietro"],K["fill"],K["bordo"],K["bordo2"],K["muso"]]: l.visible_camera=False;l.visible_glossy=False
    K["fianco"].visible_camera=False;K["fianco"].visible_glossy=True;livelli(K);return K
def esterno(K):
    """il salone visto da fuori: gronda nera con filo caldo, lucernari, pannelli solari, insegna sul tetto, piazzale bagnato con le guide di luce. accendi con luci_esterno(K,liv)"""
    nero=mat("est_nero",(.010,.010,.011),.30,.7);gh=muro("est_tetto",(.018,.019,.021),1.2,.9,.2);E=lambda n,c:(lambda m:(setattr(m.cycles,"emission_sampling","NONE"),m)[1])(emis(n,c,0))
    box("gronda",(7,.15,5.78),(36.8,24.7,.44),nero,.03);box("est_tetto",(7,.15,6.02),(36.2,24.1,.05),gh);[box("parapetto",c,d,nero) for c,d in(((7,12.42,6.12),(36.8,.14,.30)),((7,-12.12,6.12),(36.8,.14,.30)),((-11.33,.15,6.12),(.14,24.7,.30)),((25.33,.15,6.12),(.14,24.7,.30)))]
    K["gronda"]=E("gronda_l",(1,.62,.32));box("filo_g",(7,12.36,5.545),(36.4,.06,.03),K["gronda"]);[box("filo_g",(x,.15,5.545),(.06,24.3,.03),K["gronda"]) for x in(-11.25,25.25)]
    K["lucer"]=E("lucernari",(.74,.87,1))
    for y in(-9.2,-4.75,-1.6,1.6,4.75,9.2): box("luc_c",(7,y,6.10),(31.4,.86,.14),nero,.01);box("luc",(7,y,6.172),(31.0,.60,.01),K["lucer"])
    so=mat("solare",(.006,.010,.030),.10,.3,1)
    for y0 in(-7.0,7.0):
        for i in range(12):
            for j in(-.62,.62): q=box("pannello",(-7.2+i*2.58,y0+j,6.26),(2.3,1.06,.04),so,.01);q.rotation_euler.x=.16
    for x,y in((-9.4,0),(23.4,-.4),(23.4,3.0)): box("clima",(x,y,6.6),(1.7,1.9,1.1),mat("clima",(.10,.10,.105),.5),.04)
    K["ins_t"]=E("insegna_tetto",(.90,.95,1));P=vuoto("insegna_tetto",(7,12.05,7.22),(0,0,math.pi/2));k=.052
    for q in([(9,5),(34,5),(30,13),(5,13)],[(7,16),(32,16),(28,24),(3,24)],[(5,27),(30,27),(26,35),(1,35)]):
        pt=[((x-17.5)*k-3.55,(20-y)*k) for x,y in q];vs_=[(d,a,b_) for d in(-.06,.06) for a,b_ in pt];figlio(mesh("ti_m",vs_,[(4,7,6,5),(0,1,2,3)]+[(i,(i+1)%4,(i+1)%4+4,i+4) for i in range(4)],K["ins_t"]),P)
    o=figlio(scritta("ti_t","Skovo",2.15,K["ins_t"],700,est=.06,al="LEFT"),P);o.location=(0,-2.2,.0);[figlio(box("ti_p",(-.12,y,-.72),(.05,.05,.95),nero),P) for y in(-4.2,-2.6,-1.4,0,1.4,2.8,4.1)]
    pz=pavimento("piazzale",(.016,.016,.018),1.5);mesh("piazzale",[(-20,9.62,-.015),(34,9.62,-.015),(34,21.6,-.015),(-20,21.6,-.015)],[(0,1,2,3)],pz);box("cordolo",(-7,21.7,-.03),(24,.22,.12),muro("cord",(.09,.09,.09),4,.8));box("cordolo",(21.5,21.7,-.03),(23,.22,.12),bpy.data.materials["cord"])
    K["guide"]=E("guide",(.20,.44,1));[box("guida",(7+s*1.75,16.0,-.008),(.055,12.0,.012),K["guide"]) for s in(-1,1)]
    K["l_gr"]=luce("l_gronda","AREA",(7,11.4,5.5),0,(1,.72,.46),35,.5,guarda=(7,14.5,0));K["l_gr"].visible_camera=False
def luci_esterno(K,liv=1.):
    forza(K["gronda"],9*liv);forza(K["lucer"],2.6*liv);forza(K["ins_t"],7*liv);forza(K["guide"],7*liv);K["l_gr"].data.energy=1500*liv
def livelli(K,arch=1.,doghe=1.,citta=1.,dietro=1.,bordo=1.,bordo2=1.,fill=1.,muso=1.,terra=1.,ruote=1.,totem=1.,banco=1.,faretti=1.,marchio=1.,fianco=0.):
    """tutte le luci del salone. arch: numero o funzione di x (metri, dal fondo -10 verso chi guarda +12): i tratti si accendono uno per uno e la luce sull'auto segue"""
    f=arch if callable(arch) else (lambda x:arch);v=[f(x) for x in XL]
    for m,k in zip(K["arch"],v): forza(m,11*k)
    tot=sum(v);med=tot/len(v)
    for l in K["lin"]:
        c=sum(x*k for x,k in zip(XL,v))/max(tot,1e-6) if tot>1e-6 else 0;w=(sum(k*(x-c)**2 for x,k in zip(XL,v))/max(tot,1e-6))**.5 if tot>1e-6 else 1;l.location.x=c;l.data.size=max(1.5,min(23,w*3.46+1.2));l.data.energy=430*med
    forza(K["lampade"][0],7*doghe);[setattr(l.data,"energy",130*doghe) for l in K["wash"]]
    forza(K["citta_l"],30*citta);forza(K["citta_r"],12*citta);forza(K["citta_b"],22*citta)
    for l in K["dietro"]: l.data.energy=170*dietro
    K["bordo"].data.energy=230*bordo;K["bordo2"].data.energy=120*bordo2;K["fill"].data.energy=70*fill;K["muso"].data.energy=60*muso;forza(K["terra"],5*terra);[setattr(l.data,"energy",16*terra) for l in K["terral"]]
    forza(K["led_ruote"],4*ruote);forza(K["tot"],2*totem);forza(K["ban_led"],5*banco);forza(K["faretti"],20*faretti);forza(K["marchio"],2.6*marchio);K["fianco"].data.energy=60*fianco;K["fianco"].hide_render=fianco<=0
def rumore_leggero():
    for m in bpy.data.materials:
        if m.node_tree:
            for n in m.node_tree.nodes:
                if n.type=="TEX_NOISE" and n.inputs["Detail"].default_value>4: n.inputs["Detail"].default_value=4
class Salone:
    """base per le riprese nel salone: S, cam, K gia' pronti; la ripresa scrive TR (Traccia), muovi e luci"""
    def __init__(s,w,h,sp,blur=True,**k):
        S=s.S=reset();cicli(S,w,h,sp,blur=blur);s.K=costruisci(S,**k);b=mondo(S,None,0,(0,0,0));S.world.cycles.sampling_method="NONE";c=bpy.data.cameras.new("c");s.cam=link(bpy.data.objects.new("c",c));S.camera=s.cam;c.clip_start=.01;c.clip_end=1200;c.dof.aperture_blades=8;s.schermi={};rumore_leggero()
    VOLO="s02"
    def camera(s,t): metti(s.cam,vs.posa(s.VOLO,t))
    def muovi(s,t): s.camera(t);return [s.cam]
    def luci(s,t): livelli(s.K)
