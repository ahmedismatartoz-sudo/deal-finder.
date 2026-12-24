"""vetrina.py · la libreria da guardare: anteprime, copertine, catalogo.json. servi() accende la pagina con i tasti che lavorano davvero (modifica, duplica, variante, aggiungi al video)."""
import os,json,subprocess,re,time,copy
from fab import libreria as L,memoria as M,regia
V=L.Q+'/vetrina';FF=['ffmpeg','-y','-v','error']
def piccola(u,d,largo=False):
    """preview.mp4 leggera e thumbnail.webp, rifatte solo se il video e' cambiato"""
    p,t=d+'/preview.mp4',d+'/thumbnail.webp'
    if not os.path.exists(p) or os.path.getmtime(p)<os.path.getmtime(u): subprocess.run(FF+['-i',u,'-vf',"scale='if(gt(iw,ih),480,270)':-2,fps=20",'-an','-c:v','libx264','-preset','veryfast','-crf','30','-pix_fmt','yuv420p','-movflags','+faststart',p],check=True);n=float(subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',u],capture_output=True,text=True).stdout or 2);subprocess.run(FF+['-ss',str(n*.55),'-i',u,'-frames:v','1','-vf',"scale='if(gt(iw,ih),480,270)':-2",t],check=True)
def riprese_anteprime():
    R=os.environ.get('RIPRESE',L.RADICE+'/01_ENVIRONMENTS/riprese')
    for r in L.db().execute("select id from riprese where stato='pronta'").fetchall():
        d=f"{L.RADICE}/12_CAMERA_MOVEMENTS/{r['id']}";os.makedirs(d,exist_ok=True);g=f"{R}/pl_{r['id']}"
        if os.path.exists(d+'/preview.mp4'): continue
        T=sorted(f for f in os.listdir(g) if re.fullmatch(r'\d+\.\d+\.jpg',f));l=d+'/lista.txt';open(l,'w').write(''.join(f"file '{g}/{f}'\nduration {float((T+[f'{float(f[:7])+.034:07.3f}'])[i+1][:7])-float(f[:7]):.4f}\n" for i,f in enumerate(T)));subprocess.run(FF+['-f','concat','-safe','0','-i',l,'-vf','scale=270:-2,fps=20','-c:v','libx264','-preset','veryfast','-crf','30','-pix_fmt','yuv420p','-movflags','+faststart',d+'/preview.mp4'],check=True);subprocess.run(FF+['-i',g+'/'+T[len(T)//2],'-vf','scale=270:-2',d+'/thumbnail.webp'],check=True)
def catalogo():
    c=L.db();P=json.load(open(L.Q+'/gira/schede.json'));O=[];per={r['chi']:dict(r) for r in c.execute("select u.chi,avg(x.completamento) comp,sum(x.viste) viste from usi u join risultati x on x.video=u.video where u.cosa in('sequenza','ripresa') group by u.chi")}
    for r in c.execute("select * from sequenze order by cat,id"):
        b=regia.FAM[r['formato']];O.append(dict(id=r['id'],gruppo=r['cat'],nome=r['titolo'],testo=r['descrizione'],chiavi=r['chiavi'],tipo=r['formato'],durata=r['durata'],stato=r['stato'],usi=r['usi'],ultimo=r['ultimo'],varianti=sum(p['bersaglio']==b for p in P.values()),ambienti=sorted({p['ambiente'] for p in P.values() if p['bersaglio']==b}),resa=per.get(r['id']),d=r['cartella'],img=os.path.exists(f"{L.RADICE}/{r['cartella']}/preview.mp4")))
    for r in c.execute("select * from riprese order by ambiente,bersaglio"):
        s=json.loads(r['scheda']);n=f"{r['ambiente'].replace('_',' ')} · {r['movimento'].replace('_',' ')}";O.append(dict(id=r['id'],gruppo=101,nome=n[0].upper()+n[1:],testo='Ripresa 3D: '+(f"auto {s.get('auto',{}).get('modello','classe_g')}" if r['bersaglio']=='auto' else r['bersaglio']),chiavi=n+' '+r['bersaglio']+' '+s.get('auto',{}).get('modello','')+(' notte buio' if 'notte' in r['ambiente'] or 'nero' in r['ambiente'] else ''),tipo='telefono',durata=r['durata'],stato=r['stato'],usi=r['usi'],ultimo=r['ultimo'],varianti=1,ambienti=[r['ambiente']],resa=per.get(r['id']),d='12_CAMERA_MOVEMENTS/'+r['id'],img=os.path.exists(f"{L.RADICE}/12_CAMERA_MOVEMENTS/{r['id']}/preview.mp4")))
    import sys;sys.path[:0]=[L.Q+'/dati'];import sequenze as Z
    W=[dict(id=r['id'],gruppo=100,nome=json.loads(r['copione'])['hook']['schermo'],testo=json.loads(r['copione'])['hook']['parlato'],chiavi=r['tema'],tipo='telefono',durata=round(r['durata']),stato=r['stato'],usi=0,ultimo=r['creato'],varianti=1,ambienti=[],resa=None,d='22_USED_VIDEOS/'+r['id'],img=os.path.exists(f"{L.RADICE}/22_USED_VIDEOS/{r['id']}/preview.mp4")) for r in c.execute("select * from video order by creato desc")]
    return dict(gruppi={**{k:v for k,v in Z.CAT.items()},100:'Video finiti',101:'Riprese 3D e movimenti di camera'},voci=W+O,quando=M.ora())
def fai():
    L.registra()
    for r in L.db().execute("select cartella from sequenze where stato='pronta'").fetchall(): d=f"{L.RADICE}/{r['cartella']}";piccola(d+'/ui.mp4',d)
    for r in L.db().execute("select id,file from video").fetchall():
        if os.path.exists(r['file']): piccola(r['file'],os.path.dirname(r['file']))
    riprese_anteprime();K=catalogo();json.dump(K,open(V+'/catalogo.json','w'),ensure_ascii=False);return f"{len(K['voci'])} voci, {sum(v['img'] for v in K['voci'])} con anteprima → {V}/index.html"
# ───────── i tasti
def azione(a,b):
    import sys;sys.path[:0]=[L.Q+'/dati'];import sequenze as Z;f=L.Q+'/dati/varianti.json';X=json.load(open(f)) if os.path.exists(f) else []
    if a=='aggiungi':
        p=L.Q+'/copioni/bozza.json';B=json.load(open(p)) if os.path.exists(p) else dict(scene=[]);B['scene'].append(dict(parlato='',**({'sequenza':b['id']} if b['id'][:2].isdigit() else {'ripresa':b['id']})));json.dump(B,open(p,'w'),ensure_ascii=False,indent=1);return dict(ok=True,dico=f"Aggiunta al video in bozza ({len(B['scene'])} scene)")
    if a in('duplica','modifica','variante'):
        q=next((q for q in Z.Q if q['id']==b['id']),None)
        if q is None:   # ripresa 3D: la variante e' un altro movimento sulla stessa scena
            P=json.load(open(L.Q+'/gira/schede.json'));s=copy.deepcopy(P[b['id']]);s['movimento']=b.get('movimento') or next(m for m in('cinematografico','spirale','gru_giu','pendolo','arco_basso','laterale_dx','laterale_sx','dolly_in','orbita_dx','orbita_sx') if '_'.join((s['ambiente'],s['bersaglio'],m)) not in P);i='_'.join((s['ambiente'],s['bersaglio'],s['movimento']))+('_'+s['auto']['modello'] if 'auto' in s else '');P[i]=s;json.dump(P,open(L.Q+'/gira/schede.json','w'),indent=0,ensure_ascii=False);return dict(ok=True,dico='Nuova ripresa in lista: '+i)
        n=copy.deepcopy(q);
        if a!='modifica': n['id']=f"{q['id'][:40]}_v{1+sum(x['id'].startswith(q['id'][:40]) for x in X)+1}"
        for k,v in (b.get('campi') or {}).items():
            j=next((z['jarvis'] for z in n['g'].get('azioni',[]) if 'jarvis' in z),None)
            if k in('domanda','risposta') and j: j[k]=v
            elif k=='titolo': n['titolo']=v
            elif k=='sostituisci': n['g'].setdefault('par',{})['sostituisci']=v
        X=[x for x in X if x['id']!=n['id']]+[n];json.dump(X,open(f,'w'),ensure_ascii=False,indent=1);return dict(ok=True,dico=('Modificata' if a=='modifica' else 'Creata')+': '+n['id']+'. La rigira il prossimo giro.')
    return dict(ok=False,dico='tasto sconosciuto')
def servi(porta=8770):
    from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
    class H(SimpleHTTPRequestHandler):
        def __init__(s,*a,**k): super().__init__(*a,directory=L.Q,**k)
        def log_message(s,*a): pass
        def do_POST(s):
            try: r=azione(s.path.rsplit('/',1)[-1],json.loads(s.rfile.read(int(s.headers['Content-Length']))))
            except Exception as e: r=dict(ok=False,dico=str(e)[:200])
            b=json.dumps(r,ensure_ascii=False).encode();s.send_response(200);s.send_header('Content-Type','application/json');s.send_header('Content-Length',str(len(b)));s.end_headers();s.wfile.write(b)
    print(f'http://127.0.0.1:{porta}/vetrina/');ThreadingHTTPServer(('127.0.0.1',porta),H).serve_forever()
