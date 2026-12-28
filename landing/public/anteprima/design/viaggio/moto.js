(()=>{'use strict';
const D=document,H=D.documentElement,$=(s,e=D)=>e.querySelector(s),$$=(s,e=D)=>[...e.querySelectorAll(s)],RM=matchMedia('(prefers-reduced-motion: reduce)').matches;
const cl=(x,a=0,b=1)=>x<a?a:x>b?b:x,lerp=(a,b,t)=>a+(b-a)*t,ss=(a,b,x)=>{x=cl((x-a)/(b-a));return x*x*(3-2*x)},hs=n=>{n=Math.sin(n*127.1+311.7)*43758.5453;return n-Math.floor(n)};
H.classList.add('js');
// un solo ciclo: ogni scena gira solo quando si vede
const S=[];let vh=innerHeight,vw=innerWidth,raf=0,t0=performance.now(),sy=scrollY,vel=0;
const P={x:.5,y:.45,tx:.5,ty:.45,giu:0,t:-9};
function scena(el,fn,m='12%'){if(!el)return;const o={el,fn,on:0,r:null};S.push(o);new IntersectionObserver(e=>{o.on=e[e.length-1].isIntersecting;if(o.on)via()},{rootMargin:m+' 0px'}).observe(el);return o}
const via=()=>{if(!raf&&!D.hidden)raf=requestAnimationFrame(giro)};
function giro(n){raf=0;const t=(n-t0)/1000,y=scrollY;const dt=Math.min(.05,t-(giro.t||0));giro.t=t;vel=lerp(vel,cl((y-sy)/Math.max(vh,1),-.3,.3),.18);sy=y;P.x+=(P.tx-P.x)*.12;P.y+=(P.ty-P.y)*.12;
 const a=S.filter(o=>o.on);for(const o of a)o.r=o.el.getBoundingClientRect();
 for(const o of a){const r=o.r;o.fn({t,dt,r,vel,p:cl((vh-r.top)/(r.height+vh)),q:cl(-r.top/Math.max(1,r.height-vh))})}
 if(a.length)via()}
addEventListener('scroll',via,{passive:true});D.addEventListener('visibilitychange',via);
const muovi=e=>{P.tx=e.clientX/vw;P.ty=e.clientY/vh;P.t=performance.now();via()};addEventListener('pointermove',muovi,{passive:true});addEventListener('pointerdown',e=>{P.giu=1;muovi(e)},{passive:true});addEventListener('touchmove',e=>{const c=e.touches[0];muovi(c)},{passive:true});for(const k of['pointerup','pointercancel','touchend'])addEventListener(k,()=>P.giu=0,{passive:true});
const RS=[];addEventListener('resize',()=>{const w=innerWidth;const c=w!==vw||Math.abs(innerHeight-vh)>140;vw=w;vh=innerHeight;if(c)RS.forEach(f=>f());via()});
// WebGL minimo
function GL(cv,al=false){const g=cv.getContext('webgl',{antialias:true,alpha:al,premultipliedAlpha:false});if(!g)return null;g.getExtension('OES_standard_derivatives');cv.addEventListener('webglcontextlost',e=>{e.preventDefault();cv.closest('[data-gl]')?.classList.remove('gl')});
 return{g,cv,
 pr(v,f){const p=g.createProgram();for(const[k,s]of[[g.VERTEX_SHADER,v],[g.FRAGMENT_SHADER,'#extension GL_OES_standard_derivatives:enable\nprecision highp float;'+f]]){const o=g.createShader(k);g.shaderSource(o,s);g.compileShader(o);if(!g.getShaderParameter(o,g.COMPILE_STATUS))throw Error(g.getShaderInfoLog(o));g.attachShader(p,o)}g.linkProgram(p);const u={},n=g.getProgramParameter(p,g.ACTIVE_UNIFORMS);for(let i=0;i<n;i++){const a=g.getActiveUniform(p,i);u[a.name.replace('[0]','')]=g.getUniformLocation(p,a.name)}return{p,u}},
 tex(src,un,rip){const o={t:g.createTexture(),w:1,h:1,ok:0};g.activeTexture(g.TEXTURE0+un);g.bindTexture(g.TEXTURE_2D,o.t);g.texImage2D(g.TEXTURE_2D,0,g.RGBA,1,1,0,g.RGBA,g.UNSIGNED_BYTE,new Uint8Array([90,90,90,255]));
  const w=rip?g.REPEAT:g.CLAMP_TO_EDGE;const met=i=>{g.activeTexture(g.TEXTURE0+un);g.bindTexture(g.TEXTURE_2D,o.t);g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL,1);g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,i);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_S,w);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_T,w);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MAG_FILTER,g.LINEAR);if(rip){g.generateMipmap(g.TEXTURE_2D);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.LINEAR_MIPMAP_LINEAR)}else g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.LINEAR);o.w=i.naturalWidth||i.width;o.h=i.naturalHeight||i.height;o.ok=1;via()};
  if(typeof src!=='string'){met(src);o.pronta=Promise.resolve();return o}
  o.pronta=new Promise((si,no)=>{const i=new Image;i.onload=()=>{try{met(i);si()}catch(e){no(e)}};i.onerror=no;i.src=src});return o},
 mis(d=2){const k=Math.min(d,devicePixelRatio||1),w=Math.round(cv.clientWidth*k),h=Math.round(cv.clientHeight*k);if(cv.width!==w||cv.height!==h){cv.width=w;cv.height=h}g.viewport(0,0,w,h);return w/Math.max(1,h)},
 quad(p){g.bindBuffer(g.ARRAY_BUFFER,this.qb||(this.qb=(()=>{const b=g.createBuffer();g.bindBuffer(g.ARRAY_BUFFER,b);g.bufferData(g.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),g.STATIC_DRAW);return b})()));const a=g.getAttribLocation(p,'p');g.enableVertexAttribArray(a);g.vertexAttribPointer(a,2,g.FLOAT,false,0,0);g.drawArrays(g.TRIANGLES,0,3)}}}
const vedo=(k)=>D.body.dataset[(innerWidth>innerHeight?k+'L':k)]||D.body.dataset[k]||'';
const rgb=n=>{const c=getComputedStyle(D.body).getPropertyValue(n).trim();const m=c.match(/[\da-f]{2}/gi);return m?m.slice(0,3).map(x=>parseInt(x,16)/255):[.1,.1,.1]};
const persp=(f,a,n,z)=>{const q=1/Math.tan(f/2);return[q/a,0,0,0,0,q,0,0,0,0,(z+n)/(n-z),-1,0,0,2*z*n/(n-z),0]};
const mul=(a,b)=>{const o=new Float32Array(16);for(let c=0;c<4;c++)for(let r=0;r<4;r++)o[c*4+r]=a[r]*b[c*4]+a[4+r]*b[c*4+1]+a[8+r]*b[c*4+2]+a[12+r]*b[c*4+3];return o};
const vicino=(el,fn)=>{if(!el)return;const o=new IntersectionObserver(e=>{if(e.some(x=>x.isIntersecting)){o.disconnect();fn()}},{rootMargin:'120% 0px'});o.observe(el)};
// messaggio composto dalle scelte
const scelte={};function messaggio(){const b=D.body.dataset,min=s=>s?s[0].toLowerCase()+s.slice(1):'';const v=scelte;let m=`Buongiorno, vi scrivo da ${b.comune||'qui vicino'}.`;if(v.tipo)m+=` Mi serve: ${min(v.tipo)}.`;if(v.ambiente)m+=` Dove: ${min(v.ambiente)}.`;if(v.grandezza)m+=` Quanto: ${min(v.grandezza)}.`;if(v.quando)m+=` Quando: ${min(v.quando)}.`;return m+' Vi mando le foto?'}
function collega(){const m=messaggio(),e=$('[data-msg]');if(e)e.textContent=m;$$('[data-invia]').forEach(a=>{const c=D.body.dataset.contatto;a.href=c+(c.startsWith('sms')?(/iP(hone|ad)/.test(navigator.userAgent)?'&':'?')+'body=':'?text=')+encodeURIComponent(m)})}
collega();
// —— una telecamera che attraversa la casa: lo scorrimento è la strada ——
if(RM){H.classList.remove('js');return}
const M=$('main'),cv=$('main>canvas'),mondo=$('.mondo'),strada=$('.strada'),seme=+D.body.dataset.seme||7;const PS=2;// distanza fra due soste
const piani=$$('.piano').map((e,i)=>{const s=e.closest('.stanza');const o={e,i,s,c:[...e.children].filter(x=>!/IMG|PICTURE/.test(x.tagName))[0],foto:e.dataset.foto||'',sosta:+(e.dataset.sosta||0),aria:e.classList.contains('aria'),x:0,lato:0};return o});
const stanze=$$('.stanza').map((s,i)=>{const p=piani.filter(q=>q.s===s);return{s,i,p,m:+s.dataset.m,a:p[0]?.i,b:p[p.length-1]?.i}}).filter(s=>s.p.length);
let lt=1;piani.forEach(p=>{if(['apri','cambio','fine'].includes(p.foto)||p.c?.classList.contains('paese')){p.lato=0}else{p.lato=lt;lt=-lt}p.e.classList.add(p.lato>=0?'des':'sin')});
piani.forEach((p,i)=>p.tardi=!!piani[i-1]?.c?.classList.contains('paese'));let PP,HW,AA,tot=0;const HH=.62;
{const h=$('.paese');if(h){const n=Math.max(...h.textContent.trim().split(/\s+/).map(x=>x.length));h.style.setProperty('--gz',`min(${Math.min(30,150/n).toFixed(1)}vw,${Math.min(300,1700/n)|0}px)`)}}
function misura(){PP=vh*(vw<vh?1.1:1.05);M.style.setProperty('--pp',PP+'px');mondo.style.setProperty('--hh',vh+'px');const lp=vw<900?vw-32:Math.min(900,vw*.6);AA=Math.min(.62,(lp*.62+20)/PP);HW=Math.max(AA+vw/PP*.5+.06,.55);
 let y=0;const avail=vh-(vw<900?136:120);for(const p of piani){p.X=p.lato*AA;p.ext=p.foto?0:Math.max(0,(p.c?.offsetHeight||0)-avail);p.y0=y;p.dw=p.ext*1.15+p.sosta/100*vh+(p.aria?.12:.2)*vh;y+=p.dw;p.y1=y;if(p.i<piani.length-1)y+=vh*(p.foto==='apri'?.95:p.aria?.62:.68)}tot=y;strada.style.height=(tot+vh)+'px'}
const dove=y=>{y=cl(y,0,tot);let k=piani.length-1;for(const p of piani)if(y<=p.y1||p.i===k){k=p.i;break}const p=piani[k];if(y>=p.y0)return{c:k,k,d:cl((y-p.y0)/Math.max(1,p.dw)),f:0};const a=piani[k-1],u=(y-a.y1)/Math.max(1,p.y0-a.y1);return{c:k-1+lerp(u,u*u*(3-2*u),.72),k:k-1,d:1,f:u}};
const vai=(p,m=0)=>scrollTo({top:M_off()+p.y0+m*p.dw,behavior:'smooth'});const M_off=()=>0;

// pianta della casa
const pi=$('.pianta');stanze.forEach(s=>{const b=D.createElement('button');b.type='button';b.textContent=s.s.dataset.n;b.setAttribute('aria-label',s.s.dataset.n);b.onclick=()=>vai(s.p[0]);pi.append(b);s.b_=b});
D.addEventListener('click',e=>{const a=e.target.closest('a[href^="#"]');if(!a)return;const s=stanze.find(s=>'#'+s.s.id===a.getAttribute('href'));if(s){e.preventDefault();vai(s.p[0])}});
D.addEventListener('focusin',e=>{const p=piani.find(p=>p.e.contains(e.target));if(p&&Math.abs(stato.c-p.i)>.4&&!P.giu)vai(p)});
// la richiesta: rispondi e passi nella stanza dopo
$$('.porta').forEach(f=>f.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;$$('button',f).forEach(x=>x.setAttribute('aria-pressed',x===b));scelte[f.dataset.k]=b.textContent;collega();const p=piani.find(p=>p.e.contains(f));setTimeout(()=>vai(piani[p.i+1],.4),260)}));
const ra=$('input[type=range]');let taglio=0,mano=-1,sost=0;if(ra)ra.oninput=()=>{mano=ra.value/100;via()};
M.addEventListener('pointerdown',e=>{sost=e.target.closest('.cartella,button,a,input')?0:1;M.x0=e.clientX});M.addEventListener('pointermove',e=>{if(!piani[stato.k]||piani[stato.k].foto!=='cambio'||stato.f>.05)return;if(e.pointerType==='mouse'?sost&&e.buttons:sost&&Math.abs(e.clientX-M.x0)>6)mano=cl(e.clientX/vw*1.12-.06)});addEventListener('pointerup',()=>sost=0);

// —— WebGL: stanze, porte, finestre, quadri ——
const G=(()=>{try{return GL(cv)}catch{return null}})();let R=null,F=null,buf,nv=0,q0,qn,tx={};
const RV=`attribute vec3 p,n;attribute vec2 q;attribute vec4 m;uniform mat4 V;uniform vec3 uC;varying vec3 vW,vN;varying vec2 vQ;varying vec4 vM;void main(){vW=p;vN=n;vQ=q;vM=m;gl_Position=V*vec4(p-uC,1.);}`;
const RF=`uniform vec3 uC,uA,uB,uD,uF,uP;uniform float uW,uH,uT;varying vec3 vW,vN;varying vec2 vQ;varying vec4 vM;
float h(vec2 p){p=fract(p*vec2(127.31,311.7));p+=dot(p,p+34.3);return fract(p.x*p.y);}float n2(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1.,0.)),f.x),mix(h(i+vec2(0.,1.)),h(i+1.),f.x),f.y);}float fb(vec2 p){return n2(p)*.5+n2(p*2.7)*.3+n2(p*7.1)*.2;}
float riga(float x,float w){float a=fwidth(x)*1.2;float f=abs(fract(x-.5)-.5);return 1.-smoothstep(w,w+a,f);}
vec3 legno(vec2 q,float s){float g=mix(.5,fb(vec2(q.x*3.+s*7.,q.y*30.+s*13.)),clamp(1.-fwidth(q.y)*60.,0.,1.))*.6+mix(.5,n2(vec2(q.x*9.,q.y*190.)),clamp(1.-fwidth(q.y)*110.,0.,1.))*.25;return mix(vec3(.55,.36,.21),vec3(.72,.50,.31),clamp(g+.16*s,0.,1.));}
void main(){float mat=vM.x,ty=vM.y,zc=vM.z,hl=vM.w;vec3 N=normalize(vN),c;vec2 q=vQ;float sp=0.;float dist=length(vW-uC);
 vec3 muro=ty<.5?uA:ty<1.5?uB:ty<2.5?mix(uD,uB,.25):ty<3.5?mix(uA,uD,.22):ty<4.5?mix(uA,vec3(.05),.22):uB;muro*=muro;
 if(mat<.5){c=muro*(.86+.22*fb(q*7.));float y=q.y+uH;
  if(ty<.5||ty>4.5){float b=step(y,.42);float pn=riga(q.x/.23,.018)+0.;vec2 r=vec2(fract(q.x/.23)-.5,(y-.21)/.36);float qd=max(abs(r.x)*1.25,abs(r.y));float bv=smoothstep(.40,.42,qd)-smoothstep(.45,.47,qd);c=mix(c,mix(muro,vec3(.9),.12)*(1.-bv*.34)*(1.-pn*.3),b);c*=1.-.45*(smoothstep(.41,.42,y)-smoothstep(.43,.445,y));}
  else if(ty>1.5&&ty<2.5){vec2 t=vec2(q.x/.17,y/.056);t.x+=.5*mod(floor(t.y),2.);float g=max(riga(t.x,.02),riga(t.y,.05));float k=h(floor(t+.0));c=muro*(.8+.3*k)*(1.-g*.38);sp=.35*(1.-g);}
  else if(ty>2.5&&ty<3.5){float g=riga(q.x/.075,.09);c*=1.-g*.24;}
  else if(ty>3.5){vec2 t=vec2(q.x/.19,y/.07);t.x+=.5*mod(floor(t.y),2.);float g=max(riga(t.x,.028),riga(t.y,.07));c=mix(muro*(.62+.75*h(floor(t)))*(.75+.5*fb(q*24.)),muro*.42,g);}
  float bt=1.-smoothstep(.052,.054,y);c=mix(c,vec3(.86),bt);c*=1.-.5*smoothstep(.006,.0,abs(y-.053));}
 else if(mat<1.5){float t=mod(ty,3.);if(t<.5){vec2 s=q/.11;float u=floor(s.x+.0);float z=mod(u,2.);vec2 r=vec2(s.x,s.y+(z>.5?s.x:-s.x)*1.);float k=floor(r.y*1.6);float g=max(riga(r.x,.012)*clamp(1.4-fwidth(r.x)*3.,0.,1.),riga(r.y*1.6,.03)*clamp(1.3-fwidth(r.y)*4.,0.,1.));vec2 d=z>.5?vec2(q.x+q.y,q.y-q.x):vec2(q.x-q.y,q.y+q.x);c=legno(d,h(vec2(u,k)))*(1.-g*.5);c*=c*1.25;sp=.6;}
  else if(t<1.5){vec2 s=q/.21;float g=max(riga(s.x,.008),riga(s.y,.008));vec2 i=floor(s);c=mix(vec3(.80,.79,.76),mix(uB*uB,vec3(.5),.3),.18+.12*h(i));c*=.86+.16*fb(q*9.+i*3.);float v=abs(fb(q*5.+i*7.)-.5);c*=1.-.22*smoothstep(.03,.0,v);c*=1.-g*.4;sp=.95;}
  else{c=vec3(.72,.71,.69)*(.9+.12*n2(q*20.));vec2 s=q*52.;vec2 i=floor(s);float k=h(i);vec2 o=fract(s)-.5-(vec2(h(i+3.),h(i+9.))-.5)*.5;float d=smoothstep(.12+.24*k,.1+.2*k,length(o*vec2(1.,.7+k)));c=mix(c,k>.72?uA*uA:k>.5?uB*uB:k>.25?vec3(.35):vec3(.95),d*.85);sp=.8;}}
 else if(mat<2.5){c=mix(vec3(.95),muro,.10)*(.97+.05*fb(q*4.));}
 else if(mat<3.5){c=mix(vec3(.90),muro,.06);}
 else if(mat<4.5){vec2 f=abs(q);float te=max(1.-smoothstep(.0,.006,abs(q.x)-.006),1.-smoothstep(.0,.006,abs(q.y-.02)-.005));c=mix(mix(vec3(1.05),uF*uF*1.3,.35+.3*n2(q*5.)),vec3(.8),te);gl_FragColor=vec4(sqrt(c),1.);return;}
 else{gl_FragColor=vec4(1.);return;}
 // luce: lampada a soffitto, finestre ai lati, ombra negli angoli
 vec3 L=vec3(0.,uH*.86,zc)-vW;float d2=dot(L,L);float dl=max(dot(N,normalize(L)),0.);float li=.50+1.15*dl/(1.+d2*.6);
 float wz=abs(mod(vW.z+20000.,2.)-1.);if(mat>.5&&mat<1.5){float s=smoothstep(.34,.16,wz)*smoothstep(uW,uW*.1,abs(vW.x));li=min(li,1.15)+.32*s;}
 if(mat>1.5&&mat<2.5)li=.78+.35/(1.+d2*2.);float ax=uW-abs(vW.x),ay=uH-abs(vW.y),az=hl-abs(vW.z-zc);float ao=1.;if(abs(N.x)<.5)ao*=mix(.58,1.,smoothstep(0.,.24,ax));if(abs(N.y)<.5)ao*=mix(.6,1.,smoothstep(0.,.22,ay));if(abs(N.z)<.5)ao*=mix(.62,1.,smoothstep(0.,.3,az));
 c*=li*ao*vec3(1.04,1.01,.97);
 if(sp>0.){vec3 V=normalize(vW-uC),r=reflect(V,N);float fr=.05+.6*pow(1.-abs(dot(V,N)),4.);vec3 e=muro*.8;if(mat>.5){float k=(uH*2.)/max(r.y,.03);vec2 hx=vW.xz+r.xz*k;float la=smoothstep(.24,.04,abs(hx.x))*step(abs(hx.y-zc),hl*.72);float tw=(uW-sign(r.x)*vW.x)/max(abs(r.x),.02);float wz2=abs(mod(vW.z+r.z*tw+20000.,2.)-1.),wy=vW.y+r.y*tw;float fi=smoothstep(.36,.1,wz2)*smoothstep(-.3,-.05,wy)*smoothstep(.55,.3,wy);e+=la*1.2+fi*.75;}c=mix(c,e,fr*sp);}
 float g=1.-exp(-max(dist-1.6,0.)*.125);c=mix(c,uF*uF,g);c=c/(1.+c*.14)*1.1;gl_FragColor=vec4(sqrt(max(c,0.)),1.);}`;
const FV=`attribute vec2 g;uniform mat4 V;uniform vec3 uC,uO;uniform vec2 uS,uTa,uIn;uniform float uRi,uYa,uCut,uUsa;uniform sampler2D uD;varying vec2 v,vU;varying float vZ,vO;varying vec3 vW;
vec2 cop(vec2 u){float a=uS.x/uS.y,b=uTa.x/uTa.y;vec2 s=a>b?vec2(1.,b/a):vec2(a/b,1.);return(u-.5)*s+.5;}
void main(){v=g;vU=cop(g);float z=uUsa>.5?texture2D(uD,vU).r:.5;vec3 p=vec3((g-.5)*uS,(z-.5)*uRi);float k=0.;if(uCut>-.5){float a=g.x-uCut;k=exp(-max(a,0.)*9.)*smoothstep(0.,.04,uCut)*(1.-smoothstep(.96,1.,uCut));p.z+=k*.13;p.x+=k*.05*uS.x;}vO=k;float e=smoothstep(0.,.05,g.x)*smoothstep(1.,.95,g.x)*smoothstep(0.,.03,g.y)*smoothstep(1.,.97,g.y);if(uCut<-.5)p.z*=e;
 float cy=cos(uYa+uIn.x),sy=sin(uYa+uIn.x),cx=cos(uIn.y),sx=sin(uIn.y);p=vec3(p.x,p.y*cx-p.z*sx,p.y*sx+p.z*cx);p=vec3(p.x*cy+p.z*sy,p.y,-p.x*sy+p.z*cy);vW=p+uO;vZ=z;gl_Position=V*vec4(vW-uC,1.);}`;
const FF=`uniform sampler2D uA;uniform float uAl,uCut,uLu,uQu;uniform vec2 uL,uTa;uniform vec3 uF,uC;varying vec2 v,vU;varying float vZ,vO;varying vec3 vW;float h(vec2 p){return fract(sin(dot(p,vec2(12.9,78.2)))*43758.5);}float lu(vec3 c){return dot(c,vec3(.3,.59,.11));}
void main(){if(uCut>-.5&&v.x<uCut)discard;vec3 c=texture2D(uA,vU).rgb;if(uLu>0.){vec2 e=1.6/uTa;vec2 g=vec2(lu(texture2D(uA,vU+vec2(e.x,0.)).rgb)-lu(texture2D(uA,vU-vec2(e.x,0.)).rgb),lu(texture2D(uA,vU+vec2(0.,e.y)).rgb)-lu(texture2D(uA,vU-vec2(0.,e.y)).rgb));vec3 n=normalize(vec3(-g*2.4,1.));vec2 d=uL-v;vec3 L=normalize(vec3(d,.35));float a=1./(1.+dot(d,d)*2.6);c=c*(.62+.62*max(dot(n,L),0.)*a)+pow(max(dot(n,normalize(L+vec3(0.,0.,1.))),0.),40.)*a*.2*uLu;}
 if(uQu>.5){vec2 b=min(v,1.-v);float m=min(b.x*1.,b.y);if(m<.035)c=vec3(.96)*(.82+.18*smoothstep(0.,.012,m));else c*=.75+.25*smoothstep(.035,.06,m);}
 if(uCut>-.5){c*=1.-vO*.35;c+=smoothstep(.93,1.,vO)*.35;}float g=1.-exp(-max(length(vW-uC)-1.2,0.)*.19);c=mix(c,uF,g*.9);float d=h(floor(v*vec2(46.,70.)));float a=smoothstep(d*.6,d*.6+.4,uAl);gl_FragColor=vec4(c,a);}`;
function costruisci(){const g=G.g,v=[];const Q=(a,b,c,d,n,qa,qb,qc,qd,m)=>{const T=[[a,qa],[b,qb],[c,qc],[a,qa],[c,qc],[d,qd]];for(const[p,q]of T)v.push(...p,...n,...q,...m)};const W=HW,h=HH;stanze.forEach((s,i)=>{const z0=i?s.zA:1.6,z1=s.zB,zc=(z0+z1)/2,hl=(z0-z1)/2,t=s.m,M=k=>[k,t,zc,hl];
  for(const x of[-W,W]){const n=[x<0?1:-1,0,0];Q([x,-h,z0],[x,-h,z1],[x,h,z1],[x,h,z0],n,[z0,-h],[z1,-h],[z1,h],[z0,h],M(0));for(let z=Math.floor(z0/2)*2;z>z1;z-=2){const c=z-1+0;if(c+.3>z0||c-.3<z1)continue;const X=x*.985,a=c+.21,b=c-.21,lo=-.17,hi=.42;Q([X*.995,lo-.035,a+.035],[X*.995,lo-.035,b-.035],[X*.995,hi+.035,b-.035],[X*.995,hi+.035,a+.035],n,[0,0],[0,0],[0,0],[0,0],M(3));Q([X*.98,lo,a],[X*.98,lo,b],[X*.98,hi,b],[X*.98,hi,a],n,[-.21,-.29],[.21,-.29],[.21,.3],[-.21,.3],M(4));Q([X*.9,lo-.03,a+.05],[X*.9,lo-.03,b-.05],[x,lo-.03,b-.05],[x,lo-.03,a+.05],[0,1,0],[0,0],[0,0],[0,0],[0,0],M(3))}}
  Q([-W,-h,z0],[W,-h,z0],[W,-h,z1],[-W,-h,z1],[0,1,0],[-W,z0],[W,z0],[W,z1],[-W,z1],M(1));Q([-W,h,z0],[W,h,z0],[W,h,z1],[-W,h,z1],[0,-1,0],[-W,z0],[W,z0],[W,z1],[-W,z1],M(2));Q([-.1,h*.99,zc+hl*.72],[.1,h*.99,zc+hl*.72],[.1,h*.99,zc-hl*.72],[-.1,h*.99,zc-hl*.72],[0,-1,0],[0,0],[0,0],[0,0],[0,0],M(5));
  if(i===stanze.length-1){Q([-W,-h,z1],[W,-h,z1],[W,h,z1],[-W,h,z1],[0,0,1],[-W,-h],[W,-h],[W,h],[-W,h],M(0));return}
  const X=s.dx,o=s.dw,to=.44,sp=.13;const F=(a,b,c,d,z,m)=>Q([a,c,z],[b,c,z],[b,d,z],[a,d,z],[0,0,1],[a,c],[b,c],[b,d],[a,d],M(m));F(-W,X-o,-h,h,z1,0);F(X+o,W,-h,h,z1,0);F(X-o,X+o,to,h,z1,0);const zf=z1+.014,u=.045;F(X-o-u,X-o,-h,to+u,zf,3);F(X+o,X+o+u,-h,to+u,zf,3);F(X-o,X+o,to,to+u,zf,3);const zb=z1-sp;Q([X-o,-h,zf],[X-o,-h,zb],[X-o,to,zb],[X-o,to,zf],[1,0,0],[0,0],[0,0],[0,0],[0,0],M(3));Q([X+o,-h,zf],[X+o,-h,zb],[X+o,to,zb],[X+o,to,zf],[-1,0,0],[0,0],[0,0],[0,0],[0,0],M(3));Q([X-o,to,zf],[X+o,to,zf],[X+o,to,zb],[X-o,to,zb],[0,-1,0],[0,0],[0,0],[0,0],[0,0],M(3));Q([X-o,-h+.004,zf],[X+o,-h+.004,zf],[X+o,-h+.004,zb],[X-o,-h+.004,zb],[0,1,0],[0,0],[0,0],[0,0],[0,0],M(3))});
 g.bindBuffer(g.ARRAY_BUFFER,buf||(buf=g.createBuffer()));g.bufferData(g.ARRAY_BUFFER,new Float32Array(v),g.STATIC_DRAW);nv=v.length/12}
const zdi=c=>-c*PS;const xdi=c=>{const k=cl(Math.floor(c),0,piani.length-1),f=c-k,a=piani[k],b=piani[Math.min(k+1,piani.length-1)];return lerp(a.X,b.X,ss(.16,.92,f))};
function geometria(){stanze.forEach((s,i)=>{const cp=s.b+.625;s.zB=zdi(cp)+(i===stanze.length-1?-.9:0);s.dx=xdi(cp);s.dw=Math.min(HW*.5,Math.max(.25,vw/PP*.5));if(stanze[i+1])stanze[i+1].zA=s.zB});if(G&&R)costruisci()}
if(G){const g=G.g;try{R=G.pr(RV,RF);F=G.pr(FV,FF)}catch(e){console.warn(e.message);R=null}
 if(R){const gx=30,gy=44,a=[],n=[];for(let j=0;j<=gy;j++)for(let i=0;i<=gx;i++)a.push(i/gx,j/gy);for(let j=0;j<gy;j++)for(let i=0;i<gx;i++){const k=j*(gx+1)+i;n.push(k,k+1,k+gx+2,k,k+gx+2,k+gx+1)}q0=g.createBuffer();g.bindBuffer(g.ARRAY_BUFFER,q0);g.bufferData(g.ARRAY_BUFFER,new Float32Array(a),g.STATIC_DRAW);qn=g.createBuffer();g.bindBuffer(g.ELEMENT_ARRAY_BUFFER,qn);g.bufferData(g.ELEMENT_ARRAY_BUFFER,new Uint16Array(n),g.STATIC_DRAW);qn.n=n.length;
  const car=()=>{const b=D.body.dataset;tx.dopo=G.tex(vedo('dopo'),0);const p=vedo('prof');tx.prof=p?G.tex(p,2):null;tx.prof?.pronta.catch(()=>{});tx.dopo.pronta.then(()=>{H.classList.add('gl');via()},()=>{});const altri=()=>{if(tx.prima)return;tx.prima=G.tex(vedo('prima'),1);['d1','d2','d3'].forEach((k,i)=>{if(b[k]&&!tx[k])tx[k]=G.tex(b[k],3+i);tx[k]?.pronta.catch(()=>{})});tx.prima.pronta.catch(()=>{})};tx.altri=altri};car();let or=vw>vh;RS.push(()=>{if(or!==(innerWidth>innerHeight)){or=!or;tx.prima=null;car();tx.altri()}});setTimeout(()=>tx.altri(),2500)}}
const stato={c:0,k:0,d:0,f:0};let cs=0,cx=0,cy=0,ini=0;misura();geometria();RS.push(()=>{misura();geometria()});D.fonts?.ready.then(()=>{misura();geometria();via()});new ResizeObserver(()=>{const y=tot;misura();geometria();via()}).observe($('.chieste')||M);
// si arriva da un collegamento diretto
if(location.hash){const s=stanze.find(s=>'#'+s.s.id===location.hash);if(s)setTimeout(()=>scrollTo(0,s.p[0].y0),80)}
const C=k=>rgb(k);const co={a:C('--va'),b:C('--vb'),d:C('--vc'),f:C('--vl')};let stOra=-1;const av=$('.avviso');
scena(strada,({t,dt,vel})=>{const y=scrollY;const w=dove(y);Object.assign(stato,w);if(!ini)ini=t;cs=Math.abs(cs-w.c)>3?w.c:lerp(cs,w.c,1-Math.exp(-dt*11));if(tx.altri&&cs>.2)tx.altri();
 const px=(P.x-.5),py=(P.y-.5);const pas=Math.sin(cs*Math.PI*2)*.012;cx=xdi(cs)+px*.05;cy=-py*.03+pas;const arrivo=1-ss(0,1.8,t-ini);const cz=zdi(cs)+arrivo*.5;
 M.parentNode;D.body.style.setProperty('--giu',Math.max(0,av.offsetHeight-y)+'px');
 for(const p of piani){const d=1+(p.i-cs)*PS+arrivo*.5,e=p.e;const primo=p.i&&piani[p.i-1].s!==p.s;const vis=d>.16&&d<(primo||p.aria?2.35:3.4);if(vis!==p.vis){p.vis=vis;e.classList.toggle('su',vis)}if(!vis)continue;const vivo=Math.abs(p.i-cs)<.3;if(vivo!==p.vivo){p.vivo=vivo;e.classList.toggle('vivo',vivo)}
  const o=Math.min(ss(.2,.5,d),p.tardi?1-ss(1.12,1.6,d):primo||p.aria?1-ss(1.55,2.2,d):1-ss(2.7,3.3,d));const lx=(p.X-cx)*PP,ly=(cy)*PP;const loc=p.i===w.k&&w.f===0?w.d:p.i<w.c?1:0;p.sc=p.sc===undefined?loc:lerp(p.sc,loc,1-Math.exp(-dt*14));const sy_=p.ext?(.5-p.sc)*(p.ext+20):0;const g=cl(d-1,-1,1.6);
  e.style.transform=`translate3d(${lx.toFixed(1)}px,${(ly+(p.foto?0:-18)).toFixed(1)}px,${(-(d-1)*PP).toFixed(1)}px) rotateY(${(-p.lato*g*24).toFixed(2)}deg)`;if(p.c&&!p.foto)p.c.style.translate=`0 ${sy_.toFixed(1)}px`;e.style.opacity=o.toFixed(3);e.style.zIndex=1000-p.i}
 const st=stanze.findIndex(s=>cs<=s.b+.6);if(st!==stOra){stOra=st;D.body.classList.toggle('dentro',st>0);stanze.forEach((s,i)=>s.b_.setAttribute('aria-current',i===st))}
 const ck=piani.find(p=>p.foto==='cambio');if(ck){const v=ck.i===w.k&&w.f===0?ss(.12,.86,w.d):ck.i<w.c?1:0;if(mano>=0&&(w.k!==ck.i||w.f>0))mano=-1;taglio=lerp(taglio,mano>=0?mano:v,1-Math.exp(-dt*10));if(mano<0&&ra)ra.value=taglio*100}
 if(!R||!H.classList.contains('gl'))return;const g=G.g,as=G.mis(vw<700?1.6:1.3);const chH=cv.clientHeight||vh;g.enable(g.DEPTH_TEST);g.disable(g.BLEND);g.clearColor(...co.f,1);g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT);
 // stesso centro prospettico del CSS (canvas alto lvh, mondo alto vh)
 const V=persp(2*Math.atan(chH/2/PP),as,.02,30);V[9]=0;const C3=[cx,cy,cz];
 g.useProgram(R.p);let u=R.u;g.uniformMatrix4fv(u.V,false,new Float32Array(V));g.uniform3f(u.uC,...C3);g.uniform3fv(u.uA,co.a);g.uniform3fv(u.uB,co.b);g.uniform3fv(u.uD,co.d);g.uniform3fv(u.uF,co.f);g.uniform1f(u.uW,HW);g.uniform1f(u.uH,HH);g.bindBuffer(g.ARRAY_BUFFER,buf);const at=[];for(const[n,k,o]of[['p',3,0],['n',3,12],['q',2,24],['m',4,32]]){const l=g.getAttribLocation(R.p,n);if(l<0)continue;g.enableVertexAttribArray(l);g.vertexAttribPointer(l,k,g.FLOAT,false,48,o);at.push(l)}g.drawArrays(g.TRIANGLES,0,nv);at.forEach(l=>g.disableVertexAttribArray(l));
 // fotografie
 g.useProgram(F.p);u=F.u;g.enable(g.BLEND);g.blendFunc(g.SRC_ALPHA,g.ONE_MINUS_SRC_ALPHA);g.uniformMatrix4fv(u.V,false,new Float32Array(V));g.uniform3f(u.uC,...C3);g.uniform3fv(u.uF,co.f);g.uniform1i(u.uD,2);g.bindBuffer(g.ARRAY_BUFFER,q0);g.bindBuffer(g.ELEMENT_ARRAY_BUFFER,qn);const lg=g.getAttribLocation(F.p,'g');g.enableVertexAttribArray(lg);g.vertexAttribPointer(lg,2,g.FLOAT,false,0,0);
 const foto=(T,un,o)=>{if(!T||!T.ok)return;g.uniform1i(u.uA,un);g.uniform3f(u.uO,...o.o);g.uniform2f(u.uS,...o.s);g.uniform2f(u.uTa,T.w,T.h);g.uniform1f(u.uRi,o.r||0);g.uniform1f(u.uYa,o.y||0);g.uniform2f(u.uIn,...(o.i||[0,0]));g.uniform1f(u.uCut,o.c===undefined?-1:o.c);g.uniform1f(u.uUsa,o.r&&tx.prof?.ok?1:0);g.uniform1f(u.uAl,o.a===undefined?1:o.a);g.uniform1f(u.uLu,o.l||0);g.uniform1f(u.uQu,o.q||0);g.uniform2f(u.uL,P.x,1-P.y);g.drawElements(g.TRIANGLES,qn.n,g.UNSIGNED_SHORT,0)};
 const FW=vw/PP,FH=chH/PP;const L=piani.filter(p=>p.foto&&Math.abs(p.i-cs)<2.2).sort((a,b)=>b.i-a.i);
 // quadri appesi alle pareti
 const kq=['d1','d2','d3','dopo'];for(let k=0;k<piani.length;k++){if(Math.abs(k+.5-cs)>3)continue;const p=piani[k];if(piani[k].foto&&k<2||p.s!==piani[k+1]?.s)continue;const n=kq[(k+seme)%4],T=tx[n];const sd=k%2?1:-1;foto(T,{dopo:0,d1:3,d2:4,d3:5}[n],{o:[sd*(HW-.012),.1,Math.round((zdi(k)-1)/2)*2],s:[.42,.52],y:-sd*Math.PI/2,q:1})}
 for(const p of L){const d=1+(p.i-cs)*PS,a=ss(.1,.42,d);if(a<=.01)continue;const z=zdi(p.i)-1;const vz=1-ss(1.9,2.6,d);if(p.foto!=='fine'&&vz<=.01)continue;
  if(p.foto==='apri')foto(tx.dopo,0,{o:[0,0,z],s:[FW*1.2,FH*1.16],r:.34,a});
  if(p.foto==='cambio'){const s=[Math.min(FW*1.14,HW*2),Math.min(FH*1.1,HH*2)];foto(tx.dopo,0,{o:[0,0,z],s,r:.2,a:a*vz});foto(tx.prima,1,{o:[0,0,z+.02],s,r:.2,a:a*vz,c:taglio})}
  if(p.foto[0]==='d'){const h=Math.min(FH*(vw<vh?.78:.86),HH*1.75),l=Math.min(h*.8,FW*.98);const X=vw>vh?p.X+(p.i===piani.find(q=>q.foto==='d1')?.i?FW*.16:0):p.X;foto(tx[p.foto],{d1:3,d2:4,d3:5}[p.foto],{o:[X,vw<vh?(p.foto==='d1'?.05:0.02):0,z],s:[l,Math.min(h,l*1.42)],i:[px*.55-p.lato*cl(d-1,-1,1)*.4,py*.38],l:1,a:a*vz})}
  if(p.foto==='fine')foto(tx.dopo,0,{o:[0,.0,z-.25],s:[Math.min(HW*1.9,FW*1.3),HH*1.94],r:.18,a:1})}
 g.disableVertexAttribArray(lg)},'0px');
})();
