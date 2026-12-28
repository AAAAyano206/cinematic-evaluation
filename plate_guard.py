"""Measure camera drift and image-space structure retention. No registration or retouch."""
import hashlib
import numpy as np
import cv2 as cv
from pathlib import Path

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def ncc(x,y):
    x,y=x.astype('f'),y.astype('f')
    x-=x.mean()
    y-=y.mean()
    d=float(np.sqrt((x*x).sum()*(y*y).sum()))
    return None if d<1.e-4 else round(float((x*y).sum()/d),5)

def profile(gray,x,y,rx,ry):
    angles=np.arange(144)[None,:]*(np.pi/72)
    r=np.linspace(.38,.85,12)[:,None]
    f=cv.remap(gray,(x+rx*r*np.cos(angles)).astype('f'),
               (y+ry*r*np.sin(angles)).astype('f'),cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT)
    line=f.astype('f').mean(0)
    fft=np.fft.rfft(line)
    fft[:3]=0
    fft[17:]=0
    return np.fft.irfft(fft,n=144)

def evaluate(a,b,box,rings=(),margin=32):
    if a.ndim!=3 or b.ndim!=3 or a.shape[-1]!=3 or b.shape[-1]!=3:
        raise ValueError('Expected two BGR frames')
    h,w=a.shape[:2]
    if abs(b.shape[1]/b.shape[0]-w/h)>.005:
        raise ValueError('Different aspect ratio')
    if b.shape[:2]!=(h,w):
        b=cv.resize(b,(w,h),interpolation=cv.INTER_AREA)
    x,y,u,v=map(int,box)
    if not (0<=x<u<w and 0<=y<v<h and margin>=0):
        raise ValueError('Invalid inclusive box or margin')
    mask=np.ones((h,w),bool)
    mask[max(y-margin,0):v+margin+1,max(x-margin,0):u+margin+1]=False
    if mask.sum()<100:
        raise ValueError('Insufficient control pixels')
    delta=cv.absdiff(a,b)
    outer=delta[mask]
    ga,gb=[cv.cvtColor(t,cv.COLOR_BGR2GRAY)for t in (a,b)]
    field=cv.goodFeaturesToTrack(ga,700,.012,10,mask=mask.astype('uint8'))
    drift={}
    if field is not None and len(field)>=10:
        forward,s,_=cv.calcOpticalFlowPyrLK(ga,gb,field,None,winSize=(21,21),maxLevel=3)
        back,r,_=cv.calcOpticalFlowPyrLK(gb,ga,forward,None,winSize=(21,21),maxLevel=3)
        ok=(s.ravel()>0)&(r.ravel()>0)&(np.linalg.norm(back-field,axis=2).ravel()<.75)
        d=np.linalg.norm(forward-field,axis=2).ravel()[ok]
        drift={'tracked':int(len(d)),'attempted':int(len(field))}
        if len(d)>=10:
            drift.update(median_px=round(float(np.median(d)),4),p90_px=round(float(np.percentile(d,90)),4))
    inner=np.s_[y:v+1,x:u+1]
    wheels=[]
    for ring in rings:
        curves=[profile(im,*ring) for im in (ga,gb)]
        wheels.append({'center':ring[:2],'correlation':ncc(*curves),
                       'rms_ratio':None if curves[0].std()<.1 else round(float(curves[1].std()/curves[0].std()),4)})
    return dict(outside_pixels=int(len(outer)),outside_changed=int((outer.max(axis=1)>0).sum()),
                outside_mae=round(float(outer.mean()),5),outside_gt16=round(float((outer.max(axis=1)>16).mean()),6),
                background_flow=drift,box_mae=round(float(delta[inner].mean()),4),wheel_profiles=wheels)
