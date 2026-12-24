"""fondi2.py <src> nome larghezza campioni : i miei fondali (scrivania telefono salone citta auto) con profondita' e angoli degli schermi"""
import sys;sys.path.insert(0,sys.argv[1]);from scrivania import *;from fondo import profondita;import json
from bpy_extras.object_utils import world_to_camera_view as wc
n,w,sp=sys.argv[2],int(sys.argv[3]),int(sys.argv[4]);D=(L+"/fondi") if w>=900 else L+"/tmp/sal";os.makedirs(D,exist_ok=True);h=w*16//9;info={}
def ang(F,o):
    F.S.view_layers.update();r=[]
    b=[Vector(c) for c in o.bound_box];ys=[c.y for c in b];zs=[c.z for c in b]
    for y,z in((min(ys),max(zs)),(max(ys),max(zs)),(max(ys),min(zs)),(min(ys),min(zs))): q=wc(F.S,F.cam,o.matrix_world@Vector((0,y,z)));r.append([round(q.x*1080,1),round((1-q.y)*1920,1)])
    return r
def fine(F,vic,lon):
    profondita(F.S,f"{D}/{n}_z.png",vic,lon);info.update(vicino=vic,lontano=lon,fov=round(math.degrees(2*math.atan(18/F.cam.data.lens)),1));json.dump(info,open(f"{D}/{n}.json","w"));print("INFO_",n,json.dumps(info),flush=True)
if n in("scrivania","telefono"):
    F=Scrivania(w,h,sp,blur=False,monitor="oggi" if n=="scrivania" else "stock",telefono="tel_oggi");t=3.4 if n=="scrivania" else 0
    if n=="telefono": F.C[0]=(0,(F.X+.80,-.30,F.Z+.20),(F.X+.30,-.185,F.Z+.115),46,3.5,-2)
    F.scatta(t,f"{D}/{n}.jpg");info["monitor"]=ang(F,bpy.data.objects["mschermo"]);info["telefono"]=ang(F,bpy.data.objects["tschermo"]);fine(F,.4,14)
if n=="salone":
    F=Film(w,h,sp,blur=False,neb=False);F.D=[(6.65,(8.6,-1.9,1.35),(1.2,.25,1.75),30,5.6,0),(11,(8.6,-1.9,1.35),(1.2,.25,1.75),30,5.6,0)]
    lu=F.luci
    def luci(t):
        lu(9.2)
        for q in [F.J["P"],F.car]+[x[0] for x in F.pan]:
            for o in q.children_recursive: o.hide_render=True
        am=.9;K=F.K;forza(K["telo"],1.5*am);[forza(m,4.4*am) for m in K["barre"]];forza(K["faretti"],20);forza(K["lampade"][0],5);forza(K["led_ruote"],4);K["bordo"].data.energy=330;K["bordo2"].data.energy=170;K["fill"].data.energy=130;K["muso"].data.energy=110
    F.luci=luci;F.scatta(9.2,f"{D}/{n}.jpg",esp=.55);fine(F,2.,30)
if n=="citta":
    import citta;F=citta.Citta(w,h,sp);F.scatta(0,f"{D}/{n}.jpg");fine(F,90.,1400)
    from PIL import Image,ImageFilter
    im=np.asarray(Image.open(f"{D}/{n}.jpg")).astype(np.float32)/255;z=np.asarray(Image.open(f"{D}/{n}_z.png")).astype(np.float32)/255;H_,W_=z.shape;cielo=z<.004;d=1/(np.maximum(z,1e-3)*(1/90-1/1400)+1/1400);f=(1-np.exp(-np.maximum(d-160,0)/620))[...,None]*.80
    y=np.linspace(0,1,H_)[:,None];oriz=float(np.argmax((~cielo).mean(1)>.5))/H_;k=np.clip((oriz-y)/max(oriz,.01),0,1)[...,None];sky=np.array([.012,.020,.045])*k+(1-k)**2.2*np.array([.30,.185,.135])+(1-k)*np.array([.030,.045,.085]);sky=np.repeat(sky,W_,1);neb=np.array([.27,.185,.15])
    cc=np.asarray(Image.fromarray((cielo*255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))).astype(np.float32)[...,None]/255
    luci_=np.clip(im-.45,0,1);o=im*(1-f)+neb*f*.62+luci_*f*.75;o=o*(1-cc)+(sky+np.clip(im-.12,0,1)*.7)*cc;o+=np.random.default_rng(1).normal(0,.007,(H_,W_,1));Image.fromarray((np.clip(o,0,1)*255).astype(np.uint8)).save(f"{D}/{n}.jpg",quality=94)
if n=="auto":
    from PIL import Image
    F=Film(w,w*9//16,sp,blur=False,neb=False);S=F.S;F.muovi(9);F.luci(9);S.render.film_transparent=True;S.render.image_settings.color_mode="RGBA"
    terra=bpy.data.objects["pavimento"]
    tieni=set(F.K["auto"]["ob"])|{x for x in F.K["auto"]["targa"].children_recursive}|{o for o in bpy.data.objects if o.name.startswith(("lama","lente","anello"))}
    for o in bpy.data.objects:
        if o not in tieni and o.type!="LIGHT" and o.type!="CAMERA":
            o.visible_camera=False
            if o.name.startswith(("gr","p_","pg","pf_","jv_","pal","cf","tg","ins","men")) and o.name!="pavimento": o.hide_render=o not in tieni
    K=F.K;forza(K["telo"],4);[forza(m,7) for m in K["barre"]];K["bordo"].data.energy=520;K["bordo2"].data.energy=260;K["fill"].data.energy=260;K["muso"].data.energy=330;F.cam.data.dof.use_dof=False;S.world.node_tree.nodes["Background"].inputs[1].default_value=.25
    for m in("lama","lente"): forza(K["fili"][m],22)
    F.J["luce"].data.energy=0
    for k,(da,a,l) in dict(davanti=((7.6,-4.6,1.25),(.05,.0,.72),62),lato=((.05,-9.6,1.05),(.0,0,.72),66),dietro=((-7.4,-4.8,1.35),(.0,0,.74),62)).items():
        if len(sys.argv)>5 and k not in sys.argv[5]: continue
        mira(F.cam,da,a,l);F.cam.data.dof.use_dof=False;S.render.filepath=f"/dev/shm/a_{os.getpid()}.exr";tt=time.time();bpy.ops.render.render(write_still=True)
        im=bpy.data.images.load(S.render.filepath);im.colorspace_settings.name="Non-Color";W,H=im.size;p_=np.empty(W*H*4,np.float32);im.pixels.foreach_get(p_);al=np.clip(p_.reshape(H,W,4)[::-1,:,3],0,1);bpy.data.images.remove(im)
        rgb=np.asarray(sviluppa(S.render.filepath,esp=.8,bloom=0,vign=0,grana=0)).astype(np.float32);os.remove(S.render.filepath)
        # toglie il bordo scuro: colore diviso per la copertura
        q=np.dstack([np.clip(rgb/np.maximum(al,.08)[...,None]**.6,0,255),al*255]).astype(np.uint8);Image.fromarray(q,"RGBA").save(f"{D}/auto_{k}.png");print("AUTO",k,round(time.time()-tt,1),"s",Image.fromarray(q[...,3]).getbbox(),flush=True)
