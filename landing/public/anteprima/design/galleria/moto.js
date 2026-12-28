(()=>{'use strict';
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)],B=document.body,DS=B.dataset,cl=(x,a=0,b=1)=>x<a?a:x>b?b:x,mix=(a,b,t)=>a+(b-a)*t,ss=(a,b,x)=>{x=cl((x-a)/(b-a));return x*x*(3-2*x)},css=(e,k,v)=>e.style.setProperty(k,v);
const fermo=matchMedia('(prefers-reduced-motion:reduce)').matches,sala=$('.sala'),scena=$('.scena'),cv=$('canvas',scena),mondo=$('.mondo'),vin=$('.vinile'),dida=$$('.dida'),sten=$$('.stendardo'),rest=$('.restauro'),testa=$('.testa');
const col=n=>{const c=getComputedStyle(B).getPropertyValue(n).trim();return[1,3,5].map(i=>parseInt(c.substr(i,2),16)/255)};
let gl=null;if(!fermo)try{gl=cv.getContext('webgl2',{antialias:true,alpha:false,powerPreference:'high-performance'})}catch(e){}
const mx=innerWidth>=innerHeight*1.05;
/* ---------- mondo 3D ---------- */
let G=null;
function statica(){if(B.classList.contains('statica'))return;B.classList.add('statica');sala.style.height='';const im=[DS.d1,DS.dopo,DS.d2,DS.dopol,DS.d3,DS.prima].map(x=>x||DS.dopo);const p=(e,s)=>{if(!s)return;const i=new Image;i.src=s;i.alt='Immagine illustrativa';i.loading='lazy';e.prepend(i)};p(vin,DS.dopo);dida.forEach((e,i)=>p(e,im[i%6]))}
const VS=`#version 300 es
in vec3 p;in vec3 n;in vec2 t;uniform mat4 V,M;uniform vec3 S;out vec3 w,N;out vec2 u;out vec3 l;void main(){l=p*S;vec4 q=M*vec4(l,1.);w=q.xyz;N=mat3(M)*n;u=t;gl_Position=V*q;}`;
const FN=`float h(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float ns(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fb(vec2 p){return ns(p)*.5+ns(p*2.1)*.27+ns(p*4.3)*.15+ns(p*9.1)*.08;}`;
const FS=`#version 300 es
precision highp float;in vec3 w,N,l;in vec2 u;out vec4 o;uniform int K;uniform vec3 C,A,E;uniform vec4 R[12];uniform float Z[12];uniform int Q;uniform float U,X,D;uniform vec4 J[8];uniform int QJ;
${FN}
float er(float x){float s=sign(x),a=abs(x);x=1.+(.278393+(.230389+.078108*(a*a))*a)*a;x*=x;return s-s/(x*x);}
float bs(vec2 p,vec2 c,vec2 hs,float s){vec2 a=(p-c+hs)/(s*1.414),b=(p-c-hs)/(s*1.414);return .25*(er(a.x)-er(b.x))*(er(a.y)-er(b.y));}
void main(){vec3 c=C;vec3 v=normalize(E-w);float al=1.;vec2 m=w.xy/U;
if(K==0){ // muro con luci e ombre delle opere
 float L=.885,sh=0.;for(int i=0;i<Q;i++){vec4 r=R[i];vec2 d=(w.xy-r.xy)/U;float hw=r.z/U,hh=r.w/U;if(abs(d.x)>hw+3.)continue;
  float up=(hh+1.15-d.y);float cone=exp(-pow(d.x/(hw*.75+.28+max(up,0.)*.24),2.)*1.5)*smoothstep(-.1,.55,up)*exp(-max(up-1.,0.)*.34);L+=cone*.19*Z[i];
  sh+=bs(w.xy,r.xy-vec2(0.,.085*U),r.zw,.045*U)*.5*Z[i]+bs(w.xy,r.xy-vec2(0.,.2*U),r.zw*vec2(1.02,1.),.15*U)*.34*Z[i]+bs(w.xy,r.xy,r.zw,.02*U)*.35;}
 L*=1.-min(sh,.82);L*=.80+.20*smoothstep(0.,.5,w.y/U);L*=.9+.1*smoothstep(0.,.06,w.y/U);
 float gr=fb(m*26.)-.5;c=C*L*(1.+gr*.022);c*=mix(vec3(1.),vec3(1.035,1.,.95),clamp((L-.88)*1.6,0.,1.));if(w.y<.09*U)c*=.93;if(abs(w.y-.09*U)<.004*U)c*=.72;}
else if(K==1){ // pavimento lucido
 vec2 f=w.xz/U;float g=fb(f*1.4)+.5*fb(f*7.);c=C*(.80+.16*g);vec2 j=abs(fract(f/vec2(2.4,1.6))-.5);float jj=min((.5-j.x)*2.4,(.5-j.y)*1.6);c*=mix(.72,1.,smoothstep(.002,.007,jj));
 c*=.62+.38*smoothstep(0.,1.1,f.y);float fr=pow(1.-max(v.y,0.),3.);al=mix(.80,.34,fr);al=mix(al,1.,(g-.6)*.12);
 for(int i=0;i<QJ;i++){vec4 r=J[i];c*=1.-.72*bs(w.xz,r.xy,r.zw,.10*U);al=mix(al,1.,.5*bs(w.xz,r.xy,r.zw,.06*U));}
 c+=fr*.10;}
else if(K==2){ // soffitto luminoso
 vec2 f=w.xz/U;vec2 q=abs(fract(f/vec2(1.5,1.7))-.5);float b=smoothstep(.46,.43,max(q.x,q.y));c=mix(vec3(.80),vec3(1.12,1.1,1.05)*(.75+.25*X),b);}
else if(K==3){ // cornici, panca, faretti
 float g=fb(vec2(l.x+l.y,l.z)/U*vec2(9.,60.))+fb((l.xy+l.z)/U*vec2(80.,80.))*.2;c=C*(.82+.36*g);vec3 L=normalize(vec3(-.25,.92,.55));vec3 nn=normalize(N);float df=max(dot(nn,L),0.);float sp=pow(max(dot(nn,normalize(L+v)),0.),38.);c=c*(.42+.75*df*mix(.35,1.,X))+sp*.32*X;c+=A*0.;}
else{ // setti colorati e porte
 float L=.74+.20*abs(N.x)+.30*max(N.z,0.)+.1*max(N.y,0.);if(N.y<-.5)L=.5;L*=.80+.20*smoothstep(0.,.5,w.y/U);L+=.14*exp(-pow((w.y/U-2.6)/1.3,2.));vec2 q=abs(N.x)>.5?w.zy:w.xy;c=C*L*(1.+(fb(q/U*26.)-.5)*.022);if(w.y<.09*U)c*=.92;}
c*=mix(.10,1.,X);float fog=smoothstep(2.,22.,length(E-w)/U);c=mix(c,A*(.25+.75*X),fog*D);c+=(h(gl_FragCoord.xy*.71)-.5)/255.*1.6;o=vec4(c,al);}`;
const FP=`#version 300 es
precision highp float;in vec3 w,N,l;in vec2 u;out vec4 o;uniform sampler2D a,b,d,m;uniform vec4 F;uniform vec2 H;uniform float mt,rl,X,bi,vl,sw,asp,tm;uniform vec3 E;uniform vec2 of;
${FN}
void main(){vec2 q=u;vec2 pz=(q-.5)*H; // coordinate in px
 vec2 hs=H*.5-mt;vec2 e=hs-abs(pz);float in_=min(e.x,e.y);vec3 c;float ed=min(H.x*.5-abs(pz.x),H.y*.5-abs(pz.y));
 vec3 pas=vec3(0.);float mk=mt>0.?smoothstep(-.6,.6,in_/max(fwidth(in_),1e-4)):1.;if(mt>0.){c=vec3(.965,.957,.94)*(1.+(fb(pz*.35)-.5)*.03);float bev=smoothstep(-3.,-2.,in_);c=mix(c,vec3(1.)*(pz.y>hs.y-2.?1.02:.80),bev*.8);pas=c;}
 {vec2 t=(pz/(hs*2.)+.5);vec2 k=F.xy+clamp(t,0.,1.)*F.zw;
  if(rl>0.){vec2 dir=of*rl;vec2 k0=k;float z=0.;for(int i=0;i<5;i++){z=texture(d,k0).r-.45;k0=k-dir*z;}k=clamp((k0-.5)*.965+.5,.002,.998);
   vec3 A=texture(a,k,bi).rgb,P=texture(b,k,bi).rgb;float M=texture(m,t).r;float ln=t.y*.75+t.x*.35+(fb(t*vec2(5.,8.))-.5)*.22;float s=1.-smoothstep(sw-.03,sw+.03,ln);float g=clamp(max(smoothstep(.2,.65,M+(fb(t*22.)-.5)*.25),s),0.,1.);
   float r=(1.-g)*vl;vec3 old=P*vec3(1.02,.98,.9);c=mix(A,old,r);float ei=r*(1.-r)*4.;c+=ei*.22*vec3(1.,.93,.8);c*=1.-.25*smoothstep(.0,.6,ei)*step(.5,r);}
  else c=texture(a,k,bi).rgb;
  c=pow(c,vec3(.96));c=mix(pas,c,mk);}
 float up=(H.y*.5+pz.y);float sh=1.-.55*exp(-max(up,0.)/(H.y*.022+4.))-.25*exp(-ed/5.);c*=mix(1.,sh,step(.01,mt+rl+1.));
 vec3 v=normalize(E-w);float gl=pow(max(0.,1.-abs((u.x-.5)*1.1+(u.y-.5)*.55-v.x*1.5+.62)*3.6),2.);c+=gl*.075*X;
 c*=mix(.13,1.06,X);o=vec4(c,1.);}`;
function initGL(){const sh=(t,s)=>{const x=gl.createShader(t);gl.shaderSource(x,s);gl.compileShader(x);if(!gl.getShaderParameter(x,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(x));return x},pr=(v,f)=>{const p=gl.createProgram();gl.attachShader(p,sh(gl.VERTEX_SHADER,v));gl.attachShader(p,sh(gl.FRAGMENT_SHADER,f));['p','n','t'].forEach((k,i)=>gl.bindAttribLocation(p,i,k));gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));const c={};return{p,u:k=>k in c?c[k]:c[k]=gl.getUniformLocation(p,k)}};
 const S=pr(VS,FS),P=pr(VS,FP);const v=[];const f=(n,a,b)=>{const o=n.map(x=>x*.5),q=(s,t)=>o.map((x,i)=>x+a[i]*s*.5+b[i]*t*.5);[[-1,-1],[1,-1],[1,1],[-1,-1],[1,1],[-1,1]].forEach(([s,t])=>v.push(...q(s,t),...n,(s+1)/2,(1-t)/2))};
 f([0,0,1],[1,0,0],[0,1,0]);f([0,0,-1],[-1,0,0],[0,1,0]);f([1,0,0],[0,0,-1],[0,1,0]);f([-1,0,0],[0,0,1],[0,1,0]);f([0,1,0],[1,0,0],[0,0,-1]);f([0,-1,0],[1,0,0],[0,0,1]);
 const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(v),gl.STATIC_DRAW);[3,3,2].reduce((o,n,i)=>{gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,n,gl.FLOAT,false,32,o);return o+n*4},0);
 const an=gl.getExtension('EXT_texture_filter_anisotropic');
 const tex=s=>{const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([205,198,188,255]));if(s){const i=new Image;i.onload=()=>{try{gl.bindTexture(gl.TEXTURE_2D,t);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,i);gl.generateMipmap(gl.TEXTURE_2D);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);[gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T].forEach(k=>gl.texParameteri(gl.TEXTURE_2D,k,gl.CLAMP_TO_EDGE));if(an)gl.texParameterf(gl.TEXTURE_2D,an.TEXTURE_MAX_ANISOTROPY_EXT,4);t.ok=1;sporco=1}catch(e){if(!G.rotto){G.rotto=1;statica()}}};i.src=s}return t};
 G={S,P,tex,T:{dopo:tex(mx?DS.dopol:DS.dopo),prima:tex(mx?DS.priml:DS.prima),prof:tex(mx?DS.profl:DS.prof),d1:tex(DS.d1||DS.dopo),d2:tex(DS.d2||DS.dopo),d3:tex(DS.d3||DS.dopo),nero:tex()}};
 G.mc=document.createElement('canvas');G.mc.width=mx?192:128;G.mc.height=mx?120:192;G.mx=G.mc.getContext('2d');G.mt=gl.createTexture();masc();gl.enable(gl.DEPTH_TEST)}
function masc(){gl.bindTexture(gl.TEXTURE_2D,G.mt);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,G.mc);[[gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE]].forEach(a=>gl.texParameteri(gl.TEXTURE_2D,...a))}
let W=0,H=0,f=0,U=0,Lt={},chiavi=[],opere=[],sporco=1,sporcoM=0,dprS=1;
const FOV=Math.tan(23*Math.PI/180);
function impagina(){W=scena.clientWidth;H=scena.clientHeight;if(!gl||!G||G.rotto)return;const w=W>=900&&W>H;dprS=Math.min(devicePixelRatio||1,2)*(G.q||1);cv.width=W*dprS;cv.height=H*dprS;f=H/2/FOV;U=f/3.2;css(scena,'perspective',f+'px');
 const E=w?.52*H:.45*H,cy=.60*H;let mh=w?.60*H:.66*H,mw=mh*(w?1.6:2/3);if(!w&&mw>W*.96){mw=W*.96;mh=mw*1.5}
 const zH=w?1.62*f:1.86*f,hy=.665*H,hx=w?-.27*W*1.62:0;opere=[{x:0,y:cy,w:mw,h:mh,mt:0,fr:.055*U,c:[.045,.04,.036],t:G.T.dopo,main:1,s:0,F:[0,0,1,1]}];
 css(vin,'--s',1);const vs=zH/f;vin._t=w?`translate3d(${hx-.455*W*vs}px,${-(cy+mh*.5)}px,1px) scale(${vs})`:`translate3d(${-.5*Math.min(W*.88,360)*vs-(W*.06-0)*0}px,${-(cy+mh/2+.055*U+16*vs)}px,1px) scale(${vs}) translateY(-100%)`;
 vin.style.transform=vin._t;
 const L=dida.length,sp=w?.74*W:1.12*W;let x0=w?mw*.5+.62*W:mw*.5+.78*W;
 const DP=mx?[[.02,.1,.36,.72],[.5,.18,.42,.525*1.0]]:[[.0,.18,.62,.5167],[.36,.34,.64,.533]];
 const v=[{t:'d1',a:.8,k:1,mt:.10,c:[.045,.04,.036]},{t:'dopo',a:w?.8:.8,k:.92,mt:.15,c:[.55,.38,.22],F:DP[0]},{t:'d2',a:.8,k:1.04,mt:0,c:[.55,.38,.22]},{t:'dopo',a:.8,k:.84,mt:.17,c:[.045,.04,.036],F:DP[1]},{t:'d3',a:.8,k:1,mt:.09,c:[.72,.71,.69]},{t:'prima',a:.8,k:.9,mt:.14,c:[.045,.04,.036],F:DP[1]}];
 const xs=[];dida.forEach((e,i)=>{const o=v[i%6],x=x0+i*sp;xs.push(x);let h=(w?.56:.385)*H*o.k,wd=h*o.a;const px=w?x-.13*W:x,py=w?E+.03*H+(i%2?.02:-.01)*H:E+.5*H-(H<700?82:96)-.385*H*.5;opere.push({x:px,y:py,w:wd,h,mt:o.mt*wd,fr:(o.mt?.026:.045)*U,c:o.c,t:G.T[o.t],F:o.F||[0,0,1,1],s:0});
  const dx=w?px+wd/2+.05*W:x-Math.min(W*.8,330)/2,dy=w?py-.0*H:py-.385*H*.5-(H<700?22:30);e.style.transform=e._t=`translate3d(${dx}px,${-dy}px,2px)`;e._x=x});
 const xt=xs[L-1]+(w?.75:1.05)*W,LL=1.75*f;Lt={E,cy,mw,mh,zH,xt,LL,f,w,x0,sp,porte:[],pan:[[0,.62*f*(w?.55:1.05)]]};
 const near=Math.max(f*mh/(1.05*H),0,f*mw/(W*1.05)<f*mh/(1.05*H)?0:0);const zi=Math.min(f*mh/(1.04*H),f*mw/(1.04*W));
 const sb=sten[0]?sten[0].offsetWidth:300,sH=sten[0]?sten[0].offsetHeight:500;const stt=[];sten.forEach((e,k)=>{const bx=xt+f*1.12+k*LL,o=(k%2?1:-1)*(w?.16*W:.13*W);const top=E+sH/2-(w?0:.012*H);e.style.transform=e._t=`translate3d(${bx}px,${-top}px,${f+o-sb/2}px) rotateY(-90deg)`;e.style.transformOrigin='0 0';e._x=bx;e._o=o;stt.push([bx,o]);Lt.porte.push(bx+.42*f)});
 // il muro di fondo, pieno e colorato, chiude la fuga di porte
 const xf=stt[stt.length-1][0]+2.1*f;Lt.xf=xf;const zc=f;
 [[-.9,.33],[.6,.5],[1.9,.4]].forEach(([a,k],i)=>opere.push({x:xt+a*f,y:E+.18*H,w:k*H*.8,h:k*H,mt:.1*k*H*.8,fr:.03*U,c:[.045,.04,.036],t:[G.T.d2,G.T.d3,G.T.d1][i],F:[0,0,1,1],s:1}));
 stt.forEach(([bx],k)=>[0,1].forEach(s=>opere.push({x:bx+f*(.95),y:E+.16*H,w:.36*H*.8,h:.36*H,mt:.035*H,fr:.03*U,c:k%2?[.55,.38,.22]:[.045,.04,.036],t:[G.T.d1,G.T.d2,G.T.d3,G.T.dopo][(k+s)%4],F:[0,0,1,1],s})));
 const K=[];let at=0;const a=(d,x,y,z,yw,e)=>{at+=d;K.push({at,x,y,z,yw,...e})};
 a(0,hx,hy,zH,0,{});a(.25,hx,hy,zH,0,{});Lt.tA=[at];a(.95,0,cy,zi,0,{});Lt.tA.push(at);a(1.25,0,cy,zi,0,{});Lt.tA.push(at);
 a(.75,xs[0],E,f,0,{});a(.2,xs[0],E,f,0,{});for(let i=1;i<L;i++){a(.5,xs[i],E,f,0,{g:1});a(.24,xs[i],E,f,0,{})}
 a(.65,xt,E,f,Math.PI/2,{});stt.forEach(([bx,o],k)=>{a(.3,bx-f,E,zc+o,Math.PI/2,{});a(.34,bx-f+.03*f,E,zc+o,Math.PI/2,{});a(.42,bx-.05*f,E,zc-o*(w?1.15:1.5),Math.PI/2,{})});
 a(.5,xf-.32*f,E,zc,Math.PI/2,{});a(.15,xf-.25*f,E,zc,Math.PI/2,{});chiavi=K;Lt.fine=at;const y=sala.getBoundingClientRect();sala.style.height=(at+1)*H+'px';sporco=1}
function stato(t){const K=chiavi;let i=0;while(i<K.length-2&&t>K[i+1].at)i++;const a=K[i],b=K[i+1],q=cl((t-a.at)/(b.at-a.at)),e=q*q*q*(q*(q*6-15)+10)*.55+ss(0,1,q)*.45,r={};for(const k of['x','y','z','yw'])r[k]=mix(a[k],b[k],e);const pass=Math.sin(q*Math.PI);if(b.g){r.yw+=pass*.24;r.z+=pass*.10*f;r.y+=Math.sin(q*Math.PI*4)*.004*H*pass}r.q=q;return r}
const ptr={x:0,y:0,tx:0,ty:0};
function matr(c){const cy=Math.cos(c.yw),sy=Math.sin(c.yw),cp=Math.cos(c.p),sp=Math.sin(c.p);const r=[cy,0,sy],b=[-sy,0,cy];const R=[r,[sp*b[0]*1,cp,sp*b[2]],[cp*b[0],-sp,cp*b[2]]];const T=R.map(q=>-(q[0]*c.x+q[1]*c.y+q[2]*c.z));return{R,T}}
let tt=0,luce=0,t0=0,vis=true,sweep=0;
function disegna(t,ora){const c=stato(t);const inside=ss(Lt.tA[0]+.6,Lt.tA[1],t)*(1-ss(Lt.tA[2],Lt.tA[2]+.4,t)),amp=mix(1,.0,inside);c.x+=ptr.x*.07*U*3*amp;c.y+=ptr.y*.04*U*3*amp;const k=t<Lt.tA[1]?0:1;c.yw-=ptr.x*.035*amp;c.p=0;
 const{R,T}=matr(c);mondo.style.transform=`translateZ(${f}px) matrix3d(${R[0][0]},${-R[1][0]},${R[2][0]},0,${-R[0][1]},${R[1][1]},${-R[2][1]},0,${R[0][2]},${-R[1][2]},${R[2][2]},0,${T[0]},${-T[1]},${T[2]},1)`;
 const vo=ss(Lt.tA[0]+.05,Lt.tA[0]+.62,t);vin.style.opacity=(1-vo)*luce;vin.style.visibility=vo>=1?'hidden':'visible';
 dida.forEach(e=>{const v=Math.abs(e._x-c.x)<W*1.5&&c.yw<1.2&&t>Lt.tA[2]-.1;e.style.visibility=v?'visible':'hidden'});
 sten.forEach(e=>{const d=(e._x-c.x)/f,v=c.yw>.35?ss(1.9,1.25,d)*ss(.36,.66,d):0;e.style.opacity=v;e.style.visibility=v>.01?'visible':'hidden'});
 rest.style.opacity=inside*ss(Lt.tA[1]-.1,Lt.tA[1],t);testa.classList.toggle('chiara',inside>.5||t>Lt.fine-(mx?1.2:1.75));
 const n=.03*f,fr=40*f,sx=f/(W/2),sy=f/(H/2);const pv=fl=>{const m=[];for(let j=0;j<4;j++){const q=j<3?[R[0][j],R[1][j],R[2][j]]:T;const s=j==1&&fl?-1:1;const X=q[0]*s,Y=q[1]*s,Zz=q[2]*s;m.push(X*sx,Y*sy,Zz*(fr+n)/(n-fr)+(j==3?2*fr*n/(n-fr):0),-Zz)}return new Float32Array(m)};
 gl.viewport(0,0,cv.width,cv.height);const mu=G.mu||(G.mu=col('--muro')),ac=G.ac||(G.ac=col('--acc'));gl.clearColor(mu[0]*.8,mu[1]*.8,mu[2]*.8,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
 const S=G.S,P=G.P,hc=4*U,x1=-9*U,x2=Lt.xf+U;const eye=[c.x,c.y,c.z];const vic=opere.filter(o=>Math.abs(o.x-c.x)<(c.yw>.2?9:4.5)*f);
 const M=(x,y,z,ro)=>ro?[-1,0,0,0,0,1,0,0,0,0,-1,0,x,y,z,1]:[1,0,0,0,0,1,0,0,0,0,1,0,x,y,z,1];
 const box=(x,y,z,a,b,d,c,K,ro)=>{gl.uniformMatrix4fv(S.u('M'),false,M(x,y,z,ro));gl.uniform3f(S.u('S'),a,b,d);gl.uniform3fv(S.u('C'),c);gl.uniform1i(S.u('K'),K);gl.drawArrays(gl.TRIANGLES,0,36)};
 const giro=(rif)=>{gl.useProgram(S.p);gl.uniformMatrix4fv(S.u('V'),false,pv(rif));gl.uniform3f(S.u('E'),eye[0],rif?-eye[1]:eye[1],eye[2]);gl.uniform1f(S.u('U'),U);gl.uniform1f(S.u('X'),luce);gl.uniform1f(S.u('D'),.28);gl.uniform3f(S.u('A'),mu[0],mu[1],mu[2]);
  for(const s of[0,1]){if(s&&c.z>1.97*f)continue;const r=vic.filter(o=>o.s==s).sort((a,b)=>Math.abs(a.x-c.x)-Math.abs(b.x-c.x)).slice(0,12);const A=new Float32Array(48),Zz=new Float32Array(12);r.forEach((o,i)=>{A.set([o.x,o.y,o.w/2+o.fr,o.h/2+o.fr],i*4);Zz[i]=o.main?accesa(ora,0):accesa(ora,1)});gl.uniform4fv(S.u('R[0]'),A);gl.uniform1fv(S.u('Z[0]'),Zz);gl.uniform1i(S.u('Q'),r.length);box((x1+x2)/2,hc/2,s?2*f+U*.1:-U*.1,x2-x1,hc,.2*U,mu,0)}
  box((x1+x2)/2,hc+.1*U,3*f,x2-x1,.2*U,6*f,[1,1,1],2);
  if(c.x>Lt.x0+Lt.sp*(dida.length-3)){Lt.porte.forEach((px,i)=>{if(px<c.x-f)return;const dw=1.55*U,dh=2.55*U,th=.34*U,cc=i==Lt.porte.length-1?ac:mu;box(px,hc/2,(f-dw/2)/2,th,hc,f-dw/2,cc,4);box(px,hc/2,f+dw/2+(f-dw/2)/2,th,hc,f-dw/2,cc,4);box(px,(hc+dh)/2,f,th,hc-dh,dw,cc,4)});box(Lt.xf+.1*U,hc/2,f,.2*U,hc,2*f,ac,4)}
  if(c.x<W*2){const[bx,bz]=Lt.pan[0],q=[.10,.085,.075],lg=[.5,.35,.21];box(bx,.42*U,bz,1.5*U,.10*U,.46*U,q,3);box(bx,.355*U,bz,1.44*U,.03*U,.42*U,lg,3);for(const a of[-1,1])box(bx+a*.62*U,.17*U,bz,.05*U,.34*U,.40*U,lg,3);
   if(mx)box(0,3.72*U,1.35*U,7*U,.035*U,.05*U,[.1,.1,.1],3);if(mx)for(const a of[-.55,.55]){box(a*U,3.58*U,1.35*U,.09*U,.2*U,.09*U,[.09,.09,.09],3)}}
  for(const o of vic){const z=o.s?2*f:0,sg=o.s?-1:1,F=o.fr,dp=.055*U;[[0,o.h/2+F/2,o.w+2*F,F],[0,-o.h/2-F/2,o.w+2*F,F],[-o.w/2-F/2,0,F,o.h],[o.w/2+F/2,0,F,o.h]].forEach(q=>box(o.x+q[0],o.y+q[1],z+sg*dp/2,q[2],q[3],dp,o.c,3,o.s))}
  gl.useProgram(P.p);gl.uniformMatrix4fv(P.u('V'),false,pv(rif));gl.uniform3f(P.u('E'),eye[0],rif?-eye[1]:eye[1],eye[2]);gl.uniform1f(P.u('bi'),rif?3.2:-.4);[['a',0],['b',1],['d',2],['m',3]].forEach(([k,i])=>gl.uniform1i(P.u(k),i));
  const vl=ss(Lt.tA[0]+.35,Lt.tA[1]-.15,t)*(t>Lt.tA[2]+.4?0:1);sweep=ss(Lt.tA[1]+.25,Lt.tA[2]-.1,t)*1.45-.2;
  for(const o of vic){const z=o.s?2*f:0;gl.uniformMatrix4fv(P.u('M'),false,M(o.x,o.y,z+(o.s?-1:1)*.028*U,o.s));gl.uniform3f(P.u('S'),o.w,o.h,.01);gl.uniform2f(P.u('H'),o.w,o.h);gl.uniform4fv(P.u('F'),o.F);gl.uniform1f(P.u('mt'),o.mt);gl.uniform1f(P.u('X'),luce*(o.main?accesa(ora,0):accesa(ora,1)));gl.uniform1f(P.u('rl'),o.main?1:0);
   if(o.main){const g=mix(.10,.045,inside);gl.uniform2f(P.u('of'),cl((c.x-o.x)/(.8*U),-1,1)*g*.6+ptr.x*g*inside+Math.sin(ora/2600)*.012*inside,-cl((c.y-o.y)/(.8*U),-1,1)*g*.4-ptr.y*g*.6*inside);gl.uniform1f(P.u('vl'),vl);gl.uniform1f(P.u('sw'),sweep)}
   gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,o.t);if(o.main){gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,G.T.prima);gl.activeTexture(gl.TEXTURE2);gl.bindTexture(gl.TEXTURE_2D,G.T.prof);gl.activeTexture(gl.TEXTURE3);gl.bindTexture(gl.TEXTURE_2D,G.mt);gl.activeTexture(gl.TEXTURE0)}gl.drawArrays(gl.TRIANGLES,0,6)}};
 if(inside<.98){giro(true);gl.clear(gl.DEPTH_BUFFER_BIT);gl.useProgram(S.p);gl.uniformMatrix4fv(S.u('V'),false,pv(false));gl.uniform3f(S.u('E'),...eye);const J=new Float32Array(32);J.set([Lt.pan[0][0],Lt.pan[0][1],.74*U,.22*U]);gl.uniform4fv(S.u('J[0]'),J);gl.uniform1i(S.u('QJ'),1);gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);box((x1+x2)/2,-.05*U,3*f,x2-x1,.1*U,6*f,mu.map((v,i)=>v*[.80,.775,.74][i]),1);gl.disable(gl.BLEND)}
 giro(false)}
function accesa(o,k){const s=(o-t0)/1000-(k?1.15:.45);if(s<0)return.12;const fl=s<.5?(Math.sin(s*46)>0?.7:.25):1;return fl}
/* ---------- resto della pagina ---------- */
const fr=$$('.frase'),li=$$('.indice li'),fg=$$('.foglio'),usc=$('.uscita'),faro=$('.uscita'),qd=$('.quadro'),lens=$('.vetrino'),tela=$('.tela'),sb=$('.sbircio'),ims=[DS.d1,DS.d2,DS.d3,DS.dopo,DS.prima].filter(Boolean);
const LN={x:.5,y:.5,tx:.5,ty:.5,mano:0,im:0};function opera(i){LN.im=i;const s=`url("${ims[i]}")`;tela.style.backgroundImage=s;lens.style.backgroundImage=s;$$('.provini button').forEach((b,k)=>b.setAttribute('aria-pressed',k==i))}
ims.slice(0,3).forEach((s,i)=>{const b=document.createElement('button');b.type='button';b.style.backgroundImage=`url("${s}")`;b.setAttribute('aria-label','Guarda un altro dettaglio');b.onclick=()=>opera(i);$('.provini').append(b)});if(ims.length)opera(0);
const muoviL=e=>{const r=qd.getBoundingClientRect();LN.tx=cl((e.clientX-r.left)/r.width);LN.ty=cl((e.clientY-r.top)/r.height);LN.mano=1};lens.addEventListener('pointerdown',e=>{lens.setPointerCapture(e.pointerId);muoviL(e)});lens.addEventListener('pointermove',e=>{if(e.buttons)muoviL(e)});tela.addEventListener('pointerdown',muoviL);tela.addEventListener('pointermove',e=>{if(e.pointerType=='mouse'||e.buttons)muoviL(e)});
const F={x:.5,y:.2,tx:0,mano:0};usc.addEventListener('pointermove',e=>{const r=usc.getBoundingClientRect();F.tx=(e.clientX-r.left)/r.width;F.ty=(e.clientY-r.top)/r.height;F.mano=1});
const vicino=e=>{const r=e.getBoundingClientRect();return r.bottom>-80&&r.top<innerHeight+80?r:null};
let scossa=0,sang=0,svel=0;const vuoto=$('.vuoto'),msg=$('#msg'),form=$('form'),inv=$('.invia'),corn=$('.cornice'),grande=innerWidth>=900?1.55:1;
function componi(){const v=k=>form.elements[k]&&form.elements[k].value;const t=v('tipo'),a=v('ambiente'),g=v('grandezza'),q=v('quando');const m='Buongiorno, '+(t?'mi interessa: '+t.toLowerCase():'vorrei un’idea per un lavoro')+(a?'. Dove: '+a.toLowerCase():'')+(g?'. Quanto: '+g.toLowerCase():'')+(q?'. Quando: '+q.toLowerCase():'')+'.';msg.textContent=m;const c=DS.contatto;inv.href=c+(c.startsWith('http')?'?text=':'?body=')+encodeURIComponent(m);
 const gi=g?[...form.elements.grandezza].findIndex(x=>x.checked):1,D=[[122,152],[156,196],[228,186],[168,168]][gi%4];css(corn,'--w',D[0]*grande+'px');css(corn,'--h',D[1]*grande+'px');if(t&&ims.length){const i=[...form.elements.tipo].findIndex(x=>x.checked);$('.dentro').style.backgroundImage=`url("${ims[i%ims.length]}")`}}
form.addEventListener('change',()=>{componi();svel+=(Math.random()>.5?1:-1)*1.5;css($('.dentro'),'--gl','100%')});form.addEventListener('submit',e=>e.preventDefault());componi();
const dl=$('.scheda');$$('.apri').forEach(b=>b.onclick=()=>{const a=b.closest('.dida');$('h2',dl).textContent=$('h2',a).textContent;$('p',dl).textContent=$('.lungo',a).textContent;dl.showModal()});$('.chiudi').onclick=()=>dl.close();dl.onclick=e=>{if(e.target==dl)dl.close()};
let ax=0;const toc=e=>{const r=scena.getBoundingClientRect();ptr.tx=(e.clientX-r.left)/r.width*2-1;ptr.ty=1-(e.clientY-r.top)/r.height*2;if(!G||!Lt.tA)return;const t=tt;if(t>Lt.tA[0]+.7&&t<Lt.tA[2]+.3&&(e.pointerType=='mouse'||e.buttons)){const c=stato(t),k=c.z/f;const u=.5+((e.clientX-r.left-W/2)*k+c.x)/Lt.mw,v=.5-(-(e.clientY-r.top-H/2)*k+c.y-Lt.cy)/Lt.mh;const m=G.mx,x=u*G.mc.width,y=v*G.mc.height,R=G.mc.width*(mx?.10:.19);const g=m.createRadialGradient(x,y,0,x,y,R);g.addColorStop(0,'rgba(255,255,255,.75)');g.addColorStop(1,'rgba(255,255,255,0)');m.fillStyle=g;m.fillRect(x-R,y-R,2*R,2*R);sporcoM=1}};
scena.addEventListener('pointermove',toc);scena.addEventListener('pointerdown',toc);
$('a[href="#opere-i"]').addEventListener('click',e=>{if(!G||B.classList.contains('statica'))return;e.preventDefault();scrollTo({top:sala.offsetTop+(Lt.tA[2]+1.05)*H})});
let lenti=0,ult=0;
function ciclo(o){requestAnimationFrame(ciclo);const dt=Math.min(o-ult,60);ult=o;const vh=innerHeight;
 if(gl&&G&&!G.rotto){const r=sala.getBoundingClientRect();if(r.bottom>0){const T=cl(-r.top/H,0,Lt.fine);tt=Math.abs(T-tt)>3?T:mix(tt,T,1-Math.exp(-dt/85));if(!t0&&(G.T.dopo.ok||o>2500))t0=o;luce=t0?ss(0,1100,o-t0):0;ptr.x=mix(ptr.x,ptr.tx,.07);ptr.y=mix(ptr.y,ptr.ty,.07);if(sporcoM){masc();sporcoM=0}
   const firma=tt.toFixed(4)+ptr.x.toFixed(3)+ptr.y.toFixed(3);const vivo=o-t0<2600||(tt>Lt.tA[0]&&tt<Lt.tA[2]+.5);if(sporco||vivo||firma!=G.fi){sporco=0;G.fi=firma;disegna(tt,o);if(dt>42)lenti++;else lenti=Math.max(0,lenti-.5);if(lenti>24&&!G.q){G.q=.62;const h=sala.style.height;impagina();sala.style.height=h}}}}
 if(innerWidth>=900)$('.barra').classList.toggle('via',[form,$('.azioni')].some(e=>{const r=e.getBoundingClientRect();return r.top<vh&&r.bottom>vh*.45}));
 const lr=vicino(qd);if(lr){if(!LN.mano){const p=cl(1-(lr.top+lr.height/2)/vh);LN.tx=.5+.3*Math.sin(o/1500+p*4);LN.ty=.5+.3*Math.cos(o/1900+p*5)}LN.x=mix(LN.x,LN.tx,.13);LN.y=mix(LN.y,LN.ty,.13);const w=tela.clientWidth,h=tela.clientHeight,z=2.5,R=lens.offsetWidth/2-7;lens.style.transform=`translate(${LN.x*w}px,${LN.y*h}px)`;const iw=Math.max(w,h*.8)*z,ih=iw*1.25;lens.style.backgroundSize=iw+'px '+ih+'px';lens.style.backgroundPosition=`${R-LN.x*w*z-(iw-w*z)/2}px ${R-LN.y*h*z-(ih-h*z)/2}px`;const p=cl((lr.top+lr.height/2)/vh,-.3,1.3)-.5;if(!fermo){css(qd,'--ry',((LN.x-.5)*-9+p*14).toFixed(2)+'deg');css(qd,'--rx',((LN.y-.5)*7-p*16).toFixed(2)+'deg');css(qd,'--sx',((LN.x-.5)*-30).toFixed(1))}}
 const ur=usc.getBoundingClientRect();testa.classList.toggle('via',sala.getBoundingClientRect().bottom<70);
 if(!fermo){fr.forEach(e=>{const r=vicino(e);if(!r)return;const p=(r.top+r.height*.35)/vh;css(e,'--a',(cl((p-.6)*2.3)*80).toFixed(2)+'deg');css(e,'--sk',(-(p-.42)*96).toFixed(2)+'deg')});
 let best=null,bv=0;li.forEach((e,i)=>{const r=vicino(e);if(!r)return;const v=cl(1.35-Math.abs((r.top+r.height/2)/vh-.48)*3.4);css(e,'--v',v.toFixed(3));if(v>bv){bv=v;best=[e,i]}});if(best&&ims.length&&innerWidth>=900){const s=`url("${ims[best[1]%ims.length]}")`;if(sb.dataset.s!=s){sb.dataset.s=s;sb.style.backgroundImage=s;scossa=1}scossa*=.93;const y=best[0].offsetTop+best[0].parentNode.offsetTop+best[0].offsetHeight/2-156;sb._y=mix(sb._y??y,y,.1);sb.style.opacity=bv>.4?1:0;sb.style.transform=`translateY(${sb._y}px) perspective(900px) rotateY(${scossa*70-9}deg) rotateZ(${(y-sb._y)*.03}deg)`}
 fg.forEach(e=>{const r=vicino(e);if(!r)return;const p=ss(.98,.5,(r.top+90)/vh);const b=e.lastElementChild;css(b,'--p',(-89*(1-p)).toFixed(2)+'deg');css(b,'--o',(.42*(1-p)).toFixed(3))});
 if(vicino(vuoto.parentNode)){svel+=-sang*.02-svel*.028;sang+=svel*dt/16;vuoto.style.transform=`rotate(${sang.toFixed(3)}deg) rotateY(${(sang*2.4).toFixed(2)}deg)`}}
 if(ur.top<vh){if(!F.mano){const n=$('.numero').getBoundingClientRect();const k=cl(1-(ur.top/vh+.1));F.tx=.5+.34*Math.sin(o/2300);F.ty=mix(.12,(n.top-ur.top+20)/ur.height,k)+.03*Math.cos(o/1700)}F.x=mix(F.x,F.tx,.08);F.y=mix(F.y,F.ty||.2,.08);css(usc,'--fx',(F.x*100).toFixed(2)+'%');css(usc,'--fy',(F.y*100).toFixed(2)+'%');css(usc,'--lx',((.5-F.x)*34).toFixed(1));css(usc,'--ly',(9+(.3-F.y)*18).toFixed(1))}}
if(gl)try{initGL()}catch(e){console.error(e);G=null;gl=null}
if(!gl)statica();else{impagina();let lw=innerWidth,lh=innerHeight;addEventListener('resize',()=>{if(innerWidth!=lw||Math.abs(innerHeight-lh)>140){lw=innerWidth;lh=innerHeight;impagina()}else{sporco=1}});document.fonts&&document.fonts.ready.then(()=>{impagina()});cv.addEventListener('webglcontextlost',e=>{e.preventDefault();gl=null;statica()})}
requestAnimationFrame(ciclo)})();
