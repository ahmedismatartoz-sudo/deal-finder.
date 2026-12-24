"""set_strada.py · via di una Milano inventata, di notte, appena piovuto (agente STRADA). Solo istanze e materiali procedurali.
USO  from set_strada import *
     S=reset();cicli(S,w,h,sp);V=Via(S)                # poi S.camera, ecc.   (V.cam = telecamera gia' pronta)
     V=Via(S,x0=-150,x1=48,vuoti=[(xa,xb,+1)],arco=True,auto_=True,festa=True,strisce=(9.2,12.6),lampioni_no=[(-4,4)])
     V.livelli(palazzi=f,lampioni=f,festa=k,cielo=k,nebbia=k,tinta=(basso,alto),semaforo=k)      f = numero oppure funzione (x,lato)->0..1 (cosi' si spengono uno a uno)
ASSI  la via corre lungo X: la telecamera del film guarda verso -X (come nel salone), +Y = destra nell'immagine, muso delle auto +X, asfalto z=0.
MISURE carreggiata y -7..7 · binari (due vie) in |y|<3.05 su lastre di pietra, rotaie a y=±1.55±.72 · auto in sosta |y|=5.85 · cordolo |y|=7, marciapiede z=.15 fino a |y|=11 · facciate a |y|=11, alte 18-26 m
       lampioni: palo |y|=7.45, lampada (|y|=5.75, z=7.35) ogni 17 m · fili del tram z=6.1 · luminarie z≈9-10.5 · incrocio in `incroci`
`vuoti`: tratti senza palazzi (xa,xb,lato) dove un altro set mette il suo edificio (facciata a |y|=11, marciapiede gia' pronto)."""
import os,sys;_Q=os.path.dirname(os.path.abspath(__file__));sys.path[:0]=[] if _Q in sys.path else [_Q]
from comune_v1 import *
from mondo import Costr,_img,_mix,_mat,inst,cl,p
CALDO=(1,.66,.36);GHIACCIO=(.80,.90,1);BLU=(.16,.42,1);VIOLA=(.42,.22,1)
# ------------------------------------------------------------ foschia: un gruppo solo dentro tutti i materiali (niente volumi, niente rumore)
def _gruppo_foschia(dens):
    """pochi nodi: 1-exp(-k(d-5)), tinta calda in basso e fredda in alto (livelli() ci mette gia' dentro intensita' e bagliore)"""
    g=bpy.data.node_groups.new("FOSCHIA","ShaderNodeTree");g.interface.new_socket("S",in_out="INPUT",socket_type="NodeSocketShader");g.interface.new_socket("S",in_out="OUTPUT",socket_type="NodeSocketShader");N=g.nodes.new;L=g.links.new
    a,o=N("NodeGroupInput"),N("NodeGroupOutput");q=_mat(g,"SUBTRACT",1.,_mat(g,"EXPONENT",_mat(g,"MULTIPLY_ADD",N("ShaderNodeCameraData").outputs["View Distance"],-dens,5*dens)),cl_=True)
    P=N("ShaderNodeSeparateXYZ");L(N("ShaderNodeNewGeometry").outputs["Position"],P.inputs[0]);m=N("ShaderNodeMix");m.name="tinta";m.data_type="RGBA";m.clamp_factor=True;L(_mat(g,"MULTIPLY",P.outputs[2],1/24),m.inputs[0]);e=N("ShaderNodeEmission");L(m.outputs[2],e.inputs[0]);e.inputs[1].default_value=1
    k=N("ShaderNodeMixShader");L(q,k.inputs[0]);L(a.outputs[0],k.inputs[1]);L(e.outputs[0],k.inputs[2]);L(k.outputs[0],o.inputs[0]);return g
def foschia_a_tutti(g,salta=()):
    for m in bpy.data.materials:
        t=m.node_tree
        if not t or m in salta or m.get("fo") or m.get("nofo"): continue
        o=next((n for n in t.nodes if n.type=="OUTPUT_MATERIAL"),None)
        if not o or not o.inputs[0].links or any(n.type in("BSDF_TRANSPARENT","HOLDOUT") for n in t.nodes): continue
        s=o.inputs[0].links[0].from_socket;k=t.nodes.new("ShaderNodeGroup");k.node_tree=g;t.links.new(s,k.inputs[0]);t.links.new(k.outputs[0],o.inputs[0]);m["fo"]=1
def _ob(t):
    """colore dell'oggetto: R = acceso 0..1, G = tinta della facciata, B = quota di finestre accese"""
    i=t.nodes.new("ShaderNodeObjectInfo");s=t.nodes.new("ShaderNodeSeparateColor");t.links.new(i.outputs["Color"],s.inputs[0]);return s.outputs[0],s.outputs[1],s.outputs[2],i.outputs["Random"]
def _nuovo(n):
    m=bpy.data.materials.new(n);m.use_nodes=True;m.node_tree.nodes.clear();m.cycles.emission_sampling="NONE";return m,m.node_tree
def emis_on(n,col,s):
    m=emis(n,col,s);m.cycles.emission_sampling="NONE";t=m.node_tree;e=[x for x in t.nodes if x.type=="EMISSION"][0];t.links.new(_mat(t,"MULTIPLY",_ob(t)[0],s),e.inputs[1]);return m
def aria(n,col,s,pot=2.6,cono=0,asse=2,on=True):
    """luce nell'aria umida: palla o cono additivi, pieni al centro e zero sul bordo. cono = lunghezza lungo l'asse locale (sfuma allontanandosi dall'origine)"""
    m,t=_nuovo(n);g=t.nodes.new("ShaderNodeNewGeometry");d=t.nodes.new("ShaderNodeVectorMath");d.operation="DOT_PRODUCT";t.links.new(g.outputs["Normal"],d.inputs[0]);t.links.new(g.outputs["Incoming"],d.inputs[1])
    k=_mat(t,"POWER",_mat(t,"ABSOLUTE",d.outputs["Value"]),pot);k=_mat(t,"MULTIPLY",k,_mat(t,"SUBTRACT",1.,g.outputs["Backfacing"]))
    if cono:
        q=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(t.nodes.new("ShaderNodeTexCoord").outputs["Object"],q.inputs[0]);l=_mat(t,"DIVIDE",_mat(t,"ABSOLUTE",q.outputs[asse]),cono,cl_=True);k=_mat(t,"MULTIPLY",k,_mat(t,"POWER",_mat(t,"SUBTRACT",1.,l,cl_=True),2.2))
    f=t.nodes.new("ShaderNodeValue");f.name="forza";f.outputs[0].default_value=s;k=_mat(t,"MULTIPLY",k,f.outputs[0])
    if on: k=_mat(t,"MULTIPLY",k,_ob(t)[0])
    e=t.nodes.new("ShaderNodeEmission");e.inputs[0].default_value=(*col,1);t.links.new(k,e.inputs[1]);a=t.nodes.new("ShaderNodeAddShader");t.links.new(e.outputs[0],a.inputs[0]);t.links.new(t.nodes.new("ShaderNodeBsdfTransparent").outputs[0],a.inputs[1]);o=t.nodes.new("ShaderNodeOutputMaterial");t.links.new(a.outputs[0],o.inputs[0]);return m
def _solo_occhio(o):
    o.visible_shadow=o.visible_diffuse=o.visible_transmission=False;return o
# ------------------------------------------------------------ finestre con la stanza dentro (parallasse vera, zero geometria)
def stanza(n,w,h,dav,Rw,Rh,Rd,fo,vetrina=False):
    m,t=_nuovo(n);N=t.nodes.new;K=lambda op,*a,c=False:_mat(t,op,*a,cl_=c);uv=N("ShaderNodeSeparateXYZ");t.links.new(N("ShaderNodeTexCoord").outputs["UV"],uv.inputs[0]);k=K("FLOOR",K("MULTIPLY",uv.outputs[0],.5));u=K("SUBTRACT",uv.outputs[0],K("MULTIPLY",k,2.));v=uv.outputs[1]
    on,_,quota,rn=_ob(t);wn=N("ShaderNodeTexWhiteNoise");wn.noise_dimensions="1D";t.links.new(K("MULTIPLY_ADD",rn,977.,k),wn.inputs["W"]);sc=N("ShaderNodeSeparateColor");t.links.new(wn.outputs["Color"],sc.inputs[0]);r1,r2,r3=sc.outputs[0],sc.outputs[1],sc.outputs[2];r4=K("FRACT",K("MULTIPLY",r2,31.7));r5=K("FRACT",K("MULTIPLY",r3,17.3))
    vt=N("ShaderNodeVectorTransform");vt.vector_type="VECTOR";vt.convert_from="WORLD";vt.convert_to="OBJECT";t.links.new(N("ShaderNodeNewGeometry").outputs["Incoming"],vt.inputs[0]);D=N("ShaderNodeSeparateXYZ");t.links.new(vt.outputs[0],D.inputs[0]);dx,dz=K("MULTIPLY",D.outputs[0],-1.),K("MULTIPLY",D.outputs[2],-1.);dy=K("MAXIMUM",K("MULTIPLY",D.outputs[1],-1.),.02)
    px=K("ADD",K("MULTIPLY",K("SUBTRACT",u,.5),w),K("MULTIPLY",K("SUBTRACT",r2,.5),(Rw-w)*.7));pz=K("MULTIPLY_ADD",v,h,dav)
    tx=K("DIVIDE",K("SUBTRACT",K("MULTIPLY",K("SIGN",dx),Rw/2),px),dx);tz=K("DIVIDE",K("SUBTRACT",K("MULTIPLY",K("GREATER_THAN",dz,0.),Rh),pz),dz);tm=K("MINIMUM",K("MINIMUM",tx,tz),K("DIVIDE",Rd,dy));hx,hy,hz=K("MULTIPLY_ADD",dx,tm,px),K("MULTIPLY",dy,tm),K("MULTIPLY_ADD",dz,tm,pz)
    sq=lambda a,b:K("POWER",K("SUBTRACT",a,b),2.);d2=K("ADD",K("ADD",sq(hx,K("MULTIPLY",K("SUBTRACT",r3,.5),Rw*.4)),sq(hz,Rh-.45)),sq(hy,Rd*.45));L=K("ADD",.10 if not vetrina else .30,K("DIVIDE",1.05,K("MULTIPLY_ADD",d2,.85 if not vetrina else .22,1.)))
    cb=N("ShaderNodeCombineXYZ")
    if vetrina:   # scaffali pieni sulle pareti
        ri=.47;fz=K("FRACT",K("DIVIDE",hz,ri));t.links.new(K("FLOOR",K("DIVIDE",K("ADD",hx,K("MULTIPLY",hy,1.37)),.15)),cb.inputs[0]);t.links.new(K("FLOOR",K("DIVIDE",hz,ri)),cb.inputs[1]);t.links.new(k,cb.inputs[2]);w2=N("ShaderNodeTexWhiteNoise");t.links.new(cb.outputs[0],w2.inputs[0]);pr=K("LESS_THAN",fz,K("MULTIPLY_ADD",w2.outputs["Value"],.55,.22));mens=K("GREATER_THAN",fz,.07)
        col0=_mix(t,"MIX",.62,w2.outputs["Color"],(1,.80,.58));cp=_mix(t,"MIX",K("MULTIPLY",pr,K("LESS_THAN",hz,Rh-.55)),(.95,.80,.62),_mix(t,"MULTIPLY",1.,col0,(.62,.55,.50)));cp=_mix(t,"MULTIPLY",1.,cp,K("MULTIPLY_ADD",mens,.65,.35));val=L
        tin=rampa(t,r1,[(0,(1,.70,.42)),(.5,(1,.84,.64)),(.85,(.86,.92,1)),(1,(.80,.88,1))]).outputs[0];c=_mix(t,"MULTIPLY",1.,cp,tin);acc=K("GREATER_THAN",r5,.12);lum=K("MULTIPLY_ADD",r4,.8,.6)
    else:
        t.links.new(K("MULTIPLY_ADD",k,3.71,K("MULTIPLY",hx,1.5)),cb.inputs[0]);t.links.new(hy,cb.inputs[1]);nz=rumore(t,1.,0,.5,cb.outputs[0]);mob=K("MULTIPLY_ADD",K("GREATER_THAN",hz,K("MULTIPLY_ADD",nz.outputs[0],2.3,-.15)),.72,.28)
        ce=K("MULTIPLY_ADD",r4,.20,.06);te=K("MAXIMUM",K("GREATER_THAN",K("ABSOLUTE",K("SUBTRACT",u,.5)),K("SUBTRACT",.5,ce)),K("GREATER_THAN",r5,.60));pie=K("MULTIPLY",K("MULTIPLY_ADD",K("SINE",K("MULTIPLY",u,62.)),.17,.52),K("MULTIPLY_ADD",v,.45,.55))
        val=K("ADD",K("MULTIPLY",K("MULTIPLY",L,mob),K("SUBTRACT",1.,te)),K("MULTIPLY",pie,te));c=rampa(t,r1,[(0,(1,.47,.17)),(.45,(1,.62,.30)),(.80,(1,.78,.52)),(.92,(.70,.82,1)),(1,(.40,.36,1))]).outputs[0];acc=K("LESS_THAN",r3,quota);lum=K("MULTIPLY_ADD",K("MULTIPLY",r4,r4),1.5,.30)
    e=N("ShaderNodeEmission");t.links.new(c,e.inputs[0]);t.links.new(K("MULTIPLY",K("MULTIPLY",val,K("MULTIPLY",lum,acc)),K("MULTIPLY",on,fo)),e.inputs[1])
    gl=N("ShaderNodeBsdfGlossy");gl.inputs["Roughness"].default_value=.015;gl.inputs[0].default_value=(.85,.92,1,1);f=N("ShaderNodeFresnel");f.inputs[0].default_value=1.5;mx=N("ShaderNodeMixShader");t.links.new(K("MULTIPLY_ADD",f.outputs[0],1.5,.03,c=True),mx.inputs[0]);t.links.new(e.outputs[0],mx.inputs[1]);t.links.new(gl.outputs[0],mx.inputs[2]);o=N("ShaderNodeOutputMaterial");t.links.new(mx.outputs[0],o.inputs[0]);return m
# ------------------------------------------------------------ terra bagnata
def bagnato(n,tex,m_=3.,tinta=.55,pozze=(.53,.60),ru=(.15,.34),lato=0.,bump=.5,sc=.24):
    """pietra o asfalto bagnati: pozzanghere a specchio, bordo umido, grana vera, l'acqua si raccoglie verso il cordolo (lato = quanto)"""
    m,t,b=nodi(n);K=lambda op,*a,c=False:_mat(t,op,*a,cl_=c);P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    if tex=="lastre":   # masselli di granito scuro posati di traverso, fughe con l'acqua dentro
        mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Rotation"].default_value[2]=math.pi/2;t.links.new(P,mp.inputs[0]);im=t.nodes.new("ShaderNodeTexBrick");im.offset=.5;t.links.new(mp.outputs[0],im.inputs["Vector"]);[setattr(im.inputs[k],"default_value",v) for k,v in(("Scale",1.),("Brick Width",1.05),("Row Height",.52),("Mortar Size",.011),("Mortar Smooth",.5),("Bias",0.),("Color1",(.32,.31,.30,1)),("Color2",(.17,.165,.165,1)),("Mortar",(.02,.02,.02,1)))]
    else: mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(1/m_,)*3;t.links.new(P,mp.inputs[0]);im=_img(t,tex+"_C.jpg",vec=mp.outputs[0],box=False);im.extension="REPEAT"
    lu=t.nodes.new("ShaderNodeRGBToBW");t.links.new(im.outputs[0],lu.inputs[0])
    w=K("MULTIPLY_ADD",K("SUBTRACT",rumore(t,1.9,2,.6,P).outputs[0],.5),.20,rumore(t,sc,2,.55,P).outputs[0]);y=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(P,y.inputs[0]);ay=K("ABSOLUTE",y.outputs[1])
    if lato: w=K("ADD",w,K("MULTIPLY",K("POWER",K("DIVIDE",ay,7.),14.,c=True),lato));w=K("ADD",w,K("MULTIPLY",K("COSINE",K("MULTIPLY",ay,3.9)),.020))
    q=t.nodes.new("ShaderNodeMapRange");q.interpolation_type="SMOOTHSTEP";t.links.new(w,q.inputs[0]);q.inputs[1].default_value,q.inputs[2].default_value=pozze;q=q.outputs[0];dis=t.nodes.new("ShaderNodeCameraData").outputs["View Distance"]
    t.links.new(_mix(t,"MULTIPLY",1.,im.outputs[0],_mix(t,"MIX",q,(tinta,tinta,tinta*1.03),(tinta*.34,tinta*.36,tinta*.40))),b.inputs["Base Color"])
    sec=K("MULTIPLY_ADD",lu.outputs[0],ru[1]-ru[0],ru[0]);t.links.new(K("ADD",K("MULTIPLY",sec,K("SUBTRACT",1.,q)),.006),b.inputs["Roughness"]);b.inputs["IOR"].default_value=1.42;b.inputs["Specular IOR Level"].default_value=1.
    bu=t.nodes.new("ShaderNodeBump");bu.inputs["Distance"].default_value=.010;t.links.new(K("MULTIPLY",K("MULTIPLY_ADD",q,-bump*.97,bump),K("DIVIDE",1.,K("MULTIPLY_ADD",dis,.07,1.))),bu.inputs["Strength"]);t.links.new(lu.outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
class Tavola:
    def __init__(s):
        # intonaci milanesi: la tinta la sceglie il colore dell'oggetto (G)
        m,t,b=nodi("intonaco");P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];_,g,_,_=_ob(t);r=rampa(t,g,[(0,(.52,.36,.17)),(.18,(.56,.46,.32)),(.36,(.47,.27,.18)),(.54,(.42,.41,.39)),(.72,(.60,.50,.30)),(.88,(.33,.30,.27))]);r.color_ramp.interpolation="CONSTANT";mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(.9,.9,.16);t.links.new(P,mp.inputs[0]);d=rampa(t,rumore(t,1.2,3,.62,mp.outputs[0]).outputs[0],[(.30,.55),(.66,1.)]);t.links.new(_mix(t,"MULTIPLY",1.,r.outputs[0],d.outputs[0]),b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.82;s.int=m
        m,t,b=nodi("bugnato");g=t.nodes.new("ShaderNodeNewGeometry");P,Q_=t.nodes.new("ShaderNodeSeparateXYZ"),t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g.outputs["Position"],P.inputs[0]);t.links.new(g.outputs["True Normal"],Q_.inputs[0]);u=_mat(t,"ADD",_mat(t,"MULTIPLY",P.outputs[0],_mat(t,"ABSOLUTE",Q_.outputs[1])),_mat(t,"MULTIPLY",P.outputs[1],_mat(t,"ABSOLUTE",Q_.outputs[0])));c=t.nodes.new("ShaderNodeCombineXYZ");t.links.new(u,c.inputs[0]);t.links.new(P.outputs[2],c.inputs[1])
        br=t.nodes.new("ShaderNodeTexBrick");t.links.new(c.outputs[0],br.inputs["Vector"]);[setattr(br.inputs[k],"default_value",v) for k,v in(("Scale",1.),("Brick Width",1.15),("Row Height",.47),("Mortar Size",.018),("Mortar Smooth",.4),("Color1",(.33,.30,.265,1)),("Color2",(.27,.25,.225,1)),("Mortar",(.09,.082,.075,1)))];t.links.new(_mix(t,"MULTIPLY",1.,br.outputs["Color"],rampa(t,rumore(t,.8,3,.6,g.outputs["Position"]).outputs[0],[(.3,.62),(.7,1.)]).outputs[0]),b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.62;bu=t.nodes.new("ShaderNodeBump");bu.invert=True;bu.inputs["Strength"].default_value=.7;bu.inputs["Distance"].default_value=.03;t.links.new(br.outputs["Fac"],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);s.pie=m
        s.cor=muro("cornici",(.36,.33,.28),1.1,.72,.1);s.gra=mat("granito",(.10,.098,.095),.34,0,.2);s.fer=mat("ferro_v",(.012,.013,.014),.40,.7);s.inl=mat("infisso_b",(.42,.40,.36),.40);s.ins=mat("infisso_s",(.055,.030,.018),.38,0,.3);s.tet=mat("tetto_v",(.035,.026,.024),.55);s.met=mat("metallo_v",(.30,.31,.32),.32,.9);s.leg=mat("portone",(.050,.024,.012),.32,0,.6);s.tenda=[mat("tenda_a",(.10,.012,.012),.8),mat("tenda_b",(.012,.022,.06),.8),mat("tenda_c",(.16,.13,.09),.8)]
        m,t,b=nodi("persiana");b.inputs["Base Color"].default_value=(.030,.045,.038,1);b.inputs["Roughness"].default_value=.5;q=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(t.nodes.new("ShaderNodeNewGeometry").outputs["Position"],q.inputs[0]);bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.8;bu.inputs["Distance"].default_value=.03;t.links.new(_mat(t,"FRACT",_mat(t,"MULTIPLY",q.outputs[2],14.)),bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);s.per=m
        s.fin=stanza("finestra",1.16,2.1,.7,4.2,3.05,4.2,7.0);s.vet=stanza("vetrina",3.4,3.1,.3,5.6,3.5,5.5,6.2,True);s.lum=emis_on("lum_porta",(1,.66,.34),26);s.ban=emis_on("cassonetto",(1,.86,.66),3.2)
def _uv(k): return [(2*k,0),(2*k+1,0),(2*k+1,1),(2*k,1)]
def palazzo(n,W,piani,M,seme,balc=1,pers=False,mans=False,leggera=False):
    """facciata sul piano y=0 che guarda -Y, x 0..W. Ritorna (oggetto non collegato, altezza, negozi [(x,larg)])"""
    r=random.Random(seme);B=Costr(n);h0,hp=4.7,3.45;H=h0+piani*hp+.35;nw=max(3,round(W/2.75));pw=W/nw;su=[];fin=[];inf=M.ins if seme%2 else M.inl
    for f in range(piani):
        z0=h0+f*hp+(.62 if f else .42);hh=2.35 if f==0 else 2.05 if f<piani-1 else 1.62
        for i in range(nw): a=pw*(i+.5);su.append((a-.58,a+.58,z0-h0,z0+hh-h0));fin.append((f,i,a,z0,hh))
    nb=max(2,round(W/4.6));pb=W/nb;ip=r.randrange(nb);giu=[];neg=[]
    for i in range(nb):
        a=pb*(i+.5);w=pb-1.2;giu.append((a-1.05,a+1.05,0,3.35) if i==ip else (a-w/2,a+w/2,.40,3.55));neg.append((a,w,i==ip))
    B.parete((0,0,0),(1,0,0),(0,-1,0),W,h0,giu,M.pie,.32,M.gra);P=B.parete((0,0,h0),(1,0,0),(0,-1,0),W,H-h0,su,M.int,.26,M.cor)
    for x,sg in((0,-1),(W,1)): B.quad((x,0,0),(x,12,0),(x,12,H),(x,0,H),M.int)
    b=lambda x,y,z,dx,dy,dz,m:B.box((x,y,z),(dx,dy,dz),m);k=0
    # cornici, zoccolo, marcapiani, cornicione con dentelli
    b(W/2,-.05,.22,W,.12,.44,M.gra);b(W/2,-.13,h0+.02,W,.34,.24,M.cor);b(W/2,-.08,h0-.62,W,.10,.10,M.cor);b(W/2,-.10,h0+hp+.12,W,.20,.16,M.cor);b(W/2,-.30,H-.10,W+.1,.75,.20,M.cor);b(W/2,-.19,H-.32,W,.42,.22,M.cor)
    if not leggera: [b(.25+i*.5,-.32,H-.32,.20,.44,.18,M.cor) for i in range(int(W/.5))]
    for x in(.35,W-.35): b(x,-.05,(h0+H)/2,.55,.10,H-h0-.3,M.cor)
    # finestre
    for f,i,a,z0,hh in fin:
        z1=z0+hh;zc=(z0+z1)/2;B.quad((a-.58,.20,z0),(a+.58,.20,z0),(a+.58,.20,z1),(a-.58,.20,z1),M.fin,_uv(k));k+=1;fi=f<2 or not leggera
        for x,w in((a-.545,.07),(a+.545,.07),(a,.07)): b(x,.165,zc,w,.06,hh,inf)
        for z in((z0+.035,z1-.035,z0+hh*.70) if fi else (z0+.035,z1-.035)): b(a,.165,z,1.16,.06,.06,inf)
        b(a,-.09,z0-.05,1.55,.24,.10,M.cor)
        if fi: [b(a+q*.68,-.035,zc+.03,.18,.08,hh+.06,M.cor) for q in(-1,1)];b(a,-.10 if f<2 else -.05,z1+.14,1.72,.24 if f<2 else .12,.14,M.cor)
        if f==0 and not leggera: B.facce([(a-.86,-.21,z1+.21),(a+.86,-.21,z1+.21),(a,-.21,z1+.62),(a-.86,0,z1+.21),(a+.86,0,z1+.21),(a,0,z1+.62)],[(0,1,2),(0,2,5,3),(1,4,5,2)],M.cor)
        if pers and f>0:
            for q in(-1,1): b(a+q*(.90 if r.random()<.75 else .32),-.055 if r.random()<.9 else .05,zc,.56,.05,hh,M.per)
        if balc and f>0 and (i+f*balc)%3==0:
            bw=1.10;b(a,-.50,z0-.62+.02,2*bw,1.0,.13,M.cor);[b(a+q*.75,-.32,z0-.80,.14,.55,.24,M.cor) for q in(-1,1)];zr=z0+.42;b(a,-.97,zr,2*bw,.05,.05,M.fer);[b(a+q*bw,-.49,zr,.05,.96,.05,M.fer) for q in(-1,1)]
            nb_=9 if leggera else 19;[b(a-bw+2*bw*j/(nb_-1),-.97,(z0-.55+zr)/2,.018,.018,zr-z0+.55,M.fer) for j in range(nb_)]
            if not leggera: [b(a+q*bw,-.10-.12*j,(z0-.55+zr)/2,.018,.018,zr-z0+.55,M.fer) for q in(-1,1) for j in range(8)]
    # tetto
    if mans:
        B.facce([(0,-.1,H),(W,-.1,H),(W,1.6,H+2.7),(0,1.6,H+2.7),(0,12,H+2.7),(W,12,H+2.7)],[(0,1,2,3),(3,2,5,4)],M.tet)
        for i in range(0,nw,2): a=pw*(i+.5);b(a,1.0,H+1.35,1.35,1.9,1.9,M.cor);B.quad((a-.48,.04,H+.62),(a+.48,.04,H+.62),(a+.48,.04,H+2.05),(a-.48,.04,H+2.05),M.fin,_uv(k));k+=1;b(a,.95,H+2.36,1.6,2.1,.12,M.tet)
    else: B.quad((0,0,H),(W,0,H),(W,12,H),(0,12,H),M.tet);b(W/2,.15,H+.42,W,.14,.84,M.int);b(W/2,.15,H+.88,W+.05,.26,.08,M.cor);b(W*.6,5,H+1.4,W*.5,4,2.8,M.int)
    zt=H+(2.7 if mans else .8)
    for i in range(3): x=W*(.2+.3*i)+r.uniform(-.6,.6);b(x,2.6,zt+.6,.75,.6,1.6,M.int);b(x,2.6,zt+1.45,.9,.75,.10,M.cor);B.cil((x,2.6,zt+1.5),(x,2.6,zt+1.95),.11,M.tet,7)
    x=W*r.uniform(.3,.7);B.cil((x,3.2,zt),(x,3.2,zt+3.6),.025,M.fer,5);[b(x,3.2,zt+2.3+.28*j,.9-.12*j,.02,.02,M.fer) for j in range(5)]
    [B.cil((x,-.09,.2),(x,-.09,H-.5),.055,M.fer,7) for x in(.10,)]
    # piano terra: portone e negozi
    for a,w,pt in neg:
        if pt:
            B.quad((a-1.05,.30,2.55),(a+1.05,.30,2.55),(a+1.05,.30,3.35),(a-1.05,.30,3.35),M.vet,_uv(k));k+=1;b(a,.27,1.27,2.1,.08,2.55,M.leg);b(a,.20,1.27,.05,.05,2.5,M.gra)
            for q in(-1,1): [b(a+q*.52,.215,z,.72,.04,hz,M.leg) for z,hz in((.55,.7),(1.60,1.1))];b(a+q*1.33,-.12,2.35,.13,.16,.34,M.lum);b(a+q*1.33,-.09,2.56,.17,.22,.05,M.fer)
            b(a,-.12,3.52,2.6,.30,.16,M.cor);continue
        x0,x1=a-w/2,a+w/2;B.quad((x0,.16,.42),(x1,.16,.42),(x1,.16,3.02),(x0,.16,3.02),M.vet,_uv(k));k+=1;b(a,.10,3.28,w,.16,.52,M.fer);nm=max(1,round(w/1.6));[b(x0+w*j/nm,.12,1.72,.06,.08,2.62,M.fer) for j in range(nm+1)];b(a,.12,.45,w,.10,.08,M.fer);b(a,.12,2.40,w,.07,.05,M.fer)
        if r.random()<.45:   # tenda da sole
            c=M.tenda[r.randrange(3)];B.facce([(x0-.1,-.02,3.42),(x1+.1,-.02,3.42),(x1+.1,-1.25,2.82),(x0-.1,-1.25,2.82),(x1+.1,-1.25,2.58),(x0-.1,-1.25,2.58)],[(0,1,2,3),(3,2,4,5)],c)
        else: b(a,-.02,3.30,w*.62,.10,.30,M.ban) if r.random()<.35 else None
    return B.fine(agg=False),H,[(a,w) for a,w,pt in neg if not pt]
# ------------------------------------------------------------ arredo della via
def _lampione(M,lum):
    B=Costr("lampione");B.giro([(.17,0),(.17,.10),(.12,.22),(.12,.9),(.095,1.0),(.080,1.1)],M.fer,14);B.cil((0,0,1.05),(0,0,6.9),.078,M.fer,12,.052);P=[(0,0,6.8)]+[(0,-1.70*math.sin(a),6.8+.72*(1-math.cos(a))) for a in np.linspace(.15,1.42,8)];B.tubo(P,.038,M.fer,8);y=P[-1][1];B.box((0,y-.10,7.44),(.30,.86,.10),M.fer);B.box((0,y-.10,7.385),(.22,.70,.02),lum);B.tubo([(0,0,5.6),(0,-.75,6.98)],.018,M.fer,6);B.giro([(.11,2.6),(.13,2.62),(.13,2.68),(.11,2.7)],M.fer,14);return B.fine(agg=False)
def _semaforo(M,luci):
    B=Costr("semaforo");B.cil((0,0,0),(0,0,3.5),.055,M.fer,10);B.box((.02,0,3.05),(.24,.30,.95),M.fer)
    for i,(z,m) in enumerate(zip((3.36,3.05,2.74),luci)): B.giro([(0,.0),(.09,.0)],m,16,(.145,0,z),"x");B.giro([(.105,-.02),(.115,.0),(.115,.16),(.105,.16)],M.fer,14,(.14,0,z),"x")
    return B.fine(agg=False)
def _arco(M,m):
    """porta monumentale illuminata in fondo alla via"""
    B=Costr("porta");W=24.;H=20.;y0=-W/2;ap=[(-7.6,3.6,6.0),(0.,6.4,9.0),(7.6,3.6,6.0)];Z0=0
    for x in(0,):
        us=[y0];
        for c,w,zs in ap: us+=[c-w/2,c+w/2]
        us.append(W/2)
        for a,b in zip(us[::2],us[1::2]): B.box((-2.5,(a+b)/2,H*.36),(5,b-a,H*.72),m)
        for c,w,zs in ap:
            n=14;q=[(c+w/2*math.cos(math.pi*(1-i/n)),zs+w/2*math.sin(math.pi*(1-i/n))) for i in range(n+1)]
            for (a,za),(b,zb) in zip(q,q[1:]): B.quad((0,a,za),(0,b,zb),(0,b,H*.72),(0,a,H*.72),m);B.quad((0,a,za),(-5,a,za),(-5,b,zb),(0,b,zb),m)
        B.box((-2.5,0,H*.72+.35),(6.0,W+1.4,.7),M.cor);B.box((-2.5,0,H*.88),(4.6,W*.72,H*.24),m);B.box((-2.5,0,H+.35),(5.4,W*.76,.5),M.cor)
        for y in(-10.9,-4.6,4.6,10.9): B.cil((.75,y,1.6),(.75,y,H*.70),.55,m,14);B.box((.75,y,.8),(1.7,1.7,1.6),m);B.box((.75,y,H*.705),(1.5,1.5,.5),M.cor)
    return B.fine(agg=False)
def fascio(P,punti,lung=11.,col=(.86,.93,1),forza_=.5,r1=1.5,giu=.05):
    """fasci dei fari nell'aria umida: figli del vuoto P (muso +X). Ritorna il materiale: m.node_tree.nodes['forza'].outputs[0].default_value = intensita'"""
    m=aria("nebbia_fascio",col,forza_,1.7,lung,0,on=False);n=28;v=[];f=[]
    for i in range(n): a=2*math.pi*i/n;v+=[(0,.07*math.cos(a),.05*math.sin(a)),(lung,r1*math.cos(a),r1*.55*math.sin(a)-lung*giu)]
    for i in range(n): j=(i+1)%n;f.append((2*i,2*j,2*j+1,2*i+1))
    for q in punti: o=_solo_occhio(figlio(mesh("nebbia_fascio",v,f,m,liscio=True),P));o.location=q;o.visible_glossy=False
    return m
class Via:
    def __init__(s,S,x0=-150,x1=48,incroci=((-52.,-42.),),vuoti=(),arco=True,auto_=True,festa=True,strisce=(9.2,12.6),lampioni_no=((-4,4),),luci=(-92,60),seme=4,dens=.0068,leggera=False,festa_no=((-6,30),),auto_no=()):
        S.cycles.use_light_tree=True;S.cycles.transparent_max_bounces=7;S.cycles.max_bounces=3;S.cycles.glossy_bounces=2;S.cycles.adaptive_threshold=.05;S.cycles.adaptive_min_samples=4;S.cycles.denoising_prefilter="FAST";s.S=S;M=s.M=Tavola();r=random.Random(seme);s.pal,s.lam,s.neg,s.scr,s.fes,s.was=[],[],[],[],[],[];s.gf=_gruppo_foschia(dens)
        # ---- terra
        a,b=x0-60,x1+60;q=lambda n,ya,yb,z,m:mesh(n,[(a,ya,z),(b,ya,z),(b,yb,z),(a,yb,z)],[(0,1,2,3)],m)
        asf=s.asf=bagnato("asfalto_v","Asf",2.6,.40,(.485,.555),(.10,.30),.16,.45);pie=s.pie=bagnato("lastre_v","lastre",1,.19,(.500,.570),(.09,.26),0,.6,.30);mar=bagnato("marciapiede_v","March",2.4,.26,(.54,.62),(.14,.36),0,.35)
        q("strada_sx",-7,-3.05,0,asf);q("strada_dx",3.05,7,0,asf);q("binario",-3.05,3.05,0,pie);B=Costr("arredo");ro=mat("rotaia",(.50,.50,.52),.17,1);bu=mat("gola",(.004,.004,.004),.5)
        for y in(-1.55-.7225,-1.55+.7225,1.55-.7225,1.55+.7225): sg=1 if y>0 else -1;B.box(((a+b)/2,y,.0),(b-a,.060,.010),ro);B.box(((a+b)/2,y+(-.055 if abs(y)>1.55 else .055)*sg,.0),(b-a,.045,.006),bu);B.box(((a+b)/2,y+(-.092 if abs(y)>1.55 else .092)*sg,.0),(b-a,.022,.009),ro)
        for sg in(-1,1):
            B.box(((a+b)/2,sg*3.05,.002),(b-a,.16,.008),M.gra);q("marc",sg*7.30 if sg>0 else -11,11 if sg>0 else -7.30,.15,mar);B.box(((a+b)/2,sg*7.15,.075),(b-a,.30,.154),M.gra)
            for i in range(int(a),int(b),2): B.box((i,sg*7.15,.078),(.012,.302,.154),bu)
        # segnaletica consumata
        m,t,bb=nodi("vernice_v");P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];t.links.new(rampa(t,rumore(t,7,3,.7,P).outputs[0],[(.38,(.045,.045,.047)),(.50,(.55,.54,.51))]).outputs[0],bb.inputs["Base Color"]);t.links.new(rampa(t,rumore(t,.8,2,.5,P).outputs[0],[(.42,.05),(.62,.30)]).outputs[0],bb.inputs["Roughness"]);lin=m
        for xa in(strisce if isinstance(strisce[0],(tuple,list)) else (strisce,)) if strisce else ():
            for i in range(14): y=-6.7+i*1.0;B.quad((xa[0],y,.0045),(xa[1],y,.0045),(xa[1],y+.5,.0045),(xa[0],y+.5,.0045),lin)
            B.quad((xa[1]+1.2,-6.8,.0045),(xa[1]+1.6,-6.8,.0045),(xa[1]+1.6,-3.2,.0045),(xa[1]+1.2,-3.2,.0045),lin)
        for x in np.arange(x0,x1,6.2):
            for sg in(-1,1): ya,yb=sorted((sg*4.72,sg*4.82));B.quad((x,ya,.004),(x+4.9,ya,.004),(x+4.9,yb,.004),(x,yb,.004),lin)
        for x in np.arange(x0+7,x1,23): B.giro([(0,.004),(.30,.004),(.31,.008),(.36,.008),(.37,.0)],M.fer,24,(x,4.1,0));B.box((x+9,-6.75,.004),(.55,.34,.010),M.fer);B.box((x+3,6.75,.004),(.55,.34,.010),M.fer)
        # fili del tram, tiranti, isolatori
        for y in(-1.55,1.55): B.box(((a+b)/2,y,6.1),(b-a,.014,.014),M.fer);B.box(((a+b)/2,y,6.75),(b-a,.010,.010),M.fer)
        for x in np.arange(x0+5,x1+6,22.):
            pt=[(x,y,7.35-.55*(1-(y/10.8)**2)) for y in np.linspace(-10.9,10.9,15)];B.tubo(pt,.009,M.fer,4);[(B.cil((x,y,6.1),(x,y,6.82),.010,M.fer,4),B.box((x,y,6.55),(.05,.05,.12),M.met)) for y in(-1.55,1.55)]
        # paletti, cartelli
        for x in np.arange(x0,x1,2.4):
            for sg in(-1,1):
                if strisce and any(abs(x-(k[0]+k[1])/2)<4.5 for k in((strisce,) if not isinstance(strisce[0],(tuple,list)) else strisce)): B.giro([(.045,.15),(.045,1.0),(.05,1.02),(.05,1.08),(.0,1.12)],M.fer,8,(x,sg*7.42,0))
        cb,cr,cw=mat("car_blu",(.01,.05,.35),.3,0,.4),mat("car_rosso",(.45,.01,.01),.3,0,.4),mat("car_bianco",(.70,.70,.70),.3,0,.4)
        for x,sg in((14.8,1),(-14,-1),(-30,1),(33,-1)): B.cil((x,sg*7.55,.15),(x,sg*7.55,2.9),.030,M.met,8);B.giro([(0,.012),(.30,.012),(.30,-.012),(0,-.012)],cr,28,(x+.05,sg*7.55,2.62),"x");B.giro([(0,.016),(.235,.016)],cb,28,(x+.05,sg*7.55,2.62),"x");B.box((x+.068,sg*7.55,2.62),(.004,.44,.065),cr,rx=.785)
        s.arredo=B.fine()
        # ---- palazzi: sei tipi, ripetuti
        tipi=[palazzo("palA",15.6,5,M,1,1,False,False,leggera),palazzo("palB",18.4,4,M,2,1,True,True,leggera),palazzo("palC",13.4,5,M,3,0,True,False,leggera),palazzo("palD",20.6,5,M,4,2,False,True,leggera),palazzo("palE",16.8,4,M,5,1,True,False,leggera),palazzo("palF",11.8,6,M,6,0,False,False,leggera)];LG=[15.6,18.4,13.4,20.6,16.8,11.8]
        nomi=["CAFFÈ","LIBRERIA","BAR","OTTICA","HOTEL","GELATERIA","SARTORIA","FIORI","PANE","VINI","TEATRO","ARTE"];ni=0;ntp={-1:0,1:3};s.tm=[emis_on(f"neon{i}",c,k) for i,(c,k) in enumerate(((BLU,14),((1,.80,.52),7),(VIOLA,13),(GHIACCIO,7)))]
        for sg in(1,-1):
            x=x1;pre=-1
            while x>x0:
                j=ntp[sg]%6;ntp[sg]+=1 if r.random()<.6 else 2
                if j==pre: j=(j+1)%6
                w=LG[j];xa=x-w;salto=[g for g in list(incroci)+[(v[0],v[1]) for v in vuoti if v[2]==sg] if xa<g[1] and x>g[0]]
                if salto: x=min(g[0] for g in salto) if x<=max(g[1] for g in salto)+.5 else x;
                if salto and x>max(g[1] for g in salto)+.5:
                    j=min(range(6),key=lambda i:LG[i]);w=LG[j];xa=x-w
                    if xa<max(g[1] for g in salto)-.5: x=max(g[1] for g in salto);continue
                elif salto: continue
                pre=j;o,H,neg=tipi[j];q_=inst(o,(xa,11,0) if sg>0 else (x,-11,0),0 if sg>0 else math.pi,n="palazzo");q_.color=(1,r.random(),r.uniform(.34,.66),1);i=len(s.pal);s.pal.append((q_,x-w/2,sg,H))
                if luci[0]<x-w/2<luci[1]:
                    # luce delle vetrine sul marciapiede e lavata calda sulla facciata
                    l=luce("vetrine","AREA",(x-w/2,sg*10.75,2.3),260,(1,.78,.52),w*.75,1.9,guarda=(x-w/2,sg*6.4,.0));l.visible_camera=l.visible_glossy=False;s.neg.append((l,260,x-w/2,sg,q_))
                    if r.random()<.62: l=luce("lavata","AREA",(x-w/2,sg*10.35,5.1),340,(1,.60,.30) if r.random()<.75 else (.45,.52,1),w*.8,.12,guarda=(x-w/2,sg*11.0,13));l.visible_camera=l.visible_glossy=False;s.was.append((l,340,x-w/2,sg,q_))
                    for a_,w_ in neg[:2]:
                        if r.random()<.70:
                            t_=nomi[ni%12];xx=(xa+a_) if sg>0 else (x-a_);z=scritta("neg",t_,.40,s.tm[ni%4],700,est=.03);z.rotation_mode="XYZ";z.rotation_euler=(math.pi/2,0,0 if sg>0 else math.pi);z.location=(xx,sg*10.86,3.28);z.color=(1,0,0,1);s.scr.append((z,q_));ni+=1
                    if r.random()<.40:   # insegna a bandiera
                        c=s.tm[(0,2,3)[ni%3]];xx=x-w*.5+r.uniform(-3,3);k=("HOTEL","BAR","CINE")[ni%3];ni+=1;F=box("bandiera",(xx,sg*10.35,7.0+.21*len(k)),(.16,.62,.52*len(k)+.25),M.fer,.02);[box("staffa",(xx,sg*10.85,7.0+.21*len(k)+q0),(.04,.5,.04),M.fer) for q0 in(-.6,.6)]
                        for i_,ch in enumerate(k):
                            for d in(1,-1): z=scritta("ban",ch,.50,c,700,est=.012);z.rotation_mode="XYZ";z.rotation_euler=(math.pi/2,0,d*math.pi/2);z.location=(xx+d*.095,sg*10.35,7.0+.21*len(k)+(len(k)-1)*.25-i_*.50);z.color=(1,0,0,1);s.scr.append((z,q_))
                x=xa
        # ---- lampioni: testa, alone, cono, luce vera
        s.mlam=emis_on("lampada_v",(1,.70,.38),60);la=_lampione(M,s.mlam);s.mal=aria("nebbia_alone",(1,.60,.28),.42,4.6);s.mco=aria("nebbia_cono",(1,.62,.30),.050,2.2,7.4);al=sfera("nebbia_alone",(0,0,-90),1.35,s.mal,24);al.hide_render=True
        n=26;v=[];f=[]
        for i in range(n): c,d=math.cos(2*math.pi*i/n),math.sin(2*math.pi*i/n);v+=[(.16*c,.34*d,0),(3.3*c,3.0*d,-7.3)]
        for i in range(n): j=(i+1)%n;f.append((2*i,2*i+1,2*j+1,2*j))
        co=mesh("nebbia_cono",v,f,s.mco,liscio=True);co.hide_render=True;co.location.z=-90
        for i,x in enumerate(np.arange(x0+4,x1+8,8.5)):
            sg=1 if i%2 else -1
            if any(k[0]<x<k[1] for k in list(incroci)+list(lampioni_no)): continue
            o=inst(la,(x,sg*7.45,.15),0 if sg>0 else math.pi,n="lampione");o.color=(1,0,0,1);h=_solo_occhio(inst(al,(x,sg*5.66,7.50),n="nebbia_alone"));h.color=(1,0,0,1);h.visible_glossy=False;L=[o,h];l=None
            if luci[0]<x<luci[1]:
                l=luce("lampione_l","SPOT",(x,sg*5.66,7.46),1050,CALDO,.16,spot=152,blend=.9,guarda=(x,sg*4.4,0));l.visible_camera=False
            s.lam.append((L,l,1050,x,sg))
        # ---- luminarie di Natale: archi di micro luci
        if festa:
            mf=emis_on("micro",(1,.80,.52),16);B=Costr("luminaria")
            for sag,z in((1.7,10.6),(2.7,10.6)):
                pt=[(0,y,z-sag*(1-(y/10.6)**2)) for y in np.linspace(-10.6,10.6,61)];B.tubo(pt[::4],.006,M.fer,3)
                for q0 in pt: B.facce([(q0[0]+dx*.034,q0[1]+dy*.034,q0[2]-.03+dz*.045) for dx,dy,dz in((1,0,0),(0,1,0),(-1,0,0),(0,-1,0),(0,0,1),(0,0,-1))],[(0,1,4),(1,2,4),(2,3,4),(3,0,4),(1,0,5),(2,1,5),(3,2,5),(0,3,5)],mf)
            lu=B.fine(agg=False)
            for x in np.arange(x0+14,x1+20,34.):
                if any(k[0]<x<k[1] for k in list(festa_no)+list(incroci)): continue
                o=inst(lu,(x,0,0),n="luminaria");o.color=(1,0,0,1);s.fes.append((o,x))
        # ---- semafori che lampeggiano ambra, porta in fondo
        s.msem=[mat("sem_r",(.05,.004,.004),.2),emis_on("sem_g",(1,.50,.06),22),mat("sem_v",(.004,.05,.02),.2)];se=_semaforo(M,s.msem);s.sem=[]
        if strisce:
            for xa in(strisce if isinstance(strisce[0],(tuple,list)) else (strisce,)):
                for x,sg,rz in((xa[1]+1.0,1,0),(xa[0]-1.0,-1,0)): o=inst(se,(x,sg*7.6,.15),rz,n="semaforo");o.color=(1,0,0,1);s.sem.append(o)
        if arco:
            m,t,b_=nodi("porta_m");b_.inputs["Base Color"].default_value=(.42,.35,.26,1);b_.inputs["Roughness"].default_value=.8;P=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(t.nodes.new("ShaderNodeNewGeometry").outputs["Position"],P.inputs[0]);b_.inputs["Emission Color"].default_value=(1,.58,.26,1);t.links.new(_mat(t,"MULTIPLY",_ob(t)[0],rampa(t,_mat(t,"DIVIDE",P.outputs[2],22.),[(0,.40),(.35,.19),(1,.06)]).outputs[0]),b_.inputs["Emission Strength"]);m.cycles.emission_sampling="NONE";s.porta=inst(_arco(M,m),(x0-12,0,0),n="porta");s.porta.color=(1,0,0,1);s.pal.append((s.porta,x0-12,0,20))
        # ---- auto in sosta: quattro modelli, sei vernici scure
        s.sosta=[]
        if auto_:
            K=[auto(m_,n_,c,True,vedi=False) for m_,n_,c in(("volvo_v60_polestar_2013","so1",(.020,.024,.032)),("mini_countryman_2016","so2",(.30,.30,.31)),("toyota_corolla_2014","so3",(.012,.013,.015)),("bmw_x1_2016","so4",(.05,.055,.065)))];[forza(k["coda"],0) for k in K];i=0
            for sg in(1,-1):
                x=x1-2 if sg>0 else x1-4.4
                while x>max(x0,-104):
                    if not any(k[0]-1<x<k[1]+1 for k in list(incroci)+list(auto_no)+([(strisce[0]-5.4,strisce[1]+3.6)] if strisce and not isinstance(strisce[0],(tuple,list)) else [])) and r.random()<.86: s.sosta.append(copia(K[(i*3+(sg>0))%4]["col"],f"sosta{i}",(x+r.uniform(-.25,.25),sg*(5.85+r.uniform(-.06,.06)),0),(0 if sg<0 else math.pi)+r.uniform(-.02,.02)))
                    x-=6.2;i+=1
        # ---- cielo: foschia luminosa bassa, nuvole appena rosate dalla citta'
        mondo(S,None,0,(0,0,0));S.world.cycles.sampling_method="NONE";m,t=_nuovo("volta_m");m["nofo"]=1;g=t.nodes.new("ShaderNodeVectorMath");g.operation="NORMALIZE";t.links.new(t.nodes.new("ShaderNodeTexCoord").outputs["Object"],g.inputs[0]);q3=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g.outputs[0],q3.inputs[0]);ra=rampa(t,q3.outputs[2],[(0,(.062,.043,.043)),(.10,(.034,.029,.042)),(.36,(.011,.013,.026)),(1,(.004,.006,.013))]);mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(1.5,1.5,5.2);t.links.new(g.outputs[0],mp.inputs[0]);nu=rampa(t,rumore(t,1.9,3,.6,mp.outputs[0]).outputs[0],[(.40,.50),(.66,2.0)]);e=t.nodes.new("ShaderNodeEmission");t.links.new(_mix(t,"MULTIPLY",1.,ra.outputs[0],nu.outputs[0]),e.inputs[0]);s.bg=e;o=t.nodes.new("ShaderNodeOutputMaterial");t.links.new(e.outputs[0],o.inputs[0]);v=sfera("volta",(0,0,-4),900,m,48);v.visible_shadow=False
        c=bpy.data.cameras.new("c");s.cam=link(bpy.data.objects.new("c",c));S.camera=s.cam;c.clip_start=.01;c.clip_end=2500;c.dof.aperture_blades=8
        s.fine_materiali();s.livelli()
    def fine_materiali(s):
        """da richiamare dopo aver aggiunto altri oggetti: mette la foschia anche nei loro materiali"""
        for m in bpy.data.materials:
            if m.node_tree:
                for n in m.node_tree.nodes:
                    if n.type=="TEX_NOISE" and n.inputs["Detail"].default_value>3: n.inputs["Detail"].default_value=3
        foschia_a_tutti(s.gf)
    def livelli(s,palazzi=1.,lampioni=1.,festa=1.,cielo=1.,nebbia=1.,semaforo=1.,attorno=None,tinta=((.088,.052,.034),(.015,.016,.030)),bagliore=0.,gx=0.,gc=(.30,.46,.80)):
        f=lambda v:v if callable(v) else (lambda x,sg:v);P,L,T=f(palazzi),f(lampioni),f(festa);vis={};N=s.gf.nodes
        def col(o,k):
            c=o.color
            if abs(c[0]-k)>1e-4: o.color=(k,c[1],c[2],1)
        for o,x,sg,H in s.pal: k=P(x,sg);vis[o.name]=k;col(o,k)
        D=lambda x:1. if attorno is None or attorno[0]<x<attorno[1] else 0.
        for l,e,x,sg,o in s.neg+s.was: l.data.energy=e*vis[o.name]*D(x)
        for z,o in s.scr: col(z,vis[o.name])
        for O,l,e,x,sg in s.lam:
            k=L(x,sg);[col(o,k) for o in O];O[1].hide_render=bool(k<.012)
            if l: l.data.energy=e*k*D(x)
        for o,x in s.fes: col(o,T(x,0))
        for o in s.sem: col(o,semaforo)
        s.bg.inputs[1].default_value=cielo;m=N["tinta"];m.inputs[6].default_value=(*[a*nebbia+c*bagliore*.62 for a,c in zip(tinta[0],gc)],1);m.inputs[7].default_value=(*[a*nebbia+c*bagliore*.40 for a,c in zip(tinta[1],gc)],1)
