"""regia.py · dal tema al copione (OpenAI = direttore creativo) e dal copione alla scaletta delle inquadrature (il programma = regista tecnico).
Copione: {id,account,tema,tipo,forma,leve[],messaggio,tono,hook{parlato,schermo,visivo,suono},domanda_aperta,payoff,scene[{parlato,schermo?,sequenza?|cerca?,ambiente?,movimento?,auto?,evento?}],cta,didascalia,hashtag[]}"""
import json,os,re,random,urllib.request,math,zlib
from fab import libreria as L,memoria as M
R=M.R
def riprese(pronte=True):
    P=json.load(open(L.Q+'/gira/schede.json'));st={r['id']:r for r in map(dict,L.db().execute('select * from riprese'))};return {i:dict(s,id=i,usi=st.get(i,{}).get('usi',0)) for i,s in P.items() if not pronte or st.get(i,{}).get('stato')=='pronta' or (os.environ.get('BOZZA') and st.get(i,{}).get('fotogrammi',0)>30)}
FAM=dict(telefono='telefono',computer='monitor',tablet='tablet')
MOV_LUNGO={"entra_schermo":"ponte","esce_schermo":"uscita"}
def evento(q):
    """secondo in cui nella sequenza succede la cosa importante (la risposta di Jarvis, il tocco)"""
    for a in q['g'].get('azioni',[]):
        if 'jarvis' in a: return a['t']+a['jarvis'].get('ascolta',1.2)+a['jarvis'].get('pensa',.7)
    t=[a['t'] for a in q['g'].get('azioni',[]) if 'clic' in a];return t[0] if t else .8
def scaletta(C,D,semente=None):
    """C copione, D durata vera di ogni frase (dalla voce): sceglie le inquadrature. Ogni frase = una o piu' riprese 3D, mai due volte la stessa, mai lo stesso ambiente all'apertura del video prima, movimenti sempre diversi."""
    import sys;sys.path[:0]=[L.Q+'/dati'];import sequenze as Z
    SQ={q['id']:q for q in Z.Q};P=riprese();r=random.Random(zlib.crc32((semente or C['id']).encode()));rec=M.usate('ripresa',R['ripetizioni']['stessa_ripresa_giorni_stesso_account'],C['account']);tot=M.usate('ripresa',30);ult=L.db().execute("select chi from usi where cosa='ambiente_apertura' and account=? order by quando desc limit 1",(str(C['account']),)).fetchone();S=[];t=0.;usate=set();amb_prec=mov_prec=None
    for n,(s,d) in enumerate(zip(C['scene'],D)):
        q=SQ.get(s.get('sequenza')) if s.get('sequenza') else None
        if s.get('sequenza') and not q: raise SystemExit(f"sequenza che non esiste: {s['sequenza']}")
        b=FAM[q['formato']] if q else s.get('bersaglio','sfera');resta=d;da=0. if not q else max(0.,evento(q)-min(d*.30,1.1)) if d<q['durata']*.72 else 0.;k=0
        while resta>.05:
            cand=[]
            for i,p in P.items():
                if p['bersaglio']!=b or i in usate: continue
                if s.get('auto') and p.get('auto',{}).get('modello')!=s['auto'] and not(s['auto']=='classe_g' and p['ambiente']=='salone'): continue
                m=p['movimento'];v=0
                if s.get('ambiente') and k==0: v+=9 if p['ambiente']==s['ambiente'] else -4
                if s.get('ambiente') and k: v+=3*(p['ambiente']==s['ambiente'])
                if s.get('movimento') and k==0: v+=6*(m==s['movimento'])
                ult_ins=resta<=p['durata']-.35 and n<len(C['scene'])-1
                if m=='entra_schermo': v+=1.5 if ult_ins else -9
                if m=='esce_schermo': v+=2 if k==0 and n and S and S[-1]['movimento']=='entra_schermo' else -6
                if m=='macro': v-=2
                v+=2*(m!=mov_prec)+1.2*((p['ambiente']!=amb_prec) if k==0 else (p['ambiente']==amb_prec))-2.2*rec.get(i,0)-.5*tot.get(i,0)+r.random()*1.6
                if n==0 and k==0: v+=(-50 if ult and ult['chi']==p['ambiente'] else 0)+2*(p['ambiente'] in('salone','camera_notte','ufficio_notte','studio_nero'))
                cand.append((v,i))
            if not cand: raise SystemExit(f"mancano riprese 3D pronte per «{b}» (frase {n+1}): girane altre")
            i=max(cand)[1];p=P[i];usate.add(i);mx=min(p['durata']-.30,R['inquadratura_s'][1]);x=resta if resta<=mx else mx if resta-mx>1.1 else resta-1.2;x=round(x*30)/30
            fine=p['movimento']=='entra_schermo';t0=max(0.,p['durata']-x-.12) if fine else .12 if p['durata']-x>.3 else 0.
            S.append(dict(da=round(t,4),a=round(t+x,4),ripresa=i,ambiente=p['ambiente'],movimento=p['movimento'],bersaglio=b,sequenza=q['id'] if q else None,ui_da=round(da,3),t0=round(t0,3),frase=n,auto=p.get('auto',{}).get('modello')));t=round(t+x,4);da+=x;resta-=x;k+=1;amb_prec,mov_prec=p['ambiente'],p['movimento']
    for a,b in zip(S,S[1:]):   # attacchi: si attraversa lo schermo, si dissolve corto o si taglia sul movimento
        a['attacco']=dict(tipo='attraverso',d=.30,zoom=.16) if a['movimento']=='entra_schermo' else dict(tipo='bagliore',d=.34,forza=.5,colore=(.25,.5,1.)) if a['ambiente'].startswith('studio')!=b['ambiente'].startswith('studio') and r.random()<.55 else dict(tipo='attraverso',d=.26,zoom=.12) if a['frase']!=b['frase'] and r.random()<.5 else dict(tipo='dissolvi',d=.14)
    return S
# ───────── direttore creativo
def _ia(sistema,utente,schema_json=True):
    k=os.environ.get('OPENAI_API_KEY')
    if not k: raise SystemExit('manca OPENAI_API_KEY (va messa su Render, mai nei file)')
    c=dict(model=os.environ.get('FABBRICA_MODELLO','gpt-4o'),messages=[dict(role='system',content=sistema),dict(role='user',content=utente)],response_format=dict(type='json_object'))
    q=urllib.request.Request('https://api.openai.com/v1/chat/completions',json.dumps(c).encode(),{'Authorization':'Bearer '+k,'Content-Type':'application/json'});return json.loads(json.load(urllib.request.urlopen(q,timeout=180))['choices'][0]['message']['content'])
def sistema():
    return f"""Sei il direttore creativo di Skovo, gestionale per concessionarie e officine con dentro Jarvis (assistente vocale), e studio che fa siti web. Scrivi video verticali in italiano parlato, frasi corte, zero parole inglesi inutili, zero gergo.
REGOLE CHE NON PUOI ROMPERE: {json.dumps({k:R[k] for k in('hook','leve_minime','leve','ritenzione','messaggi','micro_hook','forme','vietate','nomi_ammessi')},ensure_ascii=False)}
- Tre agganci insieme nei primi secondi: frase detta, immagine, suono; piu' il testo a schermo (diverso dalla frase detta).
- Un solo messaggio commerciale, da ricordare. La promessa dell'inizio si mantiene (payoff). Se si puo' la fine riporta all'inizio.
- Il gestionale si vede VERO: puoi usare solo le sequenze dell'elenco, e puoi dire solo numeri, auto e nomi scritti nella loro descrizione.
- Mai promettere guadagni. Mai clienti o risultati inventati. Le storie sono dimostrazioni.
Rispondi con un solo oggetto JSON: hook{{parlato,schermo,visivo,suono}}, leve[], forma, messaggio, domanda_aperta, payoff, scene[{{parlato,schermo?,sequenza,ambiente?}}], cta, titolo (12-70 caratteri, dice di cosa parla il video, senza gridare), didascalia (80-900 caratteri: racconta quello che si vede nel video, dice «dati di prova» se si vede il gestionale), hashtag[] (3-6, inerenti). La prima scena dice esattamente hook.parlato. Una scena senza gestionale usa "bersaglio":"auto" o "sfera" al posto di "sequenza"."""
def scrivi(compito,tentativi=3):
    """compito = {id,account,tema,tipo,durata:[a,b],cat:[..],tono}. Scrive, controlla le regole, fa riscrivere finche' passano."""
    from fab import controllo as K
    c=L.db();E=[dict(r) for r in c.execute(f"select id,titolo,descrizione,usi from sequenze where stato='pronta' and cat in({','.join(map(str,compito['cat']))}) order by usi,random() limit 24")];V=[json.loads(r['copione'])['hook']['parlato'] for r in c.execute("select copione from video order by creato desc limit 60")]
    parole=[round(x*2.45) for x in compito['durata']];u=f"Video: {compito['tipo']}. Tema dell'account: {compito['tema']}. Tono {compito['tono']}. Durata {compito['durata'][0]}-{compito['durata'][1]} secondi: fra {parole[0]} e {parole[1]} parole in tutto, da {max(4,parole[0]//12)} a {max(6,parole[1]//8)} scene.\nSEQUENZE DISPONIBILI:\n"+'\n'.join(f"- {e['id']}: {e['titolo']}. {e['descrizione']}" for e in E)+"\nAMBIENTI: ufficio_sera, ufficio_notte, bar_esterno, camera_notte, officina_banco, officina_auto, salone, studio_nero, studio_bianco, studio_tunnel\nHOOK GIA' USATI, da non ripetere:\n"+'\n'.join(V)+("\nIDEA DI PARTENZA scelta dal direttore creativo: "+json.dumps(compito['idea'],ensure_ascii=False) if compito.get('idea') else '')+"\nCosa sta funzionando: "+json.dumps(M.rendimento(),ensure_ascii=False)[:2500];note=''
    for n in range(tentativi):
        C=_ia(sistema(),u+note);C.update({k:compito[k] for k in('id','account','tema','tipo','tono','durata')});from fab import invio
        g=[x for x in K.copione(C) if x['grave']]+[dict(cosa=e) for e in invio.controlla(C)]
        if not g: return C
        note='\nLa versione di prima aveva questi errori, riscrivi tutto da capo senza ripeterli:\n'+'\n'.join('- '+x['cosa'] for x in g)
    raise SystemExit('copione respinto: '+'; '.join(x['cosa'] for x in g))
# ───────── fase 1: risultati + tendenze -> dieci idee diverse, una per account
def tendenze(giorni=1):
    """che cosa sta funzionando fuori, cercato sul web da OpenAI; vale un giorno e resta scritto con le fonti"""
    import time;f=L.Q+'/dati/tendenze.json'
    if os.path.exists(f) and time.time()-os.path.getmtime(f)<giorni*86400: return json.load(open(f))
    k=os.environ.get('OPENAI_API_KEY')
    if not k: return dict(testo='',quando=None)
    q=urllib.request.Request('https://api.openai.com/v1/responses',json.dumps(dict(model=os.environ.get('FABBRICA_MODELLO','gpt-4o'),tools=[dict(type='web_search')],input="Quali formati di video brevi, aperture e suoni stanno funzionando questa settimana su TikTok, Instagram Reels e YouTube Shorts in Italia per auto, piccole imprese e intelligenza artificiale? Dieci punti concreti, con la fonte. Solo formati da reinventare, mai contenuti da copiare.")).encode(),{'Authorization':'Bearer '+k,'Content-Type':'application/json'})
    try: j=json.load(urllib.request.urlopen(q,timeout=240));t=' '.join(c.get('text','') for o in j.get('output',[]) for c in o.get('content',[]) or [])
    except Exception as e: return dict(testo='',quando=None,errore=str(e)[:120])
    x=dict(testo=t[:6000],quando=M.ora());json.dump(x,open(f,'w'),ensure_ascii=False,indent=1);return x
def idee(piano):
    """dieci idee diverse fra loro in una chiamata sola: cosi' il direttore creativo vede la giornata intera"""
    r=_ia(sistema()+'\nADESSO non scrivere i copioni: rispondi {"idee":[{account,idea,hook,storyboard,regia,perche}]}, una per account, tutte diverse per idea, apertura, ambiente, forma e tono.',"I dieci video di oggi:\n"+json.dumps(piano,ensure_ascii=False)+"\nRisultati veri finora:\n"+json.dumps(M.rendimento(),ensure_ascii=False)[:3500]+"\nTendenze:\n"+tendenze()['testo'][:3500]);return {int(x['account']):x for x in r['idee']}
