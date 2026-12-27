"""ritocco di luce dagli EXR di autofficine, senza Blender: python3 rip/autofficine_svil.py vista esp contr sat"""
import sys,os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from inf_svil import *
v,e,c,s=sys.argv[1],*map(float,sys.argv[2:5]);a=leggi(f"{R}/resa/autofficine/{v}.exr");im=sviluppa(a,esp=e,bloom=.07,sat=s,contr=c,vign=.20,grana=.004).convert("RGB");lim=160 if v in("d1","d2","d3") else 230;q=84
while True:
    im.save(f"{R}/web/m/autofficine/{v}.webp","WEBP",quality=q,method=6)
    if os.path.getsize(f"{R}/web/m/autofficine/{v}.webp")<=lim*1000: break
    q-=4
print(v,im.size,q)
