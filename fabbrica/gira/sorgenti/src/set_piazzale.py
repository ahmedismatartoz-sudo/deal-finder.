"""set_piazzale.py · piazzale del salone Skovo all'aperto, di notte, dopo la pioggia (agente ESTERNI 3). Usato da s10 e s11.
    P=Piazzale(w,h,sp)   P.S P.cam P.root P.schermi (monitor, tablet, telefono, v1..v3)   P.muovi(t) P.luci(t)
Sta dentro la citta' di set_citta.py (isolato x 14..71, y 308..392): facciata, insegna e salone sono quelli di s15 (set_salone.esterno), auto di set_auto.py, sfera di set_sfera.py.
Tutto e' figlio di `root`: dentro si ragiona con gli assi di volo_piazzale.py (facciata x=0, si guarda verso -X, +Y = destra).
Riflesso del totem sull'asfalto: fotogrammi piccoli delle pagine m10/m11 in src/tex_piazzale (si rifanno con  python3 src/set_piazzale.py  se cambiano le pagine)."""
import os,sys,math;_Q=os.path.dirname(os.path.abspath(__file__));sys.path[:0]=[] if _Q in sys.path else [_Q]
TX=_Q+"/tex_piazzale"
if __name__=="__main__":
    import subprocess,shutil,glob;from PIL import Image
    F=os.path.dirname(_Q);os.makedirs(TX,exist_ok=True)
    for pg,W,H,T in(("m10",1920,1080,[48.66,48.95,49.1,49.25,49.5,49.9,50.25,50.5,50.9,51.1,51.4,51.8,52.05,52.2,52.35,52.65,53.0]),("m11",1920,1080,[53.0,53.2,53.5,53.8,54.2,54.6,55.3,56.0,57.1,57.5,58.6,59.1,59.4,59.9,61.0,62.0])):
        D="/dev/shm/tp_"+pg;shutil.rmtree(D,ignore_errors=True);subprocess.run([F+"/web.sh","python3",F+"/uscite/ui.py",f"{F}/ui/{pg}.html",D,str(W),str(H),",".join(map(str,T))],cwd=F)
        for f in glob.glob(f"{TX}/{pg}_*"): os.remove(f)
        for f in glob.glob(D+"/*.jpg"): Image.open(f).resize((640,360),Image.LANCZOS).save(f"{TX}/{pg}_{os.path.basename(f)[:-4]}.png")
        shutil.rmtree(D,ignore_errors=True)
    sys.exit()
from comune_v1 import *
import set_citta as CI,set_strada as ST,set_salone as SS,set_auto as AU,volo_piazzale as VP
from set_salone import metti,tremolo
from set_scrivania import solido
from set_sfera import Sfera
from mondo import Costr,inst
mj=VP.mj;X0,Y0,Z0=42.5,362.,.16                                                # il centro della facciata nella citta'
BLU,GHI,VE,CAL=(.16,.42,1),(.80,.90,1),(.10,1,.40),(1,.66,.36)
def nn(m): m.cycles.emission_sampling="NONE";return m
class Piazzale:
    def __init__(s,w,h,sp,telo=()):
        S=s.S=reset();CI.cicli_citta(S,w,h,sp,blur=sp>5);c=S.cycles;c.max_bounces=3;c.glossy_bounces=2;c.transparent_max_bounces=10;c.adaptive_threshold=.06
        cd=bpy.data.cameras.new("c");s.cam=link(bpy.data.objects.new("c",cd));S.camera=s.cam;cd.clip_start=.02;cd.clip_end=5000;cd.dof.aperture_blades=8
        s.salone();s.C=CI.Citta(S,libero=[(13,72,307,393)],traffico=False);s.C.regola(finestre=1)
        prima=set(bpy.data.objects);s.spe=mat("sch_spento",(.004,.005,.008),.08);s.root=R=vuoto("piazzale",(X0,Y0,Z0),(0,0,-math.pi/2));s.schermi={}
        s.tutti=s.schermi;s.terra();s.lampioni();s.auto();s.cartelli();s.totem();s.cofano();s.lastre();s.fili()
        s.sf=Sfera(VP.R,tuple(VP.C0),luce=1.,particelle=400)
        for o in s.sf.anelli: bpy.data.objects.remove(o,do_unlink=True)
        s.schermi=dict(s.tutti);s.sf.anelli=[];s.sf.mossi=[s.sf.P]
        for o in bpy.data.objects:                                              # tutto il mio dentro root (il padre non si muove: basta la matrice locale)
            if o not in prima and o is not R and o.parent is None: o.parent=R
        s.cam.parent=R
        for m in bpy.data.materials:
            if m.node_tree:
                for n in m.node_tree.nodes:
                    if n.type=="TEX_NOISE" and n.inputs["Detail"].default_value>3: n.inputs["Detail"].default_value=3
    # ---------------------------------------------------------------- salone visto da fuori (quello di s15) girato sulla citta'
    def salone(s):
        SS._volta=lambda:None;p=set(bpy.data.objects);K=s.K=SS.costruisci(s.S,sfondo_auto=False,protagonista=False,ruote=False,fuori=False);SS.esterno(K);SS.livelli(K,arch=3.,doghe=4.,dietro=0,bordo=0,bordo2=0,fill=1.4,muso=0,terra=0,ruote=0,totem=0,banco=2,faretti=1.5,marchio=1.)
        for o in list(bpy.data.objects):
            if o not in p and o.name.split(".")[0] in("piazzale","cordolo","guida","tot","pal","plh","pr","pr2","polvere","nebbia"): bpy.data.objects.remove(o,do_unlink=True)
        bpy.context.view_layer.update();M=Matrix.Translation((X0,Y0,Z0))@Matrix.Rotation(-math.pi/2,4,"Z")@(Matrix.Translation((7,9.62,0))@Matrix.Rotation(math.pi/2,4,"Z")).inverted();O=[o for o in bpy.data.objects if o not in p and o.parent is None]
        for o in O: o.matrix_world=M@o.matrix_world
        for k in("ins_t","gronda","lucer"): nn(K[k])
        for o in bpy.data.objects:
            if o.name.startswith(("ti_m","ti_t")): o.visible_diffuse=False
    # ---------------------------------------------------------------- asfalto, righe, guide di luce
    def terra(s):
        asf=ST.bagnato("piazzale_v","Asf",2.6,.24,(.445,.54),(.09,.28),0.,.42,.20);mesh("lotto",[(-.1,-27.4,.01),(53,-27.4,.01),(53,27.4,.01),(-.1,27.4,.01)],[(0,1,2,3)],asf)
        m,t,b=nodi("vernice_p");P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];t.links.new(rampa(t,rumore(t,6,3,.7,P).outputs[0],[(.34,(.10,.10,.10)),(.46,(.62,.62,.60))]).outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.22;s.gui=nn(emis("guida_p",BLU,5));nero=s.nero=mat("p_nero",(.012,.012,.014),.32,.7);s.sta=ST.emis_on("striscia_p",BLU,9);B=Costr("righe");G=Costr("guide");s.str=[]
        for sg in(-1,1):
            G.box((13.5+12,sg*2.35,.014),(37,.05,.012),s.gui)
            for f in(0,1):
                for k in range(9):
                    c,a=VP.posto(sg,f,k-.5);u=np.array([math.cos(a),math.sin(a)]);q=c[:2]-u*.35;B.box((q[0],q[1],.013),(5.4,.10,.004),m,rz=a)
        B.fine();G.fine()
        for x in np.arange(2,52,3.4):                                            # dissuasori bassi sul confine
            for y in(-26.8,26.8): cil("paletto",(x,y,.45),.06,.9,nero,10)
    def lampioni(s):
        """pali a doppio braccio con pannello LED caldo"""
        s.mla=nn(emis("lampada_p",(1,.74,.44),34));B=Costr("palo_p");s.lam=[];s.mal=ST.aria("nebbia_alone_p",(1,.62,.30),.34,4.6,on=False)
        for x in(3.5,14.6,25.7,36.8):
            for y in(-9.3,9.3):
                B.cil((x,y,0),(x,y,7.6),.075,s.nero,12,.05);B.box((x,y,.08),(.42,.42,.16),s.nero)
                for d in(-1,1):
                    B.box((x,y+d*.75,7.58),(.10,1.4,.07),s.nero);B.box((x,y+d*1.25,7.55),(.34,.74,.07),s.nero);B.box((x,y+d*1.25,7.508),(.26,.62,.014),s.mla);o=ST._solo_occhio(sfera("nebbia_alone",(x,y+d*1.25,7.46),.95,s.mal,20));o.visible_glossy=False
                l=luce("lamp_p","SPOT",(x,y,7.45),5200,CAL,.35,spot=150,blend=.9,guarda=(x,y,0));l.visible_camera=l.visible_glossy=False;s.lam.append((l,5200))
        B.fine()
        for y in(-6.5,6.5): l=luce("salone_l","AREA",(1.6,y,4.9),1500,(1,.80,.58),11,.5,guarda=(6,y,0));l.visible_camera=l.visible_glossy=False;s.lam.append((l,1500))
    # ---------------------------------------------------------------- auto: cinque vere (lo stock) + copie
    STO={(1,0,1):("tt","Audi TT",19800),(-1,0,1):("classe_g","Classe G 500",45500),(1,0,2):("x4","BMW X4",24900),(-1,0,2):("q7","Audi Q7",27900),(1,0,3):("sl","Mercedes SL",34900)}
    def auto(s):
        s.D={};s.posti=[];pr={}
        for q,(k,n,e) in s.STO.items():
            c,a=VP.posto(*q);P,D=getattr(AU,k)();P.location=c+np.array([0,0,.01]);P.rotation_euler.z=a;s.D[k]=(P,D);pr[k]=(P,D);D["accendi"](0,anello=.10);s.posti.append((q,n,e))
        bpy.context.view_layer.update();giro=("q7","x4","sl","classe_g","x4","q7","sl","x4","classe_g","q7");NM=dict(q7="Audi Q7",x4="BMW X4",sl="Mercedes SL",classe_g="Classe G",tt="Audi TT");PZ=(31500,22400,18900,38700,26300,29800,41200,17600,35400,23900,28700,33600,21900,46800,19500,25200,30900);i=0;cop=[]
        for k in range(8):
            for sg in(-1,1):
                for f in(0,1):
                    q=(sg,f,k)
                    if q in s.STO or (f==1 and k>6) or (f==0 and k==0): continue
                    m=giro[(i*3+f)%10];c,a=VP.posto(sg,f,k);P,D=pr[m];cop.append((D["col"],f"copia{i}",Matrix.Translation(c+np.array([0,0,.01]))@Matrix.Rotation(a,4,"Z")@P.matrix_world.inverted()));s.posti.append((q,NM[m],PZ[i%17]));i+=1
        for col,n,M in cop: o=copia(col,n,(0,0,0),0);o.matrix_world=M
        # vernici: le copie prendono un colore dal posto in cui stanno (le cinque vere tengono il loro)
        for k,(P,D) in pr.items(): s.colora(D["vernice"])
        for n in pr["tt"][1]["vernice"].node_tree.nodes:                        # da vicino, sul cofano, scaglie piu' fini
            if n.type=="MATH" and n.operation=="MULTIPLY" and abs(n.inputs[1].default_value-.55)<1e-4: n.inputs[1].default_value=.14
        # un tocco di luce fredda di taglio sulle auto del corridoio
        for sg in(-1,1): l=luce("taglio_p","AREA",(13,sg*1.0,6.2),1300,(.70,.82,1),17,.4,guarda=(12,sg*5.6,.8));l.visible_camera=l.visible_glossy=False;s.lam.append((l,1300))
    def colora(s,m):
        r=CI.R_(m.node_tree);mx=[n for n in m.node_tree.nodes if n.type=="MIX" and n.data_type=="RGBA"][0];x,y,_=r.xyz(r.n("ShaderNodeNewGeometry").outputs["Position"]);a=r.sub(Y0,y);b=r.sub(x,X0);sg=r.gt(b,0.);ab=r.m("ABSOLUTE",b);f=r.gt(ab,9.3);yc=r.mixf(f,VP.YI,VP.YE);sn,cs=math.sin(VP.ANG),math.cos(VP.ANG)
        u=r.m("FLOOR",r.add(r.m("DIVIDE",r.add(r.mul(r.sub(a,VP.PX),sn),r.mul(r.sub(ab,yc),cs)),VP.PASSO*sn),.5));mio=r.mul(r.sub(1.,f),r.gt(u,.5),r.lt(u,3.5));h=r.bianco(r.cb(u,r.add(sg,r.mul(f,3.)),5.))[0];c=r.ramp(h,[(0,(.012,.013,.016)),(.22,(.30,.31,.33)),(.40,(.055,.060,.070)),(.55,(.55,.55,.54)),(.70,(.010,.028,.085)),(.82,(.14,.010,.012)),(.90,(.16,.15,.13))],"CONSTANT")
        for i,k in((6,1.2),(7,.42)): v=tuple(mx.inputs[i].default_value)[:3];r._(mx.inputs[i],r.mix(mio,r.sc(c,k),v))
    # ---------------------------------------------------------------- cartellini: colonnina nera, lastra scura, bordo e cifre accese (il colore dell'oggetto R = acceso)
    def cartelli(s):
        s.ta=[];M=dict(cif=ST.emis_on("cart_cifre",(.84,.92,1),2.6),bor=ST.emis_on("cart_bordo",(.16,.44,1),4.5),ver=ST.emis_on("cart_verde",(.10,1,.42),3.4),las=mat("cart_lastra",(.008,.010,.016),.10,0,1));W,H=1.26,.70;B=Costr("colonnina");B.cil((0,0,0),(0,0,2.1),.028,s.nero,10);B.box((0,0,.02),(.34,.34,.04),s.nero);B.box((-.01,0,2.45),(.05,W,H),M["las"]);col=B.fine(agg=False)
        def bordo(m,n):
            B=Costr(n);e=.022
            for y,z,a,b in((0,H/2,W,e),(0,-H/2,W,e),(-W/2,0,e,H),(W/2,0,e,H)): B.box((.02,y,2.45+z),(.02,a,b),m)
            return B.fine(agg=False)
        bb,bv=bordo(M["bor"],"cart_b"),bordo(M["ver"],"cart_bv");eu=lambda v:f"{v:,}".replace(",",".")+" €"
        def testo(tx,mis,z,m,E): o=scritta("cart_t",tx,mis,m,700);o.location=(.0265,0,z);o.data.resolution_u=4;o.visible_shadow=False;return figlio(o,E)
        ordine=sorted(s.posti,key=lambda q:VP.PX+VP.PASSO*q[0][2]+(4.5 if q[0][1] else 0)+(.9 if q[0][0]>0 else 0))
        for i,((sg,f,k),n,p) in enumerate(ordine):
            c,a=VP.posto(sg,f,k);pos=(c[0]+.05,sg*(abs(c[1])-2.32),.01);E=vuoto("cart",pos,(0,0,-sg*math.radians(17)));figlio(inst(col,(0,0,0),n="colonnina"),E);t0=VP.T_ONDA+.04*i;tt=(sg,f,k)==VP.TTS
            nm=testo(n,.14,2.655,M["cif"],E);b=figlio(inst(bb,(0,0,0),n="cart_b"),E);v=[testo(eu(p),.30,2.37,M["cif"],E)];u=np.array([math.cos(a),math.sin(a)]);q=c[:2]+u*2.75;st=box("striscia",(q[0],q[1],.016),(.045,1.9,.012),s.sta,rz=a);st.visible_diffuse=False
            if tt: v+=[testo(eu(18900),.30,2.37,M["ver"],E),testo("Venduta",.30,2.37,M["ver"],E),figlio(inst(bv,(0,0,0),n="cart_bv"),E)]
            s.ta.append(dict(t=t0,o=[nm,b,v[0],st],tt=v[1:] if tt else None,P=VP.V(pos[0],pos[1],2.84)))
    # ---------------------------------------------------------------- totem LED 16:9
    def totem(s):
        W,H=VP.TW,VP.TH;P=s.tot=vuoto("totem",tuple(VP.TOT));sc=figlio(piano("sch_monitor",W,H,s.spe),P);s.schermi["monitor"]=sc;figlio(box("tot_dietro",(-.03,0,0),(.04,W,H),attesa()),P);g=figlio(CI.schermo_griglia("nebb_griglia",W,H,None,.0125,(2.5,7.)),P);g.location=(.03,0,0)
        al=mat("tot_al",(.10,.105,.115),.28,1)
        for y,z,a,b in((0,H/2+.09,W+.36,.18),(0,-H/2-.09,W+.36,.18),(-W/2-.09,0,.18,H),(W/2+.09,0,.18,H)): figlio(box("tot_corn",(-.13,y,z),(.36,a,b),al,.02),P)
        figlio(box("tot_cassa",(-.24,0,0),(.30,W-.3,H-.3),s.nero,.02),P);s.mfi=nn(emis("tot_filo",BLU,0));figlio(box("tot_filo",(.055,0,-H/2-.12),(.02,W+.2,.035),s.mfi),P)
        for y in(-2.6,2.6): figlio(box("tot_gamba",(-.22,y,-H/2-.62),(.22,.34,1.24),al,.02),P);figlio(box("tot_base",(-.15,y,-VP.TOT[2]+.09),(1.5,.9,.16),s.nero,.02),P)
        s.f=[];
        for pg in("m10","m11"): s.f+=[(int(f[4:-4])/1000,f) for f in os.listdir(TX) if f.startswith(pg+"_") and f.endswith(".png")]
        s.f.sort();s.ft=np.array([a for a,_ in s.f]);s.im=[bpy.data.images.load(f"{TX}/{f}") for _,f in s.f];s.med=[]
        for i in s.im: a=np.empty(i.size[0]*i.size[1]*4,np.float32);i.pixels.foreach_get(a);a=a.reshape(-1,4)[:,:3];s.med.append(np.where(a<.04045,a/12.92,((a+.055)/1.055)**2.4).mean(0))
        m=nn(bpy.data.materials.new("tot_rif"));m.use_nodes=True;r=CI.R_(m.node_tree);r.t.nodes.clear();o=r.n("ShaderNodeOutputMaterial");e=r.n("ShaderNodeEmission");uv=r.n("ShaderNodeUVMap").outputs[0];s.n0,s.n1=[r.n("ShaderNodeTexImage",extension="EXTEND") for _ in(0,1)];[r._(q.inputs[0],uv) for q in(s.n0,s.n1)];s.mx=r.n("ShaderNodeMix",data_type="RGBA");r._(s.mx.inputs[6],s.n0.outputs[0]);r._(s.mx.inputs[7],s.n1.outputs[0]);r._(e.inputs[0],s.mx.outputs[2]);s.e=e.inputs[1];r._(o.inputs[0],e.outputs[0])
        k=figlio(piano("nebb_rif",W,H,m),P);k.location=(.045,0,0);k.visible_camera=k.visible_shadow=k.visible_diffuse=k.visible_transmission=False;s.lt=figlio(luce("tot_luce","AREA",(.3,0,0),0,(1,1,1),W,H,guarda=(9,0,0)),P);s.lt.visible_camera=s.lt.visible_glossy=False
    # ---------------------------------------------------------------- tablet e telefono sul cofano della TT
    def cofano(s):
        ti=mat("p_titanio",(.34,.335,.33),.26,1);sc=mat("p_scuro",(.035,.037,.042),.30,.9);lu=mat("p_lucido",(.003,.003,.004),.03,0,1);al=mat("p_alu",(.55,.56,.58),.24,1);s.pan={}
        for n,c,w,h,r in(("tablet",VP.TB,VP.BW,VP.BH,.012),("telefono",VP.TE,VP.PW,VP.PH,.0092)):
            P=vuoto("P_"+n,tuple(c),(0,-VP.INC,VP.RZ));e=.0062 if n=="telefono" else .0165;q=.0046 if n=="telefono" else .008;t_=n=="telefono"
            solido("corpo_"+n,w+e+.0015,h+e+.0015,.008 if t_ else .0068,r+.0035,.0022,ti if t_ else sc,.0022,c=(-.0044,0,0),P=P,seg=10,bs=5);solido("vetro_"+n,w+e-.0012,h+e-.0012,.0010,r+.002,.0005,lu,c=(-.0002,0,0),P=P,seg=10,bs=3)
            a=figlio(piano("sch_"+n,w,h,s.spe,r),P);a.location.x=.0009;s.schermi[n]=a;l=figlio(luce("l_"+n,"AREA",(0,0,0),0,(1,1,1),h*.96,w*.96),P);l.location=(.003,0,0);l.rotation_mode="XYZ";l.rotation_euler=(0,-math.pi/2,0);l.visible_camera=l.visible_glossy=False;s.pan[n]=(l,w*h)
            d=.060 if t_ else .105;z0=-h/2-.004;solido("appoggio_"+n,.050 if t_ else .15,h*.62,.0042,.010,.0016,al,c=(-.0125,0,-h*.17),P=P);figlio(box("mensola_"+n,(.0005,0,z0-.0035),(.030,.046 if t_ else .13,.0045),al,.0012),P);g=solido("gamba_"+n,.040 if t_ else .12,h*.60,.0036,.009,.0014,al,c=(-.0125-d*.5,0,-h*.23),P=P);g.rotation_euler.y=.62
    # ---------------------------------------------------------------- tre lastre di vetro in fila sopra la sfera
    def lastre(s):
        s.L={};ve=mat("lastra_v",(.010,.016,.030),.06,.2,1);s.mlb=nn(emis("lastra_b",(.30,.58,1),0))
        for k,(c,a) in VP.LAS.items():
            P=vuoto("lastra_"+k,tuple(c),(0,.10,a));w,h=VP.LW,VP.LH;solido("las_"+k,w+.13,h+.13,.035,.10,.006,ve,c=(-.022,0,0),P=P,seg=10);sc=figlio(piano("sch_"+k,w,h,s.spe,.06),P);sc.location.x=.004;s.schermi[k]=sc;q=[];r_=.10;W2,H2=(w+.13)/2,(h+.13)/2
            for cx,cy,a0 in((W2-r_,H2-r_,0),(-W2+r_,H2-r_,90),(-W2+r_,-H2+r_,180),(W2-r_,-H2+r_,270)): q+=[(.0,cx+r_*math.cos(math.radians(a0+15*i)),cy+r_*math.sin(math.radians(a0+15*i))) for i in range(7)]
            figlio(tubo("las_b"+k,q,.006,s.mlb,chiuso=True),P);s.L[k]=P
    # ---------------------------------------------------------------- fili di luce (30 punti ciascuno, rifatti a ogni istante)
    def fili(s):
        C=((.14,.40,1),(.34,.64,1),(.36,.24,1));s.mf=[nn(emis(f"filo_p{i}",c,0)) for i,c in enumerate(C)];s.mg=nn(emis("goccia_p",(.76,.88,1),14));s.fi=[]
        def crea_(n,m,N=26): o=tubo(n,[(0,0,-9)]*N,1.,m);o.visible_shadow=o.visible_diffuse=False;o.data.bevel_resolution=1;return o
        for i,q in enumerate(s.ta):
            if q["P"][0]<19.5: s.fi.append((q["P"],q["t"],crea_(f"filo_p{i}",s.mf[i%3]),crea_(f"goccia_p{i}",s.mg,8)))
        s.rt=nn(emis("filo_r",(.40,.70,1),4));s.ri={k:(crea_("rientro_"+k,s.rt,30),crea_("rientro_g"+k,s.mg,10)) for k in VP.RIENTRO};s.mt=nn(emis("filo_t",(.40,.70,1),8));s.ft_=crea_("filo_totem",s.mt)
    @staticmethod
    def stendi(o,B,x0,x1,da,r,forma=None):
        P=o.data.splines[0].points;N=len(P)
        for j,z in enumerate(P): b=B(x0+(x1-x0)*j/(N-1));z.co=(*b,1);z.radius=r*max(.12,float(np.linalg.norm(b-da)))*(forma(j/(N-1)) if forma else 1)
    # ================================================================ istanti
    def voce(s,t): return VP.volo3.voce_l(t) if t<56.9 else (.5*abs(math.sin(t*7.3)*math.sin(t*2.9+1)) if 57.2<t<59.0 or 59.4<t<60.9 else 0.)
    def muovi(s,t):
        q=VP.posa(t);metti(s.cam,q);s.cam.data.dof.use_dof=True;v=s.voce(t);lam=lambda a,d=.10:math.exp(-max(0,t-a)/d)*(t>=a);c=VP.sfera_c(t);s.c=c;fr=mj((t-60.4)/.8)
        arr=sum(lam(a+.50,.18) for a in VP.RIENTRO.values());gu=1+.05*lam(VP.T_VIA+.25,.2)+.035*arr;s.sf.P.location=c;s.sf.P.scale=(gu,)*3
        a47=1-mj((t-47)/.5);s.sf.stato(t,1,min(1.,.62*v+.5*arr+.4*lam(VP.T_TOT,.25)+fr*(.14+.10*math.sin(t*4.4))*(t<61.8)),0)
        for i,(k,P) in enumerate(s.L.items()):                                  # le lastre si girano verso di noi ognuna al suo posto (mai una sull'altra), poi si richiudono di taglio
            C=np.array(VP.LAS[k][0]);a=VP.T_LAS[i];u=VP.g3((t-a)/.62)*(t>a);b=mj((t-VP.T_VIA-.05*i)/.28);e=u*(1-b);P.location=C+np.array([0,0,-.55*(1-u)-.35*b+.03*math.sin(t*1.5+i*1.9)*e]);P.scale=(1,1,1);P.rotation_euler.z=VP.LAS[k][1]+(1-u)*1.52-b*1.52+.02*math.sin(t*1.1+i)*e
            s.via(s.tutti[k],e<.02);[setattr(o,"hide_render",e<.012) for o in P.children]
        s.via(s.tutti["monitor"],t<VP.T_TOT);return [s.cam,s.sf.P]+(list(s.L.values()) if t<49.1 else [])
    def via(s,o,si): 
        x=-900. if si else {"sch_monitor":0.}.get(o.name,.004 if o.name.startswith("sch_v") else o.location.x);o.location.x=x
    def fuoco(s,t): return float(VP.posa(t)["fuoco"])
    def luci(s,t):
        D=s.cam.location;da=np.array(D);v=s.voce(t);lam=lambda a,d=.10:math.exp(-max(0,t-a)/d)*(t>=a);ac=.34+.66*mj((t-47.3)/1.7);giu=1-.80*mj((t-59.3)/1.7);amb=ac*giu;K=s.K
        for l,e in s.lam: l.data.energy=e*amb
        forza(s.mla,34*(.15+.85*amb));s.mal.node_tree.nodes["forza"].outputs[0].default_value=.34*amb;SS.luci_esterno(K,.12+.88*amb);K["l_gr"].data.energy=900*amb;forza(K["ins_t"],.10+2.0*mj((t-48.9)/.5)*(giu-.15)/.85);forza(s.gui,1+5*amb);s.C.regola(vita=1,lampioni=.55+.45*ac,tempo=t)
        # totem: riflesso e luce come la pagina
        on=0 if t<VP.T_TOT else 1.;i=int(np.clip(np.searchsorted(s.ft,t,side="right")-1,0,len(s.ft)-1));j=min(i+1,len(s.ft)-1);u=0 if i==j else float(np.clip((t-s.ft[i])/(s.ft[j]-s.ft[i]),0,1));s.n0.image,s.n1.image=s.im[i],s.im[j];s.mx.inputs[0].default_value=u;c=s.med[i]*(1-u)+s.med[j]*u+.006;g=float(c.max())
        s.e.default_value=3.6*on*(.35+.65*giu)+6*lam(VP.T_TOT,.12);s.lt.data.color=tuple(float(.35+.65*q/g) for q in c);s.lt.data.energy=(2600*(.05+g**.62)*(.3+.7*giu)+2600*lam(VP.T_TOT,.14))*on;forza(s.mfi,(1+6*on)*(.3+.7*giu))
        # cartellini
        for q in s.ta:
            k=0 if t<q["t"] else min(1.,(t-q["t"])/.05)*(1+1.6*math.exp(-(t-q["t"])/.16));k*=max(0.,(giu-.35)/.65);[colo(o,k) for o in q["o"]]
            if q["tt"]:
                a,b,bo=q["tt"];x=t>=VP.T_PREZZO;y=t>=VP.T_FIRMA;f=k*(1+1.5*lam(VP.T_PREZZO,.2)+1.5*lam(VP.T_FIRMA,.2));q["o"][2].hide_render=q["o"][1].hide_render=x;a.hide_render=not x or y;b.hide_render=not y;bo.hide_render=not x;[colo(o,f) for o in(a,b,bo)]
        # fari diurni: si svegliano col proprio cartellino
        w=mj((t-48.8)/.6)*giu
        for k,(P,D) in s.D.items(): D["accendi"](0,anello=.10+.55*w,stop=.1)
        # fili dalla sfera ai cartellini
        C=s.c;sp=1-mj((t-49.95)/.55);[forza(m,2.6*sp) for m in s.mf]
        for i,(q,a,o,g_) in enumerate(s.fi):
            x=(t-a+.34)/.34;vis=0<x and sp>.01;o.hide_render=not vis;g_.hide_render=not(vis and t<a+.9)
            if not vis: continue
            e=q-C;L=float(np.linalg.norm(e));w_=VP.V(-e[1],e[0],0)*(.10 if i%2 else -.10);p1=C+VP.V(e[0]*.10,e[1]*.72,.10*L)+w_;p2=q+VP.V(-e[0]*.06,-e[1]*.06,.30*L)+w_*.4;B=lambda u:C*(1-u)**3+p1*(3*u*(1-u)**2)+p2*(3*u*u*(1-u))+q*u**3;x1=min(1.,VP.g3(x*.8)*1.02);x0=min(.98*x1,.95/L);s.stendi(o,B,x0,max(x1,x0+1e-3),da,.00095)
            y=((t-a+.30)/.42)%1;s.stendi(g_,B,max(x0,min(x1,y)-.07),max(x0+1e-3,min(x1,y)),da,.0024,lambda j:math.sin(math.pi*(j*.9+.05)))
        # il filo che accende il totem
        a=VP.T_TOT;x=(t-a+.22)/.22;s.ft_.hide_render=not(0<x and t<a+.5)
        if 0<x and t<a+.5: q=VP.TOT+VP.V(.05,0,VP.TH/2);e=q-C;B=lambda u:C+e*u+VP.V(0,0,.9)*math.sin(math.pi*u)+VP.V(1.4,0,0)*math.sin(math.pi*u);s.stendi(s.ft_,B,.12,max(.13,min(1,VP.g3(x*.9))),da,.0016);forza(s.mt,9*(1-mj((t-a)/.5)))
        # dagli schermi la luce rientra nella sfera
        for k,(o,g_) in s.ri.items():
            a=VP.RIENTRO[k];vis=a-.45<t<a+1.05;o.hide_render=not vis;g_.hide_render=not a-.1<t<a+.60
            if not vis: continue
            q=dict(monitor=VP.TOT+VP.V(.1,0,VP.TH/2),tablet=VP.TB,telefono=VP.TE)[k];e=C-q;L=float(np.linalg.norm(e));p1=q+VP.V(e[0]*.05,e[1]*.05,.42*L);p2=C-e*.30+VP.V(.8,0,.3);B=lambda u:q*(1-u)**3+p1*(3*u*(1-u)**2)+p2*(3*u*u*(1-u))+C*u**3;x=mj((t-a+.45)/.55);z=mj((t-a-.45)/.60);s.stendi(o,B,min(z*.92,.92),max(.02,x*.94),da,.00075);y=mj((t-a+.1)/.62);s.stendi(g_,B,max(0,y*.94-.08),max(.01,y*.94),da,.0020,lambda j:math.sin(math.pi*(j*.9+.05)))
        # luce che esce da tablet, telefono, lastre
        for k,on_,cf in(("tablet",mj((t-53.0)/.6),(.55,.70,1)),("telefono",mj((t-55.0)/.5),(.42,.62,1))):
            l,A=s.pan[k];z=lam(VP.T_FIRMA,.25) if k=="tablet" else lam(57.4,.25);l.data.energy=A*34*on_*(1+1.4*z)*(.1+.9*(1-mj((t-59.3)/.5)));l.data.color=tuple(a*(1-min(1,z))+b*min(1,z) for a,b in zip(cf,VE))
        forza(s.mlb,3.2*(t<49.1));s.sf.luce_k=2.2*(1+.8*lam(VP.T_TOT,.2))*(.75+.25*ac)*(1+.35*(1-giu));s.sf.nascondi(False);s.S.cycles.film_exposure=1.10
def colo(o,k):
    c=o.color
    if abs(c[0]-k)>1e-4: o.color=(k,c[1],c[2],1)
def attesa():
    """parete LED in attesa: blu profondo, piu' chiaro in basso, moduli appena visibili"""
    m=nn(bpy.data.materials.new("tot_spento"));m.use_nodes=True;r=CI.R_(m.node_tree);r.t.nodes.clear();x,y,z=r.xyz(r.n("ShaderNodeTexCoord").outputs["Object"]);e=r.n("ShaderNodeEmission");e.inputs[0].default_value=(.10,.30,1,1);d=r.add(r.m("POWER",r.m("DIVIDE",y,4.2),2),r.m("POWER",r.m("DIVIDE",r.add(z,2.25),3.2),2));g=lambda q,p:r.lt(r.m("ABSOLUTE",r.sub(r.m("FRACT",r.m("DIVIDE",q,p)),.5)),.488);r._(e.inputs[1],r.mul(r.add(.012,r.mul(r.m("EXPONENT",r.mul(d,-2.2)),.13)),r.add(.86,r.mul(g(y,1.),g(z,.9),.14))));gl=r.n("ShaderNodeBsdfGlossy");gl.inputs[0].default_value=(.04,.04,.045,1);gl.inputs["Roughness"].default_value=.25;a=r.n("ShaderNodeAddShader");r._(a.inputs[0],e.outputs[0]);r._(a.inputs[1],gl.outputs[0]);o=r.n("ShaderNodeOutputMaterial");r._(o.inputs[0],a.outputs[0]);return m
