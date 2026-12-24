"""set_piazza.py · ESTERNI 2 · piazza di una Milano inventata, ore 2:00, appena piovuto (s06, s07). Eredita materiali, palazzi, foschia e livelli della via di set_strada.
Cinque telefoni alti 12 m piantati nella pietra, schermo LED 24x13,5 su traliccio, Classe G sotto i fari da set fotografico, totem 3:4 col post. Misure e volo in volo_piazza.py; riflessi degli schermi in tex_piazza/ (rifai.sh)."""
from set_strada import *
from set_strada import _lampione,_ob,_nuovo,_solo_occhio,_Q,_mat,_mix,_gruppo_foschia
import volo_piazza as vp
TX=_Q+"/tex_piazza";MJ=lambda x:(lambda x:x**3*(10-15*x+6*x*x))(min(1.,max(0.,x)))
TINTE=[(.05,.62,.52),(.48,.17,1.),(.06,.30,1.),(.26,.68,1.),(1.,.17,.20)]            # luce di ogni telefono, come le tinte delle pagine (CH in ui/social2.js)
VERDE=(.10,1.,.42)
def americana(B,a,b,m,L=.7,r=.045):
    """traliccio a sezione quadra"""
    a,b=Vector(a),Vector(b);d=(b-a).normalized();u=Vector((1,0,0)) if abs(d.x)<.5 else Vector((0,1,0));w=d.cross(u).normalized();n=max(1,round((b-a).length/L));q=[(u*i+w*j)*L/2 for i,j in((-1,-1),(1,-1),(1,1),(-1,1))]
    for c in q: B.cil(a+c,b+c,r,m,8)
    for i in range(n):
        p0,p1=a.lerp(b,i/n),a.lerp(b,(i+1)/n)
        for j in range(4): c,e=q[j],q[(j+1)%4];B.cil(p0+(c if (i+j)%2 else e),p1+(e if (i+j)%2 else c),r*.5,m,5,tappi=False);B.cil(p1+c,p1+e,r*.5,m,5,tappi=False)
def tondo(w,h,r,seg=9):
    P=[]
    for cx,cy,a0 in((w/2-r,h/2-r,0),(-w/2+r,h/2-r,90),(-w/2+r,-h/2+r,180),(w/2-r,-h/2+r,270)):
        for i in range(seg+1): a=math.radians(a0+90*i/seg);P.append((cx+r*math.cos(a),cy+r*math.sin(a)))
    return P
def scocca(n,w,h,r,x0,x1,m,bis=.05):
    """lastra a spigoli tondi da x0 (dietro) a x1 (davanti)"""
    P=tondo(w,h,r);k=len(P);v=[(x0,*p) for p in P]+[(x1,*p) for p in P];f=[tuple(range(k,2*k)),tuple(range(k-1,-1,-1))]+[(i,(i+1)%k,k+(i+1)%k,k+i) for i in range(k)];o=mesh(n,v,f,m)
    for i,p in enumerate(o.data.polygons): p.use_smooth=i>1
    b=o.modifiers.new("b","BEVEL");b.width=bis;b.segments=3;b.limit_method="ANGLE";b.angle_limit=math.radians(50);return o
class Schermo:
    """schermo vivo: buco per la pagina, copia luminosa che si vede SOLO nei riflessi, luce del colore della pagina"""
    def __init__(s,n,w,h,P,W,r=0.,tinta=None,forte=4.,quota=.5):
        s.n,s.W,s.tinta,s.forte,s.quota=n,W,tinta,forte,quota;s.sch=figlio(piano("sch_"+n,w,h,None,r),P);s.S={}
        m=bpy.data.materials.new("rif_"+n);m.use_nodes=True;m["nofo"]=1;m.cycles.emission_sampling="NONE";t=m.node_tree;t.nodes.clear();N=t.nodes.new;L=t.links.new;uv=N("ShaderNodeUVMap").outputs[0];s.i=[N("ShaderNodeTexImage"),N("ShaderNodeTexImage")];s.mx=N("ShaderNodeMix");s.mx.data_type="RGBA";s.e=N("ShaderNodeEmission");o=N("ShaderNodeOutputMaterial")
        for q,k in zip(s.i,(6,7)): q.extension="EXTEND";L(uv,q.inputs[0]);L(q.outputs[0],s.mx.inputs[k])
        L(s.mx.outputs[2],s.e.inputs[0]);L(s.e.outputs[0],o.inputs[0]);k=figlio(piano("nebb_rif_"+n,w,h,m,r),P);k.location.x=.03;k.visible_camera=k.visible_shadow=k.visible_diffuse=k.visible_transmission=False
        l=s.l=luce("luce_"+n,"AREA",(.35,0,0),0,(1,1,1),w*.92,h*.92,guarda=(9.,0,-1.2));figlio(l,P);l.visible_camera=l.visible_glossy=False
    def pagina(s,pag):
        if pag not in s.S:
            f=sorted(x for x in os.listdir(TX) if x.startswith(pag+"_") and x[len(pag)+1:-4].isdigit());im=[bpy.data.images.load(f"{TX}/{x}") for x in f];me=[]
            for i in im: a=np.empty(i.size[0]*i.size[1]*4,np.float32);i.pixels.foreach_get(a);a=a.reshape(-1,4)[:,:3];me.append(np.where(a<.04045,a/12.92,((a+.055)/1.055)**2.4).mean(0))
            s.S[pag]=(np.array([int(x[len(pag)+1:-4])/1000 for x in f]),im,np.array(me))
        return s.S[pag]
    def stato(s,t,pag,k=1.,tinta=None,W=None):
        T,im,me=s.pagina(pag);i=int(np.clip(np.searchsorted(T,t,side="right")-1,0,len(T)-1));j=min(i+1,len(T)-1);u=0. if i==j else float(np.clip((t-T[i])/(T[j]-T[i]),0,1))
        for q,x in zip(s.i,(i,j)):
            if q.image!=im[x]: q.image=im[x]
        s.mx.inputs[0].default_value=u;c=me[i]*(1-u)+me[j]*u;g=float(c.max());c=c/max(g,1e-4);ti=tinta or s.tinta
        if ti: c=c*(1-s.quota)+np.array(ti)*s.quota
        s.l.data.color=tuple(float(x) for x in np.clip(c,0,1));s.l.data.energy=(W or s.W)*k*min(1.3,.30+2.2*g**.6);s.e.inputs[1].default_value=s.forte*k
class Telefono:
    """monolite di titanio e vetro, 12 metri, piantato nella pietra; k=0 spento"""
    def __init__(s,i,T):
        x,y=vp.TP[i-1];P=s.P=vuoto(f"tel{i}",(x,y,vp.TZ),(0,0,vp.TR[i-1]));w,h=vp.TW,vp.TH;r=.80;s.i=i
        figlio(scocca(f"tit{i}",w+.40,h+.40,r+.20,-.96,-.03,T["tit"],.09),P);figlio(scocca(f"vetro{i}",w+.27,h+.27,r+.135,-.10,-.004,T["ner"],.02),P)
        for z,l in((2.5,.55),(1.45,1.0),(.25,1.0)): figlio(box(f"tasto{i}",(-.5,-(w/2+.215),z),(.26,.09,l),T["tit"],.035),P)
        figlio(box(f"tasto{i}",(-.5,w/2+.215,1.35),(.26,.09,1.5),T["tit"],.035),P)
        s.sc=Schermo(f"t{i}",w,h,P,23000,r,TINTE[i-1],6.5,.62)
        # lama di luce tutt'attorno e nella pietra ai piedi
        s.neon=emis(f"filo{i}",TINTE[i-1],0);s.neon.cycles.emission_sampling="NONE";figlio(tubo(f"filo{i}",[(-1.0,a,b) for a,b in tondo(w+.36,h+.36,r+.18)],.050,s.neon,chiuso=True),P)
        z0=-vp.TZ;figlio(box(f"base{i}",(-.5,0,z0+.21),(1.9,w+1.5,.42),T["bas"],.05),P);figlio(box(f"lama{i}",(-.5,0,z0+.03),(2.02,w+1.62,.035),s.neon),P)
        l=s.dietro=luce(f"dietro{i}","AREA",(-1.3,0,-.5),0,TINTE[i-1],w,h*.8,guarda=(-12,0,1.5));figlio(l,P);l.visible_camera=l.visible_glossy=False
    def stato(s,t,pag,k,ver=0.):
        c=tuple(a*(1-ver)+b*ver for a,b in zip(TINTE[s.i-1],VERDE));s.sc.stato(t,pag,k*(1+.5*ver),c);s.dietro.data.color=c;s.dietro.data.energy=15000*k*(1+.05*ver);forza(s.neon,11*k*(1+.6*ver));[n for n in s.neon.node_tree.nodes if n.type=="EMISSION"][0].inputs[0].default_value=(*c,1)
class Piazza(Via):
    def __init__(s,S,seme=5,dens=.0052):
        c=S.cycles;c.use_light_tree=True;c.transparent_max_bounces=7;c.max_bounces=3;c.glossy_bounces=2;c.adaptive_threshold=.05;c.adaptive_min_samples=4;c.denoising_prefilter="FAST";s.S=S;M=s.M=Tavola();r=random.Random(seme);s.pal,s.lam,s.neg,s.scr,s.fes,s.was,s.sem,s.sosta=[[] for _ in range(8)];s.gf=_gruppo_foschia(dens)
        q=lambda n,xa,xb,ya,yb,z,m:mesh(n,[(xa,ya,z),(xb,ya,z),(xb,yb,z),(xa,yb,z)],[(0,1,2,3)],m)
        # ---- pietra bagnata, fasce chiare che disegnano la piazza, marciapiedi
        pi=bagnato("pietra_p","lastre",1,.17,(.50,.585),(.13,.34),0,.75,.17);fa=bagnato("fasce_p","March",2.4,.62,(.52,.61),(.10,.26),0,.3,.17);ma=bagnato("marciapiede_p","March",2.4,.30,(.54,.62),(.14,.36),0,.35);q("piazza",-34,66,-22,41,0,pi);B=Costr("fasce")
        for x in range(-24,62,9): B.quad((x-.2,-15,.004),(x+.2,-15,.004),(x+.2,34,.004),(x-.2,34,.004),fa)
        for y in(-13.5,-4.5,4.5,13.5,22.5): B.quad((-27,y-.2,.005),(62,y-.2,.005),(62,y+.2,.005),(-27,y+.2,.005),fa)
        def lastra(xa,xb,ya,yb): B.box(((xa+xb)/2,(ya+yb)/2,.07),(xb-xa,yb-ya,.15),ma)
        lastra(-34,62,-18,-15.2);lastra(-30,-27.2,-18,18);lastra(-34,5.2,15.2,18);lastra(5.2,8,15.2,37);lastra(8,62,34.4,37)
        for x in np.arange(-26,60,2.6): B.giro([(.055,0),(.055,.95),(.07,.98),(.07,1.06),(0,1.10)],M.fer,8,(x,-14.9,0))
        s.arredo=B.fine()
        # ---- palazzi della via, girati attorno alla piazza
        K=[palazzo("palA",15.6,5,M,1,1,False,False),palazzo("palB",18.4,4,M,2,1,True,True),palazzo("palC",13.4,5,M,3,0,True,False),palazzo("palD",20.6,5,M,4,2,False,True),palazzo("palE",16.8,4,M,5,1,True,False),palazzo("palF",11.8,6,M,6,0,False,False)];LG=[15.6,18.4,13.4,20.6,16.8,11.8];s.tm=[emis_on(f"neon{i}",c,k) for i,(c,k) in enumerate(((BLU,14),((1,.80,.52),7),(VIOLA,13),(GHIACCIO,7)))];NO=["CAFFÈ","LIBRERIA","BAR","OTTICA","HOTEL","GELATERIA","SARTORIA","FIORI","PANE","VINI","TEATRO","ARTE"];ni=0
        #   fila: angolo di partenza, rotazione, tipi · luci vere si'/no
        for (x,y),rz,tipi,lu in(((-30,-25.8),math.pi/2,(5,3,0),1),((62,-18),math.pi,(1,0,3,2,4),0),((-34.2,18),0,(3,0),1),((8,18),math.pi/2,(1,),0),((4.4,37),0,(4,5,1,2),1),((62,37),-math.pi/2,(3,0,1),0)):
            d=Vector((math.cos(rz),math.sin(rz),0));nn=Vector((math.sin(rz),-math.cos(rz),0));o0=Vector((x,y,0))
            for j in tipi:
                w=LG[j];o,H,neg=K[j];z=inst(o,o0,rz,n="palazzo");z.color=(1,r.random(),r.uniform(.22,.44),1);s.pal.append((z,o0.x,1,H));me=o0+d*w/2
                if lu:
                    a=me+nn*.25;l=luce("vetrine","AREA",(a.x,a.y,2.3),300,(1,.76,.50),w*.75,1.9,guarda=tuple(me+nn*5));l.visible_camera=l.visible_glossy=False;l.rotation_mode="QUATERNION";s.neg.append((l,300,o0.x,1,z));a=me+nn*.7;l=luce("lavata","AREA",(a.x,a.y,5.1),300,(1,.60,.30) if r.random()<.7 else (.42,.48,1),w*.8,.12,guarda=(me.x,me.y,13));l.visible_camera=l.visible_glossy=False;s.was.append((l,300,o0.x,1,z))
                for a_,w_ in neg[:2]:
                    v=o0+d*a_+nn*.14;k=scritta("neg",NO[ni%12],.42,s.tm[ni%4],700,est=.03);k.rotation_mode="XYZ";k.rotation_euler=(math.pi/2,0,rz);k.location=(v.x,v.y,3.28);k.color=(1,0,0,1);s.scr.append((k,z));ni+=1
                o0=o0+d*w
        # ---- grattacieli sullo sfondo
        import set_citta as ct
        gia=set(bpy.data.materials);im=bpy.data.images.new("mappa_p",4,4,float_buffer=True);im.pixels[:]=[.10,.062,.034,1.]*16;Bc=ct.Base_(im,False);Tc=ct.Tavola(Bc);Bc.v["nebbia"].default_value=1/330.
        mo=[ct.torre(f"torre_p{i}",Tc,w,d_,n_,sd) for i,(w,d_,n_,sd) in enumerate(((26,22,25,81),(21,21,16,83),(30,20,31,85),(19,24,12,82)))]
        for m in set(bpy.data.materials)-gia: m["nofo"]=1
        for m in set(bpy.data.materials)-gia:                                  # corone e insegne delle torri: solo blu, ghiaccio e viola
            if m.name.startswith("insegne"):
                for q in m.node_tree.nodes:
                    if q.type=="VALTORGB":
                        for z,el in enumerate(q.color_ramp.elements): el.color=((.16,.40,1,1),(.70,.85,1,1),(.40,.24,1,1))[z%3]
        for x,y,k,g,h in((-128,-14,0,1.57,1.),(-104,19,1,1.40,1.),(-150,-46,2,1.75,1.),(-146,44,2,1.30,.92),(-98,-33,3,1.62,1.),(-190,6,2,1.57,1.25),(12,116,1,.10,1.),(45,140,0,-.12,.95),(-12,150,2,.2,1.),(66,128,2,-.05,.9),(33,190,2,0,1.2),(-60,120,0,.5,1.)):
            o=bpy.data.objects.new("torre_p",mo[k].data);o.location=(x,y,0);o.rotation_euler.z=g;o.scale=(1,1,h);link(o)
        # ---- lampioni
        s.mlam=emis_on("lampada_v",(1,.70,.38),60);la=_lampione(M,s.mlam);s.mal=aria("nebbia_alone",(1,.60,.28),.42,4.6);s.mco=aria("nebbia_cono",(1,.62,.30),.05,2.2,7.4);al=sfera("nebbia_alone",(0,0,-90),1.35,s.mal,24);al.hide_render=True
        for x,y,rz in((-23,-14.4,math.pi),(-9,-14.4,math.pi),(23,-14.4,math.pi),(-23,14.4,0),(-9,14.4,0),(14.5,33.6,0),(47.5,33.6,0),(56,-14.4,math.pi),(-26.4,-5,math.pi/2),(-26.4,5,math.pi/2)):
            n_=Vector((math.sin(rz),-math.cos(rz),0))*1.79;o=inst(la,(x,y,.15),rz,n="lampione");o.color=(1,0,0,1);h=_solo_occhio(inst(al,(x+n_.x,y+n_.y,7.5),n="nebbia_alone"));h.color=(1,0,0,1);h.visible_glossy=False;l=luce("lampione_l","SPOT",(x+n_.x,y+n_.y,7.46),1000,CALDO,.16,spot=152,blend=.9,guarda=(x+n_.x*1.6,y+n_.y*1.6,0));l.visible_camera=False;s.lam.append(([o,h],l,1000,x,1))
        # ---- cielo
        mondo(S,None,0,(0,0,0));S.world.cycles.sampling_method="NONE";m,t=_nuovo("volta_m");m["nofo"]=1;g=t.nodes.new("ShaderNodeVectorMath");g.operation="NORMALIZE";t.links.new(t.nodes.new("ShaderNodeTexCoord").outputs["Object"],g.inputs[0]);q3=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g.outputs[0],q3.inputs[0]);ra=rampa(t,q3.outputs[2],[(0,(.062,.043,.043)),(.10,(.034,.029,.042)),(.36,(.011,.013,.026)),(1,(.004,.006,.013))]);mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(1.5,1.5,5.2);t.links.new(g.outputs[0],mp.inputs[0]);nu=rampa(t,rumore(t,1.9,3,.6,mp.outputs[0]).outputs[0],[(.40,.50),(.66,2.0)]);e=t.nodes.new("ShaderNodeEmission");t.links.new(_mix(t,"MULTIPLY",1.,ra.outputs[0],nu.outputs[0]),e.inputs[0]);s.bg=e;o=t.nodes.new("ShaderNodeOutputMaterial");t.links.new(e.outputs[0],o.inputs[0]);v=sfera("volta",(0,0,-4),900,m,48);v.visible_shadow=False
        c=bpy.data.cameras.new("c");s.cam=link(bpy.data.objects.new("c",c));S.camera=s.cam;c.clip_start=.05;c.clip_end=2500;c.dof.aperture_blades=8;s.cam.rotation_mode="QUATERNION"
        s.telefoni();s.led();s.fotografico()
    def telefoni(s):
        T=dict(tit=mat("titanio",(.20,.20,.215),.24,1),ner=mat("vetro_nero",(.004,.004,.006),.05,0,1),bas=mat("base_tel",(.020,.021,.024),.30,.8));s.tel=[Telefono(i,T) for i in range(1,6)]
    def led(s):
        P=s.PL=vuoto("led",tuple(vp.LC),(0,0,-math.pi/2));w,h=vp.LW,vp.LH;fer=s.M.fer;s.mon=Schermo("led",w,h,P,30000,0,None,4.5)
        for y,z,a,b in((0,h/2+.2,w+.8,.4),(0,-h/2-.2,w+.8,.4),(-w/2-.2,0,.4,h),(w/2+.2,0,.4,h)): figlio(box("corn_led",(-.05,y,z),(.5,a,b),fer,.05),P)
        figlio(box("retro_led",(-.6,0,0),(.8,w+.4,h+.4),fer),P);s.filo=emis("filo_led_p",(.16,.42,1),7);s.filo.cycles.emission_sampling="NONE"
        for z in(-h/2-.46,h/2+.46): figlio(box("filo_led",(.12,0,z),(.10,w+.8,.07),s.filo),P)
        B=Costr("traliccio");al=mat("alluminio_p",(.50,.51,.53),.28,1);x0,y0,z0=vp.LC;zb,zt=z0-h/2-1.25,z0+h/2+1.35
        for sx in(-1,1):
            americana(B,(x0+sx*(w/2+1.3),y0+.4,.2),(x0+sx*(w/2+1.3),y0+.4,zt+.35),al);B.box((x0+sx*(w/2+1.3),y0+.4,.35),(2.4,2.0,.7),fer)
        for z in(zb,zt): americana(B,(x0-w/2-1.6,y0+.2,z),(x0+w/2+1.6,y0+.2,z),al)
        # proiettori sulla traversa bassa, puntati sulla macchina
        s.len=emis("lente_p",(.82,.91,1),0);s.len.cycles.emission_sampling="NONE";s.fasci=[];s.spot=[];cx,cy=vp.CAR[:2]
        for i,dx in enumerate((-9.6,-4.6,4.6,9.6)):
            a=Vector((x0+dx,y0-.5,zb-.55));d=(Vector((cx+(dx>0)*1.2-.6,cy,.6))-a);L=d.length;d.normalize();B.cil(a-d*.45,a+d*.10,.24,fer,14,.30);B.box((a.x,a.y,a.z+.45),(.12,.12,.6),fer);k=a+d*.105;B.cil(k,k+d*.01,.27,s.len,16);l=luce("sag","SPOT",tuple(a+d*.3),0,(.80,.90,1),.12,spot=17,blend=.5,guarda=tuple(a+d*20));l.visible_camera=False;s.spot.append(l)
            if i in(0,3):
                m=aria(f"nebbia_sag{i}",(.55,.72,1),0,1.7,L,0,on=False);n=24;v=[];f=[]
                for q in range(n): g=2*math.pi*q/n;v+=[(0,.26*math.cos(g),.26*math.sin(g)),(L,2.1*math.cos(g),2.1*math.sin(g))]
                for q in range(n): j=(q+1)%n;f.append((2*q,2*j,2*j+1,2*q+1))
                o=_solo_occhio(mesh("nebbia_sag",v,f,m,liscio=True));o.location=a;o.rotation_mode="QUATERNION";o.rotation_quaternion=d.to_track_quat("X","Z");o.visible_glossy=False;s.fasci.append(m)
        s.tral=B.fine()
    def fotografico(s):
        """la macchina sul set: due grandi pannelli di luce su cavalletto, binario a terra, totem col post"""
        from set_auto import classe_g
        s.P,s.D=classe_g();s.P.location=(vp.CAR[0],vp.CAR[1],0);s.P.rotation_euler.z=vp.CAR[2];s.fa=fascio(s.P,s.D["fari"]["pos"],12,(.86,.93,1),0,1.6);s.pan=emis("pannello",(.93,.96,1),0);s.pan.cycles.emission_sampling="NONE";s.lp=[];fer=s.M.fer;C=Vector((vp.CAR[0],vp.CAR[1],1.))
        for x,y,z,a,b,W in((26.3,14.8,2.35,1.6,2.5,1.2),(35.7,15.6,2.35,1.6,2.5,1.2)):
            d=C-Vector((x,y,z));rz=math.atan2(d.y,d.x);P=vuoto("softbox",(x,y,z),(0,.30,rz));figlio(piano("pan",a,b,s.pan),P).location.x=.02;figlio(box("softbox",(-.06,0,0),(.14,a+.14,b+.14),fer,.03),P);figlio(box("softbox",(-.35,0,0),(.5,.5,.6),fer,.06),P);l=luce("pannello","AREA",(.1,0,0),0,(.92,.96,1),a,b,guarda=(5,0,0));figlio(l,P);l.visible_camera=l.visible_glossy=False;s.lp.append((l,W));B=Costr("cavalletto");p0=Vector((x,y,0))-Vector((math.cos(rz),math.sin(rz),0))*.35;B.cil(p0+Vector((0,0,.9)),p0+Vector((0,0,z)),.035,fer,10);[B.cil(p0+Vector((0,0,1.2)),p0+Vector((.95*math.cos(g),.95*math.sin(g),.02)),.022,fer,8) for g in(rz,rz+2.1,rz-2.1)];B.fine()
        l=s.riemp=luce('riempi','AREA',(27.5,-1.,6.5),0,(.80,.88,1),6,3,guarda=(vp.CAR[0],vp.CAR[1],.8));l.visible_camera=l.visible_glossy=False
        # totem
        P=s.PB=vuoto("totem",tuple(vp.BC),(0,0,vp.BR));w,h=vp.BW,vp.BH;ne=mat("totem_m",(.014,.015,.018),.18,.6,.6);figlio(scocca("totem",w+.22,h+.22,.17,-.34,-.012,ne,.03),P);z0=-vp.BC[2];figlio(box("totem_p",(-.2,0,(z0-h/2)/2),(.26,1.5,-z0-h/2),ne,.02),P);figlio(box("totem_b",(-.2,0,z0+.06),(1.7,w+.5,.12),ne,.03),P);figlio(box("totem_l",(-.2,0,z0+.015),(1.78,w+.58,.02),s.filo),P);s.tab=Schermo("totem",w,h,P,900,.06,None,3.2)
    def schermi(s): return dict(monitor=s.mon.sch,tablet=s.tab.sch,**{f"telefono{i}":q.sc.sch for i,q in enumerate(s.tel,1)})
ARR=[21.80,22.18,22.56,22.94,23.32];PUB=[34.16,33.94,33.72,33.50,33.28]
class Rip:
    """s06 e s07: stessa piazza, stesso volo, stesse luci in funzione di t"""
    def __init__(s,w,h,sp,s07=False):
        S=s.S=reset();cicli(S,w,h,sp,blur=sp>5);s.V=V=Piazza(S);s.cam=V.cam;s.b=s07;s.schermi=V.schermi()
        if not s07: s.schermi.pop("tablet");V.tab.sch.hide_render=False;V.tab.sch.data.materials.append(mat("totem_spento",(.004,.004,.006),.06,0,1))
        s.cam.data.dof.use_dof=True;V.fine_materiali()
    def muovi(s,t):
        p=s.p=vp.posa(t);d,u,a=(Vector(p[k]) for k in("de","su","av"));q=Matrix((d,u,-a)).transposed().to_quaternion()
        if q.dot(s.cam.rotation_quaternion)<0: q.negate()
        s.cam.location=p["da"];s.cam.rotation_quaternion=q;c=s.cam.data;c.lens=p["lente"];c.dof.focus_distance=p["fuoco"];c.dof.aperture_fstop=p["f"];s.V.PB.location.z=vp.BC[2]+vp.sale(t);return [s.cam,s.V.PB]
    def luci(s,t):
        V=s.V;pt="t07" if t>=27 else "t06";acc=[]
        for i,q in enumerate(V.tel):
            d=t-ARR[i];k=0. if d<0 else (.55 if d<.04 else .18 if d<.075 else min(1.,.35+.65*MJ((d-.075)/.22))+.55*math.exp(-max(0,d-.12)*4.2));v=MJ((t-PUB[i])/.14);v=v*(1.+.7*math.exp(-max(0,t-PUB[i]-.1)*4)) if v>0 else 0.;acc.append(min(1,k));q.stato(t,f"{pt}_{i+1}",k,min(1.,v))
        n=sum(acc)/5;m=MJ((t-23.9)/.7);V.mon.stato(t,"m07" if t>=27 else "m06",.12+.88*m);forza(V.filo,2+6*m)
        set_=.22*MJ((t-24.9)/.5)+.78*MJ((t-26.75)/.55);f=MJ((t-27.35)/.12);V.D["accendi"](.55*f,anello=1.*f,stop=.25*f);V.fa.node_tree.nodes["forza"].outputs[0].default_value=.16*f
        forza(V.len,2+26*set_);[setattr(l.data,"energy",5200*set_) for l in V.spot];[setattr(q.node_tree.nodes["forza"].outputs[0],"default_value",.085*set_) for q in V.fasci];forza(V.pan,2.7*set_);[setattr(l.data,"energy",620*W*set_) for l,W in V.lp];V.riemp.data.energy=1500*set_
        V.tab.stato(t,"b07",1. if s.b else 0.)
        V.livelli(lampioni=.85,cielo=1.25,nebbia=.9,bagliore=.05*n,gc=(.26,.40,.95));s.S.cycles.film_exposure=1.12
