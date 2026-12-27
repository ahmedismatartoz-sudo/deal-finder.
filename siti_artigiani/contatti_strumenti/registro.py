import json,glob,collections,re
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.utils import get_column_letter as L
N={'imbianchini':'Imbianchini','sgomberi':'Sgomberi','ristrutturazioni':'Ristrutturazioni','giardinieri':'Giardinieri','traslochi':'Traslochi','pulizie':'Pulizie','detailing':'Autolavaggi e detailing','parquet':'Parquet','serramenti':'Serramenti','climatizzatori':'Climatizzatori','elettricisti':'Elettricisti','piastrellisti':'Piastrellisti','falegnami':'Falegnami','autofficine':'Autofficine','tappezzieri':'Tappezzieri','antennisti':'Antennisti','toelettatura':'Toelettatura','parrucchieri':'Parrucchieri'}
I={}
for l in open('pronti_tutti/indice.jsonl'):
    r=json.loads(l);I[str(r.get('cel') or r.get('tel') or '')]=r
w=Workbook();s0=w.active;s0.title='Riepilogo';s0.append(['Nicchia','Contatti col sito pronto']);tot=0
H=['N.','Impresa','Comune','Prov.','Indirizzo','Cellulare','WhatsApp','Titolare','Sito attuale','Perché','File del sito','Pagina di provenienza','Stato','Risposta','Note']
for k in N:
    try:R=[json.loads(l) for l in open(f'puliti/{k}.jsonl')]
    except FileNotFoundError:continue
    s=w.create_sheet(N[k]);s.append(H)
    for n,r in enumerate(R,1):
        i=I.get(r['cel'],{});s.append([n,r['nome'],r.get('comune'),r.get('pr'),r.get('indirizzo'),r['cel'],r.get('wa'),r.get('titolare'),r.get('sito'),r.get('motivo'),i.get('file') or i.get('path') or i.get('slug'),r['fonte'],'Da mandare',None,'numero da controllare (9 cifre)' if len(r['cel'])<10 else None])
    for c,x in zip('ABCDEFGHIJKLMNO',(5,34,20,6,30,14,14,18,24,22,44,44,12,12,26)):s.column_dimensions[c].width=x
    s.freeze_panes='C2';s.auto_filter.ref=s.dimensions;s0.append([N[k],len(R)]);tot+=len(R)
s0.append(['Totale',tot]);s0.append([]);s0.append(["«Nessun sito trovato» vuol dire che l'elenco pubblico non ne riporta uno: prima di dirlo al cliente va controllato. I cellulari vengono da elenchi pubblici, il WhatsApp è da verificare."])
for s in w:
    for c in s[1]:c.font=Font(bold=True,color='FFFFFF',name='Arial');c.fill=PatternFill('solid',fgColor='17343A')
s0.column_dimensions['A'].width=30;s0.column_dimensions['B'].width=24
w.save(f'../consegna/Registro artigiani {tot}.xlsx');print(tot,sum(1 for r in I))
