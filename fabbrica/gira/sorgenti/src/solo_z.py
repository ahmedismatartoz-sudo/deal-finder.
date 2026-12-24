"""solo_z.py src modulo Classe larghezza t nome vicino lontano: solo la profondita' di un fondale gia' fatto"""
import sys;sys.path.insert(0,sys.argv[1]);import importlib;from fondo import *
_,_,mod,c,w,t,n,a,b=sys.argv;os.makedirs(L+"/fondi",exist_ok=True);F=getattr(importlib.import_module(mod),c)(int(w),int(w)*16//9,8,blur=False);F.muovi(float(t));F.luci(float(t));profondita(F.S,f"{L}/fondi/{n}_z.png",float(a),float(b));print("Z",n,"fov",round(math.degrees(2*math.atan(18/F.cam.data.lens)),1))
