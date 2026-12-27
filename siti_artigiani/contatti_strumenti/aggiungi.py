"""Uso: python3 aggiungi.py <nicchia> < righe      (NON modificare questo file)
riga "@https://pagina-elenco" imposta la fonte; riga "#Comune|PR" imposta il luogo; poi: nome|indirizzo|cellulare|servizi;separati|wa(dichiarato o vuoto)|sito|fonte (se diversa)"""
import sys,json,re,os
k=sys.argv[1];f=f'contatti/{k}.jsonl';seen={json.loads(l)['cel'] for l in open(f)} if os.path.exists(f) else set();src=com=pr='';n=0
with open(f,'a') as o:
    for l in sys.stdin:
        l=l.strip()
        if not l:continue
        if l[0]=='@':src=l[1:].strip();continue
        if l[0]=='#':com,pr=(l[1:].split('|')+[''])[:2];continue
        nome,ind,cel,serv,wa,sito,fo=[x.strip() for x in (l.split('|')+['']*7)[:7]];cel=re.sub(r'\D','',cel);cel=cel[2:] if len(cel)>10 and cel[:2]=='39' else cel;fo=fo or src
        if not re.fullmatch(r'3[2-9]\d{7,8}',cel) or cel in seen or not fo.startswith('http') or len(nome)<3:continue
        seen.add(cel);n+=1;o.write(json.dumps(dict(nicchia=k,nome=nome,titolare=None,comune=com.strip(),pr=pr.strip(),indirizzo=ind or None,cel=cel,wa='dichiarato' if wa.startswith('dich') else 'da verificare',sito=sito or None,motivo='sito da guardare' if sito else 'nessun sito trovato',servizi=[s.strip() for s in serv.split(';') if s.strip()],fonte=fo),ensure_ascii=False)+'\n')
print('aggiunti',n,'totale',len(seen))
