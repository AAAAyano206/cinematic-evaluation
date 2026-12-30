"""Verify paired projections against ordered H.264 packet hashes and timestamps."""
from pathlib import Path
import subprocess,json,hashlib,sys
from fractions import Fraction as F
d=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p,factor):
    q=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_packets','-show_data_hash','sha256','-show_entries','packet=pts,duration,data_hash:stream=width,height,time_base,avg_frame_rate,codec_type,duration','-of','json',str(p)]))
    s,=q['streams']
    assert s['codec_type']=='video' and F(s['duration'])==factor*4
    clock=F(s['time_base'])
    packets=sorted(q['packets'],key=lambda x:x['pts'])
    fps=len(packets)//4
    assert fps in (24,30,120) and len(packets)==fps*4
    assert all(x['pts']*clock==F(i*factor,fps) and x['duration']*clock==F(factor,fps) for i,x in enumerate(packets))
    return [s['width'],s['height'],fps],[x['data_hash'] for x in packets]
results={}
for f in sorted(d.glob('*/normal.mp4')):
    a=f.parent
    b=a/'slow.mp4'
    A=read(f,1);B=read(b,5)
    assert A==B,a
    results[a.name]=dict(width=A[0][0],height=A[0][1],fps=A[0][2],count=len(A[1]),normal=sha(f),slow=sha(b),packet_match=True)
    if (a/'render.json').exists():
        r=json.loads((a/'render.json').read_text())
        assert r['trajectory']==sha({'steer':d/'solver/steer-1968-x1/motion.npz','top':d/'solver/top1/motion.npz','road':d/'solver/road1/motion.npz','both':d/'solver/both1/motion.npz','matched':d/'solver/matched1/motion.npz','hazard':d/'solver/nearestsoft1/motion.npz','near':d/'solver/nearestsoft1/motion.npz','hull':d/'solver/hull1/motion.npz','dense':d/'solver/dense1/motion.npz',
             'bound':d/'solver/anchorbase1/motion.npz','exact':d/'solver/anchor1/motion.npz','rigid':d/'solver/contact1/motion.npz','carry':d/'solver/test4/motion.npz','plate':d/'solver/test4/motion.npz','brake32':d/'solver/new/motion.npz','hard32':d/'rejected.npz'}.get(a.name,d.parent/'2026-12-29-coupled/cushion/motion.npz'))
        assert len(r['hashes'])==480
        results[a.name].update(seconds=r['seconds'],camera=r['camera'])
print(len(results))
(d/'pairs.json').write_text(json.dumps(results,indent=2)+'\n')
