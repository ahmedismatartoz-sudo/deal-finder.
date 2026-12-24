"""invio.py · consegna al programma che pubblica (quello che il titolare collega). Qui si prepara e si controlla la coda: con pubblicazione.automatica=false niente esce senza il suo si'.
Contratto: 23_READY_TO_PUBLISH/<id>/{video.mp4,copertina.jpg,scheda.json}; scheda = {id,account,turno,post{rete:{titolo,testo,hashtag,quando}},contenuto_ai,stato}. Le misure tornano con risultati()."""
import os,json,shutil,subprocess,re,datetime as T
from fab import libreria as L,memoria as M
P=M.R['pubblicazione'];CODA=L.RADICE+'/23_READY_TO_PUBLISH'
def post(C):
    """titolo e testo per ogni rete, dallo stesso video: YouTube vuole un titolo vero, TikTok e Instagram la prima riga forte"""
    t=C.get('titolo') or C['hook']['schermo'];h=['#'+x.lstrip('#').lower() for x in C.get('hashtag',[])][:P['hashtag'][1]];d=C['didascalia'].strip();inv=C['cta'].rstrip('.')+'.';H=' '.join(h)
    return dict(instagram=dict(titolo=t,testo=f"{C['hook']['parlato']}\n\n{d}\n\n{inv}\n\n{H}"),tiktok=dict(titolo=t,testo=f"{t}. {d} {inv} {' '.join(h[:4])}"),youtube=dict(titolo=t[:90],testo=f"{C['hook']['parlato']}\n\n{d}\n\n{inv}\n\n{H} #shorts"))
def scade(q): x=q.strftime('%H:%M');a,b=P['mai_fra'];return x>=a or x<b
def controlla(C,account=None,quando=None,id_=None):
    """le regole dei post: lista di motivi per cui NON puo' uscire (vuota = puo')"""
    from fab import controllo as K
    E=[];a=str(account or C['account']);t=C.get('titolo') or '';d=C.get('didascalia') or '';x=P['titolo']['caratteri'];y=P['descrizione']['caratteri']
    if not x[0]<=len(t)<=x[1]: E.append(f"titolo di {len(t)} caratteri, servono {x[0]}-{x[1]}")
    if t.isupper() or '!!' in t: E.append('titolo gridato')
    if not y[0]<=len(d)<=y[1]: E.append(f"descrizione di {len(d)} caratteri, servono {y[0]}-{y[1]}")
    if not P['hashtag'][0]<=len(C.get('hashtag',[]))<=P['hashtag'][1]: E.append('hashtag troppi o pochi')
    import sys;sys.path[:0]=[L.Q+'/dati'];import sequenze as Z;SQ={q['id']:q for q in Z.Q};r=lambda s:{w[:max(4,len(w)-2)] for w in L.sem(s)}-{w[:max(4,len(w)-2)] for w in L.VUOTE}
    v=r(M.parlato(C)+' '+' '.join(SQ[s['sequenza']]['titolo']+' '+SQ[s['sequenza']]['chiavi'] for s in C['scene'] if s.get('sequenza') in SQ))
    for n,s in(('titolo',t),('descrizione',d)):
        k=len(r(s)&v);m=1 if n=='titolo' else P['parole_in_comune_con_il_video_min']
        if k<m: E.append(f"{n} non parla del video ({k} parole in comune)")
    if K.cifre(M.parlato(C)) or any(SQ.get(s.get('sequenza'),{}).get('tipo')!='sito' for s in C['scene'] if s.get('sequenza')):
        if not re.search(r'dati di prova|dimostra',d,re.I): E.append('manca la scritta che sono dati di prova')
    if any(w.lower() in (t+d).lower() for w in M.R['vietate']) or K.TEL.search(t+d) or K.MAIL.search(t+d): E.append('frase vietata o dato personale nel testo')
    c=L.db()
    for q in c.execute("select id,copione from video where stato in('approvato','in coda','pubblicato') and id<>?",(id_ or C['id'],)):
        D=json.loads(q['copione'])
        if M.simili(d,D.get('didascalia',''))>P['descrizione']['somiglianza_max']: E.append('descrizione quasi uguale a '+q['id'])
        if t and t.lower()==(D.get('titolo') or '').lower(): E.append('titolo gia\' usato in '+q['id'])
    for q in uscite_fatte():
        if q['video']==C['id'] and (q['account']==a or str(q['account'])!=str(C['account'])): E.append(f"gia' uscito sull'account {q['account']}")
        if quando and q['account']==a and q['video']!=C['id'] and abs((T.datetime.fromisoformat(q['quando'])-quando).total_seconds())<P['distanza_minima_ore']*3600: E.append('troppo vicino a un altro post dello stesso account')
    if quando and scade(quando): E.append('orario notturno')
    if quando and sum(q['account']==a and q['quando'][:10]==quando.isoformat()[:10] for q in {(q['video'],q['account'],q['quando'][:10]):q for q in uscite_fatte()}.values())>=P['video_al_giorno_per_account']: E.append('account gia\' al massimo di oggi')
    return list(dict.fromkeys(E))
def _tab():
    c=L.db();c.execute("create table if not exists uscite(video text,account text,rete text,quando text,stato text,link text,errore text,primary key(video,rete))");return c
def uscite_fatte(): return [dict(r) for r in _tab().execute("select * from uscite where stato in('programmato','uscito')")]
def segna(video,account,rete,quando,stato,link=None,errore=None):
    """una riga sola per video e rete: anche se il programma riparte non puo' uscire due volte"""
    c=_tab();c.execute("insert into uscite values(?,?,?,?,?,?,?) on conflict(video,rete) do update set stato=excluded.stato,link=coalesce(excluded.link,link),errore=excluded.errore where uscite.stato<>'uscito'",(video,str(account),rete,quando,stato,link,errore));c.commit()
def in_coda(C,r,quando=None):
    d=f"{CODA}/{C['id']}";os.makedirs(d,exist_ok=True);shutil.copy(r['file'],d+'/video.mp4');subprocess.run(['ffmpeg','-y','-v','error','-ss','1.2','-i',r['file'],'-frames:v','1','-q:v','2',d+'/copertina.jpg'],check=True);E=controlla(C)
    json.dump(dict(id=C['id'],account=C['account'],turno=C.get('turno',0),post=post(C),quando=quando,contenuto_ai=P['etichetta_ai'],stato='da approvare' if not E else 'da sistemare',motivi=E),open(d+'/scheda.json','w'),ensure_ascii=False,indent=1);return d,E
def risultati(L_):
    """[{video,rete,viste,sec3,completamento,condivisioni,salvataggi,commenti,clic,contatti,vendite}] letti dalle reti: aggiornano la memoria"""
    c=L.db();c.executemany("insert into risultati(video,rete,quando,viste,sec3,completamento,condivisioni,salvataggi,commenti,clic,contatti,vendite) values(:video,:rete,:quando,:viste,:sec3,:completamento,:condivisioni,:salvataggi,:commenti,:clic,:contatti,:vendite)",[dict(dict.fromkeys(('sec3','completamento','condivisioni','salvataggi','commenti','clic','contatti','vendite')),quando=M.ora(),**x) for x in L_]);c.commit()
