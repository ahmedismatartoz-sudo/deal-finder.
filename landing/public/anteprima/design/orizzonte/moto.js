(()=>{
const D=document,B=D.body,$=(s,c=D)=>c.querySelector(s),$$=(s,c=D)=>[...c.querySelectorAll(s)];
const calmo=matchMedia('(prefers-reduced-motion:reduce)').matches;
const lim=(x,a=0,b=1)=>x<a?a:x>b?b:x,mix=(a,b,t)=>a+(b-a)*t,liscio=(a,b,x)=>{x=lim((x-a)/(b-a));return x*x*(3-2*x)};
const hex=h=>[1,3,5].map(i=>parseInt(h.substr(i,2),16)/255);
/* ---- le ore: alto, medio, basso, terra ---- */
const ORE=[6,8,10.5,13,16.5,18.6,20.4,22.5,26,28.6,29.6];
const CIELI={
p1:'aebfcb e6cfc2 ffcf9e c9b7ac|a5c4d6 dbe5e4 ffe9cc c4cdca|9cc4da cfe3ec f8f1e2 bfd2d6|92bfdc c4dfec eef5f3 b9d0d6|b3c5c9 e6d7b8 ffcf94 ccb79c|9c9fac e0b08c ff9950 a9806a|12203a 2b3f61 a3625a 141d30|070d1c 0f1b36 263a5c 070c17|050914 0a1328 1b2946 04070e|0c1833 2a466f d98c63 0c1423|12244a 4a6a90 ffb078 101a2c',
p2:'bccabb e8dcb8 ffdc8e c2bfa0|b4cdbd dde6cc fff0c0 bcc6a6|aecfc9 d6e6d6 f8f4dc b9c9ae|a6ccd0 cce2da f2f4e2 b1c5ac|c2ccac e8dba6 ffd37a c2b484|a3a88f dcb878 f9a13f 968259|11241f 294638 9a7a45 101d17|071310 0d211b 21402f 060e0a|040c0a 091814 173025 030805|0c211d 2a5145 d9a654 0a1812|123029 487462 ffc765 0f2018',
p3:'bcc5cf dfe0e4 ffd9cc c6c8cf|b8cad8 dfe7ec fbeae2 ccd3da|afcbde d9e6ee f7f6f4 cfdae1|a8c8de d3e4ef f3f7f9 ccdae2|bccad6 e6dcda ffcbb6 cbc5ca|a0a8b8 dcb4ae ff957c a18e98|161f2f 344258 a76a68 171d29|0a0f19 141c2b 2c3a50 090d15|06090f 0d141f 1e2a3b 05070b|111a29 354760 de8f7d 0f1520|1a2740 566a86 ffb09a 141c29',
p4:'d3bcae f0cfb0 ffd08a d1ad92|d3cbbd f0dcc0 ffe4b0 d4bb9c|c5d0cf ecdfc6 fcedcf d6c2a4|b9cfd4 e4e0cd faf0da d5c4a8|d5c7b0 f1d0a0 ffbd72 cda47c|b69a90 e8a070 ff8436 a56a48|2b1a26 5a2f35 b85a3a 241418|140c14 26141f 4a2730 0f080c|0e080e 1b0f18 35202a 0a0508|24142a 5b3340 e28348 1c0f14|33203a 85505a ffab62 26161a'};
const pal=(B.className.match(/p[1-4]/)||['p1'])[0],cieli=CIELI[pal].split('|').map(r=>r.split(' ').map(h=>hex('#'+h)));
const soleC=hex(getComputedStyle(B).getPropertyValue('--sole').trim());
function cielo(h){let i=0;while(i<ORE.length-2&&h>ORE[i+1])i++;const t=lim((h-ORE[i])/(ORE[i+1]-ORE[i])),a=cieli[i],b=cieli[i+1];return a.map((c,k)=>c.map((v,j)=>mix(v,b[k][j],t)))}
/* ---- WebGL ---- */
const V='#version 300 es\nin vec2 a;out vec2 v;void main(){v=a*.5+.5;v.y=1.-v.y;gl_Position=vec4(a,0,1);}';
const T='#version 300 es\nprecision highp float;in vec2 v;out vec4 o;float h1(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}float ns(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h1(i),h1(i+vec2(1,0)),f.x),mix(h1(i+vec2(0,1)),h1(i+vec2(1,1)),f.x),f.y);}float fb(vec2 p){float s=0.,a=.5;for(int i=0;i<4;i++){s+=a*ns(p);p=p*2.03+7.1;a*=.5;}return s;}\n';
function motore(cv,o){const g=cv.getContext('webgl2',{antialias:false,premultipliedAlpha:true,...o});if(!g)return null;
 const b=g.createBuffer();g.bindBuffer(34962,b);g.bufferData(34962,new Float32Array([-1,-1,3,-1,-1,3]),35044);
 const sh=(t,s)=>{const x=g.createShader(t);g.shaderSource(x,s);g.compileShader(x);if(!g.getShaderParameter(x,35713))console.error(g.getShaderInfoLog(x));return x};
 return{g,prog(f){const p=g.createProgram();g.attachShader(p,sh(35633,V));g.attachShader(p,sh(35632,T+f));g.bindAttribLocation(p,0,'a');g.linkProgram(p);const l={};
  return u=>{g.useProgram(p);g.enableVertexAttribArray(0);g.vertexAttribPointer(0,2,5126,false,0,0);let n=0;for(const k in u){const x=l[k]??=g.getUniformLocation(p,k),y=u[k];if(y instanceof WebGLTexture){g.activeTexture(33984+n);g.bindTexture(3553,y);g.uniform1i(x,n++)}else if(y.length)g['uniform'+y.length+'fv'](x,y);else g.uniform1f(x,y)}g.drawArrays(4,0,3)}},
  tex(im){const t=g.createTexture();g.bindTexture(3553,t);g.texImage2D(3553,0,6408,6408,5121,im);g.generateMipmap(3553);g.texParameteri(3553,10241,9987);g.texParameteri(3553,10242,33071);g.texParameteri(3553,10243,33071);return t}}}
const FC=`uniform vec2 R,S;uniform float O,N,t,q;uniform vec3 A,M,L,G,C;
void main(){float as=R.x/R.y;vec2 p=vec2((v.x-.5)*as,v.y),s=vec2((S.x-.5)*as,S.y);float h=O-v.y;vec3 c;vec2 d=p-s;float r=length(d);
 float vic=exp(-r*3.4)+.45*exp(-r*1.3);
 if(h>0.){float k=h/max(O,.35);c=mix(L,M,smoothstep(0.,.42,k));c=mix(c,A,smoothstep(.25,1.05,k));
  c=mix(c,mix(C,vec3(1),.45),vic*.5*(1.-N));c+=C*vic*.1*N;
  vec2 w=vec2(p.x*1.1+q,1.)/(k+.16);float f=fb(vec2(w.x*.9+t*.012,w.y*1.7+q)),f2=fb(vec2(w.x*2.1-t*.008,w.y*3.6)+f*1.4);float nb=smoothstep(.5,.86,f*.62+f2*.46)*smoothstep(0.,.16,k);
  vec3 nc=mix(mix(vec3(1),L,.35),M*.8+C*.06,N);nc=mix(nc,mix(C,vec3(1),.7),vic*.5*(1.-N))+C*vic*.3*N;c=mix(c,nc,nb*mix(.62,.3,N));
  float rl=mix(.05,.032,N),dis=smoothstep(rl,rl-.002,r);vec3 dc=mix(mix(C,vec3(1),.72),vec3(.8,.79,.74)*(.7+.4*fb(d*60.+3.)),N);float om=mix(1.,smoothstep(-.02,.03,d.x+.011+d.y*.4),N);c=mix(c,dc,dis*om*(1.-nb*.55));c+=C*exp(-r*20.)*.22;
  if(N>.02){vec2 g=vec2(p.x,v.y)*R.y/15.+vec2(q*40.,t*.02),i=floor(g),z=fract(g)-.5;float a=h1(i);vec2 j=vec2(h1(i+3.),h1(i+9.))-.5;float e=length(z-j*.7);float tw=.65+.35*sin(t*(1.+a*3.)+a*40.);c+=vec3(1.,.96,.9)*smoothstep(.13,.0,e)*step(.86,a)*tw*(a-.8)*6.*N*N*smoothstep(.02,.4,k)*(1.-nb)*(1.-dis);}
 }else{float y=-h,dp=1./(y+.012);c=mix(mix(L,G,.45),G,smoothstep(0.,.32,y));
  float on=ns(vec2(p.x*dp*2.2,dp*7.+t*.35))*.6+ns(vec2(p.x*dp*5.,dp*17.-t*.6))*.4;c*=1.+(on-.5)*.16*(1.-N*.5)*smoothstep(0.,.05,y);
  float col=exp(-abs(p.x-s.x)*(5.5-min(y*5.,3.5)));c+=C*col*smoothstep(.46,.8,on)*exp(-y*2.6)*mix(.6,.2,N);c+=L*exp(-y*26.)*.16*(1.-N);
  if(N>.02){vec2 w=vec2(p.x*dp*6.,dp*3.4+q*9.);vec2 i=floor(w),f=fract(w)-.5;float a=h1(i),dens=smoothstep(.34,.72,ns(i*.13+q));f-=(vec2(h1(i+5.),h1(i+8.))-.5)*.6;float e=length(vec2(f.x/(dp*6.),f.y/(dp*dp*3.4)));float ra=.0011+.0022*min(y*3.,1.);
   float g=ra*ra/(e*e+ra*ra);vec3 lc=mix(C,vec3(.86,.93,1.),step(.86,h1(i+2.)));c+=lc*g*step(.42,a)*dens*N*(.75+.25*sin(t*1.4+a*50.))*smoothstep(.0,.03,y);c+=C*exp(-y*30.)*.16*N;}
 }
 c+=(h1(v*R+fract(t))-.5)*.012;o=vec4(c,1);}`;
const FS=`uniform sampler2D P,D,Z;uniform vec2 c,sp,S;uniform float f,zo,t,un;uniform vec3 C,L;
float z(vec2 u){return textureLod(Z,u,0.).r;}
void main(){vec2 q=(v-.5)*c/zo+.5,u=q;for(int i=0;i<7;i++)u=q+sp*(z(u)-.42);
 float e=.014,dz=z(u);vec3 n=normalize(vec3(z(u-vec2(e,0))-z(u+vec2(e,0)),z(u-vec2(0,e))-z(u+vec2(0,e)),.34));
 vec3 l=normalize(vec3(S-v,.55));float df=max(dot(n,l),0.);
 vec3 a=texture(P,u).rgb,b=texture(D,u).rgb;
 float g=dot(a,vec3(.3,.59,.11));a=mix(vec3(g),a,.72)*vec3(.66,.74,.86);
 b*=mix(vec3(1),L,.26)*(.8+.42*df);b+=C*pow(df,3.)*.1*(1.-dz);
 float x=v.x+(v.y-.5)*.16+(dz-.5)*.12+(ns(vec2(v.y*3.,t*.3))-.5)*.05,w=.09,F=mix(-.28,1.32,f),m=smoothstep(F+w,F-w,x);
 vec3 k=mix(a,b,m);float lu=exp(-pow((x-F)*7.5,2.));k+=C*lu*(.42+.3*dz);
 float ra=ns(vec2((v.x-F)*9.-v.y*2.6+t*.05,2.))*smoothstep(F+.5,F-.1,x)*step(f,.999);k+=C*ra*.1*(1.-f);
 vec2 pg=u*vec2(26.,38.)+vec2(t*.12,-t*.2);vec2 pi=floor(pg);float pu=smoothstep(.1,.0,length(fract(pg)-.5-(vec2(h1(pi),h1(pi+4.))-.5)*.7))*step(.9,h1(pi+1.));k+=C*pu*m*.35*(.5+.5*sin(t+h1(pi)*30.));
 k=mix(k,k*k*(3.-2.*k),.18);o=vec4(k,1);}`;
const FM=`uniform vec2 R,m;uniform float p,t;uniform vec3 C,L,Am;
float tri(vec2 q){vec2 a=vec2(-.42,0.),b=vec2(.62,0.),c=vec2(.62,.92);vec2 n=normalize(vec2(-(c-a).y,(c-a).x));return max(max(-q.y,q.x-b.x),dot(q-a,n));}
void main(){vec2 s=(v-.5)*vec2(R.x/R.y,-1.);float z=R.x/R.y<1.2?1.55:1.75;s.y+=.03;float an=.5+m.x*.35+(p-.5)*.5;vec3 ro=vec3(sin(an)*-3.3,2.35-m.y*.4,cos(an)*-3.3),fw=normalize(vec3(0,.06,0)-ro),ri=normalize(cross(vec3(0,1,0),fw)),up=cross(fw,ri);vec3 rd=normalize(fw*z+ri*s.x+up*s.y);
 float az=mix(-1.02,1.02,p),el=mix(.62,.5,p);vec3 l=normalize(vec3(sin(az)*cos(el),sin(el),cos(az)*cos(el)));
 vec4 r=vec4(0);const float Q=1.32,H=.15;float tp=-ro.y/rd.y;vec3 q=ro+rd*tp;float hit=0.;
 if(length(q.xz)<Q){hit=1.;float ra=length(q.xz),a=atan(q.x,-q.z);vec3 n=vec3(0,1,0);
  float ve=fb(q.xz*vec2(2.2,9.)+fb(q.xz*3.)*1.6),gr=ns(q.xz*90.);vec3 st=mix(vec3(.78,.73,.66),vec3(.93,.9,.84),ve)*(.95+.08*gr);
  float px=.004,gv=0.;float g1=abs(ra-1.2),g2=abs(ra-.86);gv=max(smoothstep(.011,.004,g1),smoothstep(.008,.002,g2));
  float ti=(a+1.2)/.12;float fi=abs(fract(ti+.5)-.5)*.12*ra;if(abs(a)<1.26&&ra>.98&&ra<1.2)gv=max(gv,smoothstep(.009,.003,fi));
  float se=(a+1.2)/.6;float fs=abs(fract(se+.5)-.5)*.6*ra;if(abs(a)<1.23&&ra>.5&&ra<1.2)gv=max(gv,smoothstep(.013,.005,fs));
  float qui=1.-smoothstep(.3,.34,abs(a+az));float oro=smoothstep(.034,.026,abs(ra-1.265))*qui;
  float dl=max(dot(n,l),0.);float sg=(l.x>=0.?1.:-1.)*max(abs(l.x),.02);float d1=-q.x/sg,om=1.;if(d1>0.){vec3 w=q+l*d1;float d=tri(vec2(w.z,w.y));om=smoothstep(-.012,.012+.03*d1,d);}
  if(abs(q.x)<.03&&q.z>-.42&&q.z<.62)om=0.;
  vec3 c=st*(Am*.62+C*1.15*dl*om);c*=1.-gv*.5;c+=st*C*gv*om*.05;
  vec3 hv=normalize(l-rd);c=mix(c,C*(.55+.8*om*pow(max(hv.y,0.),12.)),oro);c+=C*.14*pow(max(hv.y,0.),40.)*om;
  c*=.72+.28*smoothstep(Q,Q-.03,ra);c*=.8+.2*smoothstep(0.,.16,abs(q.x)+step(.62,q.z)+step(q.z,-.42));r=vec4(c,1);}
 else{float A=dot(rd.xz,rd.xz),b=dot(ro.xz,rd.xz),c=dot(ro.xz,ro.xz)-Q*Q,d=b*b-A*c;if(d>0.){float k=(-b-sqrt(d))/A;vec3 w=ro+rd*k;if(w.y<=0.&&w.y>-H){hit=1.;vec3 n=vec3(w.x,0,w.z)/Q;vec3 st=mix(vec3(.7,.65,.58),vec3(.86,.82,.75),fb(vec2(atan(w.x,w.z)*6.,w.y*26.)));r=vec4(st*(Am*.5+C*.95*max(dot(n,l),0.))*(.55+.45*smoothstep(-H,-.01,w.y)),1);}}
  if(hit<.5&&rd.y<0.){vec3 w=ro+rd*((-H-ro.y)/rd.y);vec2 e=w.xz+l.xz/l.y*H*.6;float a=smoothstep(Q+.34,Q-.12,length(e))*.42;a+=smoothstep(Q+.7,Q,length(w.xz))*.14;r=vec4(vec3(.1,.08,.1)*a,a);}}
 /* gnomone di ottone */
 float best=1e3;vec3 gn=vec3(0);for(int i=0;i<2;i++){float X=i==0?-.03:.03,k=(X-ro.x)/rd.x;vec3 w=ro+rd*k;if(k>0.&&k<best&&tri(vec2(w.z,w.y))<0.){best=k;gn=vec3(sign(X),0,0);}}
 {vec3 n=normalize(vec3(0,1.04,-.92));float k=dot(vec3(0,0,-.42)-ro,n)/dot(rd,n);vec3 w=ro+rd*k;if(k>0.&&k<best+.02&&abs(w.x)<.03&&w.y>0.&&w.y<.92){best=k;gn=n;}}
 if(best<1e3&&(hit<.5||best<tp||tp<0.)){vec3 w=ro+rd*best;float sp=pow(max(dot(reflect(rd,gn),l),0.),18.);vec3 ot=vec3(.72,.5,.24)*(.9+.2*ns(w.zy*vec2(6.,120.)));r=vec4(ot*(Am*.75+C*1.1*max(dot(gn,l),0.))+C*sp*.9,1);}
 o=vec4(min(r.rgb,vec3(1))*1.,r.a);}`;
const FL=`uniform sampler2D A,Bb;uniform vec2 ca,cb,l;uniform float k,t,as,sera;uniform vec3 C;
float al(sampler2D s,vec2 u,float d){return dot(textureLod(s,u,d).rgb,vec3(.35,.5,.15));}
vec3 un(sampler2D s,vec2 c){vec2 u=(v-.5)*c/1.1+.5;u+=(l-.5)*.02*(al(s,u,4.)-.5);vec2 e=vec2(.0028,0.),E=vec2(.011,0.);
 vec2 g=vec2(al(s,u-e,1.)-al(s,u+e,1.),al(s,u-e.yx,1.)-al(s,u+e.yx,1.))*1.5+vec2(al(s,u-E,3.)-al(s,u+E,3.),al(s,u-E.yx,3.)-al(s,u+E.yx,3.))*.9;
 vec3 n=normalize(vec3(g*1.7,.62));vec2 d=(l-v)*vec2(as,1.);float r=length(d);vec3 L=normalize(vec3(d,.2+.1*r));float df=max(dot(n,L),0.),at=1./(1.+r*r*4.2);
 vec3 b=texture(s,u).rgb;vec3 h=normalize(L+vec3(0,0,1));float sp=pow(max(dot(n,h),0.),38.);
 vec3 y=b*(mix(vec3(.62,.6,.6),vec3(.2,.25,.36),sera)+C*df*at*2.7)+C*sp*at*.42;return y+C*exp(-r*7.)*.12;}
void main(){vec3 c=un(A,ca);if(k>0.){float x=smoothstep(k*1.5-.0,k*1.5-.4,length((v-l)*vec2(as,1.))*.75);c=mix(c,un(Bb,cb),x);}
 c*=1.-.35*pow(length(v-.5)*1.25,3.);c=c/(1.+max(max(c.r,max(c.g,c.b))-.85,0.)*.7);c+=(h1(v*900.+t)-.5)*.014;o=vec4(c,1);}`;
/* ---- immagini ---- */
const largo=()=>innerWidth>innerHeight;
const carica=s=>new Promise((k,n)=>{if(!s)return n();const i=new Image;i.onload=()=>k(i);i.onerror=n;i.src=s});
const copri=(cw,ch,i)=>{const a=cw/ch,b=i.width/i.height;return a>b?[1,b/a]:[a/b,1]};
let M=null,cM=D.createElement('canvas');try{M=motore(cM,{alpha:true})}catch{}
const cF=$('#cielo');let F=null;try{F=motore(cF,{alpha:false})}catch{}
const pC=F&&F.prog(FC);if(F)B.classList.add('cg');const dpr=()=>Math.min(devicePixelRatio||1,2);let qual=1;
function posa(cv,p,u){const r=cv.getBoundingClientRect(),k=dpr()*qual*(cv.dataset.q||1),w=Math.round(r.width*k),h=Math.round(r.height*k);if(!w||!h)return;if(cv.width!==w||cv.height!==h){cv.width=w;cv.height=h;cv.c=null}
 if(cM.width<w||cM.height<h){cM.width=Math.max(cM.width,w);cM.height=Math.max(cM.height,h)}const g=M.g;g.viewport(0,0,w,h);g.disable(3042);g.clearColor(0,0,0,0);g.clear(16384);p(u(w,h));(cv.x2||=cv.getContext('2d')).clearRect(0,0,w,h);cv.x2.drawImage(cM,0,cM.height-h,w,h,0,0,w,h)}
/* ---- misure e ore ---- */
let vh=innerHeight,vw=innerWidth,punti=[],sez=[];
const misura=D.createElement('canvas').getContext('2d');
function adatta(){for(const e of $$('h1,h2:not(.luogo),h3,.sorge span,summary,.nomone,.faccia strong,.numero a,.domani')){e.style.fontSize='';const s=getComputedStyle(e),f=parseFloat(s.fontSize);misura.font=`${s.fontWeight} 100px ${s.fontFamily.split(',')[0]}`;const pz=e.closest('.numero')?[e.textContent.trim()]:e.textContent.trim().split(/\s+/);let m=0;for(const p of pz)m=Math.max(m,misura.measureText(p).width/100+(parseFloat(s.letterSpacing)||0)/f*p.length);const box=(e.closest('.faccia')?e.closest('.faccia').offsetWidth-44:e.closest('article')?e.closest('article').offsetWidth-50:vw-42);if(m*f>box)e.style.fontSize=box/m*.985+'px'}
 const l=$('.luogo'),s=getComputedStyle(l);misura.font=`${s.fontWeight} 100px ${s.fontFamily.split(',')[0]}`;const m=misura.measureText(l.textContent).width/100*.96;l.style.fontSize=Math.min((vw-(vw>900?140:36))/m,vw*.3,vh*.42)+'px'}
function misure(){vh=$('.fermo').offsetHeight||innerHeight;vw=D.documentElement.clientWidth;punti=[];const y0=scrollY;
 sez=$$('[data-ora]').map(e=>{const r=e.getBoundingClientRect(),y=r.top+y0,[a,b]=e.dataset.ora.split(',').map(Number),[c,d]=e.dataset.or.split(',').map(Number),f=Math.max(y+r.height-vh,y+r.height*.3);punti.push([y,a,c],[f,b,d]);return{e,y,h:r.height,p:0}})}
function ora(y){let i=0;while(i<punti.length-2&&y>punti[i+1][0])i++;const a=punti[i],b=punti[i+1],t=lim((y-a[0])/Math.max(1,b[0]-a[0]));return[mix(a[1],b[1],t),mix(a[2],b[2],t)]}
const S=i=>sez.find(s=>s.e.id===i)||{y:1e9,h:1};const av=i=>{const s=S(i);return(sy-s.y)/Math.max(1,s.h-vh)};const vis=i=>{const s=S(i);return s.y<sy+vh*1.05&&s.y+s.h>sy-vh*.05};
/* ---- dito ---- */
let mx=0,my=0,tx=0,ty=0;addEventListener('pointermove',e=>{tx=e.clientX/vw*2-1;ty=e.clientY/vh*2-1},{passive:true});
addEventListener('deviceorientation',e=>{if(e.gamma!=null&&matchMedia('(pointer:coarse)').matches){tx=lim(e.gamma/28,-1,1);ty=lim((e.beta-45)/35,-1,1)}},{passive:true});
/* ---- scena d'apertura ---- */
const vista=$('.vista'),cur=$('.sole input'),quadro=$('.quadro'),apre=$('.apre'),lati=$$('.lati b');let tocco=false,val=1,sc=null;
cur.addEventListener('input',()=>{tocco=true});addEventListener('scroll',()=>{},{passive:true});
let pS,pM,pL,alba0='';
async function preparaVista(){const k=largo()?'l':'',d=vista.dataset;if(alba0===k&&sc)return;alba0=k;if(!M||!d['d'+k]||!d['p'+k])return riserva();
 try{const[a,b,z]=await Promise.all([carica(d['p'+k]),carica(d['d'+k]),carica(d['z'+k]).catch(()=>null)]);let zz=z;if(!z){zz=D.createElement('canvas');zz.width=zz.height=32;const x=zz.getContext('2d'),g=x.createLinearGradient(0,0,0,32);g.addColorStop(0,'#333');g.addColorStop(1,'#ddd');x.fillStyle=g;x.fillRect(0,0,32,32)}
  const T=[M.tex(a),M.tex(b),M.tex(zz)];if(sc)sc.T.forEach(t=>M.g.deleteTexture(t));sc={T,i:b};pS||=M.prog(FS);quadro.classList.add('gl')}catch(e){riserva()}}
let ris;function riserva(){if(ris||!vista.dataset.p)return;ris=new Image;ris.src=largo()?vista.dataset.pl:vista.dataset.p;ris.alt='';ris.style.cssText='filter:saturate(.7) brightness(.8)';$('.quadro picture').after(ris)}
/* ---- dettagli con luce radente ---- */
const lume=$('.lume');let det=[],cor=0,pross=-1,kk=0,lx=.7,ly=.3,lt=0;
async function preparaLume(){if(!lume||!M||det.length)return;det=[0];try{const v=await Promise.all(['d1','d2','d3'].map(k=>lume.dataset[k]).filter(Boolean).map(carica));det=v.map(i=>({i,t:M.tex(i)}));pL=M.prog(FL);lume.parentNode.classList.add('gl')}catch{det=[]}}
$$('.scelta button').forEach(b=>b.addEventListener('click',()=>{const k=+b.dataset.k;$$('.scelta button').forEach(x=>x.setAttribute('aria-pressed',x===b));if(!det[k]?.t){$('.f-det').src=b.firstElementChild.src;return}if(pross>=0)cor=pross;if(k!==cor){pross=k;kk=0}else pross=-1}));
if(lume)$('.radente .fermo').addEventListener('pointermove',e=>{const r=lume.getBoundingClientRect();lt=performance.now();lume.lx=(e.clientX-r.left)/r.width;lume.ly=(e.clientY-r.top)/r.height},{passive:true});
/* ---- lastre ---- */
const lastre=$$('.lastra');lastre.forEach(l=>{const im=$('img',l),i=l.dataset.i;if(im.dataset[i])im.src=im.dataset[i];const g=$('.gira',l);$('.retro',l).setAttribute('aria-hidden','true');g.addEventListener('click',()=>{const a=g.getAttribute('aria-expanded')!=='true';g.setAttribute('aria-expanded',a);$('.retro',l).setAttribute('aria-hidden',!a);$('.fronte',l).setAttribute('aria-hidden',a)})});
$('.lavori').style.height=100+lastre.length*62+'svh';
const tempi=$$('.tempi li'),merid=$('.meridiana'),sorge=$$('.sorge span'),pag=$('.pagine'),arts=$$('article',pag),rig=$$('.domande details'),luogo=$('.luogo');
/* ---- stelle e messaggio ---- */
const cost=$('.costellazione'),cx=cost.getContext('2d'),sel=$$('.frase select');let rnd=+B.dataset.seme||1;const caso=()=>(rnd=(rnd*16807+11)%2147483647)/2147483647;
const st=Array.from({length:110},()=>{const a=caso()*6.283,y=caso()*2-1,r=Math.sqrt(1-y*y);return[Math.cos(a)*r,y,Math.sin(a)*r,caso()]});
const nodi=[[-.62,-.35,.2],[-.12,-.62,-.25],[.3,-.12,.3],[.68,-.5,-.1]].map(n=>[...n,0]);
const minu=s=>s.charAt(0).toLowerCase()+s.slice(1);
sel.forEach(s=>{$$('option',s).forEach(o=>{if(o.value){o.value=minu(o.textContent);o.textContent=o.value}});if(s.options.length<2)s.disabled=true;s.addEventListener('change',()=>{larga(s);scrivi()})});
function larga(s){if(CSS.supports('field-sizing','content'))return;const c=getComputedStyle(s);misura.font=`${c.fontWeight} ${c.fontSize} ${c.fontFamily.split(',')[0]}`;s.style.width=Math.min(misura.measureText(s.selectedOptions[0].textContent).width*1.0+14,vw-40)+'px'}
function manda(txt){const c=B.dataset.contatto,t=encodeURIComponent(txt);return c+(c.startsWith('sms')?'?&body=':'?text=')+t}
function scrivi(){const v=sel.map(s=>s.value),n=['Lavoro','Dove','Quanto','Quando'];const p=v.map((x,i)=>x&&`${n[i]}: ${x}.`).filter(Boolean);$('.invia').href=manda('Ciao, ho visto la pagina e vorrei un’idea per un lavoro. '+p.join(' '))}
function stelle(t){const r=cost.getBoundingClientRect(),k=Math.min(dpr(),1.5),w=r.width*k|0,h=r.height*k|0;if(cost.width!==w||cost.height!==h){cost.width=w;cost.height=h}cx.clearRect(0,0,w,h);const s=S('scrivi'),a=(sy-s.y)/vh*.55+mx*.22+t*.01,b=my*.14,ca=Math.cos(a),sa=Math.sin(a),cb=Math.cos(b),sb=Math.sin(b);const pr=(p,A=ca,Q=sa)=>{const x=p[0]*A+p[2]*Q,z=-p[0]*Q+p[2]*A,y=p[1]*cb-z*sb,q=1/(1.9+z);return[w/2+x*q*w*(vw>900?.62:.95),h*.5+y*q*h*.7,q]};
 cx.fillStyle='#fff';for(const p of st){const[x,y,q]=pr(p);cx.globalAlpha=lim((q-.36)*1.5)*(.5+.5*Math.sin(t*(1+p[3])+p[3]*30))*.8;const g=(.5+p[3]*1.2)*k*q*1.6;cx.fillRect(x,y,g,g)}
 const an=Math.sin(a*.8)*.45,N=nodi.map((n,i)=>{const on=sel[i].value?1:0;n[3]+=(on-n[3])*.06;return[...pr([n[0],n[1]*.62-.28,n[2]],Math.cos(an),Math.sin(an)),n[3]]});cx.strokeStyle=cx.fillStyle=getComputedStyle(B).getPropertyValue('--sole');cx.lineWidth=1.1*k;
 let u=-1;N.forEach((n,i)=>{if(n[3]>.02){if(u>=0){const m=N[u];cx.globalAlpha=.8*n[3];cx.beginPath();cx.moveTo(m[0],m[1]);cx.lineTo(mix(m[0],n[0],n[3]),mix(m[1],n[1],n[3]));cx.stroke()}u=i}const R=(3+9*n[3])*k,g=cx.createRadialGradient(n[0],n[1],0,n[0],n[1],R*3.4);const c=soleC.map(v=>v*255|0).join();g.addColorStop(0,'#fff');g.addColorStop(.12,`rgba(${c},.9)`);g.addColorStop(1,`rgba(${c},0)`);cx.globalAlpha=.4+.6*n[3];const f=cx.fillStyle;cx.fillStyle=g;cx.fillRect(n[0]-R*4,n[1]-R*4,R*8,R*8);cx.fillStyle=f})}
/* ---- domande ---- */
rig.forEach(d=>$('summary',d).addEventListener('click',e=>{if(calmo)return;e.preventDefault();const a=!d.open,h0=d.offsetHeight;if(a){rig.forEach(x=>x!==d&&x.open&&(x.open=false));d.open=true}const h1=a?d.offsetHeight:$('summary',d).offsetHeight+1;d.style.overflow='hidden';d.animate([{height:h0+'px'},{height:h1+'px'}],{duration:480,easing:'cubic-bezier(.2,.8,.2,1)'}).onfinish=()=>{if(!a)d.open=false;d.style.overflow='';misure()}}));
/* ---- ciclo ---- */
let sy=scrollY,vsy=scrollY,ult=0,lento=0,giro=0,visH=-1;const rs=D.documentElement.style,punto=$('.giorno i');
function passo(ms){requestAnimationFrame(passo);if(D.hidden)return;const dt=Math.min(ms-ult,100);ult=ms;const t=ms/1000;giro++;
 if(navigator.webdriver);else if(dt>30)lento++;else lento=Math.max(0,lento-.5);if(lento>40&&qual>.5){qual*=.8;lento=0}
 sy=scrollY;const v0=vsy;vsy+=(sy-vsy)*(calmo?1:1-Math.exp(-dt*.013));if(Math.abs(sy-vsy)>vh*2)vsy=sy;mx+=(tx-mx)*.06;my+=(ty-my)*.06;const vero=sy;sy=vsy;
 const[h,oz]=ora(sy),col=cielo(h),N=liscio(19.2,20.6,h)*(1-liscio(29.2,31,h)*.6),g=lim((h-6)/13);
 let sx,sv;if(h<20){sx=mix(.8,.14,g);sv=oz-.045-Math.sin(g*Math.PI)*.3+liscio(18.7,19.8,h)*.2}else if(h<28.2){const n=lim((h-20.8)/7);sx=mix(.9,.74,n);sv=oz-.06-Math.sin(Math.PI*lim(n,.0,1))*.46;sv=Math.max(sv,.14)}else{sx=.68;sv=oz+.1-(h-28.2)*.075}
 const notteSole=h>=20&&h<28.2?1:0,Nz=h>28.2?N*.55:N;
 B.style.setProperty('--sk',((sx-.5)*-95).toFixed(1)+'deg');B.style.setProperty('--lu',(.42+.5*Math.abs(g-.5)).toFixed(3));
 punto.style.transform=`translateX(${(sy/Math.max(1,D.documentElement.scrollHeight-innerHeight)*(vw-11)).toFixed(1)}px)`;
 /* cielo */if(giro%20===1)D.documentElement.style.background=`linear-gradient(${col.slice(0,3).map(c=>`rgb(${c.map(v=>v*255|0)})`)})`;
 const pA=av('alba'),aperto=liscio(.04,.36,pA),coperto=vis('alba')&&aperto>.995&&pA<1||(vis('radente')&&av('radente')>0&&av('radente')<1);
 if(pC&&!coperto&&(giro%2===0||Math.abs(vsy-v0)>.3)){const k=Math.min(devicePixelRatio||1,1.3)*qual,w=cF.clientWidth*k|0,H=cF.clientHeight*k|0;if(cF.width!==w||cF.height!==H){cF.width=w;cF.height=H}F.g.viewport(0,0,w,H);const f=innerHeight/cF.clientHeight;pC({R:[w,H],S:[sx,sv*f],O:oz*f,N:h>28.2?N*.6:N,t:calmo?3:t,q:(+B.dataset.seme%97)/97,A:col[0],M:col[1],L:col[2],G:col[3],C:notteSole?mix3(soleC,[.8,.86,1],.7):soleC})}
 /* alba */
 if(vis('alba')){const p=lim(pA);quadro.style.clipPath=`inset(${(1-aperto)*62}% ${(1-aperto)*0}% 0 0)`;apre.style.transform=`translate3d(0,${-liscio(.02,.3,p)*46}svh,0) rotateX(${liscio(.02,.3,p)*58}deg)`;apre.style.opacity=1-liscio(.1,.26,p);
  let z=p<.4?mix(1,.34,liscio(.12,.4,p)):mix(.34,1,liscio(.52,.95,p));if(tocco){z=cur.value/100;if(p<.05)tocco=false}else cur.value=z*100;val+=(z-val)*.16;quadro.style.setProperty('--riga',liscio(.3,.42,p));$('.sole-riga').style.pointerEvents=p>.3?'auto':'none';lati[0].style.opacity=liscio(.12,.3,val);lati[1].style.opacity=1-liscio(.74,.9,val);
  if(ris)ris.style.clipPath=`inset(0 0 0 ${val*100}%)`;
  if(sc&&pS)posa(vista,pS,(w,H)=>({P:sc.T[0],D:sc.T[1],Z:sc.T[2],c:copri(w,H,sc.i),sp:[mx*.03+Math.sin(t*.35)*.008,my*.022+(p-.5)*-.05],S:[mix(-.1,1.1,1-val*.6),.1],f:val,zo:mix(1.34,1.1,aperto),t,un:0,C:soleC,L:mix3(col[2],[1,1,1],.3)}))}
 /* parole */
 if(vis('parole'))sorge.forEach(s=>{const r=s.parentNode.getBoundingClientRect(),q=(vh-r.top)/(vh+r.height),a=1-liscio(.06,.44,q),b=liscio(.74,1,q);s.style.transform=calmo?'':`rotateX(${a*82-b*48}deg) translateZ(${-a*160-b*120}px)`;s.style.opacity=mix(1,0,Math.max(a**1.6,b*.9));s.style.textShadow=`${(sx-.5)*-60*(a+.25)}px ${26+a*50}px ${12+a*20}px rgb(20 30 45/${.2*(1-a)})`});
 /* lastre */
 if(vis('lavori')){const n=lastre.length,p=lim(av('lavori'))*(n-.35)-.35,i0=Math.floor(p),f=p-i0,cam=i0+liscio(.34,1,f);$('.lavori h2').style.opacity=1-liscio(-.3,.0,p);$('.lavori h2').style.transform=`translateY(${-liscio(-.35,.4,p)*60}px)`;
  lastre.forEach((l,i)=>{const d=i-cam,lato=i%2?1:-1,z=-d*1500,far=lim(d);let x=lato*far*(vw>900?1.35:.98)*Math.min(vw,1300);if(d<0)x=lato*d*-vw*.5;const o=d<0?1-liscio(0,.42,-d):1-liscio(2.4,3.6,d);l.style.visibility=o<=.01?'hidden':'visible';if(o>.01){l.style.opacity=o;l.style.transform=`translate3d(${x.toFixed(1)}px,${(far*2).toFixed(1)}px,${Math.min(z,620).toFixed(1)}px) rotateY(${(-lato*far*30+mx*7*(1-far)+(d<0?lato*d*40:0)).toFixed(2)}deg) rotateX(${(-my*2.5*(1-far)).toFixed(2)}deg)`;l.style.filter=far>.02?`brightness(${1+far*.06}) saturate(${1-far*.3})`:''}const at=Math.abs(d)<.5;l.style.pointerEvents=at?'auto':'none';const G=l.firstElementChild;G.style.pointerEvents=at?'auto':'none';G.tabIndex=0;if(Math.abs(d)>.75&&G.getAttribute('aria-expanded')==='true')G.click()})}
 /* meridiana */
 if(vis('modo')){const n=tempi.length,p=lim(av('modo')),q=p*n-.5;tempi.forEach((l,i)=>{let d=q-i;if(i===0)d=Math.max(d,0);if(i===n-1)d=Math.min(d,0);const a=Math.abs(d),o=1-liscio(.36,.52,a);l.style.opacity=o;l.style.visibility=o<.01?'hidden':'visible';l.style.transform=`translate3d(${-d*28}%,0,${-a*260}px) rotateY(${d*62}deg)`});
  if(M){pM||=M.prog(FM);merid.dataset.q=.85;const e=lim(p);posa(merid,pM,(w,H)=>({R:[w,H],m:[mx,my],p:e,t,C:mix3(soleC,[1,.93,.84],.62),L:col[2],Am:mix3(col[1],col[0],.5)}))}}
 /* luce radente */
 const s=S('radente');if(lume&&s.y-sy<vh*2.5)preparaLume();if(lume&&vis('radente')&&pL&&det[0]?.t){const p=av('radente'),auto=ms-lt>2600;const ax=auto?.5+.36*Math.sin(p*5+t*.5):lume.lx,ay=auto?.3+.16*Math.cos(p*4+t*.37):lume.ly;lx+=(ax-lx)*(auto?.03:.14);ly+=(ay-ly)*(auto?.03:.14);if(pross>=0){kk+=dt/900;if(kk>=1){cor=pross;pross=-1;kk=0}}
  posa(lume,pL,(w,H)=>{const b=det[pross>=0?pross:cor];return{A:det[cor].t,Bb:b.t,ca:copri(w,H,det[cor].i),cb:copri(w,H,b.i),l:[lx,ly],k:pross>=0?kk*kk*(3-2*kk)+.001:0,t,as:w/H,sera:liscio(-.6,.8,p),C:soleC}})}
 if(vis('scrivi'))stelle(t);
 /* pagine */
 if(vis('consigli')){const c=S('consigli'),q=lim((sy+vh-c.y)/(vh*1.1)),b=pag.scrollLeft+pag.clientWidth/2;arts.forEach(a=>{const d=lim((a.offsetLeft+a.offsetWidth/2-b)/a.offsetWidth,-1.6,1.6);a.style.setProperty('--ry',(-d*34+mx*3).toFixed(2)+'deg');a.style.setProperty('--tz',(-Math.abs(d)*150-(1-q)*380).toFixed(1)+'px')})}
 if(vis('domande'))rig.forEach(r=>{const b=r.getBoundingClientRect(),d=lim(((b.top+b.height/2)-vh*.5)/(vh*.62),-1.3,1.3);r.style.transform=calmo?'':`translateZ(${(-d*d*170).toFixed(1)}px) rotateX(${(-d*46).toFixed(2)}deg)`;r.style.opacity=1-liscio(.7,1.3,Math.abs(d))*.75});
 if(vis('dove')){const q=lim((sy+vh-S('dove').y)/(vh*1.1));luogo.style.letterSpacing=mix(.34,0,liscio(0,.85,q))+'em';luogo.style.opacity=liscio(.1,.7,q);luogo.style.marginLeft='-10px'}
 const fo=sez[sez.length-1];if(fo.y<sy+vh){const q=lim((sy+vh-fo.y)/(vh*.9)),d=$('.domani');d.style.transform=`perspective(700px) rotateX(${(1-q)*70}deg)`;d.style.transformOrigin='50% 100%';d.style.opacity=liscio(.1,.8,q)}
 sy=vero;const chi=sez.reduce((a,x)=>x.y<=vero+40?x:a,sez[0]).e;const bianco=chi.id==='alba'?aperto>.9&&pA<=1.002:chi.id==='radente'||chi.classList.contains('notte');B.style.setProperty('--teste',bianco?'#fff':'var(--ink)');B.style.setProperty('--to',chi.id==='alba'&&aperto>.02&&pA<=1.002||chi.id==='radente'&&av('radente')<=1.002||vero<30?0:1);B.style.setProperty('--tb',`rgb(${col[0].map((v,i)=>mix(v,col[1][i],.3)*255|0).join(' ')}/.93)`);
}
const mix3=(a,b,t)=>a.map((v,i)=>mix(v,b[i],t));
let rit;const ridim=()=>{clearTimeout(rit);rit=setTimeout(()=>{if(innerWidth!==ridim.w){ridim.w=innerWidth;vw=D.documentElement.clientWidth;adatta();sel.forEach(larga)}misure();preparaVista()},120)};ridim.w=innerWidth;addEventListener('resize',ridim);addEventListener('load',ridim);
vw=D.documentElement.clientWidth;adatta();misure();sel.forEach(larga);scrivi();preparaVista();(D.fonts?.ready||Promise.resolve()).then(()=>{adatta();misure();sel.forEach(larga)});requestAnimationFrame(passo);
})();
