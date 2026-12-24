"""giornata.py · il lavoro di ogni giorno: dieci account, dieci video diversi, tre reti. I tipi ruotano, cosi' lo stesso account non riceve ogni giorno lo stesso genere."""
import datetime as T,json
from fab import memoria as M
def piano(g=None):
    """i dieci video del giorno: uno per account (lo stesso numero di account su ogni piattaforma), tutti di tipo diverso"""
    import datetime as T;g=g or T.date.today();n=M.R['pubblicazione']['video_al_giorno_per_account'];O=[]
    oggi={}
    for k in range(n):
        for p in turno(g,k,oggi): O.append(dict(p,id=p['id']+('abc'[k] if n>1 else ''),turno=k));oggi.setdefault(p['account'],[]).append(p['base'])
    return sorted(O,key=lambda x:(x['account'],x['turno']))
def turno(g,k=0,oggi={}):
    import numpy as np;from scipy.optimize import linear_sum_assignment as asse
    g=g or T.date.today();R=M.R;A=R['account'];G=R['giornata'];n=g.toordinal()+k*4;O=[];c=M.L.db();ieri={a['n']:[r['tipo'] for r in c.execute("select tipo from video where account=? order by creato desc limit 3",(str(a['n']),))] for a in A}
    P=np.array([[3*(len(set(x['cat'])&set(a['cat'])) or -3)-2.5*ieri[a['n']].count(x['tipo'])-7*oggi.get(a['n'],[]).count(x['tipo'])+((x['n']*7+n*3+a['n']*5)%10)*.12 for x in G] for a in A])
    for i,j in zip(*asse(-P)):
        a,s=A[i],G[j];cat=sorted(set(s['cat'])&set(a['cat']));O.append(dict(base=s['tipo'],id=f"{g:%Y%m%d}_{a['n']:02d}",account=a['n'],tema=a['tema'],tono=a['tono'],tipo=s['tipo'] if cat else ('Prima e dopo','Esperimento','Un consiglio utile')[k%3],durata=s['durata'],cat=cat or a['cat']))
    return sorted(O,key=lambda x:x['account'])
FESTE={(1,1),(1,6),(4,25),(5,1),(6,2),(8,15),(11,1),(12,8),(12,25),(12,26)}
def orario(g,account,turno):
    """orario giusto per giorno e turno; gli account escono a qualche minuto di distanza, mai tutti insieme, e il minuto cambia ogni giorno"""
    P=M.R['pubblicazione'];turno=turno if P['video_al_giorno_per_account']>1 else (account+g.toordinal())%3   # un post al giorno: gli account si dividono le tre fasce e cambiano fascia ogni giorno
    h=P['orari']['festivi' if g.weekday()==6 or (g.month,g.day) in FESTE else 'feriali'][turno];b=T.datetime.combine(g,T.time(*map(int,h.split(':'))));return b+T.timedelta(minutes=(account-1)*P['scarto_minuti_fra_account']+(g.toordinal()*7+account*3)%4)
def uscite(g=None):
    """10 video x 3 piattaforme: il video dell'account n va sull'account n di Instagram, di TikTok e di YouTube, una volta sola, e da nessun'altra parte"""
    g=g or T.date.today();return [dict(video=p['id'],account=p['account'],rete=r,quando=orario(g,p['account'],p['turno']).isoformat()) for p in piano(g) for r in M.R['pubblicazione']['reti']]
