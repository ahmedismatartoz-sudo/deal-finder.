"""lunga.py <src> larghezza campioni [angoli]: apertura buona in look/seq/apertura/%04d.jpg (numeri a 24 fps). Si ferma e riprende da sola.
24 fotogrammi veri al secondo nei passaggi veloci, 12 nei lenti; ordine: prima 1 ogni 4 (si controlla subito tutto il film), poi 1 ogni 2, poi i dispari veloci.
Con «angoli» scrive solo look/seq/apertura_angoli.json"""
import sys;sys.path.insert(0,sys.argv[1]);from apertura import *;import json
FPS=24;N=264;VEL=[(0,1.15),(3.0,3.95),(4.4,5.0),(5.85,8.1),(9.9,11.01)];veloce=lambda i:any(a<=i/FPS<b for a,b in VEL)
tutti=[i for i in range(N) if i%2==0 or veloce(i)];ordine=[i for i in tutti if i%4==0]+[i for i in tutti if i%4==2]+[i for i in tutti if i%2]
if __name__=="__main__":
    D=L+"/seq/apertura";os.makedirs(D,exist_ok=True);w,sp=int(sys.argv[2]),int(sys.argv[3]);h=w*16//9;h-=h%2
    F=Film(w,h,sp,blur=True)
    if "angoli" in sys.argv: json.dump(dict(fps=FPS,larghezza=1080,altezza=1920,ordine_angoli="alto-sx, alto-dx, basso-dx, basso-sx",fotogrammi=[F.angoli(i/FPS) for i in range(N)]),open(L+"/seq/apertura_angoli.json","w"));print("ANGOLI scritti");sys.exit()
    T=time.time();n=0
    for k,i in enumerate(ordine):
        o=f"{D}/{i:04d}.jpg"
        if os.path.exists(o) and os.path.getsize(o)>5000: continue
        while os.path.exists(L+"/PAUSA_APERTURA"): time.sleep(3)
        F.S.cycles.seed=i;F.scatta(i/FPS,o+".tmp.jpg",fps=FPS,grana=.004)
        if os.path.getsize(o+".tmp.jpg")>5000: os.replace(o+".tmp.jpg",o)
        n+=1;print(f"FATTI {k+1}/{len(ordine)} media {(time.time()-T)/n:.1f}s restano {(len(ordine)-k-1)*(time.time()-T)/n/60:.0f} min",flush=True)
