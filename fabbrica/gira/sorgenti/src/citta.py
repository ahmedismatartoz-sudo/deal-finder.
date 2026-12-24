from comune_v1 import *
class Citta:
    """citta' di notte dall'alto: isolati, finestre accese, strade con traffico, foschia"""
    def __init__(s,w,h,sp):
        S=s.S=reset();cicli(S,w,h,sp,blur=False);S.cycles.max_bounces=3;mondo(S,None,1,(.006,.011,.024));r=random.Random(11)
        c=bpy.data.cameras.new("c");s.cam=link(bpy.data.objects.new("c",c));S.camera=s.cam;c.clip_end=5000
        asf=pavimento("asf",(.010,.010,.012),6,giunti=False);mesh("terra",[(-1500,-1500,0),(1500,-1500,0),(1500,1500,0),(-1500,1500,0)],[(0,1,2,3)],asf)
        # facciata: griglia di finestre accese a caso, fatta in coordinate del mondo
        def facciata(n,tinta,acc,seme):
            m,t,b=nodi(n);b.inputs["Base Color"].default_value=(*tinta,1);b.inputs["Roughness"].default_value=.6;g=t.nodes.new("ShaderNodeNewGeometry");sp_=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g.outputs["Position"],sp_.inputs[0]);nn=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g.outputs["True Normal"],nn.inputs[0])
            def M(op,a,b_=None,cl=False):
                k=t.nodes.new("ShaderNodeMath");k.operation=op;k.use_clamp=cl
                for i,v in enumerate((a,b_)):
                    if v is None: continue
                    if isinstance(v,(int,float)): k.inputs[i].default_value=v
                    else: t.links.new(v,k.inputs[i])
                return k.outputs[0]
            u=M("ADD",M("MULTIPLY",sp_.outputs[0],M("ABSOLUTE",nn.outputs[1])),M("MULTIPLY",sp_.outputs[1],M("ABSOLUTE",nn.outputs[0])));uu=M("DIVIDE",u,2.1);vv=M("DIVIDE",sp_.outputs[2],3.0)
            fu,fv=M("FRACT",uu),M("FRACT",vv);dentro=M("MULTIPLY",M("MULTIPLY",M("GREATER_THAN",fu,.24),M("LESS_THAN",fu,.76)),M("MULTIPLY",M("GREATER_THAN",fv,.28),M("LESS_THAN",fv,.80)));dentro=M("MULTIPLY",dentro,M("LESS_THAN",M("ABSOLUTE",nn.outputs[2]),.5))
            cb=t.nodes.new("ShaderNodeCombineXYZ");t.links.new(M("FLOOR",uu),cb.inputs[0]);t.links.new(M("FLOOR",vv),cb.inputs[1]);t.links.new(M("ADD",M("MULTIPLY",M("ABSOLUTE",nn.outputs[0]),37.),seme),cb.inputs[2]);wn=t.nodes.new("ShaderNodeTexWhiteNoise");t.links.new(cb.outputs[0],wn.inputs[0])
            ac=M("LESS_THAN",wn.outputs[0],acc);sc=t.nodes.new("ShaderNodeSeparateColor");t.links.new(wn.outputs[1],sc.inputs[0]);ra=rampa(t,sc.outputs[1],[(0,(1,.50,.18)),(.55,(1,.70,.38)),(.8,(1,.86,.66)),(1,(.62,.80,1))]);t.links.new(ra.outputs[0],b.inputs["Emission Color"]);t.links.new(M("MULTIPLY",M("MULTIPLY",dentro,ac),M("ADD",M("MULTIPLY",sc.outputs[2],4.5),.8)),b.inputs["Emission Strength"]);m.cycles.emission_sampling="NONE";return m
        fac=[facciata(f"fac{i}",c_,a,i*7.) for i,(c_,a) in enumerate((((.045,.040,.036),.30),((.03,.032,.038),.42),((.06,.05,.042),.22),((.022,.026,.034),.55)))]
        tet=muro("tetto",(.028,.027,.027),.3);lam=emis("lamp",(1,.60,.26),26);bia=emis("bia",(1,.95,.86),30);ros=emis("ros",(1,.05,.025),20);ins=[emis(f"ins{i}",c_,9) for i,c_ in enumerate(((.15,.4,1),(1,.9,.8),(.2,.8,1)))]
        for m in[lam,bia,ros]+ins: m.cycles.emission_sampling="NONE"
        P=62;LS=18
        for i in range(-9,10):
            for j in range(-3,15):
                x0,y0=i*P,j*P;centro=max(0,1-math.hypot(i,j-6)/8)
                k=r.choice((1,2,2,3));nn=k
                for a in range(nn):
                    for b_ in range(nn):
                        if r.random()<.08: continue
                        L1=(P-LS)/nn;hh=r.uniform(9,22)+(r.random()<.30*centro+.03)*r.uniform(18,62);x=x0-(P-LS)/2+L1*(a+.5);y=y0-(P-LS)/2+L1*(b_+.5);wx,wy=L1*r.uniform(.78,.96),L1*r.uniform(.78,.96)
                        box("pal",(x,y,hh/2),(wx,wy,hh),r.choice(fac));box("tet",(x,y,hh+.15),(wx+.5,wy+.5,.5),tet)
                        for _ in range(r.randint(1,4)): box("cond",(x+r.uniform(-.3,.3)*wx,y+r.uniform(-.3,.3)*wy,hh+1.1),(r.uniform(1,3),r.uniform(1,2.4),r.uniform(1,2.2)),tet)
                        if hh>42: sfera("ros",(x,y,hh+5),.45,ros,8);cil("ant",(x,y,hh+2.5),.08,5,tet,6)
                        if r.random()<.05: box("ins",(x,y-wy/2-.2,hh*.8),(wx*.5,.2,1.6),r.choice(ins))
        sl=sfera("l0",(0,0,-50),1,lam,8).data;sb=sfera("b0",(0,0,-50),1,bia,8).data;sr=sfera("r0",(0,0,-50),1,ros,8).data
        def pt(d,x,y,z,k): o=bpy.data.objects.new("pt",d);o.location=(x,y,z);o.scale=(k,)*3;link(o)
        for i in range(-9,11):
            xs=(i-.5)*P
            for q in range(-190,900,24): pt(sl,xs-7,q,7.5,.42);
            for q in range(-190,900,13):
                if r.random()<.55: pt(sb,xs-2.5+r.uniform(-.4,.4),q+r.uniform(-4,4),.9,.34)
                if r.random()<.55: pt(sr,xs+2.5+r.uniform(-.4,.4),q+r.uniform(-4,4),.9,.30)
        for j in range(-3,16):
            ys=(j-.5)*P
            for q in range(-580,580,24): pt(sl,q,ys-7,7.5,.42)
            for q in range(-580,580,15):
                if r.random()<.4: pt(sb if r.random()<.5 else sr,q+r.uniform(-4,4),ys+r.choice((-2.5,2.5)),.9,.32)
        # luce delle strade che sale, foschia lontana
        luce("alto","SUN",(0,0,300),.05,(.45,.6,1),.1);
        for i in range(-4,5):
            for j in range(0,10): luce("str","POINT",((i-.5)*P*1.0*2 if False else (i-.5)*P,(j-.5)*P,9),30000,(1,.58,.26),2.5)
        s.C=((-46,-190,118),(30,190,-6))
    def scatta(s,t,out,**k):
        mira(s.cam,*s.C,30);s.cam.data.dof.use_dof=False;return fotogramma(s.S,out,esp=.4,bloom=.13,**k)
