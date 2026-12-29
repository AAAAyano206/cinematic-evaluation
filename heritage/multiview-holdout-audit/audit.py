"""Check per-view training declarations and recompute paired RGB deltas."""
import json
import math
from pathlib import Path
from statistics import mean
import sys

def review(data):
    report = {}
    for name, group in data['streets'].items():
        universe = set(group['angular_run']['train_indices'])
        rows = group['views']
        if len(universe)<2 or {r['view'] for r in rows} != universe or len(rows) != len(universe):
            raise ValueError(f'{name}: missing or duplicate targets')
        for r in rows:
            run = r['run']
            ids = run['train_indices']
            if set(ids) != universe - {r['view']} or len(ids) != len(universe)-1:
                raise ValueError(f"{name} view {r['view']}: invalid training set")
            if not set(run['logged_train_views']) <= set(ids) or run['exit_code'] != 0:
                raise ValueError('unexpected sample or failed run')
            if run['steps'] * len(universe) != group['angular_run']['steps'] * len(ids):
                raise ValueError('unmatched updates per training view')
            for check in ['angular_vs_plate','omit_vs_plate','omit_vs_angular']:
                bg = r['outside_expanded_box_'+check]
                if bg['checked_pixels'] <= 0 or bg['changed_pixels'] or bg['max_abs_channel_delta']:
                    raise ValueError('background claim fails')
            if not all(math.isfinite(r[k]) and 0 <= r[k] <= 255 for k in ['angular_error','omit_error']):
                raise ValueError('invalid RGB error')
        diff = [r['omit_error']-r['angular_error'] for r in rows]
        report[name] = dict(n=len(rows), worse=sum(x>0 for x in diff),
                            full=mean(r['angular_error'] for r in rows),
                            withheld=mean(r['omit_error'] for r in rows),
                            worst_view=rows[diff.index(max(diff))]['view'], mean_delta=mean(diff))
    if not report:
        raise ValueError('no paired experiments')
    return report

def isolation(targets, sources):
    """All IDs must be in the same capture namespace. Missing stages fail closed."""
    if not targets:
        raise ValueError('empty holdout')
    status = {}
    for stage in ('geometry','color','registration','exposure','reference'):
        ids = sources.get(stage)
        status[stage] = 'unknown' if ids is None else ('overlap' if set(ids)&set(targets) else 'disjoint')
    return status

if __name__ == '__main__':
    src = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent/'examples/r90.json'
    print(json.dumps(review(json.loads(src.read_text())), indent=2))
