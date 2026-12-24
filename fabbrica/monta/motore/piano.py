"""piano.py cartella_ripresa da a [gap_min=4] [gap_max=6] [parallasse=48] : istanti veri da girare (sessantesimi), fitti dove la telecamera corre o le luci cambiano, radi dove e' lenta.
Stampa i secondi separati da virgola, in ordine utile: prima i piu' larghi, poi quelli in mezzo (se ci si ferma prima il film c'e' comunque tutto)."""
import sys,json,numpy as np
def costo(C):
    """per ogni sessantesimo: quanti pixel (a 1280 di altezza) scorre il vicino rispetto al lontano, e quanto cambiano luci e oggetti"""
    V=np.array(C['v']).reshape(-1,4,4);P=np.array(C['p']).reshape(-1,4,4);R=V[:,:3,:3];pos=-np.einsum('nji,nj->ni',R,V[:,:3,3]);dp=np.linalg.norm(np.diff(pos,axis=0,prepend=pos[:1]),axis=1);fu=np.array(C['f']);f=P[:,1,1]*640
    vic=[]    # la cosa piu' vicina che conta: fuoco o schermi
    for i in range(len(V)):
        z=[fu[i]*.7]
        for k,a in C.get('schermi',{}).items():
            q=np.array(a[min(i,len(a)-1)]).reshape(4,3);w=-(R[i][2]@q.T+V[i][2,3]);xy=(V[i][:3,:3]@q.T+V[i][:3,3:]);ok=w>.05
            if ok.any() and (np.abs(xy[0][ok]/w[ok]*P[i][0,0])<1.3).any(): z.append(float(np.median(w[ok])))
        vic.append(max(.12,min(z)))
    par=f*dp/np.array(vic);av=-R[:,2];gi=np.degrees(np.arccos(np.clip((av[1:]*av[:-1]).sum(1),-1,1)));gi=np.concatenate([[0],gi])*f/57.3*.10      # il giro puro non scopre niente: pesa poco (cambia solo la scia)
    lu=np.array(C.get('luce') or np.zeros(len(V)));mo=np.zeros(len(V))
    for k,a in (C.get('mossi') or {}).items():
        M=np.array(a).reshape(-1,4,4);c=M[:,:3,3];mo=np.maximum(mo,np.linalg.norm(np.diff(c,axis=0,prepend=c[:1]),axis=1)*f/np.array(vic)*.35+np.abs(np.diff(M[:,:3,:3],axis=0,prepend=M[:1,:3,:3])).max((1,2))*18)
    return par+gi+np.minimum(mo,30),lu
def istanti(C,da,a,gm=4,gM=6,pmax=48,lmax=.45):
    p,l=costo(C);i0=C['da'];A,B=round(da*60),round(a*60);r=[A];i=A
    while i<B:
        s=x=0;j=i
        while j<B and j-i<gM:
            k=min(max(j+1-i0,0),len(p)-1);s+=p[k];x+=l[k]
            if j-i>=gm and (s>pmax or x>lmax): break
            j+=1
        i=max(j,i+1);r.append(min(i,B))
    r=sorted(set(r));return r
def ordine(r):
    """0, ultimo, poi a meta' a meta'"""
    o=[];st=[(0,len(r)-1)];v=set()
    for k in(0,len(r)-1):
        if k not in v: v.add(k);o.append(k)
    q=[(0,len(r)-1)]
    while q:
        a,b=q.pop(0)
        if b-a<2: continue
        m=(a+b)//2
        if m not in v: v.add(m);o.append(m)
        q+=[(a,m),(m,b)]
    return [r[k] for k in o]
if __name__=='__main__':
    a=sys.argv;C=json.load(open(a[1]+'/camera.json'));r=istanti(C,float(a[2]),float(a[3]),*[f(x) for f,x in zip((int,int,float,float),a[4:8])]);print(','.join(f'{x/60:.3f}' for x in ordine(r)))
