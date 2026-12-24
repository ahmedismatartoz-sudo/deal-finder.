"""testi.py · le scritte sul video finito: sottotitoli parola per parola, frase grande dell'aggancio, chiusura con il marchio, «Dati dimostrativi».
Tutto dentro la zona sicura (regole.json → testi), mai piu' di due righe, mai due scritte insieme nello stesso posto. Movimenti con curve morbide."""
import numpy as np,math
from PIL import Image,ImageDraw,ImageFont
from fab import libreria as L,memoria as M
Z=M.R['testi'];ZS=Z['zona_sicura'];W,H=1080,1920;CX=(ZS['sinistra']+W-ZS['destra'])//2;LARGO=W-ZS['sinistra']-ZS['destra']
F={}
def car(n,g=True):
    if (n,g) not in F: F[n,g]=ImageFont.truetype(f"{L.Q}/dati/caratteri/inter{'700' if g else '500'}.ttf",n)
    return F[n,g]
fuori=lambda x:1-(1-min(1,max(0,x)))**4
molla=lambda x:1+.0 if x>=1 else 0 if x<=0 else 1-math.exp(-7*x)*math.cos(9.5*x)
def largo(t,f): return f.getlength(t)-.02*f.size*len(t)
def scrivi(d,x,y,t,f,c):
    for ch in t: d.text((x,y+f.size*.97),ch,font=f,fill=c,anchor='ls');x+=f.getlength(ch)-.02*f.size
    return x
def gruppi(P):
    """parole -> gruppi corti che stanno su due righe; si spezza sulla punteggiatura"""
    G=[];g=[]
    for w in P:
        prova=g+[w];tot=sum(len(p[0]) for p in prova)+len(prova)
        if g and (tot>28 or len(prova)>6 or g[-1][0][-1] in '.?!:' or (g[-1][0][-1]==',' and len(g)>=3)): G.append(g);g=[w]
        else: g=prova
    if g: G.append(g)
    for i in range(1,len(G)):   # mai una parolina da sola: se ne prende una dal gruppo prima
        while sum(len(p[0]) for p in G[i])<7 and len(G[i-1])>2 and G[i-1][-1][0][-1] not in '.?!:': G[i].insert(0,G[i-1].pop())
    return G
class Pezza:
    """un'immagine con trasparenza da posare con scala e opacita'"""
    def __init__(s,im,cx,cy): s.a=np.asarray(im).astype(np.float32);s.im=im;s.cx,s.cy=cx,cy;s.c={}
    def posa(s,o,sc=1.,op=1.,dy=0.):
        if op<=.004: return
        k=round(sc,3)
        if k not in s.c:
            if len(s.c)>40: s.c.clear()
            i=s.im if k==1 else s.im.resize((max(2,round(s.im.width*k)),max(2,round(s.im.height*k))),Image.LANCZOS);a=np.asarray(i).astype(np.float32);s.c[k]=(a[...,2::-1]*(a[...,3:]/255),a[...,3:]/255)
        rgb,al=s.c[k];h,w=al.shape[:2];x,y=round(s.cx-w/2),round(s.cy+dy-h/2);x0,y0,x1,y1=max(0,x),max(0,y),min(W,x+w),min(H,y+h)
        if x1<=x0 or y1<=y0: return
        r=o[y0:y1,x0:x1].astype(np.float32);b=al[y0-y:y1-y,x0-x:x1-x]*op;o[y0:y1,x0:x1]=np.clip(r*(1-b)+rgb[y0-y:y1-y,x0-x:x1-x]*op+.5,0,255).astype(np.uint8)
def righe(P,f,mx):
    R=[[]];x=0
    for i,p in enumerate(P):
        w=largo(p,f)
        if R[-1] and x+w>mx: R.append([]);x=0
        R[-1].append((i,p,w));x+=w+.30*f.size
    return R
def sottotitolo(G,attiva):
    """una pastiglia scura e morbida, testo bianco, la parola detta in quel momento azzurra"""
    n=64;P=[p[0] for p in G]
    while n>Z['corpo_min'] and len(righe(P,car(n),LARGO-90))>2: n-=2
    f=car(n);R=righe(P,f,LARGO-90);al=round(n*1.18);w=max(sum(q[2] for q in r)+.30*n*(len(r)-1) for r in R);bw,bh=round(w+84),al*len(R)+52;S=2;im=Image.new('RGBA',(bw+60,bh+60));o=Image.new('RGBA',((bw+60)*S,(bh+60)*S));d=ImageDraw.Draw(o);d.rounded_rectangle((30*S,30*S,(30+bw)*S,(30+bh)*S),radius=38*S,fill=(10,12,17,248),outline=(255,255,255,26),width=2*S);im=o.resize(im.size,Image.LANCZOS);d=ImageDraw.Draw(im)
    for j,r in enumerate(R):
        x=30+bw/2-(sum(q[2] for q in r)+.30*n*(len(r)-1))/2
        for i,p,pw in r: scrivi(d,x,30+26+j*al+(al-n*.73)/2+n*.73-n*.97,p,f,(111,178,255,255) if i==attiva else (255,255,255,255));x+=pw+.30*n
    return im,len(R),n
def grande(t):
    """la frase dell'aggancio: grande, bianca, ombra morbida, niente scatola"""
    n=118;P=t.split();m=n
    while m>84 and len(righe(P,car(m),LARGO))>1: m-=2
    if len(righe(P,car(m),LARGO))==1: n=m   # se sta su una riga sola a misura ancora grande, una riga
    while n>74 and (len(righe(P,car(n),LARGO))>3 or max(largo(p,car(n)) for p in P)>LARGO): n-=4
    f=car(n);R=righe(P,f,LARGO);al=round(n*1.04)
    if len(R)>1:   # si va a capo dove respira la frase, se le righe ci stanno
        L_=[[]]
        for p in P: L_[-1].append(p);(p[-1] in '.,!?:' and p is not P[-1]) and L_.append([])
        if 1<len(L_)<=3 and max(sum(largo(p,f) for p in l)+.30*n*(len(l)-1) for l in L_)<=LARGO: R=[righe(l,f,LARGO*2)[0] for l in L_]
    im=Image.new('RGBA',(LARGO+160,al*len(R)+160));from PIL import ImageFilter as IF
    om=Image.new('RGBA',im.size);do=ImageDraw.Draw(om);d=ImageDraw.Draw(im)
    for j,r in enumerate(R):
        x=im.width/2-(sum(q[2] for q in r)+.30*n*(len(r)-1))/2
        for i,p,pw in r:
            for dd,c in((do,(0,0,0,235)),): scrivi(dd,x,70+j*al-n*.12+6,p,f,c)
            x+=pw+.30*n
    om=Image.alpha_composite(om.filter(IF.GaussianBlur(22)),om.filter(IF.GaussianBlur(7)));im=Image.alpha_composite(om,im);d=ImageDraw.Draw(im)
    for j,r in enumerate(R):
        x=im.width/2-(sum(q[2] for q in r)+.30*n*(len(r)-1))/2
        for i,p,pw in r: scrivi(d,x,70+j*al-n*.12,p,f,(255,255,255,255));x+=pw+.30*n
    return im,len(R),n
def marchio(cta):
    from PIL import ImageFilter as IF
    im=Image.new('RGBA',(LARGO+160,560));f1,f2=car(150),car(54,False);d=ImageDraw.Draw(im);x=im.width/2-largo('Skovo',f1)/2;scrivi(d,x,40,'Skovo',f1,(255,255,255,255));R=righe(cta.split(),f2,LARGO)
    for j,r in enumerate(R):
        x=im.width/2-(sum(q[2] for q in r)+.30*54*(len(r)-1))/2
        for i,p,pw in r: scrivi(d,x,212+j*66,p,f2,(214,226,246,255));x+=pw+.30*54
    om=im.copy();a=om.split()[3].filter(IF.GaussianBlur(20)).point(lambda v:min(255,int(v*1.8)));om=Image.merge('RGBA',[Image.new('L',im.size)]*3+[a]);return Image.alpha_composite(om,im)
def posto(Q,S,t):
    """altezza dei sottotitoli per tutta l'inquadratura: sotto lo schermo se c'e' posto, se no sul bordo basso del telefono (la barra dei tasti), mai in mezzo alle informazioni"""
    x=next((x for x in S if x['da']-1e-6<=t<x['a']),S[-1]);q=[r for r in Q if x['da']<=r[0]<x['a']];basso=H-ZS['basso']-64
    if not q: return basso-40
    sotto=max(r[4] for r in q)
    return round(min(basso,max(sotto+92,1180))) if sotto+92<=basso else basso
class Scritte:
    def __init__(s,C,V,S,durata,demo=True,Q=()):
        s.dur=durata;s.G=[];s.esami=[];ini_cta=S[-1]['da'] if S[-1]['sequenza'] is None and S[-1]['bersaglio']=='sfera' else None;s.cta=ini_cta
        for n,(o,sc) in enumerate(zip(V,C['scene'])):
            if ini_cta is not None and o['da']>=ini_cta-.05: continue
            for g in gruppi(o['parole']):
                q=[];y=posto(Q,S,g[0][1])
                for i in range(len(g)):
                    im,nr,corpo=sottotitolo(g,i);q.append(Pezza(im,CX,y))
                s.esami.append(dict(righe=nr,corpo=corpo,largo=q[0].im.width,y=y,alto=q[0].im.height));s.G.append((g[0][1],None,g,q))
        for i,g in enumerate(s.G): f=g[2][-1][2]+.28;s.G[i]=(g[0],min(f,s.G[i+1][0]) if i+1<len(s.G) else f)+g[2:]
        s.H=[];T=[(0.05,C['hook'].get('schermo'),2.5)]+[(V[n]['da']+.1,x.get('schermo'),min(2.3,V[n]['a']-V[n]['da']-.1)) for n,x in enumerate(C['scene']) if n and x.get('schermo') and not(ini_cta is not None and V[n]['da']>=ini_cta-.05)]
        if ini_cta is not None: T.append((ini_cta+.15,C['scene'][-1]['parlato'],durata-ini_cta-.1))   # l'ultima frase si legge in alto, sopra la sfera
        for t,x,d in T:
            if x:
                im,nr,corpo=grande(x);yb=ZS['alto']+im.height-160;cop=[q[0] for q in Q if t<=q[0]<=t+d and q[2]<yb-10];d=max(1.1,min([d]+[c-t for c in cop if c-t>.3]));s.H.append((t,t+d,Pezza(im,CX,ZS['alto']+im.height/2-80)));s.esami.append(dict(righe=nr,corpo=corpo,largo=im.width-160,y=ZS['alto'],alto=im.height,grande=True))
        s.m=Pezza(marchio(C['cta']),W//2,1508) if ini_cta is not None else None
        if demo: im=Image.new('RGBA',(420,60));scrivi(ImageDraw.Draw(im),0,8,M.R['dimostrativi']['scritta'],car(26,False),(255,255,255,150));s.demo=Pezza(im.crop((0,0,round(largo(M.R['dimostrativi']['scritta'],car(26,False)))+4,50)),ZS['sinistra']+110,H-58)
        else: s.demo=None
    def su(s,o,t):
        for a,b,g,Q in s.G:
            if a-.03<=t<b:
                i=max([k for k,p in enumerate(g) if p[1]-.03<=t] or [0]);u=(t-a+.03)/.24;v=min(1,(b-t)/.10);Q[i].posa(o,.90+.10*fuori(u),fuori(u*1.4)*v,14*(1-fuori(u)));break
        for a,b,p in s.H:
            if a<=t<b: u=(t-a)/.42;v=fuori((b-t)/.22);p.posa(o,round(1.10-.10*fuori(u)+.012*min(3,t-a),3),fuori(u*1.3)*v,0)
        if s.demo and (s.cta is None or t<s.cta) and t>.4: s.demo.posa(o,1,min(1,(t-.4)/.3))
        if s.m and t>=s.cta+.25: u=(t-s.cta-.25)/.7;s.m.posa(o,round(.94+.06*fuori(u),3),fuori(u))
        return o
