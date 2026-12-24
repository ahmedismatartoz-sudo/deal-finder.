"""film.py cartella larghezza campioni fps da a : rende i fotogrammi mancanti (si puo' fermare e riprendere)"""
import sys;sys.path.insert(0,sys.argv[1]);from apertura import *
d,w,sp,fps,a,b=sys.argv[2],int(sys.argv[3]),int(sys.argv[4]),float(sys.argv[5]),float(sys.argv[6]),float(sys.argv[7])
os.makedirs(d,exist_ok=True);F=Film(w,w*16//9//2*2,sp,blur=True);n0,n1=int(round(a*fps)),int(round(b*fps));T=time.time();n=0
for i in range(n0,n1):
    o=f"{d}/{i:04d}.jpg"
    if os.path.exists(o) or (len(sys.argv)>8 and i%int(sys.argv[8])): continue
    F.S.cycles.seed=i;F.scatta(i/fps,o,fps=max(fps,24),grana=.004);n+=1;print("MEDIA",round((time.time()-T)/n,1),"s/fot, restano",n1-i-1,flush=True)
