import sys;sys.path.insert(0,sys.argv[1]);from apertura import *
w,sp=int(sys.argv[2]),int(sys.argv[3]);F=Film(w,w*16//9,sp,blur='b' in sys.argv[6:],neb='nn' not in sys.argv[6:])
for t in sys.argv[4].split(","): F.scatta(float(t),f"{L}/{sys.argv[5]}{t}.jpg")
