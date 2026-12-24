from salone import *
from fontTools.ttLib import TTFont
_f=TTFont(A+"/inter700.ttf");_c=_f.getBestCmap();_h=_f["hmtx"]
def avanzi(txt,mis,sp=.93):
    u=_f["head"].unitsPerEm;x=0;r=[]
    for ch in txt: w=_h[_c[ord(ch)]][0]/u*mis*sp*(.80 if ch in "." else .62 if ch==" " else 1.08 if ch=="−" else 1);r.append((x+w/2,w));x+=w
    return [(a-x/2,w) for a,w in r],x
def cl(x): return max(0,min(1,x))
def p(t,a,b,c="s"):
    x=cl((t-a)/(b-a));return {"s":x*x*(3-2*x),"o":1-(1-x)**3,"i":x**3,"io":4*x**3 if x<.5 else 1-(-2*x+2)**3/2,"l":x}[c]
def sfarfalla(t,a,seme=0):
    """accensione di un neon: due lampi e poi pieno"""
    d=t-a
    if d<0: return 0
    if d<.04: return .7
    if d<.09: return .08
    if d<.13: return .9
    if d<.17: return .25
    return min(1,.6+d*1.6)
def insegna(K,txt,mis,pos,yaw,col,nome,est=.045):
    P=vuoto(nome,pos,(0,0,yaw));av,W=avanzi(txt,mis);m=[];lat=K["lat"]
    for i,(ch,(x,w)) in enumerate(zip(txt,av)):
        if ch==" ": continue
        e=emis(f"{nome}{i}",col,0);m.append(e);f=figlio(scritta(f"{nome}{i}",ch,mis,e,est=.004,bis=.002),P);f.location=(est+.006,x,0);g=figlio(scritta(f"{nome}{i}l",ch,mis,lat,est=est,bis=.004),P);g.location=(0,x,0)
    return dict(P=P,m=m,W=W,o=[o for o in P.children])
class Film:
    def __init__(s,w,h,sp,blur=True,neb=True):
        S=s.S=reset();cicli(S,w,h,sp,blur=blur);K=s.K=costruisci(S);s.neb=neb;mondo(S,A+"/hdri/night.exr",.035);K["lat"]=mat("lato",(.015,.016,.018),.25,.8,.5)
        c=bpy.data.cameras.new("c");s.cam=link(bpy.data.objects.new("c",c));S.camera=s.cam;c.clip_start=.01;c.dof.aperture_blades=8
        yaw=-.40;s.yaw=yaw
        s.i1=insegna(K,"3.510 €",1.02,(-.15,.12,2.29),yaw,(.82,.90,1),"ins")
        # linea della stima: barra luminosa con le parole
        P=s.lin=vuoto("linea",(-.15,.12,2.99),(0,0,yaw));W=s.i1["W"];s.ml=emis("ml",(.25,.5,1),0);s.mt=emis("mt",(.9,.95,1),0);figlio(box("ln",(.0,0,0),(.03,W+.1,.028),s.ml),P);figlio(box("ln2",(-.03,0,0),(.05,W+.16,.07),K["lat"],.008),P)
        a=figlio(scritta("stima","Stima di mercato",.255,s.mt,500,est=.004,al="LEFT"),P);a.location=(.01,-W/2,.21);a=figlio(scritta("stimap","21.500 €",.255,s.mt,700,est=.004,al="RIGHT"),P);a.location=(.01,W/2,.21)
        for y in(-W*.42,W*.42): figlio(cil("cavoi",(-.03,y,-.35),.006,.7,K["lat"],8),P)
        P=s.sot=vuoto("sotto",(-.15,.12,1.71),(0,0,yaw));s.ms=emis("ms",(.35,.6,1),0);a=figlio(scritta("sot","sotto la stima",.30,s.ms,700,est=.004,al="LEFT"),P);a.location=(.02,-W/2,0)
        figlio(box("fr",(.02,W/2-.10,.05),(.02,.030,.24),s.ms),P);[figlio(box("frp",(.02,W/2-.10+k*.042,-.045),(.02,.030,.15),s.ms),P) for k in(-1,1)]
        for o,k in zip([x for x in bpy.data.objects if x.name.startswith("frp")],(-1,1)): o.rotation_euler.x=k*-.8
        # -1.500 
        s.i2=insegna(K,"−1.500 €",.40,(.42,-.02,2.17),-.36,(.22,.48,1),"men",.022)
        P=s.i2["P"];[figlio(cil("cavom",(-.02,y,1.5),.003,2.7,K["lat"],6),P) for y in(-.62,.62)];figlio(box("binm",(-.03,0,.225),(.03,1.62,.02),K["lat"],.004),P)
        # cartellino a palette sul parabrezza
        P=s.car=vuoto("cart",(1.0,-.02,1.165),(0,-.55,-.12));P.scale=(.92,)*3;fz=mat("cfr",(.012,.012,.014),.25,.4,.6);figlio(box("cfr",(-.016,0,0),(.022,1.10,.315),fz,.012),P);figlio(box("cfb",(-.004,0,0),(.006,1.055,.27),mat("cfb",(.02,.02,.022),.6)),P)
        car=mat("palo",(.86,.86,.84),.42,0,.25);car.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value=(1,.98,.95,1);s.carta=car;ner=mat("cifra",(.012,.013,.02),.4);bl=mat("cifrab",(.01,.09,.62),.4);s.pal=[];v,n="19.490 €","17.990 €";x=-.498
        for i,(a,b) in enumerate(zip(v,n)):
            w=.062 if a=="." else (.034 if a==" " else .150);xx=x+w/2;x+=w
            if a==" ": continue
            q=vuoto(f"pal{i}",(.010,xx,0));figlio(q,P);figlio(box("palc",(0,0,0),(.006,w-.005,.25),car,.004),q);f=figlio(scritta("pa",a,.268,ner,sp=1),q);f.location=(.0042,0,0)
            f=figlio(scritta("pb",b,.268,bl,sp=1),q);f.rotation_quaternion=Quaternion((0,1,0),math.pi)@f.rotation_quaternion;f.location=(-.0042,0,0)
            figlio(box("asse",(.0065,0,0),(.0015,w-.012,.0025),fz),q);s.pal.append((q,a!=b,i))
        # Jarvis
        s.J=jarvis(.40);s.J["P"].location=(3.15,0,1.62)
        # pannelli di vetro
        s.pan=[];PN=[("oggi",(1.05,.05,2.86),0.0,2.9),("auto1",(3.4,-1.13,2.12),.34,1.02),("conti",(2.45,1.62,2.62),-.42,1.75),("stock",(2.35,-1.95,.98),.5,2.15),("crm",(2.55,2.0,1.12),-.5,2.1),("prezzi",(4.75,1.0,.60),-.36,.98),("officina",(4.45,-1.20,.50),.34,1.12),("agenda",(.2,-2.85,3.55),.3,2.0),("inbox",(.2,2.95,3.50),-.3,2.0)]
        bor=vetro("pbordo",(.6,.8,1),.1);s.bl=emis("pfilo",(.45,.7,1),0)
        for i,(n,pos,rz,w) in enumerate(PN):
            P=vuoto("pan_"+n,pos,(0,0,rz));m=schermo("sc_"+n,f"{A}/pan/{n}.jpg",0);im=bpy.data.images.get(n+".jpg");h=w*im.size[1]/im.size[0];a=figlio(piano("p_"+n,w,h,m,w*.018),P);g=figlio(piano("pg_"+n,w+.07,h+.07,bor,w*.03),P);g.location.x=-.012
            r=w*.03;pt=[];W2,H2=(w+.07)/2,(h+.07)/2
            for cx,cy,a0 in((W2-r,H2-r,0),(-W2+r,H2-r,90),(-W2+r,-H2+r,180),(W2-r,-H2+r,270)):
                for k in range(7): an=math.radians(a0+15*k);pt.append((0,cx+r*math.cos(an),cy+r*math.sin(an)))
            figlio(tubo("pf_"+n,pt,.0035,s.bl,chiuso=True),P);s.pan.append((P,m,pos,rz,i))
        def lastra(n,imgs,pos,rot,w):
            P=vuoto("ex_"+n,pos,rot);ms=[];h=None
            for k,im_ in enumerate(imgs):
                m=schermo("sc_"+im_,f"{A}/pan/{im_}.jpg",0);im=bpy.data.images.get(im_+".jpg");h=w*im.size[1]/im.size[0];o=figlio(piano(f"e{k}_"+n,w,h,m,w*.014),P);o.location.x=k*.0005;ms.append((o,m))
            figlio(piano("pg_"+n,w+.05,h+.05,bor,w*.02),P).location.x=-.012;r=w*.02;pt=[];W2,H2=(w+.05)/2,(h+.05)/2
            for cx,cy,a0 in((W2-r,H2-r,0),(-W2+r,H2-r,90),(-W2+r,-H2+r,180),(W2-r,-H2+r,270)):
                for k in range(7): an=math.radians(a0+15*k);pt.append((0,cx+r*math.cos(an),cy+r*math.sin(an)))
            figlio(tubo("pf_"+n,pt,.003,s.bl,chiuso=True),P);return P,ms
        s.sch,s.schm=lastra("scheda",["scheda"],(-.15,.12,3.93),(0,.12,yaw),s.i1["W"]-.10);s.rig,s.rigm=lastra("riga",["riga_prima","riga_dopo"],(2.02,.02,1.06),(0,-.62,0),.70)
        s.C=[ # t, da, verso, lente, diaframma, rollio
         (0.0,(2.62,-1.72,.26),(1.52,-.80,.42),31,1.8,-3),(.38,(3.05,-1.72,.36),(1.72,-.70,.60),31,2.0,-1.5),
         (1.0,(5.85,-2.75,.60),(.32,.03,1.66),34,4,0),(1.65,(6.35,-2.45,.64),(.33,.08,1.66),35,4,0),(2.35,(6.25,-1.05,.66),(.32,.10,1.66),36,4,0),(3.05,(5.75,.55,.95),(.30,.12,1.72),35,4,0),
         (3.70,(4.05,1.00,1.72),(.85,-.02,1.50),32,2.8,0),(4.50,(3.75,.45,1.78),(.88,-.02,1.48),33,2.8,0),(4.92,(3.52,.15,1.70),(.86,-.02,1.54),33,2.8,0),(5.95,(3.62,-.62,1.62),(.85,-.04,1.54),34,2.8,0),
         (6.38,(3.35,-.62,1.05),(2.10,-.68,.70),40,2.2,-2),(6.645,(2.40,-.715,.70),(2.05,-.70,.675),45,2.2,-3)]
        s.D=[(6.65,(3.98,-.16,1.66),(3.15,0,1.62),30,2.8,3),(7.0,(5.05,-.55,1.60),(3.1,0,1.60),32,2.8,1),(7.55,(6.1,-1.15,1.45),(2.9,0,1.68),32,2.8,0),(8.35,(7.5,-1.3,1.35),(2.4,0,2.0),30,4,0),(9.1,(6.7,.45,1.75),(1.9,.05,2.35),31,4.5,0),(9.8,(4.9,.75,2.45),(1.3,.05,2.78),31,5.6,0),(10.45,(3.35,.22,2.86),(1.05,.09,2.82),31,8,0),(11.0,(2.05,.115,2.60),(1.05,.115,2.53),32,8,0)]
        s.zoom=1
        for m in bpy.data.materials:
            if m.name.split(".")[0] in("fin0","fin1","fin2","lampione","rosso","bianco","semaforo","polvere","faretti","totem","led_ruote","banled","pfilo","incasso","ml","mt","ms","lama","led","lente"): m.cycles.emission_sampling="NONE"
            if m.node_tree:
                for n in m.node_tree.nodes:
                    if n.type=="TEX_NOISE" and n.inputs["Detail"].default_value>4: n.inputs["Detail"].default_value=4
    def camera(s,t):
        T=s.C if t<6.65 else s.D;t=max(T[0][0],min(T[-1][0],t));i=0
        while i<len(T)-2 and t>T[i+1][0]: i+=1
        # Hermite monotona sui tempi (passaggi morbidi, mai fermi)
        def val(f):
            P=[np.array(f(k),float).reshape(-1) for k in T];tt=[k[0] for k in T];d=[(P[j+1]-P[j])/(tt[j+1]-tt[j]) for j in range(len(P)-1)]
            def tg(j):
                if j==0: return d[0]*.6
                if j==len(P)-1: return d[-1]*.8
                a,b=d[j-1],d[j];return np.where(a*b>0,2*a*b/(a+b+1e-12*np.sign(a+b+1e-30)),0)
            h=tt[i+1]-tt[i];u=(t-tt[i])/h;m0,m1=tg(i)*h,tg(i+1)*h;return (2*u**3-3*u*u+1)*P[i]+(u**3-2*u*u+u)*m0+(-2*u**3+3*u*u)*P[i+1]+(u**3-u*u)*m1
        da=val(lambda k:k[1]);a=val(lambda k:k[2]);l,f,r=[float(val(lambda k,j=j:k[j])[0]) for j in(3,4,5)]
        da+=np.array([math.sin(t*2.1),math.sin(t*1.7+1),math.sin(t*2.6+2)])*.004   # mano dell'operatore
        fu=a
        if t<.40: fu=np.array((1.75,-.85,.55))
        elif t<.62: fu=np.array((1.95,-.60,.8))
        elif t<3.4: fu=np.array((.6,0,1.9))
        elif t<6.2: fu=np.array((1.02,-.02,1.25))
        elif t>=6.65 and t<8.6: fu=np.array((3.3,0,1.62))
        elif t>=8.6: fu=np.array((3.3,0,1.62))*(1-p(t,8.6,9.4))+np.array((1.05,.05,2.86))*p(t,8.6,9.4)
        if .75<t<3.35:
            c=Vector(da);d=(Vector((-.15,.12,2.3))-c).length;k=p(t,.75,1.05)*(1-p(t,3.05,3.35));l=l*(1-k)+k*(.845*20.25*d/(s.i1["W"]+.10))
        mira(s.cam,Vector(da),Vector(a),l*s.zoom,f,Vector(fu),r)
    def muovi(s,t):
        """solo ciò che si sposta: finisce anche nella sfocatura di movimento"""
        s.camera(t);M=[s.cam]
        if t<3.7:
            c=s.cam.location;yy=max(-.55,min(.30,math.atan2(c.y-.12,c.x+.15)*.80))
            for q in(s.i1["P"],s.lin,s.sot): q.rotation_euler=(0,0,yy);M.append(q)
            k=p(t,1.45,2.0,"o");s.sch.rotation_euler=(0,.14-(1-k)*1.1,yy);s.sch.location.z=3.93+(1-k)*.5;M.append(s.sch)
        for q,cambia,i in s.pal:
            k=p(t,4.45+i*.035,4.76+i*.035,"io") if cambia else 0;k0=p(t,3.48+i*.04,3.80+i*.04,"o");q.rotation_euler=(0,k*math.pi-(1-k0)*math.pi/2,0);M.append(q)
        k=p(t,3.75,4.25,"o");c=s.cam.location;s.rig.location=(2.02,c.y+(-.02-c.y)*(c.x-2.02)/max(.3,c.x-.86),1.06-(1-k)*.35+.01*math.sin(t*2));s.rig.rotation_euler=(0,-.62-(1-k)*.8,math.atan2(c.y,c.x-2.0)*.6);M.append(s.rig)
        for i,(o,x,y,z,f,v) in enumerate(s.K["gr"]): o.location=(x+.05*math.sin(t*.5*v+f)+.03*t*v,y+.05*math.cos(t*.4*v+f),z+.04*math.sin(t*.6+f)+.01*t);M.append(o)
        J=s.J;v=p(t,8.55,9.75,"io");J["P"].location=Vector((3.15,0,1.62+.03*math.sin(t*1.8))).lerp(Vector((1.13,.05+(1004/1920-.5)*2.9,2.86+(.5-393/1080)*1.631)),v)+Vector((0,0,.25*math.sin(math.pi*v)));q=p(t,6.62,7.0,"o")*(1-.52*v);J["P"].scale=(max(.001,q),)*3;M.append(J["P"])
        for i,o in enumerate(J["seta"]): o.rotation_euler=(i*1.1+t*.35*(1-i*.5),i*.7+t*.5,i*2.1+t*(.25+.12*i));M.append(o)
        for P,m,pos,rz,i in s.pan:
            k=p(t,7.35+.13*i,8.05+.13*i,"o");P.location=(pos[0]-(1-k)*.5,pos[1]*(1+.35*(1-k)),pos[2]-(1-k)*.9+.012*math.sin(t*1.3+i));P.rotation_euler=(0,(1-k)*-.5,rz+(1-k)*(.9 if pos[1]<0 else -.9)*(i>0)+.02*math.sin(t*.9+i));P.scale=(max(.001,min(1,k*3)),)*3;M.append(P)
        return M
    def luci(s,t):
        K=s.K;fa=sfarfalla(t,.06) if t<.4 else 1;dive=p(t,6.05,6.63,"i");dopo=t>=6.65
        spegni=1-p(t,3.15,3.5);buio=1-.80*p(t,6.65,6.7)*(1-p(t,7.3,8.3)) if dopo else 1
        K["dens"].default_value=.0045*(1-.90*p(t,.8,1.35)) if not dopo else .0015
        for f in K["fari"]: f.data.energy=(1100*fa*(1-.55*p(t,1.0,1.7)))*(0 if dopo else 1)+(90 if dopo else 0)
        forza(K["fili"]["lama"],(75*fa*(1-.6*p(t,1.1,1.8))+600*dive) if not dopo else 14);forza(K["fili"]["lente"],(200*fa*(1-.84*p(t,1.0,1.7))+3500*dive) if not dopo else 30)
        # accensione a onde: soffitto, lame a terra, colonne sul muro, una dopo l'altra
        ac=lambda t0,d=.35:(.10+.90*sfarfalla(t,t0)*p(t,t0,t0+d,"o")) if not dopo else .16+.60*p(t,7.35,8.6)
        am=.30+.70*p(t,.35,1.1) if not dopo else .22+.60*p(t,7.3,8.8)
        [forza(m,12*ac(.30+.10*abs(i-2))) for i,m in enumerate(K["barre"])];[forza(m,9*ac(.42+.09*(3-i%4))) for i,m in enumerate(K["terra"])]
        for i,m in enumerate(K["col"]): forza(m,(5.5*ac(.55+.055*i))*(.72+.28*math.sin(t*2.6-i*.55)))
        forza(K["faretti"],22*am);forza(K["inc"],14*ac(.5));[setattr(l.data,"energy",42*ac(.5+.06*i)) for i,l in enumerate(K["su"])]
        forza(K["lampade"][0],6*am);forza(K["led_ruote"],5*am);forza(K["tot"],2*am);forza(K["ban_led"],7*am)
        K["bordo"].data.energy=240*am;K["bordo2"].data.energy=130*am;K["fill"].data.energy=60*am;K["muso"].data.energy=230*am;K["blu"].data.energy=230*am;K["cal"].data.energy=130*am
        [setattr(l.data,"energy",150*ac(.7+.1*i)) for i,l in enumerate(K["dietro"])];forza(K["polvere"],1.0*(.4+.6*am))
        for i,m in enumerate(s.i1["m"]): forza(m,5.0*sfarfalla(t,.42+i*.07)*spegni)
        forza(s.ml,15*p(t,.36,.7)*spegni);forza(s.mt,4*p(t,.55,.85)*spegni);forza(s.ms,6.0*sfarfalla(t,1.20)*spegni)
        for i,m in enumerate(s.i2["m"]): forza(m,13*(sfarfalla(t,4.90+i*.02) if t<6.65 else 0))
        for i,o in enumerate(s.i1["o"]): o.hide_render=not(.42+(i//2)*.07<=t<3.5)
        for i,o in enumerate(s.i2["o"]): o.hide_render=not(4.90+(i//2)*.02<=t<6.65)
        for o in s.i2["P"].children:
            if o not in s.i2["o"]: o.hide_render=not(4.6<t<6.65)
        for o in s.lin.children: o.hide_render=not((.55 if o.name.startswith("stima") else .36)<=t<3.5)
        for o in s.sot.children: o.hide_render=not(1.20<=t<3.5)
        for q,_,i in s.pal:
            for o in q.children: o.hide_render=t<3.48+i*.04      # cartellino vuoto finche' non si dice «e' appena scesa»
        forza(s.carta,.34*p(t,3.45,3.8)+.25*p(t,4.8,5.0))
        J=s.J;par=(.5+.5*math.sin(t*13)*math.sin(t*5.1)) if 6.95<t<10 else .4;e=(1+1.6*math.exp(-max(0,t-6.65)*2.4)+.35*par)
        [forza(m,k*e) for m,k in zip(J["m"],(3.4,2.2,1.8,2,14))];J["luce"].data.energy=(120*e) if t>6.6 else 0;[mp.inputs["Location"].__setattr__("default_value",(t*.05*k,t*.08,-t*.06*k)) for mp,k in zip(J["maps"],(1,-1.6,2.1))]
        for o in J["P"].children_recursive: o.hide_render=t<6.62 or o is J["nasc"]
        S=s.S;S.cycles.transmission_bounces=7 if dopo else 2;S.cycles.max_bounces=7 if dopo else 4
        for P,m,pos,rz,i in s.pan:
            forza(m,1.55*sfarfalla(t,7.55+.13*i));
            for o in P.children: o.hide_render=t<7.35+.13*i
        for o in s.sch.children: o.hide_render=not(1.45<=t<3.55)
        forza(s.schm[0][1],1.5*sfarfalla(t,1.5)*spegni)
        for o in s.rig.children: o.hide_render=not(3.75<=t<6.65)
        s.rigm[0][0].hide_render=not(3.75<=t<4.80);s.rigm[1][0].hide_render=not(4.80<=t<6.65);forza(s.rigm[0][1],1.45*sfarfalla(t,3.85));forza(s.rigm[1][1],1.45+2.2*math.exp(-max(0,t-4.8)*7))
        forza(s.bl,1.6);K["neb"].hide_render=(t>7.3) or not s.neb
        # l'insegna nuova non deve bruciare quando si entra nel pannello
    def angoli(s,t):
        """4 angoli (alto-sx, alto-dx, basso-dx, basso-sx) in pixel 1080x1920 di ogni pannello visibile, dal piu' lontano al piu' vicino.
        Conti fatti a mano sulle matrici: senza una resa Blender non aggiorna matrix_world."""
        s.muovi(t);r=[]
        def mondo_(o): return (mondo_(o.parent)@o.matrix_parent_inverse if o.parent else Matrix())@o.matrix_basis
        C=mondo_(s.cam).inverted();f=s.cam.data.lens
        def px(v): q=C@v;z=-q.z;return (q.x/max(z,1e-6)*f/20.25+.5)*1080,(.5-q.y/max(z,1e-6)*f/36)*1920,z
        def agg(o,n):
            ve=[v.co for v in o.data.vertices];y0,y1=min(c.y for c in ve),max(c.y for c in ve);z0,z1=min(c.z for c in ve),max(c.z for c in ve);M=mondo_(o);q=[px(M@Vector((0,y,z))) for y,z in((y0,z1),(y1,z1),(y1,z0),(y0,z0))]
            if all(v[2]>.02 for v in q): r.append(dict(nome=n,dist=round(sum(v[2] for v in q)/4,3),ang=[[round(v[0],1),round(v[1],1)] for v in q]))
        if 1.5<=t<3.55: agg(s.schm[0][0],"scheda")
        if 3.85<=t<6.6: agg(s.rigm[0][0],"riga")
        for P,m,pos,rz,i in s.pan:
            if t>=7.55+.13*i: o=[x for x in P.children if x.name.startswith("p_")][0];agg(o,o.name[2:])
        sf=None
        if t>=6.65: c=px(s.J["P"].location);sf=dict(x=round(c[0],1),y=round(c[1],1),r=round(.40*s.J["P"].scale[0]*f/20.25*1080/max(c[2],1e-6),1),dist=round(c[2],3))
        return dict(t=round(t,4),pannelli=sorted(r,key=lambda x:-x["dist"]),sfera=sf)
    def scatta(s,t,out,fps=30,**k):
        S=s.S;blur=S.render.use_motion_blur
        if blur:
            for f in(0,1,2):
                for o in s.muovi(t+(f-1)/fps):
                    o.keyframe_insert("location",frame=f);o.keyframe_insert("rotation_quaternion" if o.rotation_mode=="QUATERNION" else "rotation_euler",frame=f);o.keyframe_insert("scale",frame=f)
            S.frame_set(1);S.render.motion_blur_position="CENTER"
        s.muovi(t);s.luci(t);kk=dict(seme=int(t*1000),esp=.12,bloom=.055,contr=1.16);kk.update(k);return fotogramma(S,out,**kk)
if __name__=="__main__":
    pass
