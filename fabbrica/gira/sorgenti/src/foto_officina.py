"""foto_officina.py  src  uscita.jpg  larghezza altezza campioni lente finale_w finale_h [flash 0..1]
La foto del danno presa DAVVERO dal punto della fotocamera del telefono di s12. lente 23.45 = schermo del telefono (720x1580) · 25.83 = monitor 16:9: il centro (453x807 px del telefono / 607x1080 del monitor) coincide."""
import sys,os;sys.path.insert(0,sys.argv[1]);from set_officina import *
from PIL import Image
out,w,h,sp,le,fw,fh=sys.argv[2],int(sys.argv[3]),int(sys.argv[4]),int(sys.argv[5]),float(sys.argv[6]),int(sys.argv[7]),int(sys.argv[8]);fl=float((sys.argv[9:] or ["1"])[0])
F=Off(w,h,sp,"auto",blur=False);n=F.nor;o=F.PH-n*.016;su=Vector((0,0,1));mira(F.cam,o,o-n*1.25,le,14,F.PH-n*1.25,0);F.cam.data.dof.use_dof=False;F.cam.data.clip_start=.03
for x in bpy.data.objects:
    if x.parent==F.telP or x.name.startswith(("br_","st_")): x.hide_render=True
F.accendi_neon(lambda u:1.,84);F.fondo.inputs[1].default_value=.06;forza(F.caldo,8)
for l in F.lc: l.data.energy=40
forza(F.led_p,4);forza(F.led_r,5);F.q7["accendi"](0,.16);forza(F.dx,.05);F.flash.data.energy=26*fl;F.flash.data.shadow_soft_size=.02
F.S.render.filepath=e=f"/dev/shm/foto_{os.getpid()}.exr";t=time.time();bpy.ops.render.render(write_still=True);im=sviluppa(e,esp=.45,bloom=.06,grana=.004,vign=.10,contr=1.08,sat=1.12).convert("RGB").resize((fw,fh),Image.LANCZOS);im.save(out+".tmp",format="JPEG",quality=94,subsampling=0);os.replace(out+".tmp",out);os.remove(e);print("FOTO",out,round(time.time()-t,1),"s",flush=True)
# dove cadono i danni nella foto (u,v 0..1)
from bpy_extras.object_utils import world_to_camera_view as wc
for k,q in dict(paraurti=(2.255,-.850,.625),parafango=(1.80,-.985,.775),faro=(2.20,-.74,.90)).items(): r=wc(F.S,F.cam,Vector(q));print("DANNO",k,round(r.x,3),round(1-r.y,3))
