"""set_auto_mat.py · materiali veri delle auto e targa italiana (agente AUTO)"""
from comune_v1 import *
GRIGIO=(.050,.056,.066);BLU=(.012,.035,.150);BIANCO=(.62,.64,.66);ROSSO=(.33,.008,.012);ANTRACITE=(.020,.021,.024)
# ---------------------------------------------------------------- materiali
def _m(t,op,*a,cl=False):
    n=t.nodes.new("ShaderNodeMath");n.operation=op;n.use_clamp=cl
    for i,x in enumerate(a):
        if isinstance(x,(int,float)): n.inputs[i].default_value=x
        else: t.links.new(x,n.inputs[i])
    return n.outputs[0]
def _vm(t,op,a,b=None,s=None):
    n=t.nodes.new("ShaderNodeVectorMath");n.operation=op
    for i,x in enumerate((a,b)):
        if x is None: continue
        if isinstance(x,tuple): n.inputs[i].default_value=x
        else: t.links.new(x,n.inputs[i])
    if s is not None:
        if isinstance(s,(int,float)): n.inputs["Scale"].default_value=s
        else: t.links.new(s,n.inputs["Scale"])
    return n.outputs[0]
def _bump(t,h,forza,dist,nor=None):
    b=t.nodes.new("ShaderNodeBump");b.inputs["Strength"].default_value=forza;b.inputs["Distance"].default_value=dist;t.links.new(h,b.inputs["Height"])
    if nor: t.links.new(nor,b.inputs["Normal"])
    return b.outputs[0]
def vernice_vera(n,col,scaglie=.55,ruv=.30,met=.80,buccia=1.,perla=None):
    """vernice metallizzata: base con scaglie orientate a caso (visibili da vicino), sopra trasparente liscio con buccia d'arancia appena accennata"""
    m,t,b=nodi(n);tc=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];g=t.nodes.new("ShaderNodeNewGeometry");cd=t.nodes.new("ShaderNodeCameraData").outputs["View Distance"]
    vic=_m(t,"SUBTRACT",1.,_m(t,"DIVIDE",_m(t,"SUBTRACT",cd,.5),3.2,cl=True),cl=True)   # 1 da vicino, 0 oltre 3.7 m
    vo=t.nodes.new("ShaderNodeTexVoronoi");vo.inputs["Scale"].default_value=1500;t.links.new(tc,vo.inputs["Vector"])
    d=_vm(t,"SCALE",_vm(t,"SUBTRACT",vo.outputs["Color"],(.5,.5,.5)),s=_m(t,"MULTIPLY",vic,scaglie));nb=_vm(t,"NORMALIZE",_vm(t,"ADD",g.outputs["Normal"],d));t.links.new(nb,b.inputs["Normal"])
    sx=t.nodes.new("ShaderNodeSeparateColor");t.links.new(vo.outputs["Color"],sx.inputs[0]);br=_m(t,"MULTIPLY_ADD",_m(t,"MULTIPLY",_m(t,"SUBTRACT",sx.outputs[0],.5),vic),.9,1.)
    lw=t.nodes.new("ShaderNodeLayerWeight");lw.inputs[0].default_value=.35;mx=t.nodes.new("ShaderNodeMix");mx.data_type="RGBA";mx.inputs[6].default_value=(*[c*1.25 for c in col],1);mx.inputs[7].default_value=(*(perla or [c*.42 for c in col]),1);t.links.new(lw.outputs["Facing"],mx.inputs[0])
    t.links.new(_vm(t,"SCALE",mx.outputs[2],s=br),b.inputs["Base Color"]);b.inputs["Metallic"].default_value=met;t.links.new(_m(t,"MULTIPLY_ADD",vic,-.05,ruv+.05),b.inputs["Roughness"])
    b.inputs["Coat Weight"].default_value=1;b.inputs["Coat IOR"].default_value=1.52
    f=rumore(t,2.6,3,.6,tc);r0=rampa(t,f.outputs[0],[(.42,.008),(.8,.035)]);t.links.new(r0.outputs[0],b.inputs["Coat Roughness"])
    if buccia: bu=rumore(t,95,1.5,.5,tc);t.links.new(_bump(t,bu.outputs[0],.05*buccia,.0012),b.inputs["Coat Normal"])
    return m
def plastica(n,col=(.014,.014,.015),r=.52,grana=1.,scala=900):
    m,t,b=nodi(n);tc=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];b.inputs["Base Color"].default_value=(*col,1);f=rumore(t,6,3,.6,tc);r0=rampa(t,f.outputs[0],[(.35,max(.02,r-.08)),(.7,min(1,r+.07))]);t.links.new(r0.outputs[0],b.inputs["Roughness"])
    if grana: v=t.nodes.new("ShaderNodeTexVoronoi");v.feature="SMOOTH_F1";v.inputs["Scale"].default_value=scala;t.links.new(tc,v.inputs["Vector"]);t.links.new(_bump(t,v.outputs["Distance"],.35*grana,.0004),b.inputs["Normal"])
    return m
def cromo(n,col=(.80,.81,.83),r=.05):
    m,t,b=nodi(n);tc=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];b.inputs["Base Color"].default_value=(*col,1);b.inputs["Metallic"].default_value=1;f=rumore(t,9,4,.65,tc);r0=rampa(t,f.outputs[0],[(.4,r*.85),(.8,r*1.30)]);t.links.new(r0.outputs[0],b.inputs["Roughness"]);return m
def gomma(n,r=.62):
    """gomma dello pneumatico: nero caldo, pulita, col velo grigio nelle zone alte"""
    m,t,b=nodi(n);tc=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];f=rumore(t,7,5,.65,tc);r0=rampa(t,f.outputs[0],[(.3,(.010,.010,.0105)),(.75,(.022,.022,.023))]);t.links.new(r0.outputs[0],b.inputs["Base Color"]);r1=rampa(t,f.outputs[0],[(.3,r-.10),(.75,r+.08)]);t.links.new(r1.outputs[0],b.inputs["Roughness"])
    k=rumore(t,420,2,.6,tc);t.links.new(_bump(t,k.outputs[0],.18,.0006),b.inputs["Normal"]);return m
def pelle(n,col=(.030,.027,.025),r=.42):
    m,t,b=nodi(n);tc=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];b.inputs["Base Color"].default_value=(*col,1);b.inputs["Roughness"].default_value=r;v=t.nodes.new("ShaderNodeTexVoronoi");v.inputs["Scale"].default_value=320;t.links.new(tc,v.inputs["Vector"]);t.links.new(_bump(t,v.outputs["Distance"],.30,.0010),b.inputs["Normal"]);return m
def freno(n):
    """disco d'acciaio tornito: righe concentriche (asse Y locale)"""
    m,t,b=nodi(n);tc=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];s=t.nodes.new("ShaderNodeSeparateXYZ");t.links.new(tc,s.inputs[0]);q=_m(t,"SQRT",_m(t,"ADD",_m(t,"MULTIPLY",s.outputs[0],s.outputs[0]),_m(t,"MULTIPLY",s.outputs[2],s.outputs[2])));w=_m(t,"SINE",_m(t,"MULTIPLY",q,2600.))
    cb=t.nodes.new("ShaderNodeCombineXYZ");t.links.new(_m(t,"MULTIPLY",q,700.),cb.inputs[0]);k=rumore(t,1,2,.5,cb.outputs[0]);r0=rampa(t,k.outputs[0],[(.3,(.30,.30,.31)),(.7,(.52,.52,.53))]);t.links.new(r0.outputs[0],b.inputs["Base Color"]);b.inputs["Metallic"].default_value=1;b.inputs["Roughness"].default_value=.26;t.links.new(_bump(t,_m(t,"ADD",w,k.outputs[0]),.12,.0004),b.inputs["Normal"]);return m
def vetro_auto(n,tinta=(.80,.88,.87),scuro=.0,ior=1.52):
    """cristallo: riflesso di Fresnel sopra, dentro si vede; tinta e oscuramento regolabili; non fa ombra piena"""
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();o=t.nodes.new("ShaderNodeOutputMaterial");tr=t.nodes.new("ShaderNodeBsdfTransparent");gl=t.nodes.new("ShaderNodeBsdfGlossy");mx=t.nodes.new("ShaderNodeMixShader");fr=t.nodes.new("ShaderNodeFresnel")
    fr.inputs[0].default_value=ior;gl.inputs["Roughness"].default_value=.004;tr.inputs[0].default_value=(*[c*(1-scuro) for c in tinta],1);k=_m(t,"MULTIPLY",fr.outputs[0],1.6,cl=True)
    t.links.new(k,mx.inputs[0]);t.links.new(tr.outputs[0],mx.inputs[1]);t.links.new(gl.outputs[0],mx.inputs[2]);t.links.new(mx.outputs[0],o.inputs[0]);return m
def plastica_rossa(n,col=(.42,.004,.006)):
    """trasparente rosso dei fanali: si accende con forza(m,x)"""
    m,t,b=nodi(n);b.inputs["Base Color"].default_value=(*col,1);b.inputs["Roughness"].default_value=.06;b.inputs["Coat Weight"].default_value=1;b.inputs["Coat Roughness"].default_value=.01;b.inputs["Emission Color"].default_value=(1,.015,.01,1);b.inputs["Emission Strength"].default_value=0
    tc=t.nodes.new("ShaderNodeTexCoord").outputs["Object"];v=t.nodes.new("ShaderNodeTexVoronoi");v.distance="CHEBYCHEV";v.inputs["Scale"].default_value=130;v.inputs["Randomness"].default_value=0;t.links.new(tc,v.inputs["Vector"]);t.links.new(_bump(t,v.outputs["Distance"],.5,.004),b.inputs["Normal"]);return m
class Tav:
    """tavolozza di un'auto"""
    def __init__(s,n,col,scuro=.25,pel=(.030,.027,.025),cer=(.42,.43,.45)):
        s.n=n;s.ver=vernice_vera(n+"_vernice",col);s.vet=vetro_auto(n+"_vetro",scuro=scuro);s.vetp=vetro_auto(n+"_vetro_post",scuro=min(.9,scuro+.45));s.lam=vetro_auto(n+"_vetro_faro",(1,1,1),.0,1.45);s.cro=cromo(n+"_cromo");s.sat=cromo(n+"_satinato",(.55,.56,.58),.20);s.spe=cromo(n+"_specchio",(.9,.9,.9),.004)
        s.gom=gomma(n+"_gomma");s.pla=plastica(n+"_plastica");s.lus=mat(n+"_nerolucido",(.006,.006,.007),.08,0,1);s.pel=pelle(n+"_pelle",pel);s.int=plastica(n+"_interni",(.022,.021,.021),.6,.6);s.dis=freno(n+"_disco");s.pin=mat(n+"_pinza",(.30,.31,.33),.28,.55,1)
        s.cer=mat(n+"_cerchio",cer,.20,1,.8);s.cers=mat(n+"_cerchio_scuro",(.030,.031,.034),.30,.6,.6);s.ros=plastica_rossa(n+"_rosso");s.ara=mat(n+"_arancio",(.62,.17,.012),.08,0,1);s.bia=mat(n+"_bianco_f",(.62,.63,.65),.10,.4,1);s.buio=mat(n+"_buio",(.002,.002,.002),.9)
        s.anello=emis(n+"_anello",(.84,.92,1),0);s.lente=emis(n+"_lente",(.90,.95,1),0)
# ---------------------------------------------------------------- targa italiana
def targa_it(P,n,txt,pos,rz=0,tilt=0):
    """520x110 mm: fondo bianco riflettente, due fasce blu (I con le stelle, anno e provincia), caratteri in rilievo, cornice nera"""
    E=figlio(vuoto(n,pos,(0,tilt,rz)),P);b=bpy.data.materials.get("tg_bianco") or mat("tg_bianco",(.66,.67,.66),.30,0,.35);bl=bpy.data.materials.get("tg_blu") or mat("tg_blu",(.004,.030,.30),.28,0,.4);ne=bpy.data.materials.get("tg_nero") or mat("tg_nero",(.006,.006,.008),.32);co=bpy.data.materials.get("tg_corn") or plastica("tg_corn",(.010,.010,.011),.45);gi=bpy.data.materials.get("tg_giallo") or mat("tg_giallo",(.75,.52,.02),.4);bi=bpy.data.materials.get("tg_scritta") or mat("tg_scritta",(.75,.76,.77),.4)
    figlio(box(n+"_cor",(-.005,0,0),(.012,.536,.126),co,.003),E);figlio(box(n+"_fondo",(.0025,0,0),(.004,.520,.110),b,.0015),E)
    for s in(-1,1): figlio(box(n+"_fas",(.0048,s*.2385,0),(.0008,.041,.107),bl),E)
    # stelle e I a sinistra di chi guarda (y negativa vista da +X e' a sinistra: x schermo = y)
    for k in range(12): a=k*math.pi/6;q=figlio(cil(n+"_st",(.0054,-.2385+.0125*math.sin(a),.022+.0125*math.cos(a)),.0016,.0006,gi,5),E);q.rotation_euler.y=math.pi/2
    q=figlio(scritta(n+"_I","I",.036,bi,700,est=.0003,sp=1),E);q.location=(.0055,-.2385,-.026)
    q=figlio(scritta(n+"_MB","MB",.022,bi,700,est=.0003,sp=1),E);q.location=(.0055,.2385,-.030);q=figlio(cil(n+"_an",(.0052,.2385,.020),.011,.0006,gi,20),E);q.rotation_euler.y=math.pi/2
    a,c=txt.replace(" ",""),0;L=[a[:2],a[2:5],a[5:]];xs=[-.135,.0,.135]
    for g,x in zip(L,xs): q=figlio(scritta(n+"_c",g,.098,ne,700,est=.0009,bis=.0006,sp=1.02),E);q.location=(.0050,x+.0,-.001);q.scale=(.80,1.0,1)
    for y in(-.165,.165): q=figlio(cil(n+"_vite",(.0052,y,.047),.0035,.0012,ne,12),E);q.rotation_euler.y=math.pi/2
    return E
