"""Independent hard-failure checks for a four-second shot. Never grants release."""
import json
import sys
from pathlib import Path
from math import isfinite


def verdict(replays, nominal, alternate, contact, blind_pass):
    reasons = []
    target = nominal['scale']
    def inverted(d):
        return (isfinite(d['tilt']) and d['tilt']>=175 and d['slide_m']>=18
                and d['margin']>.1 and abs(d['end_deg']+180)<5 and None not in d['events'])
    locked = [r for r in replays if r["gain"]==nominal["gain"] and r["curb"]]
    gains = [r for r in replays if r['gain']!=nominal['gain'] and r['curb']]
    off = [r for r in replays if not r['curb']]
    if (sorted(r['substeps'] for r in locked)!=[8,16] or not all(inverted(r) for r in locked)
            or max([abs(nominal['end_deg']-r['end_deg']) for r in locked],default=999)>5):
        reasons.append('integration_not_stable')
    if len(set(r['gain'] for r in gains))<4 or not all(inverted(r) for r in gains):
        reasons.append('steering_regression')
    if len(off)!=1 or abs(off[0]['end_deg'])>10 or any(off[0]['events'][1:]):
        reasons.append('curb_counterfactual_failed')
    if any(r['scale']!=target or r['speed']!=nominal['speed'] for r in replays):
        reasons.append('configuration_changed')
    all_alt=[r for r in alternate if r['scale']==target and r['coupled'] is True]
    if (sorted(r['substeps'] for r in all_alt)!=[4,8,16] or not all(inverted(r) for r in all_alt)):
        reasons.append('corrected_carrier_not_qualified')
    if any(d['barrier_inside_point_samples'] and d['barrier_worst_penetration']['depth_m']>.001
           for d in contact['wheels'].values()):
        reasons.append('tread_penetration_over_1mm')
    if blind_pass is not True:
        reasons.append('visual_veto')
    return {'decision':'reject' if reasons else 'independent_review_required',
            'reasons':reasons,'score_grants_release':False,
            'held_out_inverted':sum(map(inverted,gains)),'held_out_count':len(gains),
            'higher_rates_inverted':sum(map(inverted,locked)),'higher_rates_count':len(locked)}

if __name__ == '__main__':
    folder=Path(sys.argv[1])
    def read(file):
        path=folder/file
        if path.suffix=='.jsonl':
            return list(map(json.loads,path.read_text().splitlines()))
        return json.loads(path.read_text())
    print(json.dumps(verdict(read('holdout.jsonl'), read('six/solve.json'),
        read('coupled.jsonl'),read('six/clearance.json'),read('review.json')['blind_pass']),indent=2))
