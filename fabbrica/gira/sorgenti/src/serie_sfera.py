"""serie_sfera.py cartella tinta [da a passo] : la serie 000-151.png per le schermate (640 px, trasparente, ciclo perfetto). Riprende da dove era rimasta."""
import sys,os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));from sfera_nucleo import *;import cv2
D,col=sys.argv[1],sys.argv[2];a,b,q=[int(x) for x in (sys.argv[3:6] or (0,152,1))];os.makedirs(D,exist_ok=True);L=640;CAM=(6,-.9,.75)
E0=np.zeros((2,4,3),np.float32)
yy,xx=np.mgrid[:L,:L].astype(np.float32);rr=np.hypot(xx-L/2+.5,yy-L/2+.5)/(L/2);ALFA=np.clip((1-rr)*(L/2)+.25,0,1)
def quadro(ph,tinte="blu",voce=0.,onda=0.,**k):
    """energia a grandezza naturale + vetro e riflessi a doppia grandezza (bordo pulito)"""
    e,_,_=rendi(L,CAM,m=1.004,tinte=tinte,env=E0,phi=ph,voce=voce,onda=onda,**{"passi":36,**k});v,_,_=rendi(L*2,CAM,m=1.004,tinte=tinte,phi=ph,**{**k,"passi":1,"guad":0,"caust":0,"sfuma":0})
    v=cv2.resize(v[...,:3],(L,L),interpolation=cv2.INTER_AREA);x=e[...,:3]+v
    return x
def salva(x,f):
    c=sviluppo(x,bagliore=.07);cv2.imwrite(f+".tmp.png",(np.dstack([c[...,::-1],ALFA])*255+.5).astype(np.uint8),[cv2.IMWRITE_PNG_COMPRESSION,7]);os.replace(f+".tmp.png",f)
if __name__=="__main__":
    import time;t0=time.time();n=0
    for i in range(a,b,q):
        f=f"{D}/{i:03d}.png"
        if os.path.exists(f): continue
        salva(quadro(2*math.pi*i/152,col),f);n+=1
        if n%10==0: print(i,round((time.time()-t0)/n,2),"s l'uno",flush=True)
    print("FATTO",D,n,round(time.time()-t0,1),flush=True)
