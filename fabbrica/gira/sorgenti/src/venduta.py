"""venduta.py: salone acceso, l'auto della scena 1 con l'insegna «Venduta» (scena 9, copione 109,2-111). Il prezzo e il guadagno li scrive il motore."""
from salone import *
class Venduta:
    svil=dict(esp=.35,bloom=.10,grana=.002)
    def __init__(s,w,h,sp,blur=False):
        S=s.S=reset();cicli(S,w,h,sp,blur=blur);K=s.K=costruisci(S);mondo(S,A+"/hdri/night.exr",.05);c=bpy.data.cameras.new("c");s.cam=link(bpy.data.objects.new("c",c));S.camera=s.cam;c.clip_start=.01;c.dof.aperture_blades=8
        lat=mat("lato",(.015,.016,.018),.25,.8,.5);P=vuoto("ven",(.1,.0,2.30),(0,0,-.30));e=emis("ven_l",(.50,1,.66),7.5);f=figlio(scritta("ven","Venduta",.66,e,700,est=.004,bis=.002),P);f.location=(.05,0,0);f=figlio(scritta("venr","Venduta",.66,lat,700,est=.045,bis=.004),P);figlio(box("bin",(-.03,0,.42),(.03,2.7,.025),lat,.004),P);[figlio(cil("cav",(-.03,y,1.35),.004,1.86,lat,6),P) for y in(-1.1,1.1)]
        # mazzo di chiavi sul cofano, nastro: niente; fari di posizione accesi
        for m in bpy.data.materials:
            if m.node_tree and any(n.type=="EMISSION" for n in m.node_tree.nodes): m.cycles.emission_sampling="NONE"
            if m.node_tree:
                for n in m.node_tree.nodes:
                    if n.type=="TEX_NOISE" and n.inputs["Detail"].default_value>4: n.inputs["Detail"].default_value=4
        l=luce("verde","AREA",(.5,-.1,2.3),30,(.4,1,.6),2.2,.5,guarda=(1.4,-.5,0));l.visible_camera=False;l.visible_glossy=False
    def scatta(s,t,out,fps=30,**extra):
        K=s.K;forza(K["fili"]["lama"],22);forza(K["fili"]["lente"],55);[setattr(f.data,"energy",120) for f in K["fari"]]
        for k,f in(("barre",11),("terra",8),("col",5)): [forza(m,f) for m in K.get(k,[])]
        forza(K["faretti"],22);forza(K["lampade"][0],6);forza(K["led_ruote"],5);forza(K["tot"],2);forza(K["ban_led"],7);forza(K["polvere"],2);K["neb"].hide_render=True
        if "inc" in K: forza(K["inc"],13)
        for k,e in(("bordo",300),("bordo2",190),("fill",130),("muso",95),("blu",220),("cal",260)):
            if k in K: K[k].data.energy=e
        for k,e in(("su",40),("dietro",150)): [setattr(l.data,"energy",e) for l in K.get(k,[])]
        mira(s.cam,Vector((6.6,-2.5,1.15)),Vector((.25,-.05,1.42)),30,5.6,Vector((1.6,-.6,.8)));kk=dict(seme=1);kk.update(s.svil);kk.update(extra);return fotogramma(s.S,out,**kk)
class Salone(Venduta):
    """salone acceso e vuoto di scritte: fondale per piu' scene. Auto in fondo a destra, soffitto scuro in alto per i titoli"""
    def scatta(s,t,out,**extra):
        for o in bpy.data.objects:
            if o.name.startswith(("ven","bin","cav","verde")): o.hide_render=True
        g=mira
        def m2(cam,da,a,l,f,fu,*r): g(cam,Vector((9.0,-2.3,1.40)),Vector((1.2,-.75,1.85)),30,8,Vector((1.5,-.3,.9)))
        globals()["mira"]=m2
        try: return super().scatta(t,out,**extra)
        finally: globals()["mira"]=g
