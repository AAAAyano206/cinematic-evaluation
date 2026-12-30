"""Diagnostic feedback only. No physical event is inferred from a pixel difference."""
import json,sys
from pathlib import Path
import cv2 as cv
import numpy as np
cv.setNumThreads(1)
d=Path(__file__).resolve().parent
def compare(left,right):
    streams=[cv.VideoCapture(str(d/s/'source.mp4')) for s in (left,right)]
    mae=[]
    for i in range(96):
        x,y=[c.read()[1] for c in streams]
        assert x is not None and y is not None and x.shape==y.shape
        mae.append(round(float(cv.absdiff(x,y).mean()),5))
    for c in streams:c.release()
    return {'pair':[left,right],'pre_contact_0_19':float(np.mean(mae[:20])),
            'trip_35_45':float(np.mean(mae[35:46])),'roof_69_85':float(np.mean(mae[69:86])),
            'peak_frame':int(np.argmax(mae)),'absolute_difference_8bit':mae}
def audit():
    jobs={n:json.loads((d/n/'job.json').read_text()) for n in ['plain','onset','late']}
    assert len({j['steps'][0]['noise'] for j in jobs.values()})==1
    for n,j in jobs.items():
        changed=[s['step'] for s in j['steps'][1:-1] if s['changed']>0]
        assert changed==([] if n=='plain' else list(range(6,13)))
        assert not any(s.get('other_changed',0) for s in j['steps'])
    pairs=[compare('plain',x) for x in ('onset','late')]+[compare('onset','late')]
    # A single pre-intervention decoded change already refutes exact prefix invariance.
    leaks=[s['pair'] for s in pairs if max(s['absolute_difference_8bit'][:60])>0]
    return dict(comparisons=pairs,changed_prefix=leaks,
                recommendation='inspect native decoded prefix before compression' if leaks else 'check roof visibility independently',
                promote=False,reason='Independent visual review and geometry still required')
if __name__=='__main__':
    (d/'feedback.json').write_text(json.dumps(audit(),indent=2)+'\n')
