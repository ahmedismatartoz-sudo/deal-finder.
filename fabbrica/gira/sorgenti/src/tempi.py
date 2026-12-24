import sys;sys.path.insert(0,sys.argv[1]);from apertura import *
F=Film(108,192,8,blur=True)
def prova(n,t,w,sp,blur=True,neb=True):
    S=F.S;S.render.resolution_x=w;S.render.resolution_y=w*16//9;S.cycles.samples=sp;S.render.use_motion_blur=blur;F.neb=neb;print(n,t,w,sp,"blur",blur,"nebbia",neb,flush=True);F.scatta(t,f"{L}/tmp/tt.jpg")
for a in [("fisso",2.2,108,1),("fisso",2.25,108,1),("fisso",2.3,108,1,False),("fisso",2.3,108,1,False,False),("",2.2,360,16),("",2.2,360,16,False),("",2.2,360,16,True,False),("",9.0,360,16)]: prova(*a)
