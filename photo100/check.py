"""Validate six-view pairings and recompute weighted background and wheel summaries."""
import json, statistics as stats
from pathlib import Path
base = Path(__file__).resolve().parent
groups = {}
for name in ('R95', 'R100', 'retry'):
    data = json.loads((base / (name + '.json')).read_text())
    views = data['views']
    assert [v['view'] for v in views] == list(range(1, 7))
    assert len(set(v['sha256'] for v in views)) == 6
    assert [len(v['wheel_profiles']) for v in views] == [0,2,2,2,0,2]
    groups[name] = views
    drift = stats.median(v['background_flow']['median_px'] for v in views)
    wheel = stats.median(w['correlation'] for v in views for w in v['wheel_profiles'])
    outer = sum(v['outside_gt16']*v['outside_pixels'] for v in views)/sum(v['outside_pixels'] for v in views)
    assert (drift, wheel, outer) == (data['median_drift_px'], data['wheel_median'], data['outside_gt16'])
    print(name, f'{drift:.4f} px, {wheel:.4f}, {100*outer:.2f}%')
for old, first, again in zip(*groups.values()):
    assert old['reference'] == first['reference'] == again['reference']
    assert (first['sha256'] != again['sha256']) == (first['view'] in (2, 6))
