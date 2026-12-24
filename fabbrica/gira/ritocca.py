"""ritocca.py <cartella resa> [riprese…] : ritocchi sui fotogrammi gia' resi, una volta sola (originali in <ripresa>/orig).
nero+auto (tranne arco_basso, dove il riflesso non si vede): toglie il riflesso ovale dell'anello sulla parete di fondo · bianco+auto: ombra a terra piu' leggibile (l'auto non galleggia)."""
import sys,glob,os,shutil,cv2,numpy as np
R=sys.argv[1].rstrip('/')+'/'
def nero(im,D):
    h,w=im.shape[:2];L=cv2.GaussianBlur(im.max(2).astype(np.float32),(0,0),w/700);T=L-cv2.GaussianBlur(L,(0,0),w/45)
    m=cv2.morphologyEx((T>2.2).astype(np.uint8),cv2.MORPH_CLOSE,np.ones((int(w/110)|1,)*2,np.uint8));W=np.zeros((h,w),bool)
    if D is None:return im,0
    q=max(1,h//160);yy,xx=np.mgrid[:h,:w].astype(np.float32);M=np.stack([xx,yy,yy*yy/h,np.ones_like(xx)],-1);t=slice(0,int(h*.22),q);k=np.linalg.lstsq(M[t,::q].reshape(-1,4),D[t,::q].ravel(),rcond=None)[0]
    # solo la parete: tutto quello che sta davanti (auto, pavimento) non si tocca
    W=cv2.erode((D>np.minimum(M@k,D[:h//4].max())-420).astype(np.uint8),np.ones((int(w/130)|1,)*2,np.uint8))>0;m[~W]=0;m[cv2.dilate((L>105).astype(np.uint8),np.ones((int(w/75)|1,)*2,np.uint8))>0]=0;n,E,S,_=cv2.connectedComponentsWithStats(m,8);via=np.zeros((h,w),np.uint8)
    for i in range(1,n):
        x,y,a,b,ar=S[i]
        if y+b>h*.62 or a<w*.02 or ar<w*.02 or a>w*.6 or L[E==i].max()>150:continue
        if ar<a*b*.62:via[E==i]=255
    if not via.any():return im,0
    c,_=cv2.findContours(via,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE);cv2.drawContours(via,c,-1,255,-1);via[~W]=0
    v=cv2.dilate(via,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(int(w/38)|1,)*2));g=(cv2.GaussianBlur(v,(0,0),w/200)*W).astype(np.float32)[...,None]/255;q=216;z=(q,h*q//w)
    p=cv2.inpaint(cv2.resize(im,z,interpolation=cv2.INTER_AREA),(cv2.resize(v,z)>8).astype(np.uint8)*255,4,cv2.INPAINT_TELEA);p=cv2.GaussianBlur(cv2.resize(p,(w,h),interpolation=cv2.INTER_CUBIC),(0,0),w/70)
    p=np.minimum(p,cv2.GaussianBlur(im,(0,0),w/30)+3)
    return np.clip(im*(1-g)+p*g,0,255).astype(np.uint8),1
def bianco(im,D):
    x=im.astype(np.float32)/255;s=x.max(2)-x.min(2);l=x.mean(2);h,w=l.shape
    # solo il pavimento: neutro, chiaro e attaccato al bordo dell'immagine (cerchi, targa e fari restano com'erano)
    n,E,_,_=cv2.connectedComponentsWithStats(((s<.075)&(l>.30)).astype(np.uint8),4);P=np.isin(E,[e for e in np.unique(E[-1]) if e]);col=(s>.25).astype(np.uint8)
    ys,xs=np.where(cv2.erode(col,np.ones((5,5)))>0)
    if not len(ys):return im,0
    x0,x1,y0,y1=xs.min(),xs.max(),ys.min(),ys.max();yy,xx=np.mgrid[:h,:w].astype(np.float32);cx,cy=(x0+x1)/2,y1+.02*h;r=((xx-cx)/((x1-x0)*.75))**2+((yy-cy)/((y1-y0)*.75))**2
    B=cv2.GaussianBlur(cv2.dilate(cv2.resize(l,(w//8,h//8),interpolation=cv2.INTER_AREA),np.ones((15,15))),(0,0),8);B=cv2.resize(B,(w,h));k=cv2.GaussianBlur(P.astype(np.float32),(0,0),w/900)*np.exp(-r*1.3)
    o=l-np.clip(B-l,0,.45)*k*1.5-.055*k;return np.clip(x*(np.clip(o,0,1)/np.maximum(l,1e-3))[...,None]*255,0,255).astype(np.uint8),1
for d in ([R+'pl_'+x for x in sys.argv[2:]] or glob.glob(R+'pl_studio_*_auto_*')):
    F=nero if '_nero_auto' in d and 'arco_basso' not in d else bianco if '_bianco_auto' in d else None
    if not F:continue
    os.makedirs(d+'/orig',exist_ok=True);n=t=0
    for f in sorted(glob.glob(d+'/[0-9]*.jpg')):
        b=d+'/orig/'+os.path.basename(f)
        if os.path.exists(b):continue
        p=d+'/prof/'+os.path.basename(f)[:-3]+'png';D=cv2.imread(p,cv2.IMREAD_UNCHANGED) if os.path.exists(p) else None;im=cv2.imread(f)
        if D is not None:
            D=(D if D.ndim==2 else D[...,0]).astype(np.float32)
            if D.shape!=im.shape[:2]:D=cv2.resize(D,im.shape[1::-1])
        o,c=F(im,D);shutil.copy2(f,b);cv2.imwrite(f+'.t.jpg',o,[1,95]);os.replace(f+'.t.jpg',f);n+=c;t+=1
    if t:print(os.path.basename(d),t,'fotogrammi, corretti',n,flush=True)
