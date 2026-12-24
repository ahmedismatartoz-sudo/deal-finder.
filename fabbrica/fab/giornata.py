"""giornata.py · il lavoro di ogni giorno: dieci account, dieci video diversi, tre reti. I tipi ruotano, cosi' lo stesso account non riceve ogni giorno lo stesso genere."""
import datetime as T,json
from fab import memoria as M
def piano(g=None):
    import numpy as np;from scipy.optimize import linear_sum_assignment as asse
    g=g or T.date.today();R=M.R;A=R['account'];G=R['giornata'];n=g.toordinal();O=[];c=M.L.db();ieri={a['n']:[r['tipo'] for r in c.execute("select tipo from video where account=? order by creato desc limit 3",(str(a['n']),))] for a in A}
    P=np.array([[3*(len(set(x['cat'])&set(a['cat'])) or -3)-2.5*ieri[a['n']].count(x['tipo'])+((x['n']*7+n*3+a['n']*5)%10)*.12 for x in G] for a in A])
    for i,j in zip(*asse(-P)):
        a,s=A[i],G[j];cat=sorted(set(s['cat'])&set(a['cat']));O.append(dict(id=f"{g:%Y%m%d}_{a['n']:02d}",account=a['n'],tema=a['tema'],tono=a['tono'],tipo=s['tipo'] if cat else 'Prima e dopo',durata=s['durata'],cat=cat or a['cat']))
    return sorted(O,key=lambda x:x['account'])
def uscite(g=None):
    g=g or T.date.today();U=M.R['uscite'];return [dict(video=p['id'],account=p['account'],rete=r,quando=f"{g}T{U['orari'][(p['account']+i)%len(U['orari'])]}:00") for p in piano(g) for i,r in enumerate(U['reti'])]
