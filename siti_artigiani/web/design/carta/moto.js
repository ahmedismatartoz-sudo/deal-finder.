// ---- base: un solo contesto WebGL2 condiviso, viste disegnate dentro le sezioni, un solo ciclo ----
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)],H=document.documentElement,B=document.body;
const lim=(x,a=0,b=1)=>x<a?a:x>b?b:x,mix=(a,b,t)=>a+(b-a)*t,liscio=(a,b,x)=>{x=lim((x-a)/(b-a));return x*x*(3-2*x)};
const FERMO=matchMedia('(prefers-reduced-motion:reduce)').matches;
const dito={x:0,y:0,tx:0,ty:0,px:0,py:0,vivo:0};
addEventListener('pointermove',e=>{dito.px=e.clientX;dito.py=e.clientY;dito.tx=e.clientX/innerWidth*2-1;dito.ty=e.clientY/innerHeight*2-1;dito.vivo=performance.now()},{passive:true});
addEventListener('pointerdown',e=>{dito.px=e.clientX;dito.py=e.clientY;dito.tx=e.clientX/innerWidth*2-1;dito.ty=e.clientY/innerHeight*2-1;dito.vivo=performance.now()},{passive:true});
// testo che si adatta: riduce finché sta nella larghezza e nelle righe chieste
function adatta(){for(const e of $$('[data-righe]')){e.style.fontSize='';let f=parseFloat(getComputedStyle(e).fontSize),n=0;const giu=Math.max(13,f*.42);const max=+e.dataset.righe,ok=()=>{const lh=parseFloat(getComputedStyle(e).lineHeight)||f*1.2;return e.scrollWidth<=e.clientWidth+1&&e.offsetHeight<=lh*max*1.06+2};while(!ok()&&f>giu&&n++<60){f*=.95;e.style.fontSize=f+'px'}}}
// i contatti devono stare tutti nello schermo: stringe l'invito, poi il piede
function stringi(box,alto){const e=$('.invito');let f=parseFloat(getComputedStyle(e).fontSize);while(alto()&&f>30){f*=.95;e.style.fontSize=f+'px'}const p=$('footer');p.style.fontSize='';if(alto())p.style.fontSize='12px'}
let gl=null,TELA=null;const viste=[],SPENTO={};
if(!FERMO)try{TELA=document.createElement('canvas');TELA.width=TELA.height=16;gl=TELA.getContext('webgl2',{alpha:true,premultipliedAlpha:true,antialias:true});TELA.addEventListener('webglcontextlost',()=>spegni())}catch(e){gl=null}
function spegni(){gl=null;H.classList.remove('gl')}
const TESTA='#version 300 es\nprecision highp float;precision highp int;\n';
// funzioni comuni: ritaglio, rumore, parallasse sulla mappa di profondità, luce presa dal rilievo
const COMUNE=`
vec2 taglio(vec2 u,float ai,float av){return ai>av?vec2((u.x-.5)*av/ai+.5,u.y):vec2(u.x,(u.y-.5)*ai/av+.5);}
float hs(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float rum(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hs(i),hs(i+vec2(1,0)),f.x),mix(hs(i+vec2(0,1)),hs(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float a=.5,s=0.;for(int i=0;i<4;i++){s+=a*rum(p);p=p*2.03+17.1;a*=.5;}return s;}
vec2 parall(sampler2D z,vec2 u,vec2 o){vec2 q=u;for(int i=0;i<5;i++){q=u+o*(textureLod(z,q,1.).r-.45);}return q;}
vec3 rilievo(sampler2D z,vec2 u){float e=.006;float a=textureLod(z,u+vec2(e,0),2.).r-textureLod(z,u-vec2(e,0),2.).r,b=textureLod(z,u+vec2(0,e),2.).r-textureLod(z,u-vec2(0,e),2.).r;return normalize(vec3(-a*5.,b*5.,1.));}
`;
function prog(vs,fs){if(!gl)return null;const m=(t,s)=>{const o=gl.createShader(t);gl.shaderSource(o,TESTA+s);gl.compileShader(o);if(!gl.getShaderParameter(o,gl.COMPILE_STATUS))console.error(gl.getShaderInfoLog(o)+s.split('\n').slice(0,3));return o};
 const p=gl.createProgram();gl.attachShader(p,m(gl.VERTEX_SHADER,vs));gl.attachShader(p,m(gl.FRAGMENT_SHADER,fs));gl.bindAttribLocation(p,0,'a');gl.linkProgram(p);const u={};for(let i=0,n=gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS)||0;i<n;i++){const x=gl.getActiveUniform(p,i);u[x.name.replace('[0]','')]={l:gl.getUniformLocation(p,x.name),t:x.type,n:x.size}}return{p,u}}
function usa(P,v){gl.useProgram(P.p);let k=0;for(const n in P.u){const o=P.u[n],x=v[n];if(x===undefined)continue;if(o.t===gl.SAMPLER_2D){gl.activeTexture(gl.TEXTURE0+k);gl.bindTexture(gl.TEXTURE_2D,(x||VUOTA).t);gl.uniform1i(o.l,k++)}else if(o.t===gl.FLOAT)o.n>1?gl.uniform1fv(o.l,x):gl.uniform1f(o.l,x);else if(o.t===gl.FLOAT_VEC2)gl.uniform2fv(o.l,x);else if(o.t===gl.FLOAT_VEC3)gl.uniform3fv(o.l,x);else if(o.t===gl.FLOAT_VEC4)gl.uniform4fv(o.l,x);else if(o.t===gl.INT)gl.uniform1i(o.l,x);else if(o.t===gl.FLOAT_MAT4)gl.uniformMatrix4fv(o.l,false,x)}}
function trama(src,{pre=false,rip=false}={}){const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,pre);if(src.data)gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,src.data);else gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,src);
 gl.generateMipmap(gl.TEXTURE_2D);const w=rip?gl.REPEAT:gl.CLAMP_TO_EDGE;gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,w);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,w);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);return{t,w:src.width||1,h:src.height||1,a:(src.width||1)/(src.height||1)}}
let VUOTA=null,GRIGIO=null;if(gl){VUOTA=trama({data:new Uint8Array([0,0,0,0])});GRIGIO=trama({data:new Uint8Array([115,115,115,255])})}
const LARGO=()=>innerWidth/innerHeight>1,IMG={},D=B.dataset;
const via=k=>{const l=LARGO();return({prima:l?D.primal:D.prima,dopo:l?D.dopol:D.dopo,prof:l?D.profl:D.prof,d1:D.d1,d2:D.d2,d3:D.d3})[k]||(k[0]==='d'?(l?D.dopol:D.dopo):'')};
// foto: si carica alla prima richiesta, poi resta. Finché non c'è torna null
function foto(k){const u=via(k);if(!u||!gl)return null;const o=IMG[u];if(o)return o.x;const n=IMG[u]={x:null},i=new Image();i.decoding='async';i.onload=()=>{try{gl&&(n.x=trama(i))}catch(e){spegni()}};i.src=u;return null}
const prof=()=>foto('prof')||GRIGIO;
function griglia(nx,ny){const v=new Float32Array((nx+1)*(ny+1)*2),q=new Uint16Array(nx*ny*6);let k=0;for(let j=0;j<=ny;j++)for(let i=0;i<=nx;i++){v[k++]=i/nx;v[k++]=j/ny}k=0;for(let j=0;j<ny;j++)for(let i=0;i<nx;i++){const a=j*(nx+1)+i,b=a+1,c=a+nx+1,d=c+1;q[k++]=a;q[k++]=c;q[k++]=b;q[k++]=b;q[k++]=c;q[k++]=d}
 const o=gl.createVertexArray();gl.bindVertexArray(o);const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,v,gl.STATIC_DRAW);gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,2,gl.FLOAT,false,0,0);const e=gl.createBuffer();gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,e);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,q,gl.STATIC_DRAW);gl.bindVertexArray(null);return{o,n:q.length}}
const stendi=m=>{gl.bindVertexArray(m.o);gl.drawElements(gl.TRIANGLES,m.n,gl.UNSIGNED_SHORT,0)};
const QUADRO=gl&&griglia(1,1),VQ='in vec2 a;out vec2 v;void main(){v=a;gl_Position=vec4(a.x*2.-1.,1.-a.y*2.,0.,1.);}';
let qualita=Math.min(devicePixelRatio||1,2);
// vista: tela 2D nella pagina, riempita dal contesto unico
function vista(sel,fn,o={}){const c=$(sel);if(!c||!gl)return null;const v={c,x:c.getContext('2d'),fn,vede:false,w:0,h:0,o,k:o.k||1};viste.push(v);osserva.observe(c);return v}
const osserva=new IntersectionObserver(L=>{for(const e of L)for(const v of viste)if(v.c===e.target)v.vede=e.isIntersecting},{rootMargin:'12% 0px'});
function dipingi(v,t,dt){const W=v.c.clientWidth,A=v.c.clientHeight;if(!W||!A)return;const k=qualita*v.k,w=Math.round(W*k),h=Math.round(A*k);if(v.c.width!==w||v.c.height!==h){v.c.width=w;v.c.height=h}v.w=w;v.h=h;v.a=w/h;
 if(TELA.width<w||TELA.height<h){TELA.width=Math.max(TELA.width,w);TELA.height=Math.max(TELA.height,h)}
 gl.viewport(0,TELA.height-h,w,h);gl.enable(gl.SCISSOR_TEST);gl.scissor(0,TELA.height-h,w,h);gl.clearColor(0,0,0,0);gl.clearDepth(1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.disable(gl.DEPTH_TEST);gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
 if(v.fn(v,t,dt)===false)return;v.x.globalCompositeOperation='copy';v.x.drawImage(TELA,0,0,w,h,0,0,w,h)}
// incide in una tela i testi veri della pagina, riga per riga, dove stanno (per poterli piegare)
function incidi(radice,scala,colore){const q=radice.getBoundingClientRect(),c=document.createElement('canvas'),x=c.getContext('2d');c.width=Math.max(2,Math.round(q.width*scala));c.height=Math.max(2,Math.round(q.height*scala));x.scale(scala,scala);x.translate(-q.left,-q.top);x.textBaseline='alphabetic';
 for(const e of radice.querySelectorAll('[data-filo]')){const r=e.getBoundingClientRect();x.fillStyle=colore||getComputedStyle(e).backgroundColor;x.fillRect(r.left,r.top,r.width,r.height)}
 const T=document.createTreeWalker(radice,NodeFilter.SHOW_TEXT),g=document.createRange();let n;while(n=T.nextNode()){if(!n.data.trim())continue;const p=n.parentElement;if(p.closest('[data-no]'))continue;const s=getComputedStyle(p);if(s.visibility==='hidden'||s.display==='none')continue;x.font=`${s.fontStyle} ${s.fontWeight} ${s.fontSize} ${s.fontFamily}`;x.fillStyle=colore||s.color;const sp='letterSpacing'in x;if(sp)x.letterSpacing=s.letterSpacing==='normal'?'0px':s.letterSpacing;const up=s.textTransform==='uppercase';
  const m=x.measureText('Hg'),as=m.fontBoundingBoxAscent,al=as+m.fontBoundingBoxDescent;const R=/\S+/g;let w;while(w=R.exec(n.data)){const pezzi=(a,b)=>{g.setStart(n,a);g.setEnd(n,b);const l=g.getClientRects();if(!l.length)return;if((l.length>1||(!sp&&s.letterSpacing!=='normal'))&&b-a>1){for(let i=a;i<b;i++)pezzi(i,i+1);return}const r=l[0];let z=n.data.slice(a,b);if(up)z=z.toUpperCase();x.fillText(z,r.left,r.top+(r.height-al)/2+as)};pezzi(w.index,w.index+w[0].length)}}
 return c}
const rgb=s=>{const x=document.createElement('canvas').getContext('2d',{willReadFrequently:true});x.fillStyle=s;x.fillRect(0,0,1,1);const d=x.getImageData(0,0,1,1).data;return[d[0]/255,d[1]/255,d[2]/255]},colo=n=>rgb(getComputedStyle(B).getPropertyValue(n).trim());
// avanzamento di ogni sezione [data-p]: 0 quando si aggancia, 1 quando finisce; --p e passo() per chi ne ha bisogno
const sez=new Map,passi=[];function misura(){const y=scrollY;for(const e of $$('[data-p]')){const r=e.getBoundingClientRect(),o=sez.get(e)||{p:0,s:0,q:0,z:0};o.y=r.top+y;o.h=r.height;sez.set(e,o)}}
const sp=(s)=>sez.get(typeof s==='string'?$(s):s)||{s:0,z:0,p:0};
let ult=0,velo=0,ys=scrollY,lente=0;
function giro(ora){requestAnimationFrame(giro);const dt=Math.min(.05,(ora-ult)/1000||.016),grezzo=ora-ult;ult=ora;const t=ora/1000,V=innerHeight,y=scrollY;velo=mix(velo,(y-ys)/Math.max(dt,.008)/V,.15);ys=y;const m=1-Math.exp(-dt*7);dito.x=mix(dito.x,dito.tx,m);dito.y=mix(dito.y,dito.ty,m);
 for(const[e,o]of sez){const p=o.h>V*1.02?lim((y-o.y)/(o.h-V)):lim((y-o.y+V)/(o.h+V)),z=lim((y-o.y+V)/(o.h+V));const f=1-Math.exp(-dt*9);o.s=Math.abs(p-o.s)>.5?p:mix(o.s,p,f);o.z=Math.abs(z-o.z)>.5?z:mix(o.z,z,f);o.v=y+V*1.15>o.y&&y-V*.15<o.y+o.h}
 for(const f of passi)f(t,dt);if(gl){let q=0;for(const v of viste)if(v.vede){dipingi(v,t,dt);q++}
  if(q&&grezzo<200){lente=mix(lente,grezzo,.05);if(lente>30&&qualita>1&&t>4){qualita=Math.max(1,qualita-.25);lente=16}}}}
// messaggio composto dalle scelte
function modulo(sel,scrivi){const f=$(sel);if(!f)return;const v=n=>f.querySelector(`[name="${n}"]:checked`)?.value||'',agg=()=>{const m=scrivi(v);$$('[data-testo]').forEach(e=>e.textContent=m);const c=D.contatto;$$('[data-manda]').forEach(a=>a.href=c+(c.includes('wa.me')?'?text=':'?body=')+encodeURIComponent(m))};f.addEventListener('change',agg);f.addEventListener('submit',e=>e.preventDefault());agg();return agg}
// ==== carta: pagine, pieghe, inchiostro ====
if(!FERMO)H.classList.add('mv');if(gl)H.classList.add('gl');
const C={};const colori=()=>{for(const k of['carta','carta2','ink','tinta','su','tavolo'])C[k]=colo('--'+k)};
const PG=`in vec2 a;uniform vec2 uC,uP,uD;uniform float uA,uL,uR,uO;out vec2 v;out vec3 n;out vec2 q;out float g;
void main(){v=a;vec2 p=uC+(a*vec2(2,-2)+vec2(-1,1))*uP;q=p;float t=dot(p,uD)-uL,z=uO;n=vec3(0,0,1);vec2 o=p;g=0.;
if(t>0.){g=min(t/uR,3.14159);if(t<3.14159*uR){o=p-uD*t+uD*uR*sin(g);z+=uR*(1.-cos(g));n=vec3(-uD*sin(g),cos(g));}else{o=p-uD*t-uD*(t-3.14159*uR);z+=2.*uR+.012*sin(t*4.);n=vec3(0,0,-1);}}
float w=1.-z/3.6;gl_Position=vec4(o.x/uA,o.y,w-.45,w);}`;
const FG=COMUNE+`in vec2 v;in vec3 n;in vec2 q;in float g;out vec4 o;uniform sampler2D uImg,uZ,uTxt;uniform vec2 uC,uP,uD,uM,uDito;uniform float uL,uR,uAi,uAv,uSat,uLuce,uFoto;uniform vec4 uF;uniform vec3 uCarta,uRetro;
float scat(vec2 p){vec2 d=abs(p-uC)-uP;return length(max(d,0.))+min(max(d.x,d.y),0.);}
void main(){vec3 c=uCarta;vec2 u=(v-uF.xy)/uF.zw;float dentro=step(0.,u.x)*step(u.x,1.)*step(0.,u.y)*step(u.y,1.);
vec2 k=taglio(clamp(u,0.,1.),uAi,uAv);k=(k-.5)*.94+.5;vec2 kk=parall(uZ,k,uM*vec2(.022,.016));vec3 im=texture(uImg,kk).rgb;
if(uLuce>0.){vec3 nn=rilievo(uZ,kk);vec2 dd=(uDito-q);float f=exp(-dot(dd,dd)*2.2);im*=1.+uLuce*f*(.35+.65*max(dot(nn,normalize(vec3(dd,.5))),0.));}
im=mix(vec3(dot(im,vec3(.3,.59,.11))),im,uSat);
c=mix(c,im,dentro*uFoto);vec4 t=texture(uTxt,v);c=c*(1.-t.a)+t.rgb;
float gr=rum(v*uP*vec2(520.))*.5+rum(v*uP*vec2(160.,190.))*.5;c*=.975+.05*gr;
vec3 L=normalize(vec3(-.45+.35*uM.x,.62-.3*uM.y,.95));vec3 N=normalize(n);
if(gl_FrontFacing){float s=max(dot(N,L),0.)/L.z;c*=mix(.34,1.,min(s,1.25));vec3 hh=normalize(L+vec3(0,0,1));c+=pow(max(dot(N,hh),0.),36.)*.42*smoothstep(0.,.35,g);
 float tt=dot(q,uD)-uL;if(tt<0.){vec2 w=q+uD*(3.14159*uR-2.*tt);float s2=scat(w);c*=1.-.5*exp(-max(s2,0.)/(uR*.7))*step(tt,0.);}}
else{N=-N;float s=max(dot(N,L),0.)/L.z;vec3 b=uRetro*(.97+.05*gr);b=mix(b,c,.10);b*=mix(.42,1.,min(s,1.1));float bordo=abs(g-1.9);b+=.10*exp(-bordo*bordo*9.);c=b;}
o=vec4(c,1.);}`;
const OG=COMUNE+`in vec2 v;out vec4 o;uniform vec2 uC,uP,uD;uniform float uA,uL,uR,uModo;
void main(){vec2 p=(v*vec2(2,-2)+vec2(-1,1))*vec2(uA,1.);vec2 d=abs(p-uC)-uP;float s=length(max(d,0.))+min(max(d.x,d.y),0.);float a;
if(uModo<.5){float t=dot(p,uD)-uL;a=step(0.,t)*step(s,0.)*.62*exp(-max(t-uR*.75,0.)/(uR*1.25));}
else{vec2 d2=abs(p-uC-vec2(.012,-.035))-uP+.03;float s2=length(max(d2,0.));a=.42*exp(-s2*s2*190.);}
o=vec4(0.,0.,0.,a);}`;
const PIEGA=`in vec2 a;uniform vec3 uAng;uniform vec2 uInc;uniform float uA,uS;uniform vec3 uOm;out vec2 v;out vec3 w;
void main(){v=a;vec3 p=vec3((a.x*2.-1.)*.8,1.-a.y*2.,0.);float c=.8/3.;
if(p.x>c+.0001){float d=p.x-c;p.x=c+d*cos(uAng.x);p.z=d*sin(uAng.x)+.006*step(1.5,uAng.x);}
if(p.x<-c-.0001){float d=-c-p.x;p.x=-c-d*cos(uAng.y);p.z=d*sin(uAng.y)+.014*step(1.5,uAng.y);}
if(p.y>.0001){float y=p.y,z=p.z;p.y=y*cos(uAng.z)-z*sin(uAng.z);p.z=y*sin(uAng.z)+z*cos(uAng.z)+.03*step(1.5,uAng.z);}
float cx=cos(uInc.x),sx=sin(uInc.x),cy=cos(uInc.y),sy=sin(uInc.y);p=vec3(p.x*cy+p.z*sy,p.y,-p.x*sy+p.z*cy);p=vec3(p.x,p.y*cx-p.z*sx,p.y*sx+p.z*cx);
p*=uS;w=p;p.xy+=uOm.xy;float q=1.-p.z/3.4;gl_Position=vec4(p.x/uA,p.y,uOm.z>0.?0.:q-.4,q);}`;
const FPIEGA=COMUNE+`in vec2 v;in vec3 w;out vec4 o;uniform sampler2D uImg;uniform float uAi;uniform vec3 uOm,uRetro;uniform vec2 uM;
void main(){if(uOm.z>0.){o=vec4(0,0,0,uOm.z);return;}vec3 N=normalize(cross(dFdx(w),dFdy(w)));vec3 L=normalize(vec3(-.5+.6*uM.x,.55-.5*uM.y,.8));float s=max(dot(N,L),0.)/L.z;
vec2 k=taglio(v,uAi,.8);vec3 im=texture(uImg,k).rgb;float cr=min(min(abs(v.x-1./3.),abs(v.x-2./3.))*.8,abs(v.y-.5));float n=rum(v*vec2(260.,320.));
float riga=exp(-cr*cr*90000.)*(.35+.65*n),om=exp(-cr*50.);vec3 c;
if(gl_FrontFacing){c=im*(1.-om*.16);c=mix(c,vec3(.93),riga*.75);float b=min(min(v.x,1.-v.x)*.8,min(v.y,1.-v.y));c=mix(vec3(.95),c,smoothstep(.018,.0185,b));}
else{c=uRetro*(.94+.1*rum(v*vec2(90.,110.)));c=mix(c,vec3(1),riga*.35);}
c*=mix(.36,1.,min(s,1.2));vec3 h=normalize(L+vec3(0,0,1));c+=pow(max(dot(N,h),0.),50.)*.16;o=vec4(c,1);}`;
const INK=COMUNE+`in vec2 v;out vec4 o;uniform sampler2D uTxt;uniform vec2 uTopo;uniform float uE,uU,uA,uT;uniform vec3 uCol;
void main(){vec2 p=vec2(v.x*uA,v.y);vec2 dd=p-uTopo;float f=exp(-dot(dd,dd)*22.);float n=fbm(p*7.+uT*.02),n2=fbm(p*23.+4.);
vec2 u=v+(vec2(n,n2)-.5)*.02*(1.-uE)+dd*f*.18;u.y-=uU*uU*n2*.30*(.3+n);
float s=texture(uTxt,u).a,b=0.;for(int i=0;i<8;i++){float a=float(i)*.785;b+=textureLod(uTxt,u+vec2(cos(a),sin(a)*uA)*.03/uA*vec2(1.,1.),3.6).a;}b/=8.;
float cr=sin(min(uE,1.)*3.14159);float campo=b*2.1*smoothstep(.0,.10,b)+(n-.5)*1.1+(n2-.5)*.35-mix(1.2,.12,cr);float mac=smoothstep(.0,.035,campo);float orlo=mac*(1.-smoothstep(.0,.16,campo));float asc=1.-smoothstep(.5,.98,uE);
float let=s*smoothstep(-.05,.12,uE*1.35-n*.85-.05);float a=max(let,mac*asc*(.26+.20*n2)+orlo*asc*.42);a*=smoothstep(-.02,.1,1.02-uU*1.5+(n-.5)*.9*step(.001,uU));
o=vec4(uCol*a,a);}`;
const LEN=COMUNE+`in vec2 v;out vec4 o;uniform sampler2D uImg;uniform vec2 uPos;uniform float uA,uAi,uCella,uRag,uT;uniform vec3 uCarta;
float ret(vec2 p,float an,int ch){float c=cos(an),s=sin(an);vec2 q=mat2(c,s,-s,c)*p/uCella;vec2 i=floor(q)+.5;vec2 ce=mat2(c,-s,s,c)*(i*uCella);vec2 u=taglio(vec2(ce.x/uA,ce.y),uAi,uA);vec3 m=textureLod(uImg,u,2.5).rgb;float k=1.-max(m.r,max(m.g,m.b));float x=ch==3?k:(1.-(ch==0?m.r:ch==1?m.g:m.b)-k*.55);x=clamp(x,0.,1.);float r=sqrt(x)*.74;float d=length(q-i);float w=fwidth(q.x)*.9;return 1.-smoothstep(r-w,r+w,d);}
void main(){vec2 p=vec2(v.x*uA,v.y);vec3 c=uCarta;c*=mix(vec3(1),vec3(.0,.62,.86),ret(p,.26,0));c*=mix(vec3(1),vec3(.88,.06,.45),ret(p,1.31,1));c*=mix(vec3(1),vec3(1.,.87,.05),ret(p,0.,2));c*=mix(vec3(1),vec3(.10,.10,.12),ret(p,.785,3));
vec2 d=p-uPos;float r=length(d)/uRag;c*=1.-.45*smoothstep(1.35,1.,length(d-vec2(.0,.035))/uRag)*step(1.,r);
if(r<1.){float b=pow(r,5.);vec2 q=uPos+d*(.50+.42*b);vec2 u=taglio(vec2(q.x/uA,q.y),uAi,uA);vec2 ca=d*.02*b/uRag;vec3 m=vec3(texture(uImg,u+ca).r,texture(uImg,u).g,texture(uImg,u-ca).b);m*=1.06-.25*b;m+=.5*smoothstep(.16,.0,length(d/uRag-vec2(-.42,-.5))*.6)*.5;c=m;}
float an=smoothstep(.985,1.,r)*smoothstep(1.085,1.07,r);float a=atan(d.y,d.x);vec3 me=vec3(.16)+.75*pow(.5+.5*sin(a*2.+.8),3.)+.3*pow(.5+.5*sin(a*5.-1.),8.);c=mix(c,me,an);o=vec4(c,1);}`;
const NAS=`in vec2 a;uniform float uA,uY,uAlt,uFa,uAmp,uT;out vec2 v;out vec3 n;out vec3 w;
void main(){float s=(a.x*2.-1.)*max(uA*1.7,1.25);float f=s*3.1+uFa+uT*.35;float z=uAmp*(sin(f)+.25*sin(f*2.+1.));float dz=uAmp*3.1*(cos(f)+.5*cos(f*2.+1.));n=normalize(vec3(-dz,0.,1.));vec3 p=vec3(s,uY+(.5-a.y)*uAlt+.05*sin(s*1.4+uFa),z);
float c=cos(-.42),q=sin(-.42);p=vec3(p.x*c+p.z*q,p.y,-p.x*q+p.z*c);float c2=cos(.16),q2=sin(.16);p=vec3(p.x*c2-p.y*q2,p.x*q2+p.y*c2,p.z);w=p;v=vec2(s/uAlt,a.y);float k=1.-p.z/2.6;gl_Position=vec4(p.x/uA,p.y,k-.4,k);}`;
const FNAS=COMUNE+`in vec2 v;in vec3 n;in vec3 w;out vec4 o;uniform sampler2D uTxt;uniform float uRap,uSc,uOm;uniform vec3 uCol,uInk;uniform vec2 uM;
void main(){float a=texture(uTxt,vec2((v.x+uSc)/uRap,v.y)).a;float sb=rum(vec2((v.x+uSc)*60.,v.y*60.));a*=.86+.14*smoothstep(.2,.5,sb);vec3 c=mix(uCol,uInk,a)*(.96+.07*rum(v*vec2(150.)));vec3 N=normalize(n);vec3 L=normalize(vec3(-.55+.5*uM.x,.4,.7));float s=max(dot(N,L),0.)/L.z;c*=mix(.28,1.,min(s,1.18));c*=1.-.0*uOm;vec3 h=normalize(L+vec3(0,0,1));c+=pow(max(dot(N,h),0.),40.)*.14;float b=min(v.y,1.-v.y);c*=.8+.2*smoothstep(0.,.03,b);o=vec4(c,1);}`;
let P={},MF,MP,MN,TX={};
function prepara(){if(!gl)return;P={pg:prog(PG,FG),om:prog(VQ,OG),pi:prog(PIEGA,FPIEGA),ink:prog(VQ,INK),len:prog(VQ,LEN),nas:prog(NAS,FNAS)};MF=griglia(72,96);MP=griglia(12,8);MN=griglia(180,2)}
function testi(){if(!gl)return;const k=Math.min(devicePixelRatio||1,2),cop=$('.coperta');cop.classList.remove('incisa');TX.cop&&gl.deleteTexture(TX.cop.t);TX.cop=trama(incidi(cop,k),{pre:true});
 const r=cop.getBoundingClientRect(),f=$('.coperta .foto').getBoundingClientRect();TX.F=[(f.left-r.left)/r.width,(f.top-r.top)/r.height,f.width/r.width,f.height/r.height];TX.av=f.width/f.height;cop.classList.add('incisa');
 const fr=$('.frasi'),pp=$$('p',fr);fr.classList.remove('incisa');(TX.fr||[]).forEach(t=>gl.deleteTexture(t.t));TX.fr=pp.map(p=>{pp.forEach(z=>z.toggleAttribute('data-no',z!==p));const t=trama(incidi(fr,Math.min(k,1.5),'#fff'),{pre:true});pp.forEach(z=>z.removeAttribute('data-no'));return t});fr.classList.add('incisa');
 if(!TX.na){const st=getComputedStyle(B),ft=n=>st.getPropertyValue(n).trim();TX.na=[D.luogo||D.mestiere,D.mestiere,D.nome].map((s,i)=>{const c=document.createElement('canvas'),x=c.getContext('2d'),fo=i==2?`700 104px ${ft('--txt')}`:`${ft('--pt')} 168px ${ft('--tit')}`;x.font=fo;const w=Math.min(4000,Math.ceil(x.measureText(s).width+110));c.width=w;c.height=200;x.font=fo;x.fillStyle='#fff';x.textBaseline='middle';x.fillText(s,30,104,w-90);x.fillRect(w-52,92,24,24);return trama(c,{pre:true,rip:true})})}}
const flat={uSat:1,uLuce:0,uFoto:1,uO:0};
function pagina(o){gl.enable(gl.DEPTH_TEST);usa(P.pg,{...flat,uM:[dito.x,dito.y],uDito:[0,0],uTxt:VUOTA,...o});stendi(MF);gl.disable(gl.DEPTH_TEST)}
function ombra(o){usa(P.om,o);stendi(QUADRO)}
const dir=g=>[Math.cos(g),Math.sin(g)];
const angolo=(P,d)=>Math.abs(P[0]*d[0])+Math.abs(P[1]*d[1]);
let gv=.38,toccato=false,lp=[.5,.5],lt=0;
const scene={
 coperta(v,t){const s=sp('#copertina').s,im=foto('dopo');$('#copertina').classList.toggle('aperta',s>.3);if(!im)return false;if(s>.995)return;const A=v.a,Pz=[A,1],e=s*s*(3-2*s),d=dir(mix(-.86,-.32,e)),M=angolo(Pz,d),R=mix(.085,.2,liscio(0,.4,s))*Math.min(1.2,.55+A*.5);
  const vic=liscio(.9,.1,Math.hypot(dito.x-1,dito.y-1))*.12,L=mix(M-.21-.03*Math.sin(t*1.3)-vic,-M-R*1.3,e);
  const o={uA:A,uC:[0,0],uP:Pz,uD:d,uL:L,uR:R};ombra({...o,uModo:0});pagina({...o,uImg:im,uZ:prof(),uTxt:TX.cop,uF:TX.F,uAi:im.a,uAv:TX.av,uCarta:C.carta,uRetro:C.carta})},
 foglio(v,t,dt){const a=foto('prima'),b=foto('dopo');if(!a||!b)return false;const z=sp('#confronto').z,i=$('#gira');if(!toccato){const x=lim(liscio(.28,.62,z)*.72+.06+.03*Math.sin(t));i.value=x*100}gv=mix(gv,i.value/100,1-Math.exp(-dt*8));
  const A=v.a,lar=A>1,Pz=[A*(lar?.80:.87),.885],Ce=[0,.01],d=dir(-.42+dito.y*.05),M=angolo(Pz,d),R=.11*(lar?1.35:1),L=mix(M-.05,-M-R*1.4,gv),o={uA:A,uC:Ce,uP:Pz,uD:d,uR:R,uL:L};
  ombra({...o,uModo:1});const c={uF:[0,0,1,1],uAv:Pz[0]/Pz[1],uZ:prof(),uCarta:C.carta,uRetro:C.carta2,uM:[dito.x,dito.y]};
  pagina({...o,...c,uL:9,uImg:b,uAi:b.a,uLuce:.32,uDito:[dito.x*A,-dito.y]});ombra({...o,uModo:0});if(gv<.995)pagina({...o,...c,uImg:a,uAi:a.a,uO:.002})},
 inchiostro(v,t){const s=sp('#manifesto').s,n=TX.fr.length,k=s*n,r=v.c.getBoundingClientRect(),q=dito.vivo&&performance.now()-dito.vivo<2500?[(dito.px-r.left)/r.height,(dito.py-r.top)/r.height]:[9,9];TX.fr.forEach((x,i)=>{const l=k-i,e=liscio(-.28,.42,l),u=i<n-1?lim((l-.68)/.34):0;if(e<=.001||u>=1)return;usa(P.ink,{uTxt:x,uE:e,uU:u,uA:v.a,uT:t,uTopo:q,uCol:C.carta});stendi(QUADRO)})},
 piega(v,t){const im=foto('d1');if(!im)return false;const s=sp('#metodo').s,A=v.a,S=Math.min(mix(1.0,.88,liscio(.1,.6,s)),A*1.12),PI=Math.PI,ang=[PI*mix(.86,0,liscio(.10,.46,s)),PI*mix(.80,0,liscio(.34,.72,s)),PI*mix(.74,0,liscio(.0,.24,s))];ang[0]+=.05*Math.sin(t*.9);ang[1]+=.05*Math.sin(t*.7+1);
  const o={uA:A,uS:S,uAng:ang,uInc:[.16+dito.y*.22+.35*(1-s),-.2+dito.x*.35+.3*Math.sin(s*5)],uM:[dito.x,dito.y],uImg:im,uAi:im.a,uRetro:C.tinta};gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LESS);
  for(let i=0;i<6;i++){gl.clear(gl.DEPTH_BUFFER_BIT);usa(P.pi,{...o,uOm:[.012+.007*i,-.02-.016*i,.055]});stendi(MP)}gl.clear(gl.DEPTH_BUFFER_BIT);usa(P.pi,{...o,uOm:[0,0,0]});stendi(MP);gl.disable(gl.DEPTH_TEST)},
 lente(v,t,dt){const im=foto('d2');if(!im)return false;const z=sp('#dettaglio').z,A=v.a,m=Math.min(A,1),q=performance.now()-lt<4000?null:[A*(.5+.2*Math.sin(t*.6)),.46+.2*Math.cos(t*.47)];if(q)lp.q=q;const k=1-Math.exp(-dt*7);lp[0]=mix(lp[0],lp.q[0],k);lp[1]=mix(lp[1],lp.q[1],k);
  usa(P.len,{uImg:im,uPos:lp,uA:A,uAi:im.a,uCella:mix(.05,.0135,liscio(.08,.5,z)),uRag:.31*m*liscio(.05,.35,z)+.001,uT:t,uCarta:[.97,.97,.95]});stendi(QUADRO)},
 rotativa(v,t){const z=sp('#zona').z,A=v.a;gl.enable(gl.DEPTH_TEST);const h=A>1?.62:.46,L=[[1.0,0,1,C.carta,C.ink,h*.8],[.50,1,-1,C.ink,C.carta,h*.62],[0,0,1,C.tinta,C.su,h*1.05],[-.52,2,-1,C.carta,C.ink,h*.62],[-1.02,1,1,C.carta2,C.ink,h*.8]];L.forEach((l,i)=>{const x=TX.na[l[1]];usa(P.nas,{uA:A,uY:l[0],uAlt:l[5],uFa:i*1.9+z*4,uAmp:.13,uT:t,uTxt:x,uRap:x.a,uSc:l[2]*(t*.12+z*3.2)+i,uCol:l[3],uInk:l[4],uM:[dito.x,dito.y],uOm:0});stendi(MN)});gl.disable(gl.DEPTH_TEST)},
 quarta(v,t){const s=sp('#contatti').s,im=foto('dopo');if(!im)return false;if(s>.93)return;const e=liscio(0,.93,s),A=v.a,Pz=[A,1],d=dir(mix(-1.25,-.75,e)),M=angolo(Pz,d),R=mix(.09,.22,e)*Math.min(1.2,.6+A*.45),L=mix(M-.12-.02*Math.sin(t),-M-R*1.3,e),o={uA:A,uC:[0,0],uP:Pz,uD:d,uL:L,uR:R};ombra({...o,uModo:0});pagina({...o,uImg:im,uZ:prof(),uF:[0,0,1,1],uAi:im.a,uAv:A,uCarta:C.carta,uRetro:C.tinta})}};
// pieghevole in CSS 3D
const ante=$$('.anta'),nastro=$('.nastro'),pieghe=[];
function pieghevole(){const s=sp('#lavori').s,W=nastro.clientWidth,w=ante.W,f=s*(ante.length-1),ph=[],X=[0],Z=[0];ante.forEach((e,i)=>{const d=Math.abs(i-f),g=(3+69*liscio(.18,1.35,d))*(i%2?-1:1)*Math.PI/180;ph.push(g);X.push(X[i]+w*Math.cos(g));Z.push(Z[i]-w*Math.sin(g))});
 const i=Math.min(ante.length-1,Math.floor(f)),u=f-i,me=(K,j)=>(K[j]+K[j+1])/2,j=Math.min(i+1,ante.length-1),e=u*u*(3-2*u),cx=mix(me(X,i),me(X,j),e),cz=mix(me(Z,i),me(Z,j),e);
 ante.forEach((a,k)=>{a.style.transform=`translate3d(${(X[k]-cx+W/2).toFixed(1)}px,0,${(Z[k]-cz).toFixed(1)}px) rotateY(${(ph[k]+dito.x*.04).toFixed(4)}rad)`;a.style.setProperty('--b',(Math.abs(ph[k])*.62).toFixed(3));a.style.visibility=Math.abs(k-f)>3.4?'hidden':''});$('.asta').style.setProperty('--q',s.toFixed(4))}
function impagina(){adatta();{const c=$('.chiusa');stringi(c,()=>c.scrollHeight>c.clientHeight+1)}const W=innerWidth;ante.W=Math.min(W*.84,W>899?430:380);ante.forEach((a,i)=>{a.style.setProperty('--w',ante.W+'px');a.style.setProperty('--x',(i%3)*50+'%')});
 $$('.figlio').forEach(f=>{const p=$('p',f);p.style.fontSize='';if(!H.classList.contains('mv'))return;let s=innerWidth>899?23:21;p.style.fontSize=s+'px';while(f.scrollHeight>f.clientHeight+1&&s>12.5){s-=.5;p.style.fontSize=s+'px'}});
 pieghe.length=0;const u=$('.piega.uno');let y=u.getBoundingClientRect().top+scrollY;for(const c of['.piega.due','.piega.tre']){const e=$(c);y+=e.offsetTop;pieghe.push([e,y])}misura();if(gl){colori();testi()}}
const strappi=$$('.strappo'),piombi=$$('.piombo span'),ann=$$('.annunci article'),bl=$('.blocco');bl.style.setProperty('--n',strappi.length);strappi.forEach((e,i)=>e.style.zIndex=20-i);
passi.push((t,dt)=>{if(FERMO)return;const V=innerHeight,y=scrollY;if(sp('#lavori').v)pieghevole();
 const b=sp(bl);if(b.v)strappi.forEach((e,i)=>{const l=b.s*(strappi.length-1)*1.0-i,r=i<strappi.length-1?liscio(.22,.98,l)*112:0;e.style.setProperty('--r',r.toFixed(2)+'deg');e.style.setProperty('--b',(Math.min(1,r/80)*.6).toFixed(3));e.style.setProperty('--d',(-Math.max(0,Math.min(3,-l))*0).toFixed(1)+'px');e.style.visibility=r>111?'hidden':''});
 if(sp('#lettera').v)for(const[e,q]of pieghe){const k=liscio(1.12,.74,(q-y)/V);e.style.setProperty('--r',(-(1-k)*84).toFixed(2)+'deg');e.style.setProperty('--b',((1-k)*.5).toFixed(3))}
 const d=sp('#domande');if(d.v)piombi.forEach((e,i)=>{const k=liscio(.05+i*.022,.27+i*.022,d.z);e.style.setProperty('--r',((1-k)*-(170+i*30)+lim(velo*14,-22,22)*Math.sin(i*1.7)).toFixed(1)+'deg')});
 const a=sp('#servizi');if(a.v)ann.forEach((e,i)=>{const yy=(e.Y-y)/V,k=liscio(1.0,.62,yy);e.style.setProperty('--r',(-(1-k)*78).toFixed(1)+'deg');e.style.setProperty('--k',lim(velo*2.2*(i%2?-1:1),-5,5).toFixed(2)+'deg')})});
$$('[data-va]').forEach(b=>b.onclick=()=>{const o=sp('#lavori'),n=ante.length-1,f=lim(Math.round(o.p*n)+ +b.dataset.va,0,n);scrollTo({top:o.y+(o.h-innerHeight)*f/n,behavior:FERMO?'auto':'smooth'})});
$('#gira').addEventListener('input',()=>toccato=true);
const st=$('.stampa'),muovi=e=>{const r=st.getBoundingClientRect();lp.q=[(e.clientX-r.left)/r.height,(e.clientY-r.top)/r.height];lt=performance.now()};st.addEventListener('pointermove',muovi,{passive:true});st.addEventListener('pointerdown',muovi,{passive:true});
modulo('#modulo',v=>{const t=v('tipo'),a=v('ambiente'),g=v('grandezza'),q=v('quando');let m=`Buongiorno ${D.nome}, `;m+=t?`mi serve: ${t.toLowerCase()}`:'vorrei parlare di un lavoro';if(a)m+=`, per ${a.toLowerCase()}`;m+='.';if(g)m+=` Grandezza: ${g.toLowerCase()}.`;if(q)m+=` Quando: ${q.toLowerCase()}.`;return m+(D.luogo?` Sono in zona ${D.luogo}.`:'')});
const fette=()=>ante.forEach((a,i)=>$('.fetta',a).style.setProperty('--f',`url("${new URL(i<3?D.primal:D.dopol,location.href)}")`));
if(document.readyState==='complete')fette();else addEventListener('load',fette);
(document.fonts?Promise.race([document.fonts.ready.then(()=>Promise.all(['--tit','--txt'].map(n=>document.fonts.load(`${n=='--tit'?getComputedStyle(B).getPropertyValue('--pt'):600} 40px ${getComputedStyle(B).getPropertyValue(n)}`)))),new Promise(r=>setTimeout(r,2500))]):Promise.resolve()).catch(()=>0).then(()=>{prepara();impagina();ann.forEach(e=>e.Y=e.getBoundingClientRect().top+scrollY);for(const k in scene)vista('#v-'+k,scene[k]);if(!FERMO)requestAnimationFrame(giro);
 let w=innerWidth,h=innerHeight,q;addEventListener('resize',()=>{if(innerWidth===w&&Math.abs(innerHeight-h)<140)return;w=innerWidth;h=innerHeight;clearTimeout(q);q=setTimeout(()=>{impagina();ann.forEach(e=>e.Y=e.getBoundingClientRect().top+scrollY)},160)});
 new ResizeObserver(()=>misura()).observe($('main'))});
