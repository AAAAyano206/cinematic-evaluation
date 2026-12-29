"""Test intermediate observations against triangulation of their two endpoints.
The world box is a coarse filter, not an object mask. Report exclusions too.
"""
import sys,gzip,json,cv2 as cv,numpy as np
from pathlib import Path
cv.setNumThreads(1)
d=Path(sys.argv[1])
rows=json.loads(gzip.decompress((d/'frames.json.gz').read_bytes()))
cap=cv.VideoCapture(str(d/'normal.mp4'))
def frame():
    ok,x=cap.read();assert ok
    return cv.cvtColor(x,cv.COLOR_BGR2GRAY)
def projection(i):
    row=rows[i];f=row['lens']*W/36
    return np.array([[f,0,-W/2],[0,-f,-H/2],[0,0,-1.]])@np.linalg.inv(row['pose'])[:3]
def measure(start,end):
    first=projection(start);last=projection(end);mid=projection((start+end)//2)
    q=cv.goodFeaturesToTrack(ims[start],750,.005,8)
    q=q[(q[:,0,1]>.23*H)&(q[:,0,1]<.78*H)]
    v=q.copy();good=np.ones(len(q),bool);prev=ims[start]
    for i in range(start+4,end+1,4):
        img=ims[i];v,s,e=cv.calcOpticalFlowPyrLK(prev,img,v,None,winSize=(21,21))
        good&=s[:,0]>0
        if i==(start+end)//2:middle=v[:,0,:].copy()
        prev=img
    X=cv.triangulatePoints(first,last,q[:,0].T,v[:,0].T)
    X/=X[3:4]
    box=good&(abs(X[0])<2.49)&(abs(X[1])<1.01)&(X[2]>.06)&(X[2]<1.55)
    pred=mid@X;delta=np.linalg.norm((pred[:2]/pred[2]).T-middle,axis=1)
    return [start,end,len(q),int(good.sum()),int(box.sum())],delta[box]
ims={};parts=[];errors=[]
for i in range(480):
    if i%4:assert cap.grab();continue
    ims[i]=frame();H,W=ims[i].shape
    if i>=48 and (i%24==0 or i==476):
        info,e=measure(i-48,i);errors.extend(e)
        parts.append(info+[round(float(np.median(e)),3),round(float(np.percentile(e,90)),3)])
    ims.pop(i-48,None)
cap.release()
print(json.dumps(dict(width=W,height=H,columns='first last initial tracked in_box p50_px p90_px',windows=parts,
    total=len(errors),percentiles_50_90_95=np.percentile(errors,[50,90,95]).tolist(),
    above_3px=int((np.array(errors)>3).sum())),indent=2))
