"""strada.py: strada residenziale italiana al tramonto dopo la pioggia. Copione 103,9-107,2 (scena 9). La strada corre lungo +Y verso il sole."""
from mondo import *
PAL=[("ocra",(.80,.55,.28)),("crema",(.86,.76,.58)),("salmone",(.80,.47,.34)),("bianco",(.86,.84,.79)),("giallo",(.88,.69,.34)),("rosa",(.78,.56,.47))]
PER=[(.045,.105,.060),(.115,.052,.026),(.10,.12,.11),(.05,.075,.10)]
class Materiali:
    def __init__(s):
        s.int=[pbr("int_"+n,"PaintedPlaster017",2.6,c,bump=.35,macchie=.28,r=.85) for n,c in PAL];s.int+=[pbr("int_vecchio","PaintedPlaster015",3.2,(.95,.80,.60),bump=.5,macchie=.3,r=.88)]
        s.per=[mat(f"pers{i}",c,.42,0,.15) for i,c in enumerate(PER)];s.coppi=[pbr("coppi_a","RoofingTiles014B",2.4,(.95,.80,.72),uv=True,bump=.25,macchie=.4,rk=.95),pbr("coppi_b","RoofingTiles012B",2.4,(.85,.78,.74),uv=True,bump=.25,macchie=.45,rk=.95)]
        s.pie=pbr("pietra","PavingStones128",1.7,(.80,.74,.66),bump=.4,macchie=.3);s.cem=pbr("cem","Concrete036",2.2,(.75,.72,.68),bump=.4);s.cemc=pbr("cem_c","PaintedPlaster017",2,(.80,.77,.72),r=.8,bump=.3,macchie=.4)
        s.leg=pbr("legno","Wood066",1.1,(.65,.55,.5),bump=.2);s.ferro=mat("ferro",(.018,.019,.020),.42,.7);s.rame=mat("rame",(.20,.085,.045),.38,.9);s.zinco=mat("zincato",(.42,.43,.44),.42,.9);s.inf=mat("infisso",(.72,.70,.66),.35,0,.3);s.infl=mat("infisso_l",(.12,.055,.028),.35,0,.4)
        s.vet=vetro("vetro_f",(.92,.95,.96),.05,1.6);s.buio=mat("buio",(.012,.014,.017),.25);s.luci=[finestra_m(f"st{i}",c,f,i) for i,(c,f) in enumerate([((1,.60,.28),11),((1,.68,.36),8),((1,.52,.22),13),((1,.74,.46),10),((.72,.80,1),2.6)])]
        s.tenda=mat("tenda",(.75,.70,.62),.9);s.lum=emis("lum_porta",(1,.66,.34),40);s.mattoni=pbr("vialetto","PavingStones123",1.8,(.75,.68,.62),bump=.5,rk=.55);s.lastre=pbr("lastre","PavingStones109",1.9,(.80,.78,.74),bump=.5,rk=.6);s.prato=pbr("prato","Prato_C"[:-2],2.2,(.34,.42,.24),bump=.7,r=.8,macchie=.4)
        s.siepe=foglia_m("f_siepe",(.018,.055,.012),(.050,.115,.024));s.verde=foglia_m("f_albero",(.030,.075,.012),(.085,.150,.028),.45);s.cip=foglia_m("f_cip",(.010,.030,.011),(.026,.058,.020),.15);s.pino=foglia_m("f_pino",(.016,.045,.014),(.045,.090,.022),.25);s.fio=foglia_m("f_fiore",(.55,.03,.10),(.80,.12,.22),.4);s.erba=foglia_m("f_erba",(.030,.075,.014),(.080,.130,.028),.4)
        s.cor=pbr("corteccia","Bark007",.8,(.55,.45,.36),bump=.7);s.vaso=mat("cotto",(.42,.17,.08),.8);s.nero=mat("nero_op",(.012,.012,.013),.5);s.led=emis("led_v",(.3,1,.5),6)
def tetto(B,x0,x1,y0,y1,z,alt,sp,M,k):
    """padiglione con coppi veri (onde e gradini), grondaia, colmo"""
    x0-=sp;x1+=sp;y0-=sp;y1+=sp;W=x1-x0;L=y1-y0;m=M.coppi[k%2];h=W/2;cx=(x0+x1)/2;pend=alt/h
    def falda(P,passo=.235,fila=.40):
        # P(u,s)-> punto; u lungo gronda 0..U, s salita 0..S ; ritorna altezza normale
        pass
    lati=[((x0,y0),(0,1),(1,0),L),((x1,y1),(0,-1),(-1,0),L),((x1,y0),(-1,0),(0,1),W),((x0,y1),(1,0),(0,-1),W)]
    for (ox,oy),(ux,uy),(sx,sy),U in lati:
        nu=int(U/.2);nu-=nu%1;du=U/nu;S_=h;nf=int(S_/.34);ds=S_/nf;seg=6;cols=nu*seg+1;Us=np.linspace(0,U,cols);onda=np.abs(np.sin(Us/du*math.pi))*.062
        vs=[];uv=[];fs=[];uvf=[]
        for r in range(nf):
            for q,(s_,d) in enumerate(((r*ds,.045),((r+1)*ds+.03,.0))):
                s2=min(s_,S_);lo,hi=s2,U-s2
                for c in range(cols):
                    a=min(max(Us[c],lo),hi);zz=z+s2*pend+onda[c]*(1 if lo<Us[c]<hi else 0)+d;vs.append((ox+ux*a+sx*s2,oy+uy*a+sy*s2,zz));uv.append((a/2.4,s2*math.hypot(1,pend)/2.4))
        for r in range(nf):
            b=2*r*cols
            for c in range(cols-1):
                a0,a1=Us[c],Us[c+1]
                if a1<=r*ds or a0>=U-r*ds: continue
                f=(b+c,b+c+1,b+cols+c+1,b+cols+c);fs.append(f);uvf.append([uv[i] for i in f])
                if r: g=(b-cols+c,b-cols+c+1,b+c+1,b+c);fs.append(g);uvf.append([uv[i] for i in g])
        B.facce(vs,fs,m,uvf,liscio=False)
    zt=z+h*pend;A_=(cx,y0+h,zt+.05);C_=(cx,y1-h,zt+.05)
    for a,b in(((x0,y0,z+.05),A_),((x1,y0,z+.05),A_),((x0,y1,z+.05),C_),((x1,y1,z+.05),C_),(A_,C_)):
        a,b=Vector(a),Vector(b);n=max(1,int((b-a).length/.36))
        for i in range(n): B.cil(a.lerp(b,i/n),a.lerp(b,(i+1.12)/n),.105,m,7,.088)
    B.box((cx,(y0+y1)/2,z-.05),(W-.06,L-.06,.08),M.leg)
    for i in range(int(L/.55)): B.box((cx,y0+.2+i*.55,z-.13),(W-.1,.09,.12),M.leg)
    for P in([(x0-.05,y0,z),(x0-.05,y1,z)],[(x1+.05,y0,z),(x1+.05,y1,z)],[(x0,y0-.05,z),(x1,y0-.05,z)],[(x0,y1+.05,z),(x1,y1+.05,z)]): B.tubo(P,.075,M.rame,8)
def finestra(B,M,P,u,n,a,b,c,d,r,luce,ip,porta=False,aperte=1.):
    """finestra dentro il buco: telaio, vetro, tenda, stanza, persiane a stecche"""
    n=Vector(n);u=Vector(u);nn=-n;inf=r.choice((M.inf,M.infl));rz=math.atan2(u.y,u.x);w=b-a;h=d-c;Q=lambda k,z,q:P(k,z,q)
    def bx(k,z,q,du,dz,dn,m): B.box(Q(k,z,q),(du,dn,dz),m,rz=rz)
    for k in(a+.035,b-.035): bx(k,(c+d)/2,.16,.07,h,.06,inf)
    for z in(c+.035,d-.035): bx((a+b)/2,z,.16,w,.07,.06,inf)
    bx((a+b)/2,(c+d)/2,.155,.09,h,.06,inf)
    if h>1.6: bx((a+b)/2,c+.62,.16,w,.06,.05,inf)
    B.quad(Q(a,c,.17),Q(b,c,.17),Q(b,d,.17),Q(a,d,.17),M.vet)
    if luce is None: B.quad(Q(a,c,.21),Q(b,c,.21),Q(b,d,.21),Q(a,d,.21),M.buio)
    else:
        B.quad(Q(a,c,.55),Q(b,c,.55),Q(b,d,.55),Q(a,d,.55),luce)
        for k0,k1 in((a,a+w*.24),(b-w*.24,b)): 
            for i in range(4): x0=k0+(k1-k0)*i/4;x1=k0+(k1-k0)*(i+1)/4;B.quad(Q(x0,c,.24+.03*(i%2)),Q(x1,c,.24+.03*((i+1)%2)),Q(x1,d,.24+.03*((i+1)%2)),Q(x0,d,.24+.03*(i%2)),M.tenda)
    if not porta: bx((a+b)/2,c-.04,-.05,w+.24,.07,.22,M.cemc)
    per=M.per[ip];an=.10 if aperte else 0
    for sg in(-1,1):
        cen=(a-w/4-.02 if sg<0 else b+w/4+.02) if aperte>.5 else (a+w/4 if sg<0 else b-w/4);dn=-.045 if aperte>.5 else .03
        for k in(-w/4+.03,w/4-.03): bx(cen+k,(c+d)/2,dn,.055,h,.045,per)
        for z in(c+.03,(c+d)/2,d-.03): bx(cen,z,dn,w/2,.06,.045,per)
        for i in range(int(h/.075)): B.box(Q(cen,c+.06+i*.075,dn),(w/2-.08,.012,.062),per,rz=rz,rx=0)
def villetta(n,seme,M,col=None):
    """lotto: muretto sulla linea x=0 (strada verso -x), casa da x=4,2. y in -7..7"""
    r=random.Random(seme);B=Costr(n);W=r.uniform(8.4,9.6);D=r.uniform(7.5,9);H=6.1;yo=-1.5 if seme%2 else 1.5;x0=4.2;x1=x0+D;y0=yo-W/2;y1=yo+W/2;im=M.int[r.choice(range(len(M.int)))] if seme>=len(M.int) else M.int[seme];ip=r.randrange(4)
    def accesa(q=.74): return r.choice(M.luci[:4]) if r.random()<q else (M.luci[4] if r.random()<.12 else None)
    def fac(o,u,nn,w,porta):
        k=3 if w>8 else 2;bu=[];tipi=[]
        for pz,z0,z1 in((0,.95,2.35),(1,3.95,5.35)):
            for i in range(k):
                c=w*(i+.5)/k;q=.55
                if porta and pz==0 and i==1: bu.append((c-.6,c+.6,.16,2.45));tipi.append("porta")
                elif porta and pz==1 and i==1: bu.append((c-.75,c+.75,3.1,5.35));tipi.append("balcone")
                else: bu.append((c-q,c+q,z0,z1));tipi.append("f")
        P=B.parete(o,u,nn,w,H,bu,im,.24,M.cemc)
        for (a,b,c,d),tp in zip(bu,tipi):
            rz=math.atan2(u[1],u[0])
            for z,q,e in((d+.07,b-a+.28,.14),): B.box(P((a+b)/2,z,-.02),(q,.06,e),M.cemc,rz=rz)
            for k_ in(a-.07,b+.07): B.box(P(k_,(c+d)/2,-.02),(.14,.06,d-c),M.cemc,rz=rz)
            if tp=="porta":
                B.box(P((a+b)/2,(c+d)/2,.18),(b-a,.07,d-c),M.leg,rz=rz)
                for z in(.75,1.5,2.1): B.box(P((a+b)/2,z,.13),(b-a-.3,.04,.45),M.leg,rz=rz)
                B.box(P(b-.18,1.15,.11),(.03,.06,.22),M.zinco,rz=rz)
                for i in range(2): B.box(P((a+b)/2,.08-.0*i,-.35-.3*i),(2.2-.0*i,.9-.3*i,.16-.08*i),M.pie,rz=rz)
                B.giro([(0,.10),(.05,.09),(.075,0),(.05,-.12),(0,-.14)],M.lum,10,P(a-.38,2.15,-.14));B.box(P(a-.38,2.30,-.08),(.12,.18,.03),M.ferro,rz=rz)
                # pensilina
                B.box(P((a+b)/2,2.86,-.55),(2.5,1.2,.09),M.cemc,rz=rz)
            else: finestra(B,M,P,u,nn,a,b,c,d,r,accesa(),ip,porta=tp=="balcone",aperte=1 if r.random()<.86 else 0)
            if tp=="balcone":
                q=1.95;cc=(a+b)/2;B.box(P(cc,3.02,-.62),(2*q,1.24,.16),M.cemc,rz=rz);B.box(P(cc,4.02,-1.18),(2*q,.05,.045),M.ferro,rz=rz);B.box(P(cc,3.18,-1.18),(2*q,.03,.03),M.ferro,rz=rz)
                for i in range(33): B.cil(P(cc-q+.02+i*(2*q-.04)/32,3.1,-1.18),P(cc-q+.02+i*(2*q-.04)/32,4.02,-1.18),.009,M.ferro,5,tappi=False)
                for sg in(-1,1):
                    B.box(P(cc+sg*q,4.02,-.6),(.045,1.2,.05),M.ferro,rz=rz)
                    for i in range(10): B.cil(P(cc+sg*q,3.1,-.1-i*.11),P(cc+sg*q,4.02,-.1-i*.11),.009,M.ferro,5,tappi=False)
                for i in range(4):
                    if r.random()<.8: k_=cc-q+.4+i*1.05;B.box(P(k_,3.98,-1.32),(.7,.2,.18),M.vaso,rz=rz);FIO.append((n,P(k_,4.10,-1.32)[:]))
        return P
    fac((x0,y0,0),(0,1,0),(-1,0,0),W,True);fac((x0,y1,0),(1,0,0),(0,1,0),D,False);fac((x1,y0,0),(-1,0,0),(0,-1,0),D,False);B.quad((x1,y0,0),(x1,y1,0),(x1,y1,H),(x1,y0,H),im)
    # zoccolo in pietra, marcapiano, tetto, camino, antenna, pluviali
    for c,d in(((x0-.03,yo,.36),(.08,W+.1,.72)),((x0+D/2,y0-.03,.36),(D,.08,.72)),((x0+D/2,y1+.03,.36),(D,.08,.72))):
        if d[1]>1: B.box((c[0],y0+W/6,.36),(.08,W/3+.02,.72),M.pie);B.box((c[0],y1-W/6,.36),(.08,W/3+.02,.72),M.pie)
        else: B.box(c,d,M.pie)
    B.box((x0+D/2,yo,3.0),(D+.12,W+.12,.13),M.cemc);tetto(B,x0,x1,y0,y1,H+.10,1.85,.65,M,seme)
    cx,cy=x0+D*.62,yo+W*.22;B.box((cx,cy,H+1.6),(.62,.62,2.0),im);B.box((cx,cy,H+2.65),(.80,.80,.09),M.cem);[B.cil((cx+i,cy+j,H+2.68),(cx+i,cy+j,H+2.95),.09,M.vaso,8) for i in(-.17,.17) for j in(-.17,.17)];B.box((cx,cy,H+3.0),(.75,.75,.05),M.vaso)
    ax,ay=x0+D*.4,yo-W*.15;B.cil((ax,ay,H+1.2),(ax,ay,H+3.6),.02,M.zinco,6);B.cil((ax-.7,ay,H+3.4),(ax+.7,ay,H+3.4),.012,M.zinco,5);[B.cil((ax-.6+i*.2,ay-.28+.02*i,H+3.4),(ax-.6+i*.2,ay+.28-.02*i,H+3.4),.007,M.zinco,4) for i in range(7)]
    B.giro([(0,.0),(.18,.03),(.33,.12)],M.zinco,18,(x0-.25,y0+.4,5.55),"x");[B.tubo([(x0-.60,y,H+.05),(x0-.60,y,H-.12),(x0-.09,y,H-.55),(x0-.09,y,.1)],.045,M.rame,8) for y in(y0+.12,y1-.12)]
    # clima, contatori, tubi
    B.box((x0+2.2,y0-.22,2.75),(.85,.32,.6),M.inf);B.giro([(0,.0),(.20,.0),(.22,.02)],M.ferro,18,(x0+2.05,y0-.39,2.75),"y")
    # garage accanto
    gy=y1+.1 if yo<0 else y0-.1;s=1 if yo<0 else -1;gw=min(3.4,7-abs(gy)-.15);gy+=s*gw/2
    B.box((x0+2.9,gy,1.35),(4.2,gw,2.7),im);B.box((x0+2.8,gy,2.76),(4.6,gw+.2,.14),M.cemc);B.box((x0+.78,gy,1.15),(.06,gw-.55,2.2),M.per[ip]);[B.box((x0+.74,gy,.25+i*.24),(.03,gw-.6,.02),M.per[ip]) for i in range(9)];B.giro([(0,.07),(.06,.05),(.07,-.05),(0,-.07)],M.lum,10,(x0+.7,gy,2.45))
    # muretto, ringhiera, pilastri, cancelli
    B.box((0,gy,.02),(8.4,gw,.05),M.mattoni) if False else B.quad((-.1,gy-gw/2,.03),(x0+.8,gy-gw/2,.03),(x0+.8,gy+gw/2,.03),(-.1,gy+gw/2,.03),M.mattoni)
    B.quad((-.1,yo-.75,.035),(x0-.2,yo-.75,.035),(x0-.2,yo+.75,.035),(-.1,yo+.75,.035),M.lastre)
    B.quad((.1,-7,.015),(x1+4,-7,.015),(x1+4,7,.015),(.1,7,.015),M.prato)
    tr=[];ap=sorted([(yo-.72,yo+.72),(gy-gw/2+.1,gy+gw/2-.1)]);k=-7.
    for a,b in ap+[(7.,7.)]: tr.append((k,a));k=b
    for a,b in tr:
        if b-a<.35: continue
        B.box((.11,(a+b)/2,.40),(.22,b-a,.80),im if r.random()<.0 else M.cemc);B.box((.11,(a+b)/2,.83),(.32,b-a,.07),M.pie);SIEPI.append((n,(.62,(a+b)/2,0),b-a-.1))
        for z in(.98,1.62): B.box((.11,(a+b)/2,z),(.03,b-a,.04),M.ferro)
        for i in range(int((b-a)/.115)): y=a+.06+i*.115;B.cil((.11,y,.86),(.11,y,1.74),.0085,M.ferro,5,tappi=False)
    for j,(a,b) in enumerate(ap):
        for y in(a-.17,b+.17): B.box((.11,y,.98),(.40,.36,1.96),M.cemc);B.box((.11,y,1.99),(.50,.46,.08),M.pie)
        PALLE.append((n,(.11,a-.17,2.16)));m=M.ferro;w=b-a
        for z in(.18,.95,1.62): B.box((.11,(a+b)/2,z),(.045,w,.05),m)
        for i in range(int(w/.12)+1): y=a+.02+i*w/int(w/.12);B.cil((.11,min(y,b),.15),(.11,min(y,b),1.72+.14*math.sin(math.pi*i/int(w/.12))),.011,m,5,tappi=False)
    y=ap[0][1]+.17 if abs((ap[0][0]+ap[0][1])/2-yo)<.1 else ap[1][1]+.17;B.box((-.12,y,1.35),(.06,.13,.24),M.zinco);B.box((-.155,y,1.40),(.01,.05,.02),M.led);B.box((-.16,y-.02,1.02),(.12,.30,.22),M.per[ip])
    o=B.fine();o["seme"]=seme;return o
FIO=[];SIEPI=[];PALLE=[]
class Strada(Scatto):
    svil=dict(esp=.25,bloom=.12,sat=1.16,contr=1.10,grana=.004)
    PREZ=[("volvo_v60_polestar_2013","A",(.030,.036,.046),-3.42,32.0,21500,17990,1),("bmw_x1_2016","B",(.42,.43,.45),3.42,25.6,18930,16400,-1),("tesla_model3_2017","C",(.30,.010,.014),-3.42,44.5,21630,18900,1),("mini_countryman_2016","E",(.62,.62,.60),3.42,51,19230,16900,-1),("toyota_corolla_2014","D",(.02,.07,.22),3.42,38,22730,19800,-1)]
    def __init__(s,w,h,sp,blur=True,pieno=True):
        t0=time.time();FIO.clear();SIEPI.clear();PALLE.clear();S=s.S=reset();cicli(S,w,h,sp,blur=blur);S.cycles.max_bounces=5;S.cycles.transparent_max_bounces=8;M=s.M=Materiali();rn=random.Random(5)
        s.mondo=mondo(S,T+"/cielo_tramonto.hdr",1.0,rz=math.radians(0));s.cam=camera(S);s.cielo(S)
        # suolo
        Lg=150;asf=asfalto("asf",col=.42);mesh("strada",[(-4.7,-30,0),(4.7,-30,0),(4.7,Lg,0),(-4.7,Lg,0)],[(0,1,2,3)],asf)
        B=Costr("marciapiedi");cor=pbr("cordolo","Concrete036",1.3,(.80,.79,.77),bump=.35,rk=.6);mar=pbr("marc","March",2.4,(.95,.92,.88),bump=.4,rk=.5);lin=pbr("vernice_str","PaintedPlaster015",1.6,(.95,.95,.92),bump=.2,r=.45,macchie=.55);gh=mat("ghisa",(.05,.048,.046),.38,.8)
        for sg in(-1,1):
            for i in range(-30,Lg,1): B.box((sg*4.78,i+.5,.065),(.17,.985,.15),cor)
            B.box((sg*5.72,(Lg-30)/2,.06),(1.72,Lg+30,.12),mar)
            for i in range(-28,Lg,7): B.box((sg*4.60,i,.004),(.30,.46,.012),gh);[B.box((sg*4.60,i-.18+j*.06,.011),(.26,.025,.008),M.nero) for j in range(7)]
            y=-27.
            while y<Lg-6: B.quad((sg*2.42,y,.006),(sg*2.42+.10,y,.006),(sg*2.42+.10,y+4.8,.006),(sg*2.42,y+4.8,.006),lin);B.quad((sg*2.45,y,.006),(sg*4.4,y,.006),(sg*4.4,y+.10,.006),(sg*2.45,y+.10,.006),lin);y+=5.6
        for y in(8.,31.,52.): B.giro([(0,.006),(.29,.006),(.30,.012),(.36,.012),(.37,.0)],gh,28,(.7,y,0));[B.box((.7+(j%5-2)*.1,y+(j//5-2)*.1,.010),(.05,.05,.008),gh) for j in range(25)]
        # strisce pedonali in primo piano
        for i in range(8): B.quad((-3.9+i*1.0,9.0,.0065),(-3.4+i*1.0,9.0,.0065),(-3.4+i*1.0,12.4,.0065),(-3.9+i*1.0,12.4,.0065),lin)
        B.fine();mesh("terreno",[(-400,-60,-.03),(400,-60,-.03),(400,900,-.03),(-400,900,-.03)],[(0,1,2,3)],M.prato)
        # sei ville diverse, ripetute
        ville=[villetta(f"villa{i}",i,M) for i in range(6)];si={};fi=foglie("fiori",np.random.default_rng(1).normal(0,1,(260,3))*np.array([.10,.26,.07]),np.random.default_rng(2).normal(0,1,(260,3))+np.array([0,0,.4]),.07,M.fio);fv=foglie("fiori_v",np.random.default_rng(3).normal(0,1,(300,3))*np.array([.11,.28,.08])+np.array([0,0,-.03]),np.random.default_rng(4).normal(0,1,(300,3)),.08,M.verde)
        pal=sfera("palla",(0,0,-50),.13,emis("palla",(1,.80,.55),9),16);acc=[]
        def lotto(i,sg,y,x=6.6):
            o=ville[i];rz=0 if sg>0 else math.pi;R=Matrix.Rotation(rz,3,"Z");q=inst(o,(sg*x,y,0),rz)
            for n,loc,L_ in SIEPI:
                if n!=o.name: continue
                k=round(L_*2)/2
                if k<.5: continue
                if k not in si: si[k]=siepe(f"siepe{k}",k,1.62,.62,M.siepe,2300 if pieno else 900,.062 if pieno else .09,int(k*7));N=si[k];nb=bpy.data.materials.get("dentro") or mat("dentro",(.006,.010,.004),.9);si[k]=(N,nb)
                v=Vector((sg*x,y,0))+R@Vector(loc);inst(si[k][0],v,rz);box("dentro",(v.x,v.y,.76),(.46,k-.08,1.50),si[k][1])
            for n,loc in FIO:
                if n==o.name: v=Vector((sg*x,y,0))+R@Vector(loc);inst(fi,v,rz);inst(fv,v,rz)
            for n,loc in PALLE:
                if n==o.name: inst(pal,Vector((sg*x,y,0))+R@Vector(loc))
        seq=[3,0,5,2,1,4,0,3,2,5]
        for k in range(10): lotto(seq[k],1,2+k*14.);lotto(seq[(k+4)%10],-1,5+k*14.)
        # case dietro, solo volume e tetti
        for k in range(9):
            for sg in(-1,1): inst(ville[(k*2+sg)%6],(sg*(30+rn.uniform(-2,3)),6+k*15+rn.uniform(-2,2),0),rn.choice((0,math.pi)));
        for k in range(26): inst(ville[k%6],(rn.uniform(-120,120),150+rn.uniform(0,150),-.5),rn.choice((0,math.pi/2,math.pi,-math.pi/2)))
        # alberi
        q=1 if pieno else .35;TR=[albero("tiglio",7.4,M.cor,M.verde,3,"tiglio",int(42000*q),.13/q**.4),albero("tiglio2",6.2,M.cor,M.verde,8,"tiglio",int(34000*q),.125/q**.4),albero("cipresso",9.5,M.cor,M.cip,4,"cipresso",int(38000*q),.13/q**.4),albero("pino",11.5,M.cor,M.pino,6,"pino",int(42000*q),.17/q**.4),albero("cespuglio",2.6,M.cor,M.verde,12,"tiglio",int(12000*q),.085/q**.4)]
        def pianta(k,x,y,sc=1): r_=rn.uniform(0,6.28);[inst(o,(x,y,0),r_,sc*rn.uniform(.9,1.1)) for o in TR[k]] if False else [inst(o,(x,y,0),r_,sc) for o in TR[k]]
        for y,sg in((13,1),(27,-1),(41,1),(55,-1),(69,1),(83,-1),(97,1),(111,-1)): pianta(rn.choice((0,1)),sg*8.9,y+.4,rn.uniform(.85,1.05))
        for x,y in((-9.6,17.5),(-10.5,18.9),(9.8,29.6),(10.6,30.8),(9.4,58),(-9.8,72),(-10.6,73.5),(9.6,86)): pianta(2,x,y,rn.uniform(.8,1.12))
        for x,y in((-22,40),(23,62),(-24,85),(20,104),(-18,128),(26,20),(-27,8)): pianta(3,x,y,rn.uniform(.95,1.25))
        for k in range(20): pianta(4,rn.choice((-1,1))*rn.uniform(8.2,9.6),rn.uniform(4,110),rn.uniform(.5,.85))
        for k in range(60): x=rn.uniform(-150,150);pianta(rn.choice((0,1,2,3)),x,135+rn.uniform(0,170),rn.uniform(.9,1.5))
        # colline
        for d,hz,c in((520,20,(.030,.024,.026)),(820,44,(.060,.044,.042))):
            xs=np.linspace(-620,620,90);vs=[(x,d,-5) for x in xs]+[(x,d,hz*(.45+.55*math.sin(x*.006+d)**2)+6*math.sin(x*.03+d)+3*math.sin(x*.09)) for x in xs];mesh("colle",vs,[(i,i+1,91+i,90+i) for i in range(89)],mat("colle",c,.95)).visible_shadow=False
        # fondo della via: palazzine accese, campanile, foschia calda a veli
        fa=pbr("palazzina","Facade018B",19.,(.62,.50,.42),bump=.0,r=.8);n_=fa.node_tree;im=_img(n_,"Facade018B_E.jpg",vec=[n for n in n_.nodes if n.type=="MAPPING"][0].outputs[0]);bb=n_.nodes["Principled BSDF"];n_.links.new(im.outputs[0],bb.inputs["Emission Color"]);bb.inputs["Emission Strength"].default_value=1.1
        FB=Costr("citta");
        for k in range(34): x=rn.uniform(-150,150);y=rn.uniform(165,330);h_=rn.uniform(9,17);w_=rn.uniform(10,22);FB.box((x,y,h_/2),(w_,12,h_),fa);FB.box((x,y,h_+.2),(w_+1,13,.4),M.vaso)
        cx,cy=-7.5,176;mt=M.int[1];FB.box((cx,cy,14),(4.6,4.6,28),mt);FB.box((cx,cy,28.2),(5.4,5.4,.5),M.cemc);[FB.box((cx+i*1.9,cy+j*1.9,30.6),(.8,.8,4.6),mt) for i in(-1,1) for j in(-1,1)];FB.box((cx,cy,33.1),(5.4,5.4,.5),M.cemc);FB.cil((cx,cy,33.3),(cx,cy,39),3.0,M.vaso,8,.05);FB.cil((cx,cy,39),(cx,cy,41),.06,M.ferro,6);FB.box((cx,cy,40.3),(.9,.08,.10),M.ferro);FB.cil((cx,cy,29.4),(cx,cy,31.2),.75,M.rame,12,.35);hx=cx+11;FB.box((hx,cy+8,4.5),(12,20,9),mt);FB.facce([(hx-6.6,cy-2.3,8.8),(hx+6.6,cy-2.3,8.8),(hx,cy-2.3,13.6),(hx-6.6,cy+18,8.8),(hx+6.6,cy+18,8.8),(hx,cy+18,13.6)],[(0,3,5,2),(1,2,5,4)],M.vaso);FB.facce([(hx-6,cy-2,9),(hx+6,cy-2,9),(hx,cy-2,13.4)],[(0,1,2)],mt);FB.giro([(0,-.05),(1.3,-.05),(1.45,-.12)],M.luci[1],24,(hx,cy-2,9.2),"y");FB.box((hx,cy-2.1,2.2),(2.4,.2,4.4),M.leg);[FB.box((hx+k,cy-2.1,4.6),(.5,.3,9),M.cemc) for k in(-5.6,-2.6,2.6,5.6)];[FB.box((hx+k,cy-2.05,5.6),(.8,.1,2.4),M.luci[0]) for k in(-4.1,4.1)];FB.fine()
        luce("campana","POINT",(cx,cy-1,29.2),900,(1,.62,.3),.5)
        for y,f in((62,.030),(92,.050),(125,.075),(160,.11),(340,.20)):
            m=bpy.data.materials.new("velo");m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");tr=t.nodes.new("ShaderNodeBsdfTransparent");mx=t.nodes.new("ShaderNodeMixShader");sx=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(t.nodes.new("ShaderNodeNewGeometry").outputs["Position"],sx.inputs[0]);k=y*.16+6;q=_mat(t,"MULTIPLY",_mat(t,"POWER",_mat(t,"SUBTRACT",1.,_mat(t,"DIVIDE",sx.outputs[2],k),cl_=True),1.5),f*2.2);t.links.new(q,mx.inputs[0]);e.inputs[0].default_value=(1,.50,.26,1);e.inputs[1].default_value=.85;t.links.new(tr.outputs[0],mx.inputs[1]);t.links.new(e.outputs[0],mx.inputs[2]);t.links.new(mx.outputs[0],o.inputs[0]);v=mesh("nebbia_velo",[(-400,y,0),(400,y,0),(400,y,k),(-400,y,k)],[(0,1,2,3)],m);v.visible_shadow=False;v.visible_diffuse=False;v.visible_glossy=False
        for sg in(-1,1): l=luce("facciate","AREA",(sg*4.9,34,3.2),1500,(1,.70,.42),70,1.6,guarda=(sg*10.5,34,3.6));l.visible_glossy=False;l.visible_camera=False
        # lampioni ad arco, fili, cassonetti
        lam=s.lamp=emis("lampada",(1,.70,.38),70);LB=Costr("lampione");LB.giro([(.13,0),(.13,.5),(.09,.62),(.06,.7)],M.ferro,14);LB.cil((0,0,.6),(0,0,5.2),.058,M.ferro,12,.042);P=[(0,0,5.2)]+[(1.35*math.sin(a)*1.0,0,5.2+.85*(1-math.cos(a*1.0))+.35*math.sin(a)) for a in np.linspace(.15,1.5,9)];LB.tubo(P,.034,M.ferro,8);e=P[-1];LB.giro([(.05,.16),(.12,.10),(.26,-.02),(.27,-.06)],M.ferro,20,(e[0],0,e[2]-.02));LB.giro([(0,-.11),(.12,-.10),(.21,-.055)],lam,20,(e[0],0,e[2]-.02));LB.giro([(.04,0),(.09,.03),(.09,.06),(.04,.09)],M.ferro,12,(0,0,2.4));lp=LB.fine(agg=False);s.luci_l=[]
        for i,(sg,y) in enumerate([(1,17.6),(-1,30.4),(1,45),(-1,59),(1,73),(-1,87),(1,101)]):
            inst(lp,(sg*5.05,y,.1),0 if sg<0 else math.pi)
            if i<5: l=luce("lampl","SPOT",(sg*(5.05-e[0]),y,5.85),620,(1,.66,.34),.16,spot=150,blend=.8,guarda=(sg*(5.05-e[0]),y,0));s.luci_l.append(l)
        pl=pbr("palo_l","Bark007",.6,(.42,.34,.28),bump=.4)
        for sg,ys in((-1,(-6,22,50,78,106)),):
            for y in ys: cil("palo",(sg*6.4,y,4.2),.12,8.4,pl,10,r2=.085);box("trav",(sg*6.4,y,8.0),(1.3,.09,.10),M.leg);[cil("isol",(sg*6.4+k,y,8.12),.035,.14,M.inf,8) for k in(-.55,-.2,.2,.55)]
            for a,b in zip(ys,ys[1:]):
                for k in(-.55,-.2,.2,.55): tubo("filo",[(sg*6.4+k,a+(b-a)*u,8.18-.75*4*u*(1-u)*(.9+.1*k)) for u in np.linspace(0,1,14)],.010,M.nero)
        for i,c in enumerate(((.03,.10,.05),(.03,.06,.16),(.28,.22,.02))): x,y=5.9,36.6+i*.75;mm=mat(f"bid{i}",c,.45);box("bid",(x,y,.62),(.62,.60,.92),mm,.03);box("bidc",(x-.02,y,1.10),(.70,.64,.07),mm,.02);[cil("bidr",(x+.28,y+k,.22),.09,.05,M.nero,12) for k in(-.24,.24)]
        # foglie cadute lungo il cordolo e sull'asfalto
        g=np.random.default_rng(9);N=9000 if pieno else 2200;y=g.uniform(-4,75,N);sg=np.where(g.random(N)<.5,-1,1);x=np.where(g.random(N)<.72,sg*(4.62-np.abs(g.normal(0,.22,N))),sg*g.uniform(0,6.4,N));z=np.where(np.abs(x)>4.7,.128,.012);C=np.stack([x,y,z],1);D=np.stack([g.normal(0,1,N),g.normal(0,1,N),g.normal(.05,.12,N)],1);link(foglie("cadute",C,D,.062,foglia_m("f_secca",(.24,.075,.012),(.42,.20,.03),.25),2,.75))
        if pieno:
            for sg in(-1,1): link(ciuffi("erba",6.70*sg-.05,6.70*sg+.05,-4,70,5200,.13,M.erba,int(5+sg),.12))
        # auto parcheggiate: cinque in vendita, le altre dei vicini
        s.auto=[]
        for i,(mod,n,c,x,y,a,b,dirz) in enumerate(s.PREZ):
            au=auto(mod,n,c,True,vedi=False);rz=-math.pi/2 if x<0 else math.pi/2;rz=-math.pi/2;q=copia(au["col"],"auto_"+n,(x,y,0),rz);s.auto.append((au,q,x,y,a,b))
        A_=[k[0] for k in s.auto];alt=[ricolora(A_[1],"B2",(.012,.013,.016)),ricolora(A_[4],"D2",(.50,.50,.49)),ricolora(A_[3],"E2",(.05,.10,.07)),ricolora(A_[2],"C2",(.20,.21,.23)),ricolora(A_[4],"D3",(.24,.035,.02))]
        for k,(x,y,rz) in enumerate([(3.42,16,-1),(-3.42,14.2,-1),(-3.42,22.5,-1),(-3.42,38.3,1),(-3.42,51,-1),(3.42,59,-1),(-3.42,61,-1),(3.42,44.6,1),(3.42,70,-1),(-3.42,74,-1),(-3.42,5.0,-1),(3.42,84,-1),(-3.42,90,1)]): copia(alt[k%5]["col"],f"vic{k}",(x,y,0),rz*math.pi/2)
        for k in A_: forza(k["coda"],0)
        tb=mat("tg_b",(.60,.61,.60),.35,0,.3);tl=mat("tg_l",(.01,.04,.35),.3)
        for au,(x,z,xr,zr) in zip(A_,((2.352,.40,-2.19,.84),(2.385,.495,-2.26,.97),(2.355,.445,-2.33,.75),(2.155,.51,-2.03,.905),(2.315,.46,-2.27,.79))):
            for xx,zz,s_ in((x,z,1),(xr,zr,-1)): q=[box("tgp",(xx,0,zz),(.012,.52,.112),tb,.003),*[box("tgb",(xx+s_*.0065,k*.24,zz),(.002,.038,.108),tl) for k in(-1,1)],box("tgc",(xx-s_*.006,0,zz),(.01,.55,.14),M.nero)];[(bpy.context.scene.collection.objects.unlink(o),au["col"].objects.link(o)) for o in q]
        # targhe pulite
        # cartellini di luce
        s.cart=[];tel=mat("cart_f",(.006,.007,.009),.55);filo=s.filo=emis("cart_filo",(1,.80,.55),5);s.bianco=emis("cart_b",(1,.97,.92),2.6);s.grigio=emis("cart_g",(1,.88,.74),.9)
        for i,(au,q,x,y,a,b) in enumerate(s.auto):
            P=vuoto(f"cart{i}",(x,y-.2,2.75));P.rotation_euler.z=-math.pi/2;hero=i==0;w,h=(1.95,.80);figlio(box("cf",(-.03,0,0),(.05,w,h),tel,.05),P);r=.05;W2,H2=w/2+.012,h/2+.012;pt=[]
            for cx,cy,a0 in((W2-r,H2-r,0),(-W2+r,H2-r,90),(-W2+r,-H2+r,180),(W2-r,-H2+r,270)): pt+=[(-.004,cx+r*math.cos(math.radians(a0+15*k)),cy+r*math.sin(math.radians(a0+15*k))) for k in range(7)]
            fl=emis(f"filo{i}",(1,.78,.50),4);figlio(tubo("cfl",pt,.011,fl,chiuso=True),P);nu=emis(f"num{i}",(1,.97,.93),2.6)
            t1=figlio(scritta("cn","",.40,nu,700),P);t1.location=(.002,0,-.10);t2=figlio(scritta("cv","",.17,s.grigio,500),P);t2.location=(.002,0,.235);ba=figlio(box("cb",(.004,0,.235),(.003,.80,.014),s.grigio),P);l=luce(f"cl{i}","AREA",(0,0,0),0,(1,.78,.52),1.5,.5);l.rotation_mode="XYZ";l.rotation_euler=(0,0,0);l.location=(0,0,-.45);figlio(l,P);l.visible_camera=False
            s.cart.append(dict(P=P,t1=t1,t2=t2,ba=ba,fl=fl,nu=nu,l=l,a=a,b=b,x=x,y=y,i=i))
        s.corsa=Corsa(s.cam,[(103.85,(1.2,-9,15.5),(-.2,30,7.5),27,-1,-5),(104.5,(1.4,2,9.6),(-.2,34,5.2),27,-1,-3),(105.3,(1.05,8.6,5.2),(-.15,36,3.7),28,-1,0),(106.1,(.55,13.2,3.3),(-.25,38,3.55),29,-1,1.5),(106.65,(.1,18.5,2.35),(-1.2,34,2.95),30,-1,2.5),(107.2,(-.9,25.8,1.75),(-3.0,33.5,2.15),30,-1,3)],.012)
        leggero();s.lamp.cycles.emission_sampling="NONE";print("COSTRUITA",round(time.time()-t0,1),"s, oggetti",len(bpy.data.objects),flush=True)
    def cielo(s,S):
        t=S.world.node_tree;env=[n for n in t.nodes if n.type=="TEX_ENVIRONMENT"][0];mp=[n for n in t.nodes if n.type=="MAPPING"][0];mp.inputs["Rotation"].default_value[2]=math.radians(-128.6);bg=t.nodes["Background"]
        g=t.nodes.new("ShaderNodeNewGeometry").outputs["Incoming"];sx=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(g,sx.inputs[0]);z=_mat(t,"MULTIPLY",sx.outputs[2],-1.);q=rampa(t,z,[(0.,(1.7,.72,.34)),(.10,(1.45,.68,.42)),(.30,(.86,.54,.50)),(.7,(.34,.33,.46))]).outputs[0];c=_mix(t,"MULTIPLY",1.,env.outputs[0],q);t.links.new(c,bg.inputs[0]);bg.inputs[1].default_value=.35
        s.sole=luce("sole","SUN",(0,0,20),1.5,(1,.42,.16),.02);s.sole.rotation_mode="QUATERNION";s.sole.rotation_quaternion=Vector((.13,-1,-.075)).to_track_quat("-Z","Y")
    def muovi(s,t):
        s.corsa(t);M=[s.cam]
        for c in s.cart:
            i=c["i"];q=p(t,104.35+i*.11,104.85+i*.11,"b");giu=p(t,105.45+i*.07,105.98+i*.07,"io");col=math.sin(cl((t-105.98-i*.07)/.3)*math.pi)*.05
            c["P"].location=(c["x"]*(.84,.82,.92,.86,.86)[i],c["y"]-.2,2.35+(.0,.0,1.35,.55,.75)[i]+.42*(1-giu)+.03*math.sin(t*2+i)-col);k=max(.001,q);c["P"].scale=(k,k,k);d=s.cam.location-c["P"].location;c["P"].rotation_euler=(0,0,math.atan2(d.y,d.x)*.75-math.pi/2*.25);M.append(c["P"])
        return M
    def luci(s,t):
        for c in s.cart:
            i=c["i"];g=p(t,105.45+i*.07,105.98+i*.07,"io");v=round((c["a"]+(c["b"]-c["a"])*g)/10)*10;c["t1"].data.body=f"{v:,}".replace(",",".")+" €";c["t2"].data.body="stima" if g<.02 else f"{c['a']:,}".replace(",",".")+" €";c["ba"].hide_render=g<.02
            on=0 if t<104.35+i*.11 else 1;b=cl((t-105.95-i*.07)/.08)*(1+1.6*math.exp(-max(0,t-105.98-i*.07)*5));alt_=1-(p(t,106.3,106.6) if i else 0)*.75
            for m,f,e in((c["fl"],(1,.78,.50),(.18,.45,1)),(c["nu"],(1,.97,.93),(.62,.80,1))):
                n=[n for n in m.node_tree.nodes if n.type=="EMISSION"][0];k=min(1,b);n.inputs[0].default_value=(*[f[j]*(1-k)+e[j]*k for j in range(3)],1)
            forza(c["fl"],on*(4+6*b)*alt_);forza(c["nu"],on*(2.4+1.2*b)*alt_);c["l"].data.energy=on*(26+50*b)*alt_;c["l"].data.color=(1,.78,.52) if b<.5 else (.35,.60,1)
