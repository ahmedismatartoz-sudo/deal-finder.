"""ritocco di luce e colore dagli EXR gia' resi, senza Blender: python3 rip/inf_svil.py nicchia vista esp contr sat [caldo]"""
import sys,os,struct,zlib,numpy as np
from PIL import Image
R="/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d"
src=open(R+"/src/comune_v1.py").read();i=src.index("def _giu(a):");j=src.index("def fotogramma(");t=src[i:j]
a0=t.index("    im=bpy.data.images.load(exr)");a1=t.index("    a=np.nan_to_num");t=t[:a0]+"    a=exr;h,w=a.shape[:2]\n"+t[a1:];exec(t)
def leggi(f):
    d=open(f,"rb").read();p=8;H={}
    def s(p): e=d.index(b"\0",p);return d[p:e].decode(),e+1
    while d[p]: n,p=s(p);ty,p=s(p);k=struct.unpack_from("<i",d,p)[0];p+=4;H[n]=d[p:p+k];p+=k
    p+=1;x0,y0,x1,y1=struct.unpack("<4i",H["dataWindow"]);w,h=x1-x0+1,y1-y0+1;ch=[];c=H["channels"];q=0
    while c[q]: e=c.index(b"\0",q);ch.append((c[q:e].decode(),struct.unpack_from("<i",c,e+1)[0]));q=e+17
    assert H["compression"][0]==3 and all(k[1]==1 for k in ch),(H["compression"],ch);nb=(h+15)//16;of=struct.unpack_from(f"<{nb}Q",d,p);A=np.zeros((h,w,len(ch)),np.float32)
    for o in of:
        y,sz=struct.unpack_from("<ii",d,o);r=d[o+8:o+8+sz];n=min(16,h-(y-y0));T=n*w*2*len(ch)
        if sz<T:
            b=np.frombuffer(zlib.decompress(r),np.uint8).astype(np.int64);b=b.copy();b[1:]-=128;b=(np.cumsum(b)&255).astype(np.uint8);k=(T+1)//2;u=np.empty(T,np.uint8);u[0::2]=b[:k];u[1::2]=b[k:];r=u.tobytes()
        v=np.frombuffer(r,"<f2").reshape(n,len(ch),w);A[y-y0:y-y0+n]=v.transpose(0,2,1)
    N=[c[0] for c in ch];return A[:,:,[next(i for i,x in enumerate(N) if x.split(".")[-1]==k) for k in "RGB"]].copy()
if __name__=="__main__":
    n,v=sys.argv[1:3];esp,con,sat=map(float,sys.argv[3:6]);k=float(sys.argv[6]) if len(sys.argv)>6 else 0
    a=leggi(f"{R}/resa/{n}_{v}.exr");a*=np.array([1+k,1,1-k],np.float32);im=sviluppa(a,esp=esp,bloom=.09,sat=sat,contr=con,vign=.16,grana=.004)
    lim=160 if v[0]=="d" and v[1:].isdigit() else 230;q=82;f=f"{R}/web/m/{n}/{v}.webp"
    while True:
        im.save(f,"WEBP",quality=q,method=6)
        if os.path.getsize(f)<=lim*1000: break
        q-=4
    im.save(f"{R}/prove/{n}_{v}.png");print(f,im.size,os.path.getsize(f)//1000,"KB q",q)
