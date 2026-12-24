"""parametrica.py · una ripresa 3D costruita da una SCHEDA (gira/schede.json): ambiente + bersaglio + movimento + luce + auto. Nessuna ripresa e' scritta a mano: si cambia la scheda.
scheda = {"id","ambiente","bersaglio":"monitor|telefono|tablet|auto|sfera","movimento","durata","luce":{"schermo":.8,"colore":[r,g,b],"livello":1,"arco":"fermo|accende|spegne|battito"},"auto":{"modello":"classe_g","colore":[..]},"camera":{velocita,distanza,rotazione,intensita},"sfera":true}
Usata da gira_bl.py attraverso rip/pl_<id>.py (li crea prepara.py)."""
import sys,os,json,math
from set_scrivania import *
import set_scrivania as SC,set_salone
from camere import Camera
QUI=os.path.dirname(os.path.abspath(__file__))
def _schede():
    for f in(QUI+"/schede.json",QUI+"/../schede.json",os.environ.get("FILM3","")+"/schede.json"):
        if os.path.exists(f): return json.load(open(f))
    raise SystemExit("manca schede.json")
def asse(o):
    """bersaglio da un piano schermo: x locale = verso chi guarda, y = destra, z = su"""
    bpy.context.view_layer.update();b=[Vector(c) for c in o.bound_box];ys=[c.y for c in b];zs=[c.z for c in b];M=o.matrix_world;R=M.to_3x3().normalized();c=M@Vector((max(q.x for q in b),(min(ys)+max(ys))/2,(min(zs)+max(zs))/2));k=M.to_scale()
    return dict(c=tuple(c),r=tuple(R.col[1]),u=tuple(R.col[2]),n=tuple(R.col[0]),w=(max(ys)-min(ys))*k.y,h=(max(zs)-min(zs))*k.z)
AUTO=dict(classe_g="classe_g",q7="q7",tt="tt",x1="x4",sl="sl")
def fai_auto(q,loc=(0,0,0),rz=0,nome="A"):
    import set_auto as AU
    f=getattr(AU,AUTO[q.get("modello","classe_g")]);k={}
    if q.get("colore"): k["colore"]=tuple(q["colore"])
    if q.get("targa"): k["targa"]=q["targa"]
    P,D=f(nome=nome,**k);P.location=loc;P.rotation_mode="XYZ";P.rotation_euler=(0,0,rz);return P,D
# ───────────────────────── ambienti nuovi: studi digitali
class Studio(SC.Scriv):
    """tre studi in un colpo: nero lucido con lame blu · bianco infinito · tunnel di dati. Dispositivi sospesi, veri (stessi modelli della scrivania), piu' auto o sfera se servono."""
    def __init__(s,w,h,sp,modo="nero",disp="telefono",auto=None,sfera_=False):
        S=s.S=reset();cicli(S,w,h,sp,blur=sp>5);c=bpy.data.cameras.new("c");s.cam=link(bpy.data.objects.new("c",c));S.camera=s.cam;c.clip_start=.01;c.clip_end=400;c.dof.aperture_blades=8
        s.X,s.Z=0,.9;s.schermi={};s.pann={};s.mobili=[];s.modo=modo;s.auto=auto;s.materiali();gr=bool(auto);B=modo=="bianco"
        s.fondo=mondo(S,None,1.05 if B else .015,(.93,.95,1) if B else (.10,.16,.32));S.world.cycles.sampling_method="NONE"
        # pavimento con risalita morbida (fondale curvo)
        L=16 if gr else 5;ra=3.2 if gr else 1.1;V=[];F=[];n=18;prof_=[(L,0)]+[(-L*.35-ra*math.sin(a),ra*(1-math.cos(a))) for a in np.linspace(0,math.pi/2,n)]+[(-L*.35-ra,L*.9)]
        for x,z in prof_: V+=[(x,-L*1.6,z),(x,L*1.6,z)]
        F=[(2*i,2*i+1,2*i+3,2*i+2) for i in range(len(prof_)-1)];mt,t,b=nodi("fondale");b.inputs["Base Color"].default_value=(.80,.81,.83,1) if B else (.010,.012,.018,1);b.inputs["Roughness"].default_value=.32 if B else .13;b.inputs["Coat Weight"].default_value=.25 if B else .25 if gr else .7
        f=rumore(t,2.2 if gr else 6,5,.6,t.nodes.new("ShaderNodeNewGeometry").outputs["Position"]);q=rampa(t,f.outputs[0],[(.3,(.24,)*3 if B else ((.16 if gr else .08),)*3),(.75,(.42,)*3 if B else ((.34 if gr else .22),)*3)]);t.links.new(q.outputs[0],b.inputs["Roughness"]);mesh("fondale",V,F,mt,liscio=True)
        k=6. if gr else 1.;Z=0 if gr else s.Z;s.lu=[];s.scol=[];fon=bpy.data.objects['fondale']
        def A(c,g,e,col,a,b_): l=luce("st","AREA",tuple(x*k for x in c),e*k*k*((2.4 if B else 5.5) if gr else 2.4 if B else 1.),col,a*k,b_*k,guarda=tuple(x*k for x in g));l.visible_camera=False;s.lu.append((l,l.data.energy));s.scol.append(l);return l
        if B: A((.9,-.9,1.9),(0,0,.5),15,(1,.97,.93),1.2,1.2);A((.6,1.3,1.4),(0,0,.5),9,(.86,.93,1),1.0,1.0);A((-1.2,0,1.7),(0,0,.5),10,(1,1,1),1.6,.5)
        else:
            A((.7,-1.0,1.55),(0,0,.5),7,(.72,.84,1),.9,.5);A((-1.1,.9,1.0),(0,0,.45),16,(.10,.32,1),.18,1.6);A((-1.0,-1.1,.8),(0,0,.45),11,(.42,.16,1),.18,1.5);A((0,0,2.0),(0,0,.4),5,(.9,.95,1),1.6,.16)
            for i,(x,y,c_) in enumerate(((-1.55,-1.05,(.12,.34,1)),(-1.75,-.35,(.12,.34,1)),(-1.75,.35,(.30,.22,1)),(-1.55,1.05,(.42,.16,1)))):   # lame di luce vere sullo sfondo: si specchiano nel pavimento
                m=emis(f"lama{i}",c_,5.);m.cycles.emission_sampling="NONE";box("lama_s",(x*k,y*k,1.05*k),(.012*k,.022*k,2.1*k),m,.004*k)
        if not B:   # le luci d'area non si specchiano nel fondale (niente macchie grigie): lo illumina solo una luce morbida senza riflesso
            esc=bpy.data.collections.new("senza_fondale");esc.objects.link(fon);esc.collection_objects[0].light_linking.link_state="EXCLUDE"
            for l in s.scol: l.light_linking.receiver_collection=esc
            q_=luce("st_f","AREA",(.6*k,0,2.3*k),(16 if gr else 3.)*k*k,(.35,.55,1),1.8*k,1.8*k,guarda=(-.2*k,0,0));q_.visible_camera=False;q_.visible_glossy=False;s.lu.append((q_,q_.data.energy))
            if gr:   # anello di luce dietro l'auto, azzurro e viola
                for nome_,y0_,co_ in(("a",0,(.12,.36,1)),("b",math.pi,(.46,.18,1))):
                    n_=64;pr=[];
                    for i in range(n_+1):
                        u=y0_+math.pi/2+math.pi*i/n_;pr.append((2.9*math.cos(u),1.75+2.9*math.sin(u)))
                    VV=[];FF=[]
                    for i,(y,z) in enumerate(pr):
                        for j in range(8):
                            v=2*math.pi*j/8;r_=2.9+.028*math.cos(v);u=y0_+math.pi/2+math.pi*i/n_;VV.append((-3.6+.028*math.sin(v),r_*math.cos(u),1.75+r_*math.sin(u)))
                    for i in range(n_):
                        for j in range(8): FF.append((i*8+j,i*8+(j+1)%8,(i+1)*8+(j+1)%8,(i+1)*8+j))
                    m=emis("anello_"+nome_,co_,7.);m.cycles.emission_sampling="NONE";mesh("anello_"+nome_,VV,FF,m,liscio=True)
                for c_,g_,e_,k_,a_,b_ in(((.0,0,1.05),(0,0,.1),900,(.86,.92,1),.95,.22),((1.05,.5,.62),(0,.05,.12),620,(.80,.88,1),.55,.30),((.9,-.95,.50),(0,-.05,.12),520,(.62,.76,1),.45,.40),((-.55,-1.0,.40),(0,0,.12),380,(.55,.30,1),.10,.8),((-.55,1.0,.40),(0,0,.12),380,(.20,.45,1),.10,.8)):
                    l=luce("auto_l","AREA",tuple(x*k for x in c_),e_,k_,a_*k,b_*k,guarda=tuple(x*k for x in g_));l.visible_camera=False;l.light_linking.receiver_collection=esc;s.lu.append((l,l.data.energy))
        if modo=="tunnel":
            r=random.Random(4);s.sciami=[]
            for i in range(170):
                a=r.uniform(0,2*math.pi);ra_=r.uniform(.85,1.7);x0=r.uniform(-7,1.2);l=r.uniform(.12,.9);m=bpy.data.materials.get(f"filo{i%5}") or emis(f"filo{i%5}",[(.10,.36,1),(.20,.62,1),(.45,.20,1),(.7,.88,1),(.05,.9,.6)][i%5],6.);m.cycles.emission_sampling="NONE"
                o=box("filo_d",(0,0,0),(l,.0035,.0035),m);s.sciami.append((o,a,ra_,x0,r.uniform(1.2,3.4)))
        if disp in("telefono","entrambi","tre"): s.sosp("telefono",(.10,.0 if disp=="telefono" else .33,Z-.02),(0,-.06,.05 if disp=="telefono" else -.32),1.9 if disp=="telefono" else 1.5)
        if disp in("monitor","entrambi","tre"): s.monitor_s((-.05,0 if disp=="monitor" else -.10,Z+.02))
        if disp=="tablet": (s.tavoletta((.05,0,Z),(0,-.05,0)),[bpy.data.objects.remove(o,do_unlink=True) for o in list(bpy.data.objects) if o.name.split('.')[0] in('bbase','bpiede')])
        if auto: s.P,s.D=fai_auto(auto,(0,0,0),math.radians(auto.get("giro",-62)))
        if sfera_ is not False and sfera_:
            from set_sfera import Sfera
            s.sf=Sfera(.55 if gr else .17,tuple(sfera_) if isinstance(sfera_,(list,tuple)) else (.12,-.52,Z+.28),luce=1.,particelle=500);s.sfera_vera=True
        s.fine_()
    def fine_(s):
        for m in bpy.data.materials:
            if m.node_tree:
                for n in m.node_tree.nodes:
                    if n.type=="TEX_NOISE" and n.inputs["Detail"].default_value>4: n.inputs["Detail"].default_value=4
    def sosp(s,nome,loc,rot,k=1.):
        prima=set(bpy.data.objects);s.Z0=s.Z;s.telefono(nome,(0,0,0),(0,0,0));P=bpy.data.objects["P_"+nome]
        for o in list(bpy.data.objects):
            if o not in prima and (o.name.startswith(("G_","dock")) or (o.parent and o.parent.name.startswith("G_"))): bpy.data.objects.remove(o,do_unlink=True)
        P.location=loc;P.rotation_mode="XYZ";P.rotation_euler=rot;P.scale=(k,)*3;s.mobili.append(P);P["z0"]=loc[2]
    def monitor_s(s,loc):
        prima=set(bpy.data.objects);s.monitor()
        for o in list(bpy.data.objects):
            if o not in prima and o.name.split(".")[0] in("mbase","mcollo","mcollare"): bpy.data.objects.remove(o,do_unlink=True)
        M=s.mon;M.location=loc;s.mobili.append(M);M["z0"]=loc[2]
    def vivo(s,t):
        for i,o in enumerate(s.mobili):
            if "z0" in o: o.location.z=o["z0"]+.006*math.sin(t*1.1+i*2)
        if s.modo=="tunnel":
            for o,a,ra,x0,v in s.sciami: x=(x0+7.2+t*v)%8.6-7.2;o.location=(x,ra*math.cos(a),s.Z+ra*math.sin(a))
        return s.mobili+([o for o,*_ in s.sciami] if s.modo=="tunnel" else [])
    def luci(s,t):
        q=s.liv(t)
        for l,e in s.lu: l.data.energy=e*q
        for n in s.pann: s.schermo_luce(n,s.ls(t)*(.55 if n!="monitor" else .7),s.cs)
        if s.auto: s.D["accendi"](.0 if s.modo=="bianco" else .12*q,anello=.5*q)
class Rip:
    def __init__(s,w,h,sp,C):
        a=C["ambiente"];b=C.get("bersaglio","monitor");s.C=C;sf=C.get("sfera",False);s.dur=C["durata"];s.arco=C.get("luce",{}).get("arco","fermo");L=C.get("luce",{});s.lsc=L.get("schermo",.7);s.col=tuple(L.get("colore",(.55,.70,1)));s.livello=L.get("livello",1.);E=None;s.ext=lambda t:[];lim=None
        if a in("ufficio_sera","ufficio_notte"):
            E=SC.Scriv(w,h,sp,ora="notte2" if a=="ufficio_notte" else "sera",telefoni=1,tablet=b=="tablet",sfera=sf or False);s.lu_=lambda t:SC.Scriv.luci(E,t);E.luce_sala=lambda t,i=None:s.liv(t);lim=((-3,-3,.80),(20,8,3.2))
            E.luce_monitor=lambda t,i=None:s.ls(t)*(1. if b=="monitor" else .6);E.luce_telefono=lambda t,i=None:s.ls(t)*(1. if b=="telefono" else .5);E.luce_tablet=E.luce_telefono;E.colore_monitor=E.colore_telefono=E.colore_tablet=s.col;s.ext=lambda t:list(E.vivo(t))
        elif a=="bar_esterno":
            import set_dehors as M;S=reset();cicli(S,w,h,sp,blur=sp>5);D=M.Dehors(S);D.S=S;E=D;s.ext=lambda t:D.muovi(VDT(t));s.lu_=lambda t:D.luci(VDT(t),monitor=(.9*s.ls(t),s.col),telefono=(.9*s.ls(t),s.col))
        elif a=="camera_notte":
            import set_comodino as M;S=reset();cicli(S,w,h,sp,blur=sp>5);D=M.Comodino(S);D.S=S;S.cycles.film_exposure=2.4;E=D;s.ext=lambda t:D.muovi(21+t);s.lu_=lambda t:D.luci(21+t,.9*s.ls(t),s.col)
        elif a in("officina_banco","officina_auto"):
            import set_officina as M;E=M.Off(w,h,sp,"banco" if a=="officina_banco" else "auto")
            def lo(t):
                q=s.liv(t);E.accendi_neon(lambda u:q,60 if a=="officina_banco" else 84);E.fondo.inputs[1].default_value=.05*q
                for n in E.pann: E.schermo_luce(n,s.ls(t)*.8,s.col)
                if a=="officina_banco":
                    forza(E.m_lb,9*q);forza(E.m_lf,9*q);[setattr(l.data,"energy",2.6*k*q) for l,k in E.l_blu];[setattr(l.data,"energy",30*q) for l in E.l_f];E.lamp.data.energy=11*q;forza(E.m_bul,26*q);forza(E.m_co,12*q);E.l_co.data.energy=42*q;forza(E.m_tl,.9);forza(E.m_leg,1.);E.scelta(.6*q,0)
                else: forza(E.caldo,8*q);[setattr(l.data,"energy",38*q) for l in E.lc];forza(E.led_p,4*q);forza(E.led_r,5*q);E.flash.data.energy=0;E.q7["accendi"](0,.16*q)
            s.lu_=lo
        elif a=="salone":
            E=set_salone.Salone(w,h,sp,blur=sp>5);lim=((-9,-9,.25),(20,9,3.6));q0=C.get("auto",{})
            def ls_(t): q=s.liv(t);set_salone.livelli(E.K);[None]
            s.lu_=ls_
        elif a.startswith("studio_"):
            E=Studio(w,h,sp,a[7:],"" if b in("auto",) else (C.get("dispositivi") or b if b!="sfera" else ""),C.get("auto"),sf or b=="sfera");E.liv=s.liv;E.ls=s.ls;E.cs=s.col;s.ext=lambda t:list(E.vivo(t));s.lu_=lambda t:E.luci(t);lim=((-30,-30,.06),(30,30,30))
        else: raise SystemExit("ambiente sconosciuto: "+a)
        s.E=E;s.S=E.S;s.cam=E.cam;s.cam.parent=None;s.cam.rotation_mode="QUATERNION";s.schermi={k:v for k,v in E.schermi.items()};s.lim=lim
        if b=="auto" or (b=="sfera"):
            if b=="sfera": P=E.sf.P.matrix_world.translation if False else Vector(E.sf.P.location);r=C.get("raggio",.17);B=dict(c=tuple(P),r=(0,1,0),u=(0,0,1),n=(1,0,0),w=r*3.2,h=r*3.2)
            else:
                g=math.radians(C.get("lato",0));B=dict(c=tuple(C.get("centro",(0,0,.85))),r=(-math.sin(g),math.cos(g),0),u=(0,0,1),n=(math.cos(g),math.sin(g),0),w=C.get("larghezza",3.4),h=1.8)
                if a=="salone":
                    k=E.K["m"]["classe_g"][0];bpy.context.view_layer.update();c=k.matrix_world.translation;B["c"]=(c.x,c.y,.95)
        else:
            n=b if b in s.schermi else next((k for k in s.schermi if k.startswith(b[:3])),next(iter(s.schermi)));B=asse(s.schermi[n])
        cm=dict(C.get('camera',{}));cm.setdefault('riempi',.78 if b=='monitor' else 1.10 if b in('telefono','tablet') else 1.);s.vola=Camera(C["movimento"],B,s.dur,limiti=lim,**cm)
    def liv(s,t):
        u=t/s.dur;q=s.livello
        if s.arco=="accende": q*=.06+.94*(lambda x:x*x*(3-2*x))(min(1,max(0,(t-.35)/1.1)))
        elif s.arco=="spegne": q*=1-.92*(lambda x:x*x*(3-2*x))(min(1,max(0,(t-s.dur*.45)/1.)))
        elif s.arco=="battito": q*=1+.35*math.exp(-((t%1.12)/.18))
        return q
    def ls(s,t): return s.lsc*(1. if s.arco not in("accende",) else min(1,max(.0,(t-.9)/.5)))
    def muovi(s,t):
        P,M,le,f,fu,ro=s.vola(t);c=s.cam;P=Vector(P);d=(Vector(M)-P).normalized();q=d.to_track_quat("-Z","Y")@Quaternion((0,0,1),math.radians(ro))
        if q.dot(c.rotation_quaternion)<0: q.negate()
        c.location=P;c.rotation_quaternion=q;c.data.lens=le;x=c.data.dof;x.use_dof=True;x.aperture_fstop=f*(1 if s.vola.b["w"]<1.2 else .7);x.focus_distance=max(.03,fu);return [c]+list(s.ext(t))
    def luci(s,t):
        s.lu_(t)
        if getattr(s.E,"sfera_vera",False): s.E.sf.stato(t,1,.25+.55*abs(math.sin(t*5.1)*math.sin(t*2.3+.6)),0)
VDT=lambda t:16.4+t*.9
def scheda(i):
    C=_schede()[i];return (lambda w,h,sp:Rip(w,h,sp,C)),0,C["durata"]
