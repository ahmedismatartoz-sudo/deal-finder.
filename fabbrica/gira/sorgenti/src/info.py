import bpy,sys
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=sys.argv[1])
from mathutils import Vector
for o in bpy.data.objects:
    if o.type=='MESH':
        bb=[o.matrix_world@Vector(c) for c in o.bound_box]
        mn=[round(min(b[i] for b in bb),2) for i in range(3)];mx=[round(max(b[i] for b in bb),2) for i in range(3)]
        print(o.name,len(o.data.polygons),mn,mx,[m.name for m in o.data.materials if m])
for m in bpy.data.materials: print("MAT",m.name)
for i in bpy.data.images: print("IMG",i.name,i.size[:])
