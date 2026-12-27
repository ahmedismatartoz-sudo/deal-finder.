'use strict';
const D=document,W=window,$=(s,e=D)=>e.querySelector(s),$$=(s,e=D)=>[...e.querySelectorAll(s)];
const clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,x)),mix=(a,b,t)=>a+(b-a)*t,liscio=(a,b,x)=>{x=clamp((x-a)/(b-a));return x*x*(3-2*x)};
const fermo=matchMedia('(prefers-reduced-motion:reduce)').matches,radice=D.documentElement;
radice.classList.add('js');
/* un solo contesto WebGL per tutta la pagina: ogni palco riceve la sua copia, cosi' lo scorrimento resta liscio */
let tela=D.createElement('canvas'),gl=null;
try{gl=tela.getContext('webgl2',{alpha:true,antialias:true,premultipliedAlpha:true,powerPreference:'high-performance'})}catch(e){}
if(!gl)radice.classList.add('nogl');
tela.addEventListener('webglcontextlost',e=>{e.preventDefault();spegni()});
function spegni(){gl=null;radice.classList.add('nogl')}
const QUAD=`#version 300 es
in vec2 p;out vec2 v;uniform vec4 uRq;void main(){v=p;gl_Position=vec4(mix(uRq.xy,uRq.zw,p),0.,1.);}`;
const TESTA=`#version 300 es
precision highp float;out vec4 o;
float hh(vec2 p){p=fract(p*vec2(.1031,.103));p+=dot(p,p.yx+33.33);return fract((p.x+p.y)*p.x);}
float rum(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hh(i),hh(i+vec2(1,0)),f.x),mix(hh(i+vec2(0,1)),hh(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float a=.5,s=0.;for(int i=0;i<4;i++){s+=a*rum(p);p=mat2(1.6,1.2,-1.2,1.6)*p;a*=.5;}return s;}
`;
function prog(vs,fs){if(!gl)return null;const c=(t,s)=>{const x=gl.createShader(t);gl.shaderSource(x,s);gl.compileShader(x);if(!gl.getShaderParameter(x,gl.COMPILE_STATUS)&&!gl.isContextLost())console.error(gl.getShaderInfoLog(x));return x};
 const p=gl.createProgram();gl.attachShader(p,c(gl.VERTEX_SHADER,vs));gl.attachShader(p,c(gl.FRAGMENT_SHADER,fs));gl.bindAttribLocation(p,0,'p');gl.bindAttribLocation(p,1,'n');gl.bindAttribLocation(p,2,'u');gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS)&&!gl.isContextLost())console.error(gl.getProgramInfoLog(p));return{p,l:{}}}
function usa(P,U){gl.useProgram(P.p);let k=0;for(const n in U){const l=n in P.l?P.l[n]:P.l[n]=gl.getUniformLocation(P.p,n),x=U[n];if(x&&x.t!==undefined){gl.activeTexture(gl.TEXTURE0+k);gl.bindTexture(gl.TEXTURE_2D,x.t);if(l)gl.uniform1i(l,k);k++}else if(!l)continue;else if(typeof x==='number')gl.uniform1f(l,x);else if(x.length===2)gl.uniform2fv(l,x);else if(x.length===3)gl.uniform3fv(l,x);else if(x.length===4)gl.uniform4fv(l,x);else gl.uniform1fv(l,x)}}
let bq=null;function quad(P,U,R=[-1,-1,1,1]){if(!bq){bq=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,bq);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([0,0,1,0,0,1,1,1]),gl.STATIC_DRAW)}
 usa(P,{uRq:R,...U});gl.bindBuffer(gl.ARRAY_BUFFER,bq);gl.enableVertexAttribArray(0);gl.disableVertexAttribArray(1);gl.disableVertexAttribArray(2);gl.vertexAttribPointer(0,2,gl.FLOAT,false,0,0);gl.drawArrays(gl.TRIANGLE_STRIP,0,4)}
const TX={};
function carica(t,im,mip=true){gl.bindTexture(gl.TEXTURE_2D,t.t);gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,true);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,im);
 gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
 if(mip)gl.generateMipmap(gl.TEXTURE_2D);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,mip?gl.LINEAR_MIPMAP_LINEAR:gl.LINEAR);t.a=(im.naturalWidth||im.width)/(im.naturalHeight||im.height);t.w=im.naturalWidth||im.width;t.h=im.naturalHeight||im.height;t.ok=1}
function vuota(r,g,b){const t={t:gl.createTexture(),a:1,w:1,h:1,ok:0};gl.bindTexture(gl.TEXTURE_2D,t.t);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([r,g,b,255]));return t}
function foto(url){if(!gl||!url)return vuotaDef||(gl&&(vuotaDef=vuota(128,128,128)));if(TX[url])return TX[url];const t=TX[url]=vuota(120,120,120),im=new Image();im.decoding='async';im.onload=()=>{if(!gl)return;try{carica(t,im)}catch(e){spegni()}};im.src=url;return t}
let vuotaDef=null;
const hex=s=>{s=(s||'#888').trim().replace('#','');if(s.length===3)s=s.replace(/./g,'$&$&');return[0,2,4].map(i=>Math.pow(parseInt(s.substr(i,2),16)/255,2.2))};
const col=n=>hex(getComputedStyle(D.body).getPropertyValue(n));
/* dito, luce e scorrimento */
const M={x:.5,y:.45,tx:.5,ty:.45,vx:0,vy:0,cx:innerWidth/2,cy:innerHeight/2,ultimo:-9e9};
const tocca=(x,y)=>{M.tx=x/innerWidth;M.ty=y/innerHeight;M.vx+=x-M.cx;M.vy+=y-M.cy;M.cx=x;M.cy=y;M.ultimo=performance.now()};
addEventListener('pointermove',e=>e.pointerType!=='touch'&&tocca(e.clientX,e.clientY),{passive:true});
addEventListener('touchstart',e=>{const t=e.touches[0];M.cx=t.clientX;M.cy=t.clientY;tocca(t.clientX,t.clientY);M.vx=M.vy=0},{passive:true});
addEventListener('touchmove',e=>tocca(e.touches[0].clientX,e.touches[0].clientY),{passive:true});
/* palchi e parti che seguono lo scorrimento */
const palchi=[],parti=[];let scala=Math.min(devicePixelRatio||1,2),lento=0,tt=0,prec=0;
const io=new IntersectionObserver(v=>v.forEach(e=>{e.target._v=e.isIntersecting}),{rootMargin:'2% 0px'});
const io2=new IntersectionObserver(v=>v.forEach(e=>{if(e.isIntersecting&&e.target._pr){e.target._pr();e.target._pr=null}}),{rootMargin:'120% 0px'});
function palco(sel,prepara,disegna){const c=$(sel);if(!c||!gl)return null;const s={c,x:c.getContext('2d'),sez:c.closest('[data-sez]')||c.parentElement,disegna,stato:null};c._pr=()=>{if(gl)s.stato=prepara(s)||{}};io.observe(c);io2.observe(c);palchi.push(s);return s}
$$('[data-p]').forEach(e=>{io.observe(e);parti.push(e)});
function ciclo(t){requestAnimationFrame(ciclo);const dt=Math.min(.05,(t-prec)/1000||.016);prec=t;if(!fermo)tt+=dt;
 if(t-M.ultimo>2600&&!fermo){M.tx=.5+.32*Math.sin(tt*.5);M.ty=.42+.2*Math.sin(tt*.37+1)}
 const k=1-Math.pow(.0015,dt);M.x+=(M.tx-M.x)*k;M.y+=(M.ty-M.y)*k;M.vx*=.82;M.vy*=.82;
 const H=innerHeight,L=[];for(const e of parti)if(e._v){const r=e.getBoundingClientRect();L.push(e,clamp((H-r.top)/(H*.75)),clamp((H-r.top)/(H+r.height)))}
 const P=[];for(const s of palchi)if(s.c._v&&s.stato){const r=s.c.getBoundingClientRect(),z=s.sez.getBoundingClientRect();if(r.width&&r.bottom>0&&r.top<H)P.push(s,r,clamp(-z.top/Math.max(1,z.height-H)),clamp((H-z.top)/(H+z.height)))}
 for(let i=0;i<L.length;i+=3){const e=L[i],a=L[i+1].toFixed(4),q=L[i+2].toFixed(4);if(e._a!==a){e._a=a;e.style.setProperty('--p',a)}if(e._q!==q){e._q=q;e.style.setProperty('--q',q)}}
 if(gl)for(let i=0;i<P.length;i+=4){const s=P[i],r=P[i+1],w=Math.round(r.width*scala),h=Math.round(r.height*scala);if(s.c.width!==w||s.c.height!==h){s.c.width=w;s.c.height=h}
  if(tela.width<w)tela.width=w;if(tela.height<h)tela.height=h;gl.viewport(0,0,w,h);gl.enable(gl.SCISSOR_TEST);gl.scissor(0,0,w,h);gl.clearColor(0,0,0,0);gl.disable(gl.BLEND);gl.disable(gl.DEPTH_TEST);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  if(s.disegna({w,h,a:w/h,p:P[i+2],q:P[i+3],t:tt,dt,r,mx:clamp((M.x*innerWidth-r.left)/r.width,-.5,1.5),my:clamp((M.y*H-r.top)/r.height,-.5,1.5)},s.stato,s)===false||!gl)continue;
  s.x.globalCompositeOperation='copy';s.x.drawImage(tela,0,tela.height-h,w,h,0,0,w,h);if(!s.viva){s.viva=1;s.c.classList.add('viva')}}
 W._giro&&W._giro(tt,dt);
 if(P.length&&t>3000){lento=lento*.95+dt*.05;if(lento>.03&&scala>1.05){scala=Math.max(1,scala*.8);lento=.016}}}
requestAnimationFrame(ciclo);
/* scena con profondita' vera: lo spostamento segue la mappa, i piani vicini si muovono di piu' */
const FS_SCENA=TESTA+`in vec2 v;uniform sampler2D uA,uB,uZ;uniform float uAsp,uTa,uMix,uZoom,uLuceF,uVela;uniform vec2 uSp;uniform vec3 uTinta;uniform vec4 uOmbra;
vec2 copri(vec2 u){vec2 s=uAsp>uTa?vec2(1.,uTa/uAsp):vec2(uAsp/uTa,1.);return (u-.5)*s/uZoom+.5;}
void main(){vec2 u=copri(v),q=u;for(int i=0;i<6;i++){float z=texture(uZ,q).r-.45;q=u-uSp*z;}q=clamp(q,.002,.998);
 vec3 c=pow(mix(texture(uA,q).rgb,texture(uB,q).rgb,uMix),vec3(2.2));float om=1.;
 if(uOmbra.w>0.){float x=v.x;om=mix(1.,.25,uOmbra.w*max(1.-smoothstep(uOmbra.x,uOmbra.x+uOmbra.z,x),smoothstep(uOmbra.y-uOmbra.z,uOmbra.y,x)));}
 c*=om*uLuceF;float d=length((v-.5)*vec2(.9,.8));c*=1.-.5*d*d;c=mix(c,uTinta,uVela);o=vec4(pow(c,vec3(.4545))+(hh(gl_FragCoord.xy)-.5)/255.,1.);}`;
let PS=null;const scena=(o,R)=>quad(PS||(PS=prog(QUAD,FS_SCENA)),{uA:o.a,uB:o.b||o.a,uZ:o.z,uAsp:o.asp,uTa:o.a.a,uMix:o.mix||0,uZoom:o.zoom||1.06,uLuceF:o.luce??1,uVela:o.vela||0,uSp:o.sp||[0,0],uTinta:o.tinta||[0,0,0],uOmbra:o.ombra||[0,0,1,0]},R);
const IMG=JSON.parse($('#img').textContent),largo=()=>innerWidth>innerHeight*1.02;
const im=k=>foto(largo()&&IMG[k+'_l']||IMG[k]);
/* messaggio pronto da mandare */
function messaggio(form,out,links,nome){const agg=()=>{const v={};$$('input:checked',form).forEach(i=>v[i.name]=i.value);const n=($('[name=nota]',form)||{}).value||'';
 const parti=[v.tipo,v.ambiente&&'dove: '+v.ambiente.toLowerCase(),v.grandezza&&'quanto: '+v.grandezza.toLowerCase(),v.quando&&'quando: '+v.quando.toLowerCase()].filter(Boolean);
 const m=`Buongiorno ${nome}, vi scrivo per un lavoro${parti.length?': '+parti.join(', '):''}.${n.trim()?' '+n.trim():''} Posso mandarvi due foto?`;out.textContent=m;links.forEach(a=>{const b=a.dataset.base;a.href=b+(b.startsWith('sms:')?'?&body=':'?text=')+encodeURIComponent(m)});form.dispatchEvent(new CustomEvent('composto',{detail:v}))};form.addEventListener('input',agg);agg();return agg}
/* senza WebGL i tasti prima/dopo cambiano la foto ferma */
$$('[data-tira]').forEach(b=>b.addEventListener('click',()=>{if(gl)return;const i=$('.ferma',b.closest('section'));if(i)i.src=+b.dataset.tira?IMG.dopo:IMG.prima;$$('[data-tira]').forEach(e=>e.setAttribute('aria-pressed',String(e===b)))}));
let S={};const tinte=()=>S={carta:col('--fondo'),ink:col('--testo'),acc:col('--acc'),met:col('--metallo')};tinte();
const sotto=(q,x=1)=>[(q.mx-.5)*.03*x,(q.my-.5)*-.026*x];
const copri=(a,A,z=1.05)=>(a>A?[1,A/a]:[a/A,1]).map(x=>x/z);
/* disegno tecnico ricavato dalla foto: contorni dalla luce e dalla profondita', tratteggio nelle ombre */
const COMUNI=`uniform sampler2D uZ;uniform vec3 uCarta,uInk,uAcc,uMet;uniform float uAsp,uT;uniform vec2 uSp,uPx;
vec2 parx(vec2 u){vec2 q=u;for(int i=0;i<5;i++)q=u-uSp*(texture(uZ,q).r-.45);return clamp(q,.002,.998);}
#define CH mix(.16,1.,smoothstep(.02,.5,dot(uCarta,vec3(.33))))
vec3 lin(vec3 c){return pow(c,vec3(2.2));}
float lu(sampler2D t,vec2 u,float l){return dot(textureLod(t,u,l).rgb,vec3(.3,.55,.15));}
float bordi(sampler2D t,vec2 u,float s){vec2 e=uPx*s;float l=log2(max(s,1.));float a=lu(t,u+vec2(-e.x,-e.y),l),b=lu(t,u+vec2(0.,-e.y),l),c=lu(t,u+vec2(e.x,-e.y),l),d=lu(t,u+vec2(-e.x,0.),l),f=lu(t,u+vec2(e.x,0.),l),g=lu(t,u+vec2(-e.x,e.y),l),h=lu(t,u+vec2(0.,e.y),l),i=lu(t,u+vec2(e.x,e.y),l);return length(vec2(c+2.*f+i-a-2.*d-g,g+2.*h+i-a-2.*b-c));}
vec3 disegno(sampler2D t,vec2 u,vec2 px){float m=lu(t,u,2.2),g=max(bordi(t,u,1.6)*1.15,bordi(t,u,3.2)*.6)/(.34+m*.9);float ink=smoothstep(.12,.55,g);vec2 z=vec2(texture(uZ,u+uPx*2.5).r-texture(uZ,u-uPx*2.5).r,texture(uZ,u+vec2(uPx.x,-uPx.y)*2.5).r-texture(uZ,u-vec2(uPx.x,-uPx.y)*2.5).r);ink=max(ink,smoothstep(.03,.12,length(z)));
 float h=0.;float a=abs(fract((px.x+px.y)/7.)-.5)*2.,b=abs(fract((px.x-px.y)/7.)-.5)*2.;h=smoothstep(.72,.95,a)*smoothstep(.3,.1,m)*.5;h=max(h,smoothstep(.72,.95,b)*smoothstep(.13,.04,m)*.5);
 vec2 mm=abs(fract(px/12.)-.5)*12.,cm=abs(fract(px/60.)-.5)*12.*5.;float gr=smoothstep(5.2,5.9,max(mm.x,mm.y))*.07+smoothstep(29.1,29.8,max(cm.x,cm.y))*.12;gr*=CH;vec3 c=mix(uCarta,uInk,gr);c=mix(c,uInk,smoothstep(.75,.0,m)*.09);return mix(c,uInk,max(ink*.86,h));}
vec3 softbox(vec3 r){float a=smoothstep(.32,.28,abs(r.x+.42))*smoothstep(.3,.26,abs(r.y-.5));a*=.75+.25*step(.03,abs(r.x+.42));float b=smoothstep(.05,.0,abs(length(r.xy-vec2(.1,-.1))-.86))*smoothstep(.2,.9,r.x-r.y);return vec3(1.)*(a*.5+b*.35);}
/* anello di metallo inciso */
vec4 anello(vec2 e,float rr,float R,float w,vec2 luce,float giro){float t=(rr-1.)/w;float aa=fwidth(rr)*1.2;float al=smoothstep(-aa,aa,rr-1.)*smoothstep(1.+w+aa,1.+w-aa,rr);if(al<=0.)return vec4(0.);vec2 n=normalize(e);float prof=t<.16?mix(-1.3,.2,t/.16):t>.8?mix(.15,1.45,(t-.8)/.2):t<.24?.5:0.;vec3 N=normalize(vec3(n*sin(prof),cos(prof)));float an=atan(e.y,e.x)+giro;
 float br=rum(vec2(rr*420.,an*3.))*.5+rum(vec2(rr*900.,an*9.))*.5;vec3 L=normalize(vec3(luce,.8));float d=max(dot(N,L),0.);float cono=pow(abs(cos(atan(n.y,n.x)-atan(luce.y,luce.x))),6.);vec3 c=uMet*(.13+.55*d+.75*cono*(t>.24&&t<.8?1.:.35))*(.82+.36*br);c+=vec3(1.)*pow(max(dot(normalize(L+vec3(0.,0.,1.)),N),0.),40.)*.55;
 if(t>.24&&t<.8){float k=an/6.2832*120.;float id=floor(k+.5);float lungo=mod(id,10.)<.5?.34:mod(id,5.)<.5?.5:.62;float q=abs(fract(k+.5)-.5);float tk=smoothstep(.13,.07,q)*step(lungo,t)*step(t,.76);c=mix(c,mod(id,30.)<.5?uAcc*1.2:vec3(.93)*(dot(uMet,vec3(.33))<.25?1.:.04),tk*.95);}
 if(t>.8){float z=sin(an*180.);c*=.72+.4*z*z;}return vec4(c,al);}
`;
/* uModo 0: fuori il disegno, dentro la stanza vera. 1: fuori il prima, dentro il dopo */
const FS_LENTE=TESTA+`in vec2 v;uniform sampler2D uA,uB;`+COMUNI+`uniform vec2 uC,uInc,uCo,uTela;uniform float uR,uMag,uW,uModo,uGiro,uSvela,uManico;
vec2 imv(vec2 P){return (P/vec2(uAsp,1.)*.5)*uCo+.5;}
void main(){vec2 P=(v*2.-1.)*vec2(uAsp,1.),d=P-uC;float il=length(uInc)+1e-4;vec2 dir=uInc/il;vec2 e=d+dir*dot(d,dir)*(1./cos(il)-1.);e*=1.+dot(d,uInc)*.32;float rr=length(e)/uR;vec2 luce=normalize(uC*-.6+vec2(-.5,.9));
 vec2 u=parx(imv(P));vec3 f=uModo<.5?disegno(uB,u,gl_FragCoord.xy*760./uTela.y):lin(texture(uA,u).rgb)*.9;
 if(uModo<.5){f=mix(f,lin(texture(uB,u).rgb),uSvela);}
 vec2 so=d-vec2(.05,-.13)*uR*(1.+uW);float sr=length(so+uInc*.1)/(uR*(1.+uW));f*=1.-.55*smoothstep(1.22,.78,sr)*smoothstep(.9,1.05,rr);
 if(uManico>0.){vec2 hd=normalize(vec2(.62,-.78));float a0=uR*(1.+uW*.8),l=uR*1.25;float x=dot(d,hd)-a0,y=dot(d,vec2(-hd.y,hd.x));float w=uR*.115*(1.+.18*smoothstep(0.,1.,x/l));float cap=max(abs(y)-w,max(-x,x-l));float s=dot(d-vec2(.06,-.14)*uR,hd)-a0,ys=dot(d-vec2(.06,-.14)*uR,vec2(-hd.y,hd.x));f*=1.-.45*smoothstep(w*1.5,w*.4,abs(ys))*step(0.,s)*smoothstep(l*1.05,l*.95,s);
  if(cap<0.){float k=y/w;vec3 N=vec3(0.,k,sqrt(1.-k*k));float col=pow(max(0.,dot(N,normalize(vec3(0.,.55,.8)))),3.);float z=x/l;vec3 c=uMet*(.1+.9*col)+pow(max(0.,dot(N,normalize(vec3(0.,.4,.9)))),40.)*.5;if(z>.3&&z<.86){float kn=sin((x/uR+k*.12)*150.)*sin((x/uR-k*.12)*150.);c=vec3(.03,.032,.035)*(.6+2.6*col)*(.7+.6*smoothstep(-.2,.6,kn));}if(abs(z-.3)<.012||abs(z-.86)<.012)c=uAcc*(.3+.9*col);f=mix(f,c,smoothstep(0.,-.006,cap));}}
 if(rr<1.02){float r2=rr*rr;vec3 g;float def=1.+.42*r2*r2;for(int i=0;i<3;i++){float m=uMag*(1.-.018*float(i-1)*r2);vec2 q=parx(imv(uC+d/m*def));vec3 s=lin(texture(uB,q).rgb);g[i]=s[i];}
  float z=sqrt(max(0.,1.-r2*.86));vec3 N=normalize(vec3(e/uR*.8,z));float fr=pow(1.-z,2.4);vec3 r=reflect(vec3(0.,0.,-1.),normalize(N+vec3(uInc*.5,0.)));g*=1.06-.38*smoothstep(.72,1.,rr);g+=softbox(N*1.25+vec3(uInc,0.))*(.32+.5*fr)+fr*vec3(.16,.19,.21);g+=pow(max(dot(N,normalize(vec3(luce*.75,.75))),0.),160.)*1.1;f=mix(f,g,smoothstep(1.02,1.,rr));}
 vec4 an=anello(e,rr,uR,uW,luce,uGiro);f=mix(f,an.rgb,an.a);o=vec4(pow(max(f,0.),vec3(.4545))+(hh(gl_FragCoord.xy)-.5)/255.,1.);}`;
let PL;const lente=(q,o)=>quad(PL||(PL=prog(QUAD,FS_LENTE)),{uA:o.a||o.b,uB:o.b,uZ:o.z,uCarta:S.carta,uInk:S.ink,uAcc:S.acc,uMet:S.met,uAsp:q.a,uT:q.t,uSp:sotto(q),uPx:[1/o.b.w,1/o.b.h],uTela:[q.w,q.h],uC:o.c,uInc:o.inc,uCo:copri(q.a,o.b.a),uR:o.r,uMag:o.mag,uW:o.w||.13,uModo:o.modo||0,uGiro:o.giro||0,uSvela:o.svela||0,uManico:o.manico||0});
/* 1. apertura: la lente fluttua sul disegno e mostra la stanza finita; scorrendo ci si entra dentro */
const ing=$('#ingr');
palco('#p-lente',()=>({b:im('dopo'),z:im('prof'),x:0,y:0,t0:null}),(q,s)=>{if(!s.b.ok)return false;if(s.t0===null)s.t0=q.t;const v=q.a<1,en=fermo?1:liscio(0,1.8,q.t-s.t0),p=liscio(.08,.92,q.p);const cx=v?.0:q.a*.42,cy=v?.44:.02;const tx=mix(cx+(q.mx-.5)*(v?.22:.5),0,p),ty=mix(cy-(q.my-.5)*.26+.02*Math.sin(q.t*.9),0,p);s.x+=(tx-s.x)*.08;s.y+=(ty-s.y)*.08;if(fermo){s.x=tx;s.y=ty}
 const r0=v?q.a*.68:.62,r=mix(r0,Math.hypot(q.a,1)*1.25,p*p)*(.55+.45*en),mag=mix(1.55+.35*(1-en),1,p);if(ing)ing.textContent='×'+mag.toFixed(2).replace('.',',');
 lente(q,{b:s.b,z:s.z,c:[s.x+(1-en)*q.a*.9,s.y+(1-en)*.5],inc:[mix((q.mx-.5)*.75+.12*Math.sin(q.t*.6)+(1-en)*.9,0,p),mix((.5-q.my)*.6+.16,0,p)],r,mag,giro:q.t*.05+q.p*2.4+(1-en)*3})});
/* 2. la lente che trasforma il prima in dopo */
const tr={x:.5,y:.45,tocc:0,r:null};(()=>{const z=$('#cfr-zona');if(!z)return;const da=(x,y,soloX)=>{const b=z.getBoundingClientRect();tr.x=clamp((x-b.left)/b.width);if(!soloX)tr.y=clamp((y-b.top)/b.height,.08,.92);tr.tocc=1;tr.r=null;vista.forEach(b=>b.setAttribute('aria-pressed','false'))};let giu=0;
 z.addEventListener('pointerdown',e=>{giu=1;da(e.clientX,e.clientY-(e.pointerType==='touch'?30:0));try{z.setPointerCapture(e.pointerId)}catch(_){}});z.addEventListener('pointermove',e=>{if(giu||e.pointerType==='mouse')da(e.clientX,e.clientY-(e.pointerType==='touch'?30:0))});['pointerup','pointercancel'].forEach(n=>z.addEventListener(n,()=>giu=0));
 const r=$('#tiro');r.addEventListener('input',()=>{tr.x=r.value/100;tr.tocc=1;tr.r=null})})();
const vista=$$('[data-tira]');vista.forEach(b=>b.addEventListener('click',()=>{tr.r=+b.dataset.tira;vista.forEach(e=>e.setAttribute('aria-pressed',String(e===b)))}));
palco('#p-cfr',()=>({a:im('prima'),b:im('dopo'),z:im('prof'),x:0,y:0,r:0}),(q,s)=>{if(!s.a.ok||!s.b.ok)return false;const v=q.a<1,R=v?q.a*.56:.56;if(!tr.tocc){tr.x=.5+.3*Math.sin(q.t*.5+q.q*6);tr.y=.46+.2*Math.sin(q.t*.37+q.q*8)}
 const tx=tr.r===1?0:tr.r===0?q.a*2.4:(tr.x*2-1)*q.a,ty=tr.r===1?0:1-tr.y*2,tR=tr.r===1?Math.hypot(q.a,1)*1.2:R,k=1-Math.pow(.004,q.dt);const px=s.x;s.x+=(tx-s.x)*k;s.y+=(ty-s.y)*k;s.r+=(tR-s.r)*k;if(fermo){s.x=tx;s.y=ty;s.r=tR}
 lente(q,{a:s.a,b:s.b,z:s.z,modo:1,manico:1,c:[s.x,s.y],r:s.r,mag:mix(1.32,1.0,liscio(R*1.05,R*2,s.r)),inc:[clamp((s.x-px)*3,-.5,.5)+.06*Math.sin(q.t),.1],giro:s.x*.5,w:.11})});
/* 3. lettura: una lente di vetro ingrandisce le parole vere mentre passa */
$$('.vis').forEach(e=>{const p=$('p',e),z=D.createElement('div');z.className='zoom';z.setAttribute('aria-hidden','true');const c=D.createElement('p');c.textContent=p.textContent;z.append(c);const a=D.createElement('i');a.className='vetro';a.setAttribute('aria-hidden','true');e.append(z,a);e._c=c;e._z=z;e._a=a;e._x=0;e._y=0;io.observe(e)});
W._giro=(t,dt)=>{for(const e of $$('.vis')){if(!e._v)continue;const r=e.getBoundingClientRect(),q=clamp((innerHeight*.92-r.top)/(innerHeight*.75+r.height)),R=Math.min(r.width*.27,150),n=Math.max(1.5,r.height/80),fr=performance.now()-M.ultimo<1800&&M.cy>r.top-40&&M.cy<r.bottom+40;
  const x=fr?M.cx-r.left:r.width*(.5-.42*Math.cos(q*Math.PI*n)),y=fr?M.cy-r.top:r.height*(.06+.88*q),k=fermo?1:1-Math.pow(.002,dt);e._x+=(x-e._x)*k;e._y+=(y-e._y)*k;const X=e._x.toFixed(1)+'px',Y=e._y.toFixed(1)+'px';e._z.style.clipPath=`circle(${R}px at ${X} ${Y})`;e._c.style.transformOrigin=X+' '+Y;e._a.style.cssText=`width:${R*2}px;height:${R*2}px;transform:translate3d(${(e._x-R).toFixed(1)}px,${(e._y-R).toFixed(1)}px,0) perspective(600px) rotateY(${clamp((x-e._x)*.4,-24,24).toFixed(1)}deg)`}tamburo()};
/* 4. tamburo dei lavori: gira con lo scorrimento, la fessura ingrandisce la voce che passa */
const tb=$('.tamb'),tv=$$('.tamb-r a'),tx=$$('.tamb-t article');if(tb){io.observe(tb);tv.forEach((a,i)=>a.addEventListener('click',e=>{e.preventDefault();const r=tb.getBoundingClientRect();scrollTo({top:scrollY+r.top+(r.height-innerHeight)*(i+.5)/tv.length,behavior:fermo?'auto':'smooth'})}))}
let tatt=-1;function tamburo(){if(!tb||!tb._v)return;const r=tb.getBoundingClientRect(),n=tv.length,p=clamp(-r.top/(r.height-innerHeight))*n-.5,i=clamp(Math.round(p),0,n-1),f=p-i,pos=i+Math.sign(f)*Math.pow(Math.abs(f)*2,3)/2;tv.forEach((a,j)=>{const d=j-clamp(pos,0,n-1),g=clamp(d*37,-95,95);a.style.transform=`translateY(-50%) rotateX(${(-g).toFixed(2)}deg) scale(${(1-.34*Math.min(1,Math.abs(d))).toFixed(3)})`;a.style.opacity=clamp(1.15-Math.abs(d)*.5).toFixed(2)});$('.tamb-s').style.setProperty('--sc',(pos*-46).toFixed(1)+'px');if(i!==tatt){tatt=i;tx.forEach((e,j)=>e.classList.toggle('si',j===i));tv.forEach((e,j)=>e.classList.toggle('si',j===i))}}
/* 6. diaframma a lamelle e ghiera di messa a fuoco */
const fuoco={v:.12,m:.12,k:'d1',tocc:0,ir:0,cambia:null};(()=>{const r=$('#ghiera');if(!r)return;const g=$('.ghiera');const agg=()=>g.style.setProperty('--g',r.value/100);r.addEventListener('input',()=>{fuoco.m=r.value/100;fuoco.tocc=1;agg()});agg();fuoco.agg=()=>{if(!fuoco.tocc){r.value=fuoco.m*100;agg()}};
 $$('[data-mac]').forEach(b=>b.addEventListener('click',()=>{fuoco.cambia=b.dataset.mac;$$('[data-mac]').forEach(e=>e.setAttribute('aria-pressed',String(e===b)))}))})();
const FS_IRIDE=TESTA+`in vec2 v;uniform sampler2D uA;`+COMUNI+`uniform vec2 uCo,uTela,uP;uniform float uIr,uSf,uZo,uGi;
void main(){vec2 P=(v*2.-1.)*vec2(uAsp,1.);float r=length(P);vec2 q=(P/vec2(uAsp,1.)*.5);q+=q*dot(P,P)*.05;vec2 u=(q-uP)*uCo/uZo+uP*uCo*.6+.5;vec3 c=vec3(0.);float tot=0.;float R=uSf*.045;for(int i=0;i<22;i++){float f=float(i),a=f*2.39996,s=sqrt((f+.5)/22.)*R;vec3 k=vec3(0.);for(int j=0;j<1;j++)k=lin(textureLod(uA,clamp(u+vec2(cos(a),sin(a))*s,.002,.998),uSf*3.4).rgb);float w=1.+dot(k,vec3(1.))*2.*uSf;c+=k*w;tot+=w;}c/=tot;c*=1.12-.35*r*r/(uAsp*uAsp+1.)*1.6;
 vec2 e=uCo/uZo*1.0;c.r=mix(c.r,lin(texture(uA,clamp(u+q*.006,.002,.998)).rgb).r,.35*(1.-uSf));
 /* mirino */vec2 m=abs(P);float px=2./uTela.y;float cr=max(smoothstep(px*1.2,0.,m.x)*step(.05,m.y)*step(m.y,.16),smoothstep(px*1.2,0.,m.y)*step(.05,m.x)*step(m.x,.16));float ci=smoothstep(px*1.6,0.,abs(r-.16));c=mix(c,mix(vec3(1.),uAcc,1.-uSf),max(cr,ci*(.4+.6*(1.-uSf)))*.9);
 float ap=uIr*1.75*max(uAsp,1.)*.95+.0;float best=-9.;float id=0.;vec2 bd=vec2(1.,0.);for(int i=0;i<8;i++){float a=float(i)*.785398+uIr*1.3+uGi;vec2 n=vec2(cos(a),sin(a));float d=dot(P,n)-ap*.72;if(d>best){best=d;id=float(i);bd=n;}}
 if(best>0.){vec2 t=vec2(-bd.y,bd.x);float s=dot(P,t);float sh=smoothstep(.0,.5,best);float ov=smoothstep(.0,.07,abs(s-(best*.42+ap*.3)));vec3 b=uMet*(.1+.16*rum(vec2(best*160.,s*4.))+.32*pow(.5+.5*sin(id*.785+s*1.2+uIr*3.),4.));b*=.55+.45*ov;b*=.6+.4*sh;b+=smoothstep(.012,.0,best)*.35;c=mix(c,b,smoothstep(0.,px*2.,best));}else c*=1.-.5*smoothstep(-.09,0.,best);
 o=vec4(pow(max(c,0.),vec3(.4545))+(hh(gl_FragCoord.xy)-.5)/255.,1.);}`;
const mf=$('#mf');
palco('#p-iride',()=>({P:prog(QUAD,FS_IRIDE),z:im('prof')}),(q,s)=>{const f=foto(IMG[fuoco.k]||IMG.dopo);if(!f.ok)return false;if(!fuoco.tocc){fuoco.m=mix(.02,.66,liscio(.3,.72,q.q));fuoco.agg&&fuoco.agg()}fuoco.v+=(fuoco.m-fuoco.v)*(1-Math.pow(.005,q.dt));let ti=liscio(.12,.46,q.q);if(fuoco.cambia){ti=0;if(fuoco.ir<.04){fuoco.k=fuoco.cambia;fuoco.cambia=null}}fuoco.ir+=(ti-fuoco.ir)*(1-Math.pow(fuoco.cambia?.0005:.02,q.dt));if(fermo)fuoco.ir=1;
 const sf=clamp(Math.abs(fuoco.v-.66)*2.1-.03),zo=1.05+fuoco.v*1.5;if(mf)mf.textContent=sf<.06?'a fuoco':'fuori fuoco';quad(s.P,{uA:f,uZ:s.z,uCarta:S.carta,uInk:S.ink,uAcc:S.acc,uMet:S.met,uAsp:q.a,uT:q.t,uSp:[0,0],uPx:[1/f.w,1/f.h],uTela:[q.w,q.h],uCo:copri(q.a,f.a,1),uIr:fuoco.ir,uSf:sf,uZo:zo,uGi:q.q*.8,uP:[(q.mx-.5)*.16,(.5-q.my)*.16]})});
/* 7. curve di livello con lente sul paese */
const FS_ZONA=TESTA+`in vec2 v;`+COMUNI+`uniform float uR,uQ;uniform vec2 uC,uInc,uTela;float liv(vec2 p){return fbm(p*1.15+vec2(uQ*.5,uT*.018))*13.;}
vec3 curve(vec2 p,float g){float h=liv(p),w=fwidth(h);float f=abs(fract(h)-.5)*2.,k=mod(floor(h),4.)<.5?2.1:1.1;float l=smoothstep(1.,1.-w*k*g*2.,f)*0.+smoothstep(1.-w*k*g*2.2,1.,f);vec3 c=mix(uCarta,uInk,.012*floor(h)*CH);return mix(c,uInk,l*(k>2.?.62:.3));}
void main(){vec2 P=(v*2.-1.)*vec2(uAsp,1.),d=P-uC;float il=length(uInc)+1e-4;vec2 dir=uInc/il;vec2 e=d+dir*dot(d,dir)*(1./cos(il)-1.);e*=1.+dot(d,uInc)*.3;float rr=length(e)/uR;vec3 f=curve(P,1.);vec2 luce=normalize(vec2(-.5,.9));float sr=length(d-vec2(.05,-.12)*uR)/(uR*1.12);f*=1.-.42*smoothstep(1.2,.8,sr)*smoothstep(.95,1.05,rr);
 float r2=rr*rr;vec2 q=uC+d/2.1*(1.+.5*r2*r2);vec3 g=curve(q,1.)*1.02;float z=sqrt(max(0.,1.-r2*.86));vec3 N=normalize(vec3(e/uR*.8,z));float fr=pow(1.-z,2.4);g=mix(g,uCarta,.55*smoothstep(.8,.2,rr));g*=1.04-.35*smoothstep(.7,1.,rr);g+=softbox(N*1.25+vec3(uInc,0.))*(.22+.4*fr);f=mix(f,g,smoothstep(1.01,.995,rr));
 vec4 an=anello(e,rr,uR,.12,luce,uT*.04+uQ*2.);f=mix(f,an.rgb,an.a);float bo=smoothstep(0.,.16,v.y)*smoothstep(1.,.84,v.y);o=vec4(pow(max(f,0.),vec3(.4545))*bo,bo);}`;
palco('#p-zona',()=>({P:prog(QUAD,FS_ZONA),z:im('prof')}),(q,s)=>{const v=q.a<1,p=(q.q-.5);quad(s.P,{uZ:s.z,uCarta:S.carta,uInk:S.ink,uAcc:S.acc,uMet:S.met,uAsp:q.a,uT:q.t,uQ:q.q,uSp:[0,0],uPx:[1,1],uTela:[q.w,q.h],uR:Math.min(q.a*.8,.74),uC:[0,0],uInc:[(q.mx-.5)*.7,(.5-q.my)*.5+p*.9]})});
/* 8. sfera di vetro con dentro la stanza finita */
const FS_SFERA=TESTA+`in vec2 v;uniform sampler2D uB;`+COMUNI+`uniform vec2 uC,uCo,uTela;uniform float uR,uGi;
void main(){vec2 P=(v*2.-1.)*vec2(uAsp,1.),d=P-uC;float r=length(d)/uR;vec2 mm=gl_FragCoord.xy*760./uTela.y;vec2 a1=abs(fract(mm/12.)-.5)*12.,a2=abs(fract(mm/60.)-.5)*60.;vec3 f=mix(uCarta,uInk,CH*(smoothstep(5.2,5.9,max(a1.x,a1.y))*.05+smoothstep(29.1,29.8,max(a2.x,a2.y))*.09));
 vec2 s=(d-vec2(.0,-uR*1.03))/vec2(uR*.95,uR*.2);float sl=length(s);f*=1.-.6*exp(-sl*sl*1.6);vec2 k=d-vec2(.05,-uR*1.02);f+=vec3(1.,.93,.8)*.5*exp(-dot(k/vec2(uR*.4,uR*.07),k/vec2(uR*.4,uR*.07)))*(dot(uCarta,vec3(.33))>.4?.25:.5);
 float cc=abs(length(d)/uR-1.16);f=mix(f,uAcc,smoothstep(3./uTela.y,0.,cc*uR)*step(.5,fract(atan(d.y,d.x)*12.+uT*.2)));
 if(r<1.){float z=sqrt(1.-r*r);vec3 N=vec3(d/uR,z);vec3 col;for(int i=0;i<3;i++){vec2 u=clamp(vec2(.5,.43)+d/uR*.5*uCo*(.86+.2*r*r*r*r)*(1.-.022*float(i-1)*r*r)+vec2(uGi,0.),.004,.996);u=parx(u);col[i]=lin(texture(uB,u).rgb)[i];}
  float fr=.03+.97*pow(1.-z,4.);vec3 rf=softbox(N*1.15)+mix(uCarta*.5,vec3(1.),smoothstep(-.3,.9,N.y))*.7*fr;col=col*(1.-fr)*(1.12-.45*smoothstep(.7,1.,r))+rf;col+=pow(max(dot(N,normalize(vec3(-.45,.62,.62))),0.),220.)*1.6;col+=vec3(1.,.9,.75)*pow(max(dot(N,normalize(vec3(.5,-.7,.25))),0.),9.)*.28;f=mix(f,col,smoothstep(1.,1.-4./(uTela.y*uR),r));}
 o=vec4(pow(max(f,0.),vec3(.4545))+(hh(gl_FragCoord.xy)-.5)/255.,1.);}`;
palco('#p-sfera',()=>({P:prog(QUAD,FS_SFERA),b:im('dopo'),z:im('prof')}),(q,s)=>{if(!s.b.ok)return false;const v=q.a<1,k=liscio(0,.6,q.p),en=1-Math.pow(1-k,3);quad(s.P,{uB:s.b,uZ:s.z,uCarta:S.carta,uInk:S.ink,uAcc:S.acc,uMet:S.met,uAsp:q.a,uT:q.t,uSp:sotto(q,1.6),uPx:[1/s.b.w,1/s.b.h],uTela:[q.w,q.h],uCo:copri(1,s.b.a,1),uR:(v?innerHeight<700?.38:Math.min(q.a*.8,.5):.66)*mix(.5,1,en),uC:v?[mix(q.a*.75,0,en),(innerHeight<700?.52:.36)+.012*Math.sin(q.t)]:[mix(q.a*.95,q.a*.46,en),.04+.012*Math.sin(q.t)],uGi:mix(.4,0,en)+(q.mx-.5)*.1})});
const form=$('#scheda');if(form){messaggio(form,$('#biglietto'),$$('[data-base]'),radice.dataset.nome)}
$$('details').forEach(d=>d.addEventListener('toggle',()=>d.open&&$$('details[name='+d.getAttribute('name')+']').forEach(e=>{if(e!==d)e.open=false})));
