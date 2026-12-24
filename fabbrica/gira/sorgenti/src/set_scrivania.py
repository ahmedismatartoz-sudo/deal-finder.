"""set_scrivania.py · la scrivania del film, livello spot.   from set_scrivania import *  →  class Rip(Scriv): …
Scriv(w,h,sp, ora="sera"|"notte2", telefoni=1|5, tablet=False|True, sfera=False|True, lampada=True, auto=True)
Nomi, misure e coordinate: NOTE.md. Comandi che si possono cambiare (numero, funzione di t, lista di 5 per i telefoni):
 luce_monitor luce_telefono luce_tablet colore_monitor colore_telefono colore_tablet · luce_led luce_lampada luce_sala luce_tasti
Schermi: s.schermi{nome: piano}.  s.C=s.D = tappe della telecamera, s.F = tappe del fuoco (facoltative)."""
from scrivania import *
import set_salone
TX="/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/film3/src/tex_set"
# ------------------------------------------------------------ geometrie a spigolo tondo, normali esatte (niente faccette)
def _rr(w,h,r,seg):
    r=min(max(r,1e-5),w/2-1e-6,h/2-1e-6);a=np.radians(np.concatenate([np.linspace(k,k+90,seg+1) for k in(0,90,180,270)]));c=np.repeat(np.array([(1,1),(-1,1),(-1,-1),(1,-1)],float),seg+1,0)*np.array([w/2-r,h/2-r]);n=np.stack([np.cos(a),np.sin(a)],1);return c+n*r,n
def anelli(L,seg=8,tappi=(True,True)):
    """L = anelli (w,h,raggio,quota,n_asse,n_fuori[,cx,cy]) → vertici (a,b,quota), facce, normali, indice d'anello di ogni faccia"""
    V=[];N=[];F=[];I=[];m=4*(seg+1)
    for q in L:
        P,n=_rr(q[0],q[1],q[2],seg);c=q[6:8] if len(q)>6 else (0,0);V.append(np.column_stack([P[:,0]+c[0],P[:,1]+c[1],np.full(m,q[3])]));k=math.hypot(q[4],q[5]) or 1;N.append(np.column_stack([n*q[5]/k,np.full(m,q[4]/k)]))
    for i in range(len(L)-1):
        for j in range(m): k=(j+1)%m;F.append((i*m+j,i*m+k,(i+1)*m+k,(i+1)*m+j));I.append(i)
    if tappi[0]: F.append(tuple(range(m-1,-1,-1)));I.append(0)
    if tappi[1]: b=(len(L)-1)*m;F.append(tuple(range(b,b+m)));I.append(len(L)-2)
    return np.concatenate(V),F,np.concatenate(N),I
def _asse(P,asse):
    return P[:,[2,0,1]] if asse=="x" else (P if asse=="z" else P[:,[1,2,0]])
def corpo(n,V,F,N,m,asse="x",mi=None,uv=None,col=None):
    """mesh liscia con normali date; m = materiale o lista, mi = indice materiale per faccia"""
    V=_asse(np.asarray(V,float),asse);N=_asse(np.asarray(N,float),asse);me=bpy.data.meshes.new(n);me.from_pydata([tuple(v) for v in V],[],F);me.update()
    for q in(m if isinstance(m,(list,tuple)) else [m]): me.materials.append(q)
    if mi is not None: me.polygons.foreach_set("material_index",mi)
    me.polygons.foreach_set("use_smooth",[True]*len(me.polygons));me.normals_split_custom_set_from_vertices([tuple(v) for v in N])
    if uv is not None: l=me.uv_layers.new();l.data.foreach_set("uv",np.asarray(uv,np.float32)[np.array([k for f in F for k in f])].ravel())
    return link(bpy.data.objects.new(n,me),col)
def prof(w,h,sp,r,b,b2=None,bs=4):
    b2=b if b2 is None else b2;L=[]
    for i in range(bs+1): f=math.pi/2*i/bs;d=b2*(1-math.sin(f));L.append((w-2*d,h-2*d,r-d,-sp/2+b2*(1-math.cos(f)),-math.cos(f),math.sin(f)))
    for i in range(bs,-1,-1): f=math.pi/2*i/bs;d=b*(1-math.sin(f));L.append((w-2*d,h-2*d,r-d,sp/2-b*(1-math.cos(f)),math.cos(f),math.sin(f)))
    return L
def solido(n,w,h,sp,r,b,m,b2=None,asse="x",c=None,seg=8,bs=4,rz=0,P=None,uvf=None):
    """lastra w×h spessa sp, angoli raggio r, spigoli raccordati b (davanti/sopra) e b2 (dietro/sotto). asse x = guarda +X (w su Y, h su Z) · asse z = distesa (w su X, h su Y)"""
    V,F,N,_=anelli(prof(w,h,sp,r,b,b2,bs),seg);o=corpo(n,V,F,N,m,asse,uv=uvf(V) if uvf else None)
    if c is not None: o.location=c
    o.rotation_euler.z=rz
    return figlio(o,P) if P else o
def tornio(n,pr,m,N=64,c=(0,0,0),liscia=True):
    """giro completo di un profilo (r,z), normali calcolate dal profilo"""
    pr=np.array(pr,float);d=np.gradient(pr,axis=0);nr=np.stack([d[:,1],-d[:,0]],1);nr/=np.linalg.norm(nr,axis=1)[:,None]+1e-12;a=np.arange(N)*2*math.pi/N;V=[];Q=[];F=[]
    for (r,z),(x,y) in zip(pr,nr): V.append(np.column_stack([r*np.cos(a),r*np.sin(a),np.full(N,z)]));Q.append(np.column_stack([x*np.cos(a),x*np.sin(a),np.full(N,y)]))
    for i in range(len(pr)-1):
        for j in range(N): k=(j+1)%N;F.append((i*N+j,i*N+k,(i+1)*N+k,(i+1)*N+j))
    o=corpo(n,np.concatenate(V),F,np.concatenate(Q),m,"z");o.location=c;return o
def curva(P,n=60):
    """punti morbidi (Catmull-Rom) da poche tappe"""
    P=np.array(P,float);P=np.vstack([2*P[0]-P[1],P,2*P[-1]-P[-2]]);R=[]
    for q in np.linspace(0,len(P)-3-1e-6,n): i=int(q);u=q-i;a,b,c,d=P[i:i+4];R.append(tuple(.5*((2*b)+(-a+c)*u+(2*a-5*b+4*c-d)*u*u+(-a+3*b-3*c+d)*u**3)))
    return R
def val(x,t,i=None):
    if isinstance(x,(list,)) and i is not None: x=x[i]
    if callable(x):
        try: return x(t,i) if x.__code__.co_argcount>1 else x(t)
        except AttributeError: return x(t)
    return x
# ------------------------------------------------------------ materiali
def metallo(n,col=(.56,.57,.59),r=.30,grana=900,forte=.05):
    """alluminio anodizzato microsabbiato: grana finissima e impronte leggere, si vedono solo nel riflesso (tutto da immagini: veloce)"""
    m,t,b=nodi(n);b.inputs["Base Color"].default_value=(*col,1);b.inputs["Metallic"].default_value=1;tc=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(18,18,18);t.links.new(tc,mp.inputs[0])
    d=img(t,"dita.png",mp.outputs[0]);d.projection="BOX";d.projection_blend=.1;ma=t.nodes.new("ShaderNodeMath");ma.operation="MULTIPLY_ADD";t.links.new(d.outputs[0],ma.inputs[0]);ma.inputs[1].default_value=.0;ma.inputs[2].default_value=r;t.links.new(ma.outputs[0],b.inputs["Roughness"])
    if grana: m2=t.nodes.new("ShaderNodeMapping");m2.inputs["Scale"].default_value=(26,26,26);t.links.new(tc,m2.inputs[0]);g=img(t,"sabbia.png",m2.outputs[0]);g.projection="BOX";g.projection_blend=.1;bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=forte*4;bu.inputs["Distance"].default_value=.0002;t.links.new(g.outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"])
    return m
def sfuma(n,cols,s,asse=1,a=-.35,b=.38):
    """luce propria che sfuma da un colore all'altro lungo un asse del mondo"""
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");g=t.nodes.new("ShaderNodeNewGeometry");x=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g.outputs["Position"],x.inputs[0]);q=t.nodes.new("ShaderNodeMapRange");q.inputs[1].default_value=a;q.inputs[2].default_value=b;t.links.new(x.outputs[asse],q.inputs[0]);r=rampa(t,q.outputs[0],[(i/(len(cols)-1),c) for i,c in enumerate(cols)]);t.links.new(r.outputs[0],e.inputs[0]);e.inputs[1].default_value=s;t.links.new(e.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE";return m
def img(t,f,vec=None,nc=True,est="REPEAT"):
    i=t.nodes.new("ShaderNodeTexImage");i.image=bpy.data.images.load(f if f[0]=="/" else f"{TX}/{f}",check_existing=True);i.extension=est;i.interpolation="Linear"
    if nc: i.image.colorspace_settings.name="Non-Color"
    if vec: t.links.new(vec,i.inputs[0])
    return i
def noce():
    """noce massello a doghe, vernice opaca: colore, ruvidita' e pori da immagini a 3 px/mm (src/tex_set/fai.py), UV sul piano che girano sullo spigolo"""
    m,t,b=nodi("noce_tavolo");uv=t.nodes.new("ShaderNodeTexCoord").outputs["UV"];c=img(t,"noce_C.jpg",uv,False,"MIRROR");hs=t.nodes.new("ShaderNodeHueSaturation");hs.inputs["Saturation"].default_value=1.06;hs.inputs["Value"].default_value=.80;t.links.new(c.outputs[0],hs.inputs["Color"]);t.links.new(hs.outputs[0],b.inputs["Base Color"]);r=img(t,"noce_R.png",uv,True,"MIRROR");t.links.new(r.outputs[0],b.inputs["Roughness"])
    bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.35;bu.inputs["Distance"].default_value=.0005;q=img(t,"noce_B.png",uv,True,"MIRROR");t.links.new(q.outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);b.inputs["IOR"].default_value=1.52;return m
def legno_v(X):
    leg,t,b=nodi("rovere");g=t.nodes.new("ShaderNodeNewGeometry");mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(26,1.6,26);t.links.new(g.outputs["Position"],mp.inputs[0]);f=rumore(t,2.2,4,.65,mp.outputs[0]);f2=rumore(t,9,4,.6,g.outputs["Position"]);r0=rampa(t,f.outputs[0],[(.30,(.030,.015,.008)),(.70,(.115,.058,.028))]);t.links.new(r0.outputs[0],b.inputs["Base Color"]);r1=rampa(t,f2.outputs[0],[(.35,.22),(.7,.42)]);t.links.new(r1.outputs[0],b.inputs["Roughness"]);bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.12;bu.inputs["Distance"].default_value=.002;t.links.new(f.outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return leg
ROWS=["\\ 1 2 3 4 5 6 7 8 9 0 ' ì ⌫:2","tab:1.5 Q W E R T Y U I O P è + ↵:1.5","blocco:1.75 A S D F G H J K L ò à ù invio:1.25","⇧:1.25 < Z X C V B N M , . - maiusc:2.75","ctrl:1.25 fn:1.25 alt:1.25  :6.25 alt:1.25 fn:1.25 cmd:1.25 ctrl:1.25"]
def tasti():
    """[(testo, y, x, larghezza)] nel piano della tastiera; passo 23,2 × 23,5 mm"""
    R=[]
    for i,q in enumerate(ROWS):
        y=-.174;q=q.replace("  :6.25"," §:6.25")
        for k in q.split(" "):
            a,_,w=k.partition(":") if len(k)>1 else (k,"","");w=float(w or 1)*.0232;R.append(("" if a=="§" else a,y+w/2,.047-i*-.0+(0)-i*.0235 if False else -.047+i*.0235,w));y+=w
    return R
class Scriv(Scrivania):
    """t = secondi del film, libero"""
    def __init__(s,w,h,sp,blur=None,ora="sera",telefoni=1,tablet=False,sfera=False,lampada=True,auto=True,marchio=False,**k):
        S=s.S=reset();cicli(S,w,h,sp,blur=(sp>5 if blur is None else blur));S.cycles.use_light_tree=True;K=s.K=set_salone.costruisci(S,sfondo_auto=auto,protagonista=auto,ruote=False,marchio=marchio);mondo(S,None,0,(0,0,0));S.world.cycles.sampling_method="NONE"
        for k in("fill","bordo","bordo2","muso"): K[k].visible_glossy=True
        s.zoom=1;s.F=None;s.ora=ora;s.notte=ora=="notte2"
        c=bpy.data.cameras.new("c");s.cam=link(bpy.data.objects.new("c",c));S.camera=s.cam;c.clip_start=.01;c.clip_end=1200;c.dof.aperture_blades=8
        X,Z=s.X,s.Z=5.7,.745;s.schermi={};s.mobili=[];s.pann={}
        s.luce_monitor=.6;s.luce_telefono=.55;s.luce_tablet=.55;s.colore_monitor=(.42,.60,1);s.colore_telefono=(.40,.58,1);s.colore_tablet=(.50,.64,1);s.luce_led=1;s.luce_lampada=0 if s.notte else 1;s.luce_sala=1;s.luce_tasti=1;s.luce_marchio=1;s.luce_alta=1
        s.materiali();s.tavolo();s.monitor();s.tastiera();s.oggetti(telefoni,tablet)
        if telefoni==5:
            for i in range(1,6): s.telefono(f"telefono{i}",(X+.43+.012*(i-3)**2,.02+.118*(i-3),Z+.098),(0,-.30,-.10*(i-3)))
        else: s.telefono("telefono",(X+.36,-.205,Z+.098),(0,-.30,.22))
        if tablet: s.tavoletta((X+.33,.42,Z+.115),(0,-.45,-.30))
        if lampada: s.lampada()
        s.lame();s.alte();s.aria()
        if sfera: s.fai_sfera(sfera if isinstance(sfera,(tuple,list)) else (X+.06,.02,Z+.71,.095))
        s.C=s.D=[(0,(X+.86,-.36,Z+.23),(X+.30,-.18,Z+.09),50,2.8,-2),(1.4,(X+1.05,-.40,Z+.42),(X+.18,-.10,Z+.17),40,2.8,-1),(3.2,(X+1.55,-.26,Z+.86),(X-.04,.03,Z+.30),34,2.8,0),(6,(X+1.36,.20,Z+.80),(X-.06,.04,Z+.32),35,2.8,0)]
        for m in bpy.data.materials:
            if m.name.split(".")[0] in("fin0","fin1","fin2","lampione","rosso","bianco","semaforo","polvere","faretti","totem","led_ruote","banled","lama","led","lente","mled","bul"): m.cycles.emission_sampling="NONE"
            if m.node_tree:
                for n in m.node_tree.nodes:
                    if n.type=="TEX_NOISE" and n.inputs["Detail"].default_value>4: n.inputs["Detail"].default_value=4
    # -------------------------------------------------------- pezzi
    def materiali(s):
        s.m=dict(legno=noce(),alu=metallo("alu"),scuro=metallo("alu_scuro",(.17,.175,.185),.34),tit=metallo("titanio",(.30,.29,.285),.30,0),nero=mat("d_nero",(.012,.012,.013),.38),lucido=mat("d_nl",(.007,.007,.008),.10,0,.6),gomma=mat("d_gom",(.018,.018,.019),.7),tasto=mat("tasto",(.022,.023,.026),.42))
    def tavolo(s):
        X,Z,m=s.X,s.Z,s.m;solido("piano",.95,2.4,.04,.014,.0045,m["legno"],asse="z",c=(X+.15,0,Z-.02),bs=6,uvf=lambda V:np.stack([(V[:,1]+.9)/1.8,1-(V[:,0]+.475+(.02-V[:,2]))/.992],1));[solido("gamba",.05,.05,Z-.04,.008,.002,m["nero"],asse="z",c=(X+.15+a,b,Z/2-.02)) for a in(-.4,.4) for b in(-1.1,1.1)]
    def luce_schermo(s,nome,P,w,h,x):
        """luce vera dello schermo: rettangolo grande quanto lo schermo, invisibile alla telecamera ma specchiato dal legno"""
        l=luce("l_"+nome,"AREA",(0,0,0),0,(1,1,1),h*.96,w*.96);figlio(l,P);l.location=(x+.0015,0,0);l.rotation_mode="XYZ";l.rotation_euler=(0,-math.pi/2,0);l.visible_camera=False;s.pann[nome]=(l,w*h)
    def monitor(s):
        X,Z,m=s.X,s.Z,s.m;W,H=.735,.413;M=s.mon=vuoto("mon",(X-.10,.02,Z+.115+H/2),(0,-.05,.06))
        solido("mscocca",W+.019,H+.019,.0135,.0115,.0012,m["scuro"],.0045,c=(-.0062,0,0),P=M);solido("mvetro",W+.0155,H+.0155,.0014,.0098,.0005,m["lucido"],c=(.0003,0,0),P=M);solido("mpancia",.46,.24,.022,.03,.006,m["scuro"],c=(-.018,0,-.02),P=M)
        a=figlio(piano("mschermo",W,H,schermo("sc_mon",f"{V}/cat/stock.jpg",1.45),.003),M);a.location.x=.0016;s.schermi["monitor"]=a;s.luce_schermo("monitor",M,W,H,.0016);figlio(sfera("mled",(.0012,W/2-.03,-H/2-.0040),.0011,emis("mled",(.5,.8,1),6),8),M)
        solido("mbase",.20,.26,.0085,.018,.0022,m["alu"],.0008,asse="z",c=(X-.13,.02,Z+.0052),rz=.06);solido("mcollo",.074,.33,.012,.004,.0035,m["alu"],c=(X-.150,.017,Z+.165),rz=.06);solido("mcollare",.034,.094,.0036,.012,.0016,m["alu"],.0004,asse="z",c=(X-.150,.017,Z+.0110),rz=.06)
    def dock(s,P,k=1):
        """blocco d'alluminio fresato con gola: il telefono ci sta dentro. P = vuoto con la sola rotazione in piano, origine sotto il telefono"""
        m=s.m;L=[]
        for q in prof(.098,.086,.0232,.015,.0050,.0016,6)[:-1]: L.append(q)
        z=.0116;L+=[(.088,.076,.010,z,1,0),(.0140,.0785,.0060,z,1,.0,.0327,0),(.0128,.0773,.0054,z-.0004,1,1,.0327,0),(.0126,.0771,.0053,z-.0012,0,1,.0327,0)]
        L[-3]=(*L[-3][:4],1,0,*L[-3][6:]);L[-2]=(*L[-2][:4],.7,-.7,*L[-2][6:]);L[-1]=(*L[-1][:4],0,-1,*L[-1][6:]);L+=[(.0126,.0771,.0053,z-.0050,0,-1,.0327,0)]
        V,F,N,I=anelli(L,7);n=len(L);o=corpo("dock",V,F,N,[m["alu"],m["gomma"]],"z",mi=[1 if i>=n-2 else 0 for i in I]);figlio(o,P);o.location=(-.0134,0,.0128);return o
    def telefono(s,nome,loc,rot):
        """origine al centro del telefono come nella versione approvata"""
        m=s.m;P=vuoto("P_"+nome,loc,rot);w,h=.0745,.158;G=vuoto("G_"+nome,(loc[0],loc[1],s.Z),(0,0,rot[2]));s.dock(G)
        solido("tcorpo",w,h,.0080,.0118,.0024,m["tit"],.0024,c=(-.0043,0,0),P=P,seg=10,bs=5);solido("tvetro",w-.0026,h-.0026,.0010,.0106,.0005,m["lucido"],c=(-.0003,0,0),P=P,seg=10,bs=3)
        solido("tretro",w-.004,h-.004,.0006,.010,.0003,m["nero"],c=(-.0084,0,0),P=P);solido("tcam",.041,.041,.0022,.0105,.0009,m["tit"],c=(-.0095,.0135,.053),P=P)
        for a,b in((.0040,.0625),(.0040,.0435),(.0230,.053)): figlio(cil("tob",(-.0112,a,b),.0074,.0016,m["lucido"],32),P).rotation_euler.y=math.pi/2
        for y,z,l in((w/2,.030,.0165),(-w/2,.050,.0065),(-w/2,.034,.0110),(-w/2,.0195,.0110)): solido("tbtn",.0014,l,.0030,.0006,.0004,m["tit"],c=(-.0044,y,z),P=P,seg=3,bs=2)
        for y in(-1,1):
            for z in(-1,1): figlio(box("tant",(-.0043,y*w/2,z*(h/2-.0165)),(.0072,.00012,.0009),m["gomma"]),P)
        a=figlio(piano("tschermo_"+nome,w-.0058,h-.0058,schermo("sc_"+nome,f"{A}/pan/tel_oggi.jpg",1.40),.0085),P);a.location.x=.0005;s.schermi[nome]=a;s.luce_schermo(nome,P,w-.0058,h-.0058,.0005)
        solido("tbraccio",.050,.100,.0050,.012,.0020,m["alu"],c=(-.0118,0,-.036),P=P)
        if nome=="telefono": X,Z=s.X,s.Z;tubo("cavo_t",curva([(X+.285,-.222,Z+.006),(X+.24,-.236,Z+.0022),(X+.15,-.275,Z+.0022),(X+.02,-.318,Z+.0022),(X-.12,-.335,Z+.0022),(X-.30,-.350,Z+.0022),(X-.335,-.352,Z-.004),(X-.342,-.353,Z-.05)],70),.0017,m["gomma"])
        return P
    def tavoletta(s,loc,rot):
        m=s.m;P=s.tab=vuoto("P_tablet",loc,rot);w,h=.171,.228;solido("bcorpo",w+.0145,h+.0145,.0058,.0165,.0020,m["scuro"],.0018,c=(-.0031,0,0),P=P,seg=10);solido("bvetro",w+.0122,h+.0122,.0009,.0150,.0004,m["lucido"],c=(-.0001,0,0),P=P,seg=10)
        a=figlio(piano("bschermo",w,h,schermo("sc_tablet",f"{A}/pan/scheda.jpg",1.4),.0095),P);a.location.x=.0006;s.schermi["tablet"]=a;s.luce_schermo("tablet",P,w,h,.0006)
        solido("bpiede",.112,.149,.0030,.010,.0012,m["alu"],c=(-.0708,0,-.0229),P=P).rotation_euler.y=1.037
        solido("bbase",.030,.150,.0040,.008,.0014,m["alu"],asse="z",c=(loc[0]+.052*math.cos(rot[2]),loc[1]+.052*math.sin(rot[2]),s.Z+.0021),rz=rot[2])
    def tastiera(s):
        X,Z,m=s.X,s.Z,s.m;T=vuoto("tast",(X+.25,.06,Z),(0,.05,.03));solido("tb",.132,.360,.0120,.011,.0022,m["alu"],.0010,asse="z",c=(0,0,.0078),P=T);solido("tpiastra",.1225,.3520,.0006,.006,.0002,m["nero"],asse="z",c=(0,0,.0139),P=T)
        s.m_tl=sfuma("tl",[(.10,.30,1),(.16,.34,1),(.42,.24,1)],1,1,-.12,.24);figlio(box("tluce",(0,0,.01425),(.1195,.349,.0001),s.m_tl),T)
        VV=[];FF=[];NN=[];UV=[];n0=0
        for a,y,x,w in tasti():
            d,W=.0235-.0030,w-.0027;L=[(d,W,.0024,0,0,1),(d-.0004,W-.0004,.0024,.0035,.12,1),(d-.0014,W-.0014,.0022,.0064,.18,1),(d-.0021,W-.0021,.0020,.0071,.75,.66),(d-.0031,W-.0031,.0018,.0073,1,.0),(d*.5,W-.0031-d*.4,.002,.00705,1,.0)]
            V,F,N,_=anelli(L,3,(False,True));V=V+np.array([x,y,.0146]);VV.append(V);UV.append(np.stack([V[:,1]/.36+.5,.5-V[:,0]/.132],1));NN.append(N);FF+=[tuple(i+n0 for i in f) for f in F];n0+=len(V)
        kt,t,bs=nodi("tasto_i");bs.inputs["Base Color"].default_value=(.020,.021,.024,1);bs.inputs["Roughness"].default_value=.46;le=img(t,"tasti.png",t.nodes.new("ShaderNodeTexCoord").outputs["UV"],True,"CLIP");mx=t.nodes.new("ShaderNodeMix");mx.data_type="RGBA";mx.inputs[6].default_value=(0,0,0,1);mx.inputs[7].default_value=(.62,.76,1,1);t.links.new(le.outputs[0],mx.inputs[0]);t.links.new(mx.outputs[2],bs.inputs["Emission Color"]);bs.inputs["Emission Strength"].default_value=1.2;kt.cycles.emission_sampling="NONE";s.m_leg=kt
        figlio(corpo("tasti",np.concatenate(VV),FF,np.concatenate(NN),kt,"z",uv=np.concatenate(UV)),T)
        for y0 in(-.0635,.0293): figlio(box("tacca",(.0065,y0,.02195),(.0009,.0040,.0005),kt),T)     # tacche di F e J
    def oggetti(s,telefoni,tablet):
        X,Z,m=s.X,s.Z,s.m
        s.topo((X+.27,.29 if tablet else .315,Z))
        cer=mat("cer",(.52,.50,.47),.24,0,.5);cer.node_tree.nodes["Principled BSDF"].inputs["Coat Roughness"].default_value=.08;TZ=s.TZ=(X+.10,-.40,Z);tornio("tazza",[(0,.0045),(.026,.0045),(.0275,.0040),(.0300,.0042),(.0345,.0075),(.0375,.014),(.0392,.028),(.0402,.055),(.0407,.088),(.0405,.0925),(.0395,.0940),(.0384,.0925),(.0380,.088),(.0374,.055),(.0364,.028),(.034,.014),(.028,.0085),(0,.0080)],cer,64,TZ)
        tornio("caffe",[(.0378,.0800),(.0368,.0792),(.034,.0788),(0,.0788)][::-1],mat("caffe",(.020,.008,.0035),.06),48,TZ);tubo("man",curva([(TZ[0]-.004,TZ[1]-.0385,TZ[2]+.078),(TZ[0]-.004,TZ[1]-.056,TZ[2]+.081),(TZ[0]-.004,TZ[1]-.0685,TZ[2]+.066),(TZ[0]-.004,TZ[1]-.066,TZ[2]+.043),(TZ[0]-.004,TZ[1]-.052,TZ[2]+.027),(TZ[0]-.004,TZ[1]-.0370,TZ[2]+.026)],30),.0050,cer)
        tornio("sott",[(0,.0040),(.050,.0040),(.0518,.0034),(.0525,.002),(.0518,.0004)],mat("sughero",(.05,.026,.014),.62),48,TZ)
        if telefoni!=5:
            kx,ky=X+.44,.205;c=sfera("chiave",(kx,ky,Z+.008),1,m["lucido"],40);c.scale=(.036,.018,.0085);c.rotation_euler.z=.7;tubo("cr",[(kx,ky,Z+.0166),(kx+.012,ky+.010,Z+.0158)],.0014,m["alu"]);tubo("anello",[(kx-.040+.014*math.cos(a),ky-.034+.014*math.sin(a),Z+.0022+.002*math.sin(a*2)) for a in np.linspace(0,2*math.pi,30)[:-1]],.0011,m["alu"],chiuso=True);solido("targhetta",.052,.030,.0030,.006,.0009,mat("cuoio",(.15,.055,.02),.5),asse="z",c=(kx-.066,ky-.062,Z+.0022),rz=.75)
        nx,ny=(X+.10,-.66) if tablet else (X+.34,.55);solido("tacc",.21,.145,.014,.006,.0018,mat("tela",(.012,.018,.035),.6),asse="z",c=(nx,ny,Z+.0072),rz=-.10);tubo("penna",[(nx-.05,ny-.02,Z+.0182),(nx+.085,ny+.01,Z+.0182)],.0040,m["scuro"]);tubo("penna2",[(nx-.05,ny-.02,Z+.0182),(nx-.062,ny-.0227,Z+.0182)],.0016,m["alu"])
        px,py=X-.20,-.56;tornio("vaso",[(0,0),(.040,0),(.0425,.002),(.0535,.082),(.0540,.088),(.0525,.0895),(.0505,.088),(.049,.075),(0,.075)],mat("vaso",(.10,.10,.105),.5),48,(px,py,Z));vd,t,b=nodi("foglia");b.inputs["Base Color"].default_value=(.018,.060,.026,1);b.inputs["Roughness"].default_value=.36;r=random.Random(3)
        for i in range(17):
            a=i*2.4;h=.13+r.random()*.16;inc=.18+.25*r.random();vv=[];ff=[]
            for k in range(9):
                u=k/8;rr=.012+inc*h*u*u*1.4;wd=.011*(1-u**2.5)*(.6+u*.8)+.0004;cx,cy=math.cos(a)*rr,math.sin(a)*rr;vv+=[(cx-math.sin(a)*wd,cy+math.cos(a)*wd,h*u),(cx+math.cos(a)*-.003,cy+math.sin(a)*-.003,h*u),(cx+math.sin(a)*wd,cy-math.cos(a)*wd,h*u)]
                if k: n=k*3;ff+=[(n-3,n-2,n+1,n),(n-2,n-1,n+2,n+1)]
            o=mesh("fo",vv,ff,vd,liscio=True);o.location=(px,py,Z+.075)
    def topo(s,c):
        """mouse: guscio satinato con vita stretta, tasti separati, rotella"""
        m=s.m;P=vuoto("mouse_P",c,(0,0,-.06));Lx,Ly,H=.055,.0312,.0345;NA,NR=72,22
        def pianta(a):
            ca,sa=math.cos(a),math.sin(a);x=Lx*math.copysign(abs(ca)**(2/2.7),ca);y=Ly*math.copysign(abs(sa)**(2/2.5),sa);return x,y*(1-.085*math.exp(-((x+.006)/.020)**2)+.03*(x/Lx))
        alt=lambda x,q:H*(.93+.10*x/Lx-.36*max(0,-x/Lx-.05)**1.6-.10*max(0,x/Lx)**2)*max(0,1-q**2.7)**(1/2.25)
        vs=[(0,0,alt(0,0))];fs=[]
        for i in range(1,NR+1):
            q=math.sin(math.pi/2*i/NR)
            for j in range(NA): x,y=pianta(2*math.pi*j/NA);vs.append((x*q,y*q,alt(x*q,q)+.0016))
        vs[0]=(0,0,alt(0,0)+.0016);fs=[(0,1+j,1+(j+1)%NA) for j in range(NA)]+[(1+i*NA+j,1+(i+1)*NA+j,1+(i+1)*NA+(j+1)%NA,1+i*NA+(j+1)%NA) for i in range(NR-1) for j in range(NA)]
        figlio(mesh("mouse",vs,fs,mat("topo",(.020,.021,.023),.34,0,.35),liscio=True),P);figlio(tubo("msolco",[(x,0,alt(x,abs(x)/Lx)+.00165) for x in np.linspace(-Lx*.985,-.012,30)],.00042,m["gomma"]),P)
        figlio(solido("mfess",.0300,.0074,.0012,.0036,.0004,m["gomma"],asse="z",c=(-.0285,0,alt(-.0285,.52)+.0014)),P).rotation_euler.y=-.13
        w=figlio(cil("mrot",(-.0285,0,alt(-.0285,.52)-.0052),.0098,.0058,m["gomma"],40),P);w.rotation_euler.x=math.pi/2;[figlio(cil("mrota",(-.0285,k*.0026,alt(-.0285,.52)-.0052),.0099,.0006,m["alu"],40),P).rotation_euler.__setitem__(0,math.pi/2) for k in(-1,1)]
        solido("mfondo",.100,.054,.0016,.024,.0005,m["gomma"],asse="z",c=(0,0,.0009),P=P)
    def lampada(s):
        X,Z,m=s.X,s.Z,s.m;lx,ly=X-.20,.66;tornio("lb",[(0,.016),(.066,.016),(.0715,.0142),(.0735,.010),(.0735,.002),(.072,0)],m["nero"],64,(lx,ly,Z));tubo("lg",curva([(lx,ly,Z+.012),(lx,ly,Z+.20),(lx+.004,ly-.004,Z+.40),(lx+.05,ly-.035,Z+.545),(lx+.13,ly-.095,Z+.585)],40),.0050,m["nero"])
        q=s.testa=vuoto("testa",(X-.03,.54,Z+.55),(0,-.10,.05));f=figlio(tornio("lt",[(.012,.062),(.020,.060),(.034,.050),(.052,.030),(.066,.004),(.0745,-.030),(.0755,-.036),(.0745,-.0362)],m["nero"],64),q);g=figlio(tornio("lti",[(.0735,-.0355),(.0645,.003),(.050,.028),(.032,.047),(.018,.0565),(0,.058)],metallo("ottone",(.75,.46,.20),.30,0),64),q);s.m_bul=emis("bul",(1,.60,.28),45);figlio(sfera("lbul",(0,0,-.002),.021,s.m_bul,24),q)
        s.lamp=luce("lampada","SPOT",(X-.03,.54,Z+.532),16,(1,.62,.32),.030,guarda=(X+.03,.50,Z),spot=128,blend=.9)
    def lame(s):
        """lama LED blu→viola dietro al monitor: barra vera sul legno, luce che bagna piano, collo e base"""
        X,Z,m=s.X,s.Z,s.m;solido("ledb",.022,.80,.012,.004,.0015,m["scuro"],asse="z",c=(X-.275,.02,Z+.0062));s.m_led=sfuma("led_lama",[(.02,.16,1),(.05,.22,1),(.30,.10,1),(.50,.08,.95)],16,1,-.38,.42);solido("ledl",.0045,.78,.0050,.002,.0008,s.m_led,asse="z",c=(X-.262,.02,Z+.0100))
        s.led=[]
        for y,c in((-.17,(.05,.24,1)),(.21,(.40,.12,1))): l=luce("led_l","AREA",(X-.235,y,Z+.045),2.0,c,.03,.36,guarda=(X-.12,y,Z));l.visible_camera=False;l.visible_glossy=False;s.led.append(l)
    def alte(s):
        """luci di scena sopra il tavolo: controluce freddo da dietro a sinistra (stende il riflesso sul legno e stacca i bordi), caldo del salone da dietro a destra, telo morbido davanti"""
        X,Z=s.X,s.Z;s.alt=dict(fredda=luce("alta_fredda","AREA",(X-2.1,-1.25,Z+1.75),0,(.66,.79,1),1.7,.45,guarda=(X+.15,-.05,Z)),calda=luce("alta_calda","AREA",(X-1.7,1.55,Z+1.35),0,(1,.60,.30),1.2,.40,guarda=(X+.10,.10,Z)),telo=luce("alta_telo","AREA",(X+.75,-.55,Z+1.65),0,(.86,.92,1),1.5,.6,guarda=(X+.10,.0,Z+.05)))
        for l in s.alt.values(): l.visible_camera=False
    def aria(s):
        """vapore del caffè (due veli additivi) e polvere lenta"""
        X,Z=s.X,s.Z;s.m_vap=[]
        for i in range(2):
            m=bpy.data.materials.new(f"vapore{i}");m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");tr=t.nodes.new("ShaderNodeBsdfTransparent");ad=t.nodes.new("ShaderNodeAddShader");tc=t.nodes.new("ShaderNodeTexCoord");mp=t.nodes.new("ShaderNodeMapping");t.links.new(tc.outputs["UV"],mp.inputs[0]);mp.inputs["Scale"].default_value=(2.6,1.5,1);w=rumore(t,1.3,2,.5,mp.outputs[0]);vm=t.nodes.new("ShaderNodeVectorMath");vm.operation="MULTIPLY_ADD";t.links.new(w.outputs[1],vm.inputs[0]);vm.inputs[1].default_value=(1.5,1.1,0);t.links.new(mp.outputs[0],vm.inputs[2]);n=rumore(t,2.2,2,.5,vm.outputs[0]);r=rampa(t,n.outputs[0],[(.46,0.),(.74,1.)])
            sx=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(tc.outputs["UV"],sx.inputs[0]);q=t.nodes.new("ShaderNodeMath");q.operation="SUBTRACT";q.inputs[1].default_value=.5;t.links.new(sx.outputs[0],q.inputs[0]);a=t.nodes.new("ShaderNodeMath");a.operation="ABSOLUTE";t.links.new(q.outputs[0],a.inputs[0]);rx=rampa(t,a.outputs[0],[(.05,1.),(.46,0.)]);rx.color_ramp.interpolation="EASE";ry=rampa(t,sx.outputs[1],[(0,0.),(.16,1.),(.45,.6),(1,0.)]);m1=t.nodes.new("ShaderNodeMath");m1.operation="MULTIPLY";t.links.new(rx.outputs[0],m1.inputs[0]);t.links.new(ry.outputs[0],m1.inputs[1]);m2=t.nodes.new("ShaderNodeMath");m2.operation="MULTIPLY";t.links.new(m1.outputs[0],m2.inputs[0]);t.links.new(r.outputs[0],m2.inputs[1]);fo=t.nodes.new("ShaderNodeMath");fo.operation="MULTIPLY";t.links.new(m2.outputs[0],fo.inputs[0]);fo.inputs[1].default_value=.20
            t.links.new(fo.outputs[0],e.inputs[1]);e.inputs[0].default_value=(.62,.70,.95,1);t.links.new(e.outputs[0],ad.inputs[0]);t.links.new(tr.outputs[0],ad.inputs[1]);t.links.new(ad.outputs[0],o.inputs[0]);m.cycles.emission_sampling="NONE"
            v=piano(f"vapore{i}",.085,.20,m);v.location=(s.TZ[0]+.004-.012*i,s.TZ[1],s.TZ[2]+.182);v.rotation_euler.z=(-.25,.35)[i];v.visible_shadow=v.visible_diffuse=v.visible_glossy=False;s.m_vap.append((mp,fo,i))
        s.m_pol=emis("polvere_s",(.70,.80,1),.7);s.m_pol.cycles.emission_sampling="NONE";r=random.Random(11);me=sfera("po0",(0,0,-9),1,s.m_pol,6);s.pol=[]
        for g in range(5):
            G=vuoto(f"pol{g}",(0,0,0));s.pol.append(G);s.mobili.append(G)
            for i in range(9):
                o=link(bpy.data.objects.new("po",me.data));k=.00028*r.uniform(.6,1.5);o.scale=(k,)*3;x,y,z=r.uniform(-.35,.95),r.uniform(-.75,.80),r.uniform(.03,.60)
                if x>-.12 and abs(y-.02)<.46 and z>.10: z*=.16          # mai davanti allo schermo
                o.location=(X+x,y,Z+z);o.visible_shadow=o.visible_diffuse=o.visible_glossy=False;figlio(o,G)
    def fai_sfera(s,q):
        x,y,z,r=q
        try:
            import set_sfera;s.sf=set_sfera.Sfera(r,(x,y,z));s.sfera_P=getattr(s.sf,"P",None);s.sfera_vera=True
        except Exception as e:
            print("sfera provvisoria:",e);J=jarvis(r);J["P"].location=(x,y,z);s.sf=J;s.sfera_P=J["P"];s.sfera_vera=False;J["luce"].visible_glossy=True
        s.sfera_dati=q;s.sfera_forma=1;s.sfera_voce=.35;s.sfera_colore=0
    # -------------------------------------------------------- tempo
    def camera(s,t):
        T=s.C;Film.camera(s,max(T[0][0],min(t,T[-1][0]-1e-4)))
        if s.F:
            q=s.F;i=0
            if t<=q[0][0]: f=Vector(q[0][1])
            elif t>=q[-1][0]: f=Vector(q[-1][1])
            else:
                while t>q[i+1][0]: i+=1
                f=Vector(q[i][1]).lerp(Vector(q[i+1][1]),p(t,q[i][0],q[i+1][0]))
            s.cam.data.dof.focus_distance=(f-s.cam.location).length
    def vivo(s,t):
        """vapore, polvere, sfera: da chiamare in muovi(t)"""
        for i,G in enumerate(s.pol): G.location=(.010*math.sin(t*.31+i*1.9),.014*math.sin(t*.23+i),.012*math.sin(t*.27+i*2.3)+.004*math.sin(t*.9+i))
        for mp,fo,i in s.m_vap: mp.inputs["Location"].default_value=(.10*math.sin(t*.7+i),-t*(.42+.10*i),i*3.1+t*.06)
        if hasattr(s,"sf") and not s.sfera_vera:
            for i,o in enumerate(s.sf["seta"]): o.rotation_euler=(i*1.1+t*.35*(1-i*.5),i*.7+t*.5,i*2.1+t*.25)
        if getattr(s,"sfera_vera",False): s.sf.stato(t,val(s.sfera_forma,t),val(s.sfera_voce,t),val(s.sfera_colore,t));return s.mobili+[o for o in s.sf.mossi if o not in s.mobili]
        return s.mobili
    def muovi(s,t): s.camera(t);return [s.cam]+list(s.vivo(t))
    def schermo_luce(s,nome,quanto,colore):
        l,a=s.pann[nome];l.data.energy=max(0,quanto)*(3.6 if nome=="monitor" else 9*a);g=.30*max(colore);l.data.color=[x*.70+g for x in colore]
    def luci(s,t):
        K,N=s.K,s.notte;q=val(s.luce_sala,t);ma=val(s.luce_marchio,t)*q;al=val(s.luce_alta,t)
        if N: set_salone.livelli(K,arch=.010*q,doghe=.09*q,citta=.9,dietro=.05*q,bordo=.20*q,bordo2=.03*q,fill=1.0*q,muso=.05*q,terra=.40*q,ruote=0,totem=.5*q,banco=.6*q,faretti=.06*q,marchio=ma)
        else: set_salone.livelli(K,arch=.10*q,doghe=1.05*q,citta=1,dietro=.55*q,bordo=1.0*q,bordo2=.8*q,fill=1.0*q,muso=.45*q,terra=.40*q,ruote=0,totem=1.*q,banco=.6*q,faretti=.8*q,marchio=ma)
        if K["m"].get("classe_g"): K["m"]["classe_g"][1]["accendi"](0,anello=(.03 if N else .075)*q)
        for m in K["arch"]: forza(m,(.10 if N else 2.2)*q)
        for k,l in s.alt.items(): l.data.energy=dict(fredda=(8 if N else 9),calda=(.6 if N else 12),telo=(.8 if N else 2.2))[k]*al*(.35+.65*q)
        le=val(s.luce_led,t);forza(s.m_led,(11 if N else 9)*le)
        for l in s.led: l.data.energy=(1.5 if N else 1.1)*le
        if hasattr(s,"lamp"): la=val(s.luce_lampada,t);s.lamp.data.energy=13*la;forza(s.m_bul,26*la)
        tl=val(s.luce_tasti,t);forza(s.m_tl,(1.5 if N else .9)*tl);forza(s.m_leg,(1.3 if N else 1.0)*tl)
        for nome in s.pann:
            if nome=="monitor": q,c=s.luce_monitor,s.colore_monitor;i=None
            elif nome=="tablet": q,c=s.luce_tablet,s.colore_tablet;i=None
            else: q,c=s.luce_telefono,s.colore_telefono;i=int(nome[8:] or 1)-1
            s.schermo_luce(nome,val(q,t,i),val(c,t,i) if callable(c) or isinstance(c,list) else c)
        if hasattr(s,"sf"):
            if s.sfera_vera: pass
            else:
                e=.8+.35*val(s.sfera_voce,t);[forza(m,k*e) for m,k in zip(s.sf["m"],(3.0,1.6))];s.sf["luce"].data.energy=5*e
