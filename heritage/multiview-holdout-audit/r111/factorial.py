"""Combine disjoint render domains and audit a full paired 2 x 2 against R106f."""
from pathlib import Path
from itertools import combinations
import hashlib,json,sys,runpy,time,random
import numpy as np
import cv2 as cv

def read(f):
    im=cv.imread(str(f))
    assert im.shape==(600,800,3), f
    return im

def changed(im,ref):
    return np.any(im!=ref,axis=-1)

def compose(base,wheel,optics):
    # Renders use the same background. Never let an ambiguous write pass.
    w,o=changed(wheel,base),changed(optics,base)
    if (w&o).any():
        raise ValueError('Two different operators touch the same background pixel')
    merged=(wheel.astype('int16')+optics-base).astype('uint8')
    assert np.array_equal(merged[w],wheel[w]) and np.array_equal(merged[o],optics[o])
    assert np.array_equal(changed(merged,base),w|o)
    return merged,[int(x.sum()) for x in [w,o,w&o,w|o]]

def audit(t,blind,seed,first=False):
    root=t.parent; prev=root.parent/'2026-12-28-anchor101'
    kernel=runpy.run_path(str(prev/'identity/audit-wheel.py'))
    cam=json.loads((prev/'check/lane-camera.json').read_text())
    dirs=[prev/'check/field/photo1061',root/('wheel/failures/first-pass' if first else 'wheel/final'),root/'optics/final',t/'final']
    if first:
        t=blind
        dirs[-1]=t/'final'
    groups=['reference','wheel','optics','joint']
    samples={g:{} for g in groups}
    rows=[]; mont=[]; deck=[]; cv.setNumThreads(1)
    dirs[3].mkdir(exist_ok=True,parents=True)
    blind.mkdir(parents=True,exist_ok=True)
    rng=random.Random(seed)
    start=time.monotonic()
    for i in range(1,7):
        name=f'{i:02}.png'
        files=[d/('shared-'+name if k==0 else name) for k,d in enumerate(dirs)]
        images=list(map(read,files[:3]))
        out,counts=compose(*images)
        assert cv.imwrite(str(files[3]),out)
        images.append(out)
        rec={'angle':i,'pixels_W_O_overlap_union':counts,'sha256':[hashlib.sha256(f.read_bytes()).hexdigest() for f in files]}
        rows.append(rec)
        c=cam[str(i)]
        for wi,h in enumerate(c['hubs']):
            mat,geo=kernel['wheel_plane'](c,np.array(h),.239)
            if geo['incidence_cos']<.30 or geo['minor_diameter_px']<16: continue
            for g,im in zip(groups,images):
                samples[g][wi,i]=kernel['measurements'](im,mat)[0]
        mont.append(out[336:584,0:552])
        order=list(range(4));rng.shuffle(order)
        deck.append([groups[k]for k in order])
        assert cv.imwrite(str(blind/name),np.vstack([images[k][336:584,:552] for k in order]))
    distances={}
    for g,obs in samples.items():
        pairs=[dict(wheel=w,views=[i,j],distance=kernel['compare'](obs[w,i],obs[v,j])['d_phase']) for (w,i),(v,j) in combinations(obs,2) if w==v]
        assert len(pairs)==6
        distances[g]=dict(pairs=pairs,median=float(np.median([pair['distance'] for pair in pairs])))
    assert distances['wheel']==distances['joint'] and distances['reference']==distances['optics']
    cv.imwrite(str(t/'six.png'),np.vstack([np.hstack(mont[i:i+2]) for i in [0,2,4]]))
    (blind/'key.json').write_text(json.dumps(dict(seed=seed,deck=deck),indent=2)+'\n')
    (t/'results.json').write_text(json.dumps(dict(views=rows,series=groups,phase=distances,elapsed=time.monotonic()-start),indent=2)+'\n')
if __name__=='__main__':
    audit(Path(__file__).resolve().parent,Path(sys.argv[1]),int(sys.argv[2]),sys.argv[3:]==["first"])
