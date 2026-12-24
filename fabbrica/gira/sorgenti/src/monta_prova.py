"""monta_prova.py cartella fps_nomi passo uscita [larg]: interpola i fotogrammi mancanti a 30 fps e ci mette le parole"""
import sys,os,subprocess,shutil
d,fps,pas,out=sys.argv[1],float(sys.argv[2]),int(sys.argv[3]),sys.argv[4];w=sys.argv[5] if len(sys.argv)>5 else "1080"
q=os.path.dirname(os.path.abspath(__file__));t="/dev/shm/interp";shutil.rmtree(t,ignore_errors=True);os.makedirs(t+"/in");os.makedirs(t+"/out")
n=0
for x in sorted(os.listdir(d)):
    if x.endswith(".jpg") and int(x[:4])%pas==0: shutil.copy(f"{d}/{x}",f"{t}/in/{n:04d}.jpg");n+=1
subprocess.run(["ffmpeg","-v","error","-y","-framerate",str(fps/pas),"-i",t+"/in/%04d.jpg","-vf","minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1:scd=none","-q:v","2","-start_number","0",t+"/out/%04d.jpg"],check=True)
subprocess.run([sys.executable,"-I",q+"/parole.py",t+"/out","30",out,w],check=True)
