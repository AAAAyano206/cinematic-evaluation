"""Compare decoded angles across the delivered views before reading prediction angles."""
from pathlib import Path
import numpy as np,cv2 as cv,json
cv.setNumThreads(1)
d=Path(__file__).resolve().parents[1]/'p3-6'
def sample(stem):
 cap=cv.VideoCapture(str(d/(stem+'.mp4')))
 frames=json.loads((d/(stem+'.json')).read_text())['frames']
 a=np.arange(720)*np.pi/360
 uv=np.stack([np.cos(a),np.sin(a)])[:,None,:]*np.linspace(.23,.70,12)[:,None]
 base=[];rows=[]
 for i,p in enumerate(frames):
    ok,img=cap.read();assert ok
    g=cv.cvtColor(img,cv.COLOR_BGR2GRAY)
    pair=[]
    for j,w in enumerate(p['wheels']):
        x,y=np.einsum('ij,jkl->ikl',w['axes'],uv)
        u,v=w['hub'];z=cv.remap(g,np.float32(x+u),np.float32(y+v),1).astype(float)
        z-=z.mean(1)[:,None];ft=np.fft.rfft(z)
        if not i:base.append(ft)
        curve=np.fft.irfft((base[j]*ft.conj()).sum(0),n=len(a))
        k=curve.argmax();h,m,l=curve[k-1],curve[k],curve[(k+1)%len(a)]
        pair.append((k+.5*(h-l)/(h-2*m+l+1e-7))*.5)
    rows.append(pair)
 assert len(rows)==480
 cap.release()
 return np.unwrap(rows,axis=0,period=360),np.array([[p[k]for k in ('time','X','Y','yaw','beta','steer','brake')]for p in frames])
views=['normal','takes/wing','takes/pace','takes/detail','takes/detailf']
angles,states=zip(*(sample(v)for v in views))
assert np.ptp(states,axis=0).max()==0
diffs=[np.ptp([a[:,j]for a in angles if a.shape[1]>j],axis=0) for j in [0,1]]
res=dict(views=views,matched_states=480,source='projected ROI per wheel, decoded intensity vs own first frame',front_views=5,rear_views=3,max_spread_deg=[float(d.max())for d in diffs],p95_spread_deg=[float(np.percentile(d,95)) for d in diffs],worst_frame=[int(d.argmax())for d in diffs])
print(res);(d/'cross.json').write_text(json.dumps(res,indent=2)+'\n')
assert max(res['max_spread_deg'])<1
