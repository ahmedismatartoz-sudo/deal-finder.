import sys,subprocess
from playwright.sync_api import sync_playwright
def pg(p):
    b=p.chromium.launch(); g=b.new_page(viewport={"width":1080,"height":1920}); g.goto("file:///home/claude/video/v3.html"); g.evaluate("document.fonts.ready.then(()=>1)"); g.wait_for_timeout(400); return b,g
with sync_playwright() as p:
    b,g=pg(p)
    if sys.argv[1]=="look":
        from PIL import Image; T=[.7,1.9,2.6,3.2,4.1,5.0,5.8,6.6,7.3,8.0,8.7,10.2,11.2,12.1,13.2,15.5]; W=Image.new("RGB",(8*250,2*436))
        for i,t in enumerate(T):
            g.evaluate(f"draw({t})"); g.screenshot(path="/tmp/f.png"); W.paste(Image.open("/tmp/f.png").convert("RGB").resize((244,434)),(i%8*250,i//8*436))
        W.save("look3.png")
    else:
        a,z,o=int(sys.argv[2]),int(sys.argv[3]),sys.argv[4]
        f=subprocess.Popen(f"ffmpeg -y -loglevel error -f image2pipe -c:v mjpeg -r 180 -i - -vf \"tmix=frames=6,select='eq(mod(n,6),5)',setpts=N/30/TB,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p\" -r 30 -c:v libx264 -crf 18 -preset veryfast {o}.tmp.mp4",shell=True,stdin=subprocess.PIPE)
        for i in range(a*6,z*6):
            g.evaluate(f"draw({(i//6)/30+(i%6)/6/60})"); f.stdin.write(g.screenshot(type="jpeg",quality=92))
        f.stdin.close(); assert f.wait()==0; import os; os.rename(o+".tmp.mp4",o)
    b.close()
