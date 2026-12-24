import bpy,sys,math,time
from mathutils import Vector
f,out=sys.argv[1],sys.argv[2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=f)
S=bpy.context.scene
ms=[o for o in S.objects if o.type=='MESH']
P=[o.matrix_world@Vector(c) for o in ms for c in o.bound_box]
mn=Vector([min(p[i] for p in P) for i in range(3)]);mx=Vector([max(p[i] for p in P) for i in range(3)])
print("BB",mn,mx,"poly",sum(len(o.data.polygons) for o in ms))
for o in ms: print(" ",o.name,len(o.data.polygons),[m.name for m in o.data.materials if m])
S.render.engine='CYCLES';S.cycles.device='CPU';S.cycles.samples=24;S.cycles.use_denoising=True
w=bpy.data.worlds.new("w");S.world=w;w.use_nodes=True
n=w.node_tree.nodes.new('ShaderNodeTexEnvironment');n.image=bpy.data.images.load(sys.argv[3]);w.node_tree.links.new(n.outputs[0],w.node_tree.nodes['Background'].inputs[0])
bpy.ops.mesh.primitive_plane_add(size=60,location=(0,0,mn.z))
m=bpy.data.materials.new("p");m.use_nodes=True;b=m.node_tree.nodes['Principled BSDF'];b.inputs['Base Color'].default_value=(.05,.05,.05,1);b.inputs['Roughness'].default_value=.2;bpy.context.object.data.materials.append(m)
c=bpy.data.cameras.new("c");co=bpy.data.objects.new("c",c);S.collection.objects.link(co);S.camera=co;c.lens=45
S.render.resolution_x=640;S.render.resolution_y=420
ctr=(mn+mx)/2
for i,(ax,ay,h) in enumerate([(4.6,-5.2,.5),(-4.6,-5.2,.5),(4.6,5.2,.8)]):
    co.location=ctr+Vector((ax,ay,h));d=ctr-co.location;co.rotation_euler=d.to_track_quat('-Z','Y').to_euler()
    S.render.filepath=f"{out}_{i}.png";t=time.time();bpy.ops.render.render(write_still=True);print("T",time.time()-t)
