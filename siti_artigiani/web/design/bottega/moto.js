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
/* ---------- insegne in rilievo: dal testo a una mappa di altezza vera (distanza dal bordo), poi luce e ombra calcolate sul rilievo ---------- */
function distanza(m,w,h){const INF=1e9,n=Math.max(w,h),f=new Float32Array(n),v=new Int16Array(n),z=new Float32Array(n+1),g=new Float32Array(w*h);for(let i=0;i<w*h;i++)g[i]=m[i]>.5?INF:0;
 const u=(o,p,l)=>{for(let q=0;q<l;q++)f[q]=g[o+q*p];let k=0;v[0]=0;z[0]=-INF;z[1]=INF;for(let q=1;q<l;q++){let s;do{const r=v[k];s=(f[q]-f[r]+q*q-r*r)/(2*q-2*r)}while(s<=z[k]&&--k>-1);k++;v[k]=q;z[k]=s;z[k+1]=INF}k=0;for(let q=0;q<l;q++){while(z[k+1]<q)k++;const r=v[k];g[o+q*p]=(q-r)*(q-r)+f[r]}};
 for(let x=0;x<w;x++)u(x,w,h);for(let y=0;y<h;y++)u(y*w,1,w);for(let i=0;i<w*h;i++)g[i]=Math.sqrt(g[i]);return g}
const famiglia=()=>getComputedStyle($('h2')).fontFamily,peso=()=>getComputedStyle($('h2')).fontWeight;
function righeDi(x,t,max,al){const P=t.split(/\s+/),R=[];let r='';for(const p of P){const q=(r+' '+p).trim();if(r&&x.measureText(q).width>max){R.push(r);r=p}else r=q}R.push(r);return R}
/* testo -> altezza; o.asp = larghezza/altezza della tavola */
function mappa(testo,o){const w=o.w||(innerWidth<700?860:1180),h=Math.round(w/o.asp),c=D.createElement('canvas');c.width=w;c.height=h;const x=c.getContext('2d',{willReadFrequently:true});x.fillStyle='#000';x.fillRect(0,0,w,h);x.fillStyle=x.strokeStyle='#fff';
 const m=o.mar??.09,mx=w*(1-2*m),my=h*(1-2*(o.marv??.16));let f=Math.min(h*.5,w*.3),R;for(;f>18;f*=.95){x.font=`${peso()} ${f}px ${famiglia()}`;R=righeDi(x,testo,mx,0);if(R.length*f*(o.int||1.02)<my&&R.every(r=>x.measureText(r).width<=mx)&&R.length<=(o.max||9))break}
 x.textAlign='center';x.textBaseline='alphabetic';const mt=x.measureText('H'),ch=mt.actualBoundingBoxAscent;R.forEach((r,i)=>x.fillText(r,w/2,h/2+ch/2+(i-(R.length-1)/2)*f*(o.int||1.02)));
 const T=x.getImageData(0,0,w,h).data,m1=new Float32Array(w*h);for(let i=0;i<w*h;i++)m1[i]=T[i*4]/255;const d=distanza(m1,w,h);
 x.fillStyle='#000';x.fillRect(0,0,w,h);if(o.bordo!==0){const e=w*(o.bi||.022),s=w*.011;x.lineWidth=s;x.beginPath();x.roundRect(e,e,w-2*e,h-2*e,w*.02);x.stroke();if(o.bordo===2){x.lineWidth=s*.35;x.beginPath();x.roundRect(e*1.75,e*1.75,w-3.5*e,h-3.5*e,w*.014);x.stroke()}}
 const T2=x.getImageData(0,0,w,h).data,m2=new Float32Array(w*h);for(let i=0;i<w*h;i++)m2[i]=T2[i*4]/255;const d2=distanza(m2,w,h);const bev=w*(o.bev||.0085),out=new ImageData(w,h);for(let i=0;i<w*h;i++){const a=clamp((d[i]-.5+m1[i]*.5)/bev),b=clamp((d2[i]-.5+m2[i]*.5)/(w*.005));const A=Math.sqrt(1-(1-a)*(1-a)),B=Math.sqrt(1-(1-b)*(1-b))*.55;out.data[i*4]=Math.max(A,B)*255;out.data[i*4+1]=A*255;out.data[i*4+2]=Math.max(m1[i],m2[i])*255;out.data[i*4+3]=255}
 x.putImageData(out,0,0);const t=vuota(0,0,0);carica(t,c);return t}
const VS_TAV=`#version 300 es
in vec2 p;uniform float uAsp,uMezzo,uAlt,uZeta;uniform vec3 uRot,uOff,uLuce;out vec2 v;out vec3 vV,vL,vN;
mat3 R(vec3 r){vec3 c=cos(r),s=sin(r);return mat3(c.y,0.,-s.y,0.,1.,0.,s.y,0.,c.y)*mat3(1.,0.,0.,0.,c.x,s.x,0.,-s.x,c.x)*mat3(c.z,s.z,0.,-s.z,c.z,0.,0.,0.,1.);}
void main(){v=p;mat3 M=R(uRot);vec3 l=vec3((p.x*2.-1.)*uMezzo,(p.y-1.)*uAlt,uZeta),P=M*l+uOff;vV=(vec3(0.,0.,2.7)-P)*M;vL=(uLuce-P)*M;vN=M*vec3(0.,0.,1.);float w=(2.7-P.z)/2.7;gl_Position=vec4(P.x/uAsp,P.y,-P.z*.3*w,w);}`;
const LEGNO=`vec3 legno(vec2 q,vec3 base,out float rug){vec2 p=q*vec2(1.3,7.);float asse=floor(q.y*2.4);p.x+=asse*7.3;float n=fbm(p*vec2(1.,1.)+vec2(0.,asse*3.));float an=sin((p.y*1.6+n*5.5)*3.4)*.5+.5;float fi=rum(vec2(q.x*9.+asse*9.,q.y*230.)),fi2=rum(vec2(q.x*34.,q.y*620.));float por=smoothstep(.72,.95,rum(vec2(q.x*26.,q.y*300.)));
 rug=an*.35+fi*.5+fi2*.15;vec3 c=mix(base*.52,base*1.34,.25+.5*an*(.4+.6*n)+.28*fi);c*=1.-.45*por;c*=mix(.86,1.1,hh(vec2(asse,3.)));float g=abs(fract(q.y*2.4)-.5)*2.;c*=1.-.75*smoothstep(.985,1.,g);return c;}
`;
const FS_TAV=TESTA+LEGNO+`in vec2 v;in vec3 vV,vL,vN;uniform sampler2D uH;uniform vec3 uBase,uOro;uniform float uMezzo,uAlt,uProf,uMat,uLuceF,uT,uAcceso,uAlfa;uniform vec2 uPx;
float bordo(vec2 q){vec2 s=vec2(uMezzo,uAlt*.5),c=(q-.5)*2.*s;float r=.045;vec2 d=abs(c)-s+r;return length(max(d,0.))-r+min(max(d.x,d.y),0.);}
float H(vec2 u){return texture(uH,u).r;}
vec3 amb(vec3 r){float h=r.y*.5+.5;vec3 c=mix(vec3(.16,.09,.05),vec3(.95,.84,.66),smoothstep(.25,.95,h));c+=vec3(1.,.93,.8)*smoothstep(.93,.99,sin(r.x*4.2+r.y*3.)*.5+.5)*.9;c*=.55+.45*smoothstep(-.1,.25,abs(r.x*.8+r.y*.4));return c;}
void main(){float b=bordo(v);if(b>0.)discard;vec3 V=normalize(vV);vec2 k=vec2(1./(2.*uMezzo),1./uAlt);vec2 u=v;float inc=uMat==2.?1.:0.;
 vec2 st=-V.xy/max(V.z,.25)*uProf*k;float hr=1.;float z0=0.,z1=1.;for(int i=0;i<=20;i++){float z=float(i)/20.;float t=H(v+st*(z-(1.-inc)));if(inc>.5)t=1.-t;if(t>=1.-z){z1=z;break;}z0=z;}for(int i=0;i<5;i++){float z=(z0+z1)*.5;float t=H(v+st*(z-(1.-inc)));if(inc>.5)t=1.-t;if(t>=1.-z)z1=z;else z0=z;}u=v+st*(z1-(1.-inc));hr=1.-z1;
 vec4 t=texture(uH,u);float h=t.r;float e=2.;float hx=H(u+vec2(uPx.x*e,0.))-H(u-vec2(uPx.x*e,0.)),hy=H(u+vec2(0.,uPx.y*e))-H(u-vec2(0.,uPx.y*e));if(inc>.5){hx=-hx;hy=-hy;}
 vec3 N=normalize(vec3(-hx*uProf/(2.*e*uPx.x*2.*uMezzo),-hy*uProf/(2.*e*uPx.y*uAlt),1.));
 float lontano=length(vL);vec3 L=vL/lontano;float base=inc>.5?1.-h:h;float om=1.;vec2 ls=L.xy/max(L.z,.18)*uProf*k;for(int i=1;i<=12;i++){float z=float(i)/12.*(1.-base)*1.;float q=H(u+ls*z);if(inc>.5)q=1.-q;om=min(om,1.-smoothstep(.02,.2,q-(base+z)));}
 float met=smoothstep(.04,.2,t.b);float rug;vec2 lq=vec2((v.x-.5)*2.*uMezzo,(v.y-.5)*uAlt);vec3 c;float at=1.15/(1.+lontano*lontano*.32)*uLuceF;vec3 Hv=normalize(L+V);
 if(uMat<.5||uMat>1.5){vec3 w=legno(lq*1.35+vec2(uBase.r*9.,0.),uBase,rug);vec3 Nw=normalize(N+vec3(0.,(rug-.5)*.22,0.));float d=max(dot(Nw,L),0.);float s=pow(max(dot(Nw,Hv),0.),42.)*.3+pow(max(dot(Nw,Hv),0.),9.)*.05;c=w*(.13+1.05*d*om*at)+vec3(1.,.9,.74)*s*om*at;c*=.9+.1*smoothstep(0.,-.05,b);}
 else{vec3 w=uBase*(.92+.08*rum(lq*40.));float d=max(dot(N,L),0.);vec3 r=reflect(-V,N);c=w*(.34+.95*d*om*at)+vec3(1.)*pow(max(dot(N,Hv),0.),120.)*.9*at*om+amb(r)*.07;float sc=smoothstep(.55,.62,rum(lq*7.+3.)*smoothstep(-.07,-.0,b));c=mix(c,vec3(.12,.045,.02)*(.4+d),sc*.85);}
 {float gr=rum(vec2(u.x*900.,u.y*36.))-.5;vec3 Nm=normalize(N+vec3(gr*.05,gr*.02,0.));vec3 r=reflect(-V,Nm);float d=max(dot(Nm,L),0.);vec3 o2=uOro*(.12+.62*d*om*at)+uOro*amb(r)*(.62*uLuceF+.12)+(uOro*.6+.4)*pow(max(dot(Nm,Hv),0.),46.)*1.25*om*at;
  if(uMat>.5&&uMat<1.5)o2=mix(uOro*(.3+.8*d*om*at)+pow(max(dot(N,Hv),0.),90.)*.7*at,o2,0.);if(inc>.5)o2*=.55+.45*(1.-h)+.2;c=mix(c,o2,met);}
 if(uMat<.5&&uAcceso<0.){vec2 s=vec2(uMezzo,uAlt*.5);vec2 q=abs((v-.5)*2.*s)-s+.1;float r=length(q);if(r<.023){vec2 e2=q/.023;vec3 n=normalize(vec3(e2*.8*sign(v-.5),.75));float sl=smoothstep(.16,.1,abs(e2.x+e2.y*.6));c=uOro*(.18+.9*max(dot(n,L),0.)*at)+pow(max(dot(n,Hv),0.),20.)*.6*at;c*=1.-.75*sl;}}
 if(uAcceso>=0.){vec2 s=vec2(uMezzo,uAlt*.5)-.05,q=(v-.5)*2.*s*(s+.05)/s;float per;vec2 a=abs(q);bool or=a.y/s.y>a.x/s.x*1.&&a.y>s.y-.1;float pas=.105;vec2 g;float id;if(s.y-a.y<s.x-a.x){float nx=floor(s.x*2./pas);float sx=s.x*2./nx;id=floor((q.x+s.x)/sx);g=vec2((fract((q.x+s.x)/sx)-.5)*sx,a.y-s.y);id=q.y>0.?id:900.-id;}else{float ny=floor(s.y*2./pas);float sy=s.y*2./ny;id=300.+floor((q.y+s.y)/sy);g=vec2(a.x-s.x,(fract((q.y+s.y)/sy)-.5)*sy);id=q.x>0.?-id:id;}
  float r=length(g);float on=uAcceso*step(hh(vec2(id,1.)),uAcceso*1.01)*(.55+.45*step(.34,fract(id/3.-uT*1.1)));vec3 cal=vec3(1.,.72,.34);float gl=uAcceso*(.72+.1*sin(uT*3.));c+=cal*c*2.2*gl*exp(-r*18.)+cal*gl*.1*exp(-r*24.);if(r<.024){float z=sqrt(1.-r*r/.000576);vec3 n=normalize(vec3(g/.024,z));c=mix(vec3(.24,.19,.14)*(.3+max(dot(n,L),0.))+pow(max(dot(n,Hv),0.),30.)*.5,mix(cal,vec3(1.,.97,.86),z)*1.7,on);}}
 float al=smoothstep(0.,-.006,b)*uAlfa;c=1.-exp(-c*1.25);o=vec4(pow(c,vec3(.4545))*al,al);}`;
const FS_COSTA=TESTA+`in vec2 v;in vec3 vV,vL,vN;uniform vec3 uBase;uniform float uMezzo,uAlt,uAlfa,uSfuma;void main(){vec2 s=vec2(uMezzo,uAlt*.5),c=(v-.5)*2.*s;float r=.045;vec2 d=abs(c)-s+r+uSfuma;float b=length(max(d,0.))-r+min(max(d.x,d.y),0.);float a=uSfuma>0.?smoothstep(uSfuma,-uSfuma*.6,b)*uAlfa:step(b,0.)*uAlfa;o=vec4(uBase*a,a);}`;
const FS_CATENA=TESTA+`in vec2 v;uniform float uL,uLx;uniform vec3 uOro;void main(){float y=v.y*uL;float i=floor(y),f=fract(y);vec2 q=vec2(v.x*2.-1.,(f*2.-1.));bool alt=mod(i,2.)<.5;float d;vec3 n;if(alt){vec2 e=vec2(q.x*.95,max(abs(q.y)-.52,0.)*2.);d=abs(length(e)-.62)/.3;n=normalize(vec3(e*sign(length(e)-.62)*d,sqrt(max(0.,1.-d*d))));}else{d=abs(q.x)/.3;if(abs(q.y)>1.)d=2.;n=normalize(vec3(q.x/.3,0.,sqrt(max(0.,1.-d*d))));}
 vec2 q2=vec2(q.x,abs(q.y)-1.);if(!alt){}if(d>1.)discard;vec3 L=normalize(vec3(uLx-.5,.7,.8));float l=max(dot(n,L),0.);vec3 c=uOro*(.1+.75*l)+vec3(1.,.9,.7)*pow(l,16.)*.8;float a=smoothstep(1.,.75,d);o=vec4(pow(c,vec3(.4545))*a,a);}`;
let PV,PC,PK,S={};const tinte=()=>S={base:col('--insegna'),oro:col('--oro'),smalto:col('--smalto'),sm2:col('--smalto2'),leg:col('--legno')};tinte();
const luce=(q,z=1)=>[(q.mx*2-1)*q.a*1.15,1.25-q.my*2.1,z];
function tavola(q,o){PV=PV||prog(VS_TAV,FS_TAV);PC=PC||prog(VS_TAV,FS_COSTA);const G={uAsp:q.a,uMezzo:o.mezzo,uAlt:o.alt,uRot:o.rot||[0,0,0],uOff:o.off,uLuce:o.luce||luce(q),uZeta:0,uAlfa:1};gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
 if(o.ombra!==0)quad(PC,{...G,uOff:[o.off[0]-(q.mx-.5)*.16,o.off[1]-.09,o.off[2]-.12],uBase:[0,0,0],uAlfa:o.ombra||.55,uSfuma:.09});
 const e=(o.base||S.base).map(x=>Math.pow(x*.32,.4545));for(let i=5;i>0;i--)quad(PC,{...G,uZeta:-i*.011,uBase:e.map(x=>x*(.62+.08*i)),uSfuma:0});
 quad(PV,{...G,uH:o.t,uPx:[1/o.t.w,1/o.t.h],uBase:o.base||S.base,uOro:o.oro||S.oro,uProf:o.prof||.036,uMat:o.mat||0,uLuceF:o.forza??1,uT:q.t,uAcceso:o.acceso??-1});gl.disable(gl.BLEND)}
function catena(q,x,y0,y1,z=0){PK=PK||prog(QUAD,FS_CATENA);const k=2.7/(2.7-z),r=.02;gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);quad(PK,{uL:Math.max(2,Math.round((y1-y0)/.052)),uLx:q.mx,uOro:S.oro},[x*k/q.a-r/q.a,y0*k,x*k/q.a+r/q.a,y1]);gl.disable(gl.BLEND)}
/* pendolo smorzato: scorrimento e dito lo fanno oscillare */
const pendolo=(k=26,s=1.5)=>({x:0,v:0,z:0,vz:0,ult:scrollY,passo(dt){const dy=scrollY-this.ult;this.ult=scrollY;const f=Math.abs(dy)>400?0:dy;this.v+=(-k*this.x-s*this.v)*dt+f*.0032;this.vz+=(-k*.8*this.z-s*this.vz)*dt+clamp(M.vx,-60,60)*.0011;this.x=clamp(this.x+this.v*dt,-.9,.9);this.z=clamp(this.z+this.vz*dt,-.16,.16);if(!fermo){this.v+=Math.sin(tt*1.1)*.0016;this.vz+=Math.sin(tt*.8+1)*.0009}}});
const sotto=(q,x=1)=>[(q.mx-.5)*.035*x,(q.my-.5)*-.03*x];
const pronto=D.fonts?Promise.all([D.fonts.ready,D.fonts.load(`${peso()} 40px ${famiglia()}`).catch(()=>{})]):Promise.resolve();
const conFont=(s,f)=>{const o={};pronto.then(()=>setTimeout(()=>{if(gl)Object.assign(o,f())},0));return o};
const TIT=radice.dataset.nome;
/* il legno disegnato una volta sola veste cassetti, cornici e metro */
if(gl)(()=>{const c=D.createElement('canvas'),P=prog(QUAD,TESTA+LEGNO+`in vec2 v;uniform vec3 uB;void main(){float r;vec3 c=legno(v*vec2(2.2,1.65),uB,r);c*=.62+.38*r+.1*v.y;o=vec4(pow(c,vec3(.4545)),1.);}`);c.width=720;c.height=540;tela.width=720;tela.height=540;[['--tex',S.leg],['--tex2',S.base]].forEach(([n,b])=>{gl.viewport(0,0,720,540);gl.disable(gl.SCISSOR_TEST);quad(P,{uB:b});c.getContext('2d').drawImage(tela,0,0);const u=c.toDataURL('image/jpeg',.78);D.body.style.setProperty(n,`url(${u})`)})})();
/* 1. insegna appesa davanti alla stanza finita */
palco('#p-insegna',s=>{const a=s.c.clientWidth/s.c.clientHeight,mezzo=a>1?Math.min(a*.45,.86):Math.min(a*.86,1.02),lungo=TIT.length>26,alt=mezzo*2*(lungo?.56:.47);return conFont(s,()=>({mezzo,alt,t:mappa(TIT,{asp:mezzo*2/alt,bordo:2,max:lungo?4:3,mar:.13,marv:.2,bev:.0105}),pe:pendolo(),im:im('dopo'),z:im('prof'),t0:null}))},(q,s)=>{if(!s.t||!s.im.ok)return false;if(s.t0===null){s.t0=q.t;s.pe.x=fermo?0:-.75;s.pe.v=0}s.pe.passo(q.dt);const p=q.p,ar=fermo?1:liscio(0,1.1,q.t-s.t0),y=(q.a>1?.6:innerHeight<700?.8:.62)+(1-ar)*1.6+p*.55,rx=s.pe.x-p*1.15;
 scena({a:s.im,z:s.z,asp:q.a,zoom:1.06+p*.4,sp:sotto(q),luce:mix(.95,1.25,p)});const z=p*.9,cx=q.a>1?q.a*.47*(1-liscio(0,.7,p)):0;for(const k of[-1,1])catena(q,cx+k*s.mezzo*.74+s.pe.z*.4,y-.03,1.25,z*.0);tavola(q,{t:s.t,mezzo:s.mezzo,alt:s.alt,rot:[rx,(q.mx-.5)*.22,s.pe.z],off:[cx,y,z*.35],luce:luce(q,.85),ombra:.6})});
/* 2. insegna a prismi: ogni listello gira e porta il dopo al posto del prima */
const VS_PRI=`#version 300 es
in vec2 p;uniform float uAsp,uN,uF,uG,uY0,uY1;uniform vec3 uLuce;out vec2 v;out vec2 vI;flat out float vFa,vI2;out vec3 vN,vP;
void main(){float n=float(gl_InstanceID/3),f=float(gl_InstanceID%3);float w=2.*uAsp/uN,xc=-uAsp+(n+.5)*w,R=w*.5/1.7320508*1.;float t=clamp((uG*(uN+5.)-n)/5.,0.,1.);t=t*t*(3.-2.*t);float a=(f-t)*2.0943951;vec2 l=vec2((p.x-.5)*w*.985,R);vec2 r=vec2(l.x*cos(a)+l.y*sin(a),-l.x*sin(a)+l.y*cos(a));vec3 P=vec3(xc+r.x,mix(uY0,uY1,p.y),r.y-R);vP=P;vN=vec3(sin(a),0.,cos(a));vFa=f;v=vec2((n+p.x)/uN,p.y);vI=p;float z=(2.7-P.z)/2.7;gl_Position=vec4(P.x/uAsp,P.y,-P.z*.5*z,z);}`;
const FS_PRI=TESTA+LEGNO+`in vec2 v,vI;flat in float vFa;in vec3 vN,vP;uniform sampler2D uA,uB;uniform vec2 uCo;uniform vec3 uLuce,uBase;void main(){vec3 N=normalize(vN);vec2 u=(v-.5)*uCo+.5;vec3 c;float r;if(vFa<.5)c=pow(texture(uA,u).rgb,vec3(2.2));else if(vFa<1.5)c=pow(texture(uB,u).rgb,vec3(2.2));else c=legno(v*vec2(4.,1.),uBase,r);
 vec3 L=normalize(uLuce-vP),V=normalize(vec3(0.,0.,2.7)-vP);float d=max(dot(N,L),0.);float s=pow(max(dot(N,normalize(L+V)),0.),50.);c=c*mix(.12,1.08,smoothstep(.0,.95,N.z))*(.72+.42*d)+vec3(1.,.93,.8)*s*.2*(1.-smoothstep(.98,1.,N.z));float e=min(vI.x,1.-vI.x);c*=.55+.45*smoothstep(0.,.03,e);o=vec4(pow(c,vec3(.4545)),1.);}`;
const tiro={v:0,m:.5,tocc:0};
(()=>{const r=$('#tiro'),z=$('#pri-zona');if(!z)return;let giu=0;const da=e=>{const b=z.getBoundingClientRect();tiro.m=clamp((e.clientX-b.left)/b.width*1.16-.08);r.value=Math.round(tiro.m*100);tiro.tocc=1};r.addEventListener('input',()=>{tiro.m=r.value/100;tiro.tocc=1});
 let x0=0,m0=0;z.addEventListener('pointerdown',e=>{giu=1;x0=e.clientX;m0=tiro.m;if(e.pointerType==='mouse')da(e);try{z.setPointerCapture(e.pointerId)}catch(_){}});z.addEventListener('pointermove',e=>{if(!giu)return;tiro.m=e.pointerType==='mouse'?tiro.m:clamp(m0+(e.clientX-x0)/z.clientWidth*1.1);if(e.pointerType==='mouse')da(e);r.value=tiro.m*100;tiro.tocc=1});['pointerup','pointercancel'].forEach(n=>z.addEventListener(n,()=>giu=0));$$('[data-tira]').forEach(b=>b.addEventListener('click',()=>{tiro.m=+b.dataset.tira;tiro.tocc=1;r.value=tiro.m*100}))})();
const vista=$$('[data-tira]');
palco('#p-prismi',()=>({P:prog(VS_PRI,FS_PRI),p:im('prima'),d:im('dopo')}),(q,s)=>{if(!s.p.ok||!s.d.ok)return false;if(!tiro.tocc)tiro.m=liscio(.36,.6,q.q)*.52+.04*Math.sin(q.t*.7);tiro.v+=(tiro.m-tiro.v)*(1-Math.pow(.01,q.dt));if(fermo)tiro.v=tiro.m;const n=q.a>1?18:10,A=s.p.a,c=q.a>A?[.96,A/q.a*.96]:[q.a/A*.96,.96];quad(prog0,{uR0:0},[0,0,0,0]);
 usa(s.P,{uAsp:q.a,uN:n,uG:tiro.v,uY0:-1,uY1:1,uLuce:luce(q,1.1),uA:s.p,uB:s.d,uCo:c,uBase:S.leg});gl.enable(gl.DEPTH_TEST);gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,4,n*3);gl.disable(gl.DEPTH_TEST);vista.forEach(b=>b.setAttribute('aria-pressed',String(Math.abs(+b.dataset.tira-tiro.m)<.25)))});
const prog0=gl&&prog(QUAD,TESTA+'in vec2 v;void main(){o=vec4(0.);}');
/* 3. frasi incise nel legno: la luce radente corre nel solco */
$$('.incisa canvas').forEach((c,i)=>palco('#'+c.id,s=>{const a=c.clientWidth/c.clientHeight,mezzo=a>1?a*.8:a*.95,alt=a>1?1.7:1.86;return conFont(s,()=>({mezzo,alt,t:mappa(c.dataset.testo,{asp:mezzo*2/alt,bordo:0,mar:.07,marv:.1,int:1.06,bev:.0075})}))},(q,s)=>{if(!s.t)return false;const k=q.q-.5;tavola(q,{t:s.t,mezzo:s.mezzo,alt:s.alt,rot:[k*-.75,(i%2?-1:1)*k*.7+(q.mx-.5)*.16,(i%2?1:-1)*k*.07],off:[0,s.alt/2,-.08],mat:2,base:i%2?S.base:S.leg,oro:i%2?S.oro:[.035,.016,.007],luce:[(-k*2.6+(q.mx-.5)*1.2)*Math.max(1,q.a),.75-q.my*1.1,.62],prof:.03,forza:1.1,ombra:.4})}));
/* 6. lanterna: la foto resta al buio finche' il dito non porta la luce */
const mac={k:'d1',da:null,f:1};
$$('[data-mac]').forEach(b=>b.addEventListener('click',()=>{mac.da=mac.k;mac.k=b.dataset.mac;mac.f=0;$$('[data-mac]').forEach(e=>e.setAttribute('aria-pressed',String(e===b)))}));
const FS_LANT=TESTA+`in vec2 v;uniform sampler2D uA,uB;uniform vec2 uCa,uCb,uL;uniform float uF,uAsp,uT,uAcc;uniform vec2 uPx;
float lu(sampler2D t,vec2 u){return dot(texture(t,u,1.2).rgb,vec3(.33));}
vec3 foto(sampler2D t,vec2 c){vec2 u=(v-.5)*c+.5,l=uL-u*0.;float h=lu(t,u);vec2 g=vec2(lu(t,u+vec2(uPx.x,0.))-lu(t,u-vec2(uPx.x,0.)),lu(t,u+vec2(0.,uPx.y))-lu(t,u-vec2(0.,uPx.y)));vec3 N=normalize(vec3(-g*2.6,1.));vec2 d=(uL-v)*vec2(uAsp,1.);vec3 L=normalize(vec3(d,.24));float r=length(d);float k=pow(max(dot(N,L),0.),.8)*1.9/(1.+r*r*16.);vec3 c0=pow(texture(t,u).rgb,vec3(2.2));vec3 H=normalize(L+vec3(0.,0.,1.));float s=pow(max(dot(N,H),0.),30.)*smoothstep(.2,.8,h)/(1.+r*r*9.);return c0*(vec3(1.,.8,.55)*k*1.5+vec3(.05,.07,.12)+.0)+vec3(1.,.78,.5)*s*.18;}
void main(){vec3 c=foto(uB,uCb);if(uF<1.){float m=smoothstep(uF*1.5-.25,uF*1.5-.0,distance(v,uL)*.9);c=mix(c,foto(uA,uCa),m);}vec2 d=(uL-v)*vec2(uAsp,1.);float r=length(d);c+=vec3(1.,.62,.26)*(.05/(1.+r*r*50.));
 for(int i=0;i<2;i++){float f=float(i);vec2 g=v*vec2(uAsp,1.)*(13.+f*9.)+vec2(uT*.12+f*3.,-uT*.3-f*uT*.1);vec2 id=floor(g);vec2 q=fract(g)-.5-.35*(vec2(hh(id),hh(id+7.))-.5);float p=smoothstep(.055,.0,length(q))*step(.62,hh(id+3.));c+=vec3(1.,.8,.5)*p*.5/(1.+r*r*26.);}
 o=vec4(pow(1.-exp(-c*1.3),vec3(.4545))+(hh(gl_FragCoord.xy)-.5)/255.,1.);}`;
palco('#p-lanterna',()=>({P:prog(QUAD,FS_LANT)}),(q,s)=>{const B=foto(IMG[mac.k]||IMG.dopo),A=foto(IMG[mac.da||mac.k]||IMG.dopo);if(!B.ok)return false;mac.f=Math.min(1,mac.f+q.dt*1.1);const cp=t=>{const k=q.a>t.a?[1,t.a/q.a]:[q.a/t.a,1];return k.map(x=>x*.95)};quad(s.P,{uA:A,uB:B,uCa:cp(A),uCb:cp(B),uL:[q.mx,1-q.my],uF:mac.f,uAsp:q.a,uT:q.t,uAcc:1,uPx:[2/B.w,2/B.h]})});
/* 7. targa smaltata del paese */
palco('#p-targa',s=>{const a=s.c.clientWidth/s.c.clientHeight,mezzo=Math.min(a*.88,1.5),alt=Math.min(1.35,mezzo*.95);return conFont(s,()=>({mezzo,alt,pe:pendolo(20,1.2),t:mappa(s.c.dataset.testo,{asp:mezzo*2/alt,bordo:1,max:3,mar:.1})}))},(q,s)=>{if(!s.t)return false;s.pe.passo(q.dt);const y=s.alt/2+.05,k=q.q-.5;for(const d of[-1,1])catena(q,d*s.mezzo*.72+s.pe.z*.3,y-.03,1.05);tavola(q,{t:s.t,mezzo:s.mezzo,alt:s.alt,rot:[s.pe.x*1.1+k*.25,(q.mx-.5)*.4-k*.5,s.pe.z*1.2],off:[0,y,0],mat:1,base:S.smalto,oro:S.sm2,prof:.022,ombra:.4,luce:luce(q,1.05),forza:1.15})});
/* 8. di sera: si tira la catenella e l'insegna si accende */
const lampo={on:0,v:0,mano:0};const cat=$('#catenella');if(cat)cat.addEventListener('click',()=>{lampo.on=lampo.on?0:1;lampo.mano=1;cat.setAttribute('aria-pressed',String(!!lampo.on));cat.classList.remove('tira');void cat.offsetWidth;cat.classList.add('tira')});
palco('#p-sera',s=>{const a=s.c.clientWidth/s.c.clientHeight,mezzo=Math.min(a*.8,1.25),alt=Math.min(1.02,mezzo*1.4);return conFont(s,()=>({mezzo,alt,pe:pendolo(),t:mappa(s.c.dataset.testo,{asp:mezzo*2/alt,bordo:0,mar:.15,marv:.19,int:1.0,max:5}),im:im('dopo'),z:im('prof')}))},(q,s)=>{if(!s.t||!s.im.ok)return false;s.pe.passo(q.dt);if(!lampo.mano){const n=q.p>.3?1:0;if(n!==lampo.on){lampo.on=n;cat.setAttribute('aria-pressed',String(!!n))}}
 lampo.v+=(lampo.on-lampo.v)*(1-Math.pow(.05,q.dt));const l=lampo.v,tr=l>.04&&l<.8?.75+.25*Math.sin(q.t*50):1;scena({a:s.im,z:s.z,asp:q.a,zoom:1.3-.2*q.p,sp:sotto(q),luce:mix(.1,.62,l*tr),tinta:[.02,.03,.07],vela:.35*(1-l)});const y=q.a>1?.8:.82,cx=q.a>1?0:-q.a*.1;for(const d of[-1,1])catena(q,cx+d*s.mezzo*.74+s.pe.z*.35,y-.03,1.1);tavola(q,{t:s.t,mezzo:s.mezzo,alt:s.alt,rot:[s.pe.x,(q.mx-.5)*.24,s.pe.z],off:[cx,y,0],luce:luce(q,.9),forza:mix(.3,.95,l),acceso:l*tr,ombra:.6})});
/* cassetti: si aprono col tocco e sporgono mentre scorri */
$$('.cass button').forEach(b=>b.addEventListener('click',()=>{const c=b.closest('.cass'),a=!c.classList.contains('ap');$$('.cass.ap').forEach(e=>{e.classList.remove('ap');$('button',e).setAttribute('aria-expanded','false')});if(a)c.classList.add('ap');b.setAttribute('aria-expanded',String(a))}));
const form=$('#buono');if(form){messaggio(form,$('#biglietto'),$$('[data-base]'),TIT);form.addEventListener('composto',e=>{for(const k in e.detail){const o=$(`[data-voce=${k}]`);if(o&&o.textContent!==e.detail[k]){o.textContent=e.detail[k];o.classList.remove('nuova');void o.offsetWidth;o.classList.add('nuova')}}})}
$$('details').forEach(d=>d.addEventListener('toggle',()=>d.open&&$$('details[name='+d.getAttribute('name')+']').forEach(e=>{if(e!==d)e.open=false})));
