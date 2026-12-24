"""volo_s.py · curve della telecamera del film «La concessionaria che lavora mentre dormi»: un volo solo. (t, posizione, mira, lente, diaframma, fuoco|None, rollio)"""
import numpy as np
class Spline:
    def __init__(s,x,y):
        s.x=x=np.asarray(x,float);Y=np.asarray(y,float);n=len(x);h=np.diff(x);A=np.zeros((n,n));B=np.zeros_like(Y);A[0,0]=2*h[0];A[0,1]=h[0];B[0]=6*(Y[1]-Y[0])/h[0];A[-1,-1]=2*h[-1];A[-1,-2]=h[-1];B[-1]=-6*(Y[-1]-Y[-2])/h[-1]
        for i in range(1,n-1):A[i,i-1]=h[i-1];A[i,i]=2*(h[i-1]+h[i]);A[i,i+1]=h[i];B[i]=6*((Y[i+1]-Y[i])/h[i]-(Y[i]-Y[i-1])/h[i-1])
        s.Y=Y;s.h=h;s.M=np.linalg.solve(A,B)
    def __call__(s,t):
        t=min(max(t,s.x[0]),s.x[-1]);i=int(np.clip(np.searchsorted(s.x,t)-1,0,len(s.h)-1));h=s.h[i];a=(s.x[i+1]-t)/h;b=(t-s.x[i])/h;return a*s.Y[i]+b*s.Y[i+1]+((a**3-a)*s.M[i]+(b**3-b)*s.M[i+1])*h*h/6
class Volo:
    def __init__(s,K):
        s.T=[k[0] for k in K];s.c=Spline(s.T,[list(k[1])+list(k[2])+[np.log(k[3]),np.log(k[4])]+list(k[5] if len(k)>5 and k[5] is not None else k[2])+[k[6] if len(k)>6 else 0] for k in K])
    def __call__(s,t):
        q=s.c(t);return q[:3],q[3:6],float(np.exp(q[6])),float(np.exp(q[7])),q[8:11],float(q[11])
