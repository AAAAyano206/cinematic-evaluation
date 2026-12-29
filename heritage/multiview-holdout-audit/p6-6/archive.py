"""Validate actual archived MP4/metadata bindings and all 120 Hz chassis poses."""
import json,hashlib,gzip,math,subprocess,sys,tempfile
from pathlib import Path
import numpy as np
R=Path(__file__).resolve().parents[1]
P=R.parent/'2026-12-28-crush'
def source(m):
    s,e=m['stage'],m['engine']
    if s in [16,17]:return 'side-first' if e=='camera.py' else 'side'
    if s in [18,19]:return 'load-first' if e in ['camera.py','panel.py'] else 'load'
    return {20:'search',21:'impact',22:'impact',11:'../2026-12-28-crush/contact',15:'../2026-12-28-crush/strike',4:'../2026-12-28-tandem/motion'}[s]
def pose(m,frames):
    errors=[];d=R/source(m)
    for label in 'ab':
        raw=np.loadtxt(d/(str(m['stage'])+label+'.csv'),delimiter=',',skiprows=1)[0:4800:10]
        xyz=np.array([[q[label][key]for key in ['X','Y','yaw']]for q in frames])
        target=raw[:,1:4].copy()
        target[:,:2]+=.168*np.column_stack([np.cos(target[:,2]),np.sin(target[:,2])])
        errors.append(float(abs(xyz-target).max()))
    assert max(errors)<1.e-6,(m['name'],errors)
    return errors
def main():
    index={};media=json.loads((R/'media.json').read_text())
    assert set(media)=={str(f.relative_to(R))for f in R.rglob('*.mp4')}
    with tempfile.TemporaryDirectory() as out:
        for p in sorted(R.glob('p6-*/all.json')):
            for j,m in enumerate(json.loads(p.read_text())):
                name=m['name'];assert name not in index
                key='takes/'+name if j else 'normal'
                stem=p.parent/key
                video=stem.with_suffix('.mp4');path=str(video.relative_to(R))
                assert media[path]['hash']==m['sha256']==hashlib.sha256(video.read_bytes()).hexdigest()
                data=gzip.decompress(stem.with_suffix('.json.gz').read_bytes())
                state=json.loads(data);frames=state['frames']
                assert len(frames)==480 and all(abs(q['time']-i/120.)<1.e-9 for i,q in enumerate(frames))
                index[name]=dict(path=path,solver=source(m),group=m['stage'],max_error=pose(m,frames))
                (Path(out)/(name+'.json')).write_bytes(data)
        audit=json.loads(subprocess.check_output([sys.executable,'-B',R/'audit/audit.py','--runtime',out]))
        ref=json.loads((R/'audit/summary.json').read_text())
        assert audit==ref,'numeric audit changed'
    print(len(index),'samples,',len(media),'files, all poses match. Independent audit reproduced.')
    (R/'engine/archive.json').write_text(json.dumps(index,indent=2)+'\n')
if __name__=='__main__':main()
