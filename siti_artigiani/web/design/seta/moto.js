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
/* ---------- tessuto simulato: punti legati tra loro, gravita', vento e dito ---------- */
class Telo{constructor(nx,ny){this.nx=nx;this.ny=ny;const n=this.n=nx*ny;this.p=new Float32Array(n*3);this.o=new Float32Array(n*3);this.m=new Float32Array(n).fill(1);this.b=new Float32Array(n*8);this.acc=0;
  for(let j=0,k=0;j<ny;j++)for(let i=0;i<nx;i++,k++){this.b[k*8+6]=i/(nx-1);this.b[k*8+7]=1-j/(ny-1)}
  const I=[];for(let j=0;j<ny-1;j++)for(let i=0;i<nx-1;i++){const a=j*nx+i;I.push(a,a+nx,a+1,a+1,a+nx,a+nx+1)}this.ni=I.length;
  this.vb=gl.createBuffer();this.ib=gl.createBuffer();gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,this.ib);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(I),gl.STATIC_DRAW);gl.bindBuffer(gl.ARRAY_BUFFER,this.vb);gl.bufferData(gl.ARRAY_BUFFER,this.b.byteLength,gl.DYNAMIC_DRAW)}
 posa(f){for(let j=0,k=0;j<this.ny;j++)for(let i=0;i<this.nx;i++,k++){const q=f(i/(this.nx-1),j/(this.ny-1));for(let c=0;c<3;c++)this.p[k*3+c]=this.o[k*3+c]=q[c]}}
 lega(a,b,r){const p=this.p,m=this.m,A=a*3,B=b*3,x=p[B]-p[A],y=p[B+1]-p[A+1],z=p[B+2]-p[A+2],l=Math.sqrt(x*x+y*y+z*z)||1e-6,w=m[a]+m[b];if(!w)return;const d=(l-r)/l/w,u=d*m[a],v=d*m[b];p[A]+=x*u;p[A+1]+=y*u;p[A+2]+=z*u;p[B]-=x*v;p[B+1]-=y*v;p[B+2]-=z*v}
 passo(dt,rx,ry,forza,fissa,giri=3){this.acc=Math.min(this.acc+dt,.034);let s=0;const{p,o,m,n,nx,ny}=this;while(this.acc>=.0166&&s++<2){this.acc-=.0166;
   for(let k=0;k<n;k++){if(!m[k])continue;const i=k*3;forza(k,i,p,o);for(let c=0;c<3;c++){const v=(p[i+c]-o[i+c])*.975;o[i+c]=p[i+c];p[i+c]+=clamp(v,-.06,.06)}}
   fissa(p,o);for(let g=0;g<giri;g++){for(let j=0;j<ny;j++)for(let i=0;i<nx;i++){const k=j*nx+i;if(j)this.lega(k-nx,k,ry);if(i)this.lega(k-1,k,rx)}}}
  return s}
 manda(){const{p,b,nx,ny}=this;for(let j=0,k=0;j<ny;j++)for(let i=0;i<nx;i++,k++){const l=(i?k-1:k)*3,r=(i<nx-1?k+1:k)*3,s=(j?k-nx:k)*3,g=(j<ny-1?k+nx:k)*3;
   const ax=p[r]-p[l],ay=p[r+1]-p[l+1],az=p[r+2]-p[l+2],bx=p[s]-p[g],by=p[s+1]-p[g+1],bz=p[s+2]-p[g+2],e=k*8,q=k*3;let x=ay*bz-az*by,y=az*bx-ax*bz,z=ax*by-ay*bx,d=1/(Math.sqrt(x*x+y*y+z*z)||1);b[e]=p[q];b[e+1]=p[q+1];b[e+2]=p[q+2];b[e+3]=x*d;b[e+4]=y*d;b[e+5]=z*d}
  gl.bindBuffer(gl.ARRAY_BUFFER,this.vb);gl.bufferSubData(gl.ARRAY_BUFFER,0,b)}
 disegna(P,U){usa(P,U);gl.bindBuffer(gl.ARRAY_BUFFER,this.vb);gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,this.ib);[[0,3,0],[1,3,12],[2,2,24]].forEach(([l,n,o])=>{gl.enableVertexAttribArray(l);gl.vertexAttribPointer(l,n,gl.FLOAT,false,32,o)});gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);gl.drawElements(gl.TRIANGLES,this.ni,gl.UNSIGNED_SHORT,0);gl.disable(gl.DEPTH_TEST)}}
const LUCE_SETA=`uniform vec3 uCol,uCol2,uOro;uniform vec3 uLuce;uniform sampler2D uScena;uniform float uTras,uAmp,uStampa,uOrlo,uAsp;uniform vec2 uFili;
in vec3 vP,vN;in vec2 vU;
vec3 seta(vec3 N,vec3 base,float st){vec3 V=normalize(vec3(0.,0.,2.7)-vP);if(dot(N,V)<0.)N=-N;
 float g=rum(vec2(vU.x*uFili.x*.06,vU.y*3.))-.5,g2=rum(vec2(vU.x*uFili.x*.35,vU.y*9.))-.5;N=normalize(N+vec3(g*.16+g2*.08,g2*.05,0.));
 vec3 L=normalize(uLuce-vP),H=normalize(L+V);float nl=dot(N,L),nv=max(dot(N,V),0.);float dif=mix(max(nl,0.),nl*.5+.5,.55);
 vec3 K=normalize(vec3(-.55,.6,.75));float k2=pow(max(dot(N,normalize(K+V)),0.),22.);
 float sp=pow(max(dot(N,H),0.),34.),sp2=pow(max(dot(N,H),0.),7.);
 vec3 b=mix(base,mix(uCol2,base,st*.8),pow(1.-nv,1.4));
 float ao=mix(1.,smoothstep(-1.15,.9,vP.z/max(uAmp,.004)),.72*smoothstep(.002,.03,uAmp));
 vec2 w=vU*uFili;float fw=clamp(1.-fwidth(w.x)*1.4,0.,1.);float tr=(sin(w.x*6.283)*.5+.5)*.5+(sin(w.y*6.283)*.5+.5)*.5;
 vec3 c=b*(.16+1.02*dif)*ao;c+=(b*.75+.25*uOro)*(sp2*.34+sp*.75+k2*.42)*ao*(1.-st*.62);c*=1.-.16*fw*(tr-.5);return c;}
`;
const FS_SETA=TESTA+LUCE_SETA+`uniform vec4 uCop;void main(){vec3 N=normalize(vN);vec3 base=uCol;float st=uStampa;
 if(st>0.){vec2 u=(vU-.5)*uCop.xy+uCop.zw;vec3 f=pow(texture(uScena,u).rgb,vec3(2.2));base=mix(uCol,f*1.08,st);}
 vec3 c=seta(N,base,st);
 if(uTras>0.){vec2 q=vec2(vP.x/uAsp*.5+.5,vP.y*.5+.5);vec3 r=pow(textureLod(uScena,q,6.).rgb,vec3(2.2));float ton=mix(.45,1.,smoothstep(-1.,1.,vP.z/max(uAmp,.004)));c+=r*(uCol*1.5+.06)*uTras*ton;}
 float y=vU.y*uOrlo;if(uOrlo>0.){float h=smoothstep(.062,.058,y);c*=1.-.12*h;float d=step(.45,fract(vU.x*uFili.x*.11))*smoothstep(.0025,.0008,abs(y-.052));c=mix(c,uOro*(.5+.8*max(N.z,0.)),d*.85);c*=1.-.35*smoothstep(.006,.0,abs(y-.0605));}
 o=vec4(pow(max(c,0.),vec3(.4545))+(hh(gl_FragCoord.xy)-.5)/255.,1.);}`;
const VS_SETA=`#version 300 es
layout(location=0) in vec3 p;layout(location=1) in vec3 n;layout(location=2) in vec2 u;uniform float uAsp;out vec3 vP,vN;out vec2 vU;void main(){vP=p;vN=n;vU=u;float w=(2.7-p.z)/2.7;gl_Position=vec4(p.x/uAsp,p.y,-p.z*.4*w,w);}`;
/* bastone e anelli d'ottone */
const FS_BAST=TESTA+`in vec2 v;uniform vec3 uOro;uniform float uLx,uAsp;void main(){float y=v.y*2.-1.;vec3 N=vec3(0.,y,sqrt(max(0.,1.-y*y)));vec3 L=normalize(vec3((uLx-v.x)*1.6,.7,.8));float d=max(dot(N,L),0.);float r=pow(max(0.,sin(y*4.2+1.1)),6.);vec3 c=uOro*(.12+.7*d)+vec3(1.,.9,.7)*(pow(d,30.)*.9+r*.16);o=vec4(pow(c,vec3(.4545)),1.);}`;
const FS_ANELLO=TESTA+`in vec2 v;uniform vec3 uOro;uniform float uLx;void main(){vec2 q=(v*2.-1.)*vec2(1.,1.);float r=length(q),t=(r-.74)/.2;if(abs(t)>1.)discard;vec2 e=q/r;vec3 N=normalize(vec3(e*t,sqrt(1.-t*t)));vec3 L=normalize(vec3(uLx-.5,.8,.8));float d=max(dot(N,L),0.);vec3 c=uOro*(.1+.8*d)+vec3(1.,.9,.7)*pow(d,18.)*.9;float a=smoothstep(1.,.8,abs(t));o=vec4(pow(c,vec3(.4545))*a,a);}`;
let PT,PB,PA;const prT=()=>PT||(PT=prog(VS_SETA,FS_SETA));
let S={};const tinte=()=>S={c:col('--seta'),c2:col('--seta2'),oro:col('--oro')};tinte();
/* tenda: la fila alta segue gli anelli, il resto lo decide la fisica */
class Tenda{constructor(nx,ny,pieghe,W0,H0,y0){Object.assign(this,{t:new Telo(nx,ny),n:pieghe,W:W0,H:H0,y:y0,xa:0,xb:0,A:.01})}
 amp(a,b){const r=this.W/this.n/2,s=Math.abs(b-a)/this.n/2;return .5*Math.sqrt(Math.max(0,r*r-s*s))*.92}
 meta(s,v){const x=mix(this.xa,this.xb,s);return[x,this.y-v*this.H,this.A*Math.sin(s*this.n*6.2832)*(1+.15*v)]}
 metti(a,b){this.xa=a;this.xb=b;this.A=this.amp(a,b);this.t.posa((s,v)=>this.meta(s,v))}
 muovi(a,b,q,vento=1){this.xa=a;this.xb=b;this.A=this.amp(a,b);const T=this.t,nx=T.nx,tm=q.t,asp=q.a,fx=(q.mx*2-1)*asp,fy=1-q.my*2,vx=clamp(M.vx*.00006,-.004,.004),att=performance.now()-M.ultimo<400;
  const s=T.passo(q.dt,this.W/(nx-1)*.985,this.H/(T.ny-1),(k,i,p,o)=>{const j=(k/nx)|0,u=(k%nx)/(nx-1),v=j/(T.ny-1);const m=this.meta(u,v),w=.05*(1-v*.42);
    p[i]+=(m[0]-p[i])*w;p[i+2]+=(m[2]-p[i+2])*w*1.4;p[i+1]-=.0006;
    const on=Math.sin(p[i]*2.1+tm*1.3+v*2.)*Math.sin(tm*.7+u*3.);p[i+2]+=on*.00022*v*vento;p[i]+=Math.sin(tm*.9+v*3.)*.00007*v*vento;
    if(att){const dx=p[i]-fx,dy=p[i+1]-fy,d=dx*dx+dy*dy;if(d<.12){const f=(1-d/.12)*v;p[i]+=vx*f;p[i+2]-=.0016*f}}},
   (p,o)=>{for(let i=0;i<nx;i++){const m=this.meta(i/(nx-1),0),k=i*3;for(let c=0;c<3;c++)p[k+c]=o[k+c]=m[c];T.m[i]=0}});
  if(s)T.manda()}
 anelli(q,r){PA=PA||prog(QUAD,FS_ANELLO);gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);for(let i=0;i<this.n;i++){const m=this.meta((i+.25)/this.n,0),x=m[0]/q.a,y=m[1]+r*.75;quad(PA,{uOro:S.oro,uLx:q.mx},[x-r/q.a*.62,y-r,x+r/q.a*.62,y+r])}gl.disable(gl.BLEND)}
 dis(q,U){this.t.disegna(prT(),{uCol:S.c,uCol2:S.c2,uOro:S.oro,uLuce:[(q.mx*2-1)*q.a*1.1,1-q.my*2+.25,.95],uAsp:q.a,uAmp:this.A,uTras:.4,uStampa:0,uOrlo:1.15*this.H*.5,uFili:[this.W*330,this.H*330],uCop:[1,1,.5,.5],...U})}}
const bastone=(q,y,r)=>quad(PB||(PB=prog(QUAD,FS_BAST)),{uOro:S.oro,uLx:q.mx,uAsp:q.a},[-1,y-r,1,y+r]);
const sotto=(q,x=1)=>[(q.mx-.5)*.035*x,(q.my-.5)*-.03*x];
/* 1. apertura: il sipario si scosta da solo, poi lo scorrimento lo apre del tutto */
palco('#p-apri',s=>{const a=s.c.clientWidth/s.c.clientHeight,W0=a*1.95,n=Math.max(4,Math.round(a*7.5));const d=[0,1].map(()=>new Tenda(n*8+1,20,n,W0,2.62,1.1));d[0].metti(-a*1.03,a*.02);d[1].metti(-a*.02,a*1.03);return{d,a,t0:null,ap:0,im:im('dopo'),z:im('prof')}},(q,s)=>{
 if(!s.im.ok)return false;if(s.t0===null)s.t0=q.t;const a=q.a,auto=fermo?1:liscio(.5,3.6,q.t-s.t0),m=clamp(auto*(innerWidth<innerHeight?.5:.56)+liscio(0,.62,q.p)*.62);s.ap+=(m-s.ap)*(1-Math.pow(.02,q.dt));
 const x=a*(.0-.02)+s.ap*a*.93,zm=1.05+q.p*.22;scena({a:s.im,z:s.z,asp:a,zoom:zm,sp:sotto(q),luce:mix(.85,1.22,s.ap),ombra:[.5-x/a*.5,.5+x/a*.5,.16,1]});
 const f=a*1.03+q.p*a*.12;s.d[0].muovi(-f,-x,q);s.d[1].muovi(x,f,q);for(const t of s.d)t.dis(q,{uScena:s.im})});
/* 2. prima e dopo: la foto del prima e' stampata sul telo, lo tiri e dietro c'e' il dopo */
const tiro={v:.0,m:.42,tocc:0};
(()=>{const c=$('#p-telo'),r=$('#tiro');if(!r)return;r.addEventListener('input',()=>{tiro.m=r.value/100;tiro.tocc=1});const z=$('#telo-zona');let giu=0,x0=0,m0=0;
 const da=x=>{const b=z.getBoundingClientRect();tiro.m=clamp(m0+(x-x0)/b.width,0,1);r.value=Math.round(tiro.m*100);tiro.tocc=1};
 z.addEventListener('pointerdown',e=>{if(e.target===r&&e.pointerType==='')return;giu=1;x0=e.clientX;m0=tiro.m;try{z.setPointerCapture(e.pointerId)}catch(_){}});z.addEventListener('pointermove',e=>giu&&da(e.clientX));['pointerup','pointercancel'].forEach(n=>z.addEventListener(n,()=>giu=0));
 $$('[data-tira]').forEach(b=>b.addEventListener('click',()=>{tiro.m=+b.dataset.tira;r.value=tiro.m*100;tiro.tocc=1}))})();
const manico=$('#manico'),vista=$$('[data-tira]');
palco('#p-telo',s=>{const a=s.c.clientWidth/s.c.clientHeight,n=Math.max(6,Math.round(a*7));const t=new Tenda(n*8+1,20,n,a*2.02,1.8,.84);t.metti(-a*1.01,a*1.01);return{t,p:im('prima'),d:im('dopo'),z:im('prof')}},(q,s)=>{if(!s.p.ok||!s.d.ok)return false;const a=q.a;
 if(!tiro.tocc)tiro.m=.44*liscio(.3,.55,q.q)+.05*Math.sin(q.t*.8)*liscio(.5,.6,q.q);tiro.v+=(tiro.m-tiro.v)*(1-Math.pow(.004,q.dt));const g=tiro.v*.86,xl=mix(-a*1.01,a*1.01,g),R=[-1,-1,1,.84],aR=a/.92;
 const cop=aR>s.p.a?[1,s.p.a/aR]:[aR/s.p.a,1];cop[0]/=1.06;cop[1]/=1.06;
 scena({a:s.d,z:s.z,asp:aR,sp:sotto(q,.7),luce:mix(.8,1.06,tiro.v),ombra:[-1,.5+xl/a*.5,.2,.85]},R);
 s.t.muovi(xl,a*1.01,q,1.2);bastone(q,.905,.018);s.t.dis(q,{uScena:s.p,uStampa:1,uTras:0,uOrlo:0,uCop:[cop[0],cop[1],.5,.5]});s.t.anelli(q,.05);
 manico.style.transform=`translate3d(${((xl/a*.5+.5)*q.r.width).toFixed(1)}px,0,0)`;if(fermo&&!tiro.tocc)tiro.v=tiro.m=.44;vista.forEach(b=>b.setAttribute('aria-pressed',String(Math.abs(+b.dataset.tira-tiro.m)<.2)))});
/* 3. nastro di seta che attraversa le frasi */
const VS_NASTRO=`#version 300 es
layout(location=0) in vec3 p;uniform float uAsp,uT,uQ,uLar;out vec3 vP,vN;out vec2 vU;
vec3 c(float s){float a=s*6.6-uQ*5.2;return vec3(sin(a*.9+.4)*uAsp*(.78+.1*sin(uT*.3)),mix(1.75,-1.75,s)+uQ*1.1-.55,cos(a*.9+.4)*.42+.1*sin(s*9.+uT*.6));}
vec3 pos(vec2 q){float s=q.x;vec3 T=normalize(c(s+.004)-c(s-.004));float r=s*7.+uT*.25+uQ*4.;vec3 A=normalize(cross(T,vec3(0.,0.,1.))),B=cross(T,A);vec3 b=A*cos(r*.6)+B*sin(r*.6);float ond=sin(q.y*2.2+s*22.+uT)*.02+sin(q.y*6.+s*31.-uT*1.3)*.012;return c(s)+b*q.y*uLar+cross(T,b)*ond;}
void main(){vec2 q=p.xy;vec3 P=pos(q),a=pos(q+vec2(.003,0.))-P,b=pos(q+vec2(0.,.03))-P;vP=P;vN=normalize(cross(b,a));vU=vec2(q.y*.5+.5,q.x*9.);float w=(2.7-P.z)/2.7;gl_Position=vec4(P.x/uAsp,P.y,-P.z*.4*w,w);}`;
palco('#p-nastro',()=>{const v=[],nx=240,ny=14;for(let i=0;i<nx;i++)for(let j=0;j<ny;j++)for(const[x,y]of[[0,0],[1,0],[0,1],[0,1],[1,0],[1,1]])v.push((i+x)/nx,(j+y)/ny*2-1,0);const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(v),gl.STATIC_DRAW);return{b,n:v.length/3,P:prog(VS_NASTRO,FS_SETA)}},(q,s)=>{
 usa(s.P,{uCol:S.c,uCol2:S.c2,uOro:S.oro,uLuce:[(q.mx*2-1)*q.a*1.1,1-q.my*2+.3,1.2],uAsp:q.a,uAmp:.0,uTras:0,uStampa:0,uOrlo:0,uFili:[90,60],uCop:[1,1,.5,.5],uT:q.t,uQ:q.q,uLar:Math.min(.24,q.a*.34),uScena:foto('')});
 gl.bindBuffer(gl.ARRAY_BUFFER,s.b);gl.enableVertexAttribArray(0);gl.disableVertexAttribArray(1);gl.disableVertexAttribArray(2);gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0);gl.enable(gl.DEPTH_TEST);gl.drawArrays(gl.TRIANGLES,0,s.n);gl.disable(gl.DEPTH_TEST)});
/* 4. mazzetta di campioni a ventaglio */
(()=>{const z=$('#mazzo');if(!z)return;const k=$$('.camp',z),t=$$('.camp-t'),N=k.length;let at=0,pos=0,giu=0,x0=0,p0=0,mosso=0;const vai=i=>{at=i;t.forEach((e,j)=>e.classList.toggle('si',j===at));k.forEach((e,j)=>e.setAttribute('aria-pressed',String(j===at)));$('#mazzo-n').textContent=`${at+1} di ${N}`};
 z.addEventListener('pointerdown',e=>{giu=1;x0=e.clientX;p0=pos;mosso=0});addEventListener('pointermove',e=>{if(!giu)return;const d=e.clientX-x0;if(Math.abs(d)>6)mosso=1;if(mosso){pos=p0-d/90;vai(((Math.round(pos)%N)+N)%N)}});['pointerup','pointercancel'].forEach(n=>addEventListener(n,()=>giu=0));
 k.forEach((e,j)=>e.addEventListener('click',()=>{if(!mosso)vai(j)}));z.addEventListener("dragstart",e=>e.preventDefault());$('#m-pre').onclick=()=>vai((at+N-1)%N);$('#m-suc').onclick=()=>vai((at+1)%N);vai(0);
 const pr=W._giro;W._giro=(tm,dt)=>{pr&&pr(tm,dt);if(!z._v)return;if(!giu||!mosso)pos+=(((at-pos+N/2)%N+N)%N-N/2)*(1-Math.pow(.002,dt));const ap=liscio(.25,.85,+(z.style.getPropertyValue('--p')||0)),vv=clamp(M.vx*.05,-6,6);k.forEach((e,j)=>{const d=((j-pos+N/2)%N+N)%N-N/2,m=Math.abs(d),s=Math.sign(d)*Math.min(1,m)*3;e.style.opacity=clamp((N/2-m)*3).toFixed(2);e.style.transform=`rotate(${((d*13+s)*ap).toFixed(2)}deg) rotateY(${(clamp(d*-9,-32,32)+vv+(M.x-.5)*14).toFixed(2)}deg) translate3d(0,${(-26*Math.max(0,1-Math.abs(d))*ap).toFixed(1)}px,${(-Math.abs(d)*6).toFixed(1)}px)`;e.style.zIndex=String(50-Math.round(Math.abs(d)*4))})}})();
/* 5. la stoffa si arrotola e scopre il passo successivo */
const FS_ROT=TESTA+`in vec2 v;uniform sampler2D uA,uB;uniform vec2 uCa,uCb;uniform float uK,uH;uniform vec3 uCol,uOro;uniform vec2 uL;
vec3 f(sampler2D t,vec2 u,vec2 c,float z){return pow(texture(t,clamp((u-.5)*c/z+.5,.002,.998)).rgb,vec3(2.2));}
void main(){float r=.028+.045*uK,y=mix(-.06,1.12,uK),d=(v.y-y)/r;vec3 c;float lu=1.-.35*distance(v,uL);
 if(d>1.){float on=sin(v.x*26.+v.y*3.)*.006*(1.-uK);c=f(uA,v+vec2(0.,on),uCa,1.04);c*=lu*(1.+on*14.);c*=mix(.55,1.,smoothstep(1.,2.4,d));}
 else if(d>-1.){float a=asin(clamp(d,-1.,1.));vec3 N=vec3(0.,d,cos(a));vec3 L=normalize(vec3(uL.x-v.x,.6,.9));float l=max(dot(N,L),0.);float tr=sin(v.x*900.*1.)*.03;vec3 retro=mix(uCol,f(uA,vec2(v.x,y+a*r*1.2),uCa,1.04),.22);c=retro*(.16+.95*l+tr)+uOro*pow(l,26.)*.5;float g=fract((a+uK*22.)*1.2);c*=1.-.25*smoothstep(.06,.0,abs(g-.5));c*=smoothstep(1.,.86,abs(d))*.4+.6;}
 else{c=f(uB,v,uCb,1.16-.12*uK);float s=smoothstep(-1.,-6.5,d);c*=mix(.28,1.,s)*lu;}
 o=vec4(pow(c,vec3(.4545))+(hh(gl_FragCoord.xy)-.5)/255.,1.);}`;
palco('#p-passi',()=>({P:prog(QUAD,FS_ROT),i:['d1','d2','d3','dopo'].map(k=>k==='dopo'?im(k):foto(IMG[k]||IMG.dopo)),k:0}),(q,s)=>{const n=s.i.length-1,b=clamp(q.p*1.02)*n,i=Math.min(n-1,Math.floor(b)),f=liscio(.3,.92,b-i),A=s.i[i],B=s.i[i+1];if(!A.ok||!B.ok)return false;const cp=t=>q.a>t.a?[1,t.a/q.a]:[q.a/t.a,1];
 quad(s.P,{uA:A,uB:B,uCa:cp(A),uCb:cp(B),uK:f,uH:q.h,uCol:S.c,uOro:S.oro,uL:[q.mx,1-q.my]})});
/* 6. telaio: la foto e' tesa come stoffa, il dito la preme */
const mac={k:'d1',onde:[]};
$$('[data-mac]').forEach(b=>b.addEventListener('click',()=>{mac.k=b.dataset.mac;$$('[data-mac]').forEach(e=>e.setAttribute('aria-pressed',String(e===b)));mac.col=1}));
palco('#p-telaio',s=>{const a=s.c.clientWidth/s.c.clientHeight,t=new Telo(44,54);t.posa((x,y)=>[(x*2-1)*a*.97,1-.03-y*1.94,0]);for(let k=0;k<t.n;k++){const i=k%44,j=(k/44)|0;if(!i||!j||i===43||j===53)t.m[k]=0}return{t,a}},(q,s)=>{const f=foto(IMG[mac.k]||IMG.dopo);if(!f.ok)return false;const a=q.a,T=s.t,fx=(q.mx*2-1)*a,fy=1-q.my*2,colpo=mac.col?(mac.col=0,.09):0;
 if(T.passo(q.dt,a*1.94/43*.995,1.94/53*.995,(k,i,p,o)=>{const x=p[i]-fx,y=p[i+1]-fy,d=x*x+y*y;p[i+2]-=p[i+2]*.012;if(d<.16){const g=1-d/.16;p[i+2]-=.0045*g*g}if(colpo){p[i+2]+=colpo*Math.sin((k%44)/43*3.14)*Math.sin(((k/44)|0)/53*3.14)}p[i+2]+=Math.sin(q.t*2.+p[i]*5.+p[i+1]*4.)*.00016},()=>{},2))T.manda();
 const cop=a>f.a?[1,f.a/a]:[a/f.a,1];T.disegna(prT(),{uCol:S.c,uCol2:S.c2,uOro:S.oro,uLuce:[fx,fy+.2,.75],uAsp:a,uAmp:0,uTras:0,uStampa:1,uOrlo:0,uFili:[a*260,520],uCop:[cop[0]*.94,cop[1]*.94,.5,.5],uScena:f})});
/* 7. stendardo con il nome del paese ricamato */
const FS_RIC=TESTA+LUCE_SETA+`uniform sampler2D uTx;uniform vec2 uPx;void main(){vec3 N=normalize(vN);float h=texture(uTx,vU).r,hx=texture(uTx,vU+vec2(uPx.x,0.)).r-texture(uTx,vU-vec2(uPx.x,0.)).r,hy=texture(uTx,vU+vec2(0.,uPx.y)).r-texture(uTx,vU-vec2(0.,uPx.y)).r;
 float ft=sin((vU.x*uFili.x*.33+vU.y*uFili.y*.2)*6.283);vec3 Nr=normalize(N+vec3(-hx*.9+ft*.13*h,-hy*.9,0.));float om=texture(uTx,vU+vec2(-.004,.012)).r;vec3 c=seta(Nr,mix(uCol*(1.-.45*om*(1.-h)),uOro,h),0.);c+=uOro*h*(.12+.1*ft);
 o=vec4(pow(max(c,0.),vec3(.4545)),1.);}`;
palco('#p-zona',s=>{const c=D.createElement('canvas'),x=c.getContext('2d'),a=s.c.clientWidth/s.c.clientHeight,nome=s.c.dataset.testo,H=1.62,W1=a*1.86;c.width=1536;c.height=Math.round(1536*H/W1);const ff=getComputedStyle($('h2')).fontFamily,pv=getComputedStyle($('h2')).fontWeight;const par=nome.split(' ');let righe=[nome];if(a<1.2&&par.length>1){righe=[];let r='';for(const p of par){if((r+' '+p).trim().length>11&&r){righe.push(r);r=p}else r=(r+' '+p).trim()}righe.push(r)}
 let fs=700;const mis=()=>{x.font=`${Math.min(500,+pv+100||400)} ${fs}px ${ff}`;return Math.max(...righe.map(r=>x.measureText(r).width))};while((mis()>c.width*.84||fs*righe.length*1.02>c.height*.66)&&fs>40)fs*=.94;const dis=()=>{x.fillStyle='#000';x.fillRect(0,0,c.width,c.height);x.fillStyle='#fff';x.textAlign='center';x.textBaseline='middle';mis();x.filter='blur(1.2px)';righe.forEach((r,i)=>x.fillText(r,c.width/2,c.height*.5+(i-(righe.length-1)/2)*fs*1.02));x.filter='none';x.strokeStyle='#fff';x.lineWidth=5;x.setLineDash([22,13]);x.strokeRect(56,56,c.width-112,c.height-112)};dis();const tx=vuota(0,0,0);carica(tx,c);
 const n=Math.max(4,Math.round(a*4)),t=new Tenda(n*9+1,20,n,W1*1.05,H,.8);t.metti(-W1/2,W1/2);return{t,tx,W1,P:prog(VS_SETA,FS_RIC),px:[2/c.width,2/c.height]}},(q,s)=>{const w=s.W1/2*(.99-.05*Math.abs(q.q-.5));s.t.muovi(-w,w,q,3.4);bastone(q,.885,.022);const t=s.t;
 t.t.disegna(s.P,{uCol:S.c,uCol2:S.c2,uOro:S.oro,uLuce:[(q.mx*2-1)*q.a*1.1,1-q.my*2+.3,.9],uAsp:q.a,uAmp:Math.max(t.A,.03),uTras:0,uStampa:0,uOrlo:0,uFili:[t.W*200,t.H*200],uTx:s.tx,uPx:s.px,uScena:foto('')});t.anelli(q,.06)});
/* 8. si chiude il sipario */
palco('#p-fine',s=>{const a=s.c.clientWidth/s.c.clientHeight,n=Math.max(4,Math.round(a*7.5));const d=[0,1].map(()=>new Tenda(n*8+1,20,n,a*1.95,2.62,1.1));d[0].metti(-a*1.05,-a*.8);d[1].metti(a*.8,a*1.05);return{d,im:im('dopo'),z:im('prof')}},(q,s)=>{if(!s.im.ok)return false;const a=q.a,k=liscio(.02,.78,q.p),x=a*mix(.82,-.1,k);
 if(k<.995)scena({a:s.im,z:s.z,asp:a,zoom:1.25-.18*k,sp:sotto(q),luce:mix(1.05,.55,k),ombra:[.5-x/a*.5,.5+x/a*.5,.16,1]});s.d[0].muovi(-a*1.04,-x,q);s.d[1].muovi(x,a*1.04,q);for(const t of s.d)t.dis(q,{uScena:s.im,uTras:.4*(1-k)+.06})});
/* parole che si srotolano, filo della cucitura, messaggio */
$$('.frase').forEach(f=>{const p=f.textContent.trim().split(/\s+/);f.setAttribute('aria-label',f.textContent.trim());f.innerHTML='';p.forEach((w,i)=>{const s=D.createElement('span');s.setAttribute('aria-hidden','true');s.style.setProperty('--i',(i/p.length).toFixed(3));s.textContent=w;f.append(s,' ')})});
const form=$('#ordito');if(form){messaggio(form,$('#biglietto'),$$('[data-base]'),radice.dataset.nome);form.addEventListener('composto',e=>{for(const k in e.detail){const o=$(`[data-voce=${k}]`);if(o&&o.textContent!==e.detail[k].toLowerCase()){o.textContent=e.detail[k].toLowerCase();o.classList.remove('nuova');void o.offsetWidth;o.classList.add('nuova')}}})}
$$('details').forEach(d=>d.addEventListener('toggle',()=>d.open&&$$('details[name='+d.getAttribute('name')+']').forEach(e=>{if(e!==d)e.open=false})));
addEventListener('scroll',()=>radice.classList.toggle('giu',scrollY>innerHeight*.7),{passive:true});
