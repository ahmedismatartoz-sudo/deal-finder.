import sys;sys.path.insert(0,sys.argv[1]);from apertura import *
F=Film(405,720,12,blur=True);S=F.S;c=S.cycles
def f(n,t=2.6): F.scatta(t,f"{L}/tmp/sal/v_{n}.jpg")
f("base")
for m in bpy.data.materials:
    if m.name.split(".")[0].startswith(("terra","colled","fascia","incasso","hex","jv_","sc_","men","ins","palo")): m.cycles.emission_sampling="NONE"
f("noemis")
for l in F.K["su"]+F.K["dietro"][2:]: l.hide_render=True
f("menoluci")
c.sampling_pattern="BLUE_NOISE" if "BLUE_NOISE" in [e.identifier for e in c.bl_rna.properties["sampling_pattern"].enum_items] else c.sampling_pattern
c.max_bounces=3;c.adaptive_threshold=.08;c.adaptive_min_samples=4;f("adatt")
for o in bpy.data.objects:
    if o.name.startswith("gr"): o.hide_render=True
f("nopolv")
c.denoising_prefilter="FAST";f("prefast")
