"""invio.py · consegna al programma che pubblica (Skovo Studio → Social, oggi via Zernio). Qui si prepara soltanto la coda: niente esce senza il si' del titolare.
Contratto: 23_READY_TO_PUBLISH/<id>/{video.mp4,copertina.jpg,scheda.json}; scheda = {id,account,reti,quando,titolo,didascalia,hashtag,contenuto_ai,stato:'da approvare'}. Le performance tornano con risultati()."""
import os,json,shutil,subprocess
from fab import libreria as L,memoria as M
def in_coda(C,r,quando=None):
    d=f"{L.RADICE}/23_READY_TO_PUBLISH/{C['id']}";os.makedirs(d,exist_ok=True);shutil.copy(r['file'],d+'/video.mp4');subprocess.run(['ffmpeg','-y','-v','error','-ss','1.2','-i',r['file'],'-frames:v','1','-q:v','2',d+'/copertina.jpg'],check=True)
    x=dict(id=C['id'],account=C['account'],reti=M.R['uscite']['reti'],quando=quando,titolo=C['hook']['schermo'],didascalia=C.get('didascalia',''),hashtag=C.get('hashtag',[]),contenuto_ai=M.R['uscite']['etichetta_ai'],stato='da approvare');json.dump(x,open(d+'/scheda.json','w'),ensure_ascii=False,indent=1);return d
def risultati(L_):
    """[{video,rete,viste,sec3,completamento,condivisioni,salvataggi,commenti,clic}] letti dalle reti: aggiornano la memoria"""
    c=L.db();c.executemany("insert into risultati(video,rete,quando,viste,sec3,completamento,condivisioni,salvataggi,commenti,clic,contatti,vendite) values(:video,:rete,:quando,:viste,:sec3,:completamento,:condivisioni,:salvataggi,:commenti,:clic,:contatti,:vendite)",[dict(dict.fromkeys(('sec3','completamento','condivisioni','salvataggi','commenti','clic','contatti','vendite')),quando=M.ora(),**x) for x in L_]);c.commit()
