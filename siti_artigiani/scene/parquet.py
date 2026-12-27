"""parquet.py · nicchia parquet: stanza d'epoca, PRIMA (pavimento grigio, graffiato, listelli mancanti) e DOPO (spina di rovere calda, sole basso).
uso (sempre con blender.sh):  ./blender.sh rip/parquet.py <lavori,…> [scala=.8] [sp=28] [out=cartella]
lavori: prima dopo prima_l dopo_l prof prof_l d1 d2 d3"""
import sys,os
N3="/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d"
sys.path[:0]=[N3+"/src",N3+"/pers",N3+"/motore"]
from am_casa import *
import am_casa as AC,mondo as MO
from mondo import _mat,_mix
from comune_v1 import mondo as cielo_hdr
from PIL import Image,ImageDraw,ImageFilter
W,L=.09,.54
X0,X1,Y0,Y1,H=-2.6,2.6,-1.4,6.0,3.12
PORTE=[(-1.78,-.42),(.52,1.88)];HP=2.62
MX0,MX1,MY0,MY1=-3.,3.,-1.6,6.4     # area coperta dalla maschera dei segni
def fogl(*a): o=MO.foglie(*a);(o.name in bpy.context.scene.collection.objects) or link(o);return o
def immagine(n,a):
    h,w=a.shape[:2];i=bpy.data.images.new(n,w,h,alpha=False);q=np.ones((h,w,4),np.float32);q[...,:3]=a[::-1];i.pixels.foreach_set(q.ravel());i.pack();return i
# ================================================================ legno: tronco vero tagliato, listello per listello
def nd(t,k,**i):
    n=t.nodes.new(k)
    for a,v in i.items(): n.inputs[a].default_value=v
    return n
def comb(t,*v):
    c=t.nodes.new("ShaderNodeCombineXYZ")
    for i,q in enumerate(v):
        if isinstance(q,(int,float)): c.inputs[i].default_value=q
        else: t.links.new(q,c.inputs[i])
    return c.outputs[0]
def grana(t):
    K=lambda op,*a,c=False:_mat(t,op,*a,cl_=c)
    uv=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(t.nodes.new("ShaderNodeTexCoord").outputs["UV"],uv.inputs[0]);u,v=uv.outputs[0],uv.outputs[1]
    at=t.nodes.new("ShaderNodeAttribute");at.attribute_name="rnd";s=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(at.outputs["Vector"],s.inputs[0]);a,b,c=s.outputs[:3]
    U=K("MULTIPLY_ADD",a,37.,u);S=K("MULTIPLY",b,53.)
    n1=rumore(t,1,2,.5,comb(t,K("MULTIPLY",U,2.2),K("MULTIPLY",v,9.),S)).outputs[0]
    n2=rumore(t,1,2,.55,comb(t,K("MULTIPLY",U,9.),K("MULTIPLY",v,60.),S)).outputs[0]
    y=K("ADD",K("ADD",v,K("MULTIPLY",K("SUBTRACT",b,.5),.20)),K("MULTIPLY",K("SUBTRACT",n1,.5),.05))
    z=K("ADD",K("MULTIPLY_ADD",c,.085,.012),K("MULTIPLY",u,K("MULTIPLY",K("SUBTRACT",a,.5),.16)))
    R=K("ADD",K("SQRT",K("ADD",K("MULTIPLY",y,y),K("MULTIPLY",z,z))),K("MULTIPLY",K("SUBTRACT",n2,.5),.0045))
    fr=K("FRACT",K("MULTIPLY",R,235.));an=K("MULTIPLY",K("POWER",fr,1.7),K("SUBTRACT",1.,K("MULTIPLY",K("SUBTRACT",fr,.88,c=True),8.,c=True)),c=True)
    am=rumore(t,1,1,.5,comb(t,K("MULTIPLY",R,70.),S,0.)).outputs[0]
    fib=rumore(t,1,2,.6,comb(t,K("MULTIPLY",U,7.),K("MULTIPLY",v,330.),S)).outputs[0]
    po=rumore(t,1,1,.5,comb(t,K("MULTIPLY",U,34.),K("MULTIPLY",v,1500.),S)).outputs[0]
    pori=K("MULTIPLY",K("MULTIPLY",K("SUBTRACT",po,.585),9.,c=True),K("SUBTRACT",1.05,an),c=True)
    f=K("ADD",K("MULTIPLY",an,K("MULTIPLY_ADD",am,1.3,-.10)),K("MULTIPLY",K("SUBTRACT",fib,.40),.85),c=True)
    return dict(K=K,f=f,an=an,fib=fib,pori=pori,a=a,b=b,c=c,u=u,v=v,P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"])
def tinte_l(t,g,chiaro,scuro,var=.5):
    """colore del legno: vena, tono di ogni listello, pori scuri"""
    c=_mix(t,"MIX",g["f"],chiaro,scuro);w=lambda k:tuple(1+(q-1)*var*2 for q in k)
    r=rampa(t,g["c"],[(0.,w((.74,.70,.65))),(.22,w((.90,.88,.86))),(.5,w((1.,1.,1.))),(.78,w((1.10,1.07,1.02))),(1.,w((1.04,.95,.84)))]).outputs[0]
    c=_mix(t,"MULTIPLY",1.,c,r);return _mix(t,"MULTIPLY",g["K"]("MULTIPLY",g["pori"],.62),c,(.42,.34,.27))
def rilievo(t,b,g,forza=.35,extra=None):
    K=g["K"];h=K("ADD",K("MULTIPLY",g["pori"],-1.),K("MULTIPLY",g["an"],-.25))
    if extra is not None: h=K("ADD",h,extra)
    bu=nd(t,"ShaderNodeBump",Strength=forza,Distance=.00035);t.links.new(h,bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return bu
def maschera(t,P,im):
    mp=t.nodes.new("ShaderNodeMapping");mp.vector_type="POINT";mp.inputs["Scale"].default_value=(1/(MX1-MX0),1/(MY1-MY0),1);mp.inputs["Location"].default_value=(-MX0/(MX1-MX0),-MY0/(MY1-MY0),0);t.links.new(P,mp.inputs[0])
    i=t.nodes.new("ShaderNodeTexImage");i.image=im;i.extension="EXTEND";im.colorspace_settings.name="Non-Color";t.links.new(mp.outputs[0],i.inputs[0]);s=t.nodes.new("ShaderNodeSeparateColor");t.links.new(i.outputs[0],s.inputs[0]);return s.outputs[:3]
CH,SC=(.385,.222,.104),(.165,.078,.031)
def rovere_dopo(n="rov_dopo",r=.21):
    m,t,b=nodi(n);g=grana(t);K=g["K"];t.links.new(tinte_l(t,g,CH,SC,.85),b.inputs["Base Color"])
    al=rumore(t,1.7,4,.6,g["P"]).outputs[0];im=rumore(t,16,3,.6,g["P"]).outputs[0]
    q=K("ADD",K("ADD",K("MULTIPLY_ADD",K("SUBTRACT",al,.5),.22,r),K("MULTIPLY",K("SUBTRACT",im,.5),.07)),K("ADD",K("MULTIPLY",g["pori"],.22),K("MULTIPLY",K("SUBTRACT",g["a"],.5),.07)));t.links.new(q,b.inputs["Roughness"]);b.inputs["IOR"].default_value=1.52;b.inputs["Coat Weight"].default_value=.30;b.inputs["Coat Roughness"].default_value=.13
    rilievo(t,b,g,.30);return m
def segni_img(seme=4):
    """graffi (R), macchie (G), usura (B) dipinti sul pavimento vecchio"""
    w,h=2400,3200;r=random.Random(seme);g=np.random.default_rng(seme);px=w/(MX1-MX0);A=Image.new("L",(w,h),0);d=ImageDraw.Draw(A);X=lambda x:(x-MX0)*px;Y=lambda y:h-(y-MY0)*h/(MY1-MY0)
    for i in range(3600):
        x,y=r.gauss(.1,1.25),r.uniform(MY0,MY1);a=r.gauss(math.pi/2,.75);l=abs(r.gauss(0,.16))+.02;k=r.uniform(-.25,.25);P=[(X(x+math.cos(a+k*j/4)*l*j/4),Y(y+math.sin(a+k*j/4)*l*j/4)) for j in range(5)];d.line(P,fill=int(r.uniform(60,220)),width=1 if r.random()<.86 else 2)
    for i in range(16):       # mobili trascinati: coppie di solchi lunghi
        x,y=r.uniform(-1.8,1.8),r.uniform(-.6,4.8);a=r.uniform(0,6.28);l=r.uniform(.5,1.6);k=r.uniform(-.7,.7)
        for o in(0,r.uniform(.03,.35)):
            P=[(X(x-math.sin(a)*o+math.cos(a+k*j/12)*l*j/12),Y(y+math.cos(a)*o+math.sin(a+k*j/12)*l*j/12)) for j in range(13)]
            for z in range(3): d.line([(p_[0]+r.uniform(-3,3),p_[1]+r.uniform(-3,3)) for p_ in P],fill=int(r.uniform(130,255)),width=r.choice((1,2,2)))
    B=Image.new("L",(w//4,h//4),0);e=ImageDraw.Draw(B)
    for i in range(16):
        x,y,q=X(r.uniform(-2.3,2.3))/4,Y(r.uniform(-.4,5.6))/4,r.uniform(10,48)
        for z in range(7): a=r.uniform(0,6.28);k=q*r.uniform(.4,.9);xx,yy=x+math.cos(a)*q*.6,y+math.sin(a)*q*.6;e.ellipse((xx-k,yy-k*.9,xx+k,yy+k*.9),fill=int(r.uniform(70,170)))
    B=B.filter(ImageFilter.GaussianBlur(5));e=ImageDraw.Draw(B)
    for i in range(7): x,y,q=X(r.uniform(-1.7,1.9))/4,Y(r.uniform(.6,4.6))/4,r.uniform(8,14);e.ellipse((x-q,y-q,x+q,y+q),outline=210,width=2)
    B=B.filter(ImageFilter.GaussianBlur(1.2)).resize((w,h),Image.BICUBIC)
    n=lambda k:np.asarray(Image.fromarray((g.random((int(k*4/3),k))*255).astype(np.uint8)).resize((w,h),Image.BICUBIC),np.float32)/255
    yy,xx=np.mgrid[MY1:MY0:h*1j,MX0:MX1:w*1j].astype(np.float32);C=np.exp(-((xx-.25*np.sin(yy*.9)-.1)/1.05)**2)*.50+(n(7)-.5)*.5+(n(23)-.5)*.40+(n(90)-.5)*.22+.30
    a=np.stack([np.asarray(A,np.float32)/255,np.asarray(B,np.float32)/255,np.clip(C,0,1)],2);return immagine("segni",a)
def rovere_prima(n="rov_prima",leviga=None):
    """vecchio rovere: vernice ingiallita a chiazze, legno grigio dove si cammina, graffi, macchie d'acqua, polvere"""
    m,t,b=nodi(n);g=grana(t);K=g["K"];gr,ma,us=maschera(t,g["P"],bpy.data.images.get("segni") or segni_img());us=K("ADD",us,K("ADD",K("MULTIPLY",K("SUBTRACT",g["a"],.5),.30),K("MULTIPLY",K("SUBTRACT",g["fib"],.5),.35)))
    us=K("MULTIPLY",K("SUBTRACT",us,.30),2.6,c=True)
    c=_mix(t,"MIX",us,tinte_l(t,g,(.215,.135,.070),(.085,.046,.022),.7),tinte_l(t,g,(.262,.235,.202),(.112,.098,.083),.6))
    c=_mix(t,"MULTIPLY",K("MULTIPLY",ma,.95),c,(.20,.17,.15));c=_mix(t,"MIX",K("MULTIPLY",gr,.55),c,(.42,.385,.335));po=rumore(t,2.4,5,.65,g["P"]).outputs[0];pv=K("MULTIPLY",K("SUBTRACT",po,.42),1.1,c=True);c=_mix(t,"MIX",K("MULTIPLY",pv,.55),c,(.33,.315,.29))
    r=K("ADD",K("MULTIPLY_ADD",us,.34,.36),K("ADD",K("MULTIPLY",gr,.25),K("MULTIPLY",pv,.3)),c=True);ex=K("ADD",K("MULTIPLY",gr,-3.),K("MULTIPLY",us,K("MULTIPLY",g["fib"],-2.)))
    if leviga:
        x=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g["P"],x.inputs[0]);no=K("MULTIPLY",K("SUBTRACT",rumore(t,22,3,.6,g["P"]).outputs[0],.5),.05);xx=K("ADD",x.outputs[0],no);yy=K("ADD",x.outputs[1],K("MULTIPLY",no,1.5));k=0.
        for a0,a1,b0,b1 in leviga: q=K("MULTIPLY",K("MULTIPLY",K("MULTIPLY",K("SUBTRACT",xx,a0),70.,c=True),K("MULTIPLY",K("SUBTRACT",a1,xx),70.,c=True)),K("MULTIPLY",K("MULTIPLY",K("SUBTRACT",yy,b0),70.,c=True),K("MULTIPLY",K("SUBTRACT",b1,yy),70.,c=True)));k=K("MAXIMUM",k,q)
        k=K("MULTIPLY",k,K("SUBTRACT",1.,K("MULTIPLY",ma,.35)));c=_mix(t,"MIX",k,c,tinte_l(t,g,(.62,.455,.290),(.40,.265,.150),.35));r=K("MULTIPLY_ADD",K("SUBTRACT",.62,r),k,r)
        sg=K("SINE",K("MULTIPLY",x.outputs[0],1500.));ex=K("ADD",K("MULTIPLY",ex,K("SUBTRACT",1.,k)),K("MULTIPLY",K("MULTIPLY",sg,k),.25))
    t.links.new(c,b.inputs["Base Color"]);t.links.new(r,b.inputs["Roughness"]);rilievo(t,b,g,.75,ex);return m
def rovere_olio(n="rov_olio",bordo=None):
    """mezzo grezzo e mezzo oliato: il confine e' quello della passata di pennello"""
    m,t,b=nodi(n);g=grana(t);K=g["K"];x=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g["P"],x.inputs[0]);no=K("ADD",K("MULTIPLY",K("SUBTRACT",rumore(t,30,3,.6,g["P"]).outputs[0],.5),.045),K("MULTIPLY",K("SUBTRACT",g["fib"],.5),.030))
    d=K("ADD",bordo(K,x.outputs),no);k=K("MULTIPLY",d,160.,c=True);al=K("SUBTRACT",1.,K("MULTIPLY",K("ABSOLUTE",K("ADD",d,.004)),130.),c=True)
    c=_mix(t,"MIX",k,tinte_l(t,g,(.50,.365,.235),(.255,.165,.095),.4),tinte_l(t,g,(.345,.178,.068),(.115,.045,.014),.5));t.links.new(c,b.inputs["Base Color"]);t.links.new(K("MULTIPLY_ADD",k,-.40,.66),b.inputs["Roughness"]);t.links.new(K("MULTIPLY",k,.85),b.inputs["Coat Weight"])
    t.links.new(K("MULTIPLY_ADD",rumore(t,60,2,.5,g["P"]).outputs[0],.10,.02),b.inputs["Coat Roughness"]);rilievo(t,b,g,.55);bu=nd(t,"ShaderNodeBump",Strength=.25,Distance=.0008);t.links.new(K("ADD",rumore(t,45,2,.5,g["P"]).outputs[0],al),bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Coat Normal"]);return m
# ================================================================ listelli
def posti(x0,x1,y0,y1):
    """(chiave, centro, angolo) di ogni listello della spina italiana"""
    O=[];cx,cy=(x0+x1)/2,(y0+y1)/2;R=max(x1-x0,y1-y0)*.75+L;s2=math.sqrt(.5)
    for i in range(-int(R/W)-2,int(R/W)+2):
        for m in range(-int(R/L)-3,int(R/L)+3):
            for k,(a,b,c,d) in enumerate(((i*W+2*L*m,i*W+2*L*m+L,i*W,i*W+W),(i*W-W+2*L*m,i*W+2*L*m,i*W,i*W+L))):
                x,y=(a+b)/2,(c+d)/2;x,y=cx+(x-y)*s2,cy+(x+y)*s2
                if x0-L*.45<x<x1+L*.45 and y0-L*.45<y<y1+L*.45: O.append(((i,m,k),x,y,math.pi/4+k*math.pi/2))
    return O
def rndcol(o,RN):
    at=o.data.color_attributes.new("rnd","FLOAT_COLOR","CORNER");a=np.ones((len(RN),4),np.float32);a[:,:3]=RN;at.data.foreach_set("color",a.ravel());return o
def doghe(n,P,m,fuga=.0007,smusso=.0011,seme=1,pende=.00016,alto=.014):
    """tutti i listelli in un oggetto: faccia, smussi, fianchi; ognuno col suo pezzo di tronco e la sua pendenza impercettibile. P=[(chiave,x,y,ang[,z,rx,ry])]"""
    Vv=[];Ff=[];UV=[];RN=[];r=random.Random(seme);S=((-1,-1),(1,-1),(1,1),(-1,1))
    for p_ in P:
        k,x,y,a=p_[:4];z,rx,ry=p_[4:] if len(p_)>4 else(0,0,0);q=random.Random(hash(k)&0xffffff);rn=(q.random(),q.random(),q.random());f=fuga*(1+r.random()*1.6);l,w=L/2-f/2,W/2-f/2;R=Euler((rx,ry,a)).to_matrix();c=Vector((x,y,z));b=len(Vv)
        e=[r.uniform(-1,1)*pende for _ in range(4)];dz=r.uniform(-.6,.6)*pende;fl=1 if q.random()<.5 else -1
        for h_,g in((0,smusso),(-smusso,0),(-alto,0)):
            for j,(su,sv) in enumerate(S): Vv.append(tuple(R@Vector((su*(l-g),sv*(w-g),h_+(e[j]+dz if h_>-.005 else 0)))+c))
        U=lambda j,g,o=0:(fl*S[j][0]*(l-g),S[j][1]*(w-g)+S[j][1]*(0 if o<2 else .012))
        def add(f_,u_): Ff.append(tuple(b+i for i in f_));UV.extend(u_);RN.extend([rn]*len(f_))
        add((0,1,2,3),[U(j,smusso) for j in range(4)])
        for o in(0,1):
            for j in range(4): i=(j+1)%4;add((o*4+4+j,o*4+4+i,o*4+i,o*4+j),[U(j,0,o+1),U(i,0,o+1),U(i,0 if o else smusso,o),U(j,0 if o else smusso,o)])
    return rndcol(mesh(n,Vv,Ff,m,uv=UV),RN)
# ================================================================ stanza
def muro_vecchio(n,col=(.53,.49,.41)):
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];K=lambda op,*a,c=False:_mat(t,op,*a,cl_=c)
    a=rumore(t,.9,6,.62,P).outputs[0];f=rumore(t,7,6,.6,P).outputs[0];mp=nd(t,"ShaderNodeMapping",Scale=(5,5,.45));t.links.new(P,mp.inputs[0]);co=rumore(t,1.4,4,.6,mp.outputs[0]).outputs[0]
    c=rampa(t,a,[(.32,tuple(q*.72 for q in col)),(.66,col)]).outputs[0];c=_mix(t,"MULTIPLY",.55,c,rampa(t,co,[(.36,(.62,.55,.45)),(.6,(1.,1.,1.))]).outputs[0])
    s=K("MULTIPLY",K("SUBTRACT",K("ADD",K("MULTIPLY",a,.6),K("MULTIPLY",f,.4)),.575),38.,c=True);c=_mix(t,"MIX",s,c,(.60,.585,.55));t.links.new(c,b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.86
    bu=nd(t,"ShaderNodeBump",Strength=.55,Distance=.004);t.links.new(K("ADD",K("MULTIPLY",s,-1.),K("MULTIPLY",rumore(t,60,3,.6,P).outputs[0],.25)),bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def smalto_vecchio(n):
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];a=rumore(t,3.5,6,.65,P).outputs[0];f=rumore(t,26,5,.7,P).outputs[0];K=lambda op,*a,c=False:_mat(t,op,*a,cl_=c)
    s=K("MULTIPLY",K("SUBTRACT",K("ADD",K("MULTIPLY",a,.45),K("MULTIPLY",f,.55)),.60),45.,c=True);t.links.new(_mix(t,"MIX",s,rampa(t,a,[(.3,(.36,.33,.27)),(.7,(.56,.53,.46))]).outputs[0],(.17,.115,.07)),b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.55
    bu=nd(t,"ShaderNodeBump",Strength=.6,Distance=.0015);t.links.new(s,bu.inputs["Height"]);bu.invert=True;t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def massetto(n,colla=False):
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeNewGeometry").outputs["Position"];a=rumore(t,5,6,.65,P).outputs[0];f=rumore(t,160,3,.7,P).outputs[0];c=rampa(t,a,[(.3,(.15,.14,.125)),(.7,(.30,.285,.26))]).outputs[0]
    if colla: c=_mix(t,"MIX",rampa(t,rumore(t,11,4,.6,P).outputs[0],[(.47,0.),(.53,1.)]).outputs[0],c,(.045,.034,.026))
    t.links.new(c,b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.9;bu=nd(t,"ShaderNodeBump",Strength=.6,Distance=.002);t.links.new(f,bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def stanza_(dopo):
    if dopo: mu=intonaco("muro_d",(.66,.60,.515),1.6,.82,.10,.05);sm_=intonaco("smalto_d",(.70,.645,.565),1.2,.42,.02,.03);so=intonaco("soff_d",(.80,.77,.72),1.,.9,.05,.03)
    else: mu=muro_vecchio("muro_p");sm_=smalto_vecchio("smalto_p");so=muro_vecchio("soff_p",(.58,.55,.49))
    B=Costr("guscio");sp=.42;b=lambda x0,x1,y0,y1,z0,z1,m:B.box(((x0+x1)/2,(y0+y1)/2,(z0+z1)/2),(x1-x0,y1-y0,z1-z0),m)
    b(X0-.2,X0,Y0,Y1+sp,0,H,mu);b(X1,X1+.2,Y0,Y1+sp,0,H,mu);b(X0-.2,X1+.2,Y0-.2,Y0,0,H,mu);b(X0-.2,X1+.2,Y0-.2,Y1+sp,H,H+.2,so)
    xs=[X0,*[q for k in PORTE for q in k],X1]
    for i in range(0,6,2): b(xs[i],xs[i+1],Y1,Y1+sp,0,H,mu)
    for a,c in PORTE: b(a,c,Y1,Y1+sp,HP,H,mu)
    B.fine()
    # cornici del soffitto, zoccolo alto, riquadri
    C=Costr("cornici")
    for k,(d,h0,h1) in enumerate(((.035,2.86,2.90),(.06,2.98,3.03),(.10,3.03,3.075),(.16,3.075,3.12))):
        for q in((X0,X0+d,Y0,Y1),(X1-d,X1,Y0,Y1),(X0,X1,Y1-d,Y1)): e=.0015*(q[1]-q[0]>1);C.box(((q[0]+q[1])/2,(q[2]+q[3])/2,(h0+h1)/2-e),(q[1]-q[0],q[3]-q[2],h1-h0),so if k else sm_)
    def zoc(x0,x1,y0,y1,nx,ny):
        for d,z0,z1 in((.022,0,.15),(.014,.15,.172),(.030,0,.022)): C.box(((x0+x1)/2+nx*d/2,(y0+y1)/2+ny*d/2,(z0+z1)/2),(abs(x1-x0)+abs(nx)*d,abs(y1-y0)+abs(ny)*d,z1-z0),sm_)
    CY0,CY1=2.55,4.15      # camino sulla sinistra
    zoc(X0,X0,Y0,CY0,1,0);zoc(X0,X0,CY1,Y1,1,0);zoc(X1,X1,Y0,Y1,-1,0)
    for a,c in((X0,PORTE[0][0]-.12),(PORTE[0][1]+.12,PORTE[1][0]-.12),(PORTE[1][1]+.12,X1)): zoc(a,c,Y1,Y1,0,-1)
    def riq(asse,q,a0,a1,z0,z1,v):          # listello a cornice: due passi
        for g,s,o in((.036,.020,0),(.014,.030,.011)):
            for z in(z0+o+g/2,z1-o-g/2): c=(q+v*s/2,(a0+a1)/2,z) if asse=="x" else((a0+a1)/2,q+v*s/2,z);C.box(c,(s+.003,a1-a0-2*o,g) if asse=="x" else(a1-a0-2*o,s+.003,g),sm_)
            for w in(a0+o+g/2,a1-o-g/2): c=(q+v*s/2,w,(z0+z1)/2) if asse=="x" else(w,q+v*s/2,(z0+z1)/2);C.box(c,(s,g,z1-z0-2*o) if asse=="x" else(g,s,z1-z0-2*o),sm_)
    Yr=[Y0+.15,.35,1.45,2.42]
    for a,c in zip(Yr,Yr[1:]): riq("x",X0,a+.07,c-.05,.30,.86,1);riq("x",X0,a+.07,c-.05,1.06,2.70,1)
    riq("x",X0,4.32,5.86,.30,.86,1);riq("x",X0,4.32,5.86,1.06,2.70,1)
    Yr=[Y0+.15,.55,2.05,3.75,5.88]
    for a,c in zip(Yr,Yr[1:]): riq("x",X1,a+.06,c-.06,.30,.86,-1);riq("x",X1,a+.06,c-.06,1.06,2.70,-1)
    c0,c1=PORTE[0][1]+.19,PORTE[1][0]-.19;riq("y",Y1,c0,c1,.30,.86,-1);riq("y",Y1,c0,c1,1.06,2.70,-1)
    for q in((X0,X0+.028,Y0,CY0),(X0,X0+.028,CY1,Y1),(X1-.028,X1,Y0,Y1)): C.box(((q[0]+q[1])/2,(q[2]+q[3])/2,.96),(q[1]-q[0],q[3]-q[2],.045),sm_)
    for a,c in PORTE:      # mostre delle portefinestre
        for d,w in((.030,.115),(.044,.045)):
            for x in(a-w/2 if w>.1 else a-.115+w/2,c+w/2 if w>.1 else c+.115-w/2): C.box((x,Y1-d/2,(HP+.1)/2),(w,d,HP+.1),sm_)
            C.box(((a+c)/2,Y1-d/2-.001,HP+(w/2 if w>.1 else .115-w/2)),(c-a+.23,d+.003,w-.002),sm_)
        for x in(a+.006,c-.006): C.box((x,Y1+.14,HP/2),(.012,.28,HP),sm_)
        C.box(((a+c)/2,Y1+.14,HP-.006),(c-a,.28,.012),sm_)
    C.fine()
    vt=vetro("vetro_f",(.97,.99,.98),.02);ot=mat("ottone",(.62,.42,.17),.24 if dopo else .5,1)
    for i,(a,c) in enumerate(PORTE):
        w=c-a;telaio(f"pf{i}",a+.012,w-.024,.02,HP-.03,Y1+.30,sm_,vt);B=Costr(f"pfb{i}");B.box(((a+c)/2,Y1+.30,.28),(w-.05,.045,.48),sm_);B.fine()
        x=(a+c)/2;tubo("man",[(x+.02,Y1+.262,1.08),(x+.02,Y1+.225,1.08),(x+.125,Y1+.222,1.078)],.0085,ot);box("rosetta",(x+.02,Y1+.266,1.06),(.034,.007,.16),ot,.003)
        tubo("cremonese",[(x-.012,Y1+.262,.35),(x-.012,Y1+.262,2.35)],.006,ot)
        box("soglia",((a+c)/2,Y1+.21,-.002),(w,.46,.03),marmo(f"sogl{i}",(.52,.49,.45) if dopo else(.33,.31,.28),(.25,.22,.2),2.5,.25 if dopo else .6),.004)
    # camino di marmo
    mm=marmo("marmo_c",(.70,.67,.63),(.30,.27,.26),1.7,.16,.75) if dopo else marmo("marmo_c",(.40,.375,.335),(.17,.15,.14),1.7,.5,.9,.6);cy=(CY0+CY1)/2
    for k in(-1,1): box("cam",(X0+.10,cy+k*.64,.52),(.20,.20,1.04),mm,.006);box("cam",(X0+.205,cy+k*.64,.52),(.02,.13,.70),mm,.004);box("cam",(X0+.12,cy+k*.64,.06),(.25,.23,.12),mm,.006)
    box("cam",(X0+.10,cy,.90),(.19,1.10,.28),mm,.006);box("cam",(X0+.145,cy,1.075),(.30,1.62,.05),mm,.010);box("cam",(X0+.12,cy,1.04),(.245,1.52,.03),mm,.006)
    ner=mat("fuliggine",(.012,.011,.010),.9);box("bocca",(X0+.012,cy,.40),(.02,1.08,.76),ner);box("focolare",(X0+.24,cy,.004),(.52,1.62,.014),marmo("foc",(.13,.13,.135),(.35,.34,.33),2.2,.2 if dopo else .7),.003);gh=mat("ghisa",(.02,.02,.021),.55,.6)
    for z in(.10,.72): box("telaio_c",(X0+.03,cy,z),(.03,1.08,.035),gh,.004)
    for k in range(-1,2): box("telaio_c",(X0+.03,cy+k*.53,.40),(.03,.03,.64),gh,.004)
    tornio("rosone",[(0,-.055),(.05,-.055),(.10,-.035),(.17,-.045),(.24,-.028),(.30,-.032),(.34,0)],so,72,(.05,3.7,H))
    return dict(mu=mu,sm=sm_,ot=ot,cy=cy,mm=mm)
def telaio(n,x0,w,z0,h,y,m,v,g=.075):
    """due ante con tre traversini: montanti e traversi di spessore diverso, niente facce alla pari"""
    B=Costr(n)
    for k in(0,1,2): B.box((x0+min(max(k*w/2,g/2),w-g/2),y,z0+h/2),(g*(1 if k!=1 else 1.35),.062,h),m)
    B.box((x0+w/2,y-.004,z0+h/2),(.022,.070,h-.02),m)
    for z in(g/2,h-g/2): B.box((x0+w/2,y,z0+z),(w-.004,.056,g),m)
    for k in(1,2,3): B.box((x0+w/2,y,z0+h*k/4),(w-.004,.040,.034),m)
    B.fine();q=mesh(n+"_v",[(x0,y,z0),(x0+w,y,z0),(x0+w,y,z0+h),(x0,y,z0+h)],[(0,1,2,3)],v);q.visible_shadow=False
def fuori(dopo):
    """balcone, ringhiera, fronde"""
    pi=mat("balc",(.30,.28,.25),.85);fe=mat("ferro",(.018,.018,.018),.5,.5);box("balcone",(0,7.15,-.10),(6.4,1.45,.14),pi);B=Costr("ringhiera")
    for z in(.10,.98): B.box((0,7.72,z),(6.4,.035,.018),fe)
    for i in range(52): B.box((-3.1+i*.12,7.72,.54),(.014,.014,.88),fe)
    B.fine();g=np.random.default_rng(3);C=[]
    for c,q,n in(((-3.4,12.5,.6),(1.5,1.1,1.25),60),((3.9,13.5,1.0),(1.35,1.2,1.35),60),((.3,17,-.4),(3.6,1.3,.8),80)):      # chiome a ciuffi, piene
        k=g.normal(0,1,(n,3));k/=np.linalg.norm(k,axis=1,keepdims=True);k=k*g.random((n,1))**.4*np.array(q)*1.25+np.array(c);C.append((k[:,None]+g.normal(0,1,(n,260,3))*np.array((.27,.27,.17))).reshape(-1,3))
    C=np.concatenate(C);fogl("fronde",C,g.normal(0,1,C.shape)+np.array([0,0,-.3]),.115,foglia_m("fronda",(.040,.060,.022),(.105,.135,.050),.42) if dopo else foglia_m("fronda",(.050,.062,.040),(.115,.130,.085),.30),3,.6)
def camera_():
    cam=bpy.data.objects.get("ripresa") or link(bpy.data.objects.new("ripresa",bpy.data.cameras.new("cam")));bpy.context.scene.camera=cam;cam.data.clip_start=.02;return cam
def telecamera(l=False):
    cam=camera_()
    if l: mira(cam,(.42,-.72,1.30),(.02,3.4,.70),25.5,5.6,(0,2.6,0))
    else: mira(cam,(.42,-.72,1.30),(.10,3.4,.56),26.5,5.6,(0,2.6,0))
# ================================================================ arredi del dopo
def guscio(n,R,sp,z0,h,a0,a1,m,Na=56,Nj=28,basso=.0):
    V=[];F=[]
    for i in range(Na+1):
        s=i/Na;a=a0+(a1-a0)*s;k=max(.02,(1-abs(2*s-1)**14))**.5;hh=h*(1-basso*abs(2*s-1)**2.2)
        for j in range(Nj):
            q=2*PI*j/Nj;x=math.copysign(abs(math.cos(q))**.55,math.cos(q));y=math.copysign(abs(math.sin(q))**.45,math.sin(q));r=R+x*sp/2*k;V.append((r*math.cos(a),r*math.sin(a),z0+hh/2+y*hh/2*(.9+.1*k)))
    for i in range(Na):
        for j in range(Nj): p_=(j+1)%Nj;F.append((i*Nj+j,i*Nj+p_,(i+1)*Nj+p_,(i+1)*Nj+j)[::-1])
    F+=[tuple(range(Nj)),tuple(Na*Nj+j for j in range(Nj))[::-1]];return mesh(n,V,F,m,liscio=True)
def boucle(n,col):
    m,t,b=nodi(n);P=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];w=rumore(t,60,2,.6,P);v=nd(t,"ShaderNodeTexVoronoi",Scale=115.);vm=t.nodes.new("ShaderNodeVectorMath");vm.operation="MULTIPLY_ADD";t.links.new(w.outputs[1],vm.inputs[0]);vm.inputs[1].default_value=(.02,)*3;t.links.new(P,vm.inputs[2]);t.links.new(vm.outputs[0],v.inputs["Vector"])
    t.links.new(rampa(t,v.outputs[0],[(.1,col),(.75,tuple(c*.55 for c in col))]).outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.95;b.inputs["Sheen Weight"].default_value=.35;b.inputs["Specular IOR Level"].default_value=.15;bu=nd(t,"ShaderNodeBump",Strength=.9,Distance=.006);bu.invert=True;t.links.new(v.outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"]);return m
def ulivo(c,h,seme=5):
    r=random.Random(seme);x,y,z=c;tr=mat("tronco",(.17,.125,.085),.9);tornio("vaso",[(0,0),(.15,0),(.175,.02),(.215,.20),(.225,.34),(.215,.385),(.195,.385),(.19,.33),(0,.33)],intonaco("terracotta",(.50,.42,.34),6,.85,.4,.15),56,(x,y,z))
    a=[(x,y,z+.3),(x+.04,y+.02,z+h*.35),(x-.02,y-.03,z+h*.52),(x+.02,y,z+h*.66)];tubo("tronco",curva(a,20),.017,tr);C=[];D=[]
    for i in range(20):
        q=i*2.4;b=Vector(a[1+i%3]);e=Vector((x+.26*h*math.cos(q)*r.uniform(.5,1.05),y+.26*h*math.sin(q)*r.uniform(.5,1.05),z+h*r.uniform(.58,1.)));mm=b.lerp(e,.5)+Vector((0,0,.07));P=curva([tuple(b),tuple(mm),tuple(e)],16);tubo("ramo",P,.0045,tr);d=(e-mm).normalized()
        for k in range(75): p_=Vector(P[r.randint(5,15)]);C.append(tuple(p_+Vector([r.gauss(0,.028) for _ in range(3)])));D.append(tuple(d*.7+Vector([r.gauss(0,.6) for _ in range(3)])))
    fogl("chioma",np.array(C),np.array(D),.062,foglia_m("fol_ul",(.075,.10,.050),(.17,.20,.115),.25),seme,.26)
def arredi(S,G):
    ot,cy=G["ot"],G["cy"];li=lino_tenda("lino",(.80,.73,.62),.42);nc=legno("noce_a","Wood066",1.,(.40,.29,.21),r=.32);bo=boucle("boucle",(.74,.68,.58));cam=mat("cammello",(.36,.20,.095),.8)
    for i,(a,c) in enumerate(PORTE):      # tende di lino e bastoni
        tubo("bastone",[(a-.34,Y1-.13,2.83),(c+.34,Y1-.13,2.83)],.012,ot);[sfera("pomo",(x,Y1-.13,2.83),.026,ot,24) for x in(a-.35,c+.35)]
        tenda(f"td{i}a",.46,2.82,li,7,.040,(a-.06,Y1-.13,.006),PI/2,i);tenda(f"td{i}b",.46,2.82,li,7,.040,(c+.06,Y1-.13,.006),PI/2,i+3)
    P=vuoto("polt",(1.36,3.62,0),(0,0,math.radians(214)))      # poltrona avvolgente
    for o in(guscio("schienale",.37,.155,.10,.62,math.radians(68),math.radians(292),bo,basso=.30),tornio("seduta",[(0,.16),(.30,.16),(.345,.20),(.36,.27),(.355,.36),(.32,.415),(.24,.437),(0,.445)],bo,72),tornio("zoccolo_p",[(0,.0),(.27,.0),(.27,.12),(0,.12)],nc,64)): figlio(o,P)
    figlio(cuscino("cusc",(-.17,.05,.60),.44,.42,.15,(0,math.radians(-68),.1),tela("tela_c",(.33,.17,.085),500,.9,.4)),P)
    x,y=.64,4.18;tornio("tav",[(0,.0),(.15,.0),(.155,.012),(.03,.03),(.022,.06),(.022,.46),(.05,.485),(.225,.49),(.23,.497),(.23,.507),(.225,.512),(0,.512)],nc,72,(x,y,0))
    box("lib1",(x-.05,y+.03,.525),(.20,.145,.024),mat("lb1",(.55,.50,.42),.7),.002,rz=.3);box("lib2",(x-.045,y+.03,.546),(.18,.13,.018),cam,.002,rz=.12);tornio("tazza",[(0,.003),(.022,.003),(.034,.02),(.039,.062),(.036,.062),(.031,.022),(0,.012)],mat("cer",(.72,.69,.63),.25,0,.4),40,(x+.10,y-.08,.512))
    # lampada da terra
    x,y=1.86,4.62;tornio("lb",[(0,0),(.145,0),(.15,.01),(.14,.022),(.012,.026),(.011,.03)],ot,64,(x,y,0));tubo("ls",[(x,y,.02),(x,y,1.50)],.010,ot);pa=bpy.data.materials.new("para");pa.use_nodes=True;t=pa.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=nd(t,"ShaderNodeEmission",Strength=1.9);e.inputs[0].default_value=(1,.66,.36,1);d=t.nodes.new("ShaderNodeBsdfDiffuse");d.inputs[0].default_value=(.72,.63,.5,1);ad=t.nodes.new("ShaderNodeAddShader");t.links.new(e.outputs[0],ad.inputs[0]);t.links.new(d.outputs[0],ad.inputs[1]);t.links.new(ad.outputs[0],o.inputs[0])
    tornio("paralume",[(.215,1.36),(.165,1.66)],pa,64,(x,y,0));luce("l_lamp","POINT",(x,y,1.5),16,(1,.66,.36),.06)
    # camino vestito: specchio ad arco, vaso con rami, candele
    R=.42;z0,z1=1.13,1.98;pts=[(-R,z0),(R,z0)]+[(R*math.cos(a),z1+R*math.sin(a)) for a in np.linspace(0,PI,40)];mesh("specchio",[(X0+.035,cy+p_[0],p_[1]) for p_ in pts],[tuple(range(len(pts)))],mat("spec",(.88,.88,.87),.02,1));tubo("spec_c",[(X0+.036,cy+p_[0],p_[1]) for p_ in pts],.013,ot,chiuso=True)
    x,y=X0+.17,cy+.52;tornio("vaso_r",[(0,1.10),(.045,1.10),(.082,1.15),(.085,1.21),(.05,1.29),(.028,1.33),(.034,1.36),(.026,1.36),(.02,1.32),(0,1.2)],intonaco("gres",(.17,.15,.135),20,.6,.3,.25),48,(x,y,0));g=np.random.default_rng(8);C=[];D=[];rm=mat("rametto",(.16,.09,.05),.8)
    for i in range(7):
        a=i*2.4;e=(x+.10+.12*math.cos(a),y+.30*math.sin(a),1.72+.16*math.sin(i*1.9));P_=curva([(x,y,1.33),((x+e[0])/2,(y+e[1])/2-.02,1.55),e],22);tubo("rm",P_,.0022,rm)
        for k in range(5,22): C+=[P_[k]]*2;D+=[tuple(g.normal(0,1,3)+np.array([0,0,.4])) for _ in range(2)]
    fogl("eucal",np.array(C),np.array(D),.050,foglia_m("fol_e",(.20,.115,.050),(.34,.20,.09),.3),2,.75)
    ce=mat("cera",(.78,.73,.63),.45)
    for dy,h in((-.60,.20),(-.51,.14),(-.42,.09)): cil("cand",(X0+.16,cy+dy,1.10+h/2),.034,h,ce,36);tubo("stop",[(X0+.16,cy+dy,1.10+h),(X0+.161,cy+dy+.002,1.112+h)],.0013,mat("stopp",(.02,.02,.02),.9))
    ulivo((-2.14,5.32,0),1.95)
    q=AC.quadro("arte",(X1-.10,1.42,.70),1.0,1.34,(.60,.50,.38),(.30,.17,.09),nc,PI,seme=4);q.rotation_euler=(0,-.075,PI)
    gl=emis("globo",(1,.80,.58),1.25);sfera("globo",(.05,3.7,2.36),.20,gl,64).visible_shadow=False;tubo("filo",[(.05,3.7,2.55),(.05,3.7,3.07)],.003,mat("filo_n",(.02,.02,.02),.5));luce("l_glo","POINT",(.05,3.7,2.36),14,(1,.78,.55),.23)
def rovine(S,pv):
    """prima: lampadina nuda, listelli staccati, leverino, calcinacci"""
    ne=mat("filo_n",(.02,.02,.02),.6);tubo("filo",curva([(.05,3.7,3.07),(.055,3.7,2.7),(.04,3.71,2.42)],14),.003,ne);cil("porta_l",(.04,3.71,2.40),.018,.05,ne,20);sfera("lampadina",(.04,3.71,2.345),.031,vetro("vl",(.9,.9,.88),.15),24)
    r=random.Random(5);C=[((900+i,0,0),*q) for i,q in enumerate(((-1.02,1.92,.5,.0145,0,.0),(-.86,2.13,1.35,.0295,.0,.012),(-1.22,2.40,2.2,.0145,0,0),(1.28,2.62,.25,.0145,0,0),(1.40,3.05,1.9,.0145,0,0),(-1.60,1.45,-.35,.0145,0,0)))];doghe("staccati",C,pv,seme=9)
    fe=mat("leva",(.03,.045,.06),.45,.8);tubo("leverino",curva([(-.52,2.02,.012),(-.36,2.22,.012),(-.20,2.42,.012),(-.13,2.50,.022),(-.125,2.50,.06)],24),.0095,fe)
    ca=mat("calcin",(.52,.50,.46),.95);B=Costr("calcinacci")
    for i in range(420):
        if r.random()<.6: x,y=X0+.03+abs(r.gauss(0,.18)),r.uniform(-.5,5.9)
        elif r.random()<.5: x,y=X1-.03-abs(r.gauss(0,.18)),r.uniform(-.5,5.9)
        else: x,y=r.gauss(-.6,.7),r.gauss(2.3,.6)
        s=abs(r.gauss(0,.006))+.002;B.box((x,y,s*.35),(s*r.uniform(.7,1.6),s,s*.8),ca,r.random()*6)
    B.fine()
def scalda(S,c):
    """il cielo vira al caldo: niente riflessi viola sul legno"""
    t=S.world.node_tree;b=t.nodes["Background"];q=b.inputs[0].links[0].from_socket;t.links.new(_mix(t,"MULTIPLY",1.,q,c),b.inputs[0])
MANCANO=((-.55,2.12),(-.36,2.30),(-.62,2.45),(-.30,2.05),(-.48,2.62),(1.52,2.75),(1.38,2.55),(-1.45,3.55))
def scena(dopo,leviga=None):
    S=reset();G=stanza_(dopo);fuori(dopo);T=posti(X0,X1,Y0,Y1+.05);sot=[(X0,Y0,-.0135),(X1,Y0,-.0135),(X1,Y1+.4,-.0135),(X0,Y1+.4,-.0135)]
    if dopo: doghe("parquet",T,rovere_dopo(),.0006,.0011,1,.00016);mesh("sotto",sot,[(0,1,2,3)],mat("fondo",(.05,.03,.018),.9));arredi(S,G)
    else:
        pv=rovere_prima(leviga=leviga);via=set()
        if not leviga:
            for x,y in MANCANO: via.add(min(T,key=lambda q:(q[1]-x)**2+(q[2]-y)**2)[0])
        doghe("parquet",[q for q in T if q[0] not in via],pv,.0017,.0016,1,.0006);mesh("sotto",sot,[(0,1,2,3)],massetto("masset",True))
        if not leviga: rovine(S,pv)
    if dopo or leviga: cielo_hdr(S,A+"/hdri/park.exr",1.5 if dopo else 1.3,rz=1.2);scalda(S,(1,.86,.66) if dopo else(1,.94,.86));sole("sole",(.25,-.85,-.345) if dopo else(.36,-.80,-.345),9.5 if dopo else 6.5,(1,.70,.40) if dopo else(1,.80,.58),.9);kc=(1,.86,.68);ke=95
    else: cielo_hdr(S,None,2.1,(.70,.80,.92));kc=(.80,.90,1.);ke=105
    for i,(a,c) in enumerate(PORTE): l=luce(f"port{i}","AREA",((a+c)/2,Y1+.10,1.42),ke,kc,c-a-.1,2.4,((a+c)/2,Y1-3,.9));l.visible_camera=l.visible_glossy=False
    l=luce("schiarita","AREA",(0,Y0+.3,2.6),26 if dopo else 20,(1,.90,.78) if dopo else(.84,.90,1),3.6,1.2,(0,3.,.6));l.visible_camera=l.visible_glossy=False
    return S
# ================================================================ dettagli
def doga3d(n,m,c,rot,seme=0,lun=L,T=.015):
    """listello massello con maschio e femmina, smussi: estruso lungo X locale, faccia a z=0"""
    w=W/2;s=.0011;p_=[(-w+s,0),(w-s,0),(w,-s),(w,-.0055),(w-.0052,-.0055),(w-.0052,-.0097),(w,-.0097),(w,-T),(-w,-T),(-w,-.0095),(-w-.0046,-.0092),(-w-.0046,-.0060),(-w,-.0057),(-w,-s)];N=len(p_);l=lun/2;r=random.Random(seme);rn=(r.random(),r.random(),r.random());V=[];F=[];U=[]
    for x,k in((-l,0),(-l+s,1),(l-s,1),(l,0)): V+=[(x,a,b if k or b<-s else -s) for a,b in p_]
    d=[0]
    for i in range(N): a,b=p_[i],p_[(i+1)%N];d.append(d[-1]+math.hypot(a[0]-b[0],a[1]-b[1]))
    xs=(-l,-l+s,l-s,l)
    for i in range(3):
        for j in range(N): q=(j+1)%N;F.append((i*N+j,i*N+q,(i+1)*N+q,(i+1)*N+j)[::-1]);y0,y1=-w+s+d[j],-w+s+d[j+1];U.append([(xs[i],y0),(xs[i],y1),(xs[i+1],y1),(xs[i+1],y0)][::-1])
    F.append(tuple(range(N)));U.append([(b*.3,a) for a,b in p_]);F.append(tuple(3*N+j for j in range(N))[::-1]);U.append([(b*.3,a) for a,b in p_[::-1]])
    U=[q for u in U for q in u];o=rndcol(mesh(n,V,F,m,uv=U),[rn]*len(U));o.location=c;o.rotation_euler=rot;return o
def colla(x0,x1,y0,y1,z,m,passo=.0085,alt=.0042,seme=2):
    """adesivo steso con la spatola dentata: creste vere un po' irregolari"""
    nx,ny=int((x1-x0)/.006),int((y1-y0)/(passo/7));g=np.random.default_rng(seme);X,Y=np.meshgrid(np.linspace(x0,x1,nx),np.linspace(y0,y1,ny),indexing="ij");f=Y+.010*np.sin(X*7)+.0022*np.sin(X*41+Y*13);c=np.floor(f/passo);k=(.72+.28*np.sin(c*12.9+np.sin(X*23+c)*1.3));Z=z+alt*np.clip(np.sin(f/passo*2*np.pi)*.5+.5,0,1)**.8*k+g.normal(0,.00012,X.shape)
    V=np.stack([X,Y,Z],2).reshape(-1,3);i=np.arange(nx*ny).reshape(nx,ny);F=np.stack([i[:-1,:-1],i[1:,:-1],i[1:,1:],i[:-1,1:]],2).reshape(-1,4);return mesh("colla",V.tolist(),F.tolist(),m,liscio=True)
def det1():
    """il listello entra nell'incastro"""
    S=reset();m=rovere_dopo("rov_d1",.34);T=.015;mesh("mass",[(-2,-2,-T-.001),(2,-2,-T-.001),(2,2,-T-.001),(-2,2,-T-.001)],[(0,1,2,3)],massetto("ms"));n=0
    for i in range(-16,1):
        for k in(-1,0,1):
            for t_,(a,b,c,d) in enumerate(((i*W+2*L*k,i*W+2*L*k+L,i*W,i*W+W),(i*W-W+2*L*k,i*W+2*L*k,i*W,i*W+L))):
                if k==1 and i>-6: continue
                n+=1;r=random.Random(n);doga3d(f"dg{n}",m,((a+b)/2+r.uniform(-.0002,.0002),(c+d)/2,r.uniform(-.0001,.0001)),(0,0,PI/2 if t_ else PI),n*7+3)
    # quello in posa: scorre verso il maschio, un filo alto davanti
    R=vuoto("cerniera",(W+L/2,W+.0125,.0026),(math.radians(9.5),0,0));o=doga3d("in_posa",m,(0,W/2,0),(0,0,PI),78);o.parent=R
    ad_=mat("ades",(.50,.385,.25),.42,0,.25);colla(-.05,1.25,W+.002,1.0,-T-.0005,ad_);colla(L+.018,1.35,-.62,W,-T-.0005,ad_,seme=5)
    # attrezzi sfocati: mazzuolo, matita
    mg=mat("gomma_m",(.018,.018,.019),.6);le=legno("faggio","Wood066",.5,(1.05,.92,.72),r=.4);M=vuoto("mazz",(.02,-.02,.034),(0,0,.62));o=figlio(cil("testa",(0,0,0),.032,.105,mg,48),M);o.rotation_euler=(PI/2,0,0);b=o.modifiers.new("b","BEVEL");b.width=.004;b.segments=3;b.limit_method="ANGLE"
    figlio(tubo("manico",[(0,0,0),(-.16,0,-.006),(-.33,0,-.015)],.0125,le),M)
    for y_ in(-.022,.022): o=figlio(cil("cerchio_t",(0,y_,0),.0326,.004,mat("met_t",(.5,.5,.5),.3,1),48),M);o.rotation_euler=(PI/2,0,0)
    Q=vuoto("mat_",(.30,-.075,.0044),(0,0,-.35));figlio(tubo("mt",[(-.085,0,0),(.075,0,0)],.0042,mat("matita",(.55,.10,.035),.35,0,.5)),Q);c=cil("mp",(.084,0,0),.0040,.018,mat("legnom",(.60,.43,.26),.7),16,r2=.0008);c.rotation_euler=(0,PI/2,0);figlio(c,Q)
    r=random.Random(3);B=Costr("truc");tm=mat("trucioli",(.66,.47,.29),.8)
    for i in range(170): s=abs(r.gauss(0,.0011))+.0005;B.box((r.uniform(.05,.75),r.uniform(-.15,.085),s*.3),(s*r.uniform(1,3.5),s,s*.5),tm,r.random()*6)
    B.fine();cielo_hdr(S,A+"/hdri/apartment.exr",.55,rz=.6);luce("fin","AREA",(-1.5,.9,.95),58,(1,.84,.64),.9,1.1,(.4,.05,0));luce("fin2","AREA",(.5,-1.7,1.3),14,(.80,.89,1),1.2,.9,(.4,.05,0));sole("s1",(.80,-.42,-.38),3.4,(1,.74,.46),1.2)
    cam=camera_();cam.data.clip_start=.01;mira(cam,(W+L+.235,W+.215,.205),(W+L-.105,W+.012,.004),50,5.0,(W+L-.01,W+.012,.0));return S
def det2():
    """l'olio accende la venatura"""
    S=reset();fr_=lambda K,p_:K("ADD",K("MULTIPLY_ADD",p_[1],-.80,.012),K("MULTIPLY",p_[0],-.62));m=rovere_olio(bordo=fr_);doghe("tavole",[((700+i,j,2),j*L+(i%2)*.27-.1,i*W,0) for i in range(-6,14) for j in range(-2,3)],m,.0005,.0010,3,.00012);mesh("so",[(-2,-2,-.013),(2,-2,-.013),(2,2,-.013),(-2,2,-.013)],[(0,1,2,3)],mat("fondo",(.05,.03,.018),.9))
    # pennellessa: setole vere, ghiera, manico
    P=vuoto("penn",(-.012,.034,.0),(0,0,math.radians(222)));Q=figlio(vuoto("pq",(0,0,-.0095),(0,math.radians(-52),0)),P);r=random.Random(2);st=[mat(f"set{i}",c,.42) for i,c in enumerate(((.30,.17,.07),(.45,.29,.14),(.12,.065,.03)))]
    for k in range(3):
        c=bpy.data.curves.new("setole","CURVE");c.dimensions="3D";c.bevel_depth=.00017;c.bevel_resolution=0;c.materials.append(st[k])
        for i in range(850):
            y=r.uniform(-.033,.033);x=r.gauss(0,.0030);s=c.splines.new("POLY");s.points.add(4);e=r.uniform(-.0035,.0025);fl=r.gauss(0,.0022)
            for j,p_ in enumerate(s.points): u=j/4;p_.co=(x*(1-.35*(1-u))+(.013*(1-u)**2.2),y*(1+.10*(1-u))+fl*(1-u),(e if j==0 else 0)+u*.052,1);p_.radius=.55+.45*u
        figlio(link(bpy.data.objects.new("setole",c)),Q)
    figlio(solido("ghiera",.072,.034,.015,.004,.0015,mat("ghi",(.56,.55,.53),.27,1),asse="x",c=(-.0085,0,.070)),Q);le=legno("noce_p","Wood066",.35,(.52,.36,.26),r=.30,coat=.35);figlio(solido("manico",.060,.045,.013,.012,.006,le,asse="x",c=(-.0075,0,.108)),Q);figlio(solido("manico2",.028,.13,.013,.010,.006,le,asse="x",c=(-.0065,0,.185)),Q)
    cielo_hdr(S,A+"/hdri/apartment.exr",.45,rz=2.2);sole("s2",(.30,-.86,-.30),4.2,(1,.76,.48),1.);luce("f","AREA",(-.35,1.5,.62),20,(1,.88,.72),1.1,.8,(0,0,0));luce("f3","AREA",(1.2,-.3,.9),6,(.8,.9,1),.8,.8,(0,0,0))
    cam=camera_();cam.data.clip_start=.01;mira(cam,(-.045,-.36,.235),(.012,.040,.022),56,9.,(.0,.015,.0));return S
def det3():
    """la levigatrice toglie il grigio: dietro di lei legno nuovo"""
    S=scena(False,leviga=[(-2.1,-1.42,-3,9),(-1.43,-.72,-3,9),(-.735,-.03,-3,9),(-.045,.60,-3,1.93)]);xm,ym=.28,2.12
    ve=mat("verde_m",(.030,.070,.060),.34,.25,.6);gr=mat("grig_m",(.42,.42,.41),.38,.85);ne=mat("nero_m",(.016,.016,.017),.5);al=mat("allu_m",(.66,.66,.65),.26,1);go=mat("gom_m",(.02,.02,.021),.75);P=vuoto("lev",(xm,ym,0));f=lambda o:figlio(o,P)
    def cx(n,c,r,h,m,seg=48,b=0):
        o=f(cil(n,c,r,h,m,seg));o.rotation_euler=(0,PI/2,0)
        if b: k=o.modifiers.new("b","BEVEL");k.width=b;k.segments=4;k.limit_method="ANGLE"
        return o
    # muso avanti = +Y: carter del rullo, corpo, motore, fianco della cinghia, ruote, stegola, sacco
    cx("rullo_c",(0,.20,.135),.118,.40,ve,64,.012);f(solido("corpo",.36,.40,.17,.05,.02,ve,asse="z",c=(0,.02,.235)));f(solido("cofano",.27,.27,.12,.05,.03,gr,asse="z",c=(0,.0,.345)));cx("motore",(0,-.02,.41),.092,.27,gr,56)
    for i in range(11): cx("alette",(-.10+i*.020,-.02,.41),.101,.005,al,56)
    for x in(-.141,.141): cx("tappo_m",(x,-.02,.41),.080,.026,ne)
    f(solido("carter_f",.40,.235,.055,.10,.014,gr,asse="x",c=(.232,.10,.20)));[cx("vite",(.262,.10+a,.20+b),.008,.008,al,18) for a in(-.15,.15) for b in(-.06,.06)];f(box("gonna",(0,.21,.026),(.41,.25,.018),ne,.004))
    for x in(-.17,.17): cx("ruota",(x,-.20,.072),.072,.036,go,48,.008);cx("mozzo",(x,-.20,.072),.040,.040,gr,40);f(tubo("forc",[(x*.86,-.20,.072),(x*.80,-.10,.20)],.012,ne))
    f(tubo("asse",[(-.17,-.20,.072),(.17,-.20,.072)],.011,al));f(tubo("piantone",curva([(0,-.10,.28),(0,-.27,.50),(0,-.47,.86),(0,-.52,.97)],24),.019,al));f(tubo("mano",curva([(-.23,-.60,.985),(-.13,-.525,.985),(0,-.52,.985),(.13,-.525,.985),(.23,-.60,.985)],30),.014,al))
    for s in(-1,1): f(tubo("grip",[(s*.155,-.538,.985),(s*.235,-.606,.985)],.020,go))
    f(solido("quadretto",.10,.075,.045,.012,.006,ne,asse="z",c=(0,-.505,1.012)));f(box("interr",(0,-.505,1.038),(.022,.032,.010),mat("int_r",(.55,.03,.02),.3),.003))
    f(tubo("aspira",curva([(-.09,-.10,.30),(-.10,-.23,.42),(-.085,-.34,.60)],20),.030,ne));te=tela("tela_s",(.20,.185,.155),420,.92,.4,pieghe=.012);o=f(tornio("sacco",[(0,-.40),(.05,-.395),(.105,-.33),(.128,-.20),(.120,-.05),(.085,.10),(.045,.19),(.034,.22),(.034,.25)],te,64,(0,0,0)));o.location=(-.085,-.40,.60);o.rotation_euler=(math.radians(24),0,.4)
    tubo("cavo",curva([(xm+.02,ym-.51,.98),(xm+.16,ym-.58,.60),(xm+.24,ym-.78,.12),(xm+.45,ym-1.0,.009),(xm+.95,ym-.75,.009),(xm+1.2,ym-1.15,.009),(xm+.9,ym-1.7,.009),(xm+1.9,ym-2.2,.009)],120),.0065,mat("cavo",(.62,.16,.02),.45))
    r=random.Random(8);B=Costr("segatura");sg=mat("segat",(.70,.52,.33),.95)
    for i in range(4000):
        q=r.random()
        if q<.45: x,y=r.gauss(.625,.022),r.uniform(-1,2.35)
        elif q<.75: x,y=r.uniform(.05,.52),ym+.37+abs(r.gauss(0,.035))
        else: x,y=r.uniform(-1.4,1.),r.uniform(-.4,3.2)
        s=abs(r.gauss(0,.0016))+.0007;B.box((x,y,s*.4+(abs(r.gauss(0,.004)) if q<.75 else 0)),(s*r.uniform(1,2.4),s,s*.8),sg,r.random()*6)
    B.fine();cam=camera_();mira(cam,(-.98,.40,.84),(.20,2.02,.46),40,4.5,(.12,2.0,.2));return S
# ================================================================ resa
TL=140
def motore(S,w,h,sp):
    cicli(S,w,h,sp,6,False);c=S.cycles;c.max_bounces=5;c.diffuse_bounces=2;c.glossy_bounces=3;c.transparent_max_bounces=12;c.adaptive_threshold=.04;c.sample_clamp_indirect=5;c.blur_glossy=.8;c.time_limit=TL
def salva(im,f,kb,q=82):
    os.makedirs(os.path.dirname(f),exist_ok=True)
    while 1:
        im.save(f,quality=q,method=6)
        if os.path.getsize(f)<=kb*1000 or q<50: break
        q-=3
    print("FATTO",f,os.path.getsize(f)//1000,"KB q",q,flush=True)
def profondita(S,f,w,h,da=1.15,a=7.6):
    """distanza dal piano camera -> grigio (bianco vicino), scala a parallasse"""
    m=bpy.data.materials.new("zeta");m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");K=lambda op,*q,c=False:_mat(t,op,*q,cl_=c);z=t.nodes.new("ShaderNodeCameraData").outputs["View Z Depth"];v=K("POWER",K("DIVIDE",K("SUBTRACT",K("DIVIDE",1.,z),1/a),1/da-1/a,c=True),.62,c=True);t.links.new(v,e.inputs[0]);t.links.new(e.outputs[0],o.inputs[0]);S.view_layers[0].material_override=m
    LU=[q for q in S.objects if q.type=="LIGHT"]
    for l in LU: l.hide_render=True
    ds=S.camera.data.dof.use_dof;S.camera.data.dof.use_dof=False;motore(S,w,h,16);S.cycles.use_denoising=False;S.cycles.use_adaptive_sampling=False;S.render.filepath=f"/dev/shm/z_{os.getpid()}.exr";bpy.ops.render.render(write_still=True);im=bpy.data.images.load(S.render.filepath);im.colorspace_settings.name="Non-Color";q=np.empty(w*h*4,np.float32);im.pixels.foreach_get(q);bpy.data.images.remove(im);os.remove(S.render.filepath)
    q=np.clip(q.reshape(h,w,4)[::-1,:,0],0,1);salva(Image.fromarray((q*255+.5).astype(np.uint8)).filter(ImageFilter.GaussianBlur(.6)),f,60,88);S.view_layers[0].material_override=None;S.camera.data.dof.use_dof=ds
    for l in LU: l.hide_render=False
TONO=dict(prima=dict(esp=.32,sat=1.0,contr=1.08,bloom=.10,vign=.30),dopo=dict(esp=.08,sat=1.16,contr=1.13,bloom=.13,vign=.26),d1=dict(esp=.12,sat=1.15,contr=1.12),d2=dict(esp=-.1,sat=1.15,contr=1.12),d3=dict(esp=.35,sat=1.10,contr=1.12,bloom=.13))
def fai(lavori,k,sp,out):
    fatta=None;S=None
    for l in lavori:
        t0=time.time();b=l.replace("_l","");tipo="dopo" if b=="prof" else b;lar=l.endswith("_l")
        if fatta!=tipo: S=dict(prima=lambda:scena(False),dopo=lambda:scena(True),d1=det1,d2=det2,d3=det3)[tipo]();fatta=tipo;print("scena",tipo,round(time.time()-t0,1),"s",flush=True)
        if tipo in("prima","dopo"): telecamera(lar)
        if b=="prof": profondita(S,f"{out}/{l}.webp",*((960,600) if lar else(540,810)));continue
        w,h=((1800,1125) if lar else(1080,1620)) if tipo in("prima","dopo") else(1080,1350);motore(S,int(w*k),int(h*k),sp);im=fotogramma(S,None,**TONO[tipo]);salva(im,f"{out}/{l}.webp",230 if tipo in("prima","dopo") else 160,82);print(l,round(time.time()-t0),"s",flush=True)
if __name__=="__main__":
    k=dict(q.split("=") for q in sys.argv[2:]);fai(sys.argv[1].split(","),float(k.get("scala",.8)),int(k.get("sp",28)),k.get("out",N3+"/web/m/parquet"))
