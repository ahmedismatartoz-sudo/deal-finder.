"""parole.py cartella fps uscita.mp4 [larghezza]: scritte nitide sopra i fotogrammi, poi video con l'audio"""
import sys,os,subprocess
from PIL import Image,ImageDraw,ImageFont,ImageFilter
V="/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/video2212";d,fps,out=sys.argv[1],float(sys.argv[2]),sys.argv[3];W=int(sys.argv[4]) if len(sys.argv)>4 else 1080;H=W*16//9
BL=(150,195,255);BI=(255,255,255)
# testo, y, corpo, allineamento, entra, esce, passo fra parole
T=[([[("Quest'auto",BI)],[("è",BI),("appena",BI),("scesa",BL)]],170,112,"l",3.5,6.05,.11),
   ([[("Sono",BI),("Jarvis.",BL)]],1330,160,"c",6.95,7.75,.16),
   ([[("L'intelligenza",BI)],[("artificiale",BI),("della",BI),("tua",BI)],[("concessionaria.",BL)]],150,106,"l",8.15,10.15,.09)]
fo={}
def F(m): return fo.setdefault(m,ImageFont.truetype(V+"/look/asset/inter700.ttf",round(m*W/1080)))
def cl(x): return max(0,min(1,x))
def scrivi(im,t):
    k=W/1080
    for righe,y,mis,al,a,b,ps in T:
        if not a<=t<b+.25: continue
        f=F(mis);sp=f.getlength(" ")*.9;n=0;L=Image.new("RGBA",im.size,(0,0,0,0));D=ImageDraw.Draw(L)
        for r,riga in enumerate(righe):
            tot=sum(f.getlength(w) for w,_ in riga)+sp*(len(riga)-1);x=70*k if al=="l" else (W-tot)/2
            for w,c in riga:
                q=cl((t-a-n*ps)/.32);q=1-(1-q)**3;u=cl((t-b)/.2);o=q*(1-u);n+=1
                if o>0: D.text((x,(y+r*mis*1.06+(1-q)*38-u*30)*k),w,font=f,fill=(*c,int(255*o)))
                x+=f.getlength(w)+sp
        om=Image.new("RGBA",im.size,(0,0,0,0));om.putalpha(L.getchannel("A").filter(ImageFilter.GaussianBlur(16*k)).point(lambda v:int(v*.55)));im=Image.alpha_composite(Image.alpha_composite(im,om),L)
    return im
fs=sorted(x for x in os.listdir(d) if x.endswith(".jpg"));t0=int(fs[0][:4])/fps
p=subprocess.Popen(["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(fps),"-i","-","-ss",str(t0),"-i",V+"/audio.wav","-shortest","-r","30","-c:v","libx264","-crf","17","-preset","medium","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart",out],stdin=subprocess.PIPE)
for x in fs:
    im=Image.open(f"{d}/{x}").convert("RGB")
    if im.size!=(W,H): im=im.resize((W,H),Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.6,45,2))
    p.stdin.write(scrivi(im.convert("RGBA"),int(x[:4])/fps).convert("RGB").tobytes())
p.stdin.close();p.wait();print(out)
