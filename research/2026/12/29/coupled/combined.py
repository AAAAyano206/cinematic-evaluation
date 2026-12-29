"""A motion-only pass can never override a solid intrusion at any measured rate."""
import sys,runpy,numpy as np,json,hashlib
from pathlib import Path
sys.dont_write_bytecode=True
import check
root=Path(__file__).resolve().parents[1]
audit=runpy.run_path(str(root.parent/'2026-12-29-register/rim/audit.py'))['audit']
def case(path):
 p=path/'motion.npz'
 a=json.loads((path/'solve.json').read_text())
 with np.load(p,allow_pickle=False) as q:
  v=audit(q['teacher'],q['mounts'],q['mounts_b'],wheel_count=4)
 bad=[]
 for car,c in v['cars'].items():
  for k,w in c['wheels'].items():
   for surface,key,fkey in [('curb','curb_intrusion_frames','minimum_curb_radial_margin'),('road','road_penetration_frames','minimum_road_gap')]:
    if w[key]:bad.append(dict(car=car,wheel=k,surface=surface,frames=w[key],worst=w[fkey]))
 return dict(hz=a['hz'],sha256=hashlib.sha256(p.read_bytes()).hexdigest(),solid_intrusion=bad,
             substep_plane_overlap_m=a['metrics']['mechanical_audit']['rim_curb_plane_overlap_m'],
             cross_vehicle_candidates_only=v['cross_rim_sphere_candidate_frames'])
def gate(name):
 paths=[root/(name+s) for s in ('','x2','x4')]
 result=check.compare([check.load(p) for p in paths])
 evidence=[case(p) for p in paths]
 failed=list(result['failed'])
 for a in evidence:
  if a['solid_intrusion']:failed.append(str(a['hz'])+'.solid_intersection')
 return dict(phase='P1',grants_release=False,failed=failed,action='reject' if failed else 'further_geometry_and_visual_review',measurements=evidence)
if __name__=='__main__':
 print(json.dumps({k:gate(k) for k in sys.argv[1:]},indent=1,allow_nan=False))
