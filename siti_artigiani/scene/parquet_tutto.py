"""parquet_tutto.py · un solo turno di Blender: consuma prove/parquet_coda.txt (una riga = lavori scala campioni cartella), rileggendo parquet.py a ogni riga; un errore non ferma le righe dopo."""
import sys,os,traceback,time
N="/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/nicchie3d";Q=N+"/prove/parquet_coda.txt";R=N+"/prove/parquet_reg.txt"
sys.argv=[sys.argv[0],"parquet"]
while 1:
    q=[r for r in open(Q).read().split("\n") if r.strip()]
    if not q: break
    open(Q,"w").write("\n".join(q[1:]));l,k,sp,out=q[0].split()
    try:
        G={"__name__":"parquet","__file__":N+"/rip/parquet.py"};exec(compile(open(N+"/rip/parquet.py").read(),"parquet.py","exec"),G);G["fai"](l.split(","),float(k),int(sp),out);e="ok"
    except Exception: e=traceback.format_exc()
    open(R,"a").write(time.strftime("%H:%M:%S ")+q[0]+" "+e+"\n")
