"""Conservative diagnostic. A physical pass alone cannot admit the shot."""
import sys, math, json
from pathlib import Path

def verdict(root):
    def read(p):
        return json.loads((root/p).read_text())
    rows=[read(f'{n}/solve.json') for n in ('spring','double','quad')]
    playback=read('replay.json')
    hold=list(map(json.loads,(root/'transfer.jsonl').read_text().splitlines()))
    steer=[d for d in hold if d['gain']!=rows[0]['gain']]
    def angle(d):
        return math.degrees(math.acos(math.cos(math.radians(d['end']))*math.cos(math.radians(d['pitch']))))
    def inverted(d):
        return angle(d)>=175 and abs(d['end']+180)<5 and None not in d['events']
    def residual(name):
        data=read(f'{name}/tread.json')['wheels']
        return max((w['barrier_worst_penetration']['depth_m'] for w in data.values() if w['barrier_inside_point_samples']),default=0)
    ends=[d['end'] for d in rows]
    labels=['spring','double','quad']
    off=[d for d in hold if d['trip']==0]
    tests={
        'all_rates_inverted':all(map(inverted,rows)),
        'end_roll_spread_below_5_degrees':max(ends)-min(ends)<5,
        'final_roof_contact_over_18m':all(playback[k]['full_m']>=18 for k in labels),
        'unchanged_door':all(d['set_change']==0 for d in rows),
        'roof_load_precedes_set':all(d['roof_start'] is not None and d['roof_start']>=d['events'][2] for d in rows),
        'without_curb_no_roll':len(off)==1 and abs(off[0]['end'])<10 and off[0]['events'][1:]==[None,None],
        'steering_holdouts_inverted':len(steer)==4 and all(map(inverted,steer)),
        'steering_holdouts_slide':len(steer)==4 and all(d['slide']>=18 for d in steer),
        'projections_clear':all(d['margin']>.1 for d in rows+steer),
        'rubber_inside_tolerance':all(residual(n)<=.001 for n in labels),
        'all_motion_replayed':all(playback[n]['identical'] for n in labels),
        'initial_contact_visual_geometry':read('spring/clearance.json')['initial_side_load']['overlap_frame_count']==0,
    }
    return dict(tests=tests,failed=[k for k,v in tests.items() if not v],
                end_spread_deg=max(ends)-min(ends),tilt_deg=list(map(angle,rows)),
                residual_mm=[residual(n)*1000 for n in labels],
                decision='reject' if not all(tests.values()) else 'independent_review_required',
                grants_release=False)
if __name__=='__main__':
    print(json.dumps(verdict(Path(sys.argv[1])),indent=2))
