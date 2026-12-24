/* sfera_nucleo.c · il cuore della sfera di Jarvis: vetro spesso + energia che scorre dentro, calcolata senza rumore (una sola immagine lineare per fotogramma).
   gcc -O3 -march=native -ffast-math -shared -fPIC -o sfera_nucleo.so sfera_nucleo.c -lm */
#include <math.h>
#include <string.h>
#include <stdint.h>
typedef float VF __attribute__((vector_size(64)));typedef int32_t VI __attribute__((vector_size(64)));typedef uint32_t VU __attribute__((vector_size(64)));
#define __m512 VF
#define __m512i VI
#define __mmask16 uint32_t
#define QQA static inline __attribute__((always_inline))
QQA VF qq_c1(float x){VF r;for(int i=0;i<16;i++)r[i]=x;return r;} QQA VI qq_ci(int x){VI r;for(int i=0;i<16;i++)r[i]=x;return r;}
#define _mm512_set1_ps(x) qq_c1(x)
#define _mm512_set1_epi32(x) qq_ci(x)
#define qq_LL(n,e) QQA VF n(VF a,VF b){VF r;for(int i=0;i<16;i++)r[i]=e;return r;}
qq_LL(qq_cmx,a[i]>b[i]?a[i]:b[i]) qq_LL(qq_cmn,a[i]<b[i]?a[i]:b[i]) qq_LL(qq_cfl,__builtin_floorf(a[i])) qq_LL(qq_csq,__builtin_sqrtf(a[i])) qq_LL(qq_cab,__builtin_fabsf(a[i]))
#define _mm512_max_ps qq_cmx
#define _mm512_min_ps qq_cmn
#define _mm512_roundscale_ps(x,m) qq_cfl(x,x)
#define _mm512_sqrt_ps(x) qq_csq(x,x)
#define _mm512_abs_ps(x) qq_cab(x,x)
#define _mm512_cvttps_epi32(x) __builtin_convertvector(x,VI)
#define _mm512_cvtepi32_ps(x) __builtin_convertvector(x,VF)
#define _mm512_srli_epi32(x,n) ((VI)(((VU)(x))>>(n)))
#define _mm512_srai_epi32(x,n) ((x)>>(n))
#define _mm512_slli_epi32(x,n) ((VI)(((VU)(x))<<(n)))
#define _mm512_xor_si512(a,b) ((a)^(b))
#define _mm512_mullo_epi32(a,b) ((VI)((VU)(a)*(VU)(b)))
#define _mm512_add_epi32(a,b) ((VI)((VU)(a)+(VU)(b)))
QQA VF qq_clo(const float*p){VF r;memcpy(&r,p,64);return r;} QQA void qq_cst(float*p,VF v){memcpy(p,&v,64);}
#define _mm512_loadu_ps qq_clo
#define _mm512_storeu_ps qq_cst
QQA uint32_t qq_cgt(VF a,VF b){uint32_t m=0;for(int i=0;i<16;i++)m|=(uint32_t)(a[i]>b[i])<<i;return m;}
#define _mm512_cmp_ps_mask(a,b,c) qq_cgt(a,b)
QQA VF qq_cbl(uint32_t k,VF a,VF b){VF r;for(int i=0;i<16;i++)r[i]=(k>>i&1)?b[i]:a[i];return r;}
#define _mm512_mask_blend_ps qq_cbl
typedef __m512 F;typedef __m512i I;
#define S(x) _mm512_set1_ps(x)
#define SI(x) _mm512_set1_epi32((int)(x))
#define FL(x) _mm512_roundscale_ps(x,_MM_FROUND_TO_NEG_INF|_MM_FROUND_NO_EXC)
#define MX(a,b) _mm512_max_ps(a,b)
#define MN(a,b) _mm512_min_ps(a,b)
#define SQ(a) _mm512_sqrt_ps(a)
static inline F cl(F x){return MN(MX(x,S(0)),S(1));}
static inline F ss(float a,float b,F x){x=cl((x-S(a))*S(1.f/(b-a)));return x*x*(S(3)-S(2)*x);}
static inline F mixf(F a,F b,F u){return a+(b-a)*u;}
#define K1 SI(0x9E3779B1u)
#define K2 SI(0x85EBCA77u)
#define K3 SI(0xC2B2AE3Du)
static inline I h0(I h){h=_mm512_xor_si512(h,_mm512_srli_epi32(h,15));h=_mm512_mullo_epi32(h,SI(0x2C1B3C6Du));return _mm512_xor_si512(h,_mm512_srli_epi32(h,13));}
static inline F gd(I h,F x,F y,F z){
  F a=_mm512_cvtepi32_ps(_mm512_srai_epi32(_mm512_slli_epi32(h,22),22)),b=_mm512_cvtepi32_ps(_mm512_srai_epi32(_mm512_slli_epi32(h,12),22)),c=_mm512_cvtepi32_ps(_mm512_srai_epi32(_mm512_slli_epi32(h,2),22));
  return (a*x+b*y+c*z)*S(1.f/512.f);}
static inline F fd(F x){return x*x*x*(x*(x*S(6)-S(15))+S(10));}
#define CELLA(x,y,z,sd) F fx=FL(x),fy=FL(y),fz=FL(z);I X0=_mm512_mullo_epi32(_mm512_cvttps_epi32(fx),K1),Y0=_mm512_add_epi32(_mm512_mullo_epi32(_mm512_cvttps_epi32(fy),K2),SI(sd*7919)),Z0=_mm512_mullo_epi32(_mm512_cvttps_epi32(fz),K3);I X1=_mm512_add_epi32(X0,K1),Y1=_mm512_add_epi32(Y0,K2),Z1=_mm512_add_epi32(Z0,K3);F x0=x-fx,y0=y-fy,z0=z-fz,x1=x0-S(1),y1=y0-S(1),z1=z0-S(1),u=fd(x0),v=fd(y0),w=fd(z0);
#define HH(a,b,c) h0(_mm512_xor_si512(_mm512_xor_si512(a,b),c))
static inline F pn(F x,F y,F z,int sd){CELLA(x,y,z,sd)
  F a=mixf(gd(HH(X0,Y0,Z0),x0,y0,z0),gd(HH(X1,Y0,Z0),x1,y0,z0),u),b=mixf(gd(HH(X0,Y1,Z0),x0,y1,z0),gd(HH(X1,Y1,Z0),x1,y1,z0),u);
  F c=mixf(gd(HH(X0,Y0,Z1),x0,y0,z1),gd(HH(X1,Y0,Z1),x1,y0,z1),u),d=mixf(gd(HH(X0,Y1,Z1),x0,y1,z1),gd(HH(X1,Y1,Z1),x1,y1,z1),u);
  return mixf(mixf(a,b,v),mixf(c,d,v),w);}
static inline void pn3(F x,F y,F z,int sd,F*o){CELLA(x,y,z,sd)
  I H[8]={HH(X0,Y0,Z0),HH(X1,Y0,Z0),HH(X0,Y1,Z0),HH(X1,Y1,Z0),HH(X0,Y0,Z1),HH(X1,Y0,Z1),HH(X0,Y1,Z1),HH(X1,Y1,Z1)};
  for(int k=0;k<3;k++){F g[8];for(int i=0;i<8;i++){g[i]=gd(H[i],i&1?x1:x0,i&2?y1:y0,i&4?z1:z0);if(k<2){I h=_mm512_mullo_epi32(H[i],SI(0x297A2D39u));H[i]=_mm512_xor_si512(h,_mm512_srli_epi32(h,14));}}
    o[k]=mixf(mixf(mixf(g[0],g[1],u),mixf(g[2],g[3],u),v),mixf(mixf(g[4],g[5],u),mixf(g[6],g[7],u),v),w);}}
/* parametri: vedi NOMI in set_sfera.py */
enum{PHI,VOCE,FORMA,RHO,IORI,IORE,PASSI,GUAD,RIFL,TRAS,WARP,SCALA,GIRO,PIEGA,CAUST,BASE_,LX,LY,LZ,ONDA,NUC,VELO,SFUMA,SPES,VORT,SETA,MASC,VIOLA,FILI,C0=32};
static inline F cu(F u){F v=u*u;return u*(S(1)-v*(S(.6666667f)-v*S(.2f)));}
static inline F cresta(F a,F b,float w){ /* media esatta di (1-u^2)^2 (campana a supporto finito) fra a e b */
  F ua=a*S(1.f/w),ub=b*S(1.f/w),d=ub-ua,m=(ua+ub)*S(.5f),r=MX(S(1)-m*m,S(0));r=r*r;F ga=cu(MX(MN(ua,S(1)),S(-1))),gb=cu(MX(MN(ub,S(1)),S(-1)));
  __mmask16 k=_mm512_cmp_ps_mask(_mm512_abs_ps(d),S(.03f),_CMP_GT_OQ);return _mm512_mask_blend_ps(k,r,(gb-ga)/_mm512_mask_blend_ps(k,S(1),d));}
static void amb(const float*env,int ew,int eh,F x,F y,F z,float*r,int k,__mmask16 m){ /* mappa equirettangolare: centro = -X, z in alto. bilineare, un canale k (o 3 se k<0) */
  float X[16],Y[16],Z[16];_mm512_storeu_ps(X,x);_mm512_storeu_ps(Y,y);_mm512_storeu_ps(Z,z);
  for(int i=0;i<16;i++){if(!(m>>i&1)){if(k<0)r[i]=r[16+i]=r[32+i]=0;else r[i]=0;continue;}
    float a=atan2f(-Y[i],-X[i]),e=asinf(fmaxf(-1,fminf(1,Z[i])));   /* a=0 verso -X; destra dell'immagine = +Y */
    float px=(.5f-a/6.2831853f)*ew-.5f,py=(.5f-e/3.14159265f)*eh-.5f;int ix=(int)floorf(px),iy=(int)floorf(py);float fx=px-ix,fy=py-iy;
    int x0=((ix%ew)+ew)%ew,x1=(x0+1)%ew,y0=iy<0?0:iy>=eh?eh-1:iy,y1=iy+1<0?0:iy+1>=eh?eh-1:iy+1;
    for(int c=k<0?0:k;c<(k<0?3:k+1);c++){float v=(env[(y0*ew+x0)*3+c]*(1-fx)+env[(y0*ew+x1)*3+c]*fx)*(1-fy)+(env[(y1*ew+x0)*3+c]*(1-fx)+env[(y1*ew+x1)*3+c]*fx)*fy;r[(k<0?c*16:0)+i]=v;}}}
static inline void rifr(F*d,F*n,F eta,F*o){F c=-(d[0]*n[0]+d[1]*n[1]+d[2]*n[2]);F k=SQ(MX(S(1)-eta*eta*(S(1)-c*c),S(0)));for(int i=0;i<3;i++)o[i]=eta*d[i]+(eta*c-k)*n[i];}
void sfera_rendi(float*out,int N,float m,const float*ro,const float*B,const float*P,const float*env,int ew,int eh,const float*env2,int ew2,int eh2,int r0,int r1){
  float D=sqrtf(ro[0]*ro[0]+ro[1]*ro[1]+ro[2]*ro[2]),k=1.f/sqrtf(fmaxf(D*D-1.f,1e-4f)),ph=P[PHI],vo=P[VOCE],fo=P[FORMA],rho=P[RHO];int NP=(int)P[PASSI];
  float cg=cosf(P[GIRO]),sg=sinf(P[GIRO]),cp=cosf(P[PIEGA]),sp=sinf(P[PIEGA]);const float*C=P+C0; /* colori: fondo, blu, azzurro, viola, ghiaccio, caustica */
  float c1[3]={.62f*cosf(ph),.62f*sinf(ph),.40f*sinf(ph+1.1f)},c2[3]={.55f*sinf(ph+.7f),.45f*cosf(ph+2.f),.55f*cosf(ph)},c3[3]={.42f*cosf(ph+2.3f),.42f*sinf(ph+.4f),.36f*sinf(2*ph)},c4[3]={.5f*sinf(ph),.4f*sinf(2*ph+1.f),.5f*cosf(ph+.9f)};
  float W=P[WARP]*(1+.55f*vo),sc=P[SCALA],lx=P[LX],ly=P[LY],lz=P[LZ];
  for(int j=r0;j<r1;j++)for(int i0=0;i0<N;i0+=16){
    float ux[16];for(int q=0;q<16;q++)ux[q]=(2.f*(i0+q+.5f)/N-1.f)*m;F U=_mm512_loadu_ps(ux),V=S((1.f-2.f*(j+.5f)/N)*m);
    F rr=SQ(U*U+V*V),lim=MN(S(1),S(.9993f)/MX(rr,S(1e-6f)));U*=lim;V*=lim;
    F d[3],n[3];for(int q=0;q<3;q++)d[q]=S(B[6+q])+S(k)*(U*S(B[q])+V*S(B[3+q]));F il=S(1)/SQ(d[0]*d[0]+d[1]*d[1]+d[2]*d[2]);for(int q=0;q<3;q++)d[q]*=il;
    F b=d[0]*S(ro[0])+d[1]*S(ro[1])+d[2]*S(ro[2]),dd=MX(b*b-S(D*D-1.f),S(0)),t=-b-SQ(dd);for(int q=0;q<3;q++)n[q]=S(ro[q])+d[q]*t;
    F cn=cl(-(d[0]*n[0]+d[1]*n[1]+d[2]*n[2])),g1=S(1)-cn,g2=g1*g1,fr=S(.043f)+S(.957f)*g2*g2*g1;
    F col[3]={S(0),S(0),S(0)},T=S(1);
    /* energia: palla interna di raggio rho vista attraverso un vetro sottile di indice IORI */
    F e[3];rifr(d,n,S(1.f/P[IORI]),e);F bi=-(n[0]*e[0]+n[1]*e[1]+n[2]*e[2]);F b2=rho*rho-(S(1)-bi*bi);__mmask16 din=_mm512_cmp_ps_mask(b2,S(0),_CMP_GT_OQ);F hb=SQ(MX(b2,S(0)));F ta=bi-hb,te=bi+hb;
    F bordo=S(0),dentro=S(0);
    if(din){
      F ds=(te-ta)/S((float)NP);dentro=ss(0,.05f,b2/S(rho*rho));F a0=S(0),q0=S(0),g0=S(0),h0_=S(0);float sA=P[SPES]*1.95f,sB=P[SPES]*.80f,sC=P[SPES]*.46f;
      for(int s=0;s<=NP;s++){
        F tt=ta+ds*S((float)s),x=n[0]+e[0]*tt,y=n[1]+e[1]*tt,z=n[2]+e[2]*tt;F r2=(x*x+y*y+z*z)/S(rho*rho);
        F xa=x*S(cg)-y*S(sg),ya=x*S(sg)+y*S(cg),za=z*S(cp)-xa*S(sp);xa=xa*S(cp)+z*S(sp);
        /* vortice lento: il fluido gira piu' al centro che al bordo */
        F th=S(P[VORT])*(S(1)-r2),t2=th*th,sn=th*(S(1)-t2*(S(.1666667f)-t2*S(.0083333f))),cs=S(1)-t2*(S(.5f)-t2*(S(.0416667f)-t2*S(.0013889f)));F xb=xa*cs-ya*sn;ya=xa*sn+ya*cs;xa=xb;
        F w[3],w2[3],qx=xa*S(sc),qy=ya*S(sc),qz=za*S(sc);
        pn3(qx*S(.92f)+S(c1[0]+3.1f),qy*S(.92f)+S(c1[1]+7.7f),qz*S(.92f)+S(c1[2]+1.3f),3,w);
        qx+=S(W)*w[0];qy+=S(W)*w[1];qz+=S(W)*w[2];
        pn3(qx*S(1.9f)+S(c2[0]+11.f),qy*S(1.9f)+S(c2[1]+4.f),qz*S(1.9f)+S(c2[2]+9.f),5,w2);
        F f=S(P[SETA]+.16f*vo);qx+=f*w2[0];qy+=f*w2[1];qz+=f*w2[2];
        F a1=pn(qx*S(1.25f)+S(c3[0]+21.f),qy*S(1.25f)+S(c3[1]+2.f),qz*S(1.25f)+S(c3[2]+5.f),7),q1=pn(qx*S(2.1f)+S(c4[0]+1.f),qy*S(2.1f)+S(c4[1]+31.f),qz*S(2.1f)+S(c4[2]+13.f),11);
        F gg=ss(P[MASC],P[MASC]+.52f,w[0]+S(.30f)*w2[1]),hh=ss(-.15f,.20f,w[1]+S(.35f)*w2[2]-S(P[VIOLA]));
        if(s){ /* media esatta del velo tra un passo e l'altro: niente fette, niente bande */
          F s1=cresta(a0,a1,sA),s3=S(0),a=(a0+a1)*S(.5f);
          for(int j=0;j<5;j++){F f5=S((j+.5f)/5.f),ra=mixf(a0,a1,f5)*S(1.f/sC),rq=mixf(q0,q1,f5)*S(1.f/sB);ra=MX(S(1)-ra*ra,S(0));rq=MX(S(1)-rq*rq,S(0));s3+=ra*ra*rq*rq*S(.2f);}  /* fili: dove i due veli si incrociano, seguiti dentro il passo */
          F fade=ss(1.0f,.70f,r2),g=(gg+g0)*S(.5f),hu=(hh+h0_)*S(.5f);
          if(vo>.001f){F rq=SQ(MX(r2,S(0)))*S(2.4f)-S(P[ONDA]);rq-=FL(rq);rq=S(2)*rq-S(1);F on=S(4)*rq*(S(1)-_mm512_abs_ps(rq));s1*=S(1)+S(.50f*vo)*on;s3*=S(1)+S(.50f*vo)*on;}
          F fil=s3*S(1.5f)*(S(.25f)+g);F vel=s1*(S(.07f)+g),mor=ss(.0f,.34f,a+S(.3f)*w[2])*g;  /* velo di seta · fili di luce · nuvola morbida */
          F k=ds*fade*S(P[GUAD])*T;
          for(int c=0;c<3;c++){F cc=mixf(mixf(S(C[3+c]),S(C[9+c]),hu),S(C[6+c]),cl(s1*S(1.25f))),cb=mixf(S(C[3+c]),S(C[9+c]),hu*S(.7f));
            col[c]+=k*(S(C[c]*P[BASE_])+cb*mor*S(P[NUC])+cc*vel*S(P[VELO]*(1+.45f*vo))+S(C[12+c])*fil*S(P[FILI]*(1+.55f*vo)));}
          T*=MX(S(0),S(1)-ds*fade*(S(.45f)+S(2.2f)*vel));}
        a0=a1;q0=q1;g0=gg;h0_=hh;}
      /* caustica: la luce che entra dall'alto si raccoglie sul fondo del vetro */
      F ex[3];for(int q=0;q<3;q++)ex[q]=(n[q]+e[q]*te)/S(rho);F la=ex[0]*S(lx)+ex[1]*S(ly)+ex[2]*S(lz),cw[3];
      pn3(ex[0]*S(1.7f)+S(c1[0]),ex[1]*S(1.7f)+S(c1[1]),ex[2]*S(1.7f)+S(c1[2]),17,cw);F lz2=la+S(.34f)*cw[0];F ca=ss(.50f,1.02f,lz2),li=(lz2-S(.80f)+S(.22f)*cw[1])*S(1.f/.060f);li=S(1)/(S(1)+li*li);
      F kk=dentro*(S(.55f)+S(.45f)*T)*S(P[CAUST]*(1+.8f*vo));for(int c=0;c<3;c++)col[c]+=kk*(S(C[15+c])*ca*ca+S(C[12+c])*li*ca*S(1.1f));
      T*=S(.55f);}
    /* vetro pulito attorno: rifrazione dell'ambiente con lieve dispersione, poi riflesso esterno e riflesso di ritorno dal fondo */
    F sf=ss(.62f,.93f,g1);float rs[48];F tv=S(1)-dentro*(S(1)-T*S(.10f));float rb[48],rg[16];F E2[3];
    for(int c=0;c<3;c++){float io=P[IORE]*(1.f+.010f*(c-1));F a1[3],n2[3],a2[3],nm[3];rifr(d,n,S(1.f/io),a1);F ch=S(-2)*(n[0]*a1[0]+n[1]*a1[1]+n[2]*a1[2]);for(int q=0;q<3;q++){n2[q]=n[q]+a1[q]*ch;nm[q]=-n2[q];}rifr(a1,nm,S(io),a2);
      amb(env,ew,eh,a2[0],a2[1],a2[2],rg,c,0xffff);amb(env2,ew2,eh2,a2[0],a2[1],a2[2],rs,c,0xffff);col[c]=col[c]*(S(1)-fr*S(.6f))+mixf(_mm512_loadu_ps(rg),_mm512_loadu_ps(rs),sf)*tv*(S(1)-fr)*S(P[TRAS]);
      if(c==1){F di=a1[0]*n2[0]+a1[1]*n2[1]+a1[2]*n2[2],a3[3],n3[3];for(int q=0;q<3;q++)a3[q]=a1[q]-S(2)*di*n2[q];F c3=S(-2)*(n2[0]*a3[0]+n2[1]*a3[1]+n2[2]*a3[2]);for(int q=0;q<3;q++){n3[q]=n2[q]+a3[q]*c3;nm[q]=-n3[q];}rifr(a3,nm,S(io),E2);}}
    F re[3];F dn=d[0]*n[0]+d[1]*n[1]+d[2]*n[2];for(int q=0;q<3;q++)re[q]=d[q]-S(2)*dn*n[q];
    amb(env,ew,eh,re[0],re[1],re[2],rb,-1,0xffff);amb(env2,ew2,eh2,re[0],re[1],re[2],rs,-1,0xffff);for(int c=0;c<3;c++)col[c]+=mixf(_mm512_loadu_ps(rb+c*16),_mm512_loadu_ps(rs+c*16),sf)*fr*S(P[RIFL]);
    amb(env,ew,eh,E2[0],E2[1],E2[2],rb,-1,0xffff);for(int c=0;c<3;c++)col[c]+=MN(_mm512_loadu_ps(rb+c*16),S(1.6f))*S(.035f*P[RIFL])*(S(1)-g2);
    /* filo di luce propria sul bordo: il colore dell'energia scappa lungo il vetro */
    F fi=g2*g2;for(int c=0;c<3;c++)col[c]+=S(C[3+c])*S(.16f*P[SFUMA]*(1+vo))*fi;
    F al=cl((S(1)-rr)*S(.5f*N/m)+S(.5f));
    float o[4][16];for(int c=0;c<3;c++)_mm512_storeu_ps(o[c],col[c]);_mm512_storeu_ps(o[3],al);
    for(int q=0;q<16&&i0+q<N;q++)for(int c=0;c<4;c++)out[(j*N+i0+q)*4+c]=o[c][q];}}
