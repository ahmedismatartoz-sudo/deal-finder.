"""riempi.py: completa look/seq/apertura (24 fps) interpolando solo i dispari dei tratti lenti -> look/seq/apertura24"""
import os,shutil,subprocess
L="/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/video2212/look";D=L+"/seq/apertura";O=L+"/seq/apertura24";N=264
shutil.rmtree(O,ignore_errors=True);os.makedirs(O);ok={i for i in range(N) if os.path.exists(f"{D}/{i:04d}.jpg")};mancano=sorted(set(range(N))-ok);t="/dev/shm/riempi"
for i in ok: shutil.copy(f"{D}/{i:04d}.jpg",f"{O}/{i:04d}.jpg")
gr=[]
for i in mancano:
    if gr and i-gr[-1][-1]==2: gr[-1].append(i)
    else: gr.append([i])
for g in gr:
    pari=[i for i in range(g[0]-3,g[-1]+4,2) if i in ok];shutil.rmtree(t,ignore_errors=True);os.makedirs(t)
    for k,i in enumerate(pari): shutil.copy(f"{D}/{i:04d}.jpg",f"{t}/{k:04d}.jpg")
    subprocess.run(["ffmpeg","-v","error","-y","-framerate","12","-i",t+"/%04d.jpg","-vf","minterpolate=fps=24:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1:scd=none","-q:v","2","-start_number","0",t+"/o%04d.jpg"],check=True)
    for i in g:
        x=f"{t}/o{i-pari[0]:04d}.jpg";shutil.copy(x if os.path.exists(x) else f"{D}/{i-1:04d}.jpg",f"{O}/{i:04d}.jpg")
print("mancavano",len(mancano),"-> completi",len(os.listdir(O)))
