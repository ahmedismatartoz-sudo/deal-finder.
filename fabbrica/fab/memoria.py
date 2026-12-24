"""memoria.py · ricorda tutto quello che e' uscito e impedisce le ripetizioni (regole.json → ripetizioni)"""
import json,time,datetime as T
from fab import libreria as L
R=json.load(open(L.Q+'/dati/regole.json'));RI=R['ripetizioni']
ora=lambda:T.datetime.now().isoformat(timespec='seconds');prima=lambda g:(T.datetime.now()-T.timedelta(days=g)).isoformat(timespec='seconds')
def tri(t): w=L.sem(t);return {' '.join(w[i:i+3]) for i in range(max(1,len(w)-2))}|{' '.join(w[i:i+2]) for i in range(max(1,len(w)-1))}
def simili(a,b): a,b=tri(a),tri(b);return len(a&b)/max(1,min(len(a),len(b)))
def parlato(C): return ' '.join(s.get('parlato','') for s in C['scene'])
def impronta(S): return '|'.join(f"{x['sequenza'] or '-'}@{x['ripresa']}" for x in S)
def segna(vid,C,S):
    """si chiama quando il video e' approvato"""
    c=L.db();q=ora();c.execute('delete from usi where video=?',(vid,));a=str(C['account'])
    righe=[(vid,'hook',C['hook']['parlato'],0,a,q),(vid,'apertura',S[0]['sequenza'] or S[0]['ripresa'],0,a,q),(vid,'ambiente_apertura',S[0]['ambiente'],0,a,q)]
    for i,x in enumerate(S):
        righe.append((vid,'ripresa',x['ripresa'],i,a,q))
        if x['sequenza']: righe.append((vid,'sequenza',x['sequenza'],i,a,q))
    c.executemany('insert into usi values(?,?,?,?,?,?)',righe)
    for t,k in(('sequenze','sequenza'),('riprese','ripresa')): c.execute(f"update {t} set usi=(select count(distinct video) from usi where cosa=? and chi={t}.id),ultimo=(select max(quando) from usi where cosa=? and chi={t}.id)",(k,k))
    c.commit()
def usate(cosa,giorni,account=None):
    c=L.db();q="select chi,count(*) n from usi where cosa=? and quando>=?"+(" and account=?" if account else "")+" group by chi";return {r['chi']:r['n'] for r in c.execute(q,(cosa,prima(giorni))+((str(account),) if account else ()))}
def problemi(C,S,vid=''):
    """cosa di questo video e' gia' stato visto: lista di frasi, vuota = nuovo davvero"""
    P=[];c=L.db();V=[dict(r) for r in c.execute("select * from video where stato in('approvato','in coda','pubblicato') and id<>?",(vid,))];t=parlato(C)
    for v in V:
        D=json.loads(v['copione']);s=simili(t,parlato(D))
        if s>RI['somiglianza_copione_max']: P.append(f"copione troppo simile a {v['id']} ({s:.0%})")
        if v['creato']>=prima(RI['hook_giorni']) and simili(C['hook']['parlato'],D['hook']['parlato'])>RI['somiglianza_hook_max']: P.append(f"hook gia' usato in {v['id']}")
        if S and v['impronta']==impronta(S): P.append(f"stesso montaggio di {v['id']}")
    if S:
        a=S[0]['sequenza'] or S[0]['ripresa']
        for r in c.execute("select video from usi where cosa='apertura' and chi=? and account=? and quando>=? and video<>?",(a,str(C['account']),prima(RI['apertura_giorni_stesso_account']),vid)): P.append(f"apertura gia' usata su questo account in {r[0]}")
        r=c.execute("select chi,video from usi where cosa='ambiente_apertura' and account=? and video<>? order by quando desc limit 1",(str(C['account']),vid)).fetchone()
        if r and r['chi']==S[0]['ambiente']: P.append(f"si apre nello stesso ambiente del video prima ({r['chi']})")
    return P
def rendimento():
    """media per hook, apertura, ambiente, tipo: che cosa funziona. Serve ai risultati veri, non inventa niente"""
    c=L.db();o={}
    for r in c.execute("select v.id,v.classe,avg(x.completamento) comp,avg(x.sec3) s3,sum(x.viste) viste,sum(x.condivisioni) cond from video v join risultati x on x.video=v.id group by v.id"):
        for k,v in json.loads(r['classe'] or '{}').items():
            d=o.setdefault(k,{}).setdefault(str(v),dict(n=0,viste=0,comp=0.,s3=0.,cond=0));d['n']+=1;d['viste']+=r['viste'] or 0;d['comp']+=r['comp'] or 0;d['s3']+=r['s3'] or 0;d['cond']+=r['cond'] or 0
    return {k:sorted(([v,d['n'],d['viste'],round(d['comp']/d['n'],3),round(d['s3']/d['n'],3),d['cond']] for v,d in q.items()),key=lambda x:(-x[3],-x[2])) for k,q in o.items()}
