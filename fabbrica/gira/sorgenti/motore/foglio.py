"""foglio.py video.mp4 foglio.jpg [passo=0.75] [largh=150] [colonne=12] : un fotogramma ogni passo secondi col tempo scritto sotto"""
import sys,cv2,numpy as np
v,o=sys.argv[1:3];p=float((sys.argv[3:] or ['.75'])[0]);w=int((sys.argv[4:] or ['150'])[0]);n=int((sys.argv[5:] or ['12'])[0]);c=cv2.VideoCapture(v);f=c.get(5);N=int(c.get(7));L=[];h=w*16//9;pr=-1;t=0.
for i in range(N):
    ok=c.grab()
    if not ok: break
    if i+.5>=t*f:
        im=cv2.resize(c.retrieve()[1],(w,h),interpolation=cv2.INTER_AREA);q=np.zeros((h+18,w+4,3),np.uint8);q[:h,2:w+2]=im;cv2.putText(q,f'{t:.2f}',(6,h+14),0,.42,(200,200,200),1,16);L.append(q);t+=p
while len(L)%n: L.append(np.zeros_like(L[0]))
F=np.vstack([np.hstack(L[k:k+n]) for k in range(0,len(L),n)]);k=min(1,1600/max(F.shape[:2])) if '--pieno' not in sys.argv else 1;cv2.imwrite(o,cv2.resize(F,None,fx=k,fy=k,interpolation=cv2.INTER_AREA) if k<1 else F,[1,88])
