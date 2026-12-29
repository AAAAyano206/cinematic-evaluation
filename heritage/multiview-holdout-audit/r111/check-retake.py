"""Render a contact sheet and remeasure the two oblique cameras against the side view."""
import cv2 as cv,numpy as np,json,hashlib
from pathlib import Path
d=Path(__file__).resolve().parent;s=d.parent/'stage'
rows=json.loads((s/'measurements.json').read_text())['f']['rows']
views=json.loads((s/'plates/geometry.json').read_text())['views']
P={v['index']:np.array(v['K'])@np.array(v['transform'])[:3]for v in views}
q=json.loads((s/'observed.json').read_text())['f']
q['4']=[[314,711],[806,752]]
p={int(i):np.array(v,dtype=float)*.75 for i,v in q.items()}
z=P[3]@cv.triangulatePoints(P[2],P[4],p[2].T.copy(),p[4].T.copy())
errors=np.linalg.norm((z[:2]/z[2]).T-p[3],axis=1)
tiles=[]; hashes={}
for r in rows:
    f=d/'g04.png' if r['i']==4 else s/'take'/r['file']
    hashes[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
    im=cv.imread(str(f)); assert im.shape==(1024,1536,3)
    tiles.append(cv.resize(im,(660,440),interpolation=cv.INTER_AREA))
cv.imwrite(str(d/'airfield.jpg'),np.vstack([np.hstack(tiles[i:i+2])for i in [0,2,4]]),[cv.IMWRITE_JPEG_QUALITY,97])
(d/'retake-check.json').write_text(json.dumps(dict(images=hashes,points=q,error=errors.tolist()),indent=2)+'\n')
print(errors)
