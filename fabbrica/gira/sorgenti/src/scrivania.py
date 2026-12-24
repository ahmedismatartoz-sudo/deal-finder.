import sys;sys.path.insert(0,sys.argv[1]);from apertura_v1 import *
class Scrivania(Film):
    """salone della scena 1 dietro, scrivania davanti. t libero 0-6 s"""
    def __init__(s,w,h,sp,blur=True,monitor="stock",telefono="tel_oggi"):
        super().__init__(w,h,sp,blur,neb=False);r=random.Random(3)
        for q in(s.i1["P"],s.lin,s.sot,s.i2["P"],s.car,s.J["P"],*[x[0] for x in s.pan]):
            for o in q.children_recursive: bpy.data.objects.remove(o,do_unlink=True)
        for o,*_ in s.K["gr"]: o.hide_render=True
        s.K["neb"].hide_render=True
        X,Z=5.7,.745
        leg,t,b=nodi("rovere");g=t.nodes.new("ShaderNodeNewGeometry");mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(26,1.6,26);t.links.new(g.outputs["Position"],mp.inputs[0]);f=rumore(t,2.2,4,.65,mp.outputs[0]);f2=rumore(t,9,4,.6,g.outputs["Position"]);r0=rampa(t,f.outputs[0],[(.30,(.030,.015,.008)),(.70,(.115,.058,.028))]);t.links.new(r0.outputs[0],b.inputs["Base Color"]);r1=rampa(t,f2.outputs[0],[(.35,.22),(.7,.42)]);t.links.new(r1.outputs[0],b.inputs["Roughness"]);bu=t.nodes.new("ShaderNodeBump");bu.inputs["Strength"].default_value=.12;bu.inputs["Distance"].default_value=.002;t.links.new(f.outputs[0],bu.inputs["Height"]);t.links.new(bu.outputs[0],b.inputs["Normal"])
        nero=mat("d_nero",(.012,.012,.013),.38);nl=mat("d_nl",(.008,.008,.009),.12,0,.8);al=mat("d_al",(.42,.43,.45),.30,1);gom=mat("d_gom",(.02,.02,.021),.7)
        box("piano",(X+.15,0,Z-.02),(.95,2.4,.04),leg,.006);[box("gamba",(X+.15+a,b2,Z/2-.02),(.05,.05,Z-.04),nero) for a in(-.4,.4) for b2 in(-1.1,1.1)]
        # monitor 32"
        W,H=.735,.413;M=s.mon=vuoto("mon",(X-.10,.02,Z+.115+H/2),(0,-.05,.06));figlio(box("mscocca",(-.016,0,0),(.026,W+.016,H+.016),nero,.006),M);figlio(box("mbordo",(-.001,0,-.0005),(.004,W+.010,H+.010),nl,.0015),M)
        s.sm=schermo("sc_mon",f"{V}/cat/{monitor}.jpg",1.45);a=figlio(piano("mschermo",W,H,s.sm,.003),M);a.location.x=.0016;figlio(box("mcollo",(-.05,0,-.20),(.02,.07,.26),al,.004),M);box("mbase",(X-.13,.02,Z+.006),(.20,.26,.010),al,.004);figlio(sfera("mled",(.003,W/2-.03,-H/2-.0035),.0012,emis("mled",(.5,.8,1),6),8),M)
        # telefono in piedi su un sostegno
        P=s.tel=vuoto("tel",(X+.36,-.205,Z+.098),(0,-.30,.22));w2,h2=.0745,.158;figlio(box("tcorpo",(-.0044,0,0),(.0082,w2,h2),mat("t_tit",(.16,.165,.175),.28,1),.0036),P);figlio(piano("tvetro",w2-.0022,h2-.0022,nl,.0105),P).location.x=.0002
        s.st=schermo("sc_tel",f"{A}/pan/{telefono}.jpg",1.40);figlio(piano("tschermo",w2-.0058,h2-.0058,s.st,.0085),P).location.x=.0005
        box("dock",(X+.345,-.205,Z+.012),(.085,.075,.022),al,.008,rz=.22);tubo("cavo_t",[(X+.31,-.21,Z+.012),(X+.18,-.26,Z+.004),(X+.02,-.34,Z+.004),(X-.2,-.36,Z+.004),(X-.4,-.40,Z+.004)],.0018,gom)
        # tastiera
        T=vuoto("tast",(X+.25,.06,Z),(0,.05,.03));figlio(box("tb",(0,0,.009),(.135,.36,.014),nero,.005),T);ks=mat("tasto",(.030,.031,.034),.45);lu=emis("tl",(.6,.78,1),.8);figlio(box("tluce",(0,0,.0163),(.124,.348,.0006),lu),T)
        for ri in range(5):
            y=-.168;col=0
            while y<.166:
                wk=.0225*(1 if not(ri==4 and 3<=col<=3) else 5.2);wk=min(wk,.170-y);q=figlio(box("k",(.050-ri*.0245,y+wk/2,.0205),(.0212,wk-.0022,.0075),ks,.0022),T);y+=wk+.0008;col+=1
                if not(ri==4 and col==4): z=figlio(scritta("kl",r.choice("QWERTYUIOPASDFGHJKLZXCVBNM1234567890"),.0075,lu,500),T);z.rotation_mode="QUATERNION";z.rotation_quaternion=Euler((0,0,math.pi/2)).to_quaternion();z.location=(.050-ri*.0245,y-wk/2,.0246)
        # mouse
        me=sfera("mouse",(X+.27,.315,Z+.004),1,nl,40);me.scale=(.056,.031,.034);box("rot",(X+.238,.315,Z+.035),(.016,.005,.006),gom,.002)
        # tazza col caffè
        cer=mat("cer",(.62,.60,.56),.22,0,.5);pr=[(0,.0),(.030,.0),(.036,.006),(.040,.05),(.0405,.092),(.0375,.092),(.036,.05),(.032,.010),(0,.009)];N=48;vs=[(rr*math.cos(2*math.pi*j/N),rr*math.sin(2*math.pi*j/N),z) for rr,z in pr for j in range(N)];fs=[(i*N+j,i*N+(j+1)%N,(i+1)*N+(j+1)%N,(i+1)*N+j) for i in range(len(pr)-1) for j in range(N)]
        TZ=(X+.10,-.40,Z);o=mesh("tazza",vs,fs,cer,liscio=True);o.location=TZ;cil("caffe",(TZ[0],TZ[1],Z+.078),.0368,.002,mat("caffe",(.018,.007,.003),.05,0,1),48);tubo("man",[(TZ[0]+.0,TZ[1]-.038-.026*math.sin(a),Z+.048+.026*math.cos(a)) for a in np.linspace(0,math.pi,14)],.0052,cer)
        cil("sott",(TZ[0],TZ[1],Z+.002),.052,.004,mat("sughero",(.12,.065,.03),.8),40)
        # chiavi dell'auto + portachiavi, penna, fogli, taccuino
        kx,ky=X+.44,.205;c=sfera("chiave",(kx,ky,Z+.008),1,nl,32);c.scale=(.036,.018,.0085);c.rotation_euler.z=.7;tubo("cr",[(kx,ky,Z+.0166),(kx+.012,ky+.010,Z+.0158)],.0014,al);tubo("anello",[(kx-.040+.014*math.cos(a),ky-.034+.014*math.sin(a),Z+.0022+.002*math.sin(a*2)) for a in np.linspace(0,2*math.pi,30)[:-1]],.0011,al,chiuso=True)
        tg=box("targhetta",(kx-.066,ky-.062,Z+.0022),(.052,.030,.0028),mat("cuoio",(.15,.055,.02),.5),.001,rz=.75)
        fg=mat("carta",(.72,.72,.70),.75)
        def foglio(n,x,y,rz,img,k=1):
            m,t,b=nodi(n);i=t.nodes.new("ShaderNodeTexImage");i.image=bpy.data.images.load(img,check_existing=True);t.links.new(i.outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.7;L2,W2=.297*k,.21*k;o=mesh(n,[(L2/2,-W2/2,0),(L2/2,W2/2,0),(-L2/2,W2/2,.0006),(-L2/2,-W2/2,.0004)],[(0,1,2,3)],m,uv=[(0,0),(1,0),(1,1),(0,1)]);o.location=(x,y,Z+.0012+.0008*k);o.rotation_euler.z=rz
        foglio("f1",X+.36,.47,-.18,f"{A}/pan/conti.jpg");foglio("f2",X+.33,.50,.10,f"{A}/pan/prezzi.jpg");box("tacc",(X+.12,-.60,Z+.009),(.21,.148,.016),mat("tela",(.012,.018,.035),.75),.003,rz=.25);tubo("penna",[(X+.45,.42,Z+.0075),(X+.33,.50,Z+.0075)],.0042,nl);tubo("penna2",[(X+.33,.50,Z+.0075),(X+.318,.508,Z+.0075)],.0022,al)
        # lampada da tavolo calda
        lx,ly=X-.16,.50;cil("lb",(lx,ly,Z+.008),.075,.016,nero,40);tubo("lg",[(lx,ly,Z+.01),(lx+.02,ly+.02,Z+.42),(lx+.12,ly-.10,Z+.56)],.0055,nero);d=cil("lt",(lx+.13,ly-.11,Z+.545),.075,.10,nero,48,r2=.030);sfera("lbul",(lx+.13,ly-.11,Z+.515),.024,emis("bul",(1,.60,.28),45),20);s.lamp=luce("lampada","SPOT",(lx+.13,ly-.11,Z+.50),16,(1,.62,.32),.03,guarda=(lx+.16,ly-.12,Z),spot=120,blend=.8)
        # pianta grassa in vaso
        px,py=X-.20,-.52;cil("vaso",(px,py,Z+.045),.045,.09,mat("vaso",(.35,.34,.32),.6),40,r2=.055);vd,t,b=nodi("foglia");b.inputs["Base Color"].default_value=(.022,.075,.028,1);b.inputs["Roughness"].default_value=.38;b.inputs["Subsurface Weight"].default_value=.0
        for i in range(17):
            a=i*2.4;h=.13+r.random()*.16;inc=.18+.25*r.random();vv=[];ff=[]
            for k in range(9):
                u=k/8;rr=.012+inc*h*u*u*1.4;wd=.011*(1-u**2.5)*(.6+u*.8)+.0004;cx,cy=math.cos(a)*rr,math.sin(a)*rr;vv+=[(cx-math.sin(a)*wd,cy+math.cos(a)*wd,h*u),(cx+math.cos(a)*-.003,cy+math.sin(a)*-.003,h*u),(cx+math.sin(a)*wd,cy-math.cos(a)*wd,h*u)]
                if k: n=k*3;ff+=[(n-3,n-2,n+1,n),(n-2,n-1,n+2,n+1)]
            o=mesh("fo",vv,ff,vd,liscio=True);o.location=(px,py,Z+.085)
        s.C=[(0,(X+.86,-.36,Z+.23),(X+.30,-.18,Z+.09),50,2.4,-2),(1.4,(X+1.05,-.40,Z+.42),(X+.18,-.10,Z+.17),40,2.8,-1),(3.2,(X+1.55,-.26,Z+.86),(X-.04,.03,Z+.30),34,2.8,0),(6,(X+1.36,.20,Z+.80),(X-.06,.04,Z+.32),35,2.8,0)]
        s.D=s.C;s.X,s.Z=X,Z
    def camera(s,t):
        Film.camera(s,min(t,5.99));u=p(t,1.2,2.6);f=Vector((s.X+.36,-.205,s.Z+.10)).lerp(Vector((s.X-.09,.02,s.Z+.32)),u);s.cam.data.dof.focus_distance=(f-s.cam.location).length
    def muovi(s,t): s.camera(t);return [s.cam]
    def luci(s,t):
        K=s.K;am=.55
        for f in K["fari"]: f.data.energy=0
        forza(K["fili"]["lama"],20);forza(K["fili"]["lente"],30);forza(K["telo"],1.2*am);[forza(m,3.2*am) for m in K["barre"]];forza(K["faretti"],22);forza(K["lampade"][0],5);forza(K["led_ruote"],4);forza(K["tot"],2);forza(K["ban_led"],4)
        K["bordo"].data.energy=260;K["bordo2"].data.energy=130;K["fill"].data.energy=80;K["muso"].data.energy=70;s.S.world.node_tree.nodes["Background"].inputs[1].default_value=.05
if __name__=="__main__":
    w,sp=int(sys.argv[2]),int(sys.argv[3]);F=Scrivania(w,w*16//9,sp,blur=False)
    for t in sys.argv[4].split(","): F.scatta(float(t),f"{L}/{sys.argv[5]}{t}.jpg")
