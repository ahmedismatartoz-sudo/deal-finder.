"""autofficine · officina: auto alzata sul ponte a forbice, ruota tolta, luce fredda e olio a terra (prima) -> auto a terra lucida, tutto in ordine (dopo).
TEMPO=480 ./blender.sh $PWD/rip/autofficine.py prima,dopo,prof,d1,d2,d3,prima_l,dopo_l,prof_l [scala=1] [campioni=18] [cartella uscita]"""
import sys,os
sys.path.insert(0,"/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d/rip")
import detailing as DE
from detailing import *
from set_scrivania import solido as sol,tornio as tor,curva as cur,metallo
from mondo import _mat,_mix,inst,mesh_np
X0,X1,Y0,Y1,H=-6.2,9.5,-9.5,5.2,4.35;ZP=.90;PI=math.pi;ROSSO=(.33,.0085,.0055)
def polvere(m,tipo,ruote=()):
    """stato 'prima': solo un velo di polvere d'officina, piu' fitto sulle superfici piane e in basso"""
    if m.name in STATI or not m.node_tree or tipo=="terra": return
    t=m.node_tree;q=N(t);o=uscita(m)
    if not o.inputs[0].links: return
    orig=o.inputs[0].links[0].from_socket;g=t.nodes.new("ShaderNodeNewGeometry");P=g.outputs["Position"];n1=rumore(t,2.6,4,.62,P).outputs[0];n2=rumore(t,17,4,.65,P).outputs[0];nz=q.xyz(g.outputs["Normal"])[2]
    v=q.m("ADD",q.m("MULTIPLY",q.m("MAXIMUM",nz,0.),.26),q.m("ADD",q.m("MULTIPLY_ADD",n1,.42,-.12),q.m("MULTIPLY",q.m("SUBTRACT",n2,.5),.36)));v=q.m("MULTIPLY",v,dict(vetro=.45,ruota=1.2).get(tipo,.80),cl=True);registra(m,"prima",q.mista(v,orig,q.bsdf((.23,.215,.195),.9)))
DE.fango=polvere;DE.BLU_=ROSSO
# ------------------------------------------------------------------ pezzi
def chiave(n,m,s=.013,L=.185,g=.05):
    """chiave combinata: campo di distanza 2D -> metallo stampato con bordi tondi. Asse X, forchetta a x=0, anello a x=L"""
    st=g*s;Rj,Ra=1.10*s,.84*s;x=np.arange(-Rj*1.1,L+Ra*1.1,st);y=np.arange(-Rj*1.1,Rj*1.1+st,st);X,Y=np.meshgrid(x,y,indexing="ij");a=math.radians(15);sm=lambda p,q,k:(lambda h:q*(1-h)+p*h-k*h*(1-h))(np.clip(.5+.5*(q-p)/k,0,1))
    def D(X,Y):
        d1=np.hypot(X,Y*1.02)-Rj;d2=np.hypot(X-L,Y)-Ra;w=s*(.31-.05*(X/L));ax=np.maximum(np.abs(Y)-w,np.abs(X-L/2)-L/2);d=sm(sm(ax,d1,.55*s),d2,.45*s);u,v=-X*math.cos(a)+Y*math.sin(a),X*math.sin(a)+Y*math.cos(a);sl=np.maximum(np.abs(v)-s/2,-(u+.36*s)-np.maximum(0,np.abs(v)-.22*s)*-.5);k=.14*s;h=np.clip(.5+.5*(-sl-d)/k,0,1);d=d*(1-h)-sl*h+k*h*(1-h)
        r=np.hypot(X-L,Y);t=np.arctan2(Y,X-L);f=np.abs((t*12/(2*PI))%1-.5)*2;return np.maximum(d,-(r-s*(.505+.055*f)))
    dc=D(X[:-1,:-1]+st/2,Y[:-1,:-1]+st/2);C=dc<0;B=np.zeros(X.shape,bool);A=np.zeros(X.shape,int)
    for i,j in((0,0),(1,0),(0,1),(1,1)): A[i:i+C.shape[0],j:j+C.shape[1]]+=C
    B=(A>0)&(A<4);us=A>0
    for _ in range(5):
        d=D(X,Y);h=st*.2;gx=(D(X+h,Y)-D(X-h,Y))/(2*h);gy=(D(X,Y+h)-D(X,Y-h))/(2*h);k=np.clip(d,-st*.8,st*.8)/np.maximum(gx*gx+gy*gy,.2);X=np.where(B,X-k*gx,X);Y=np.where(B,Y-k*gy,Y)
    d=np.where(B,0,np.maximum(-D(X,Y),0));T=s*(.27+.17*np.exp(-(X/(1.5*s))**4)+.20*np.exp(-((X-L)/(1.35*s))**4));inc=np.clip((X-2.1*s)/(.7*s),0,1)*np.clip((L-2.1*s-X)/(.7*s),0,1)*np.clip((.15*s-np.abs(Y))/(.06*s),0,1);q=np.clip(d/(.13*s),0,1);Z=T/2*np.sqrt(1-(1-q)**2)-.050*s*inc;Z=np.where(B,0,Z)
    off=s*.10*np.clip((X-L+2.6*s)/(1.6*s),0,1);id_=-np.ones(X.shape,int);id_[us]=np.arange(us.sum());nv=us.sum();i,j=np.nonzero(C);F=np.stack([id_[i,j],id_[i+1,j],id_[i+1,j+1],id_[i,j+1]],1);V=np.concatenate([np.stack([X[us],Y[us],(off+Z)[us]],1),np.stack([X[us],Y[us],(off-Z)[us]],1)]);return mesh_np(n,V,np.concatenate([F,F[:,::-1]+nv]),m,liscio=True)
def pneumatico(n,m,nt=520,nv=84,R=.330,Rc=.232,W=.225,prof_=.0075,passi=62):
    """gomma nuova: battistrada con scanalature vere, spalla rigata; asse Y, centro nell'origine"""
    w=W/2;P=np.array(cur([(Rc,-w*.80,0),(Rc+.012,-w*.93,0),(Rc+.040,-w*1.04,0),(R-.030,-w*1.0,0),(R-.0075,-w*.86,0),(R-.0010,-w*.60,0),(R,0,0),(R-.0010,w*.60,0),(R-.0075,w*.86,0),(R-.030,w*1.0,0),(Rc+.040,w*1.04,0),(Rc+.012,w*.93,0),(Rc,w*.80,0)],900))[:,:2]
    s=np.r_[0,np.cumsum(np.hypot(*np.diff(P,axis=0).T))];q=np.interp(np.linspace(0,1,nv)*s[-1],s,s);r=np.interp(q,s,P[:,0]);y=np.interp(q,s,P[:,1]);th=np.arange(nt)*2*PI/nt;T,Rr=np.meshgrid(th,r,indexing="ij");_,Yy=np.meshgrid(th,y,indexing="ij");u=Yy/w;b=np.clip((.93-np.abs(u))/.06,0,1)*(Rr>R-.02);S=lambda x,a:np.clip(.5+(a-np.abs(x))/(.0016),0,1)
    G=np.zeros_like(T)
    for c,a in((-.50,.0042),(-.17,.0050),(.17,.0050),(.50,.0042)): G=np.maximum(G,S(Yy-c*w,a))
    F=lambda k,inc,f:np.abs(((T*k/(2*PI)+inc*np.abs(u)**1.25*np.sign(u)*1.+f)+.5)%1-.5)*2*PI*R/k      # distanza dal taglio piu' vicino
    e=np.abs(u);G=np.maximum(G,S(F(passi,1.5,0),.0024)*(e>.50)*.95);G=np.maximum(G,S(F(passi,1.5,.5),.0011)*(e>.62)*.6);G=np.maximum(G,S(F(passi,-1.7,.25),.0014)*(e<.50)*(e>.24)*.75);G=np.maximum(G,S(F(passi*2,1.2,.1),.0007)*(e<.14)*.45)
    Rr=Rr-prof_*G*b;fi=(Rr>Rc+.014)&(Rr<R-.012)&(e>.86);Rr=Rr+0;yy=Yy+np.sign(Yy)*fi*(.0007*(np.sin(T*300)>0)*((Rr>R-.040)&(Rr<R-.026))+.0011*np.exp(-((Rr-(R-.046))/.0016)**2)+.0012*np.exp(-((Rr-(Rc+.020))/.002)**2)+.0009*np.exp(-((Rr-(Rc+.030))/.0013)**2))
    V=np.stack([Rr*np.cos(T),yy,Rr*np.sin(T)],-1).reshape(-1,3);i,j=np.meshgrid(np.arange(nt),np.arange(nv-1),indexing="ij");i,j=i.ravel(),j.ravel();k=(i+1)%nt;F_=np.stack([i*nv+j,i*nv+j+1,k*nv+j+1,k*nv+j],1);return mesh_np(n,V,F_,m,liscio=True)
def gomma_nera(n="gomma_n",strisce=False):
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;b=t.nodes["Principled BSDF"];q=N(t);P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];f=rumore(t,900,2,.6,P).outputs[0];g=rumore(t,11,3,.6,P).outputs[0];c=q.col(q.scalino(g,.35,.75),(.0135,.0135,.0140),(.024,.0235,.023))
    if strisce:
        x,y,z=q.xyz(P);r=q.m("SQRT",q.m("ADD",q.m("MULTIPLY",x,x),q.m("MULTIPLY",z,z)));ba=q.scalino(r,.3262,.3272)
        for y0,co in((-.036,(.62,.36,.015)),(-.029,(.50,.028,.015)),(.062,(.10,.22,.50))): c=q.col(q.m("MULTIPLY",q.m("MULTIPLY",ba,q.m("LESS_THAN",q.m("ABSOLUTE",q.m("SUBTRACT",y,y0)),.0018)),q.scalino(f,.25,.6)),c,co)
    t.links.new(c,b.inputs["Base Color"]);t.links.new(q.m("MULTIPLY_ADD",g,.22,.40),b.inputs["Roughness"]);t.links.new(q.bump(f,.25,.0004),b.inputs["Normal"]);b.inputs["Specular IOR Level"].default_value=.45;return m
def disco_m(n="disco_n"):
    """ghisa tornita di fresco: righe concentriche sottili, riflesso a raggiera"""
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;b=t.nodes["Principled BSDF"];q=N(t);P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];x,y,z=q.xyz(P);r=q.m("SQRT",q.m("ADD",q.m("MULTIPLY",x,x),q.m("MULTIPLY",z,z)));c=t.nodes.new("ShaderNodeCombineXYZ");t.links.new(q.m("MULTIPLY",r,1500.),c.inputs[0]);f=rumore(t,1.,2,.7,c.outputs[0]).outputs[0];an=t.nodes.new("ShaderNodeCombineXYZ");t.links.new(q.m("MULTIPLY",r,5.),an.inputs[0]);t.links.new(q.m("MULTIPLY",q.m("ARCTAN2",z,x),3.),an.inputs[1]);g=rumore(t,1.,2,.6,an.outputs[0]).outputs[0]
    b.inputs["Metallic"].default_value=1;t.links.new(q.col(f,(.50,.50,.505),(.72,.72,.73)),b.inputs["Base Color"]);t.links.new(q.m("MULTIPLY_ADD",g,.16,.17),b.inputs["Roughness"]);b.inputs["Anisotropic"].default_value=.75;tg=t.nodes.new("ShaderNodeTangent");tg.direction_type="RADIAL";tg.axis="Y";t.links.new(q.bump(f,.35,.0003),b.inputs["Normal"]);return m
def lastra2d(n,contorni,sp,m,bis=.0008,ris=2):
    """contorni 2D [(x,z)…] pieni con fori, spessi sp lungo Y"""
    c=bpy.data.curves.new(n,"CURVE");c.dimensions="2D";c.fill_mode="BOTH";c.extrude=max(0,sp/2-bis);c.bevel_depth=bis;c.bevel_resolution=ris
    for Q in contorni:
        s=c.splines.new("POLY");s.points.add(len(Q)-1);s.use_cyclic_u=True
        for a,p in zip(s.points,Q): a.co=(p[0],p[1],0,1)
    c.materials.append(m);o=bpy.data.objects.new(n,c);link(o);me=bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()));bpy.data.objects.remove(o,do_unlink=True);V=np.empty(len(me.vertices)*3,np.float32);me.vertices.foreach_get("co",V);V=V.reshape(-1,3)[:,[0,2,1]];V[:,1]*=-1;me.vertices.foreach_set("co",V.ravel());me.update();o=link(bpy.data.objects.new(n,me));return o
def cer(cx,cz,r,k=20,verso=1): return [(cx+r*math.cos(verso*2*PI*i/k),cz+r*math.sin(verso*2*PI*i/k)) for i in range(k)]
# ------------------------------------------------------------------ scena
class Off(Scena):
    def pav_m(s):
        """dopo: resina grigia tirata a specchio · prima: la stessa resina consumata, segni di gomme, olio"""
        m=bpy.data.materials.new("pav_o");m.use_nodes=True;t=m.node_tree;q=N(t);o=uscita(m);P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];x,y,z=q.xyz(P);n1=rumore(t,.7,4,.6,P).outputs[0];n2=rumore(t,6,4,.65,P).outputs[0];n3=rumore(t,60,3,.65,P).outputs[0]
        t.links.new(q.bsdf(q.col(n1,(.175,.181,.188),(.215,.220,.226)),q.m("MULTIPLY_ADD",n1,.10,.05),q.bump(rumore(t,3.,2,.5,P).outputs[0],.05,.01),Coat_Weight=.5,Coat_Roughness=.04),o.inputs[0]);registra(m,"dopo",None);STATI[m.name][1]["dopo"]=o.inputs[0].links[0].from_socket
        g=q.m("ADD",q.m("MULTIPLY",n2,.6),q.m("MULTIPLY",n1,.55));c=q.col(q.scalino(g,.42,.72),(.070,.069,.067),(.20,.198,.192));gi=t.nodes.new("ShaderNodeTexBrick");gi.offset=0
        for k,v in(("Scale",1),("Brick Width",3.2),("Row Height",3.2),("Mortar Size",.006),("Mortar Smooth",.3)): gi.inputs[k].default_value=v
        t.links.new(P,gi.inputs["Vector"]);c=q.col(q.m("MULTIPLY",gi.outputs[1],.8),c,(.03,.03,.03));a=q.m("ABSOLUTE",q.m("SUBTRACT",q.m("ABSOLUTE",q.m("ADD",y,q.m("MULTIPLY",q.m("SINE",q.m("MULTIPLY",x,.6)),.12))),.80));c=q.col(q.m("MULTIPLY",q.m("SUBTRACT",1.,q.scalino(a,.08,.14)),q.m("MULTIPLY",q.scalino(n2,.35,.65),.55)),c,(.028,.028,.029));ol=None
        for cx,cy,r,sx in((2.75,-1.30,.44,1.5),(3.30,-.55,.22,1.2),(1.35,-2.05,.30,1.6),(4.15,-1.95,.17,1.3),(.2,-.1,.7,1.6),(3.65,-1.62,.09,1.),(2.0,-2.55,.12,1.2)):
            dx,dy=q.m("DIVIDE",q.m("SUBTRACT",x,cx),sx),q.m("SUBTRACT",y,cy);d=q.m("SUBTRACT",r,q.m("SQRT",q.m("ADD",q.m("MULTIPLY",dx,dx),q.m("MULTIPLY",dy,dy))));ol=d if ol is None else q.m("MAXIMUM",ol,d)
        w=q.m("ADD",ol,q.m("ADD",q.m("MULTIPLY",q.m("SUBTRACT",rumore(t,2.4,3,.55,P).outputs[0],.5),.42),q.m("MULTIPLY",q.m("SUBTRACT",n2,.5),.06)));al=q.scalino(w,-.10,.02);po=q.scalino(w,.012,.030);c=q.col(q.m("MULTIPLY",al,.75),c,(.030,.027,.023))
        ba=q.bsdf(c,q.m("SUBTRACT",.62,q.m("ADD",q.m("MULTIPLY",al,.22),q.m("MULTIPLY",q.scalino(n1,.5,.7),.22))),q.bump(q.m("ADD",n3,n2),.25,.004));registra(m,"prima",q.mista(po,ba,q.bsdf((.0075,.0055,.0040),.035,None,Coat_Weight=1.,Coat_Roughness=.02)));return m
    def stanza(s):
        s.pav=s.pav_m();mesh("pavimento",[(X0,Y0,0),(X1,Y0,0),(X1,Y1,0),(X0,Y1,0)],[(0,1,2,3)],s.pav)
        def due(n,a,ra,b,rb,sc=2.,k=.22):
            """parete: pulita / ingrigita dai fumi"""
            m=liscio(n,a,ra,.05);t=m.node_tree;q=N(t);P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];z=q.xyz(P)[2];f=q.m("ADD",rumore(t,sc,5,.7,P).outputs[0],q.m("MULTIPLY",z,.06));registra(m,"prima",q.bsdf(q.col(q.scalino(f,.38,.80),tuple(v*(1-k*1.9) for v in b),b),rb));return m
        mu=s.mu=due("muro_o",(.66,.655,.64),.55,(.36,.365,.36),.8);fa=due("fascia",(.050,.054,.060),.28,(.060,.062,.064),.6);sof=due("soff_o",(.58,.58,.575),.7,(.24,.245,.25),.9);ac=mat("canala",(.10,.10,.11),.35,1);tr=liscio("trave_o",(.055,.058,.064),.42,.1)
        o=box("soffitto",((X0+X1)/2,(Y0+Y1)/2,H+.1),(X1-X0,Y1-Y0,.2),sof);o.visible_diffuse=False;B=Costr("pareti")
        for a,b in(((X0,Y1),(X1,Y1)),((X0,Y0),(X0,Y1)),((X1,Y0),(X1,Y1)),((X0,Y0),(X1,Y0))): B.quad((*a,1.18),(*b,1.18),(*b,H),(*a,H),mu);B.quad((*a,0),(*b,0),(*b,1.18),(*a,1.18),fa)
        for c,d in((((X0+X1)/2,Y1-.012,1.18),(X1-X0,.024,.03)),((X0+.012,(Y0+Y1)/2,1.18),(.024,Y1-Y0,.03))): B.box(c,d,ac)
        B.fine();B=Costr("travi")
        for k in range(8):       # travi a doppia T sul soffitto, da parete a parete
            x=X0+.9+k*2.0;B.box((x,(Y0+Y1)/2,H-.012),(.17,Y1-Y0,.018),tr);B.box((x,(Y0+Y1)/2,H-.12),(.012,Y1-Y0,.20),tr);B.box((x,(Y0+Y1)/2,H-.225),(.17,Y1-Y0,.018),tr)
        for y in(-3.4,.4,3.6): B.cil((X0,y+.2,H-.31),(X1,y+.2,H-.31),.045,mat("tubo_z",(.42,.43,.44),.35,.9),16)
        B.fine()
        # luci: file di tubi a led sospesi
        s.lam=spento(mat("led_o",(.7,.7,.7),.35,em=(.96,.98,1),es=0));s.lam2=spento(mat("led_o2",(.7,.7,.7),.35,em=(.78,.90,1),es=0));T=Costr("tubi");T2=Costr("tubi2");C=Costr("plafoni")
        for r_,y in enumerate((-4.6,-2.3,0,2.3,4.3)):
            for k in range(6): x=-4.9+k*2.35;(T2 if (r_*3+k*5)%7<2 else T).box((x,y,3.545),(2.05,.075,.03),s.lam2 if (r_*3+k*5)%7<2 else s.lam);C.box((x,y,3.590),(2.12,.12,.060),ac);[C.cil((x+e*.8,y,3.6),(x+e*.8,y,H),.0035,ac,6) for e in(-1,1)]
        T.fine();T2.fine();C.fine();s.la=[(area("led_l",(x,y,3.48),0,(.96,.98,1),3.8,1.6,(x,y,0)),e) for x,y,e in((0,0,170),(3.8,-1.2,150),(-3.8,1.2,130),(.4,3.7,120),(1.,-3.8,150),(-3.8,-3.,90))]
        # finestrone alto nella parete di sinistra e portone sezionale
        s.fin=spento(mat("vetro_l",(.5,.5,.5),.3,em=(.80,.90,1),es=0));B=Costr("finestre")
        B.box((X0+.02,3.0,2.92),(.03,3.5,1.10),s.fin)
        for k in range(6): B.box((X0+.045,1.25+k*.70,2.92),(.06,.045,1.16),tr)
        for z in(2.36,2.92,3.48): B.box((X0+.045,3.0,z),(.06,3.56,.045),tr)
        po=liscio("portone_o",(.36,.37,.38),.40,.06);registra(po,"prima",STATI[po.name][1]["dopo"] if po.name in STATI else uscita(po).inputs[0].links[0].from_socket)
        for k in range(6):
            B.box((X0+.06,-1.55,.30+k*.56),(.07,4.6,.545),po);[B.box((X0+.098,-1.55,.30+k*.56+e),(.010,4.6,.012),tr) for e in(-.14,.0,.14)]
            if k in(2,3): [B.box((X0+.100,-3.35+j*.90,.30+k*.56),(.020,.72,.36),s.fin) for j in range(5)]
        for yy in(-3.93,.83): B.box((X0+.06,yy,1.75),(.14,.12,3.5),tr)
        B.box((X0+.07,-1.55,3.55),(.16,4.9,.20),tr);B.fine();s.gf=area("giorno",(X0+.35,1.6,2.5),0,(.80,.90,1),5.5,2.2,(0,0,.6),glo=True)
        s.lk=area("fianco",(-1.6,-6.8,1.7),0,(1,.97,.93),7,.9,(-1.0,-.9,.75),glo=True);s.gp=area("porta_g",(8.6,-7.4,2.9),0,(.72,.86,1),3.4,2.2,(1.4,-.6,.7),glo=True)
    def arredo(s):
        s.ne=mat("nero_p",(.012,.012,.013),.42);s.ros=mat("grilletto",(.020,.020,.022),.35,0,.4);al_=metallo("inox_o",(.60,.61,.62),.30);an=liscio("mobile",(.030,.032,.036),.30,.08,coat=.4);gr=mat("maniglia",(.42,.43,.45),.25,1);le=bpy.data.materials.get("piano_l") or pbr("piano_l","Wood066",.9,(1.35,1.0,.70),r=.36,bump=.12,coat=.25,macchie=.1);s.cr=cr=metallo("cromo_ch",(.80,.80,.815),.13,forte=.012);gi=mat("giallo_o",(.70,.36,.012),.40,0,.3);ro=s.rosso=mat("rosso_o",(.42,.014,.010),.32,0,.6);gn=s.gn_=gomma_nera()
        s.fle=spento(mat("led_m",(.5,.5,.5),.4,em=(1,.90,.76),es=0));B=Costr("arredo");r=random.Random(8);y=Y1-.32;s.solo_prima=[];s.solo_dopo=[];xa,xb=-5.75,.05
        # parete di fondo: cassettiere, piano di legno, pannello forato con gli attrezzi, pensili
        n=7;w=(xb-xa)/n
        for i in range(n):
            x=xa+w*(i+.5);B.box((x,y,.49),(w-.006,.60,.80),an);k=(4,3,5)[i%3];hh=.76/k
            for j in range(k): z=.875-hh*(j+.5);B.box((x,y-.306,z),(w-.03,.014,hh-.012),an);B.box((x,y-.322,z+hh/2-.030),(w-.16,.018,.013),gr)
        B.box(((xa+xb)/2,y,.045),(xb-xa,.52,.09),s.ne);B.box(((xa+xb)/2,y-.01,.920),(xb-xa+.02,.66,.045),le);pf=liscio("forato",(.085,.090,.098),.36,.05,coat=.2);t=pf.node_tree;q=N(t);P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];x_,_,z_=q.xyz(P);u=[q.m("SUBTRACT",q.m("FRACT",q.m("MULTIPLY",a,26.)),.5) for a in(x_,z_)];d=q.m("SQRT",q.m("ADD",q.m("MULTIPLY",u[0],u[0]),q.m("MULTIPLY",u[1],u[1])));pb=t.nodes["Principled BSDF"];t.links.new(q.mista(q.m("LESS_THAN",d,.20),pb.outputs[0],q.bsdf((.004,.004,.004),.9)),uscita(pf).inputs[0])
        B.box(((xa+xb)/2,Y1-.022,1.56),(xb-xa,.030,1.18),pf);B.box(((xa+xb)/2,Y1-.05,2.165),(xb-xa+.02,.10,.03),gr)
        for i in range(n): x=xa+w*(i+.5);B.box((x,Y1-.19,2.50),(w-.008,.36,.62),an);B.box((x,Y1-.374,2.50),(w-.02,.014,.60),an);B.box((x,Y1-.388,2.225),(w-.20,.014,.012),gr)
        B.box(((xa+xb)/2,Y1-.30,2.178),(xb-xa-.06,.030,.012),s.fle);s.lp=[area("pens",(xa+(k+.5)*(xb-xa)/3,Y1-.32,2.16),0,(1,.90,.76),1.9,.08,(xa+(k+.5)*(xb-xa)/3,Y1-.12,1.2)) for k in range(3)]
        # attrezzi appesi, dal grande al piccolo
        ch=s.ch=chiave("chiave",cr);ch.location=(0,0,-40);ch.hide_render=True;ya=Y1-.055
        def app(x,z,k,rot=PI/2): o=inst(ch,(x,ya,z),0,k,rot=(PI/2,rot,0));o.hide_render=False;return o
        for i in range(14): app(-5.45+i*.098,1.96,2.35-i*.105);B.cil((-5.45+i*.098,Y1-.03,1.965),(-5.45+i*.098,ya-.012,1.965),.004,gr,8)
        for i in range(12): app(-5.35+i*.075,1.42,1.35-i*.055)
        for i in range(7):       # cacciaviti
            x=-3.86+i*.085;B.cil((x,ya-.01,1.62-.02*i),(x,ya-.01,1.86),.0045,gr,10);B.giro([(0,0),(.012,0),(.0165,.012),(.0155,.075),(.011,.090),(.013,.108),(0,.112)],(ro,gi,s.ne)[i%3],16,(x,ya-.01,1.855))
        for i in range(4):       # pinze
            x=-3.80+i*.17;[B.tubo([(x+e*.004,ya-.01,1.50),(x+e*.026,ya-.01,1.44),(x+e*.030,ya-.01,1.36),(x+e*.022,ya-.01,1.28)],.0085,(ro,gi,ro,s.ne)[i],10) for e in(-1,1)];B.box((x,ya-.01,1.53),(.030,.014,.075),gr);B.cil((x,ya-.022,1.505),(x,ya+.0,1.505),.013,gr,16)
        for i in range(4):       # martelli e cricchetti
            x=-3.08+i*.16;z=1.95;B.cil((x,ya-.02,z-.30),(x,ya-.02,z),.0125,(le,s.ne)[i%2],12);B.cil((x-.055,ya-.02,z),(x+.050,ya-.02,z),.019-.002*i,gr,18)
        for i in range(3): x=-2.98+i*.20;B.cil((x,ya-.02,1.25),(x,ya-.02,1.50),.0085,gr,14);B.cil((x,ya-.02,1.22),(x,ya-.02,1.33),.013,s.ne,14);B.cil((x,ya-.036,1.515),(x,ya-.004,1.515),.022,gr,24)
        for i in range(18): x=-2.30+i*.062;ra=.026-.0008*i;B.cil((x,ya-.03,1.86),(x,ya-.03,1.86+ra*2.3),ra,gr,20);B.cil((x,ya-.03,1.86+ra*2.3),(x,ya-.03,1.861+ra*2.3),ra*.62,s.ne,6)
        B.box((-1.77,Y1-.07,1.845),(1.16,.075,.016),gr)
        for i in range(6): cx=-2.15+i*.20;cz=1.46;R=.075-.006*i;B.tubo([(cx+R*math.cos(a),ya-.012,cz+R*1.25*math.sin(a)) for a in np.linspace(0,2*PI,33)],.0075,s.ne,8)
        for i in range(5): x=-.92+i*.18;B.box((x,Y1-.10,1.32),(.155,.13,.10),(ro,s.ne,gi,s.ne,ro)[i]);B.box((x,Y1-.168,1.345),(.12,.006,.030),mat("etichetta",(.62,.61,.58),.6) if not i else bpy.data.materials["etichetta"])
        for i in range(8): x=-.98+i*.118;B.giro([(0,0),(.034,0),(.036,.004),(.036,.145),(.030,.165),(.013,.172),(.013,.190),(0,.190)],(s.ne,gr,ro,gi)[(i*3)%4],20,(x,Y1-.11,1.62))
        B.box((-.57,Y1-.10,1.61),(.99,.12,.016),gr);B.box((-4.75,y-.02,1.03),(.30,.24,.17),s.ne);B.box((-2.05,y,.975),(.46,.26,.06),gr);B.cil((-1.98,y-.02,1.0),(-1.98,y-.02,1.16),.05,gr,20);B.box((-2.05,y-.02,1.14),(.24,.12,.10),mat("morsa",(.045,.075,.13),.35,0,.4));B.box((-2.05,y-.12,1.15),(.17,.05,.09),bpy.data.materials["morsa"])
        # avvolgitubo dell'aria al soffitto e colonnina
        B.giro([(0,-.07),(.20,-.07),(.21,-.05),(.21,.05),(.20,.07),(0,.07)],s.ne,40,(-3.1,-.9,3.25),"y");B.box((-3.1,-.9,3.62),(.10,.16,.72),gr)
        # scaffale delle gomme contro il fondo, a destra dei mobili
        pn=s.pn=pneumatico("pneu",gn,420,70);pn.location=(0,0,-40);pn.hide_render=True;xs0,xs1=.35,2.75
        for x in(xs0,xs1): [B.box((x,Y1-.12-e*.42,1.15),(.05,.05,2.3),gr) for e in(0,1)]
        for z in(.30,1.05,1.80): [B.cil((xs0,Y1-.17-e*.30,z),(xs1,Y1-.17-e*.30,z),.018,gr,12) for e in(0,1)]
        B.fine();s.pneu(xs0+.17,Y1-.33,0,fila=[(xs0+.18+i*.245,Y1-.32,z+.285) for z in(.30,1.05,1.80) for i in range(9)])
        # carrello portattrezzi rosso: aperto e in disordine / chiuso al suo posto
        for st,(tx,ty,rz) in(("prima",(3.05,1.55,-.55)),("dopo",(-3.25,2.55,.0))):
            P=vuoto("car_"+st,(tx,ty,0),(0,0,rz));C=Costr("carrello");C.box((0,0,.53),(.72,.46,.76),ro);C.box((0,0,.925),(.76,.50,.035),s.ne)
            for i,h in enumerate((.10,.10,.10,.17,.20)):
                z=.875-sum((.10,.10,.10,.17,.20)[:i])-h/2;ap=((.0,.24,.0,.33,0)[i] if st=="prima" else 0);C.box((0,-.235-ap,z),(.67,.018,h-.010),ro);C.box((0,-.250-ap,z+h/2-.020),(.60,.018,.012),gr)
                if ap: C.box((0,-.23-ap/2,z-h*.3),(.64,ap,.008),s.ne);[C.box((e*.32,-.23-ap/2,z-.01),(.006,ap,h*.6),s.ne) for e in(-1,1)]
            for a in(-.28,.28):
                for b in(-.17,.17): C.cil((a,b-.016,.065),(a,b+.016,.065),.063,s.ne,24);C.box((a,b,.13),(.07,.05,.05),gr)
            C.tubo([(.36,-.17,.80),(.43,-.17,.86),(.43,.17,.86),(.36,.17,.80)],.013,gr,12);o=C.fine();figlio(o,P);L=[o]
            if st=="prima":
                for k in range(7): c=inst(ch,(r.uniform(-.25,.10),r.uniform(-.18,.18),.950+.004*k),0,r.uniform(.9,1.5),rot=(0,0,r.uniform(-1,1)));c.hide_render=False;figlio(c,P);L.append(c)
                st1=s.straccio("str1",.34,(.33,.045,.030),4);st1.location=(.14,-.16,.945);figlio(st1,P);L.append(st1)
            (s.solo_prima if st=="prima" else s.solo_dopo).extend(L)
        s.disordine(r,ro,gi,gr,le,al_)
    def pneu(s,x,y,z,fila,rot=None,k=1.):
        L=[]
        for i,p in enumerate(fila): o=inst(s.pn,p,0,k,rot=rot[i] if rot else (0,i*1.7%6.28,PI/2));o.hide_render=False;L.append(o)
        return L
    def straccio(s,n,l,c,seme):
        """panno buttato li': griglia con pieghe larghe"""
        m=bpy.data.materials.get("panno"+str(c)) or mat("panno"+str(c),c,.95);g=np.random.default_rng(seme);u=np.linspace(-1,1,56);U,V=np.meshgrid(u,u,indexing="ij");Z=np.zeros_like(U);dx=np.zeros_like(U);dy=np.zeros_like(U)
        for _ in range(10): a,f,p,h=g.uniform(0,6.28),g.uniform(2.5,8),g.uniform(0,6.28),g.uniform(.2,1);w=np.sin((U*math.cos(a)+V*math.sin(a))*f+p);Z+=h*np.abs(w)/f*3.;dx+=-math.cos(a)*w*h*.05;dy+=-math.sin(a)*w*h*.05
        Z=(Z-Z.min())/np.ptp(Z);b=np.maximum(np.abs(U),np.abs(V));Z=.004+l*.16*Z*(1-b**4*.75);P=np.stack([(U*.72+dx)*l/2,(V*.66+dy)*l/2,Z],-1).reshape(-1,3);i,j=np.meshgrid(np.arange(55),np.arange(55),indexing="ij");i,j=i.ravel(),j.ravel();return mesh_np(n,P,np.stack([i*56+j,(i+1)*56+j,(i+1)*56+j+1,i*56+j+1],1),m,liscio=True)
    def disordine(s,r,ro,gi,gr,le,al_):
        """solo prima: bacinella d'olio, stracci, scatole, pistola ad aria col tubo, gomme ammucchiate, lampada da lavoro"""
        L=s.solo_prima;B=Costr("disordine");ol=mat("olio_n",(.010,.0065,.0035),.03,0,1)
        # bacinella col piede
        cx,cy=2.95,-1.15;B.giro(chai([(0,.018),(.20,.012),(.225,.02),(.262,.105),(.275,.110),(.275,.118),(.255,.115),(.215,.03),(0,.026)],1),s.ne,56,(cx,cy,0));B.cil((cx,cy,.070),(cx,cy,.072),.238,ol,48)
        # taniche e filtri
        for x,y_,c,rz in((4.05,1.05,(.030,.040,.055),.3),(3.72,1.22,(.32,.33,.34),-.4)): m=mat(f"tan{x}",c,.35,0,.3);B.box((x,y_,.145),(.20,.11,.29),m,rz);B.box((x,y_,.315),(.10,.030,.030),m,rz);B.cil((x-.06*math.cos(rz),y_-.06*math.sin(rz),.29),(x-.06*math.cos(rz),y_-.06*math.sin(rz),.325),.020,s.ne,16)
        ca=pbr("cart_o","Cardboard004",.7,(1,.95,.88),r=.85)
        for x,y_,l,w_,h,rz in((-1.7,3.6,.62,.46,.42,.25),(-1.75,3.62,.44,.34,.30,-.2),(-2.6,3.75,.50,.40,.34,.6)): z=0 if (l!=.44) else .42;B.box((x,y_,z+h/2),(l,w_,h),ca,rz);[B.box((x+e*(l/2+.07)*math.cos(rz),y_+e*(l/2+.07)*math.sin(rz),z+h+.025),(.17,w_,.005),ca,rz,-e*.35) for e in(-1,1)]
        # pistola pneumatica e tubo a spirale
        gx,gy=4.05,-2.05;C_=[(gx+.10,gy-.05,.02),(gx+.40,gy-.35,.012),(gx+.05,gy-.75,.012),(gx-.65,gy-.55,.012),(gx-1.3,gy-.75,.012),(gx-2.4,gy-.35,.012),(gx-3.4,gy-.55,.012),(gx-4.6,gy+.1,.012)];B.tubo(cur(C_,140),.0095,mat("tubo_a",(.55,.13,.015),.45),10)
        o=B.fine();L.append(o);P=vuoto("pist",(gx,gy,.042),(PI/2,0,.75));G=Costr("pistola");G.giro(chai([(0,-.095),(.032,-.095),(.040,-.085),(.041,.02),(.034,.055),(.021,.075),(.019,.092),(0,.092)],2),s.ne,36,asse="x");G.cil((.09,0,0),(.128,0,0),.0105,gr,14);G.giro([(.0415,-.055),(.0425,-.052),(.0425,-.030),(.0415,-.027)],ro,36,asse="x");G.tubo(cur([(-.045,0,-.02),(-.052,0,-.08),(-.060,0,-.165)],10),.0185,s.ne,16);G.cil((-.060,0,-.165),(-.062,0,-.190),.012,gr,14);G.box((-.022,0,-.058),(.012,.014,.038),ro);G.cil((.128,0,0),(.172,0,0),.0165,s.cr,20);o=G.fine();figlio(o,P);L.append(o)
        # chiavi, dadi e stracci in terra
        for x,y_,k,a in((3.62,-2.32,1.9,.4),(3.38,-2.10,1.4,2.0),(2.55,-2.45,1.6,-.7),(4.45,-1.45,1.5,1.2)): c=inst(s.ch,(x,y_,.006*k),0,k,rot=(0,0,a));c.hide_render=False;L.append(c)
        D=Costr("dadi")
        for k in range(5): x,y_=3.05+r.uniform(-.28,.28),-2.62+r.uniform(-.18,.18);D.cil((x,y_,0),(x,y_,.021),.0125,s.cr,6);D.cil((x,y_,.021),(x,y_,.034),.0095,s.cr,18)
        L.append(D.fine())
        for i,(x,y_,l,c) in enumerate(((3.85,-1.28,.46,(.045,.085,.16)),(2.15,-2.85,.42,(.30,.29,.27)),(1.0,-2.35,.40,(.33,.045,.030)))): q=s.straccio(f"str_t{i}",l,c,20+i);q.location=(x,y_,.0);q.rotation_euler.z=i*1.1;L.append(q)
        # gomme vecchie ammucchiate nell'angolo e una buttata li'
        L+=s.pneu(0,0,0,[(-4.6,3.35,.115+.226*i) for i in range(4)]+[(-3.85,3.10,.115),(-3.83,3.13,.341),(-3.35,2.55,.318)],[(PI/2,r.uniform(0,6),0) for _ in range(6)]+[(-.20,.4,.9)])
        # lampada da lavoro su treppiede, fredda
        T=Costr("treppiede");tx,ty=3.9,2.6;[T.cil((tx,ty,1.05),(tx+.48*math.cos(a),ty+.48*math.sin(a),.01),.013,gi,12) for a in(.4,2.5,4.6)];T.cil((tx,ty,.55),(tx,ty,1.85),.012,gr,12);T.box((tx-.05,ty-.03,1.95),(.07,.36,.25),gi,.55);s.faro=spento(mat("faro_l",(.6,.6,.6),.3,em=(.80,.92,1),es=0));T.box((tx-.085,ty-.052,1.95),(.012,.31,.20),s.faro,.55);L.append(T.fine());s.ll=luce("lav","SPOT",(tx-.12,ty-.07,1.95),0,(.80,.92,1),.12,guarda=(1.5,-.3,1.1),spot=95,blend=.6);s.ll.visible_camera=False
    def macchina(s):
        super().macchina();P,D=s.P,s.D;G=D["vuoti"];bpy.context.view_layer.update()
        def figli(o): return [q for c in o.children for q in [c]+figli(c)]
        W=G["Grp_Wheel_Steering_Rotating_0_0"];M0=W.matrix_world.copy();s.r_mont=[o for o in figli(W) if o.type=="MESH"];print("line ruota ad",[(o.name,[k.material.name for k in o.material_slots]) for o in s.r_mont],flush=True);s.pinze=[o for o in D["ob"] if "aliper" in o.name];print("line pinze",[(o.name,tuple(round(v,2) for v in o.matrix_world.translation)) for o in s.pinze],flush=True)
        # la ruota tolta: copia appoggiata in terra, inclinata contro la cassettiera
        Q=s.Q=vuoto("ruota_via");s.r_via=[]
        for o in s.r_mont: c=link(bpy.data.objects.new(o.name+"_via",o.data));c.parent=Q;c.matrix_basis=Matrix.Translation(-M0.translation)@o.matrix_world;s.r_via.append(c)
        Q.rotation_mode="XYZ";Q.location=(3.42,-.30,.345);Q.rotation_euler=(-.23,.3,.72);s.solo_prima+=s.r_via
        s.freno=s.fai_freno();s.freno.parent=P;s.freno.location=(D["punti"]["ruota_ad"][0],D["punti"]["ruota_ad"][1]+.075,D["punti"]["ruota_ad"][2]);s.fr_ob=figli(s.freno)
        # fondo dell'auto e scarico, per quando e' alzata
        B=Costr("fondo");sc=mat("sottos",(.018,.018,.019),.75);in_=mat("scarico",(.30,.28,.26),.42,.9);B.box((-.05,0,.205),(3.9,1.42,.03),sc);[B.tubo(cur([(1.2,e*.16,.17),(.5,e*.14,.165),(-.8,e*.18,.165),(-1.5,e*.35,.18)],24),.032,in_,14) for e in(-1,1)];B.box((-.55,0,.165),(.7,.32,.09),in_);o=B.fine();figlio(o,P)
        s.ponte()
    def fai_freno(s):
        """disco autoventilante forato, campana, mozzo, pinza a quattro pistoncini, molla: asse Y, fuori = -Y"""
        F=vuoto("freno");dm=disco_m();gr=mat("campana",(.105,.108,.112),.38,.7);ac=mat("acc_fr",(.62,.62,.63),.25,1);R,ri=.178,.098;fo=[cer(rr*math.cos(a+k_),rr*math.sin(a+k_),.0036,14) for j,(rr,k_) in enumerate(((.114,0),(.131,.062),(.148,.124),(.164,.186))) for a in np.linspace(0,2*PI,25)[:-1]]
        for y in(-.0105,.0105): o=lastra2d("disco",[cer(0,0,R,160),cer(0,0,ri,96)]+fo,.009,dm,.0007);o.location=(0,y,0);figlio(o,F)
        B=Costr("freno_b");vn=mat("vane",(.22,.215,.21),.6,.8)
        for k in range(44): a=2*PI*k/44;B.box((.138*math.cos(a),0,.138*math.sin(a)),(.070,.0125,.0045),vn,0,-a-.35)
        B.giro([(.101,.010),(.101,-.010),(.096,-.017),(.0905,-.022),(.0890,-.050),(.0850,-.056),(.036,-.0565),(.036,-.052)],gr,96,asse="y");B.giro([(0,-.092),(.022,-.092),(.027,-.089),(.0285,-.082),(.0290,-.060),(.0355,-.0595),(.036,-.054)],ac,64,asse="y")
        for k in range(5): a=2*PI*k/5+.3;c=(.057*math.cos(a),.057*math.sin(a));B.cil((c[0],-.054,c[1]),(c[0],-.096,c[1]),.0062,ac,18,.0056);B.cil((c[0],-.0555,c[1]),(c[0],-.0600,c[1]),.0095,ac,24)
        for k in range(5): a=2*PI*k/5+.93;c=(.062*math.cos(a),.062*math.sin(a));B.cil((c[0],-.0560,c[1]),(c[0],-.0572,c[1]),.0072,s.ne,20)
        figlio(B.fine(),F);pg=mat("pinza_g",(.80,.36,.008),.22,0,1);a0,a1=math.radians(152),math.radians(228);R0,R1=.104,.214
        K=[(R1*math.cos(a),R1*math.sin(a)) for a in np.linspace(a0+.05,a1-.05,26)]+[(R1*.97*math.cos(a1),R1*.97*math.sin(a1))]+[(R0*1.04*math.cos(a1),R0*1.04*math.sin(a1))]+[(R0*math.cos(a),R0*math.sin(a)) for a in np.linspace(a1-.06,a0+.06,18)]+[(R0*1.04*math.cos(a0),R0*1.04*math.sin(a0)),(R1*.97*math.cos(a0),R1*.97*math.sin(a0))]
        for y,sp in((-.0355,.034),(.0355,.034)): o=lastra2d("pinza",[K],sp,pg,.0075,5);o.location=(0,y,0);figlio(o,F)
        am=(a0+a1)/2
        for u in(-.52,0,.52): a=am+u;o=sol("ponticello",.034,.066,.026,.006,.004,pg,asse="z");o.rotation_mode="QUATERNION";o.rotation_quaternion=Vector((math.cos(a),0,math.sin(a))).to_track_quat("Z","Y");o.location=(.1985*math.cos(a),0,.1985*math.sin(a));figlio(o,F)
        B=Costr("pinza_b")
        for u in(-.33,.33):
            a=am+u;c=(.156*math.cos(a),.156*math.sin(a));B.giro([(0,-.0575),(.0215,-.0575),(.0245,-.0560),(.0255,-.0520),(.0255,-.048)],pg,48,(c[0],0,c[1]),"y");B.giro([(0,-.0580),(.0105,-.0580),(.0110,-.0572)],ac,6,(c[0],0,c[1]),"y")
        for u in(-.60,.60): a=am+u;c=(.196*math.cos(a),.196*math.sin(a));B.cil((c[0],-.054,c[1]),(c[0],-.0610,c[1]),.0078,ac,6)
        a=a0+.10;c=(.2145*math.cos(a),-.036,.2145*math.sin(a));n_=Vector((math.cos(a),0,math.sin(a)));B.cil(c,tuple(Vector(c)+n_*.016),.0048,ac,12);B.cil(tuple(Vector(c)+n_*.014),tuple(Vector(c)+n_*.030),.0062,s.ne,14)
        B.tubo(cur([(-.19,.05,-.06),(-.215,.09,-.03),(-.19,.13,.06),(-.10,.15,.16)],30),.0060,s.ne,12)
        # montante, braccio, ammortizzatore con la molla
        B.box((-.0,.075,-.01),(.10,.055,.24),gr);B.cil((0,.03,0),(0,.075,0),.050,gr,32);B.tubo(cur([(.0,.09,-.13),(.02,.15,-.12),(.05,.215,-.11)],10),.026,gr,14);B.cil((.0,.09,-.135),(.0,.09,-.095),.030,s.ne,24);B.cil((-.03,.12,.05),(-.05,.150,.34),.024,s.ne,20);B.cil((-.05,.150,.30),(-.07,.152,.55),.013,ac,16);figlio(B.fine(),F)
        pr=[(.352,.02),(.352,.222),(.02,.222)];an=np.linspace(-.35,PI+.35,40);V=[(r*math.cos(a),y,r*math.sin(a)) for a in an for r,y in pr];figlio(mesh("riparo",V,[(i*3+j,i*3+j+1,i*3+4+j,i*3+3+j) for i in range(39) for j in(0,1)],mat("riparo",(.011,.011,.012),.85)),F)
        mo=mat("molla",(.45,.012,.010),.35,0,.4);D_=Vector((-.10,.02,1)).normalized();u_=D_.orthogonal().normalized();v_=D_.cross(u_);figlio(tubo("molla",[tuple(Vector((-.04,.145,.16))+D_*(.38*k/150)+(u_*math.cos(k*.27)+v_*math.sin(k*.27))*.054) for k in range(151)],.0068,mo),F);return F
    def ponte(s):
        """ponte a forbice: due pedane, bracci a X, pistoni; versione alzata e versione a filo di pavimento"""
        an=liscio("ponte_m",(.030,.032,.036),.34,.1,coat=.3);gi=mat("ponte_g",(.72,.38,.010),.38,0,.4);ac=mat("ponte_a",(.60,.60,.62),.18,1);L=1.86;xc=.02
        for st,z in(("prima",ZP),("dopo",.085)):
            B=Costr("ponte_"+st)
            for e in(-1,1):
                y=e*.60;B.box((xc,y,z-.030),(L,.52,.055),an);[B.box((xc,y+k*.262,z-.030),(L,.006,.050),gi) for k in(-1,1)];B.box((xc,y,.012),(L+.20,.60,.024),an)
                for k in(-1,1): B.box((xc+k*(L/2+.16),y,z-.045),(.34,.50,.018),an,0,k*.10)
                if st=="prima":
                    for a in(-.58,.58): B.box((xc+a,y,z+.055),(.16,.14,.105),s.ne)
                    h=z-.085;La=1.62;th=math.asin(h/La);dx=math.cos(th)*La/2
                    for k in(-1,1):
                        for j,g in((-1,.215),(1,.165)): B.box((xc,y+k*g,.045+h/2),(La,.038,.095),an,0,j*th);[B.cil((xc+q*dx,y+k*g-.03,.045+h/2-j*q*h/2),(xc+q*dx,y+k*g+.03,.045+h/2-j*q*h/2),.034,ac,20) for q in(-1,1)]
                        B.cil((xc,y+k*.13,.045+h/2),(xc,y+k*.25,.045+h/2),.030,ac,20)
                    B.cil((xc-.62,y,.07),(xc-.05,y,.045+h*.52),.040,s.ne,20);B.cil((xc-.10,y,.045+h*.48),(xc+.22,y,.045+h*.82),.024,ac,18);B.cil((xc+.22,y-.17,.045+h*.82),(xc+.22,y+.17,.045+h*.82),.022,ac,14)
            (s.solo_prima if st=="prima" else s.solo_dopo).append(B.fine())
        B=Costr("centralina");B.box((-1.9,2.5,.60),(.32,.30,1.20),an);B.box((-1.735,2.5,.95),(.012,.24,.34),ac);[B.cil((-1.73,2.43+k*.07,1.02),(-1.712,2.43+k*.07,1.02),.020,m_,18) for k,m_ in enumerate((s.rosso,gi,s.ne))];B.fine()
    # ---- viste
    def luci(s,q):
        d=q!="prima";forza(s.lam,9. if d else 0.);forza(s.lam2,9. if d else 4.2);[setattr(l.data,"energy",e*(1. if d else (.16,.10,.20,.10,0,.10)[i])) for i,(l,e) in enumerate(s.la)]
        for l,_ in s.la: l.data.color=(1,.975,.94) if d else (.72,.87,1)
        s.lk.data.energy=80 if d else 16;s.lk.data.color=(1,.97,.93) if d else (.70,.85,1);s.gf.data.energy=210 if d else 22;s.gf.data.color=(.92,.96,1) if d else (.42,.60,1);forza(s.fin,5.5 if d else .55);s.gp.data.energy=40 if d else 150;s.gp.data.color=(1,.98,.95) if d else (.62,.80,1);forza(s.fle,7 if d else 0);[setattr(l.data,"energy",13 if d else 0) for l in s.lp];forza(s.faro,0 if d else 16);s.ll.data.energy=0 if d else 330;s.bg.inputs[1].default_value=.22 if d else .10
        s.D["accendi"](0,anello=.05 if d else 0,stop=0);[setattr(o,"hide_render",d) for o in s.solo_prima];[setattr(o,"hide_render",not d) for o in s.solo_dopo];[setattr(o,"hide_render",not d) for o in s.r_mont];[setattr(o,"hide_render",d) for o in s.fr_ob if o.type!="EMPTY"];s.P.location.z=.024 if d else ZP-.10
        pa=[o for o in s.pinze if o.matrix_world.translation.x>0 and True];stato("dopo" if d else "prima");bpy.context.view_layer.update()
        for o in s.pinze:
            c=o.matrix_world@(sum((Vector(v) for v in o.bound_box),Vector())/8)
            if c.x>0 and c.y<0: o.hide_render=not d
    def vista(s,v):
        c=s.S.cycles;c.transmission_bounces=2;c.max_bounces=4;c.glossy_bounces=3;s.D["sterza"](.0 if v in("prima","prima_l","d1") else .30);[setattr(o,"hide_render",True) for o in getattr(s,"det_ob",[])]
        if v in("prima","dopo","prof"): s.luci("prima" if v=="prima" else "dopo");mira(s.cam,(6.75,-4.55,1.30),(.45,.22,1.36),35,8,(1.9,-.8,.9));return 864,1296,.80 if v=="prima" else -.22
        if v in("prima_l","dopo_l","prof_l"): s.luci("prima" if v=="prima_l" else "dopo");mira(s.cam,(5.95,-4.60,1.32),(.10,.0,1.16),35,7,(1.9,-.8,.9));return 1440,900,.80 if v=="prima_l" else -.22
        if v=="d1":
            s.luci("prima");forza(s.lam,5.);[setattr(l.data,"energy",e*.55) for l,e in s.la];[setattr(l.data,"color",(1,.97,.93)) for l,_ in s.la];s.lk.data.energy=60;s.lk.data.color=(1,.96,.90);s.bg.inputs[1].default_value=.2;stato("dopo");bpy.context.view_layer.update();w=s.freno.matrix_world.translation
            if not hasattr(s,"ld1"): s.ld1=area("ld1",(w.x+.75,w.y-.85,w.z+.75),0,(1,.95,.88),.5,.9,tuple(w),glo=True)
            s.ld1.data.energy=16;mira(s.cam,tuple(w+Vector((.30,-.78,.10))),tuple(w+Vector((-.030,0,.012))),50,5.6,tuple(w+Vector((-.03,-.055,0))),-3);return 864,1080,.1
        s.luci("dopo")
        if hasattr(s,"ld1"): s.ld1.data.energy=0
        if v=="d2": s.vassoio();c_=s.V0;mira(s.cam,tuple(c_+Vector((-.36,-.42,.34))),tuple(c_+Vector((-.045,-.035,0))),54,4.5,tuple(c_+Vector((-.09,-.14,.005))),4);return 864,1080,.05
        if v=="d3": s.gomma_vicina();c_=s.G0;mira(s.cam,tuple(c_+Vector((-.42,-.92,.17))),tuple(c_+Vector((.05,.02,.035))),52,5.6,tuple(c_+Vector((-.03,-.30,.12))),0);return 864,1080,.15
    def vassoio(s):
        """cassetto aperto: schiuma nera sagomata, chiavi in scala e bussole"""
        c=s.V0=Vector((-3.25,2.55,.987))
        sc=mat("schiuma_n",(.016,.0165,.018),.95);t=sc.node_tree;q=N(t);t.links.new(q.bump(rumore(t,1400,2,.7,t.nodes.new("ShaderNodeTexCoord").outputs["Object"]).outputs[0],.6,.0006),t.nodes["Principled BSDF"].inputs["Normal"]);L=[box("schiuma",tuple(c+Vector((0,0,-.022))),(.66,.44,.044),sc,.003)]
        B=Costr("cassetto_d");ro=s.rosso
        for d,m_ in(((.70,.010,.075),0),((.70,.010,.075),1)): B.box(tuple(c+Vector((0,(.226 if m_ else -.226),-.018))),d,ro)
        for e in(-1,1): B.box(tuple(c+Vector((e*.336,0,-.018))),(.010,.46,.075),ro)
        c2=chiave("chiave_f",s.cr,g=.026);c2.location=(0,0,-40);x=-.275;k=1.9;i=0
        while x<.16 and i<13: o=inst(c2,tuple(c+Vector((x,-.165,.0030*k))),0,k,rot=(0,0,PI/2));o.hide_render=False;L.append(o);x+=.0135*k*1.55+.006;k-=.105;i+=1
        so=[]
        for a in range(2):
            y=-.185
            for j in range(9): R=.0165-.0011*j-.001*a;p=c+Vector((.215+a*.055,y+.0,0));y+=.044-.0012*j;h=.030;B.giro(chai([(R*.55,h),(R*.94,h),(R,h-.0015),(R,h*.55),(R*.93,h*.50),(R*.93,.004)],1),s.cr,40,tuple(p));B.giro([(R*.55,h),(R*.54,h-.012),(0,h-.0125)],mat("buco",(.03,.03,.032),.35,.9) if not so else so[0],6,tuple(p));so=so or [bpy.data.materials["buco"]]
        L.append(B.fine());s.det_ob=getattr(s,"det_ob",[])+L;s.solo_nas=[o for o in s.solo_dopo if o.name.startswith("carrello")]
    def gomma_vicina(s):
        """gomma nuova in piedi, disegno del battistrada in primo piano; un'altra coricata dietro, l'auto sfocata"""
        c=s.G0=Vector((3.15,-2.75,.330));g=gomma_nera("gomma_st",True);o=pneumatico("pneu_v",g,1700,230);o.location=c;o.rotation_euler=(0,.3,PI/2-.62);q=pneumatico("pneu_v2",gomma_nera("gomma_s2"),900,150);q.location=c+Vector((.62,.42,-.2175));q.rotation_euler=(PI/2,0,0);w=inst(q,tuple(c+Vector((.60,.44,.0085))),0,1,rot=(PI/2,1.,0))
        # cerchio in lega nella gomma in piedi
        cm=metallo("lega",(.55,.56,.58),.22);B=Costr("cerchio_v");B.giro([(.236,.092),(.243,.098),(.247,.094),(.232,.080),(.212,.060),(.205,-.04),(.232,-.080),(.247,-.094),(.243,-.098),(.236,-.092),(.222,-.070),(.214,-.030)],cm,96,asse="y")
        B.giro([(0,-.052),(.030,-.052),(.034,-.048),(.060,-.040),(.066,-.030),(.066,0)],cm,64,asse="y")
        for k in range(10):
            a=2*PI*k/10
            for e in(-1,1): b=a+e*.10;B.facce([(r_*math.cos(b_),y,r_*math.sin(b_)) for r_,y0,wd in((.055,-.040,.20),(.226,-.070,.032)) for y in(y0,y0+.028) for b_ in(b-wd*.5,b+wd*.5)],[(0,1,5,4),(2,6,7,3),(0,4,6,2),(1,3,7,5)],cm)
        r=B.fine();r.parent=o;s.det_ob=getattr(s,"det_ob",[])+[o,q,w,r]
if __name__=="__main__":
    VI=ARG[0].split(",");K=float(ARG[1]) if len(ARG)>1 else 1.;SP=int(ARG[2]) if len(ARG)>2 else 18;WEB=ARG[3] if len(ARG)>3 else QUI+"/web/m/autofficine";RES=WEB if len(ARG)>3 else QUI+"/resa/autofficine";os.makedirs(RES,exist_ok=True);os.makedirs(WEB,exist_ok=True)
    T0=time.time();s=Off();S=s.S;print("SCENA %.0f s"%(time.time()-T0),flush=True);S.cycles.adaptive_threshold=.07
    for m in bpy.data.materials:
        if m.node_tree:
            for n in m.node_tree.nodes:
                if n.type=="TEX_NOISE" and n.inputs["Detail"].default_value>4: n.inputs["Detail"].default_value=4
    for v in VI:
        png=f"{RES}/{v}.png";out=f"{WEB}/{v}.webp";w,h,ex=s.vista(v);bpy.context.view_layer.update()
        if v.startswith("prof"): profondita(s,w,h,960 if v=="prof_l" else 540,out,png);continue
        S.render.resolution_x=round(w*K);S.render.resolution_y=round(h*K);S.cycles.samples=SP;S.cycles.seed=7;t=time.time();S.render.filepath=f"/dev/shm/off_{os.getpid()}.exr";bpy.ops.render.render(write_still=True);im=sviluppa(S.render.filepath,esp=ex,bloom=.07 if v[:5]!="prima" else .06,sat=1.12 if v[:5]!="prima" else 1.02,contr=1.14,grana=.004,vign=.20);__import__("shutil").move(S.render.filepath,f"{RES}/{v}.exr");im=im.convert("RGB");im.save(png);webp(im,out,160 if v[0]=="d" and v[1:].isdigit() else 230);print("FATTO",v,"%.0f s"%(time.time()-t),flush=True)
