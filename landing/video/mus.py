import numpy as np, soundfile as sf, json, sys
V=json.load(open("voce.json")); m=sys.argv[1]
if m=="v": V=[x for x in V if x["id"] in("hook","net","power","backup","fine")]
sr=48000; D=sum(x["d"] for x in V); n=int(D*sr); vo=np.zeros(n); mu=np.zeros((n,2)); fx=np.zeros((n,2)); rg=np.random.default_rng(4)
def add(b,t,x,g=1,p=0):
    i=int(t*sr); x=x[:max(0,n-i)]
    if len(x): b[i:i+len(x),0]+=x*g*(1-max(0,p)); b[i:i+len(x),1]+=x*g*(1+min(0,p))
T=lambda d:np.arange(int(sr*d))/sr
def lp(x,f): X=np.fft.rfft(x);w=np.fft.rfftfreq(len(x),1/sr);return np.fft.irfft(X/(1+(w/f)**4),len(x))
def wh(d): t=T(d);x=rg.standard_normal(len(t));return (lp(x,900)+(lp(x,4200)-lp(x,900))*(t/d))*np.sin(np.pi*t/d)**2.4
def kick(): t=T(.3);return np.sin(2*np.pi*(46*t+18*(1-np.exp(-t*32))/3.2))*np.exp(-t*12)
def tick(f): t=T(.14);return np.sin(2*np.pi*f*t)*np.exp(-t*34)
a=0
for s in V:
    x,r=sf.read(s["id"]+".wav"); y=np.interp(np.arange(int(len(x)*sr/r))*r/sr,np.arange(len(x)),x); y=lp(y,11500); i=int(a*sr); y=y[:n-i]; vo[i:i+len(y)]+=y
    if a: add(fx,a-.32,wh(.55),.5)
    for k,t in enumerate(s["t"][1:]): add(fx,a+t+.05,tick(620+90*k),.16,.3*(-1)**k)
    a+=s["d"]
N=[55,55,65.41,49]; bt=60/104
for i in range(int(D/bt)):
    t=i*bt; add(mu,t,kick(),.5)
    for h in(0,.5):
        f=N[(i//8)%4]; x=T(bt*.5); add(mu,t+h*bt,lp(sum(np.sin(2*np.pi*f*q*x)/q for q in range(1,7)),380)*np.exp(-x*6),.2)
    z=T(.05); q=rg.standard_normal(len(z)); add(mu,t+bt/2,(q-lp(q,6500))*np.exp(-z*80),.07,.3)
for j in range(int(D/(bt*8))+1):
    f=N[j%4]*4; L=bt*8+1; x=T(L); e=np.minimum(1,x/1.2)*np.minimum(1,(L-x)/1.2)
    for mm,p in((1,-.4),(1.5,.4),(2.4 if j%4!=2 else 2.52,0)): add(mu,j*bt*8,np.sin(2*np.pi*f*mm*x)*e,.035,p)
env=lp(np.abs(vo),4); duck=1/(1+9*np.clip(env/env.max(),0,1)); vo/=np.abs(vo).max(); vo=np.tanh(vo*1.7)*.72
o=vo[:,None]+mu*.42*duck[:,None]+fx*.5; o[-int(.8*sr):]*=np.linspace(1,0,int(.8*sr))[:,None]; o*=.88/np.abs(o).max(); sf.write(f"a_{m}.wav",o,sr,subtype="PCM_16")
