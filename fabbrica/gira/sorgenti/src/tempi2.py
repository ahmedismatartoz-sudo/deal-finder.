import sys;sys.path.insert(0,sys.argv[1]);from apertura import *
F=Film(360,640,16,blur=True);c=F.S.cycles
def f(n,t=2.2): print(n,flush=True);F.scatta(t,f"{L}/tmp/tt_{n}.jpg")
f("base")
for m in bpy.data.materials:
    if m.name.split(".")[0] in("fin0","fin1","fin2","lampione","rosso","bianco","semaforo","polvere","faretti","totem","led_ruote","banled","pfilo","ml","mt","ms","lama","led") : m.cycles.emission_sampling="NONE"
f("noluci")
for m in bpy.data.materials:
    if m.node_tree:
        for n in m.node_tree.nodes:
            if n.type=="TEX_NOISE" and n.inputs["Detail"].default_value>3: n.inputs["Detail"].default_value=3
f("rumore")
c.max_bounces=3;c.glossy_bounces=3;c.diffuse_bounces=1;c.transmission_bounces=2;c.transparent_max_bounces=8;f("rimbalzi")
c.use_light_tree=False;f("noalbero");c.use_light_tree=True
F.K["gr"][0][0].data.materials[0];[setattr(o[0],"hide_render",True) for o in F.K["gr"]];f("nopolvere")
c.volume_step_rate=20;c.volume_max_steps=8;f("passi")
c.adaptive_threshold=.1;f("adatt")
