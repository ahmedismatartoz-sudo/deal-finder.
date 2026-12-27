"""pulizie · grande vetrata sul giardino, pavimento a specchio.
Resa:     TEMPO=900 ./blender.sh $PWD/rip/pulizie.py resa prima dopo [prima_l dopo_l d1 d2 d3] [scala=1 sp=28]
Sviluppo: python3 rip/pulizie.py sviluppa prima dopo …   (npz lineari -> web/m/pulizie/*.webp, luce nella polvere calcolata dopo)"""
import sys,os,math,time,random
import numpy as np
Q=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));RESA=Q+"/resa";WEB=Q+"/web/m/pulizie"
FORM=dict(prima=(864,1296),dopo=(864,1296),prima_l=(1440,900),dopo_l=(1440,900),d1=(864,1080),d2=(864,1080),d3=(864,1080))
X0,X1,Y0,Y1,H=-4.,4.,-5.,3.,3.5;WX0,WX1,WZ0,WZ1=-2.9,3.1,.05,3.22;NP=4
VERSO=np.array([-.42,-.80,-.50]);VERSO/=np.linalg.norm(VERSO)
# ============================================================ sviluppo (senza Blender)
def sviluppa(nomi):
    from PIL import Image,ImageFilter
    os.makedirs(WEB,exist_ok=True)
    def giu(a):
        h,w=a.shape[:2];a=a[:h//2*2,:w//2*2];a=(a[::2,::2]+a[1::2,::2]+a[::2,1::2]+a[1::2,1::2])*.25;p=np.pad(a,((1,1),(1,1),(0,0)),"edge");return (p[:-2,1:-1]+2*p[1:-1,1:-1]+p[2:,1:-1]+p[1:-1,:-2]+2*p[1:-1,1:-1]+p[1:-1,2:])/8
    def su(a,h,w):
        y=np.clip((np.arange(h)+.5)*a.shape[0]/h-.5,0,a.shape[0]-1);x=np.clip((np.arange(w)+.5)*a.shape[1]/w-.5,0,a.shape[1]-1);y0=y.astype(int);x0=x.astype(int);y1=np.minimum(y0+1,a.shape[0]-1);x1=np.minimum(x0+1,a.shape[1]-1);fy=(y-y0)[:,None,None];fx=(x-x0)[None,:,None]
        return (a[y0][:,x0]*(1-fx)+a[y0][:,x1]*fx)*(1-fy)+(a[y1][:,x0]*(1-fx)+a[y1][:,x1]*fx)*fy
    def agx(c):
        M=np.array([[.842479062253094,.0784335999999992,.0792237451477643],[.0423282422610123,.878468636469772,.0791661274605434],[.0423756549057051,.0784336,.879142973793104]]);I=np.array([[1.19687900512017,-.0980208811401368,-.0990297440797205],[-.0528968517574562,1.15190312990417,-.0989611768448433],[-.0529716355144438,-.0980434501171241,1.15107367264116]])
        c=np.clip(c,1e-10,None)@M.T;c=np.clip((np.log2(np.maximum(c,1e-10))+12.47393)/16.5,0,1);x2=c*c;x4=x2*x2;return (15.5*x4*x2-40.14*x4*c+31.96*x4-6.868*x2*c+.4298*x2+.1191*c-.00232)@I.T
    def dentro(P):
        k=(P[...,1]-Y1)/VERSO[1];x=P[...,0]-VERSO[0]*k;z=P[...,2]-VERSO[2]*k;L=(WX1-WX0)/NP;u=((x-WX0)/L)%1;s=lambda v,a,b:np.clip((v-a)/(b-a),0,1)
        return s(x,WX0,WX0+.06)*s(WX1-x,0,.06)*s(z,WZ0,WZ0+.08)*s(WZ1-z,0,.08)*s(u,.02,.055)*s(1-u,.02,.055)*(P[...,1]<Y1)*(.55+.45*np.exp(-np.maximum(0,-k)*-.18*0-np.maximum(0,k)*.16))
    G=dict(prima=dict(esp=.12,sat=1.16,con=1.38,raggi=.027,col=(1,.90,.74),polvere=900,bloom=.12,velo=0,tinta=(1.02,1.,.93)),dopo=dict(esp=.10,sat=1.40,con=1.36,raggi=.007,col=(1,.93,.80),polvere=0,bloom=.10,velo=0,tinta=(1.035,1.,.955)),
           d1=dict(esp=-.10,sat=1.38,con=1.34,bloom=.07,tinta=(1.02,1.,.98)),d2=dict(esp=.0,sat=1.42,con=1.42,bloom=.07,tinta=(1.035,1.,.955)),d3=dict(esp=.2,sat=1.2,con=1.16,bloom=.10))
    for n in nomi:
        z=np.load(f"{RESA}/pulizie_{n}.npz");a=z["rgb"].astype(np.float32);D=z["z"].astype(np.float32);M=z["M"];fx_,cx,cy=z["K"];h,w=a.shape[:2];g=dict(esp=0,sat=1.2,con=1.12,raggi=0,col=(1,1,1),polvere=0,bloom=.1,velo=0,tinta=(1,1,1));g.update(G[n.replace("_l","")]);a=np.nan_to_num(np.clip(a,0,200))
        O=M[:3,3];R=M[:3,:3];col=np.array(g["col"],np.float32)
        if g["raggi"]:
            hh,ww=D.shape;yy,xx=np.mgrid[0:hh,0:ww];d=np.stack([((xx+.5)/ww*w-cx)/fx_,-((yy+.5)/hh*h-cy)/fx_,-np.ones_like(xx,float)],-1)@R.T;N=56;fin=np.minimum(D,9.);B=np.zeros((hh,ww));rj=np.random.default_rng(1).random((hh,ww))
            for i in range(N):
                P=O+d*(fin*(i+rj)/N)[...,None];q=dentro(P);f=.75+.28*np.sin(P[...,0]*3.1+P[...,2]*4.3+1.3*np.sin(P[...,1]*2.7))*np.sin(P[...,1]*3.7+P[...,2]*2.1)+.18*np.sin(P[...,0]*9+P[...,1]*7+2*np.sin(P[...,2]*6));B+=q*f*fin/N
            im=Image.fromarray(B.astype(np.float32),"F").filter(ImageFilter.BoxBlur(2)) if 0 else None;k=np.ones(5)/5;B=np.apply_along_axis(lambda v:np.convolve(np.pad(v,2,"edge"),k,"valid"),0,B);B=np.apply_along_axis(lambda v:np.convolve(np.pad(v,2,"edge"),k,"valid"),1,B)
            a+=su(B[...,None].astype(np.float32),h,w)*g["raggi"]*col*1.6
        if g["velo"]: a+=su(np.minimum(D,8)[...,None],h,w)*g["velo"]*np.array((1,.95,.84),np.float32)
        if g["polvere"]:
            r=np.random.default_rng(5);P=np.stack([r.uniform(X0,X1,g["polvere"]*5),r.uniform(O[1]+.35,Y1,g["polvere"]*5),r.uniform(0,3.2,g["polvere"]*5)],1);q=dentro(P);P=P[q>.4][:g["polvere"]];c=(P-O)@R;zz=-c[:,2];px=cx+fx_*c[:,0]/zz;py=cy-fx_*c[:,1]/zz
            for x,y,zp in zip(px,py,zz):
                if not(3<x<w-3 and 3<y<h-3) or D[int(y/h*D.shape[0]),int(x/w*D.shape[1])]<zp: continue
                rr=max(.75,(w if w<h else h)/864*(.55+7.*abs(1/zp-1/4.2)*r.uniform(.6,1.2)));e=r.uniform(.3,1.)**2*.8/(rr**1.35);m=int(rr+2);x0,y0=int(x),int(y);ya,yb,xa,xb=max(0,y0-m),min(h,y0+m+1),max(0,x0-m),min(w,x0+m+1);gy,gx=np.mgrid[ya:yb,xa:xb];a[ya:yb,xa:xb]+=(np.clip((rr+.8-np.hypot(gx-x,gy-y))/(.35*rr+.8),0,1)**1.5*e)[...,None].astype(np.float32)*col
        a*=2**g["esp"]*np.array(g["tinta"],np.float32);x=np.minimum(a,14);liv=[]
        while min(x.shape[:2])>10: x=giu(x);liv.append(x)
        y=np.zeros_like(liv[-1])
        for i in range(len(liv)-1,-1,-1): y=su(y,*liv[i].shape[:2])*.92+liv[i]*(.5 if i<2 else 1)
        a=a*(1-g["bloom"])+su(y,h,w)/len(liv)*g["bloom"]*1.6;yy,xx=np.mgrid[-1:1:h*1j,-1:1:w*1j];a=a*(1-.20*np.clip((xx*xx*.7+yy*yy)*.62,0,1)**1.4)[...,None]
        c=np.clip(agx(a),0,1);l=(c@np.array([.2126,.7152,.0722]))[...,None];c=l+(c-l)*g["sat"];c=np.clip(.45+(c-.45)*g["con"],0,1);c=c+np.random.default_rng(3).normal(0,.005,(h,w,1))*(.35+c.mean(2,keepdims=True));im=Image.fromarray((np.clip(c,0,1)*255+.5).astype(np.uint8)).filter(ImageFilter.UnsharpMask(1.1,45,2));lim=(160 if n[0]=="d" and n[1:].isdigit() else 230)*1024
        for q in(84,82,79,76,72,67,60,52):
            im.save(f"{WEB}/{n}.webp",quality=q,method=6)
            if os.path.getsize(f"{WEB}/{n}.webp")<lim: break
        print(n,im.size,"q",q,os.path.getsize(f"{WEB}/{n}.webp")//1024,"KB",flush=True)
        if n in("dopo","dopo_l"):
            v=1/np.clip(D,.5,40);a_,b_=np.percentile(v,.5),np.percentile(v,99.5);v=np.clip((v-a_)/(b_-a_),0,1)**.8;p=Image.fromarray((v*255).astype(np.uint8)).filter(ImageFilter.MedianFilter(3)).filter(ImageFilter.GaussianBlur(1.2));W_=540 if n=="dopo" else 960;p.resize((W_,W_*h//w),Image.LANCZOS).save(f"{WEB}/prof{'_l' if n[-1]=='l' else ''}.webp",quality=88)
if __name__=="__main__" and len(sys.argv)>1 and sys.argv[1]=="sviluppa": sviluppa(sys.argv[2:]);sys.exit()
# ============================================================ scena
sys.path.insert(0,Q+"/src")
from am_casa import *
from mondo import siepe
def lega(t,o,i): t.links.new(o,i)
def POS(t): return t.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
def scalato(t,v,sc,loc=(0,0,0)): m=t.nodes.new("ShaderNodeMapping");m.inputs["Scale"].default_value=sc;m.inputs["Location"].default_value=loc;lega(t,v,m.inputs[0]);return m.outputs[0]
def sorg(b,n): i=b.inputs[n];return i.links[0].from_socket if i.links else (tuple(i.default_value)[:3] if hasattr(i.default_value,"__len__") else i.default_value)
def sporca(m,k=.75,col=(.33,.30,.25)):
    """polvere depositata: vela i piani orizzontali, spegne i riflessi"""
    if not m.use_nodes: return
    t=m.node_tree;b=[n for n in t.nodes if n.type=="BSDF_PRINCIPLED"]
    if not b: return
    b=b[0];g=t.nodes.new("ShaderNodeNewGeometry");s=t.nodes.new("ShaderNodeSeparateXYZ");lega(t,g.outputs["Normal"],s.inputs[0]);f=rampa(t,rumore(t,3.2,4,.65,g.outputs["Position"]).outputs[0],[(.32,.45),(.68,1.)]).outputs[0];q=_mat(t,"MULTIPLY",_mat(t,"MULTIPLY_ADD",_mat(t,"MAXIMUM",s.outputs[2],0.),k*.8,k*.2),f,cl_=True)
    lega(t,_mix(t,"MIX",q,sorg(b,"Base Color"),col),b.inputs["Base Color"]);lega(t,_mat(t,"MAXIMUM",sorg(b,"Roughness"),_mat(t,"MULTIPLY",q,.95)),b.inputs["Roughness"]);b.inputs["Coat Weight"].default_value*=.2
def pavimento_marmo(sporco=False,zona=None):
    m=marmo("marmo_pav",(.60,.565,.51),(.30,.25,.19),.62,.045,.62,.80);t=m.node_tree;b=[n for n in t.nodes if n.type=="BSDF_PRINCIPLED"][0];P=POS(t);br=t.nodes.new("ShaderNodeTexBrick");br.offset=0
    for k,v in(("Scale",1),("Brick Width",1.2),("Row Height",1.2),("Mortar Size",.0016),("Mortar Smooth",.2)): br.inputs[k].default_value=v
    br.inputs["Color1"].default_value=(1,1,1,1);br.inputs["Color2"].default_value=(.90,.89,.87,1);br.inputs["Mortar"].default_value=(.34,.31,.27,1);lega(t,scalato(t,P,(1,1,1),(.15,.2,0)),br.inputs["Vector"]);c=_mix(t,"MULTIPLY",1.,sorg(b,"Base Color"),br.outputs[0]);r=_mat(t,"MULTIPLY_ADD",rumore(t,1.3,3,.6,P).outputs[0],.035,.012);b.inputs["IOR"].default_value=1.62;b.inputs["Coat Weight"].default_value=.55;b.inputs["Coat Roughness"].default_value=.012
    if sporco or zona:
        n1=rumore(t,.9,5,.68,P).outputs[0];n2=rumore(t,7,4,.7,P).outputs[0];st=rumore(t,2.2,3,.6,scalato(t,P,(3.2,.55,1))).outputs[0];f=_mat(t,"MULTIPLY_ADD",rampa(t,n1,[(.30,.30),(.66,1.)]).outputs[0],.62,_mat(t,"MULTIPLY",rampa(t,n2,[(.40,0.),(.75,1.)]).outputs[0],.34),cl_=True);f=_mat(t,"MULTIPLY",f,rampa(t,st,[(.34,.62),(.62,1.)]).outputs[0],cl_=True)
        if zona:
            s=t.nodes.new("ShaderNodeSeparateXYZ");lega(t,P,s.inputs[0]);k=zona(t,s,rumore(t,9,3,.6,P).outputs[0]);f=_mat(t,"MULTIPLY",f,k)
        c=_mix(t,"MIX",_mat(t,"MULTIPLY",f,.80),c,(.150,.128,.100));mac=rampa(t,rumore(t,1.7,3,.55,scalato(t,P,(1,1,1),(4,2,0))).outputs[0],[(.58,0.),(.61,.9),(.65,.40),(.78,.6)]).outputs[0];mac=_mat(t,"MULTIPLY",mac,_mat(t,"MINIMUM",_mat(t,"MULTIPLY",f,3.),1.));c=_mix(t,"MIX",_mat(t,"MULTIPLY",mac,.7),c,(.10,.072,.045))
        r=_mat(t,"MULTIPLY_ADD",f,.62,r,cl_=True);lega(t,_mat(t,"MULTIPLY",_mat(t,"SUBTRACT",1.,f,cl_=True),.5),b.inputs["Coat Weight"]);lega(t,_mat(t,"MULTIPLY",f,.4),b.inputs["Coat Roughness"])
    lega(t,c,b.inputs["Base Color"]);lega(t,r,b.inputs["Roughness"]);return m
def vetro_sporco():
    m=bpy.data.materials.new("vetro_sp");m.use_nodes=True;t=m.node_tree;t.nodes.clear();N=t.nodes.new;P=POS(t);s=N("ShaderNodeSeparateXYZ");lega(t,P,s.inputs[0]);L=(WX1-WX0)/NP;u=_mat(t,"FRACT",_mat(t,"DIVIDE",_mat(t,"SUBTRACT",s.outputs[0],WX0),L));e=_mat(t,"MULTIPLY",_mat(t,"MINIMUM",u,_mat(t,"SUBTRACT",1.,u)),L);ez=_mat(t,"MINIMUM",_mat(t,"SUBTRACT",s.outputs[2],WZ0),_mat(t,"SUBTRACT",WZ1,s.outputs[2]));e=_mat(t,"MINIMUM",e,ez)
    n1=rumore(t,1.5,5,.65,P).outputs[0];bordo=_mat(t,"POWER",_mat(t,"SUBTRACT",1.,_mat(t,"DIVIDE",e,_mat(t,"MULTIPLY_ADD",n1,.6,.10)),cl_=True),1.6);col=rampa(t,rumore(t,1.,4,.62,scalato(t,P,(15,1,.55))).outputs[0],[(.46,0.),(.70,1.)]).outputs[0];alo=rampa(t,rumore(t,1.1,4,.7,scalato(t,P,(1.5,1,1.1),(3,0,7))).outputs[0],[(.40,.10),(.70,1.)]).outputs[0]
    v=N("ShaderNodeTexVoronoi");v.inputs["Scale"].default_value=34;lega(t,scalato(t,P,(1,1,.8)),v.inputs["Vector"]);goc=rampa(t,v.outputs["Distance"],[(.18,0.),(.27,.9),(.33,0.)]).outputs[0];goc=_mat(t,"MULTIPLY",goc,rampa(t,rumore(t,2.4,2,.5,P).outputs[0],[(.48,0.),(.62,1.)]).outputs[0])
    w=rumore(t,2.6,3,.6,P);vm=N("ShaderNodeVectorMath");vm.operation="MULTIPLY_ADD";lega(t,w.outputs[1],vm.inputs[0]);vm.inputs[1].default_value=(.7,.7,.7);lega(t,P,vm.inputs[2]);str_=_mat(t,"MULTIPLY",rampa(t,rumore(t,1.,3,.7,scalato(t,vm.outputs[0],(2,1,22))).outputs[0],[(.50,0.),(.66,1.)]).outputs[0],rampa(t,rumore(t,.9,2,.5,scalato(t,P,(1,1,1),(9,1,2))).outputs[0],[(.50,0.),(.60,1.)]).outputs[0])
    f=_mat(t,"MULTIPLY_ADD",bordo,.55,_mat(t,"MULTIPLY",alo,.34));f=_mat(t,"MULTIPLY_ADD",col,.24,f);f=_mat(t,"MULTIPLY_ADD",goc,.24,f);f=_mat(t,"MULTIPLY_ADD",str_,.22,f);f=_mat(t,"MINIMUM",_mat(t,"ADD",f,.10),.90)
    d=N("ShaderNodeBsdfDiffuse");d.inputs[0].default_value=(.40,.36,.29,1);tr=N("ShaderNodeBsdfTranslucent");tr.inputs[0].default_value=(.62,.55,.43,1);x=N("ShaderNodeMixShader");x.inputs[0].default_value=.62;lega(t,d.outputs[0],x.inputs[1]);lega(t,tr.outputs[0],x.inputs[2]);tp=N("ShaderNodeBsdfTransparent");tp.inputs[0].default_value=(.90,.89,.82,1);y=N("ShaderNodeMixShader");lega(t,f,y.inputs[0]);lega(t,tp.outputs[0],y.inputs[1]);lega(t,x.outputs[0],y.inputs[2]);o=N("ShaderNodeOutputMaterial");lega(t,y.outputs[0],o.inputs[0]);return m
def fuori(S,prima):
    if prima: ci=Cielo(S,(.80,.80,.74),(.55,.62,.68),1.5)
    else: ci=Cielo(S,(1.,.93,.80),(.36,.62,1.),1.9)
    k=.75 if prima else 1.;f1=foglia_m("fg1",(.050*k,.10*k,.018),(.12*k,.20*k,.035),.45);f2=foglia_m("fg2",(.08*k,.11*k,.02),(.20*k,.22*k,.05),.5);fs=foglia_m("fgs",(.022,.060,.016),(.05,.11,.025),.3);tr=mat("tronco",(.10,.075,.055),.9)
    A=[albero("a1",6.2,tr,f1,3,"tiglio",15000,.16),albero("a2",7.4,tr,f2,8,"tiglio",15000,.17)];r=random.Random(4)
    for x,y,i,sc in((-6.5,13,0,1.),(-2.7,17,1,1.),(2.2,14.5,0,.9),(5.8,12,1,.95),(9.5,18,0,1.2),(-11,19,1,1.2),(.2,25,1,1.35),(-6,27,0,1.4),(6.5,26,0,1.4),(13,27,1,1.5),(-14,30,1,1.5)):
        for o in A[i]: inst(o,(x,y,-.25),r.uniform(0,6),sc)
    for x in(-9,-4.5,0,4.5,9): o=siepe("siepe",4.55,1.15,.8,fs,900,.07,int(x*2+30));o=o if isinstance(o,(tuple,list)) else (o,);[(q.name in S.collection.all_objects or link(q),q.__setattr__("location",(x,9.3,-.12)),q.rotation_euler.__setattr__("z",PI/2)) for q in o]
    mesh("prato",[(-60,6.2,-.12),(60,6.2,-.12),(60,90,-.12),(-60,90,-.12)],[(0,1,2,3)],pbr("prato","Prato",3.,(.85,1.,.6),r=.9,mult=.9));mesh("terrazza",[(-9,3.05,-.02),(9,3.05,-.02),(9,6.2,-.02),(-9,6.2,-.02)],[(0,1,2,3)],pbr("terr","PavingStones128",1.6,(.95,.90,.82),r=.75,bump=.3))
    co=mat("fioriera",(.42,.39,.34),.8);[box("fior",(x,5.6,.24),(1.5,.45,.52),co,.01) for x in(-2.6,2.9)];[(lambda g:g)(gambi(f"lav{x}",(x+dx,5.6,.48),.62,(.05,.09,.04),16,int(dx*10+9),.07,.5)) for x in(-2.6,2.9) for dx in(-.5,-.17,.17,.5)];return ci
def stanza_(S,prima,zona=None):
    par=intonaco("calce",(.70,.655,.585) if not prima else (.60,.55,.47),1.2,.88,.10,.05 if not prima else .16);sof=intonaco("soff",(.74,.71,.66),2,.9,.04,.03);noce=noce_r();ner=mat("ferro",(.018,.018,.019),.34,.6);ott=metallo("ottone_p",(.66,.44,.20),.22,0);MI=[par,sof,noce,ner,ott]
    L=(WX1-WX0)/NP
    stanza("stanza",X0,X1,Y0,Y1,H,{"y1":[(WX0,WX1,WZ0,WZ1)]},par,sof,.30);mesh("pav",[(X0,Y0,0),(X1,Y0,0),(X1,Y1+.1,0),(X0,Y1+.1,0)],[(0,1,2,3)],pavimento_marmo(prima,zona))
    B=Costr("telaio");y=Y1+.03
    for i in range(NP+1): B.box((WX0+i*L,y,(WZ0+WZ1)/2),(.05 if 0<i<NP else .07,.09,WZ1-WZ0),ner)
    for z in(WZ0,WZ1): B.box(((WX0+WX1)/2,y,z),(WX1-WX0,.09,.07),ner)
    B.box(((WX0+WX1)/2,y,2.55),(WX1-WX0,.07,.035),ner);B.box((WX0+2*L-.06,y-.085,1.08),(.022,.022,.34),ott);[B.box((WX0+2*L-.06,y-.06,z),(.018,.06,.018),ott) for z in(.94,1.22)]
    for x in(X0+.4,-2.6,-1.3,0,1.3,2.6,X1-.4): B.box((x,(Y0+Y1)/2,H-.09),(.11,Y1-Y0,.18),noce)
    zz=mat("zocc",(.62,.59,.53),.5);MI.append(zz);[B.box((x,(Y0+Y1)/2,.05),(.03,Y1-Y0,.10),zz) for x in(X0+.015,X1-.015)];B.fine()
    v=mesh("VETRO",[(WX0,Y1+.03,WZ0),(WX1,Y1+.03,WZ0),(WX1,Y1+.03,WZ1),(WX0,Y1+.03,WZ1)],[(0,1,2,3)],vetro_sporco() if prima else vetro("vetro_ok",(.975,.99,1),.0));v.visible_shadow=False;v.visible_glossy=prima
    te=lino_tenda("lino_t",(.78,.72,.62) if not prima else (.60,.54,.44),.42)
    for x,s in((-2.72,1),(2.92,5)): tenda("tenda",.85,3.28,te,8,.05,(x,Y1-.13,.02),PI/2,s)
    tubo("bast",[(-3.4,Y1-.13,3.33),(3.6,Y1-.13,3.33)],.013,ott)
    # tappeto, divano, poltrona, tavolino
    boc=tela("boucle",(.62,.56,.47),170,.97,.9,.008);ter=tela("terra",(.40,.135,.050),420,.9,.4,.012);sal=tela("salvia",(.17,.20,.13),500,.9,.3,.01);tap=tela("tappeto",(.56,.50,.41),90,.98,1.);tra=pbr("traver","Concrete036",1.1,(1.,.88,.73),r=.32,bump=.2,mult=1.2);MI+=[boc,ter,sal,tap,tra]
    sol("tapp",2.7,2.5,.022,.02,.006,tap,asse="z",c=(-2.25,1.15,.011))
    DX,DY=-3.10,.95;q=vuoto("divano",(DX,DY,0),(0,0,PI));K=[sol("div_b",1.0,2.5,.22,.10,.05,boc,asse="z",c=(0,0,.24)),sol("div_s",.28,2.46,.62,.12,.08,boc,asse="z",c=(.36,0,.48),bs=6)]+[sol("div_br",1.,.24,.46,.10,.06,boc,asse="z",c=(0,a,.38),bs=6) for a in(-1.2,1.2)]+[cuscino("sed",(-.10,a,.42),1.08,.80,.22,(0,0,0),boc) for a in(-.54,.54)]+[cuscino("sch",(.20,a,.68),1.0,.48,.22,(0,1.32,0),boc) for a in(-.52,.52)]+[cuscino("cu",(.0,a,.66),.48,.48,.17,(0,1.1,w),mm) for a,w,mm in((-.85,.25,ter),(.80,-.2,sal))]+[cil("pie",(a,b,.07),.02,.14,ott,12) for a in(-.4,.4) for b in(-1.1,1.1)];[figlio(o,q) for o in K]
    q=vuoto("poltrona",(-1.18,1.55,0),(0,0,-.95));K=[sol("pl_b",.76,.78,.20,.18,.06,ter,asse="z",c=(0,0,.31),bs=6),sol("pl_s",.20,.84,.60,.10,.08,ter,asse="z",c=(-.34,0,.62),bs=6),cuscino("pl_c",(.05,0,.46),.64,.64,.20,(0,0,0),ter),cuscino("pl_k",(-.16,.02,.66),.42,.42,.15,(0,1.15,.15),boc)]+[sol("pl_br",.62,.16,.34,.08,.06,ter,asse="z",c=(.0,a,.47),bs=6) for a in(-.40,.40)]+[cil("pl_p",(a,b,.10),.014,.20,ott,12) for a in(-.28,.28) for b in(-.28,.28)];[figlio(o,q) for o in K]
    tor("tav",[(0,0),(.30,0),(.32,.02),(.32,.28),(.40,.30),(.41,.32),(.41,.35),(.395,.365),(0,.365)],tra,72,(-.42,.72,0));ce=mat("cer_v",(.62,.58,.51),.35);cn=mat("cer_n",(.035,.032,.03),.4);MI+=[ce,cn]
    [sol("libro",a,b,.026,.004,.002,mat(f"lb{i}",c,.55),asse="z",c=(-.55,.70,.380+.027*i),rz=.3-.25*i) for i,(a,b,c) in enumerate(((.24,.31,(.42,.12,.05)),(.21,.28,(.66,.60,.50))))]
    tor("vaso",[(0,0),(.05,0),(.085,.05),(.095,.11),(.07,.17),(.036,.20),(.034,.225),(.042,.235),(.034,.23),(.026,.19),(0,.18)],ce,48,(-.27,.80,.365))
    if prima: gambi("rami",(-.27,.80,.56),.38,(.12,.075,.03),6,4,.045,1.1)
    else: gambi("rami",(-.27,.80,.56),.52,(.06,.10,.045),9,4,.055,.55)
    # pianta grande, lampada sospesa
    g=random.Random(6);fo=mat("fogl",(.018,.070,.028) if not prima else (.11,.095,.035),.34);MI.append(fo);_pianta((2.05,2.0,0),1.75 if not prima else 1.35,cn,fo,g,30 if not prima else 17)
    ln=mat("lino_l",(.80,.74,.63),.8);MI.append(ln);tor("sosp",[(.03+.37*math.sin(a),.36*math.cos(a)) for a in np.linspace(0,PI/2,26)]+[(.03+.362*math.sin(a),.352*math.cos(a)) for a in np.linspace(PI/2,0,26)],ln,72,(.95,1.35,2.18));tubo("filo",[(.95,1.35,2.5),(.95,1.35,H)],.004,ner);sfera("lampad",(.95,1.35,2.30),.06,mat("bulbo",(.9,.85,.75),.3),24)
    # parete destra: credenza, vaso, specchio tondo; sinistra: quadro
    B=Costr("cred");B.box((X1-.24,.7,.46),(.46,2.5,.52),noce);[B.box((X1-.474,.7+a,.46),(.012,.60,.47),noce) for a in(-.93,-.31,.31,.93)];[B.box((X1-.49,.7+a+.24,.46),(.014,.012,.16),ott) for a in(-.93,-.31,.31,.93)];[B.box((X1-.24,.7+a,.10),(.34,.03,.20),ott) for a in(-1.1,1.1)];B.fine()
    o=cil("spec",(X1-.03,.7,1.75),.52,.02,mat("specchio",(.92,.92,.92),.01 if not prima else .22,1),72);o.rotation_euler.y=PI/2;o=tubo("spec_c",[(X1-.03,.7+.53*math.cos(a),1.75+.53*math.sin(a)) for a in np.linspace(0,2*PI,73)[:-1]],.014,ott,chiuso=True)
    tor("vaso_c",[(0,0),(.08,0),(.13,.10),(.14,.22),(.08,.35),(.05,.41),(.065,.45),(.05,.44),(.035,.40),(0,.38)],cn,48,(X1-.25,1.45,.72));gambi("rami_c",(X1-.25,1.45,1.12),.75,(.10,.075,.035) if prima else (.07,.10,.05),10,8,.055,.6);tor("ciot",[(0,0),(.05,0),(.13,.05),(.15,.08),(.145,.08),(.12,.052),(0,.012)],ce,48,(X1-.26,.15,.72))
    quadro("quadro",(X0+.002,1.0,1.75),1.5,1.15,(.42,.15,.06),(.12,.15,.12),noce,0,3)
    if prima: sporco_vero(S);[sporca(m,k) for m,k in((par,.10),(noce,.85),(ner,.9),(ott,.7),(boc,.45),(ter,.55),(sal,.5),(tap,.6),(tra,.85),(ce,.7),(cn,.85),(fo,.6),(ln,.6),(zz,.9))]
def sporco_vero(S):
    """foglie secche, briciole, carte appallottolate, tazza dimenticata, impronte, ragnatela, cuscino per terra"""
    g=np.random.default_rng(3);r=random.Random(9);fs=foglia_m("secca",(.10,.045,.015),(.26,.13,.04),.25);N=70;C=np.stack([np.concatenate([g.normal(1.6,.75,N-22),g.uniform(-2,2.6,22)]),np.concatenate([Y1-.15-np.abs(g.normal(0,.55,N-22)),g.uniform(-2.6,2.2,22)]),np.full(N,.012)],1);link(foglie("fsec",C,np.stack([g.normal(0,1,N),g.normal(0,1,N),g.uniform(.0,.25,N)],1),.062,fs,2,.50))
    pc=mat("briciola",(.16,.10,.05),.9);N=520;C=np.stack([g.normal(.3,1.3,N),g.uniform(-2.9,2.8,N),np.full(N,.003)],1);link(foglie("bric",C,g.normal(0,1,(N,3)),.013,pc,5,.9));lan=mat("lanugine",(.20,.185,.165),1.)
    for i in range(0):
        x,y=(r.uniform(-1.4,2.5),r.uniform(-2.4,2.7)) if i>5 else (r.uniform(.6,2.8),Y1-r.uniform(.08,.3));P=[(x+r.gauss(0,.022),y+r.gauss(0,.022),.012+abs(r.gauss(0,.010))) for _ in range(46)];tubo("lan",cur(P,220),.0007,lan)
    ca=mat("carta",(.62,.59,.52),.85)
    import bmesh
    for i,(x,y,s) in enumerate(((1.35,-.55,.05),(.55,1.75,.042),(-.62,-1.05,.045))):
        me=bpy.data.meshes.new("carta");bm=bmesh.new();bmesh.ops.create_icosphere(bm,subdivisions=3,radius=s)
        for v in bm.verts: n=v.co.normalized();v.co*=1+.32*math.sin(n.x*7+i)*math.sin(n.y*8+2*i)*math.cos(n.z*6)+r.uniform(-.09,.09)
        bm.to_mesh(me);bm.free();me.materials.append(ca);o=link(bpy.data.objects.new("carta",me));o.location=(x,y,s*.86)
    tz=mat("tazza_s",(.55,.50,.42),.3);tor("tazza",[(0,.004),(.028,.004),(.036,.012),(.040,.05),(.0405,.09),(.038,.09),(.036,.03),(0,.026)],tz,48,(-.50,.47,.365));tor("tazza2",[(0,.004),(.028,.004),(.036,.012),(.040,.05),(.0405,.09),(.038,.09),(.036,.03),(0,.026)],tz,48,(1.05,.25,0))
    ma=bpy.data.materials.new("impronta");ma.use_nodes=True;t=ma.node_tree;t.nodes.clear();d=t.nodes.new("ShaderNodeBsdfDiffuse");d.inputs[0].default_value=(.10,.075,.05,1);tp=t.nodes.new("ShaderNodeBsdfTransparent");x=t.nodes.new("ShaderNodeMixShader");lega(t,rampa(t,rumore(t,30,3,.7,scalato(t,POS(t),(1.,3.2,1))).outputs[0],[(.38,.0),(.60,.60)]).outputs[0],x.inputs[0]);lega(t,tp.outputs[0],x.inputs[1]);lega(t,d.outputs[0],x.inputs[2]);o=t.nodes.new("ShaderNodeOutputMaterial");lega(t,x.outputs[0],o.inputs[0])
    V=[];F=[]
    for i in range(12):
        y=2.55-i*.47;xc=1.0-.085*i+.095*(-1)**i;an=.16+r.uniform(-.1,.1);sp=(-1)**i;su=[(q,.030+.017*math.sin((q+.14)/.28*PI)**.6*(.62 if -.055<q<.0 else 1.)+.008*(q>.03)) for q in np.linspace(-.139,.139,22)]
        for q0,q1 in((0,9),(9,22)):
            z_=su[q0:q1] if q0==0 else su[10:];L_=[(w_*(1.),q) for q,w_ in z_]+[(-w_*(.80 if sp>0 else 1.),q) for q,w_ in z_[::-1]];k=len(V);V+=[(xc+a_*math.cos(an)-q*math.sin(an),y+a_*math.sin(an)+q*math.cos(an),.0012) for a_,q in L_];F.append(tuple(range(k,k+len(L_))))
    mesh("impronte",V,F,ma);rg=mat("ragno",(.75,.72,.66),.6);c=Vector((WX0+.92,Y1-.02,WZ1-.02))
    for cx,s in((WX0+(WX1-WX0)/NP*2+.03,1),(WX1-1.05,-1)):
        R=[(math.cos(a)*s,-math.sin(a)) for a in np.linspace(.04,PI/2-.04,7)];l=[r.uniform(.34,.50) for _ in R]
        for (a,b),q in zip(R,l): tubo("rg",[(cx,Y1-.03,WZ1-.03),(cx+a*q,Y1-.03,WZ1-.03+b*q)],.0010,rg)
        for k in np.linspace(.18,.95,9): tubo("rg",cur([(cx+a*q*k*(1 if j%2==0 else .97),Y1-.03,WZ1-.03+b*q*k) for j,((a,b),q) in enumerate(zip(R,l))],30),.0008,rg)
def luci(S,prima):
    f=.42 if prima else 1.;sole("sole",tuple(VERSO),(1.5 if prima else 6.2),(1,.80,.56) if prima else (1,.86,.66),1.0)
    def A(c,g,e,col,a,b,lu=False): l=luce("a","AREA",c,e,col,a,b,guarda=g);l.visible_camera=False;l.visible_glossy=lu;return l
    A((.1,Y1-.02,1.7),(.1,-3,.9),250*f,(.86,.90,.92) if prima else (.80,.90,1),5.8,3.0);A((0,-4.8,2.6),(0,1.5,1.2),46*f,(1,.90,.78),5,2.);A((0,.3,.10),(0,.3,3),42*f,(1,.86,.68),4,4)
def camera(S,pos,lens,sx=0,sy=0,verso=None,f=None,fuoco=None):
    k=bpy.data.cameras.new("c");c=link(bpy.data.objects.new("c",k));S.camera=c;mira(c,pos,verso or (pos[0],pos[1]+5,pos[2]),lens,f,fuoco);k.shift_x=sx;k.shift_y=sy;k.clip_start=.01;k.clip_end=900;k.dof.aperture_blades=8;return c
CAM=dict(v=((.42,-3.60,1.12),30,0,-.085),l=((.30,-3.75,1.12),22.5,0,-.035))
# ============================================================ dettagli
def goccia_m(): return mat("acqua",(1,1,1),.0,0,0,tr=1,ior=1.333)
def gocce(n,P,m,piatto=.42,asse="y",sud=3):
    """P=[(x,y,z,r)]: calotte d'acqua, un solo oggetto"""
    import bmesh
    bm=bmesh.new();bmesh.ops.create_icosphere(bm,subdivisions=sud,radius=1);bv=np.array([v.co[:] for v in bm.verts]);bf=np.array([[v.index for v in f.verts] for f in bm.faces]);bm.free();P=np.array(P,float);g=np.random.default_rng(2);k=len(bv);s=np.array(dict(y=(1,piatto,1),z=(1,1,piatto),n=(1,1,1))[asse]);al=g.uniform(.88,1.18,(len(P),1,1));W=bv[None]*s*np.concatenate([np.ones_like(al),np.ones_like(al),al if asse=="y" else np.ones_like(al)],2)
    V=(W*P[:,3][:,None,None]+P[:,None,:3]).reshape(-1,3);F=(bf[None]+np.arange(len(P))[:,None,None]*k).reshape(-1,3);return mesh_np(n,V,F,m,True)
def det1(S):
    """tergivetro che scende sul vetro insaponato"""
    fuori(S,False);sole("sole",tuple(VERSO),5.,(1,.86,.66),1.);y=3.;g=np.random.default_rng(7);zb,xc,an=1.555,.02,-.13;L=.30
    l=luce("a","AREA",(-.5,1.9,2.4),16,(1,.95,.88),1.2,.8,guarda=(0,y,1.5));l.visible_camera=False;l=luce("b","AREA",(.9,2.3,1.6),7,(.8,.9,1),.5,1.2,guarda=(0,y,1.5));l.visible_camera=False
    bl=lambda x:zb+(x-xc)*math.tan(an);lato=lambda x:abs(x-xc)>L/2
    # velo di sapone
    m=bpy.data.materials.new("sapone");m.use_nodes=True;t=m.node_tree;t.nodes.clear();N=t.nodes.new;P=POS(t);n1=rumore(t,16,5,.62,scalato(t,P,(1,1,.55))).outputs[0];v=N("ShaderNodeTexVoronoi");v.inputs["Scale"].default_value=430;lega(t,P,v.inputs["Vector"]);bo=rampa(t,v.outputs["Distance"],[(.12,.72),(.55,1.)]).outputs[0];col=rampa(t,rumore(t,1.,3,.6,scalato(t,P,(55,1,2.2))).outputs[0],[(.45,1.),(.60,.18)]).outputs[0];f=_mat(t,"MULTIPLY",_mat(t,"MULTIPLY",rampa(t,n1,[(.30,.12),(.64,.95)]).outputs[0],bo),col);d=N("ShaderNodeBsdfDiffuse");d.inputs[0].default_value=(.85,.88,.90,1);tr=N("ShaderNodeBsdfTranslucent");tr.inputs[0].default_value=(.92,.94,.95,1);x=N("ShaderNodeMixShader");x.inputs[0].default_value=.6;lega(t,d.outputs[0],x.inputs[1]);lega(t,tr.outputs[0],x.inputs[2]);tp=N("ShaderNodeBsdfTransparent");k=N("ShaderNodeMixShader");lega(t,f,k.inputs[0]);lega(t,tp.outputs[0],k.inputs[1]);lega(t,x.outputs[0],k.inputs[2]);o=N("ShaderNodeOutputMaterial");lega(t,k.outputs[0],o.inputs[0])
    a,b=xc-L/2,xc+L/2;Vv=[(-.6,y,.9),(.6,y,.9),(.6,y,bl(b)),(b,y,bl(b)),(a,y,bl(a)),(-.6,y,bl(a)),(-.6,y,2.2),(a,y,2.2),(b,y,2.2),(.6,y,2.2)];o=mesh("sapone",Vv,[(0,1,2,3,4,5),(5,4,7,6),(3,2,9,8)],m);o.visible_shadow=False
    w=goccia_m();wc=mat("acqua2",(1,1,1),0,0,0,tr=1,ior=1.12);G=[]
    for _ in range(1500):
        x,z=g.uniform(-.30,.32),g.uniform(1.18,1.92);sotto=z<bl(x)
        if not sotto and not lato(x): continue
        G.append((x,y-.0004,z,min(.0058,.0011*g.pareto(2.1)+.0009)))
    for _ in range(9): x=g.uniform(a+.02,b-.02);G.append((x,y-.0004,bl(x)+g.uniform(.03,.30),g.uniform(.0008,.0016)))
    for _ in range(15):       # colature sotto la lama
        x=g.uniform(-.2,.24);z0=bl(min(max(x,a),b))-.02;le=g.uniform(.08,.26);r_=g.uniform(.0022,.0040);G.append((x,y-.0006,z0-le,r_*1.5));tubo("cola",cur([(x+.0012*math.sin(i*1.7),y-.0002,z0-le*i/6) for i in range(7)],40),r_*.34,wc)
    gocce("gocce",G,w,.45)
    bu=bpy.data.materials.new("bolla");bu.use_nodes=True;t=bu.node_tree;t.nodes.clear();N=t.nodes.new;fr=N("ShaderNodeLayerWeight");fr.inputs[0].default_value=.32;gl=N("ShaderNodeBsdfGlossy");gl.inputs[1].default_value=.03;tp=N("ShaderNodeBsdfTransparent");tp.inputs[0].default_value=(.97,.985,1,1);x=N("ShaderNodeMixShader");lega(t,_mat(t,"MULTIPLY_ADD",fr.outputs[1],.75,.05),x.inputs[0]);lega(t,tp.outputs[0],x.inputs[1]);lega(t,gl.outputs[0],x.inputs[2]);o=N("ShaderNodeOutputMaterial");lega(t,x.outputs[0],o.inputs[0]);S.cycles.transparent_max_bounces=24
    sch=lino_tenda("schiuma",(.93,.95,.97),.6);B1=[];B2=[]
    for _ in range(6500): x=g.uniform(a-.008,b+.008);h=abs(g.normal(0,.010))*(1+.7*math.sin(x*41)+.4*math.sin(x*97));r_=min(.0042,g.lognormal(-7.05,.50));(B1 if g.random()<.5 or r_>.0017 else B2).append((x,y-abs(g.normal(.003,.005))*math.exp(-abs(h)/.02),bl(x)-.004-abs(h),r_))
    for _ in range(900): x,z=g.uniform(-.28,.3),g.uniform(1.2,1.9);q=min(.0045,g.lognormal(-6.5,.5));(lato(x) or z<bl(x)) and B1.append((x,y-q*.5,z,q))
    gocce("bolle",B1,bu,1,"n",2).visible_shadow=False;gocce("schiu",B2,sch,1,"n",1)
    # attrezzo
    ac=mat("acciaio",(.50,.51,.53),.24,1);go=mat("gomma",(.012,.012,.013),.45);im=mat("impug",(.02,.022,.025),.42);am=mat("ambra",(.80,.27,.03),.35,0,.3);E=vuoto("terg",(xc,y,zb),(0,-an,0));K=[]
    K.append(box("lama",(0,-.010,.004),(L,.0035,.022),go,.0006));K[-1].rotation_euler.x=.55;K.append(sol("canale",L-.004,.013,.015,.004,.002,ac,asse="z",c=(0,-.022,.017)));K.append(sol("canale2",L-.004,.004,.022,.001,.0008,ac,asse="z",c=(0,-.0155,.012)));K+=[box("tappo",(s*(L/2-.004),-.022,.017),(.010,.017,.019),go,.002) for s in(-1,1)];K.append(sol("morsa",.062,.030,.022,.006,.003,ac,asse="z",c=(0,-.032,.016)));K+=[cil("vite",(s*.018,-.034,.029),.0045,.004,ac,20) for s in(-1,1)]
    man=[(0,-.036,.012),(0,-.060,.0),(0,-.105,-.040),(0,-.18,-.125),(0,-.26,-.22)];K.append(tubo("collo",cur(man[:3],24),.0095,ac));K.append(tubo("imp",cur(man[2:],40),.0155,im));K+=[tubo("an",[tuple(np.array(man[2])+(np.array(man[3])-np.array(man[2]))*u_),tuple(np.array(man[2])+(np.array(man[3])-np.array(man[2]))*(u_+.05))],.0165,am) for u_ in(.02,.42)];[figlio(o,E) for o in K]
    camera(S,(.075,2.40,1.60),46,0,0,(.012,3.,1.545),5.6,(.0,2.985,1.56))
def det2(S):
    """mocio piatto: a sinistra gia' a specchio, a destra ancora polvere"""
    def zona(t,s,n): return rampa(t,_mat(t,"ADD",_mat(t,"MULTIPLY_ADD",n,.05,_mat(t,"MULTIPLY",s.outputs[1],.10)),s.outputs[0]),[(.565,0.),(.60,1.)]).outputs[0]
    def zona2(t,s,n):
        a=zona(t,s,n);dav=rampa(t,_mat(t,"MULTIPLY_ADD",n,.03,s.outputs[1]),[(.0,1.),(.02,0.)]).outputs[0];return _mat(t,"MAXIMUM",a,_mat(t,"MULTIPLY",0.,dav))
    stanza_(S,False,zona2);fuori(S,False);luci(S,False);E=vuoto("mop",(.36,-.55,0),(0,0,.06));mi=tela("micro",(.16,.36,.46),900,.95,1.,.006);pl=mat("plast",(.05,.055,.06),.35);al=mat("allu",(.70,.71,.72),.2,1);g=np.random.default_rng(1);K=[sol("pad",.46,.13,.014,.02,.005,mi,asse="z",c=(0,0,.012)),sol("pia",.42,.095,.012,.012,.003,pl,asse="z",c=(0,0,.027)),sol("snodo",.06,.05,.03,.01,.004,pl,asse="z",c=(0,0,.045)),cil("perno",(0,0,.066),.012,.05,al,24)]
    N=5200;s=g.choice([0,1,2,3],N,p=[.39,.39,.11,.11]);u=g.uniform(-1,1,N);C=np.where((s<2)[:,None],np.stack([u*.228,np.where(s==0,-1,1)*.063,g.uniform(.004,.016,N)],1),np.stack([np.where(s==2,-1,1)*.228,u*.063,g.uniform(.004,.016,N)],1));D=np.where((s<2)[:,None],np.stack([g.normal(0,.4,N),np.where(s==0,-1.,1.),g.normal(-.35,.25,N)],1),np.stack([np.where(s==2,-1.,1.),g.normal(0,.4,N),g.normal(-.35,.25,N)],1));fr=link(foglie("frangia",C,D,.020,mat("fili",(.20,.42,.52),.8),1,.13));K.append(fr);K.append(tubo("manico",[(0,0,.066),(.16,.50,1.75)],.0125,al));K.append(tubo("mgomma",[(.012,.04,.20),(.024,.078,.33)],.0145,pl));[figlio(o,E) for o in K]
    w=goccia_m();G=[(g.uniform(-.25,.54),g.uniform(-1.65,-.75),.0002,min(.006,.0012*g.pareto(2)+.0010)) for _ in range(150)];gocce("gocce",G,w,.35,"z")
    camera(S,(.40,-2.05,.19),35,0,-.05,(.33,-.2,.20),4.,(.36,-.62,.03))
def det3(S):
    """rubinetto cromato, acqua che scorre, lavabo in marmo"""
    b=mondo(S,A+"/hdri/apartment.exr",.55,rz=1.2);ma=marmo("piano_b",(.70,.68,.65),(.25,.235,.225),2.2,.06,.8,.9);pi=piastrelle("zel",(.075,.145,.12),(.13,.21,.17),.10,.10,(.60,.57,.50),"y",.10,0,.8);cr=mat("cromo_v",(.86,.87,.88),.035,1);ce=mat("cer_b",(.80,.79,.76),.10,0,.8);w=goccia_m();ott=metallo("ott3",(.66,.44,.20),.2,0)
    mesh("parete",[(-2,.46,-.2),(2,.46,-.2),(2,.46,2),(-2,.46,2)],[(0,1,2,3)],pi);sol("piano",2.6,.95,.04,.004,.003,ma,asse="z",c=(0,0,-.02));tor("lavabo",[(0,.004),(.12,.004),(.165,.02),(.195,.07),(.205,.125),(.203,.130),(.196,.129),(.186,.075),(.155,.032),(.10,.020),(.025,.017),(0,.017)],ce,128,(-.015,-.10,0));tor("pil",[(0,.0265),(.020,.0265),(.024,.024),(.027,.017)],cr,48,(-.015,-.10,0))
    X,Y=-.015,.20;tor("base",[(0,0),(.030,0),(.031,.002),(.031,.008),(.028,.011),(.0225,.013),(.0225,.150),(.0215,.153),(.014,.156),(0,.156)],cr,72,(X,Y,0));P=[(X,Y,.15),(X,Y,.25),(X,Y,.315)]+[(X,Y-.075+.075*math.cos(a),.315+.075*math.sin(a)) for a in np.linspace(.25,PI,14)]+[(X,Y-.15,.285)];tubo("collo",cur(P,90),.0125,cr).data.bevel_resolution=10;tor("aer",[(.0095,0),(.0145,.0),(.0150,.002),(.0150,.020),(.0125,.023)],cr,56,(X,Y-.15,.262));o=tubo("leva",[(X+.018,Y,.105),(X+.045,Y,.108)],.009,cr);o.data.bevel_resolution=8;tubo("leva2",cur([(X+.045,Y,.108),(X+.052,Y,.125),(X+.060,Y-.006,.185)],20),.0055,cr);sfera("lev3",(X+.060,Y-.006,.186),.0062,cr);sfera("lev4",(X+.0455,Y,.108),.0095,cr)
    g=np.random.default_rng(4);tor("getto",[(.0084*(1-.34*u)*(1+.10*math.sin(u*37+3*u*u)),.264-u*.2375) for u in np.linspace(0,1,120)],w,40,(X,Y-.15,0))
    G=[]
    for _ in range(170):
        x,y=g.uniform(-.42,.42),g.uniform(-.44,.34)
        if (x-X)**2+(y+.10)**2>.215**2 and (x-X)**2+(y-Y)**2>.036**2: G.append((x,y,0.,min(.0085,.0018*g.pareto(1.9)+.0013)))
    gocce("gocce",G,w,.42,"z");G=[]
    for _ in range(60): a=g.uniform(PI*1.0,PI*2.);z=g.uniform(.02,.145);G.append((X+.0226*math.cos(a),Y+.0226*math.sin(a),z,min(.0026,.0006*g.pareto(2)+.0007)))
    gocce("gc",G,w,1,"n");tor("bott",[(0,0),(.033,0),(.035,.003),(.035,.115),(.028,.128),(.013,.134),(.013,.150),(0,.150)],mat("ambra_v",(.55,.20,.035),.05,0,.6),64,(.245,.20,0));tor("pompa",[(0,.150),(.014,.150),(.014,.163),(.005,.165),(.005,.188),(.011,.190),(.011,.198),(0,.198)],ott,40,(.245,.20,0));tubo("beccuccio",[(.245,.20,.193),(.215,.178,.189)],.0038,ott)
    tor("vs",[(0,0),(.035,0),(.055,.03),(.058,.07),(.035,.115),(.020,.135),(.022,.15),(.016,.145),(0,.13)],mat("cer3",(.70,.66,.58),.5),56,(-.27,.24,0));gambi("eu",(-.27,.24,.13),.30,(.10,.16,.10),8,3,.045,.7);te=tela("panno",(.76,.72,.64),600,.95,.6,.006);[sol("pan",.20-.004*i,.14-.003*i,.012,.012,.005,te,asse="z",c=(.29,-.03,.007+.0125*i),rz=-.25+.02*i) for i in range(3)]
    def A_(c,q,e,col,a,bb,cam=False): l=luce("a","AREA",c,e,col,a,bb,guarda=q);l.visible_camera=cam;return l
    [A_((-1.15+.0*i,-.55+.55*i,.75),(0,.05,.15),9,(1,.95,.88),.46,1.15) for i in range(2)];A_((1.2,-.9,.9),(0,0,.1),5,(.80,.90,1),.5,1.2);A_((.1,-.2,1.6),(0,0,0),6,(1,.93,.84),.9,.5);sole("so",(.75,.35,-.62),2.6,(1,.84,.62),1.)
    camera(S,(.15,-.80,.385),56,0,0,(.012,.13,.205),3.2,(X,Y-.13,.24))
# ============================================================ resa
def rendi(n,scala=1.,sp=28,fuoricoda=None):
    t0=time.time();S=reset();w,h=[int(k*scala) for k in FORM[n]];cicli(S,w,h,sp,blur=False);c=S.cycles;c.use_light_tree=True;c.adaptive_threshold=.09;c.adaptive_min_samples=8;c.denoising_prefilter="ACCURATE";c.sample_clamp_indirect=4;c.diffuse_bounces=2;c.glossy_bounces=3;c.max_bounces=5;c.transmission_bounces=4;c.transparent_max_bounces=12
    if n[0]=="d" and n[1:].isdigit():
        if n!="d2": c.max_bounces=8;c.transmission_bounces=6;c.glossy_bounces=4
        dict(d1=det1,d2=det2,d3=det3)[n](S)
    else: p=n.startswith("prima");stanza_(S,p);fuori(S,p);luci(S,p);camera(S,*CAM["l" if n.endswith("_l") else "v"])
    for m in bpy.data.materials:
        if m.node_tree:
            for q in m.node_tree.nodes:
                if q.type=="EMISSION": m.cycles.emission_sampling="NONE"
    f=f"/dev/shm/pul_{os.getpid()}.exr";S.render.filepath=f;S.render.image_settings.color_mode="RGB";t1=time.time();bpy.ops.render.render(write_still=True);t2=time.time()
    im=bpy.data.images.load(f);im.colorspace_settings.name="Non-Color";a=np.empty(w*h*im.channels,np.float32);im.pixels.foreach_get(a);a=a.reshape(h,w,im.channels)[::-1,:,:3];os.remove(f)
    # profondita' esatta coi raggi
    for o in bpy.data.objects:
        if o.name.startswith(("VETRO","cupola","sapone","bolle")): o.hide_viewport=True
    bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();cam=S.camera;M=np.array(cam.matrix_world);k=cam.data;fx=k.lens/36*max(w,h);cx=w/2-k.shift_x*max(w,h);cy=h/2+k.shift_y*max(w,h);W2=min(w,540 if h>w else 720);H2=round(W2*h/w);D=np.full((H2,W2),90.,np.float32);R=Matrix(M[:3,:3].tolist());O=Vector(M[:3,3]);rc=S.ray_cast
    if n[0]!="d" or not n[1:].isdigit() or n=="d2":
        for j in range(H2):
            for i in range(W2):
                d=Vector((((i+.5)/W2*w-cx)/fx,-((j+.5)/H2*h-cy)/fx,-1.));l=d.length;ok,p_,*_=rc(dg,O,R@(d/l))
                if ok: D[j,i]=(p_-O).length/l
    np.savez(f"{RESA}/pulizie_{n}.npz",rgb=a.astype(np.float16),z=D,M=M,K=np.array([fx,cx,cy]));print(f"RESA {n} {w}x{h} scena {t1-t0:.0f}s resa {t2-t1:.0f}s prof {time.time()-t2:.0f}s",flush=True)
if __name__=="__main__" and sys.argv[1]=="resa":
    op=dict(a.split("=") for a in sys.argv[2:] if "=" in a)
    for n in [a for a in sys.argv[2:] if "=" not in a]:
        try: rendi(n,float(op.get("scala",1)),int(op.get("sp",28)))
        except Exception:
            import traceback;traceback.print_exc();print("ERRORE",n,flush=True)
