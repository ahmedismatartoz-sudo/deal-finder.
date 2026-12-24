#!/usr/bin/env python3
"""fabbrica.py · la fabbrica dei video di Skovo
  stato                 che cosa c'e' in libreria e che cosa manca
  cerca «parole»        ricerca in italiano nella libreria
  piano [AAAA-MM-GG]    i dieci video del giorno, uno per account, con gli orari
  controlla file.json   il copione rispetta le regole?
  fai file.json [--solo testi]   dal copione al video finito, controllato e messo in coda (mai pubblicato da solo)
  giorno [AAAA-MM-GG]   scrive (OpenAI) e produce tutti i video del giorno
  idee                  le dieci idee di oggi (OpenAI, con risultati e tendenze)
  analisi               che cosa sta funzionando, dai risultati veri
  vetrina               rifa' la pagina della libreria
  servi                 accende la pagina con i tasti che lavorano"""
import sys,json,os,datetime as T
Q=os.path.dirname(os.path.abspath(__file__));sys.path[:0]=[Q,Q+'/dati']
from fab import libreria as L,memoria as M,controllo as K
MONTAGGIO={'mai la stessa ripresa due volte','mai fermo','niente scatti','niente nero','ritmo','mai visto prima','scritte dentro la zona sicura','due righe al massimo','scritte leggibili','sempre dentro un ambiente 3D'}
def produci(C,solo=None):
    """fase 4: se un controllo non passa il video si rielabora: altre inquadrature se il difetto e' nel montaggio, copione riscritto se e' nelle parole"""
    import shutil;from fab import montatore as F,regia
    for giro in range(M.R['ciclo'][3]['rielabora_volte']+1):
        r=fai(C,solo)
        if r and r['ok']: return r
        g=r['bloccanti'] if r else [x['regola']+': '+x['cosa'] for x in K.copione(C) if x['grave']]
        if r and any(x.split(':')[0] in MONTAGGIO for x in g): C['giro']=giro+1;f=r['dir']+'/scaletta.json';os.path.exists(f) and os.remove(f);print('  ↻ rielaboro il montaggio')
        elif os.environ.get('OPENAI_API_KEY') and C.get('compito'): print('  ↻ riscrivo il copione');C=dict(regia.scrivi(dict(C['compito'],idea=dict(correggi=g))),compito=C['compito'])
        else: return r
    return r
def fai(C,solo=None):
    from fab import montatore as F,invio as I
    a=K.riassunto(K.copione(C))
    if not a['approvato']: print('COPIONE RESPINTO',*a['bloccanti'],sep='\n  - ');return None
    r=F.monta(C,int(os.environ.get('LARGHEZZA','1080')),solo);O=K.video(C,r);a=K.riassunto(O);json.dump(dict(a,voci=O),open(r['dir']+'/controllo.json','w'),ensure_ascii=False,indent=1);S=r['S'];cl=dict(hook=C['hook']['parlato'],visivo=C['hook']['visivo'],prima=S[0]['ripresa'],argomento=C['messaggio'],durata=round(r['durata']/10)*10,ambiente=S[0]['ambiente'],narrazione=C['forma'],tono=C['tono'],cta=C['cta'],tipo=C['tipo'])
    c=L.db();c.execute("insert or replace into video(id,creato,account,tema,tipo,copione,scaletta,impronta,stato,controllo,file,durata,classe) values(?,?,?,?,?,?,?,?,?,?,?,?,?)",(C['id'],M.ora(),str(C['account']),C['tema'],C['tipo'],json.dumps(C,ensure_ascii=False),json.dumps(S),M.impronta(S),'approvato' if a['approvato'] else 'respinto',json.dumps(a,ensure_ascii=False),r['file'],r['durata'],json.dumps(cl,ensure_ascii=False)));c.commit()
    print(('APPROVATO' if a['approvato'] else 'RESPINTO'),C['id'],f"{r['durata']:.1f} s · {a['superate']}/{a['totale']} controlli",r['file']);[print('  ✗',x) for x in a['bloccanti']];[print('  ·',x) for x in a['avvisi']]
    if a['approvato']:
        M.segna(C['id'],C,S);_,e=I.in_coda(C,r);[print('  post da sistemare:',x) for x in e]
    r['ok']=a['approvato'];r['bloccanti']=a['bloccanti'];return r
if __name__=='__main__':
    A=sys.argv[1:] or ['stato'];g=T.date.fromisoformat(A[1]) if len(A)>1 and A[0] in('piano','giorno') else T.date.today()
    if A[0]=='stato': print(json.dumps(L.registra(),ensure_ascii=False,indent=1))
    elif A[0]=='cerca': [print(f"{r['punti']:6.1f}  {r['id']:52s}{r['stato']:12s}{r['titolo']}") for r in L.cerca(' '.join(A[1:]),solo_pronte=False)]
    elif A[0]=='piano':
        from fab import giornata as G;[print(f"{p['account']:2d}  {G.orario(g,p['account'],p['turno']):%H:%M}  {p['tema']:46s}{p['tipo']:32s}{p['durata'][0]}-{p['durata'][1]} s") for p in G.piano(g)]
    elif A[0]=='controlla': C=json.load(open(A[1]));O=K.copione(C);[print('ok ' if x['ok'] else 'NO ' if x['grave'] else ' · ',x['regola'],'' if x['ok'] else '— '+x['cosa']) for x in O]
    elif A[0]=='fai': L.registra();[produci(json.load(open(f)),A[A.index('--solo')+1] if '--solo' in A else None) for f in A[1:] if f.endswith('.json')]
    elif A[0]=='giorno':
        from fab import giornata as G,regia;L.registra();P=G.piano(g)
        try: I=regia.idee(P)
        except (Exception,SystemExit) as e: print('senza idee del giorno:',e);I={}
        for p in P:
            p['idea']=I.get(p['account'])
            if L.db().execute("select 1 from video where id=? and stato<>'respinto'",(p['id'],)).fetchone(): continue
            try: C=dict(regia.scrivi(p),compito=p);json.dump(C,open(f"{Q}/copioni/{p['id']}.json",'w'),ensure_ascii=False,indent=1);produci(C)
            except SystemExit as e: print('SALTATO',p['id'],e)
    elif A[0]=='vetrina':
        from fab import vetrina as V;print(V.fai())
    elif A[0]=='idee':
        from fab import giornata as G,regia;[print(a,x.get('hook'),'·',x.get('idea')) for a,x in sorted(regia.idee(G.piano(g)).items())]
    elif A[0]=='analisi': X=M.rendimento();[print(k,*[f'\n   {v[0]}: {v[1]} video, {v[2]} viste, visto al {v[3]:.0%}' for v in r[:5]]) for k,r in X.items()] if X else print('Ancora nessun risultato: arrivano quando i video sono pubblicati e gli account collegati.')
    elif A[0]=='servi':
        from fab import vetrina as V;V.servi()
    else: print(__doc__)
