import re,pathlib,base64,json
W=pathlib.Path("../../dealfinder/web/static/scovo")
h=(W/"studio.html").read_text()
body=re.search(r"<body[^>]*>(.*)</body>",h,re.S).group(1)
body=re.sub(r"<noscript>.*?</noscript>","",body,flags=re.S)
css=lambda n:(W/n).read_text()
font="data:font/woff2;base64,"+base64.b64encode((W/"studio-inter.woff2").read_bytes()).decode()
stili=[css("studio_base.css"),css("studio.css"),*[css(n+".css").replace("studio-inter.woff2",font) for n in ("studio_nuovo","studio_nuovo_jarvis","studio_nuovo_sezioni","studio_nuovo_comodo","studio_nuovo_moto","studio_nuovo_palco","studio_nuovo_guscio","studio_scene_officina","studio_scene_auto","studio_scene_clienti","studio_scene_vetrina")],css("studio_scene.css")]
mod=[m+".js" for m in "studio_jarvis_stato studio studio_voce_classica studio_nuovo studio_nuovo_jarvis studio_nuovo_sezioni studio_nuovo_comodo studio_nuovo_moto studio_nuovo_palco studio_nuovo_guscio studio_scene_officina studio_scene_auto studio_scene_clienti studio_scene_vetrina studio_scene studio_voce_live studio_prezzi studio_posta studio_notifiche studio_crm studio_video studio_officina studio_passaggi studio_auto studio_portali studio_browser studio_conti studio_su_misura studio_tutto studio_social studio_sito studio_permuta studio_b2b studio_chat studio_proattivo studio_assistente studio_planner studio_inbox".split()]
sc=lambda t:"<script>"+t.replace("</script","<\\/script")+"</script>"
base=open("base.js").read(); foto=re.search(r'const k=Number\(u\.pathname\.slice\(11\)\)%6,c=(\[\[.*?\]\])\[k\]',base).group(1); svg=re.search(r'body:`(<svg.*?</svg>)`',base,re.S).group(1)
finto='''(()=>{const M={};let LS=null;try{LS=window.localStorage;LS.getItem("x")}catch(e){LS=null}
const g=(k)=>{try{return LS?LS.getItem(k):(k in M?M[k]:null)}catch(e){return null}},s=(k,v)=>{try{LS?LS.setItem(k,v):M[k]=v}catch(e){}};
const d=new Date(),o=d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");
for(const [k,v] of Object.entries({token:"demo","studio.benvenuto":1,"studio.ascolto":"tocco","studio.briefing":o,"studio.giornata":o}))s("scovo."+k,JSON.stringify(v));
if(!LS)try{Object.defineProperty(window,"localStorage",{value:{getItem:g,setItem:s,removeItem:k=>{delete M[k]}},configurable:true})}catch(e){}
document.documentElement.classList.add("nx");document.documentElement.dataset.theme="light";document.documentElement.lang="it";document.body.className="st-body";
const FC=%s,foto=n=>{const c=FC[Number(n)%%6];return "data:image/svg+xml,"+encodeURIComponent(`%s`)};
const vera=window.fetch;window.fetch=async(u,op={})=>{const x=new URL(String(u&&u.url||u),"https://studio.demo");if(x.pathname.startsWith("/api/")){await new Promise(r=>setTimeout(r,90+Math.random()*120));const r=DatiDemo(op.method||(op.body?"POST":"GET"),x.pathname,x.searchParams,typeof op.body==="string"?op.body:"{}");
return new Response(JSON.stringify(r==null?{error:"In questa anteprima non è disponibile"}:r).replace(/"\\/demo-foto\\/(\\d+)"/g,(m,n)=>JSON.stringify(foto(n))),{status:r==null?404:200,headers:{"content-type":"application/json"}})}return vera(u,op)};
document.addEventListener("click",e=>{const a=e.target.closest&&e.target.closest("a[href]");if(a&&!a.getAttribute("href").startsWith("#")){e.preventDefault();window.Studio&&Studio.toast("Nell'anteprima i collegamenti esterni sono spenti")}},true);
/* la bacheca ricorda gli spostamenti finché la pagina è aperta */})();'''%(foto,svg)
demo=".nx-demo{position:fixed;z-index:40;right:18px;bottom:10px;font:400 12px/16px var(--body);color:var(--muted);pointer-events:none}@media(max-width:979px){.nx-demo{position:static;text-align:center;padding:0 0 96px;margin-top:-90px}}"
out='<title>Skovo Studio nuovo</title>\n<meta name="claude:search" content="Anteprima cliccabile del gestionale Skovo Studio con la grafica nuova: Oggi, officina a bacheca, agenda settimanale, stock, clienti, conti, occasioni e tutte le altre sezioni, con dati di esempio. Stile chiaro e minimale, animato, per computer e telefono.">\n'
out+="".join("<style>"+c.replace("</style","")+"</style>\n" for c in stili)+"<style>"+demo+"</style>\n"+body
out+="\n<div class=\"nx-demo\">Anteprima con dati di esempio</div>\n"+sc(open("dati.js").read())+sc(finto)+"\n"+"\n".join(sc((W/m).read_text()) for m in mod)
pathlib.Path("/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/ng/skovo-studio-nuovo.html").write_text(out); print(len(out)//1024,"KB")
