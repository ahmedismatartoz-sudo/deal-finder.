import sys,json,subprocess,os
from playwright.sync_api import sync_playwright
V=json.load(open("voce.json")); m=sys.argv[1]; ver=m=="v"
if ver: V=[x for x in V if x["id"] in("hook","net","power","backup","fine")]
W,H=(1080,1920) if ver else (1920,1080)
with sync_playwright() as p:
    b=p.chromium.launch(); g=b.new_page(viewport={"width":W,"height":H}); g.goto("file:///home/claude/v6/v.html"+("#v" if ver else "#h")); g.evaluate("document.fonts.ready.then(()=>1)"); T=g.evaluate("v=>setup(v)",V); g.evaluate("draw(0)"); g.wait_for_timeout(400)
    if sys.argv[2]=="look":
        from PIL import Image
        ts=[];a=0
        for s in V:
            ts+= [a+min(s["d"]-.4,s["t"][min(2,len(s["t"])-1)]+1.3), a+s["d"]-.6]; a+=s["d"]
        ts=[0]+ts; c=6 if ver else 4; w,h=(300,533) if ver else (480,270); r=-(-len(ts)//c); I=Image.new("RGB",(c*w,r*h))
        for i,t in enumerate(ts): g.evaluate(f"draw({t})"); g.screenshot(path="/tmp/f.png"); I.paste(Image.open("/tmp/f.png").convert("RGB").resize((w-4,h-4)),(i%c*w,i//c*h))
        I.save(f"look_{m}.png"); print(T,len(ts))
    else:
        k,n=int(sys.argv[2]),int(sys.argv[3]); N=int(T*30); a,z=N*k//n,N*(k+1)//n; o=f"p_{m}{k}.mp4"
        f=subprocess.Popen(f"ffmpeg -y -loglevel error -f image2pipe -c:v mjpeg -r 30 -i - -vf scale=out_color_matrix=bt709:out_range=tv,format=yuv420p -c:v libx264 -crf 18 -preset veryfast -threads 1 tmp_{o}",shell=True,stdin=subprocess.PIPE)
        for i in range(a,z): g.evaluate(f"draw({i/30})"); f.stdin.write(g.screenshot(type="jpeg",quality=92))
        f.stdin.close(); assert f.wait()==0; os.rename("tmp_"+o,o)
    b.close()
