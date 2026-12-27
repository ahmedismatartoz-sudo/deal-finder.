"""contatti/*.jsonl -> puliti/*.jsonl: niente doppioni (anche tra nicchie), numeri veri, fonte presente, mestiere giusto, niente esclusi."""
import json,glob,re,os,collections,unicodedata
os.makedirs('puliti',exist_ok=True)
NO=re.compile(r'\b(comune di|asl|condominio|facebook|numero verde|24 ?ore su 24|leroy|obi\b|brico|amsa|manutencoop|markas|dussmann|coopservice)\b',re.I)
ALTRO={'autofficine':r'ricambi|concession|autosalon|noleggi|motor queen','elettricisti':r'elettrodomest|cargo|ferrament|grossist','antennisti':r'elettrodomest|telefoni','piastrellisti':r'immobil|agenzia|ferrament|leroy','tappezzieri':r'parati\\b|hotel','falegnami':r'agenzia|hotel|supermerc|mondo convenienza|ikea','parrucchieri':r'jean louis|franck provost|provost|toni ?& ?guy|aldo coppola|compagnia della bellezza|toelett|accademia|scuola|forniture','toelettatura':r'veterin|allevament|agricol|pension|hotel|asilo|addestr|acquari|arcaplanet|isola dei tesori|maxi ?zoo|pet ?shop|mangim','giardinieri':r'agronom|fiorist|veterin|agrituris|ristor|toelett','pulizie':r'lavander|tintor|stireri|parrucch|estetic','detailing':r'camion|autotrasport|gommist|distribut|benzin|carburant','ristrutturazioni':r'immobil|agenzia|arredament|noleggi|ponteggi','traslochi':r'taxi|ncc\b|agenzia|corrier','imbianchini':r'carrozz|ferrament|colorific','parquet':r'agenzia|immobil','serramenti':r'supermerc|hotel','climatizzatori':r'elettrodomest|autoriparaz|autofficin','sgomberi':r'antiquar.*museo'}
sup=set(re.findall(r'3\d{8,9}',open('../liste/sup.txt').read()));n=lambda s:re.sub(r'[^a-z0-9]','',unicodedata.normalize('NFKD',s.lower()).encode('ascii','ignore').decode())
vis=set();nomi=set();tot=collections.Counter();R={}
ordine=['sgomberi','parquet','climatizzatori','detailing','traslochi','serramenti','imbianchini','giardinieri','pulizie','tappezzieri','falegnami','autofficine','toelettatura','parrucchieri','antennisti','elettricisti','piastrellisti','ristrutturazioni']
SI={'antennisti':(r'antenn|\btv\b|satell|parabol|citof|allarm|antifurt|sorveglian|sicurezza','elettricisti'),'piastrellisti':(r'piastrell|pavim|rivest|gres|mosaic|ceramic|posa|massett','ristrutturazioni')};sposta=collections.defaultdict(list)
for k in ordine:
    out=[];c=collections.Counter()
    for l in list(open(f'contatti/{k}.jsonl'))+sposta[k]:
        try:r=json.loads(l)
        except Exception:c['rotta']+=1;continue
        cel=re.sub(r'\D','',str(r.get('cel') or ''));nome=re.sub(r'\s+',' ',str(r.get('nome') or '')).strip(' -.,')
        if not re.fullmatch(r'3[2-9]\d{7,8}',cel):c['numero']+=1;continue
        if not r.get('fonte'):c['senza fonte']+=1;continue
        if len(nome)<3 or not re.search(r'[a-zA-Z]{3}',nome) or len(nome)>70:c['nome']+=1;continue
        if cel in sup:c['ha detto no']+=1;continue
        if NO.search(nome) or re.search(ALTRO[k],nome,re.I):c['altro mestiere']+=1;continue
        q=n(nome)+n(r.get('comune') or '')
        if cel in vis or q in nomi:c['doppione']+=1;continue
        if k in SI and not re.search(SI[k][0],nome+' '+' '.join(map(str,r.get('servizi') or []))+' '+r['fonte'].split('.it/')[-1],re.I):sposta[SI[k][1]].append(l);c['spostato in '+SI[k][1]]+=1;continue
        vis.add(cel);nomi.add(q);r['cel']=cel;r['nome']=nome;r['nicchia']=k;r['servizi']=[s for s in r.get('servizi') or [] if isinstance(s,str) and '/' not in s and len(s)<60];out.append(r)
    open(f'puliti/{k}.jsonl','w').write(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in out));R[k]=len(out);print(k,len(out),dict(c))
print('TOTALE',sum(R.values()))
