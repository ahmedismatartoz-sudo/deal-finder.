"""foto_set.py larghezza campioni : foto/set_notte.jpg e set_notte_prima.jpg, la Classe G sul set in strada vista dalla telecamera di g1.jpg (stessa posa: combacia)"""
import sys,os;Q=os.path.dirname(os.path.abspath(__file__));sys.argv.insert(1,Q);sys.path.insert(0,Q)
from set_servizio import *
w,sp=int(sys.argv[2]),int(sys.argv[3]);h=round(w*10/16);S=reset();cicli(S,w,h,sp,blur=False);D=Servizio(S,foto=True);S.cycles.adaptive_threshold=.03;D.luci(27.4)
d,a=VN.FOTO_DA,VN.FOTO_A;f=VN.V(CAR[0],CAR[1],0)+VN._c@VN.V(1.9,-.75,.9);k=lambda v:tuple(float(x) for x in v);mira(D.cam,k(d),k(a),30.6,11,k(f),-1.0);D.cam.data.shift_x=.024;F=Q+"/../foto"
S.render.filepath="/dev/shm/set_n.exr";bpy.ops.render.render(write_still=True)
sviluppa(S.render.filepath,esp=.75,bloom=.05,sat=1.12,contr=1.12,grana=.003,vign=.12,out=F+"/set_notte.jpg",q=94);sviluppa(S.render.filepath,esp=-.45,bloom=.09,sat=.72,contr=.86,grana=.020,vign=.30,out=F+"/set_notte_prima.jpg",q=94);os.remove(S.render.filepath);print("FOTO fatte",flush=True)
