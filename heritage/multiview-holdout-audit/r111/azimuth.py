"""Inspect angular repeatability on the six visible left wheels without assuming camera poses."""
import sys,itertools,json,runpy
from pathlib import Path
import cv2 as cv
import numpy as np
d=Path(__file__).resolve().parent
s=d.parent/'stage'
kernel=runpy.run_path(str(d.parents[1]/'2026-12-28-anchor101/identity/audit-wheel.py'))
info=json.loads((s/'measurements.json').read_text())['f']['rows']
xy=json.loads((s/'observed.json').read_text())['f']
# Approximate visible rim semi-axes read on the full-size F views. No reprojection adjustment.
ab={2:[[60,76],[40,61]],3:[[68,68],[68,68]],4:[[39,56],[53,72]],6:[[77,73],[76,74]]}
retake='g' in sys.argv
if retake:xy['4']=[[314,711],[806,752]]
def calc(view,w):
    x,y=xy[str(view)][w];a,b=ab[view][w]
    M=np.array([[a,0,x],[0,b,y],[0,0,1]],float)
    img=cv.imread(str(d/'g04.png' if retake and view==4 else s/'take'/info[view-1]['file']))
    c,near,contrast,_=kernel['measurements'](img,M)
    power=(abs(c)**2).sum(0)
    return c,near,{'hub':[x,y],'radius':[a,b],'contrast':contrast,'top3':[(int(i),round(float(power[i]),3))for i in np.argsort(-power)[:3]]}
summary=[]
for w in (0,1):
    by={i:calc(i,w)for i in ab}
    samples=[]
    for a,b in itertools.combinations((2,3,4),2):
        v=kernel['compare'](by[a][0],by[b][0])
        variants=[kernel['compare'](p,q)['d_phase']for p,q in itertools.product([by[a][0]]+by[a][1],[by[b][0]]+by[b][1])]
        samples.append(dict(pair=[a,b],**v,range=[min(variants),max(variants)]))
    summary.append(dict(wheel=w,views={i:by[i][2]for i in by},pairs=samples))
    print(w,[v['top3'][0]for v in summary[-1]['views'].values()],[round(z['d_phase'],3)for z in samples])
(d/('azimuth-g.json'if retake else 'azimuth.json')).write_text(json.dumps(summary,indent=2)+'\n')
