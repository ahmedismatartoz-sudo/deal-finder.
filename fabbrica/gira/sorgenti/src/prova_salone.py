import sys;sys.path.insert(0,sys.argv[1]);from salone import *
S=reset();cicli(S,432,768,24,blur=False);K=costruisci(S);mondo(S,A+"/hdri/night.exr",.05)
c=bpy.data.cameras.new("c");cam=link(bpy.data.objects.new("c",c));S.camera=cam
for m in K["hex"]: forza(m,7)
forza(K["lampade"][0],5);forza(K["led_ruote"],4);forza(K["auto"]["led"],60);forza(K["tot"],2);forza(K["ban_led"],6)
for f in K["fari"]: f.data.energy=900
K["bordo"].data.energy=120;K["bordo2"].data.energy=50;K["fill"].data.energy=60
for m in K["coni"]: m.node_tree.nodes["forza"].inputs[1].default_value=.5
forza(K["polvere"],3)
# dove sono faro, ruota, parabrezza
for o in K["auto"]["ob"]:
    if o.name in("Frontlights","Wheel_0_0","Wheel_1_0","Headlight_Chrome","Body_Glass","Light_Fog_Left_0"):
        P=[o.matrix_world@Vector(v) for v in o.bound_box];print(o.name,[round(min(p[i] for p in P),2) for i in range(3)],[round(max(p[i] for p in P),2) for i in range(3)])
dg=bpy.context.evaluated_depsgraph_get();gl=bpy.data.objects["Body_Glass"];im=gl.matrix_world.inverted()
for x in(.4,.6,.8,1.,1.2):
    r=gl.ray_cast(im@Vector((x,-.3,3)),im.to_3x3()@Vector((0,0,-1)));print("glass z at",x,(gl.matrix_world@r[1])[:] if r[0] else None)
V_=[((6.2,-3.4,.75),(.4,0,1.75),27),((3.4,-2.2,.35),(1.6,-.7,.5),32),((3.7,-1.5,1.75),(.7,0,1.1),32),((3.3,-1.35,.8),(2.1,-.72,.7),60)]
for i,(d,a,l) in enumerate(V_):
    if len(sys.argv)>2 and str(i) not in sys.argv[2]: continue
    mira(cam,d,a,l);fotogramma(S,f"{L}/tmp/s{i}.jpg")
