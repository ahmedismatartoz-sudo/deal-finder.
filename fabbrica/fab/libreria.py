"""libreria.py · l'archivio permanente: cartelle, schede, ricerca. Una sola tabella (sqlite qui, Postgres/Supabase domani: DATABASE_FABBRICA) piu' una cartella per sequenza, leggibile anche senza programma."""
import os,json,sqlite3,re,time,unicodedata,math
Q=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));RADICE=os.environ.get('LIBRERIA',Q+'/libreria')
ALBERO=["01_ENVIRONMENTS","02_CARS","03_CHARACTERS","04_JARVIS","05_MANAGEMENT_SOFTWARE","06_WEBSITES","07_WORKSHOP","08_SPARE_PARTS","09_PACKAGES","10_VISUAL_HOOKS","11_TRANSITIONS","12_CAMERA_MOVEMENTS","13_LIGHTING","14_UI_COMPONENTS","15_ANIMATED_TEXT","16_SOUND_EFFECTS","17_MUSIC","18_VOICES","19_SUBTITLES","20_CTA","21_TEMPLATES","22_USED_VIDEOS","23_READY_TO_PUBLISH","24_PERFORMANCE_DATA"]
CASA={1:"04_JARVIS",5:"04_JARVIS",10:"07_WORKSHOP",11:"08_SPARE_PARTS",12:"09_PACKAGES",**{c:"06_WEBSITES" for c in range(15,21)}}
sem=lambda t:re.findall(r'[a-z0-9]{2,}',unicodedata.normalize('NFKD',str(t).lower()).encode('ascii','ignore').decode())
VUOTE=set("il lo la gli le un una uno di da del della dei delle dal dalla in nel nella con su sul sulla per tra fra che chi cui non piu come dove quando cosa sono hai ha ho sei siamo mi ti si ci vi al alla ai agli alle ed se ma anche gia fammi vedere mostra trova animazione video scena sequenza jarvis".split())
SIN={"macchina":"auto","macchine":"auto","vettura":"auto","chat":"whatsapp messaggi","messaggio":"messaggi whatsapp","telefonata":"chiamata telefono voce","soldi":"margine pagamenti","guadagno":"margine","sconto":"prezzo","ribasso":"prezzo","calendario":"agenda","riparazione":"officina","meccanico":"officina","pezzi":"ricambi","pacco":"spedizione","corriere":"spedizione","sito":"homepage sito","instagram":"social","reel":"video social","affare":"occasioni opportunita","annuncio":"annunci pubblica","cliente":"cliente contatto","notte":"notte buio"}
def cartella(q): d=f"{RADICE}/{CASA.get(q['cat'],'05_MANAGEMENT_SOFTWARE')}/{q['id']}";os.makedirs(d,exist_ok=True);return d
def pianta():
    for a in ALBERO: os.makedirs(f'{RADICE}/{a}',exist_ok=True)
def _j(p,x):
    t=json.dumps(x,ensure_ascii=False,indent=1)
    if not os.path.exists(p) or open(p).read()!=t: open(p+'.t','w').write(t);os.replace(p+'.t',p)
AMB={"auto":["salone","studio_nero","studio_bianco"],"telefono":["ufficio_sera","ufficio_notte","bar_esterno","camera_notte","officina_banco","officina_auto","studio_nero","studio_bianco","studio_tunnel"],"computer":["ufficio_sera","ufficio_notte","bar_esterno","officina_banco","studio_nero","studio_bianco","studio_tunnel"],"tablet":["ufficio_sera","ufficio_notte","studio_nero","studio_bianco"]}
def scrivi_scheda(q):
    """config.json (parametrica) + camera.json + lighting.json + metadata.json: tutto cio' che serve per rifarla o variarla"""
    import sys;sys.path[:0]=[Q+"/dati"];import sequenze as Z
    d=cartella(q);c=dict(scene_id=q['id'],duration=q['durata'],environment=AMB[q['formato']][0],vehicle=None,theme='chiaro',speed=1,transition_in='taglio_in_movimento',transition_out='attraversa_schermo',demo_data=True,gestionale=q['g'])
    if q['tipo']=='sito': c['sito']=q['sito']
    _j(d+'/config.json',c);_j(d+'/camera.json',dict(varianti=["dolly_in","orbita_dx","orbita_sx","avvicina_posa","cinematografico","entra_schermo"],velocita=1.,intensita=1.));_j(d+'/lighting.json',dict(schermo=.7,livello=1.,arco='fermo',colore=[.55,.70,1.]))
    m=d+'/metadata.json';v=json.load(open(m)) if os.path.exists(m) else {}
    _j(m,dict(id=q['id'],category=Z.CAT[q['cat']],cat=q['cat'],product='siti' if q['cat']>14 else 'gestionale',title=q['titolo'],description=descrivi(q),keywords=sorted(set(sem(q['chiavi'])+sem(q['titolo'])+sem(Z.CAT[q['cat']]))-VUOTE),duration_min=3,duration_max=q['durata'],hook_compatible=q['cat'] in(1,2,3,4,5,6,11,16,17),environments=AMB[q['formato']],device=q['formato'],editable=["testi","auto","prezzi","km","nomi","conversazione","ambiente","camera","luce","velocita","durata"],voice_embedded=False,music_embedded=False,usage_count=v.get('usage_count',0),last_used=v.get('last_used'),version=v.get('version',1)));return d
def descrivi(q):
    for a in q['g'].get('azioni',[]):
        if 'jarvis' in a: return f"Si chiede: «{a['jarvis']['domanda']}» e Jarvis risponde: «{a['jarvis']['risposta']}»"
    return f"{q['titolo']}: si usa la sezione «{q['g'].get('sezione') or q.get('sito')}» con tocchi e scorrimenti veri"
def db():
    c=sqlite3.connect(os.environ.get('FABBRICA_DB',RADICE+'/fabbrica.db'),timeout=30);c.row_factory=sqlite3.Row
    c.executescript("""create table if not exists sequenze(id text primary key,cat int,prodotto text,titolo text,descrizione text,chiavi text,formato text,durata real,stato text,cartella text,usi int default 0,ultimo text,versione int default 1);
    create table if not exists riprese(id text primary key,ambiente text,bersaglio text,movimento text,durata real,scheda text,fotogrammi int,stato text,usi int default 0,ultimo text);
    create table if not exists video(id text primary key,creato text,account text,tema text,tipo text,copione text,scaletta text,impronta text,stato text,controllo text,file text,durata real,uscita text,classe text);
    create table if not exists usi(video text,cosa text,chi text,posto int,account text,quando text);
    create table if not exists risultati(video text,rete text,quando text,viste int,sec3 real,completamento real,condivisioni int,salvataggi int,commenti int,clic int);
    create index if not exists i_usi on usi(cosa,chi,quando);""")
    h={r[1] for r in c.execute("pragma table_info(risultati)")}
    for k in("contatti","vendite"):
        if k not in h: c.execute(f"alter table risultati add column {k} int")
    return c
def registra():
    """rilegge cartelle e riprese e aggiorna la tabella: lo stato e' quello che c'e' davvero sul disco"""
    import sys;sys.path[:0]=[Q,Q+'/dati'];import sequenze as Z;pianta();c=db()
    for q in Z.Q:
        d=scrivi_scheda(q);m=json.load(open(d+'/metadata.json'));s='pronta' if os.path.exists(d+'/ui.mp4') else 'da girare'
        c.execute("insert into sequenze(id,cat,prodotto,titolo,descrizione,chiavi,formato,durata,stato,cartella) values(?,?,?,?,?,?,?,?,?,?) on conflict(id) do update set titolo=excluded.titolo,descrizione=excluded.descrizione,chiavi=excluded.chiavi,formato=excluded.formato,durata=excluded.durata,stato=excluded.stato",(q['id'],q['cat'],m['product'],q['titolo'],m['description'],' '.join(m['keywords']),q['formato'],q['durata'],s,os.path.relpath(d,RADICE)))
    c.execute(f"delete from sequenze where id not in({','.join('?'*len(Z.Q))})",[q['id'] for q in Z.Q])
    P=json.load(open(Q+'/gira/schede.json'));R=os.environ.get('RIPRESE',RADICE+'/01_ENVIRONMENTS/riprese')
    for i,s in P.items():
        g=f'{R}/pl_{i}';n=len([f for f in os.listdir(g) if f.endswith('.jpg')]) if os.path.isdir(g) else 0;v=1
        if n: v=max(float(f[:7]) for f in os.listdir(g) if f.endswith('.jpg'))/s['durata']
        st='pronta' if n and v>.985 and buchi(g,s['durata']) else 'in resa' if n else 'da girare'
        c.execute("insert into riprese(id,ambiente,bersaglio,movimento,durata,scheda,fotogrammi,stato) values(?,?,?,?,?,?,?,?) on conflict(id) do update set scheda=excluded.scheda,fotogrammi=excluded.fotogrammi,stato=excluded.stato,durata=excluded.durata",(i,s['ambiente'],s['bersaglio'],s['movimento'],s['durata'],json.dumps(s),n,st))
    c.commit();return {k:dict(c.execute(f"select stato,count(*) from {k} group by 1").fetchall()) for k in('sequenze','riprese')}
def buchi(g,dur):
    """la ripresa e' finita davvero? confronta con il piano dei fotogrammi scritto da Blender"""
    p=g+'/piano.json'
    if not os.path.exists(p): return False
    F=set(os.listdir(g));return all(t+'.jpg' in F and t+'.a.png' in F for t in json.load(open(p)))
def cerca(testo,prodotto=None,formato=None,solo_pronte=True,quante=10,escludi=()):
    """ricerca in italiano: parole, sinonimi e radici, pesate per quanto sono rare. «auto ferme da mesi» -> 06_3"""
    c=db();R=[dict(r) for r in c.execute("select * from sequenze")];P=set()
    for p in sem(testo): P.add(p);P|=set(SIN.get(p,'').split())
    P-=VUOTE;D={r['id']:sem(r['titolo'])*3+sem(r['chiavi'])*2+sem(r['descrizione']) for r in R};rad=lambda p:p[:max(4,len(p)-2)];n=len(R);df={}
    for p in P: df[p]=sum(any(rad(w)==rad(p) for w in d) for d in D.values())
    o=[]
    for r in R:
        if (solo_pronte and r['stato']!='pronta') or (prodotto and r['prodotto']!=prodotto) or (formato and r['formato']!=formato) or r['id'] in escludi: continue
        v=sum(math.log(1+n/df[p])*min(3,sum(rad(w)==rad(p) for w in D[r['id']])) for p in P if df[p])
        if v>0 or not P: o.append((v-.15*r['usi'],r))
    return [dict(r,punti=round(v,2)) for v,r in sorted(o,key=lambda x:-x[0])[:quante]]
if __name__=='__main__':
    import sys
    if len(sys.argv)>1 and sys.argv[1]=='cerca': [print(r['punti'],r['id'],'·',r['titolo']) for r in cerca(' '.join(sys.argv[2:]),solo_pronte=False)]
    else: print(registra())
