"""fondo.py <src> modulo Classe larghezza campioni t nome [vicino lontano]: fondale fermo + profondita' (bianco=vicino, 1/distanza) in look/fondi"""
import sys;sys.path.insert(0,sys.argv[1]);import importlib;from comune_v1 import *
def profondita(S,out,vicino,lontano):
    """seconda resa velocissima: colore = 1/distanza, senza sfocature ne' luci"""
    from PIL import Image
    m=bpy.data.materials.new("zz");m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");e=t.nodes.new("ShaderNodeEmission");c=t.nodes.new("ShaderNodeCameraData");d=t.nodes.new("ShaderNodeMath");d.operation="DIVIDE";d.inputs[0].default_value=1;t.links.new(c.outputs["View Z Depth"],d.inputs[1]);t.links.new(d.outputs[0],e.inputs[0]);t.links.new(e.outputs[0],o.inputs[0])
    vl=S.view_layers[0];vl.material_override=m;c=S.cycles;v=(c.samples,c.use_denoising,S.render.use_motion_blur,S.camera.data.dof.use_dof);c.samples=8;c.use_denoising=False;S.render.use_motion_blur=False;S.camera.data.dof.use_dof=False;b=S.world.node_tree.nodes["Background"].inputs[1];vb=b.default_value;b.default_value=0
    nas=[o for o in bpy.data.objects if not o.hide_render and o.name.startswith(("nebbia","gr"))]
    for o in nas: o.hide_render=True
    S.render.filepath=f"/dev/shm/z_{os.getpid()}.exr";bpy.ops.render.render(write_still=True);im=bpy.data.images.load(S.render.filepath);im.colorspace_settings.name="Non-Color";w,h=im.size;a=np.empty(w*h*4,np.float32);im.pixels.foreach_get(a);os.remove(S.render.filepath)
    z=a.reshape(h,w,4)[::-1,:,0];z=np.clip((z-1/lontano)/(1/vicino-1/lontano),0,1);Image.fromarray((z*255+.5).astype(np.uint8)).save(out)
    vl.material_override=None;c.samples,c.use_denoising,S.render.use_motion_blur,S.camera.data.dof.use_dof=v;b.default_value=vb
    for o in nas: o.hide_render=False
if __name__=="__main__":
    _,_,mod,cl_,w,sp,t,nome=sys.argv[:8];os.makedirs(L+"/fondi",exist_ok=True);F=getattr(importlib.import_module(mod),cl_)(int(w),int(w)*16//9,int(sp),blur=False)
    F.scatta(float(t),f"{L}/fondi/{nome}.jpg");vic,lon=(float(sys.argv[8]),float(sys.argv[9])) if len(sys.argv)>9 else (1.,25.);profondita(F.S,f"{L}/fondi/{nome}_z.png",vic,lon);print("FONDO",nome,"fov verticale",round(math.degrees(2*math.atan(18/F.cam.data.lens)),1),"vicino",vic,"lontano",lon)
