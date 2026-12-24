import sys;sys.path.insert(0,sys.argv[1]);from comune import *
S=reset();bpy.ops.import_scene.gltf(filepath=A+"/ox/volvo_v60_polestar_2013.glb")
import collections
for o in bpy.data.objects:
    if o.type!="MESH": continue
    c=collections.Counter();zz=[]
    for f in o.data.polygons:
        p=o.matrix_world@f.center
        if p.x>2.1 and abs(p.y)<.13 and .48<p.z<.80: c[o.data.materials[f.material_index].name]+=1;zz.append((round(p.x,3),round(p.y,3),round(p.z,3)))
    if c: a=np.array(zz);print(o.name,dict(c),a.min(0),a.max(0))
    if o.name=="Body":
        # isole di facce collegate dentro la griglia
        import bmesh
        bm=bmesh.new();bm.from_mesh(o.data);vis=set();r=[]
        for f in bm.faces:
            if f.index in vis: continue
            st=[f];vis.add(f.index);g=[]
            while st:
                q=st.pop();g.append(q)
                for e in q.edges:
                    for k in e.link_faces:
                        if k.index not in vis: vis.add(k.index);st.append(k)
            P=np.array([(o.matrix_world@v.co)[:] for q in g for v in q.verts]);mn,mx=P.min(0),P.max(0)
            if mx[0]>2.15 and abs((mn[1]+mx[1])/2)<.05 and mn[2]>.35 and mx[2]<.9 : r.append((len(g),mn.round(3).tolist(),mx.round(3).tolist(),o.data.materials[g[0].material_index].name))
        for x in sorted(r,key=lambda x:-x[0])[:30]: print("  isola",x)
