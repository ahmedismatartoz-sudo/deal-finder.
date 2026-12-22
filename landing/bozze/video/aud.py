import numpy as np, wave
sr=48000;D=16.5;n=int(sr*D);o=np.zeros((n,2));rg=np.random.default_rng(3)
def add(t,x,g=1,p=0):
    i=int(t*sr);x=x[:max(0,n-i)];o[i:i+len(x),0]+=x*g*(1-max(0,p));o[i:i+len(x),1]+=x*g*(1+min(0,p))
T=lambda d:np.arange(int(sr*d))/sr
def lp(x,f):
    X=np.fft.rfft(x);w=np.fft.rfftfreq(len(x),1/sr);return np.fft.irfft(X/(1+(w/f)**4),len(x))
def kick():
    t=T(.32);return np.sin(2*np.pi*(46*t+18*(1-np.exp(-t*32))/3.2))*np.exp(-t*11)
def hat():
    t=T(.06);x=rg.standard_normal(len(t));return (x-lp(x,6500))*np.exp(-t*70)
def clap():
    t=T(.18);x=rg.standard_normal(len(t));return (lp(x,5200)-lp(x,900))*np.exp(-t*24)
def whoosh(d):
    t=T(d);x=rg.standard_normal(len(t));e=np.sin(np.pi*t/d)**2.4;a=lp(x,900);b=lp(x,4200);return (a+(b-a)*(t/d))*e
def click():
    t=T(.05);return np.sin(2*np.pi*1900*t)*np.exp(-t*120)+.5*np.sin(2*np.pi*900*t)*np.exp(-t*90)
def tick(f):
    t=T(.14);return np.sin(2*np.pi*f*t)*np.exp(-t*34)
def boom():
    t=T(1.1);return np.sin(2*np.pi*(38*t+9*(1-np.exp(-t*9))))*np.exp(-t*3.4)
bt=.5
for i in range(int(D/bt)):
    t=i*bt
    if 1<=t<14: add(t,kick(),.85)
    if 1<=t<14 and i%2==1: add(t,clap(),.34)
    if 1<=t<14.2:
        for k in (.125,.25,.375): add(t+k,hat(),.13 if k==.25 else .07,.3 if k<.2 else -.3)
N=[55,55,65.41,49]
for i in range(int(D/.25)):
    t=i*.25
    if t<1 or t>14.2: continue
    f=N[int(t//2)%4];x=T(.24);s=sum(np.sin(2*np.pi*f*k*x)/k for k in range(1,7));add(t,lp(s,420)*np.exp(-x*7),.26 if i%2 else .13)
for j in range(9):
    f=N[j%4]*4;x=T(2.6);e=np.minimum(1,x/.6)*np.minimum(1,(2.6-x)/.6)
    for m,p in((1,-.4),(1.5,.4),(2.4 if j%4!=2 else 2.52,0)): add(j*2,np.sin(2*np.pi*f*m*x+.5*np.sin(2*np.pi*5*x))*e,.028,p)
for t,d in((.75,.6),(2.3,.5),(5.0,.6),(9.0,.55),(10.6,.5),(12.15,.45),(13.2,.35),(13.95,.5)): add(t,whoosh(d),.75)
for t in(1.05,5.4,9.45,14.4): add(t,boom(),.6)
for t in(3.4,11.95): add(t,click(),.55)
for i in range(5): add(6.2+i*.56,tick(660*2**(i/6)),.3)
for i in range(3): add(3.98+i*.08,tick(1100+i*220),.2)
for m in(1,1.26,1.5,2):
    x=T(2);add(14.4,np.sin(2*np.pi*220*m*x)*np.exp(-x*1.7),.1)
o=np.tanh(o*1.15);o[-int(.5*sr):]*=np.linspace(1,0,int(.5*sr))[:,None];o*=.84/np.abs(o).max()
w=wave.open("a2.wav","wb");w.setnchannels(2);w.setsampwidth(2);w.setframerate(sr);w.writeframes((o*32767).astype('<i2').tobytes())
