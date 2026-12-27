"""toelettatura · sala con vasca e tavolo: lo stesso cagnolino arruffato e infangato, schiuma dappertutto -> tosato, soffice, col fiocco, luce del mattino.
TEMPO=480 ./blender.sh $PWD/rip/toelettatura.py prova | prima dopo prof | d1 d2 d3 | prima_l dopo_l prof_l"""
import sys;sys.path.insert(0,"/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d/rip")
from pt_base import *
X0,X1,Y0,H=-2.35,2.65,-4.75,2.80;FI=(.52,2.02,1.02,2.46);ZT=1.50;TV=(.28,-1.55,.80);VX,VY=-.98,-.42
# ------------------------------------------------ il cane
def cane(loc,rz,s_=1.12,sporco=False,fitto=1.):
    """barboncino seduto che guarda +X: corpo di ellissoidi fusi, pelo vero pelo per pelo"""
    P0=vuoto("cane",loc,(0,0,rz),s=s_);E=[];T=Matrix.Translation((.055,0,.315))@Euler((.17,.02,.16)).to_matrix().to_4x4()@Matrix.Scale(1.13,4)@Matrix.Translation((-.055,0,-.315))
    def e(c,r,R=None,t=False): E.append((Vector(c),Vector(r if isinstance(r,tuple) else (r,)*3),R or Matrix.Identity(3),t))
    def cat(a,b,n,t=False):
        for i in range(n+1): u=i/n;e([p_*(1-u)+q*u for p_,q in zip(a[:3],b[:3])],a[3]*(1-u)+b[3]*u,None,t)
    e((-.095,0,.100),(.120,.108,.098));cat((-.075,0,.150,.092),(.022,0,.270,.076),6);e((.045,0,.225),(.070,.072,.080));cat((.025,0,.285,.066),(.062,0,.345,.058),4)
    for g in(-1,1):
        cat((.050,g*.050,.215,.038),(.080,g*.053,.030,.0235),9);e((.098,g*.054,.022),(.036,.027,.021));e((-.045,g*.092,.075),(.088,.044,.068));e((.045,g*.112,.020),(.056,.027,.020))
    cat((-.200,0,.120,.018),(-.215,0,.200,.022),5)
    e((.072,0,.392),(.074,.071,.066),None,True);e((.060,0,.425),(.058,.060,.050),None,True);e((.100,0,.362),(.055,.056,.044),None,True);e((.141,0,.360),(.044,.038,.031),None,True);e((.130,0,.343),(.036,.028,.024),None,True)
    for g in(-1,1): e((.048,g*.080,.378),(.030,.017,.056),Euler((g*.16,0,0)).to_matrix(),True)
    B=Costr("base_c");a=np.linspace(0,PI,11);b=np.arange(20)*2*PI/20
    for c,r,R,t in E:
        V=[]
        for x in a:
            for y in b: q=c+R@Vector((r.x*math.sin(x)*math.cos(y),r.y*math.sin(x)*math.sin(y),r.z*math.cos(x)));V.append(tuple(T@q) if t else tuple(q))
        B.facce(V,[(i*20+j,(i+1)*20+j,(i+1)*20+(j+1)%20,i*20+(j+1)%20) for i in range(10) for j in range(20)],mat("x",(.5,.5,.5)) if not bpy.data.materials.get("x") else bpy.data.materials["x"],liscio=True)
    o=B.fine();m1=o.modifiers.new("r","REMESH");m1.mode="VOXEL";m1.voxel_size=.0055;m2=o.modifiers.new("s","SMOOTH");m2.factor=.5;m2.iterations=9;bpy.context.view_layer.update();me=bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()));bpy.data.objects.remove(o,do_unlink=True)
    pel=mat("cute",(.30,.17,.09) if not sporco else (.085,.055,.035),.8);me.materials.clear();me.materials.append(pel);o=link(bpy.data.objects.new("corpo_c",me));me.polygons.foreach_set("use_smooth",[True]*len(me.polygons))
    def fuori(c,d):
        d=Vector(d).normalized();t=0;c=Vector(c)
        while t<.2:
            q=c+d*t
            if not any(tt and sum(((R.transposed()@(q-k))[i]/r[i])**2 for i in range(3))<1 for k,r,R,tt in E): return q,d
            t+=.0006
        return c+d*t,d
    HX=lambda q:T@Vector(q);RT=T.to_3x3();ne=mat("occhio",(.012,.006,.004),.035,0,1);na=mat("tartufo",(.014,.012,.012),.30,0,.35);nt=na.node_tree;bu=nt.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.5;bu.inputs["Distance"].default_value=.0008;v=nt.nodes.new("ShaderNodeTexVoronoi");v.inputs["Scale"].default_value=60;nt.links.new(nt.nodes.new("ShaderNodeTexCoord").outputs["Object"],v.inputs["Vector"]);nt.links.new(v.outputs["Distance"],bu.inputs["Height"]);nt.links.new(bu.outputs[0],nt.nodes["Principled BSDF"].inputs["Normal"])
    OC=[]
    for g in(-1,1):
        q,d=fuori((.085,0,.386),(1,g*.62,.16));c=HX(q-d*.0035);OC.append(c);figlio(sfera("occhio",c,.0128,ne,32),P0);r_=figlio(sfera("palpebra",HX(q-d*.0050),.0143,mat("palp",(.03,.018,.012),.6) if g<0 else bpy.data.materials["palp"],24),P0)
    q,d=fuori((.150,0,.366),(1,0,.20));NA=HX(q+d*.002);k=figlio(sfera("naso",NA,1,na,36),P0);k.scale=(.0122,.0178,.0135);k.rotation_euler=T.to_euler()
    for g in(-1,1): k=figlio(sfera("narice",HX(q+d*.0108+Vector((-.0005,g*.0065,-.0015))),1,mat("nar",(.002,.002,.002),.8) if g<0 else bpy.data.materials["nar"],14),P0);k.scale=(.0026,.0034,.0026)
    q,d=fuori((.140,0,.352),(1,0,-.42));BO=HX(q);k=figlio(sfera("bocca",HX(q-d*.004),1,mat("bocca_m",(.030,.010,.009),.5),24),P0);k.scale=(.010,.0165,.0085);k.rotation_euler=T.to_euler()
    li=mat("lingua",(.62,.17,.16),.28,0,.4);li.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value=.2;k=figlio(sfera("ling",HX(q+d*.0015+Vector((.001,0,-.0065))),1,li,32),P0);k.scale=(.0055,.0105,.0125);k.rotation_euler=(T.to_euler().x,-.42,T.to_euler().z)
    # pelo: lunghezze a zone, verso di piega, boccoli
    N=int((74000 if not sporco else 60000)*fitto);R,Nn=campiona(o,N,3);Ti=np.array(T.inverted());H_=(np.column_stack([R,np.ones(N)])@Ti.T)[:,:3];testa=(H_[:,2]>.322)&(H_[:,0]>-.01);x,y,z=H_.T;L=np.full(N,.021)
    L=np.where(R[:,2]<.17,.015,L);L=np.where((R[:,2]<.045),.0085,L);cod=(R[:,0]<-.185)&(R[:,2]>.08);L=np.where(cod,.034,L)
    ore=testa&(np.abs(y)>.066)&(z<.432);mus=testa&(x>.112)&(z<.398);L=np.where(testa,.030,L);L=np.where(testa&(z>.42),.036,L);L=np.where(mus,.0135,L);L=np.where(mus&(x>.150),.0095,L);L=np.where(ore,.036,L)
    if sporco: L=L*np.where(mus,1.9,1.75)*np.random.default_rng(5).uniform(.55,1.25,N)
    vv=Nn*.0
    vv[:,2]-=1.;G=np.where(ore,.75,.18);de=np.min([np.linalg.norm(R-np.array(c),axis=1) for c in OC],0);dn=np.linalg.norm(R-np.array(NA),axis=1);db=np.linalg.norm(R-np.array(BO),axis=1);Lm=np.clip((de-.013)/.030,0,1)**.8;fr_=testa&(z>.40)&(de<.045);L=L*np.where(de<.045,np.maximum(Lm,.10),1);L=np.where(dn<.030,np.minimum(L,.0022+np.maximum(0,dn-.015)*.40),L);L=np.where(db<.022,np.minimum(L,.002+np.maximum(0,db-.013)*.6),L)
    Vv=vv.copy();lon=np.zeros(N)
    for c in OC: d=R-np.array(c);w=np.exp(-(np.linalg.norm(d,axis=1)/.030)**2);Vv=Vv*(1-w[:,None])+w[:,None]*d/(np.linalg.norm(d,axis=1)[:,None]+1e-6);lon=np.maximum(lon,w)
    d=R-np.array(NA);w=np.exp(-(dn/.045)**2)*mus;Vv=Vv*(1-w[:,None])+w[:,None]*(d/(dn[:,None]+1e-6));pg=np.clip(np.where(ore,.62,np.where(testa,.12,.22))+.62*np.maximum(lon,w),0,.86)[:,None]
    via=(dn>.0135)&(de>.0125)&(db>.0105)&~((R[:,2]<.006));R,Nn,L,pg,Vv=R[via],Nn[via],L[via],pg[via],Vv[via];gv=G[via][:,None,None]
    if sporco: Q=pettina(R,Nn,L,1100,9,.88,(.0050,.9),.75,.85,Vv,np.clip(pg+.22,0,.9),2,26);m=pelo_m("pelo_s",(.095,.058,.034),(.46,.29,.165),.35,9,.55,.10,.25);t=m.node_tree;r0=.00052
    else: Q=pettina(R,Nn,L,3400,9,.62,(.0030,1.25),.22,.28,Vv,pg,2,20);m=pelo_m("pelo_p",(.56,.33,.175),(.90,.68,.46),.42,10,.42,.30,.30);r0=.00036
    if sporco: # fango sulle zampe e sul ventre
        t=m.node_tree;b=next(q for q in t.nodes if q.type=="BSDF_PRINCIPLED");c0=b.inputs["Base Color"].links[0].from_socket;oz=xyz(t,t.nodes.new("ShaderNodeTexCoord").outputs["Object"])[2];k=rampa(t,_mat(t,"MULTIPLY_ADD",rumore(t,20,3,.6,t.nodes.new("ShaderNodeTexCoord").outputs["Object"]).outputs[0],.10,oz),[(.10,1.),(.24,0.)]).outputs[0];t.links.new(_mix(t,"MIX",k,c0,(.045,.026,.014)),b.inputs["Base Color"])
    figlio(o,P0);h=capelli("pelo",Q,r0,m,.45);figlio(h,P0);return P0,T,m
def fiocco(P0,T,m,m2,c,s=1.,rot=(0,0,0),coda=True):
    """papillon di raso: due anse gonfie, nodo, code tagliate a V"""
    Q=vuoto("fiocco",c,rot,s=s);Q.parent=P0;NU,NV=26,12
    for g in(-1,1):
        V=[];F=[]
        for i in range(NU+1):
            u=i/NU;a=2*PI*u
            for j in range(NV+1): v=2*j/NV-1;r_=.040*(.5-.5*math.cos(a));w=.0055+.0150*(math.sin(a/2)**.8);V.append((.0105*math.sin(a)*(1-.25*v*v)+.0014*math.sin(v*9+u*6)*math.sin(a/2),g*(.003+r_*(1-.08*v*v)),v*w+.0022*math.sin(u*9)))
        for i in range(NU):
            for j in range(NV): k=i*(NV+1)+j;F.append((k,k+NV+1,k+NV+2,k+1))
        o=figlio(mesh("ansa",V,F,m,liscio=True),Q);k=o.modifiers.new("s","SOLIDIFY");k.thickness=.0009
        if coda:
            V=[(.004+.003*math.sin(u*5+g),g*(.003+.024*u+.004*math.sin(u*4)),-.004-.044*u+(.007*abs(v) if 0 else 0)-(.008*abs(v) if i==8 else 0)) if 0 else (.004+.003*math.sin(u*5+g),g*(.004+.024*u)+v*(.005+.006*u),-.004-.044*u-(.007*abs(v) if i==8 else 0)+(.0) ) for i in range(9) for u in(i/8,) for v in(-1,-.5,0,.5,1)];o=figlio(mesh("coda",V,[(i*5+j,(i+1)*5+j,(i+1)*5+j+1,i*5+j+1) for i in range(8) for j in range(4)],m,liscio=True),Q);k=o.modifiers.new("s","SOLIDIFY");k.thickness=.0009
    k=figlio(sfera("nodo",(.004,0,0),1,m2,28),Q);k.scale=(.0085,.0078,.0100);return Q
def spazzola(n,loc,rot,le,go,ac,pelo=None,s=1.):
    """spazzola di legno con cuscino e aghi con la pallina, aghi verso +Z"""
    P=vuoto(n,loc,rot,s=s);O=[]
    for a in np.linspace(0,2*PI,90)[:-1]:
        c,s_=math.cos(a),math.sin(a);O.append((.052+.058*math.copysign(abs(c)**.85,c),.034*math.copysign(abs(s_)**.85,s_)))
    O=[q for q in O if q[0]>.004];M=cur([(.006,-.020),(-.012,-.0125),(-.050,-.0110),(-.090,-.0135),(-.118,-.0125),(-.128,0),(-.118,.0125),(-.090,.0135),(-.050,.0110),(-.012,.0125),(.006,.020)],50)
    up=[q for q in O if q[1]>=0];dn=[q for q in O if q[1]<0];O=up[::1]+M[::-1]+dn;c=bpy.data.curves.new("cor","CURVE");c.dimensions="2D";c.fill_mode="BOTH";c.extrude=.0025;c.bevel_depth=.0042;c.bevel_resolution=5;q=c.splines.new("POLY");q.points.add(len(O)-1);q.use_cyclic_u=True
    for a,b in zip(q.points,O): a.co=((b[0]-.052)*.93+.052 if b[0]>0 else b[0],b[1]*(.88 if b[0]>0 else .68),0,1)
    c.materials.append(le);o=link(bpy.data.objects.new("corpo_sp",c));o.location.z=.0067;figlio(o,P);k=figlio(sfera("cusc",(.053,0,.0100),1,go,48),P);k.scale=(.047,.0255,.0065);A=[];B=Costr("aghi");r=random.Random(1)
    for i in range(-9,10):
        for j in range(-5,6):
            x,y=i*.0050+(.0025 if j%2 else 0),j*.0044;u=(x/.0435)**2+(y/.0225)**2
            if u<1: z=.0100+.0062*math.sqrt(max(0,1-u*.75));B.cil((.053+x,y,z),(.053+x*1.03,y*1.03,z+.0155),.00042,ac,8);A.append((.053+x*1.03,y*1.03,z+.0158))
    figlio(B.fine(),P);figlio(palle("palline",A,[.00095]*len(A),ac,10),P)
    if pelo: # ciuffo rimasto fra gli aghi
        g=np.random.default_rng(3);N=2600;C=np.column_stack([.053+g.normal(0,.016,N),g.normal(0,.009,N),.022+g.normal(0,.0026,N)]);a=g.uniform(0,6.28,N);s2=np.linspace(-1,1,12)[None];k=g.uniform(-55,55,N)[:,None];l=g.uniform(.008,.022,N)[:,None];th=a[:,None]+k*l*s2;st=l/6;X=C[:,:1]+np.cumsum(np.cos(th)*st,1)-np.cos(a)[:,None]*l;Y=C[:,1:2]+np.cumsum(np.sin(th)*st,1)-np.sin(a)[:,None]*l;Z=C[:,2:]+.004*np.sin(s2*2+a[:,None]);figlio(capelli("ciuffo",np.stack([X,Y,Z],2),.00010*1.8,pelo,.7),P)
    return P
def cumulo(n,x0,x1,y0,y1,z,alto,m,seme=0,st=.010,forma=None):
    """schiuma: superficie a bozzi, piu' alta in mezzo; torna la funzione d'altezza"""
    nx,ny=int((x1-x0)/st)+1,int((y1-y0)/st)+1;X,Y=np.meshgrid(np.linspace(x0,x1,nx),np.linspace(y0,y1,ny),indexing="ij");g=np.random.default_rng(seme);K=60;cx,cy=g.uniform(x0,x1,K),g.uniform(y0,y1,K);R=g.uniform(.05,.12,K)*(1 if x1-x0>.6 else (x1-x0)/.9);u=np.abs((X-(x0+x1)/2)/((x1-x0)/2));v=np.abs((Y-(y0+y1)/2)/((y1-y0)/2));f=forma(X,Y) if forma else (np.clip(1-u**4,0,1)*np.clip(1-v**4,0,1))**.5
    Z=np.zeros_like(X)
    for a,b,r in zip(cx,cy,R): h_=g.uniform(.45,1.)*alto;Z=np.maximum(Z,h_*f-.0+np.sqrt(np.maximum(0,r*r-(X-a)**2-(Y-b)**2))*.9-r*.55)
    Z=np.maximum(Z,.25*alto*f);Z=np.where(f<.02,-.02,Z);V=np.stack([X,Y,z+Z],2).reshape(-1,3);i,j=np.meshgrid(np.arange(nx-1),np.arange(ny-1),indexing="ij");i,j=i.ravel(),j.ravel();o=mesh_np(n,V,np.stack([i*ny+j,(i+1)*ny+j,(i+1)*ny+j+1,i*ny+j+1],1),m,liscio=True);k=o.modifiers.new("s","SMOOTH");k.iterations=3
    def alt(x,y): i=np.clip(((x-x0)/st).astype(int),0,nx-1);j=np.clip(((y-y0)/st).astype(int),0,ny-1);return z+Z[i,j]
    return o,alt
def grumo(n,C,R,m,vox,it=4):
    """bolle fuse in una massa sola di schiuma"""
    o=palle(n,C,R,m,16);a=o.modifiers.new("r","REMESH");a.mode="VOXEL";a.voxel_size=vox;b=o.modifiers.new("s","SMOOTH");b.iterations=it;bpy.context.view_layer.update();me=bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()));bpy.data.objects.remove(o,do_unlink=True);me.materials.clear();me.materials.append(m);me.polygons.foreach_set("use_smooth",[True]*len(me.polygons));return link(bpy.data.objects.new(n,me))
def vasca(x,y,m,z0=.52,w=1.16,d=.66,h=.42):
    """vasca smaltata alta: guscio tondo, bordo, interno"""
    R=[(w-.10,d-.10,.10,z0,-1,.4),(w-.04,d-.04,.12,z0+.015,-.6,.8),(w-.01,d-.01,.13,z0+.06,0,1),(w,d,.135,z0+h-.030,0,1),(w+.012,d+.012,.140,z0+h-.026,-.5,.8),(w+.020,d+.020,.144,z0+h-.016,0,1),(w+.018,d+.018,.143,z0+h-.004,.6,.8),(w+.008,d+.008,.138,z0+h,1,.2),(w-.050,d-.050,.110,z0+h,1,-.1),(w-.066,d-.066,.104,z0+h-.006,.6,-.8),(w-.072,d-.072,.10,z0+h-.030,0,-1),(w-.11,d-.11,.10,z0+.10,.1,-1),(w-.17,d-.17,.09,z0+.06,.7,-.7),(w-.30,d-.30,.05,z0+.05,1,-.1)]
    V,F,N,_=SC.anelli(R,14);o=corpo("vasca",V,F,N,m,"z");o.location=(x,y,0);return o
from set_scrivania import corpo
class Toe(Base):
    ACCESI=("filo_led",);svil=dict(bloom=.10,sat=1.12,contr=1.15,vign=.14,grana=.004)
    def costruisci(s):
        if s.det=="d1": return s.macro_schiuma()
        if s.det=="d3": return s.macro_teli()
        S,m,d=s.S,s.m,s.dopo;verde_fuori(S,PI/2,1.20 if d else .8,(1,.90,.76) if d else (.60,.65,.70),(.42,.64,.98) if d else (.42,.49,.56),1.2 if d else .7,1.0)
        mu=intonaco("panna",(.80,.735,.63) if d else (.46,.43,.35),3,.86,.05 if d else .16,.05 if d else .12);so=intonaco("soff",(.86,.83,.78) if d else (.50,.49,.45),4,.9,.03)
        if not d: macchia(mu,lambda t,P:rampa(t,rumore(t,2.0,6,.72,P).outputs[0],[(.44,0.),(.62,.85)]).outputs[0],(.55,.50,.40));macchia(so,lambda t,P:rampa(t,rumore(t,1.6,6,.72,P).outputs[0],[(.50,0.),(.62,.8)]).outputs[0],(.55,.49,.36))
        stanza("stanza",X0,X1,Y0,0,H,{"y1":[FI]},mu,so,.32)
        # zellige fino a 1,50 con la finestra ritagliata
        ze=piastrelle("zel",(.085,.255,.240),(.150,.355,.325),.105,.105,(.60,.58,.52),"y",.10,0.,1.) if d else piastrelle("zel_v",(.34,.33,.27),(.42,.40,.33),.150,.150,(.16,.14,.11),"y",.35,0.,.5)
        zx=piastrelle("zelx",(.085,.255,.240),(.150,.355,.325),.105,.105,(.60,.58,.52),"x",.10,0.,1.) if d else piastrelle("zelx_v",(.34,.33,.27),(.42,.40,.33),.150,.150,(.16,.14,.11),"x",.35,0.,.5)
        if not d:
            for q in(ze,zx): macchia(q,lambda t,P:rampa(t,_mat(t,"ADD",rumore(t,3.2,6,.72,P).outputs[0],_mat(t,"MULTIPLY",_mat(t,"SUBTRACT",.9,xyz(t,P)[2],cl_=True),.16)),[(.46,0.),(.70,.9)]).outputs[0],(.40,.35,.25))
        B=Costr("rivest");y=-.012
        for a,b,c,e in((X0,FI[0],0,ZT),(FI[1],X1,0,ZT),(FI[0],FI[1],0,FI[2])): B.quad((a,y,c),(b,y,c),(b,y,e),(a,y,e),ze)
        B.quad((X0+.012,Y0,0),(X0+.012,0,0),(X0+.012,0,ZT),(X0+.012,Y0,ZT),zx);B.quad((X1-.012,Y0,0),(X1-.012,0,0),(X1-.012,0,ZT),(X1-.012,Y0,ZT),zx);B.fine()
        ot=metallo("ottone_t",(.76,.55,.28),.20);ro=rov("rovere_t",(.40,.25,.135),(.62,.43,.26),(1.2,26,26),r=.42);rv=rov("rovere_tv",(.40,.25,.135),(.62,.43,.26),(26,26,1.2),r=.42);ne=mat("nero_t",(.016,.016,.017),.42);cr=metallo("cromo_t",(.80,.80,.80),.09) if d else metallo("cromo_t",(.42,.41,.38),.38)
        pr_=ot if d else mat("prof_v",(.30,.28,.24),.6)
        for a,b in((X0,FI[0]-.0),(FI[1],X1)): box("listello",((a+b)/2,-.012,ZT+.006),(b-a,.024,.012),pr_)
        box("list_x",(X0+.012,Y0/2,ZT+.006),(.024,-Y0,.012),pr_)
        inf=mat("inf_t",(.80,.77,.70),.45) if d else mat("inf_v",(.34,.31,.26),.7);infisso("fin",(FI[0],0,FI[2]),(1,0,0),FI[1]-FI[0],FI[3]-FI[2],2,inf,vetro("vetro_t",(.98,1,.99),0 if d else .3),(0,-1,0),.055,.06,arretra=.16);[box("angolo",(x_,.16,z_),(w_,.0635,.0565),inf) for x_,w_ in((FI[0]+.0275,.0565),((FI[0]+FI[1])/2,.0730),(FI[1]-.0275,.0565)) for z_ in(FI[2]+.0275,FI[3]-.0275)];box("davanz",((FI[0]+FI[1])/2,.12,FI[2]-.012),(FI[1]-FI[0]+.08,.36,.030),marmo("dav",(.74,.70,.63)) if d else inf,.004)
        if d: pav=scacchi("scacchi",(.70,.63,.52),(.125,.255,.225),.30,.16,PI/4)
        else: pav=scacchi("scacchi_v",(.36,.32,.25),(.17,.19,.165),.30,.40,PI/4);macchia(pav,lambda t,P:rampa(t,rumore(t,1.7,6,.7,P).outputs[0],[(.40,0.),(.66,.9)]).outputs[0],(.45,.38,.29))
        box("pavim",((X0+X1)/2,Y0/2,-.05),(X1-X0+.6,-Y0+.7,.10),pav);box("zocc",((X0+X1)/2,-.020,.05),(X1-X0,.022,.10),mat("zoc",(.10,.21,.19),.3) if d else inf)
        s.arredo(d,ot,ro,rv,ne,cr);(s.nuovo if d else s.vecchio)(ot,ro,rv,ne,cr)
        # il protagonista
        s.pz=TV[2]+.020;P0,T,pm=cane((TV[0]+.01,TV[1]+.03,s.pz),-1.22,1.16,not d);s.pelo=pm
        if d: ra=mat("raso",(.055,.27,.255),.30);ra.node_tree.nodes["Principled BSDF"].inputs["Sheen Weight"].default_value=.6;ra.node_tree.nodes["Principled BSDF"].inputs["Anisotropic"].default_value=.5;r2=mat("raso2",(.045,.22,.21),.34);fiocco(P0,T,ra,r2,(.137,0,.292),1.12,(0,.10,0));s.accessori(ro,ne,cr,ra,r2,ot)
        s.luci_(d)
    def arredo(s,d,ot,ro,rv,ne,cr):
        # mobile della vasca a doghe, vasca, rubinetteria
        sm_=mat("smalto",(.86,.85,.82),.07,0,1) if d else mat("smalto_v",(.52,.50,.43),.25,0,.4)
        if not d: macchia(sm_,lambda t,P:rampa(t,rumore(t,6,6,.74,P).outputs[0],[(.48,0.),(.64,.9)]).outputs[0],(.42,.34,.22))
        lg=rv if d else pbr("lam_v","Wood066",1.0,(.55,.48,.42),r=.6,mult=.8,sat=.5);B=Costr("mobile");B.box((VX,VY,.285),(1.06,.56,.47),ne);n=34
        for i in range(n):
            if not d and i in(9,10,23): continue
            k=len(B.uv);B.box((VX-.545+1.09*(i+.5)/n,VY-.295,.285),(.024,.020,.47),lg,0,0 if d else .012*math.sin(i*5));B.uv[k:]=[((i*.37)%1,(i*.61)%1)]*(len(B.uv)-k)
            if i<17: k=len(B.uv);B.box((VX+.545,VY-.285+.57*(i+.5)/17,.285),(.020,.024,.47),lg);B.uv[k:]=[((i*.31)%1,(i*.47)%1)]*(len(B.uv)-k)
        q=B.fine();k=q.modifiers.new("b","BEVEL");k.width=.002;k.segments=2;vasca(VX,VY,sm_)
        me=ot if d else cr;tubo("colonna",[(VX-.02,-.055,1.10),(VX-.02,-.055,2.02)],.011,me);[cil("att",(VX-.02,-.030,z),.012,.06,me,20).__setattr__("rotation_euler",(PI/2,0,0)) for z in(1.12,2.0)];q=sol("misc",.26,.075,.055,.026,.010,me,asse="z",c=(VX-.02,-.075,1.12));[tor("man",[(0,.030),(.020,.029),(.024,.024),(.024,0),(0,0)],me,32,(VX-.02+a,-.075,1.12)).__setattr__("rotation_euler",(0,PI/2*(1 if a>0 else -1),0)) for a in(-.13,.13)]
        Q=vuoto("doccetta",(VX-.02,-.105,1.90),(-.62 if d else -1.15,0,.12));figlio(tubo("d_m",cur([(0,0,-.17),(0,.004,-.06),(0,0,.02)],12),.0125,me),Q);figlio(tor("d_t",[(0,.030),(.020,.028),(.044,.012),(.047,.004),(.045,0),(0,.001)],me,48,(0,-.028,.045)),Q).rotation_euler=(PI/2-.25,0,0);cil("supp",(VX-.02,-.080,1.80),.018,.045,me,24)
        tubo("fless",cur([(VX-.02,-.17,1.76),(VX+.02,-.22,1.50),(VX+.10,-.24,1.18),(VX+.13,-.20,1.02),(VX+.09,-.12,1.02),(VX+.03,-.085,1.09)],50),.0075,me);tubo("bocca",cur([(VX-.02,-.10,1.10),(VX-.02,-.20,1.10),(VX-.02,-.225,1.06)],14),.012,me)
        # tavolo da toelettatura: piano di gomma, bordo, colonna a pompa, braccio
        x,y,z=TV;gm=mat("gomma_t",(.060,.075,.072) if d else (.05,.048,.043),.62);b=gm.node_tree.nodes["Principled BSDF"];t=gm.node_tree;w=t.nodes.new("ShaderNodeTexVoronoi");w.inputs["Scale"].default_value=95;w.inputs["Randomness"].default_value=0;t.links.new(t.nodes.new("ShaderNodeTexCoord").outputs["Object"],w.inputs["Vector"]);bu=t.nodes.new("ShaderNodeBump");bu.invert=True;bu.inputs["Strength"].default_value=.5;bu.inputs["Distance"].default_value=.0025;t.links.new(w.outputs["Distance"],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"])
        sol("piano_t",1.02,.60,.020,.060,.005,gm,asse="z",c=(x,y,z+.010));sol("piano_l",1.03,.61,.026,.064,.004,ro if d else bpy.data.materials["lam_v"],asse="z",c=(x,y,z-.014));tubo("bordo_t",[tuple(q)+(z+.004,) for q in SC._rr(1.034,.614,.066,12)[0]+np.array([x,y])],.0065,cr,chiuso=True)
        tor("base_t",[(0,.03),(.08,.03),(.12,.026),(.27,.018),(.31,.010),(.315,0),(0,0)],ne,80,(x,y,0));tor("col_t",[(.070,.02),(.066,.04),(.055,.05),(.055,.42),(.050,.43),(.036,.435),(.036,.70),(.10,.745),(.10,.765),(0,.765)],cr,56,(x,y,0));tubo("ped",cur([(x,y,.10),(x-.12,y-.16,.09),(x-.20,y-.27,.060)],12),.012,cr);sol("ped_p",.10,.055,.014,.015,.005,ne,asse="z",c=(x-.21,y-.285,.062),rz=.6)
        bx=x+.475;box("morsa",(bx+.01,y+.18,z),(.05,.06,.075),ne,.008);tubo("braccio",cur([(bx+.01,y+.18,z-.02),(bx+.01,y+.18,z+.55),(bx+.01,y+.18,z+.70),(bx-.02,y+.18,z+.775),(bx-.12,y+.17,z+.80),(bx-.27,y+.16,z+.80)],50),.0105,cr);sfera("tappo",(bx-.27,y+.16,z+.80),.0125,ne,20);tubo("cappio",cur([(bx-.24,y+.16,z+.79),(bx-.245,y+.155,z+.70),(bx-.275,y+.14,z+.60),(bx-.24,y+.13,z+.545),(bx-.205,y+.14,z+.60),(bx-.238,y+.155,z+.69)],40),.0042,mat("cappio_m",(.70,.36,.04) if d else (.20,.13,.06),.6))
    def nuovo(s,ot,ro,rv,ne,cr):
        sp=[tela("sp_panna",(.80,.73,.61),320,.95,1.4),tela("sp_acqua",(.18,.40,.37),320,.95,1.4),tela("sp_miele",(.74,.43,.11),320,.95,1.4)]
        # mensola con flaconi e teli arrotolati
        for z,x,L_ in((1.72,-1.72,.86),(2.12,-1.72,.86)):
            sol("mensola",L_,.22,.034,.006,.003,ro,asse="z",c=(x,-.12,z));[tubo("st",[(x+a,-.004,z-.10),(x+a,-.012,z-.024),(x+a,-.20,z-.022)],.005,ot) for a in(-.34,.34)]
        cf=[mat("fl_a",(.80,.72,.58),.35,0,.3),ambra("fl_b",(.60,.22,.03)),mat("fl_c",(.12,.27,.25),.35,0,.3),mat("fl_d",(.74,.43,.11),.35,0,.3)];r=random.Random(4);et=mat("eti_t",(.80,.76,.68),.7)
        for i,x in enumerate(np.linspace(-2.05,-1.36,8)): flacone((0,0,4,1,0,3,0,2)[i],(x,-.13,1.737),(.21,.21,.23,.14,.19,.18,.21,.12)[i],cf[(1,0,2,1,3,0,2,3)[i]],(ne,ot)[i%2],et if i%3==0 else None,-1.5+r.uniform(-.4,.4))
        for i,x in enumerate((-2.02,-1.885,-1.75,-1.95,-1.82)):
            sv=[(.0,-.10),(.050,-.10),(.062,-.092),(.064,0),(.062,.092),(.050,.10),(0,.10)];q=tor("rotolo",sv,sp[(0,1,0,2,0)[i]],40,(x,-.13,2.137+.064+(.112 if i>2 else 0)));q.rotation_euler=(PI/2,i,0)
            sv=[];[sv.append((x+(.008+.0085*a/6.28)*math.cos(a),-.2315,2.201+(.112 if i>2 else 0)+(.008+.0085*a/6.28)*math.sin(a))) for a in np.linspace(0,36,140)];tubo("spir",sv,.0026,sp[(0,1,0,2,0)[i]])
        gambi("edera",(-1.47,-.13,2.14),.30,(.07,.13,.05),16,6,.045,1.1)
        # telo sulla vasca, carrello a destra, pianta, globi
        drappo("telo_v",(VX+.30,VY-.330,.948),.34,.16,.36,sp[2],2,r=.016)
        cx,cy=2.18,-1.05;B=Costr("carrello")
        for a in(-.24,.24):
            for b in(-.17,.17): B.cil((cx+a,cy+b,.06),(cx+a,cy+b,.90),.010,ot,14);B.cil((cx+a,cy+b-.010,.03),(cx+a,cy+b+.010,.03),.030,ne,20)
        B.fine();[sol("rip",.52,.38,.024,.02,.004,ro,asse="z",c=(cx,cy,z)) for z in(.24,.56,.88)]
        for i in range(4): asciug("tl",(cx-.09,cy-.13,.892+.052*i),.28,.25,.013,sp[(0,1,0,2)[i]],i)
        for i in range(3): asciug("tl2",(cx,cy-.13,.572+.052*i),.36,.25,.013,sp[(1,0,0)[i]],i+5)
        for i in range(4): flacone((0,0,4,0)[i],(cx-.17+.11*i,cy-.05,.252),.22,cf[(0,1,2,3)[i]],ne,None,-1.6)
        flacone(0,(cx+.15,cy-.06,.892),.21,cf[1],ne,et,-1.8);cot=mat("cotto_t",(.50,.225,.115),.75);_pianta((2.24,-.36,0),1.35,cot,mat("fo_t",(.030,.090,.038),.38,0,.12),random.Random(4),24);tor("vaso_d",[(0,0),(.05,0),(.062,.09),(.066,.095),(.062,.105),(.05,.09),(0,.085)],cot,48,(1.72,.06,1.003));gambi("erba_d",(1.72,.06,1.09),.26,(.09,.15,.05),16,8,.040,.6)
        op=emis("opale_t",(1,.90,.76),3.2)
        for x in(-1.40,-.55): sfera("globo",(x,-.62,2.32),.095,op,36);tubo("gl_a",[(x,-.62,2.41),(x,-.62,H)],.0045,ot);tor("gl_c",[(0,.100),(.034,.096),(.044,.080),(0,.078)],ot,40,(x,-.62,2.32));q=luce("gl_l","POINT",(x,-.62,2.32),7,(1,.84,.62),.09);q.visible_camera=False;q.visible_glossy=False
        # ganci con guinzagli
        sol("gancera",.62,.055,.020,.01,.003,ro,asse="z",c=(-.02,-.018,1.98)).rotation_euler=(PI/2,0,0)
        for i,x in enumerate((-.24,-.09,.06,.21)):
            tor("pomo",[(0,.040),(.010,.039),(.012,.034),(.006,.020),(.006,0)],ot,28,(x,-.026,1.98)).rotation_euler.x=PI/2
            if i in(0,1,3): h_=(.42,.30,.36)[(0,1,0,2)[i]];tubo("guinz",cur([(x-.006,-.050,1.985),(x-.030,-.050,1.985-h_*.5),(x-.014,-.045,1.985-h_),(x+.020,-.045,1.985-h_*.96),(x+.030,-.050,1.985-h_*.45),(x+.006,-.052,1.985)],40),.0045,(bpy.data.materials["fl_d"],bpy.data.materials["fl_c"],ne,cot)[i])
        li=lino_tenda("lino_t",(.88,.82,.72),.6);o=tenda2("tendina",FI[0]+.03,FI[1]-.03,.045,FI[3]-.02,li,11,.020,0,2,z0=FI[3]-.42);tubo("bacch",[(FI[0],.045,FI[3]-.03),(FI[1],.045,FI[3]-.03)],.007,ot)
    def accessori(s,ro,ne,cr,ra,r2,ot):
        """sul piano: spazzola, rocchetto di nastro, forbici chiuse, fiocco di scorta"""
        z=s.pz;go=mat("cuscinetto",(.55,.22,.16),.45);spazzola("spazz",(TV[0]-.30,TV[1]-.165,z),(0,0,.52),rov("rov_sp",(.34,.18,.085),(.55,.34,.18),(1.5,34,34),r=.32,coat=.3),go,metallo("aghi_m",(.80,.80,.80),.12),s.pelo if s.det=="d2" else None,1.25)
        x,y=TV[0]+.315,TV[1]-.13;tor("rocc",[(0,.034),(.030,.034),(.030,.031),(.012,.031),(.012,.003),(.030,.003),(.030,0),(0,0)],ro,48,(x,y,z));tor("nastro",[(.012,.0035),(.0265,.0035),(.0268,.017),(.0265,.0305),(.012,.0305)],ra,56,(x,y,z));P=cur([(x+.026,y-.004,0),(x+.030,y-.05,0),(x-.005,y-.10,0),(x-.055,y-.09,0),(x-.080,y-.12,0)],50);Z=[.004+.010*abs(math.sin(i*.16)) *(1-i/50) for i in range(50)];V=[(a,b,z+q+k) for (a,b,_),q in zip(P,Z) for k in(0,.024)];o=mesh("nastro_l",V,[(2*i,2*i+2,2*i+3,2*i+1) for i in range(49)],ra,liscio=True);k=o.modifiers.new("s","SOLIDIFY");k.thickness=.0008
    def vecchio(s,ot,ro,rv,ne,cr):
        sc=schiuma_m();bo=bolla_m();g=np.random.default_rng(2);w,d_=1.10,.60
        o,alt=cumulo("schiuma_v",VX-w/2,VX+w/2,VY-d_/2,VY+d_/2,.905,.17,sc,3);P=[];R=[]
        for i in range(520): x,y=VX+g.uniform(-.48,.48),VY+g.uniform(-.25,.25);r_=.004+.017*g.random()**3;P.append((x,y,float(alt(np.array([x]),np.array([y]))[0])+r_*.4));R.append(r_)
        # colata dal bordo, schiuma per terra e sul tavolo
        for x,y,z,a,b,h_ in((VX+.18,VY-.375,.0,.62,.26,.055),(VX+.62,VY-.55,0,.40,.30,.05),(TV[0]-.30,TV[1]-.10,TV[2]+.018,.22,.16,.030),(TV[0]+.33,TV[1]-.02,TV[2]+.018,.20,.18,.026),(-.45,-1.75,0,.34,.24,.030)):
            f=lambda X,Y,x=x,y=y,a=a,b=b:np.clip(1.25-((X-x)/(a/2))**2-((Y-y)/(b/2))**2+.35*np.sin(X*17+y*9)*np.sin(Y*19+x*7),0,1)**.5;o,al=cumulo("sch_t",x-a/2-.03,x+a/2+.03,y-b/2-.03,y+b/2+.03,z,h_,sc,int(abs(x*100)),.007,f)
            for i in range(60): u,v=x+g.normal(0,a*.24),y+g.normal(0,b*.24);r_=.003+.012*g.random()**3;P.append((u,v,max(z,float(al(np.array([u]),np.array([v]))[0]))+r_*.5));R.append(r_)
        C=[];Q=[]
        for i in range(190): u=g.random()**1.4;x=VX+.10+g.normal(0,.10*(1-.5*u));r_=(.046-.022*u)*g.uniform(.6,1.2);C.append((x,VY-.345-.004*g.random(),.945-.46*u));Q.append(r_)
        grumo("colata",C,Q,sc,.009,4)
        for i in range(46): P.append((g.uniform(-1.5,.95),g.uniform(-1.9,-.3),g.uniform(1.05,2.1)));R.append(g.uniform(.006,.022))
        q=palle("bolle",P,R,bo,20);q.visible_shadow=False;s.via.append(q)
        po=mat("pozza",(.15,.155,.145),.04,0,.6)
        for k,(x,y,a,b) in enumerate(((-.60,-1.62,.34,.17),(-1.05,-1.10,.26,.13),(.95,-2.25,.34,.18),(-.15,-2.45,.24,.12))): V=[(x+a*(1+.20*math.sin(3*q+k)+.10*math.sin(5*q+2*k))*math.cos(q),y+b*(1+.22*math.sin(4*q+k))*math.sin(q),.0018) for q in np.linspace(0,2*PI,72)[:-1]];mesh("pozza",V,[tuple(range(len(V)))],po)
        t1,t2,t3=[tela("st%d"%i,c,300,.95,1.3,.004) for i,c in enumerate(((.46,.42,.35),(.22,.30,.30),(.38,.25,.14)))]
        straccio("s1",(-.30,-2.30,0),.72,.56,t1,2,.16,.4);straccio("s2",(1.10,-1.75,0),.60,.48,t2,5,.15,-.5);straccio("s3",(-1.35,-1.55,0),.62,.50,t3,8,.15,1.1);drappo("dr1",(VX-.22,VY-.338,.95),.46,.18,.52,t2,4,r=.020);drappo("dr2",(TV[0]+.30,TV[1]-.300,TV[2]+.024),.34,.17,.36,t1,7,r=.012)
        # mensola storta con flaconi, secchio, cartone alla finestra, peli tagliati
        lm=bpy.data.materials["lam_v"];q=sol("mens_v",.86,.22,.030,.004,.002,lm,asse="z",c=(-1.72,-.12,1.72));q.rotation_euler.y=.035;r=random.Random(6);cs=[mat("fv%d"%i,c,.45) for i,c in enumerate(((.40,.37,.31),(.14,.17,.18),(.36,.20,.09)))]
        for i,x in enumerate((-2.05,-1.93,-1.80,-1.66,-1.52,-1.40)):
            q=flacone((0,3,4,0,2,0)[i],(x,-.12,1.738-(x+1.72)*.035),.19,cs[i%3],ne,None,r.uniform(0,6))
            if i==3: q.rotation_euler=(PI/2,0,1.2);q.location.z+=.030
        for i,(x,y,rz) in enumerate(((.62,-1.72,.6),(-.62,-2.05,2.2),(.10,-.55,1.))): q=flacone(0,(x,y,(TV[2]+.052) if i==0 else .034),.20,cs[i],ne,None);q.rotation_euler=(PI/2,0,rz)
        zi=mat("zinco_t",(.36,.38,.39),.40,.9);tor("secchio",[(0,.004),(.105,.004),(.110,0),(.112,.01),(.150,.27),(.156,.275),(.152,.28),(.146,.272),(.108,.012),(0,.010)],zi,56,(1.42,-1.10,0));tubo("manico",cur([(1.27,-1.10,.262),(1.30,-1.20,.20),(1.42,-1.265,.18),(1.54,-1.20,.20),(1.57,-1.10,.262)],20),.004,zi);cumulo("sch_s",1.29,1.55,-1.23,-.97,.24,.07,sc,9,.007,lambda X,Y:np.clip(1.1-((X-1.42)/.135)**2-((Y+1.10)/.135)**2,0,1)**.5)
        ca=pelo_m("tagliati",(.09,.060,.036),(.30,.21,.13),.25,16,.5,.15);ciocche("peli_t",[(.45,-2.10,1.6),(.05,-1.95,1.),(.95,-1.35,1.),(-.75,-1.9,.6),(1.6,-1.9,.6),(.6,-2.6,.6)],16000,ca,.16,.045,4,.00034);tubo("cavo",cur([(-.70,-.95,H),(-.69,-.95,2.6),(-.71,-.95,2.36)],12),.0035,ne);cil("port",(-.71,-.95,2.335),.018,.06,ne,20);sfera("bulbo",(-.71,-.95,2.275),.034,mat("bulbo_s",(.55,.55,.50),.08,0,1),24)
        ka=pbr("cart_t","Cardboard004",.8,mult=.8);box("sc1",(2.18,-.50,.19),(.56,.44,.38),ka,rz=.12);box("sc2",(2.16,-.48,.51),(.40,.36,.26),ka,rz=-.2);B=Costr("rullo");B.box(((FI[0]+FI[1])/2,.05,FI[3]-.22),(FI[1]-FI[0]-.04,.004,.46),mat("rullo_m",(.42,.38,.29),.8),0,.02);B.cil((FI[0]+.02,.05,FI[3]-.02),(FI[1]-.02,.05,FI[3]-.02),.022,ne,16);B.fine()
    def luci_(s,d):
        if d: s.sole=sole("sole",(-.56,-.76,-.37),17,(1,.83,.61),.8)
        c=(1,.95,.88) if d else (.78,.88,1);s.L("fin","AREA",((FI[0]+FI[1])/2,-.10,1.75),44 if d else 50,(1,.94,.86) if d else c,1.5,1.4,guarda=(.2,-2.0,.8),lucida=False);s.L("soffo","AREA",(.1,-2.3,2.76),25 if d else 22,(1,.91,.80) if d else c,4.2,3.2,guarda=(.1,-2.2,0),lucida=False);s.L("fronte","AREA",(-1.5,-4.4,2.1),25 if d else 21,(1,.92,.82) if d else (.92,.95,1),1.8,1.5,guarda=(TV[0],TV[1],1.0),lucida=True);s.L("bordo","AREA",(1.7,-1.0,1.9),9 if d else 6,(1,.84,.62) if d else c,.5,.7,guarda=(TV[0],TV[1],1.1),lucida=False)
    # ------------------------------------------------ macro
    def macro_schiuma(s):
        """schiuma sul bordo della vasca, bolle grandi e piccole, doccetta e zellige fuori fuoco"""
        S=s.S;mondo(S,A+"/hdri/apartment.exr",.55);ze=piastrelle("zel_m",(.085,.255,.240),(.150,.355,.325),.105,.105,(.60,.58,.52),"y",.10,0.,1.);box("par",(0,.62,.2),(4,.02,3),ze);sm_=mat("smalto_m",(.86,.85,.82),.06,0,1);ot=metallo("ot_t",(.78,.55,.27),.16);vasca(0,.20,sm_,-.42,1.30,.62,.42)
        sc=schiuma_m("sch_m",420,True);sc.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value=(1,.99,.97,1);sc.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value=.16;bo=bolla_m();g=np.random.default_rng(6);f=lambda X,Y:np.clip(1.15-((X+.02)/.345)**4-((Y-.155)/.222)**4,0,1)**.5;o,alt=cumulo("sch",-.40,.36,-.075,.40,-.030,.100,sc,12,.0045,f);C=[];Q=[]
        P=[];R=[]
        for i in range(7000):
            x,y=g.uniform(-.34,.30),g.uniform(-.055,.33);r_=.0012+.0065*g.random()**3;z=float(alt(np.array([x]),np.array([y]))[0]);P.append((x,y,z+r_*g.uniform(-.2,.7)));R.append(r_)
        k=0;big=[]
        while len(big)<80 and k<6000:
            k+=1;x,y=g.uniform(-.26,.24),g.uniform(-.045,.20);r_=.007+.024*g.random()**2.6;z=float(alt(np.array([x]),np.array([y]))[0])+r_*.55
            if all((x-a)**2+(y-b)**2+(z-c)**2>(r_+e)**2*.72 for a,b,c,e in big): big.append((x,y,z,r_))
        for a in((-.150,-.06,.205,.020),(.115,-.05,.235,.013),(.035,.02,.285,.026),(.185,.05,.190,.009),(-.065,-.09,.255,.008),(-.215,.05,.27,.012)): big.append(a)
        q=palle("bolline",P,R,bo,12);q.visible_shadow=False;q=palle("bolle",[b[:3] for b in big],[b[3] for b in big],bo,64);q.visible_shadow=False
        Q=vuoto("docc",(.235,.30,.150),(.25,-.75,.2),s=1.1);figlio(tubo("d_m",cur([(0,0,-.17),(0,.004,-.06),(0,0,.02)],12),.0125,ot),Q);figlio(tor("d_t",[(0,.030),(.020,.028),(.044,.012),(.047,.004),(.045,0),(0,.001)],ot,48,(0,-.028,.045)),Q).rotation_euler=(PI/2-.25,0,0);r=random.Random(3);B=Costr("gocce");ac=mat("acqua",(1,1,1),.0,0,0,None,0,1,1.33)
        for i in range(0): x,z=r.uniform(-.34,.34),r.uniform(-.24,-.04);r_=.0008+.0026*r.random()**3;B.giro([(0,-r_*.5),(r_*.6,-r_*.4),(r_*.93,-r_*.1),(r_,0)][::-1],ac,10,(x,-.1095,z),"y")
        s.L("contro","AREA",(.75,.45,.62),26,(1,.84,.62),.5,.5,guarda=(0,.05,.05));s.L("sx","AREA",(-.85,-.55,.55),17,(.97,.98,1),.6,.8,guarda=(0,.05,.03));s.L("davanti","AREA",(.25,-1.1,.42),9,(1,.98,.95),.5,.4,guarda=(0,0,0));s.L("alto","AREA",(0,-.1,1.0),8,(1,.96,.9),.8,.6,guarda=(0,.1,0))
    def macro_teli(s):
        """pila di teli di spugna con i ricci veri, legata col nastro di raso, rametto"""
        S=s.S;mondo(S,A+"/hdri/apartment.exr",.45);ze=piastrelle("zel_m",(.085,.255,.240),(.150,.355,.325),.105,.105,(.60,.58,.52),"y",.10,0.,1.);box("par",(0,.55,.3),(4,.02,3),ze);ro=rov("rov_m",(.40,.25,.135),(.62,.43,.26),(1.2,26,26),r=.40);sol("piano",2.2,.62,.040,.006,.004,ro,asse="z",c=(0,.12,-.020));CO=[(.80,.72,.60),(.17,.39,.36),(.78,.70,.58),(.74,.41,.10)];z=0;rr=[(-.004,.01),(.006,-.015),(-.002,.008),(.004,-.03)];TT=[.0165,.0150,.0160,.0145]
        for i,c in enumerate(CO):
            m=tela(f"sp{i}",c,320,.95,.8);w,d_=(.340,.335,.330,.300)[i],(.235,.23,.23,.215)[i];o=asciug(f"t{i}",(rr[i][0],-.115+.006*i,z),w,d_,TT[i],m,i*3+1,rr[i][1]);N=62000;P,Nn=campiona(o,N*3,i);k=(P[:,1]<.13)&((Nn[:,2]>-.35));P,Nn=P[k][:N],Nn[k][:N];Q=pettina(P,Nn,np.full(len(P),.0052),16000,8,.72,(.0011,1.0),.55,.35,None,0,i,60);pm=pelo_m(f"ric{i}",tuple(x*.80 for x in c),tuple(min(1,x*1.18) for x in c),.38,30,.9,.22,.05);h=capelli(f"ricci{i}",Q,.00021,pm,.85);h.location=o.location;h.rotation_euler=o.rotation_euler;z+=4*TT[i]+.0028
        # nastro in croce sulla pila col fiocco davanti
        ra=mat("raso",(.055,.27,.255),.28);b=ra.node_tree.nodes["Principled BSDF"];b.inputs["Sheen Weight"].default_value=.5;b.inputs["Anisotropic"].default_value=.5;r2=mat("raso2",(.045,.22,.21),.32);zt=z+.0035;pt=[(.012,.115),(.05,.118),(.12,.112),(.19,.10),(.0,0)];L=[(-.1295,.001),(-.1310,.030),(-.1240,.064),(-.1290,.095),(-.1235,.128),(-.1270,.165),(-.1225,.200),(-.1190,.225),(-.105,zt-.001),(-.085,zt+.001),(0,zt),(.10,zt-.001),(.120,zt-.02)];L=cur([(0,)+q for q in L],90);V=[(x+.052,q[1]-.0035,q[2]) for q in L for x in(-.0125,.0125)];o=mesh("nas",V,[(2*i,2*i+1,2*i+3,2*i+2) for i in range(len(L)-1)],ra,liscio=True);k=o.modifiers.new("s","SOLIDIFY");k.thickness=.0010
        Q=fiocco(None,None,ra,r2,(.052,-.133,.150),1.45,(0,0,-PI/2));go=mat("cuscin",(.55,.22,.16),.45);am=ambra("am_t",(.60,.20,.03));flacone(0,(-.235,.115,0),.215,am,mat("ne_m",(.014,.014,.015),.38),mat("eti_m",(.78,.72,.62),.75),-1.9);flacone(4,(.250,.150,0),.235,mat("pan",(.80,.72,.60),.4),metallo("ot_m",(.78,.55,.27),.17));gambi("euc",(-.03,-.03,z+.006),.24,(.09,.13,.09),7,3,.025,.12).rotation_euler=(1.45,0,1.25)
        sp_=spazzola("sp",(.185,-.150,0),(0,0,2.55),rov("rov_sp",(.34,.18,.085),(.55,.34,.18),(1.5,34,34),r=.32,coat=.3),go,metallo("aghi_m",(.80,.80,.80),.12),None,1.0)
        s.L("sole_m","SPOT",(1.25,-.75,.95),92,(1,.82,.58),.03,guarda=(0,0,.10),spot=36,blend=.6);s.L("sx","AREA",(-.85,-.60,.60),9,(.86,.94,1),.6,.8,guarda=(0,0,.1));s.L("retro","AREA",(-.5,.40,.75),8,(1,.90,.76),.5,.4,guarda=(0,.05,.1));s.L("fr","AREA",(.1,-1.2,.5),2.2,(1,.95,.9),.5,.5,guarda=(0,0,.1))
def camere(s,b):
    s.tg=.21 if s.dopo else .115
    if not s.dopo: s.svil=dict(s.svil,sat=1.02,contr=1.2,bloom=.08,vign=.30)
    if b=="v": s.cam_((.60,-3.66,1.30),9.0,38.5,(0,-.040))
    elif b=="l": s.cam_((.60,-3.66,1.30),7,28,(0,-.045))
    elif b=="d1": s.tg=.36;s.cam_((-.02,-.80,.275),lens=60,mirino=(-.012,.05,.108),f=5,fuoco=(-.02,-.03,.07))
    elif b=="d2": s.tg=.20;s.cam_((TV[0]-.42,TV[1]-.98,1.16),lens=43,mirino=(TV[0]-.105,TV[1]-.05,1.045),f=2.8,fuoco=(TV[0]-.22,TV[1]-.13,.87))
    elif b=="d3": s.tg=.20;s.cam_((.13,-.80,.300),lens=55,mirino=(.008,-.01,.110),f=4,fuoco=(.03,-.13,.12))
def toppa(viste):
    """rifa' solo gli angoli della finestra e li cuce negli exr gia' resi"""
    from bpy_extras.object_utils import world_to_camera_view as W2
    for v in viste:
        s=Toe(v.startswith("dopo"));b="l" if v.endswith("_l") else "v";camere(s,b);S=s.S;R=S.render;w,h=MIS[b];R.resolution_x,R.resolution_y=w,h;S.cycles.time_limit=45;bpy.context.view_layer.update();f=f"{R_}/resa/toelettatura_{v}.exr";A_=leggi(f).copy()
        for z in(FI[2]+.03,FI[3]-.03):
            q=[W2(S,s.cam,Vector((x,.13,z+d))) for x in(FI[0],FI[1]) for d in(-.045,.045)];x0,x1=max(0,min(p.x for p in q)-.012),min(1,max(p.x for p in q)+.012);y0,y1=max(0,min(p.y for p in q)-.008),min(1,max(p.y for p in q)+.008)
            if x1<=x0 or y1<=y0: continue
            R.use_border=True;R.use_crop_to_border=False;R.border_min_x,R.border_max_x,R.border_min_y,R.border_max_y=x0,x1,y0,y1;t=f"/dev/shm/pt_top{os.getpid()}.exr";R.filepath=t;bpy.ops.render.render(write_still=True);B_=leggi(t);os.remove(t);Y,X=np.mgrid[0:h,0:w];inf_=1e9;m=np.minimum(np.minimum(X-x0*w if x0>0 else inf_,x1*w-X if x1<1 else inf_),np.minimum(Y-(1-y1)*h if y1<1 else inf_,(1-y0)*h-Y if y0>0 else inf_));m=np.clip((m-2)/6,0,1)[...,None];A_=A_*(1-m)+B_*m
        g=np.ones((h,w,4),np.float32);g[...,:3]=A_;i=bpy.data.images.new("cucita",w,h,float_buffer=True,alpha=False);i.colorspace_settings.name="Non-Color";i.pixels.foreach_set(g[::-1].ravel());f2=f.replace(".exr","_t.exr");i.filepath_raw=f2;i.file_format="OPEN_EXR";i.save()
        l=np.exp(np.log(np.maximum(A_@np.array([.2126,.7152,.0722],np.float32),1e-3)).mean());salva(sviluppa(f2,**dict(s.svil,esp=float(np.log2(s.tg/l)))),f"{R_}/web/m/toelettatura/{v}.webp",230)
if __name__=="__main__" and sys.argv[1:2]==["toppa"]: toppa(sys.argv[2:])
elif __name__=="__main__": lavora2("toelettatura",Toe,camere,1.6,6.5,[a for a in sys.argv[1:] if a!="--"])
