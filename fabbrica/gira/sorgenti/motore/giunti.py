"""giunti.py video.mp4 uscita.jpg : per ogni attacco di film.json, 6 fotogrammi attorno al passaggio (−0,20 −0,10 −0,03 +0,03 +0,10 +0,20 s)"""
import sys,json,os,cv2,numpy as np
Q=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));A=[a['t'] for a in json.load(open(Q+'/film.json'))['attacchi']];c=cv2.VideoCapture(sys.argv[1]);f=c.get(5);R=[]
for T in A:
    r=[]
    for d in(-.2,-.1,-.034,.034,.1,.2):
        c.set(1,max(0,round((T+d)*f)));ok,im=c.read();im=cv2.resize(im,(128,228),interpolation=3) if ok else np.zeros((228,128,3),np.uint8);r.append(im)
    b=np.hstack(r);cv2.putText(b,f'{T:.1f}',(4,16),0,.5,(255,255,255),1,16);b[:, 383:385]=(0,200,255);R.append(b)
while len(R)%2: R.append(np.zeros_like(R[0]))
n=len(R)//2;S=np.hstack([np.vstack(R[:n]),np.zeros((228*n,12,3),np.uint8),np.vstack(R[n:])]);cv2.imwrite(sys.argv[2],S,[1,88])
