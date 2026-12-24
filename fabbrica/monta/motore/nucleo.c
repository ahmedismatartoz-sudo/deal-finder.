// nucleo.c · parti pesanti di monta.py (un solo filo: si lavora a pezzi paralleli)
// gcc -O3 -march=native -ffast-math -shared -fPIC nucleo.c -o nucleo.so -lm
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
static inline float mn(float a,float b){return a<b?a:b;} static inline float mx_(float a,float b){return a>b?a:b;}

// un triangolo piccolo nello z-buffer (z interpolata come 1/z)
static inline void tri(float x0,float y0,float i0,float x1,float y1,float i1,float x2,float y2,float i2,uint8_t g,int W,int H,float*restrict zb,uint8_t*restrict gb){
  float ar=(x1-x0)*(y2-y0)-(x2-x0)*(y1-y0); if(fabsf(ar)<1e-7f) return; float ia=1.f/ar;
  float fx0=mn(x0,mn(x1,x2)),fx1=mx_(x0,mx_(x1,x2)),fy0=mn(y0,mn(y1,y2)),fy1=mx_(y0,mx_(y1,y2));
  if(fx1<0||fy1<0||fx0>W-1||fy0>H-1) return;
  int xa=(int)ceilf(fx0-1e-3f),xb=(int)floorf(fx1+1e-3f),ya=(int)ceilf(fy0-1e-3f),yb=(int)floorf(fy1+1e-3f);
  if(xa<0)xa=0; if(ya<0)ya=0; if(xb>W-1)xb=W-1; if(yb>H-1)yb=H-1;
  float dxa=(y1-y2)*ia,dya=(x2-x1)*ia,dxb=(y2-y0)*ia,dyb=(x0-x2)*ia;
  for(int y=ya;y<=yb;y++){ float*z=zb+(size_t)y*W;uint8_t*gg=gb+(size_t)y*W;
    for(int x=xa;x<=xb;x++){ float a=1+(x-x0)*dxa+(y-y0)*dya, b=(x-x0)*dxb+(y-y0)*dyb;
      // a = peso del vertice 0, b = peso del vertice 1
      float c=1-a-b; if(a<-1e-3f||b<-1e-3f||c<-1e-3f) continue;
      float iz=a*i0+b*i1+c*i2; if(iz<=0) continue; float d=1.f/iz; if(d<z[x]){z[x]=d;gg[x]=g;} } } }

// porta la profondita' di un fotogramma vero nella vista d'arrivo. ks={1/p00,1/p11,p02,p12} kt={p00,p11,p02,p12} A=ng matrici 3x4
void raster(const float*z,const uint8_t*g,int w,int h,const float*ks,const float*A,const float*kt,int W,int H,float*zb,uint8_t*gb,float rap){
  size_t n=(size_t)w*h; float*vx=malloc(n*4),*vy=malloc(n*4),*vi=malloc(n*4);
  for(int y=0;y<h;y++){ float ny=1-(y+.5f)/h*2; size_t o=(size_t)y*w;
    for(int x=0;x<w;x++){ float Z=z[o+x]; float nx=(x+.5f)/w*2-1; const float*a=A+12*(g?g[o+x]:0);
      float X=(nx+ks[2])*Z*ks[0],Y=(ny+ks[3])*Z*ks[1],C=-Z;
      float tx=a[0]*X+a[1]*Y+a[2]*C+a[3],ty=a[4]*X+a[5]*Y+a[6]*C+a[7],tz=a[8]*X+a[9]*Y+a[10]*C+a[11];
      float d=-tz; float id=(Z>0&&d>1e-3f)?1.f/d:0.f;
      vx[o+x]=((kt[0]*tx+kt[2]*tz)*id*.5f+.5f)*W-.5f; vy[o+x]=(.5f-(kt[1]*ty+kt[3]*tz)*id*.5f)*H-.5f; vi[o+x]=id; } }
  for(int y=0;y<h-1;y++) for(int x=0;x<w-1;x++){ size_t a=(size_t)y*w+x,b=a+1,c=a+w,d=c+1;
      if(vi[a]<=0||vi[b]<=0||vi[c]<=0||vi[d]<=0) continue;
      if(g&&(g[a]!=g[b]||g[a]!=g[c]||g[a]!=g[d])) continue;
      float z0=mn(mn(z[a],z[b]),mn(z[c],z[d])),z1=mx_(mx_(z[a],z[b]),mx_(z[c],z[d]));
      if(z1>z0*rap){ // piano di taglio o bordo? in 1/z un piano e' lineare: si tiene solo se la seconda differenza e' piccola
        float q=fabsf(1/z[a]+1/z[d]-1/z[b]-1/z[c])*z0; if(q>.004f||z1>z0*1.5f) continue;
        // due bordi allineati darebbero q=0: controlla la pendenza con i vicini
        int ok=1; if(x>0&&x<w-2){ float s0=1/z[b]-1/z[a],s1=1/z[b+1]-1/z[b],s2=1/z[a]-1/z[a-1]; if(fabsf(s0-s1)>.35f*(fabsf(s0)+1e-6f)&&fabsf(s0-s2)>.35f*(fabsf(s0)+1e-6f)) ok=0; }
        if(ok&&y>0&&y<h-2){ float s0=1/z[c]-1/z[a],s1=1/z[c+w]-1/z[c],s2=1/z[a]-1/z[a-w]; if(fabsf(s0-s1)>.35f*(fabsf(s0)+1e-6f)&&fabsf(s0-s2)>.35f*(fabsf(s0)+1e-6f)) ok=0; }
        if(!ok) continue; }
      uint8_t gg=g?g[a]:0;
      tri(vx[a],vy[a],vi[a],vx[b],vy[b],vi[b],vx[d],vy[d],vi[d],gg,W,H,zb,gb); tri(vx[a],vy[a],vi[a],vx[d],vy[d],vi[d],vx[c],vy[c],vi[c],gg,W,H,zb,gb); }
  free(vx);free(vy);free(vi); }

// buchi rimasti: prende il lato piu' lontano (lo sfondo che si scopre)
void riempi(float*zb,uint8_t*gb,int W,int H,float vuoto){
  for(int y=0;y<H;y++){ float*z=zb+(size_t)y*W;uint8_t*g=gb+(size_t)y*W;int x=0;
    while(x<W){ if(z[x]<vuoto){x++;continue;} int a=x; while(x<W&&z[x]>=vuoto)x++; float zl=a>0?z[a-1]:-1,zr=x<W?z[x]:-1; if(zl<0&&zr<0) continue;
      int s=(zr<0)||(zl>=zr); float v=s?zl:zr;uint8_t gg=s?g[a-1]:g[x]; for(int k=a;k<x;k++){z[k]=v;g[k]=gg;} } }
  for(int x=0;x<W;x++){ int y=0; while(y<H&&zb[(size_t)y*W+x]>=vuoto)y++; if(y&&y<H) for(int k=0;k<y;k++){zb[(size_t)k*W+x]=zb[(size_t)y*W+x];gb[(size_t)k*W+x]=gb[(size_t)y*W+x];}
    for(;y<H;y++) if(zb[(size_t)y*W+x]>=vuoto){zb[(size_t)y*W+x]=zb[(size_t)(y-1)*W+x];gb[(size_t)y*W+x]=gb[(size_t)(y-1)*W+x];} } }

// per ogni punto d'arrivo: dove sta nel fotogramma vero e se li' si vede davvero. kti={1/p00,1/p11,p02,p12} ks={p00,p11,p02,p12}
void mappe(const float*zb,const uint8_t*gb,int W,int H,const float*kti,const float*B,const float*ks,const float*zs,int w,int h,float t0,float t1,float*mx,float*my,float*vis){
  float k=1.f/(t1-t0);
  for(int y=0;y<H;y++){ float ny=1-(y+.5f)/H*2; size_t o=(size_t)y*W;
    for(int x=0;x<W;x++){ float Z=zb[o+x],nx=(x+.5f)/W*2-1; const float*a=B+12*gb[o+x]; float X=(nx+kti[2])*Z*kti[0],Y=(ny+kti[3])*Z*kti[1],C=-Z;
      float tx=a[0]*X+a[1]*Y+a[2]*C+a[3],ty=a[4]*X+a[5]*Y+a[6]*C+a[7],tz=a[8]*X+a[9]*Y+a[10]*C+a[11]; float d=-tz;
      if(!(d>1e-3f)){mx[o+x]=-9;my[o+x]=-9;vis[o+x]=0;continue;} float id=1.f/d;
      float px=((ks[0]*tx+ks[2]*tz)*id*.5f+.5f)*w-.5f,py=(.5f-(ks[1]*ty+ks[3]*tz)*id*.5f)*h-.5f; mx[o+x]=px;my[o+x]=py;
      if(px<-.75f||py<-.75f||px>w-.25f||py>h-.25f){vis[o+x]=0;continue;}
      int x0=(int)floorf(px),y0=(int)floorf(py),x1=x0+1,y1=y0+1; if(x0<0)x0=0; if(y0<0)y0=0; if(x1>w-1)x1=w-1; if(y1>h-1)y1=h-1; if(x0>w-1)x0=w-1; if(y0>h-1)y0=h-1;
      float A=zs[(size_t)y0*w+x0],B_=zs[(size_t)y0*w+x1],C_=zs[(size_t)y1*w+x0],D=zs[(size_t)y1*w+x1]; float lo=mn(mn(A,B_),mn(C_,D)),hi=mx_(mx_(A,B_),mx_(C_,D));
      float e=d<lo?lo*id-1:(d>hi?d/hi-1:0); float v=(t1-e)*k; vis[o+x]=v<0?0:(v>1?1:v); } } }

// campionamento Catmull-Rom di un'immagine float a c canali (bordo replicato) con peso; somma in out += peso*colore
static inline void pesi(float f,float*w){ float f2=f*f,f3=f2*f; w[0]=-.5f*f+f2-.5f*f3; w[1]=1-2.5f*f2+1.5f*f3; w[2]=.5f*f+2*f2-1.5f*f3; w[3]=-.5f*f2+.5f*f3; }
void campiona(const float*restrict im,int w,int h,const float*restrict mx,const float*restrict my,const float*restrict pe,size_t n,float*restrict out){
  for(size_t i=0;i<n;i++){ float p=pe[i]; if(p<=0) continue; float x=mx[i],y=my[i]; if(x<-1)x=-1; if(y<-1)y=-1; if(x>w)x=w; if(y>h)y=h;
    int xi=(int)floorf(x),yi=(int)floorf(y); float wx[4],wy[4]; pesi(x-xi,wx); pesi(y-yi,wy); float s[4]={0,0,0,0};
    if(xi>=1&&yi>=1&&xi<w-2&&yi<h-2){ const float*b=im+((size_t)(yi-1)*w+xi-1)*4;
      for(int j=0;j<4;j++){ const float*q=b+(size_t)j*w*4; float r[4]; for(int c=0;c<4;c++) r[c]=q[c]*wx[0]+q[4+c]*wx[1]+q[8+c]*wx[2]+q[12+c]*wx[3]; for(int c=0;c<4;c++) s[c]+=r[c]*wy[j]; } }
    else for(int j=0;j<4;j++){ int yy=yi-1+j; yy=yy<0?0:(yy>h-1?h-1:yy); for(int k=0;k<4;k++){ int xx=xi-1+k; xx=xx<0?0:(xx>w-1?w-1:xx); const float*q=im+((size_t)yy*w+xx)*4; float q2=wx[k]*wy[j]; for(int c=0;c<4;c++) s[c]+=q[c]*q2; } }
    for(int c=0;c<4;c++) out[i*4+c]+=s[c]*p; } }

// pagina dello schermo dentro l'inquadratura, media su piu' istanti (scia). inv = nk matrici 3x3 (pixel d'arrivo -> pixel pagina omogenei, terza riga = 1/profondita')
// out = 4 canali premoltiplicati (bgr 0..255, copertura 0..1) sul riquadro x0,y0,x1,y1 di larghezza (x1-x0); pr = profondita' all'istante centrale (0 se dietro)
void pagina(const uint8_t*im,int pw,int ph,const double*inv,int nk,int x0,int y0,int x1,int y1,float*out,float*pr,float raggio,float bordo){
  int bw=x1-x0; float qk=1.f/nk;
  for(int y=y0;y<y1;y++){ float*o=out+(size_t)(y-y0)*bw*4; float*p=pr+(size_t)(y-y0)*bw;
    for(int k=0;k<nk;k++){ const double*m=inv+9*k;
      // bordo morbido di un pixel: distanza dal bordo in pixel d'arrivo ~ distanza in pixel pagina / scala locale
      for(int x=x0;x<x1;x++){ double X=x+.5,Y=y+.5; double q=m[6]*X+m[7]*Y+m[8]; if(k==nk/2) p[x-x0]=q>1e-6?(float)(1/q):0.f; if(q<=1e-6) continue; float iq=(float)(1/q); float u=(float)(m[0]*X+m[1]*Y+m[2])*iq,v=(float)(m[3]*X+m[4]*Y+m[5])*iq;
        float sc=(float)(sqrt((m[0]-u*m[6])*(m[0]-u*m[6])+(m[3]-v*m[6])*(m[3]-v*m[6])))*iq, sv=(float)(sqrt((m[1]-u*m[7])*(m[1]-u*m[7])+(m[4]-v*m[7])*(m[4]-v*m[7])))*iq; if(sc<1e-4f)sc=1e-4f; if(sv<1e-4f)sv=1e-4f;
        // copertura con angoli tondi
        float dx=mn(u,pw-u),dy=mn(v,ph-v),dd; if(raggio>0&&bordo<=1&&dx<raggio&&dy<raggio){ float ax=raggio-dx,ay=raggio-dy; dd=raggio-sqrtf(ax*ax+ay*ay); dd/=mx_(sc,sv);} else dd=mn(dx/sc,dy/sv);
        float cv=dd+.5f+bordo; if(cv<=0) continue; if(cv>1)cv=1; cv*=qk;
        u-=.5f;v-=.5f; if(u<0)u=0; if(v<0)v=0; if(u>pw-1.001f)u=pw-1.001f; if(v>ph-1.001f)v=ph-1.001f; int ui=(int)u,vi=(int)v; float fu=u-ui,fv=v-vi; const uint8_t*a=im+((size_t)vi*pw+ui)*3,*b=a+(size_t)pw*3;
        float w00=(1-fu)*(1-fv)*cv,w10=fu*(1-fv)*cv,w01=(1-fu)*fv*cv,w11=fu*fv*cv; float*r=o+(x-x0)*4;
        for(int c=0;c<3;c++) r[c]+=a[c]*w00+a[3+c]*w10+b[c]*w01+b[3+c]*w11; r[3]+=cv; } } } }

// l'alone sfocato di cio' che sta davanti si muove con lui: allarga le sagome vicine di r pixel sopra cio' che sta dietro
void dilata(const float*z,const uint8_t*g,const float*r,int w,int h,float rap,float*zo,uint8_t*go){
  memcpy(zo,z,(size_t)w*h*4); if(g)memcpy(go,g,(size_t)w*h); else memset(go,0,(size_t)w*h);
  for(int y=0;y<h;y++) for(int x=0;x<w;x++){ size_t o=(size_t)y*w+x; float z0=z[o],lim=z0*rap; 
    int b=(x>0&&z[o-1]>lim)||(x<w-1&&z[o+1]>lim)||(y>0&&z[o-w]>lim)||(y<h-1&&z[o+w]>lim); if(!b) continue;
    float R=r[o]; int ri=(int)ceilf(R); float R2=R*R; uint8_t gg=g?g[o]:0;
    for(int dy=-ri;dy<=ri;dy++){ int yy=y+dy; if(yy<0||yy>=h) continue; float q=R2-(float)dy*dy; if(q<0) continue; int m=(int)sqrtf(q); int xa=x-m,xb=x+m; if(xa<0)xa=0; if(xb>w-1)xb=w-1; float*zz=zo+(size_t)yy*w; const float*zs=z+(size_t)yy*w; uint8_t*gz=go+(size_t)yy*w;
      for(int xx=xa;xx<=xb;xx++) if(zs[xx]>lim&&z0<zz[xx]){zz[xx]=z0;gz[xx]=gg;} } } }
