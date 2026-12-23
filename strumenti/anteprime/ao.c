#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
#include <omp.h>
typedef struct{float a[3],b[3],c[3];}Tr;typedef struct{float l[3],h[3];int s,n,r;}No;
Tr*T;int nt;int*ix;No*B;int nb;float(*ce)[3];static int ax;static int cmp(const void*x,const void*y){float d=ce[*(int*)x][ax]-ce[*(int*)y][ax];return d<0?-1:d>0;}
int costr(int s,int n){int k=nb++;No*o=&B[k];for(int i=0;i<3;i++){o->l[i]=1e9;o->h[i]=-1e9;}for(int j=s;j<s+n;j++){float*p=(float*)&T[ix[j]];for(int v=0;v<3;v++)for(int i=0;i<3;i++){float q=p[v*3+i];if(q<o->l[i])o->l[i]=q;if(q>o->h[i])o->h[i]=q;}}
if(n<=6){o->s=s;o->n=n;return k;}o->n=0;float m=-1;int a=0;for(int i=0;i<3;i++){float e=o->h[i]-o->l[i];if(e>m){m=e;a=i;}}ax=a;qsort(ix+s,n,sizeof(int),cmp);costr(s,n/2);int r=costr(s+n/2,n-n/2);B[k].r=r;return k;}
float raggio(float*o,float*d,float mx){int st[64],sp=0;st[sp++]=0;float iv[3]={1/(d[0]+1e-12f),1/(d[1]+1e-12f),1/(d[2]+1e-12f)},best=mx;while(sp){No*n=&B[st[--sp]];float t0=0,t1=best;for(int i=0;i<3;i++){float a=(n->l[i]-o[i])*iv[i],b=(n->h[i]-o[i])*iv[i];if(a>b){float q=a;a=b;b=q;}if(a>t0)t0=a;if(b<t1)t1=b;}if(t0>t1)continue;if(!n->n){st[sp++]=n->r;st[sp++]=(int)(n-B)+1;continue;}
for(int j=0;j<n->n;j++){Tr*q=&T[ix[n->s+j]];float e1[3],e2[3],p[3],s[3],u,v,t;for(int i=0;i<3;i++){e1[i]=q->b[i]-q->a[i];e2[i]=q->c[i]-q->a[i];s[i]=o[i]-q->a[i];}p[0]=d[1]*e2[2]-d[2]*e2[1];p[1]=d[2]*e2[0]-d[0]*e2[2];p[2]=d[0]*e2[1]-d[1]*e2[0];float de=e1[0]*p[0]+e1[1]*p[1]+e1[2]*p[2];if(fabsf(de)<1e-12f)continue;de=1/de;u=(s[0]*p[0]+s[1]*p[1]+s[2]*p[2])*de;if(u<0||u>1)continue;float w[3]={s[1]*e1[2]-s[2]*e1[1],s[2]*e1[0]-s[0]*e1[2],s[0]*e1[1]-s[1]*e1[0]};v=(d[0]*w[0]+d[1]*w[1]+d[2]*w[2])*de;if(v<0||u+v>1)continue;t=(e2[0]*w[0]+e2[1]*w[1]+e2[2]*w[2])*de;if(t>1e-4f&&t<best)best=t;}}return best;}
static unsigned rs(unsigned*s){*s^=*s<<13;*s^=*s>>17;*s^=*s<<5;return*s;}static float rf(unsigned*s){return (rs(s)>>8)/16777216.f;}
float occ(float*p,float*n,int N,float dist,float y0,int terra,unsigned sd){float l=sqrtf(n[0]*n[0]+n[1]*n[1]+n[2]*n[2])+1e-9f,z[3]={n[0]/l,n[1]/l,n[2]/l},x[3],y[3];float h[3]={fabsf(z[0])>.9f?0:1,fabsf(z[0])>.9f?1:0,0};x[0]=h[1]*z[2]-h[2]*z[1];x[1]=h[2]*z[0]-h[0]*z[2];x[2]=h[0]*z[1]-h[1]*z[0];l=sqrtf(x[0]*x[0]+x[1]*x[1]+x[2]*x[2]);for(int i=0;i<3;i++)x[i]/=l;y[0]=z[1]*x[2]-z[2]*x[1];y[1]=z[2]*x[0]-z[0]*x[2];y[2]=z[0]*x[1]-z[1]*x[0];
float o[3]={p[0]+z[0]*.004f,p[1]+z[1]*.004f,p[2]+z[2]*.004f},S=0;unsigned s=sd*2654435761u+12345;for(int k=0;k<N;k++){float u=(k+rf(&s))/N,f=6.2831853f*rf(&s),r=sqrtf(u),w=sqrtf(1-u),d[3];for(int i=0;i<3;i++)d[i]=x[i]*r*cosf(f)+y[i]*r*sinf(f)+z[i]*w;float t=raggio(o,d,dist);if(terra&&d[1]<0){float g=(y0-o[1])/d[1];if(g>0&&g<t)t=g;}S+=1-powf(1-t/dist,.8f)*(t<dist);}return S/N;}
int main(int c,char**v){FILE*f=fopen(v[1],"rb");fseek(f,0,2);long L=ftell(f);rewind(f);char*D=malloc(L);fread(D,1,L,f);fclose(f);long q=0;int np=0;struct{unsigned N,I,g;float*P;unsigned*X;}p[400];while(q<L){unsigned*h=(unsigned*)(D+q);p[np].N=h[0];p[np].I=h[1];p[np].g=h[2];p[np].P=(float*)(D+q+12);p[np].X=(unsigned*)(D+q+12+h[0]*24);q+=12+(long)h[0]*24+(long)h[1]*12;if(!h[2])nt+=h[1];np++;}
T=malloc(nt*sizeof(Tr));ix=malloc(nt*4);ce=malloc(nt*12);B=malloc(sizeof(No)*2*nt);int k=0;float lo[3]={1e9,1e9,1e9},hi[3]={-1e9,-1e9,-1e9};for(int i=0;i<np;i++){for(unsigned j=0;j<p[i].N;j++)for(int a=0;a<3;a++){float w=p[i].P[j*6+a];if(w<lo[a])lo[a]=w;if(w>hi[a])hi[a]=w;}if(p[i].g)continue;for(unsigned j=0;j<p[i].I;j++){float*t=(float*)&T[k];for(int e=0;e<3;e++)memcpy(t+e*3,p[i].P+p[i].X[j*3+e]*6,12);for(int a=0;a<3;a++)ce[k][a]=(t[a]+t[3+a]+t[6+a])/3;ix[k]=k;k++;}}
costr(0,nt);fprintf(stderr,"%d tri  misure %.2f %.2f %.2f  min %.3f\n",nt,hi[0]-lo[0],hi[1]-lo[1],hi[2]-lo[2],lo[1]);
f=fopen(v[2],"wb");for(int i=0;i<np;i++){unsigned char*o=malloc(p[i].N);
#pragma omp parallel for schedule(dynamic,256)
for(unsigned j=0;j<p[i].N;j++){float*P=p[i].P+j*6;float a=p[i].g?1:occ(P,P+3,110,.9f,lo[1],1,j+i*77777);o[j]=(unsigned char)(255*(a>1?1:a)+.5f);}fwrite(o,1,p[i].N,f);free(o);}fclose(f);
int W=512,H=320;unsigned char*im=malloc(W*H);float cx=(lo[0]+hi[0])/2,cz=(lo[2]+hi[2])/2;
#pragma omp parallel for schedule(dynamic,4)
for(int y=0;y<H;y++)for(int x=0;x<W;x++){float P[3]={cx+((x+.5f)/W-.5f)*8,lo[1]+.002f,cz+((y+.5f)/H-.5f)*5},n[3]={0,1,0};float a=occ(P,n,360,2.2f,0,0,x+y*W);im[y*W+x]=(unsigned char)(255*(1-a));}
f=fopen(v[3],"wb");fprintf(f,"P5\n%d %d\n255\n",W,H);fwrite(im,1,W*H,f);fclose(f);return 0;}
