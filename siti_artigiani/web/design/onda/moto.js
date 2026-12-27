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
// ==== onda: superfici d'acqua, maree, bolle ====
if(!FERMO)H.classList.add('mv');if(gl)H.classList.add('gl');
const C={},colori=()=>{for(const k of['fondo','ink','mare','su','chiaro','luce','sul'])C[k]=colo('--'+k)};
// onde lunghe + cerchi lasciati dal dito
const ACQUA=COMUNE+`uniform vec4 uG[8];uniform float uT;
float gocce(vec2 p){float s=0.;for(int i=0;i<8;i++){float a=uG[i].z;if(a>3.)continue;float d=length(p-uG[i].xy),k=d-a*.40;s+=sin(k*36.)*exp(-k*k*70.)*exp(-a*1.5)*uG[i].w;}return s;}
float alt(vec2 p){return .5*sin(p.x*3.1+p.y*1.9+uT*.9)+.34*sin(p.y*4.3-p.x*2.2+uT*.7)+.16*sin(p.y*8.+p.x*6.+uT*1.4)+.72*gocce(p);}
vec2 gra(vec2 p){float e=.006,h=alt(p);return vec2(alt(p+vec2(e,0))-h,alt(p+vec2(0,e))-h)/e;}
float riva(float x,float l){return l+.016*sin(x*5.2+uT*1.2)+.009*sin(x*11.-uT*1.9)+.014*gocce(vec2(x,l));}
vec3 labbro(vec3 c,float d){c*=1.-.30*exp(-d*70.);c+=.50*exp(-pow((d-.013)/.0045,2.));c+=.16*exp(-pow((d-.027)/.010,2.));return c;}
float caust(vec2 p){float a=fbm(p*3.+uT*.12),b=fbm(p*3.4-uT*.10+9.);return pow(max(0.,1.-abs(a-b)*2.2),9.);}
`;
const APRE=ACQUA+`in vec2 v;out vec4 o;uniform sampler2D uImg,uZ,uTxt;uniform float uA,uAi,uLiv,uTop,uPiega;uniform vec2 uM;uniform vec3 uMare,uSu,uFondo;
void main(){vec2 p=vec2(v.x*uA,v.y),g=gra(p);vec2 k=taglio(v,uAi,uA);k=(k-.5)*.90+.5;k=parall(uZ,k,uM*vec2(.024,.016));
vec3 c=texture(uImg,k+g*.0042*uPiega).rgb;c*=1.+dot(g,vec2(-.030,-.045))*uPiega;c+=pow(max(0.,dot(normalize(vec3(-g*.16,1.)),normalize(vec3(-.3,-.55,1.)))),60.)*.10*uPiega;
float d=v.y-riva(p.x,uLiv);if(d<0.)c*=1.-.34*exp(d*26.);
else{float e=exp(-d*30.),b=exp(-d*34.);vec3 r=texture(uImg,k+g*.013+vec2(0.,-.10*b)).rgb;vec3 m=uMare*(1.+.030*g.y+.022*g.x)+uSu*.075*caust(p*1.4);c=mix(m,r*mix(vec3(1),uMare*1.5,.55),e*.72);c=labbro(c,d);float a=texture(uTxt,v+g*vec2(.0008,.0013)).a;c=mix(c,uSu,a);}
if(uTop>0.){float q=riva(p.x+3.,uTop)-v.y;if(q>0.){c=uFondo;c=mix(c,uFondo*1.06,exp(-pow((q-.012)/.004,2.)));}else c*=1.-.40*exp(q*30.);}
o=vec4(c,1);}`;
const BOLLE=ACQUA+`in vec2 v;out vec4 o;uniform sampler2D uP1,uP2,uZ;uniform float uA,uAi,uAi2,uPieno;uniform vec2 uM;uniform vec3 uB[16];
void main(){vec2 p=vec2(v.x*uA,v.y);vec2 g=gra(p);p+=g*.003;float f=uPieno*3.;vec2 gr=vec2(0);for(int i=0;i<16;i++){float r=uB[i].z;if(r<.001)continue;vec2 d=p-uB[i].xy;float q=dot(d,d)+.0004;f+=r*r/q;gr-=2.*r*r*d/(q*q);}
vec2 k=(taglio(v,uAi,uA)-.5)*.93+.5,k2=(taglio(v,uAi2,uA)-.5)*.93+.5;vec2 off=uM*vec2(.02,.014);float l=length(gr)+.0001;vec2 n=gr/l;float d=2.*(sqrt(max(f,.0001))-1.)*max(f,.0001)/l;
vec3 a=texture(uP1,parall(uZ,k,off)+g*.0012).rgb;a*=1.-.38*smoothstep(-.06,.0,d)*step(f,1.);
float b=exp(-max(d,0.)*30.)*step(1.,f)*(1.-uPieno);vec3 c=texture(uP2,parall(uZ,k2,off)+n*b*.085+g*.0014).rgb;
vec3 N=normalize(vec3(-n*b*1.5,1.));vec3 L=normalize(vec3(-.5,-.65,.75));c*=1.+.35*(dot(N,L)-L.z);c+=pow(max(dot(N,normalize(L+vec3(0,0,1))),0.),44.)*.75*b;c+=.28*exp(-pow((d-.006)/.004,2.))*(1.-uPieno);
float w=max(fwidth(f),.0001);o=vec4(mix(a,c,smoothstep(1.-w,1.+w,f)),1.);}`;
const MAREA=ACQUA+`in vec2 v;out vec4 o;uniform sampler2D uT1,uT2;uniform float uA,uLiv,uV;uniform vec3 uC1,uC2,uI1,uI2;
void main(){vec2 p=vec2(v.x*uA,v.y),g=gra(p);float on=sin(p.x*4.6+uT*1.25+v.y*2.);vec2 u=v+vec2(.006*sin(v.y*9.+uT)/uA*.5,(.009+uV*.05)*on)+g*vec2(.0012,.0020);
float d=v.y-riva(p.x,uLiv);vec3 c;if(d<0.){c=uC1*(1.+.020*g.y+.014*g.x)+uI1*.02*caust(p);c=mix(c,uI1,texture(uT1,u).a);c*=1.-.20*exp(d*30.);}
else{vec2 q=u+vec2(0.,-.05*exp(-d*30.));c=uC2*(1.+.030*g.y+.02*g.x)+uI2*.05*caust(p*1.3);c=labbro(c,d);c=mix(c,uI2,texture(uT2,q).a);}o=vec4(c,1);}`;
const CORV=`in vec2 a;uniform vec4 uR;uniform vec2 uW;uniform float uT,uV;out vec2 v;out vec2 px;out float om;
void main(){v=a;px=a*uR.zw;vec2 p=uR.xy+a*uR.zw;float c=p.x/uW.x-.5;float f=p.x*.0125+a.y*1.6+uT*1.3;float am=7.+min(abs(uV)*30.,26.);p.y+=sin(f)*am+(a.y-.5)*c*uV*30.;p.x+=sin(a.y*3.1416)*uV*46.;om=cos(f)*(am/18.);float z=1.+c*c*.22;vec2 q=(p/uW*2.-1.);q.x/=z;q.y=1.-(p.y/uW.y)*2.;q.y=(q.y-.35)/z+.35;gl_Position=vec4(q,0,1);}`;
const CORF=ACQUA+`in vec2 v;in vec2 px;in float om;out vec4 o;uniform sampler2D uImg;uniform vec4 uR;uniform float uAi,uX,uZo;
void main(){vec2 s=uR.zw;float t=atan(px.y-s.y*.5,px.x-s.x*.5);vec2 d=abs(px-s*.5)-s*.5+vec2(52.)+4.*sin(t*5.+uT*1.5);float e=length(max(d,0.))+min(max(d.x,d.y),0.)-46.;vec2 p=v*vec2(s.x/s.y,1.);vec2 g=gra(p*1.2);float b=exp(min(e,0.)*.085);
vec2 k=(taglio(v,uAi,s.x/s.y)-.5)*uZo+.5+vec2(uX*.10,0.)+g*.0035-normalize(d+.01)*b*.05*sign(px-s*.5);vec3 c=texture(uImg,k).rgb;c*=1.+om*.20+dot(g,vec2(-.02,-.03));c+=.30*exp(-pow((e+7.)/3.,2.))*(.5+.5*sin(t+2.2));float a=1.-smoothstep(-1.,1.,e);o=vec4(c*a,a);}`;
const FIU=ACQUA+`in vec2 v;out vec4 o;uniform sampler2D uImg;uniform float uA,uAi,uS,uY0,uL,uIni,uFin,uW;uniform vec3 uMare;
float cx(float y){return uA*(.5-.365*tanh(3.*cos(3.14159*(y-uY0)/uL)));}
float dis(vec2 p){float y=p.y+uS,c=cx(y),m=(cx(y+.01)-c)*100.;float w=uW*(1.+.12*sin(y*9.+uT*.5));float d=(abs(p.x-c)-w)/sqrt(1.+1.5*m*m);d=length(max(vec2(d+w,y-uFin+w),0.))-w;return length(max(vec2(d+w,uIni-y+w),0.))-w+.008*sin(y*17.-uT*1.6+p.x*9.);}
void main(){vec2 p=vec2(v.x*uA,v.y);float d=dis(p);if(d>.05){o=vec4(0);return;}float e=.004;vec2 n=vec2(dis(p+vec2(e,0))-d,dis(p+vec2(0,e))-d)/e;vec2 pw=vec2(p.x,p.y+uS);vec2 g=gra(pw*1.6-vec2(0.,uT*.12));
float b=exp(min(d,0.)*34.);vec2 k=(taglio(v,uAi,uA)-.5)*.88+.5+n*b*.09+g*.006;vec3 c=texture(uImg,k).rgb;c=mix(c,uMare,.30+.30*b);float sc=fbm(vec2(pw.x*22.,pw.y*3.5-uT*.55));c+=vec3(1.)*smoothstep(.60,.78,sc)*.20;
vec3 N=normalize(vec3(n*b*1.5-g*.05,1.));vec3 L=normalize(vec3(-.55,-.6,.7));c*=1.+.5*(dot(N,L)-L.z);c+=pow(max(dot(N,normalize(L+vec3(0,0,1))),0.),46.)*.85;float a=1.-smoothstep(-.0015,.0015,d);float s=.30*exp(-max(d-.0,0.)*60.)*(1.-a);o=vec4(c*a,a+s);}`;
const VAP=ACQUA+`in vec2 v;out vec4 o;uniform sampler2D uImg,uMa;uniform float uA,uAi;uniform vec3 uTin;
vec3 gocc(vec2 p,float n,float dens,float s){vec2 q=p*n,i=floor(q),f=fract(q)-.5;float h=hs(i+s);if(h>dens)return vec3(0);vec2 c=(vec2(hs(i+s+3.),hs(i+s+7.))-.5)*.5;float r=.10+.26*hs(i+s+11.);vec2 d=f-c;d.y*=.86;float l=length(d);float m=1.-smoothstep(r-.05,r,l);return vec3(d/r*m,m);}
void main(){vec2 p=vec2(v.x*uA,v.y);vec2 k=(taglio(v,uAi,uA)-.5)*.94+.5;float n=fbm(p*26.);float m=texture(uMa,v+(vec2(n,rum(p*40.))-.5)*.012).r;float ch=smoothstep(.16,.46,m);
vec3 net=texture(uImg,k).rgb,bl=vec3(0);for(int i=0;i<10;i++){float a=float(i)*.628+n;bl+=textureLod(uImg,k+vec2(cos(a),sin(a))*(.018+.018*fract(float(i)*.37)),4.3).rgb;}bl/=10.;
vec3 neb=mix(bl,vec3(.90,.94,.95),.34)+(.05*(hs(floor(p*620.))-.5))+.05*(n-.5);
vec3 a=gocc(p+vec2(0,uT*.004),24.,.55,1.),b=gocc(p*1.02+5.,52.,.6,4.);float bordo=smoothstep(.05,.30,m)*(1.-smoothstep(.30,.75,m));vec2 pc=vec2(p.x,p.y-uT*.05*(.5+hs(vec2(floor(p.x*16.),2.))));vec3 cd=gocc(pc,16.,.16,21.);
vec3 g=a.z>0.?a:b;g*=(1.-ch*.88);if(cd.z>0.)g=cd;vec3 c=mix(neb,net,ch);vec3 r=texture(uImg,k-g.xy*.11).rgb;vec3 N=normalize(vec3(g.xy*1.1,1.));r=r*(.80+.5*dot(N.xy,vec2(.25,.6)))+pow(max(dot(N,normalize(vec3(-.5,-.6,.8))),0.),26.)*.9;c=mix(c,r,g.z*(.55+.45*bordo+.3*step(.01,cd.z)));c*=1.-.10*bordo;o=vec4(c,1);}`;
const SPV=`in vec2 a;uniform float uA,uT;uniform vec2 uM;out vec3 w;out vec3 n;out float dz;
float h(vec2 p){float d=length(p-vec2(.2,3.0)),d2=length(p-vec2(-1.1,1.0));return .060*sin(d*11.-uT*2.4)*exp(-d*.55)+.030*sin(d2*9.-uT*1.7)*exp(-d2*.7)+.012*sin(p.x*5.+uT+p.y*3.);}
void main(){vec2 p=vec2((a.x*2.-1.)*4.2,.25+a.y*a.y*7.);float y=h(p),e=.02;n=normalize(vec3(-(h(p+vec2(e,0))-y)/e,1.,-(h(p+vec2(0,e))-y)/e));w=vec3(p.x,y,p.y);
float q=.68+uM.y*.05,c=cos(q),s=sin(q),r=uM.x*.10;vec3 k=vec3(p.x-uM.x*.25,y-1.55,p.y);k=vec3(k.x*cos(r)-k.z*sin(r),k.y,k.x*sin(r)+k.z*cos(r));float Y=k.y*c+k.z*s,Z=-k.y*s+k.z*c;dz=Z;gl_Position=vec4(1.72*k.x/uA*min(1.,.62+uA*.35),1.72*Y,Z-.1,Z);}`;
const SPF=COMUNE+`in vec3 w;in vec3 n;in float dz;out vec4 o;uniform sampler2D uTxt;uniform float uRt,uLa,uT;uniform vec3 uMare,uSu,uChiaro,uLuce;
void main(){vec3 N=normalize(n);vec3 V=normalize(vec3(-w.x*.4,1.3,-w.z));float fr=pow(1.-max(dot(N,V),0.),2.2);vec3 c=mix(uMare,uChiaro,clamp(fr*1.25,0.,1.));vec3 R=normalize(vec3(-.35,.75,.62));c+=uLuce*pow(max(dot(N,normalize(R+V)),0.),70.)*.9;c+=.10*N.z;
vec2 q=vec2(w.x/uLa+.5,(1.42-w.z)/(uLa/uRt*1.35)+.5)+N.xz*vec2(.07,-.10);if(q.x>0.&&q.x<1.&&q.y>0.&&q.y<1.)c=mix(c,uSu,texture(uTxt,q).a);float a=smoothstep(6.4,3.4,w.z);o=vec4(c*a,a);}`;
const LIV=ACQUA+`in vec2 v;out vec4 o;uniform float uA,uLiv,uK;uniform vec3 uMare,uSu;
void main(){vec2 p=vec2(v.x*uA,v.y)*uK;float l=uLiv*uK;float d=p.y-riva(p.x,l);if(d<0.){o=vec4(0,0,0,.12*exp(d*40.));return;}vec2 g=gra(p*.8);vec3 c=uMare*(1.+.03*g.y+.02*g.x)+.10*caust(p*1.4);c=labbro(c,d);o=vec4(c,1);}`;
let P={},M1,MS,TX={};
function prepara(){if(!gl)return;P={apre:prog(VQ,APRE),bolle:prog(VQ,BOLLE),marea:prog(VQ,MAREA),cor:prog(CORV,CORF),fiume:prog(VQ,FIU),vap:prog(VQ,VAP),sp:prog(SPV,SPF),liv:prog(VQ,LIV)};M1=griglia(28,16);MS=griglia(120,120)}
function testi(){if(!gl)return;const k=Math.min(devicePixelRatio||1,2),pal=$('.apre .palco'),ac=$('.acqua');ac.classList.remove('incisa');const r0=pal.getBoundingClientRect(),c=document.createElement('canvas');c.width=r0.width*k;c.height=r0.height*k;const r=ac.getBoundingClientRect();c.getContext('2d').drawImage(incidi(ac,k,'#fff'),(r.left-r0.left)*k,(r.top-r0.top)*k);TX.ap&&gl.deleteTexture(TX.ap.t);TX.ap=trama(c,{pre:true});TX.liv=(r.top-r0.top)/r0.height+.004;TX.top=($('.riva').getBoundingClientRect().bottom-r0.top)/r0.height+.004;ac.classList.add('incisa');
 const fr=$('.frasi'),pp=$$('p',fr);fr.classList.remove('incisa');(TX.fr||[]).forEach(t=>gl.deleteTexture(t.t));TX.fr=pp.map(p=>{pp.forEach(z=>z.toggleAttribute('data-no',z!==p));const t=trama(incidi(fr,Math.min(k,1.5),'#fff'),{pre:true});pp.forEach(z=>z.removeAttribute('data-no'));return t});fr.classList.add('incisa');
 if(!TX.lu){const st=getComputedStyle(B),c=document.createElement('canvas'),x=c.getContext('2d'),fo=`${st.getPropertyValue('--pt')} 200px ${st.getPropertyValue('--tit')}`,s=D.luogo||D.mestiere;x.font=fo;c.width=Math.min(2400,x.measureText(s).width+40);c.height=270;x.font=fo;x.fillStyle='#fff';x.textBaseline='middle';x.fillText(s,20,140,c.width-40);TX.lu=trama(c,{pre:true})}}
// cerchi del dito: ogni vista tiene i suoi
const cerchi=v=>{const a=new Float32Array(32),n=performance.now();for(let i=0;i<8;i++){const g=v.g&&v.g[i];a[i*4+2]=g?(n-g[2])/1000:9;if(g){a[i*4]=g[0];a[i*4+1]=g[1];a[i*4+3]=g[3]}}return a};
let ug=0;const tocca=(e,f)=>{const n=performance.now();if(!f&&n-ug<80)return;ug=n;for(const v of viste)if(v.vede){const r=v.c.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)continue;const S=v.o.box||r.height;(v.g=v.g||[]).unshift([(e.clientX-r.left)/S,(e.clientY-r.top)/S,n,f?1.5:.7]);v.g.length=Math.min(v.g.length,8)}};
addEventListener('pointermove',e=>tocca(e),{passive:true});addEventListener('pointerdown',e=>tocca(e,1),{passive:true});
const piove=(v,t,ogni)=>{if(t-(v.tp||0)>ogni){v.tp=t;(v.g=v.g||[]).unshift([v.a*Math.random(),.15+.7*Math.random(),performance.now(),.8]);v.g.length=Math.min(v.g.length,8)}};
const blo=[],semi=[[.2,.30,.20],[.74,.22,.17],[.45,.52,.24],[.86,.60,.18],[.12,.72,.2],[.6,.86,.22]];let tutto=false,pieno=0,ma,mx,mt,ml=0,mpos=null,liv=1.05,livT=1.0,liveM=.9;
const scene={
 apre(v,t){const s=sp('#inizio').s,im=foto('dopo');if(!im)return false;piove(v,t,3.4);const e=liscio(.12,1,s);usa(P.apre,{uImg:im,uZ:prof(),uTxt:TX.ap,uA:v.a,uAi:im.a,uLiv:mix(TX.liv,-.2,e),uTop:TX.top,uPiega:1+Math.min(2,Math.abs(velo)*2),uM:[dito.x,dito.y],uMare:C.mare,uSu:C.su,uFondo:C.fondo,uG:cerchi(v),uT:t});stendi(QUADRO)},
 bolle(v,t,dt){const a=foto('prima'),b=foto('dopo');if(!a||!b)return false;const s=sp('#prima-dopo').s,A=v.a,B3=new Float32Array(48),m=Math.min(1,.55+A*.4);semi.forEach((q,i)=>{const k=liscio(.02+i*.09,.30+i*.10,s);B3.set([A*q[0]+.02*Math.sin(t*.7+i*2),q[1]*.8+.02*Math.cos(t*.6+i),q[2]*k*m*(1+.05*Math.sin(t+i))],i*3)});
  blo.forEach((q,i)=>{q[2]=mix(q[2],q[3],1-Math.exp(-dt*5));q[3]*=1-dt*.05;B3.set([q[0],q[1],q[2]],18+i*3)});pieno=mix(pieno,tutto||s>.86?1:0,1-Math.exp(-dt*(tutto||s>.86?1.6:4)));
  usa(P.bolle,{uP1:a,uP2:b,uZ:prof(),uA:A,uAi:a.a,uAi2:b.a,uPieno:pieno,uM:[dito.x,dito.y],uB:B3,uG:cerchi(v),uT:t});stendi(QUADRO)},
 marea(v,t){const n=TX.fr.length,k=lim(sp('#manifesto').s*(n-1)*1.12+0,0,n-1.001),i=Math.floor(k),u=liscio(.30,1,k-i);piove(v,t,2.6);const F=[[C.chiaro,C.ink],[C.mare,C.su],[C.luce,C.sul]],a=F[i%3],b=F[(i+1)%3];usa(P.marea,{uT1:TX.fr[i],uT2:TX.fr[Math.min(n-1,i+1)],uA:v.a,uLiv:mix(1.1,-.1,u),uV:lim(Math.abs(velo)*.5),uC1:a[0],uI1:a[1],uC2:b[0],uI2:b[1],uG:cerchi(v),uT:t});stendi(QUADRO)},
 corrente(v,t,dt){const b=bin.getBoundingClientRect(),W=v.c.clientWidth,A=v.c.clientHeight,x=bin.scrollLeft;v.vx=mix(v.vx||0,(x-(v.sx??x))/Math.max(dt,.008)/W,.2);v.sx=x;const l=['dopo','d1','d3','d2','prima','dopo'];let ok=false;posti.forEach((e,i)=>{const r=e.getBoundingClientRect(),X=r.left-b.left;if(X>W*1.2||X+r.width<-W*.2)return;const im=foto(l[i%6]);if(!im)return;ok=true;const g=cerchi(v);for(let j=0;j<8;j++){g[j*4]=(g[j*4]*A-X)/r.height*1.2;g[j*4+1]=(g[j*4+1]*A-(r.top-b.top))/r.height*1.2}
   usa(P.cor,{uImg:im,uR:[X,r.top-b.top,r.width,r.height],uW:[W,A],uT:t,uV:lim(v.vx*.5+velo*.25,-1,1),uAi:im.a,uX:(X+r.width/2)/W-.5,uZo:i==5?.55:.84,uG:g});stendi(M1)});if(!ok)return false},
 fiume(v,t){const im=foto('d1');if(!im)return false;const V=innerHeight,o=sp('#metodo'),S=(scrollY-o.y)/V,A=v.a;usa(P.fiume,{uImg:im,uA:A,uAi:im.a,uS:S,uY0:fi.y0,uL:fi.l,uIni:fi.ini,uFin:Math.max(fi.ini+.02,mix(fi.ini,fi.fin,lim((S+.66-fi.ini)/(fi.fin-.36-fi.ini)))),uW:A>1?.19:.088+A*.02,uMare:C.mare,uG:cerchi(v),uT:t});stendi(QUADRO)},
 vapore(v,t,dt){const im=foto('d2');if(!im)return false;if(!ma){ma=document.createElement('canvas');ma.width=112;ma.height=Math.round(112/v.a);mx=ma.getContext('2d');mx.fillStyle='#000';mx.fillRect(0,0,ma.width,ma.height);mt=trama(ma)}
  if(t-ml>.1){ml=t;mx.fillStyle='rgba(0,0,0,.035)';mx.fillRect(0,0,ma.width,ma.height)}const au=performance.now()-(v.tk||-9e9)>2600;let p=null;const z=sp('#dettaglio').z;if(au&&z>.3)p=[.5+.36*Math.sin(t*1.5),.34+.24*Math.sin(t*.47)];if(!au)p=v.mp;const w=ma.width,h=ma.height;if(p){const q=mpos||p;mx.strokeStyle='#fff';mx.lineCap='round';mx.lineWidth=w*(au?.17:.24);mx.globalAlpha=.7;mx.beginPath();mx.moveTo(q[0]*w,q[1]*h);mx.lineTo(p[0]*w,p[1]*h);mx.stroke();mx.globalAlpha=1}mpos=p;
  gl.bindTexture(gl.TEXTURE_2D,mt.t);gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,false);gl.texSubImage2D(gl.TEXTURE_2D,0,0,0,gl.RGBA,gl.UNSIGNED_BYTE,ma);gl.generateMipmap(gl.TEXTURE_2D);usa(P.vap,{uImg:im,uMa:mt,uA:v.a,uAi:im.a,uT:t,uTin:C.chiaro,uG:cerchi(v)});stendi(QUADRO)},
 specchio(v,t){const x=TX.lu,A=v.a,la=Math.min(A*1.9,2.9);gl.enable(gl.DEPTH_TEST);usa(P.sp,{uA:A,uT:t,uM:[dito.x,dito.y],uTxt:x,uRt:x.a,uLa:la,uMare:C.mare,uSu:C.su,uChiaro:C.chiaro,uLuce:C.luce});stendi(MS);gl.disable(gl.DEPTH_TEST)},
 livello(v,t,dt){liv=mix(liv,livT,1-Math.exp(-dt*1.8));usa(P.liv,{uA:v.a,uLiv:liv,uK:v.c.clientHeight/innerHeight,uMare:C.chiaro,uSu:C.su,uG:cerchi(v),uT:t});stendi(QUADRO)},
 mare(v,t){const im=foto('dopo');if(!im)return false;const s=sp('#contatti').s;piove(v,t,3);liveM=mix(.92,.235,liscio(0,.85,s));usa(P.apre,{uImg:im,uZ:prof(),uTxt:VUOTA,uA:v.a,uAi:im.a,uLiv:liveM,uTop:-1,uPiega:1,uM:[dito.x,dito.y],uMare:C.mare,uSu:C.su,uFondo:C.fondo,uG:cerchi(v),uT:t});stendi(QUADRO)}};
const bin=$('.binario'),posti=$$('.posto'),fi={y0:1,l:.84,ini:.3,fin:4},va=$('#vasca'),ap=$('#appannato'),giu=$('.riva-giu');
const mb=e=>{if(!e.isPrimary)return;const r=va.getBoundingClientRect(),x=(e.clientX-r.left)/r.height,y=(e.clientY-r.top)/r.height,u=blo[0];if(u&&Math.hypot(u[0]-x,u[1]-y)<.07&&e.type!=='pointerdown')return;blo.unshift([x,y,.02,.15]);blo.length=Math.min(blo.length,10)};va.addEventListener('pointermove',mb,{passive:true});va.addEventListener('pointerdown',mb,{passive:true});
const mv=e=>{const r=ap.getBoundingClientRect(),v=viste.find(x=>x.c.id==='v-vapore');if(!v)return;if(performance.now()-(v.tk||0)>400||e.type==='pointerdown')mpos=null;v.tk=performance.now();v.mp=[(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height]};ap.addEventListener('pointermove',mv,{passive:true});ap.addEventListener('pointerdown',mv,{passive:true});
$('#allaga').onclick=e=>{tutto=!tutto;if(!tutto)blo.length=0;e.currentTarget.setAttribute('aria-pressed',tutto);e.currentTarget.textContent=tutto?'Torna al prima':'Mostra tutto il dopo';if(!gl)va.classList.toggle('x',tutto)};
// lettere che galleggiano
const onde=$$('.onde').map(h=>{const s=h.textContent;h.setAttribute('aria-label',s);h.textContent='';const L=[];s.split(' ').forEach((w,i)=>{if(i)h.append(' ');const a=document.createElement('span');a.className='w';a.ariaHidden='true';for(const c of w){const l=document.createElement('span');l.className='l';l.textContent=c;a.append(l);L.push(l)}h.append(a)});return{h,L,y:0,a:0}});
// passaggi liquidi: il bordo alto delle sezioni è un'onda viva
const bordi=['.bolle','.marea','.vapore','.modulo','.domande','.mare'].map(s=>$(s)).concat($$('.strato')).map(e=>({e,on:false}));const ST=document.createElement('style');ST.textContent='.mv .bolle,.mv .marea,.mv .vapore,.mv .modulo,.mv .domande,.mv .mare{margin-top:-46px;position:relative}';document.head.append(ST);
const sassi=$$('.sasso').map(e=>({e,x:0,y:0,vx:0,vy:0}));
passi.push((t,dt)=>{if(FERMO)return;const V=innerHeight,W=innerWidth,y=scrollY;
 for(const o of onde){const r=o.y-y;if(r>V*1.1||r<-V*.6)continue;const k=1-liscio(1.02,.62,r/V),e=.045+Math.min(.12,Math.abs(velo)*.06);o.L.forEach((l,i)=>{const f=i*.62-t*1.9;l.style.transform=`translateY(${(Math.sin(f)*e+k*(.9+.5*Math.sin(i*2.1))).toFixed(3)}em) rotate(${(Math.cos(f)*e*70+k*24*Math.sin(i*1.7)).toFixed(1)}deg)`})}
 for(const b of bordi){const r=b.e.getBoundingClientRect(),vis=r.top<V+60&&r.top>-60;if(!vis){if(b.on){b.e.style.clipPath='';b.on=false}continue}b.on=true;const a=11+Math.min(20,Math.abs(velo)*14),N=W>900?44:22;let s='';for(let i=0;i<=N;i++){const x=i/N*W;s+=`${x.toFixed(0)}px ${(23+Math.sin(x*.0115+t*1.7)*a*.72+Math.sin(x*.026-t*2.3)*a*.32).toFixed(1)}px,`}b.e.style.clipPath=`polygon(${s}100% 100%,0 100%)`}
 if(sp('#servizi').v){const att=performance.now()-dito.vivo<900;sassi.forEach((o,i)=>{const op=o.e.open;let fx=0,fy=0;if(att&&!op){const cx=o.cx-0+o.x,cy=o.cy-y+o.y,dx=cx-dito.px,dy=cy-dito.py,d=Math.hypot(dx,dy)+1,f=Math.max(0,1-d/150);fx=dx/d*f*2600;fy=dy/d*f*2600}const gx=op?0:Math.sin(t*.8+i*2.3)*5,gy=op?0:Math.cos(t*.9+i*1.7)*6-lim(velo*14,-13,13)*(1+(i%3)*.4);o.vx+=(fx+(gx-o.x)*60-o.vx*7)*dt;o.vy+=(fy+(gy-o.y)*60-o.vy*7)*dt;o.x+=o.vx*dt;o.y+=o.vy*dt;o.e.style.transform=`translate(${o.x.toFixed(1)}px,${o.y.toFixed(1)}px) rotate(${(o.vx*.02+Math.sin(t*.7+i)*1.1).toFixed(2)}deg)`})}
 if(sp('#domande').v)dom.forEach((e,i)=>{const r=(e.Y-y)/V;e.style.setProperty('--x',((1-liscio(1.02,.7,r))*(i%2?70:-70)+Math.sin(t*1.1+i)*2).toFixed(1)+'px')});
 if(gl&&sp('#contatti').v){giu.style.transform=`translateY(${((liveM-.235)*V).toFixed(1)}px)`;num.style.transform=`rotate(${(Math.sin(t*1.1)*1.1).toFixed(2)}deg)`}});
const dom=$$('.domande details'),num=$('.numerone');
function impagina(){adatta();stringi(giu,()=>giu.offsetHeight>innerHeight+1);const V=innerHeight,y=scrollY;$$('.strato').forEach(e=>e.style.setProperty('--alto',Math.min(0,V-e.offsetHeight)+'px'));onde.forEach(o=>o.y=o.h.getBoundingClientRect().top+y);sassi.forEach(o=>{const e=o.e,r=e.getBoundingClientRect();o.cx=r.left+r.width/2-o.x;o.cy=r.top+r.height/2+y-o.y});dom.forEach(e=>e.Y=e.getBoundingClientRect().top+y);misura();
 const m=$('#metodo').getBoundingClientRect(),a=$$('.ansa').map(e=>e.getBoundingClientRect());fi.y0=(a[0].top+a[0].height/2-m.top)/V;fi.l=a[0].height/V;fi.ini=($('.rive h2').getBoundingClientRect().bottom-m.top)/V+.03;fi.fin=m.height/V+.3}
modulo('#modulo',v=>{const t=v('tipo'),a=v('ambiente'),g=v('grandezza'),q=v('quando'),n=[t,a,g,q].filter(Boolean).length;livT=[.94,.72,.48,.22,-.1][n];let m='Ciao, ';m+=t?`ho bisogno di questo: ${t.toLowerCase()}`:'vorrei parlarti di un lavoro';if(a)m+=`. Dove: ${a.toLowerCase()}`;if(g)m+=`. Quanto: ${g.toLowerCase()}`;if(q)m+=`. Quando: ${q.toLowerCase()}`;return m+(D.luogo?`. Zona ${D.luogo}.`:'.')});
(document.fonts?Promise.race([document.fonts.ready.then(()=>Promise.all([document.fonts.load(`${getComputedStyle(B).getPropertyValue('--pt')} 40px ${getComputedStyle(B).getPropertyValue('--tit')}`),document.fonts.load(`600 20px ${getComputedStyle(B).getPropertyValue('--txt')}`)])),new Promise(r=>setTimeout(r,2500))]):Promise.resolve()).catch(()=>0).then(()=>{prepara();const tutto2=()=>{impagina();if(gl){colori();testi()}};tutto2();for(const k in scene)vista('#v-'+k,scene[k],k==='livello'?{k:.5}:{});if(!FERMO)requestAnimationFrame(giro);
 let w=innerWidth,h=innerHeight,q;addEventListener('resize',()=>{if(innerWidth===w&&Math.abs(innerHeight-h)<140)return;w=innerWidth;h=innerHeight;clearTimeout(q);q=setTimeout(tutto2,160)});new ResizeObserver(()=>impagina()).observe($('main'))});
