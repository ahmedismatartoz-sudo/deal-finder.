"""set_auto.py · le auto del film (agente AUTO). Muso verso +X, ruote a terra a z=0, misure vere in metri.
USO:   from comune_v1 import *;from set_auto import *
       P,D=classe_g()            # P = vuoto padre: P.location=(x,y,0); P.rotation_euler.z=gradi
       P,D=q7()  tt()  x4()  sl()        q7(danno=True) = paraurti e parafango anteriore destro rotti
D["accendi"](k,anello=None,stop=0)  k 0..1 accende i fari (lente + luce vera che esce in avanti); anello 0..1 = anello luminoso / luci diurne; stop 0..1 = luci dietro
D["fari"]=dict(anello=materiale,lente=materiale,luci=[SPOT dx,sx],pos=[dx,sx])   D["ruote"]=[ant dx,ant sx,post dx,post sx] vuoti: rotation_euler.y le fa girare
D["sterza"](radianti)   D["cofano"]=vuoto sulla cerniera: rotation_euler.y=-.6 lo apre   D["porte"]={nome:vuoto}: rotation_euler.z apre
D["vernice"] D["vetro"] materiali · D["targa"] vuoto · D["punti"]={faro_dx,faro_sx,stella,targa,ruota_ad,ruota_as,ruota_pd,ruota_ps,cofano,specchio_dx,maniglia_dx}: posizioni LOCALI (usa P.matrix_world@Vector(...))
D["col"] = raccolta: per averne una copia leggera  copia(D["col"],"nome",(x,y,0),rz)
destra dell'auto = y negativa. Modelli OpenMATERIAL 3D (CC-BY 4.0, vedi CREDITI.md), rifatti."""
from comune_v1 import *
import bmesh
from set_auto_mat import *
from set_auto_mat import _m,_vm,_bump
# ---------------------------------------------------------------- importazione e vestizione
def _porta(modello,nome):
    c,ob=importa(f"{A}/ox/{modello}.glb",nome);bpy.context.scene.collection.children.link(c);P=vuoto(nome,col=c);bpy.context.view_layer.update()
    r=[o for o in ob if o.parent is None]
    for o in r: o.parent=P
    return c,[o for o in ob],P
def _base(modello,nome,T,regole,via=("NumberPlate","License_Plate"),targhe=None,luci=None):
    c,ob,P=_porta(modello,nome);G={o.name.split(".")[0]:o for o in ob if o.type=="EMPTY"};M=[]
    for o in ob:
        if o.type!="MESH": continue
        if any(o.name.startswith(k) for k in via): bpy.data.objects.remove(o,do_unlink=True);continue
        M.append(o)
        for s in o.material_slots:
            k=(s.material.name if s.material else "").lower();n=o.name.lower();s.material=regole(n,k) or s.material
    D=dict(col=c,vernice=T.ver,vetro=T.vet,tav=T,ob=M,vuoti=G);R=[]
    for k in("0_0","0_1","1_0","1_1"):
        q=G.get("Grp_Wheel_Steering_Rotating_"+k)
        if q: q.rotation_mode="XYZ";R.append(q)
    D["ruote"]=R;st=[G.get("Grp_Wheel_"+k) for k in("0_0","0_1")]
    def sterza(a):
        for q in st:
            if q: q.rotation_mode="XYZ";q.rotation_euler.z=a
    D["sterza"]=sterza;D["punti"]={};bpy.context.view_layer.update()
    for q,k in zip(R,("ruota_ad","ruota_as","ruota_pd","ruota_ps")): D["punti"][k]=tuple(q.matrix_world.translation)
    return c,M,P,D,G
def _luci(D,P,pos,ea=30,el=60,W=900,dire=.03,stop=None):
    """fari: due SPOT veri che escono in avanti + materiali di anello e lente"""
    T=D["tav"];L=[]
    for p in pos: l=luce(T.n+"_spot","SPOT",(p[0]+.10,p[1],p[2]),0,(.88,.94,1),.035,spot=54,blend=.8,guarda=(p[0]+9,p[1]*1.15,p[2]-9*dire-.5),cc=D["col"]);l.parent=P;L.append(l)
    D["fari"]=dict(anello=T.anello,lente=T.lente,luci=L,pos=pos);D["punti"].update(faro_dx=pos[0],faro_sx=pos[1])
    def accendi(k,anello=None,stop=0):
        forza(T.lente,el*k);forza(T.anello,ea*(k if anello is None else anello));forza(T.ros,3.2*stop+.25*max(k,anello or 0))
        for l in L: l.data.energy=W*k
    D["accendi"]=accendi;accendi(0)
def smussa(o,w=.004,seg=2,ang=30):
    k=o.modifiers.new("smusso","BEVEL");k.width=w;k.segments=seg;k.limit_method="ANGLE";k.angle_limit=math.radians(ang);k.harden_normals=False;k.miter_outer="MITER_ARC";return k
# ---------------------------------------------------------------- Q7, TT, X4, SL
def _regola(T,ver,fanali="transparent"):
    def f(n,k):
        fr=n.startswith(("front","light_front","light_high","light_low","light_day","light_fog"))
        if "wheel" in n and "steering_wheel" not in n:
            if "rubber" in k: return T.gom
            if "paint_black" in k: return T.lus
            if "alumin" in k or "chrome" in k: return T.cer
            if "steel" in k: return T.dis
            return T.cers
        if "caliper" in n: return T.pin
        if "light_day" in n: return T.anello
        if "light_high" in n or "light_low" in n: return T.lente
        if "light_fog" in n and "red" not in k: return T.bia
        if "orange" in k: return T.ara
        if "redlight" in k or "retroreflective_red" in k: return T.ros
        if "whitelight" in k: return T.bia
        if ver(n,k): return T.ver
        if "mirror" in k: return T.spe
        if n.startswith(("front","light_front")) and ("glass" in k or "transparent" in k): return T.lam
        if n.startswith("back") and ("glass" in k or "transparent" in k): return T.lam
        if "glass" in k: return T.vet
        if "chrome" in k: return T.cro
        if "leather" in k or "fabric" in k: return T.pel
        if "alumin" in k or "steel" in k: return T.sat
        if n.startswith(("interior","steering","seat","console")): return T.int
        if "polymer" in k: return T.pla
    return f
def q7(colore=BLU,targa="GF 207 VN",danno=False,nome="Q7"):
    T=Tav(nome,colore);c,M,P,D,G=_base("audi_q7_2015",nome,T,_regola(T,lambda n,k:"paint_black" in k and "wheel" not in n));targa_it(P,nome+"_targa",targa,(2.520,0,.5775));targa_it(P,nome+"_targa_p",targa,(-2.434,0,.879),math.pi,-.12)
    D["punti"].update(targa=(2.52,0,.578),stella=(2.45,0,.86),cofano=(1.7,0,1.05));_luci(D,P,[(2.21,-.61,.915),(2.21,.61,.915)]);D["cofano"]=None;D["porte"]={};return P,D
def tt(colore=ROSSO,targa="EY 640 CP",nome="TT"):
    T=Tav(nome,colore,cer=(.55,.56,.58));c,M,P,D,G=_base("audi_tt_2014_roadster",nome,T,_regola(T,lambda n,k:"paint_red" in k));targa_it(P,nome+"_targa",targa,(2.085,0,.4555));targa_it(P,nome+"_targa_p",targa,(-2.038,0,.706),math.pi,-.10)
    D["punti"].update(targa=(2.085,0,.456),stella=(2.02,0,.68),cofano=(1.4,0,.88));_luci(D,P,[(1.80,-.61,.69),(1.80,.61,.69)]);D["cofano"]=None;D["porte"]={};return P,D
def x4(colore=BIANCO,targa="FZ 518 MT",nome="X4"):
    T=Tav(nome,colore);c,M,P,D,G=_base("bmw_x1_2016",nome,T,_regola(T,lambda n,k:"paint_white" in k and n.startswith("body")));targa_it(P,nome+"_targa",targa,(2.382,.006,.494));targa_it(P,nome+"_targa_p",targa,(-2.258,0,.970),math.pi,-.12)
    D["punti"].update(targa=(2.38,0,.494),stella=(2.28,0,.90),cofano=(1.6,0,1.05));_luci(D,P,[(2.18,-.62,.85),(2.18,.62,.85)]);D["cofano"]=None;D["porte"]={};return P,D
def sl(colore=ANTRACITE,targa="DR 908 GK",nome="SL"):
    T=Tav(nome,colore,cer=(.60,.61,.63));r=_regola(T,lambda n,k:"paint_glossyblack" in k);c,M,P,D,G=_base("mercedes_sl65amg_2008",nome,T,lambda n,k:(T.lam if n.startswith("body_glazing") else r(n,k)));targa_it(P,nome+"_targa",targa,(2.508,0,.4745));targa_it(P,nome+"_targa_p",targa,(-2.440,0,.770),math.pi,-.12)
    D["punti"].update(targa=(2.51,0,.475),stella=(2.42,0,.70),cofano=(1.6,0,.90));_luci(D,P,[(2.08,-.76,.70),(2.08,.76,.70)]);D["cofano"]=None;D["porte"]={};return P,D
# ---------------------------------------------------------------- Classe G
def classe_g(colore=GRIGIO,targa="GH 314 LK",nome="G"):
    """modellata da zero lamiera per lamiera in set_auto_g.py"""
    import set_auto_g as GG
    T=Tav(nome,colore,scuro=.10,pel=(.105,.050,.028));P,O,R,st,col=GG.monta_g(T,nome);D=dict(col=col,vernice=T.ver,vetro=T.vet,tav=T,ob=list(O.values()),vuoti={},parti=O,ruote=R)
    for q in R+st: q.rotation_mode="XYZ"
    def sterza(a):
        for q in st: q.rotation_euler.z=a
    D["sterza"]=sterza
    for n,pos,rz in((nome+"_targa",(2.3582,0,.5975),0),(nome+"_targa_p",(-2.0870,0,.4640),math.pi)):
        E=targa_it(P,n,targa,pos,rz);D.setdefault("targa",E)
        for o in [E,*E.children_recursive]:
            for k in list(o.users_collection): k.objects.unlink(o)
            col.objects.link(o)
    D["cofano"]=O["cofano"];D["porte"]=dict(Left_0=O["porta_a_s"],Left_1=O["porta_p_s"],Right_0=O["porta_a_d"],Right_1=O["porta_p_d"],Rear_0=O["portellone"])
    D["punti"]=dict(ruota_ad=(1.5624,-.739,.3876),ruota_as=(1.5624,.739,.3876),ruota_pd=(-1.2872,-.739,.3876),ruota_ps=(-1.2872,.739,.3876),targa=(2.358,0,.5975),stella=(2.268,0,.8575),cofano=(1.6,0,1.16),specchio_dx=(.744,-.898,1.306),maniglia_dx=(.05,-.80,.9425));_luci(D,P,[(2.19,-.600,.872),(2.19,.600,.872)],ea=26,el=60);return P,D
