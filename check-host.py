"""Compare one complete repeat against the last public dual-street baseline."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def check(old, new):
    a,b=[json.loads(p.read_text()) for p in (old/'final.json',new/'report.json')]
    keys=sorted(k for k in set(a)|set(b) if a.get(k)!=b.get(k))
    if set(keys)-{'total_seconds','fit_seconds'}:
        raise ValueError('Different conditions or scores '+str(keys))
    result=dict(seed=b['seed'],changed_fields=keys,mae=float(np.mean([r['masked_mae']for r in b['tests']['inverse']])),
                seconds=b['total_seconds'],accelerator=b['device'],torch=b['torch'],inputs=b['input_hashes'],views=[])
    for street in ('arc','lane'):
        for i in range(1,7):
            name=f'{street}/{i:02}.png'
            p,q=old/'final'/name,new/'final'/name
            delta=np.abs(np.asarray(Image.open(p),dtype='i2')-np.asarray(Image.open(q),dtype='i2'))
            assert delta.shape==(600,800,3)
            result['views'].append(dict(path=name,base=sha(p),repeat=sha(q),changed=int((delta.max(-1)>0).sum()),max=int(delta.max())))
    return result

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('old',type=Path)
    ap.add_argument('new',type=Path)
    args=ap.parse_args()
    print(json.dumps(check(args.old,args.new),indent=2))
