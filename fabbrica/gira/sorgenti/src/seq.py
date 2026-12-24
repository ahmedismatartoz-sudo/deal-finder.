"""seq.py modulo Classe larghezza campioni fps da a nome: ripresa vera in look/seq/<nome>/%04d.jpg (parte da 0001, riprende da dov'era)"""
import sys,os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));import importlib,time
m=importlib.import_module(sys.argv[1]);w,sp,fps,a,b=int(sys.argv[3]),int(sys.argv[4]),float(sys.argv[5]),float(sys.argv[6]),float(sys.argv[7]);d=f"{m.L}/seq/{sys.argv[8]}";os.makedirs(d,exist_ok=True);n=int(round((b-a)*fps))+1
F=getattr(m,sys.argv[2])(w,w*16//9//2*2,sp,blur=True);T=time.time();k=0
for i in range(n):
    o=f"{d}/{i+1:04d}.jpg"
    if os.path.exists(o): continue
    F.S.cycles.seed=i;F.scatta(a+i/fps,o,fps=max(fps,24));k+=1;print("MEDIA",round((time.time()-T)/k,1),"s/fot, restano",n-i-1,flush=True)
