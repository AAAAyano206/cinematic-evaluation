"""Decode paired shots, register the same 0.86 x 0.63 m nose region by projected front wheel.
No event, dent or compression log used for the pixel difference."""
import numpy as np,cv2 as cv,json,sys
from pathlib import Path
cv.setNumThreads(1)
d=Path(sys.argv[1])
def read(tag):
 cap=cv.VideoCapture(str(d/(tag+'.mp4')),cv.CAP_FFMPEG,[cv.CAP_PROP_N_THREADS,1])
 raw=json.loads((d/(tag+'.json')).read_text())['frames']
 yy,xx=np.mgrid[-54:9,-107:-21]
 imgs=[]
 for k in range(480):
    ok,img=cap.read();assert ok
    pos=raw[k]['b']['wheels'][0];x,y=pos['hub']
    scale=np.hypot(*pos['axes'][1])/.335/100
    crop=cv.remap(img,np.float32(x+scale*xx),np.float32(y+scale*yy),cv.INTER_LINEAR)
    imgs.append(crop)
 cap.release()
 return np.array(imgs)
def compare(a,b):
 diff=np.abs(a.astype('int16')-b)
 changed=(diff.max(axis=3)>27).mean(axis=(1,2))
 return {k:round(float(np.median(changed[l:h])),5) for k,l,h in [('before',135,200),('loaded',207,213),('early',224,246),('middle',300,330),('late',425,475)]}
out={}
for ref,tags in [('replay',['set','undo','drift']),('bare',['hero','load']),('nearbase',['evade','miss'])]:
 a=read(ref)
 for t in tags:out[t+' vs '+ref]=compare(a,read(t))
print(out)
Path(sys.argv[2]).write_text(json.dumps(out,indent=2)+'\n')
