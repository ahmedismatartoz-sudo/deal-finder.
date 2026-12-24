"""strati.py larghezza campioni: portiera in 5 colori e pacco su PNG trasparente (look/strati), luce dell'officina"""
import sys,os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));from officina import *;from PIL import Image
def png(S,out):
    S.render.filepath=f"/dev/shm/st_{os.getpid()}.exr";S.render.image_settings.color_mode="RGBA";S.render.film_transparent=True;bpy.ops.render.render(write_still=True);im=bpy.data.images.load(S.render.filepath);im.colorspace_settings.name="Non-Color";w,h=im.size;a=np.empty(w*h*4,np.float32);im.pixels.foreach_get(a);bpy.data.images.remove(im);os.remove(S.render.filepath);a=a.reshape(h,w,4)[::-1];al=np.clip(a[...,3:],0,1);c=np.nan_to_num(a[...,:3])/np.maximum(al,1e-3)*2**.45;c=np.clip(agx(np.clip(c,0,60)),0,1);g=(c@np.array([.2126,.7152,.0722],np.float32))[...,None];c=np.clip(.42+((g+(c-g)*1.12)-.42)*1.14,0,1);r=np.concatenate([c,al],2);im=Image.fromarray((r*255+.5).astype(np.uint8),"RGBA");im=im.crop(im.getbbox());im.save(out);print("STRATO",out,im.size,flush=True)
os.makedirs(L+"/strati",exist_ok=True);w,sp=int(sys.argv[1]),int(sys.argv[2]);F=Officina(w,w,sp,blur=False,scanner=False);S=F.S;F.muovi(68.3);F.luci(68.3)
def solo(t):
    for o in bpy.data.objects:
        if o.type in("MESH","CURVE","FONT","EMPTY"): o.visible_camera=o in t
        if o.instance_type=="COLLECTION": o.hide_render=True
solo(F.pezzi);k=F.cp;mira(F.cam,k+Vector((.55,-3.6,.10)),k+Vector((0,0,.0)),62);luce("st1","AREA",(-1.6,-3.6,2.6),190,(.90,.95,1),.5,2.4,guarda=k);luce("st2","AREA",(2.6,-2.2,1.6),90,(1,.80,.60),.4,2,guarda=k)
png(S,L+"/strati/portiera_graffi.png");g=[(o,i) for o in F.pezzi for i,x in enumerate(o.material_slots) if x.material==F.g1]
for n,c in(("grigia",(.030,.036,.046)),("rossa",(.36,.010,.014)),("bianca",(.66,.66,.64)),("blu",(.02,.06,.22)),("nera",(.010,.010,.012))):
    v=vernice("st_"+n,c)
    for o,i in g: o.material_slots[i].material=v
    png(S,f"{L}/strati/portiera_{n}.png")
solo([F.pac]);q=F.pac.location;mira(F.cam,q+Vector((2.0,-1.1,1.15)),q+Vector((0,0,.17)),58);F.lbl.data.energy=120;luce("st3","AREA",(-4.6,-3.4,2.6),70,(.92,.96,1),.6,1.4,guarda=q);png(S,L+"/strati/pacco.png")
