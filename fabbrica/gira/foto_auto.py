"""foto_auto.py cartella [auto…] : le fotografie delle auto dimostrative (quelle che si vedono negli annunci del gestionale), fatte in Blender all'aperto. Nessuna foto altrui."""
import sys,os,math;Q=os.environ["FILM3"];D=sys.argv[1+(sys.argv[1]=="--")] if len(sys.argv)>1 else ".";sys.path[:0]=[Q+"/src"]
from comune_v1 import *
import set_auto as AU
F=dict(g=("classe_g",),q7=("q7",),tt=("tt",),x1=("x4",),sl=("sl",),corolla=("toyota_corolla_2014",(.62,.64,.66)),duster=("dacia_duster_2010",(.30,.11,.03)),mini=("mini_countryman_2016",(.03,.12,.09)),tesla=("tesla_model3_2017",(.72,.73,.75)),tucson=("hyundai_tucson_2015",(.05,.11,.20)),v60=("volvo_v60_polestar_2013",(.02,.17,.36)))
CIELO=dict(g="warehouse",q7="esplanade",tt="sunset",x1="city",sl="venice",corolla="city",duster="park",mini="esplanade",tesla="dawn",tucson="city",v60="sunrise")
for k in [x for x in sys.argv[2:] if x in F] or F:
    S=reset();cicli(S,810,540,18,blur=False);S.render.threads=4;mondo(S,f"{A}/hdri/{CIELO[k]}.exr",1.,rz=.6)
    m,t,b=nodi("cemento");im=t.nodes.new("ShaderNodeTexImage");im.image=bpy.data.images.load(f"{A}/tex/Concrete032_C.jpg");tc=t.nodes.new("ShaderNodeTexCoord");mp=t.nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(.35,)*3;t.links.new(tc.outputs["Object"],mp.inputs[0]);t.links.new(mp.outputs[0],im.inputs[0]);t.links.new(im.outputs[0],b.inputs["Base Color"]);b.inputs["Roughness"].default_value=.55
    V=[(28*math.cos(a*math.pi/32),28*math.sin(a*math.pi/32),0) for a in range(64)];mesh("terra",V,[tuple(range(64))],m)
    if len(F[k])==1: P,_=getattr(AU,F[k][0])();P.rotation_mode="XYZ"
    else: auto(F[k][0],"A",F[k][1])
    bpy.context.view_layer.update();ob=[o for o in bpy.data.objects if o.type=="MESH" and o.name!="terra" and o.visible_get()];C=[o.matrix_world@Vector(c) for o in ob for c in o.bound_box];z0=min(c.z for c in C);x0,x1,y0,y1=min(c.x for c in C),max(c.x for c in C),min(c.y for c in C),max(c.y for c in C);bpy.data.objects["terra"].location.z=z0
    cx,cy,L=(x0+x1)/2,(y0+y1)/2,max(x1-x0,y1-y0);s=luce("sole","SUN",(cx+4,cy-6,9),2.2,(1,.95,.88),.06,guarda=(cx,cy,0)) if False else None
    c=bpy.data.cameras.new("c");c.lens=58;c.sensor_width=36;cam=link(bpy.data.objects.new("c",c));S.camera=cam;c.clip_end=300
    for n,(az,h,d) in enumerate(((-36,1.45,1.95),(-90,1.2,1.9))[:1 if os.environ.get("UNA") else 2],1):
        a=math.radians(az);cam.location=(cx+L*d*math.cos(a),cy+L*d*math.sin(a),z0+h);v=Vector((cx,cy,z0+.68))-cam.location;cam.rotation_euler=v.to_track_quat("-Z","Y").to_euler()
        S.render.image_settings.file_format="JPEG";S.render.image_settings.quality=92;S.render.filepath=f"{D}/{k}_{n}.jpg";bpy.ops.render.render(write_still=True);print("FATTO",k,n,flush=True)
