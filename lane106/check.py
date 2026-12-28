"""Recalculate all matched wheel distances from pair-level records. No GPU required."""
from pathlib import Path
from statistics import median
import json
p=Path(__file__).resolve().parent
read=lambda file: json.loads(file.read_text())
groups=read(p/'scores.json')
for name,data in groups.items():
    assert [r['view']for r in data['rows']]==[1,2,3,4,5,6]
    assert len(data['pairs'])==6
    assert median([v['d_phase']for v in data['pairs']])==data['summary']['phase']
for i,(before,after) in enumerate(zip(groups['lane']['rows'],groups['retry']['rows']),1):
    assert (before['sha256']!=after['sha256'])==(i in (2,4))
for name in ['','fix-','edge-','shade-','photo-']:
    data=read(p/'field'/(name+'metrics.json'))
    assert set(data)=={'1061','1062','1063'}
    for seed,d in data.items():
        for key in ['independent','shared']:
            assert len(d[key]['distances'])==6
            assert median(d[key]['distances'])==d[key]['median']
        assert d['shared']['median'] < d['independent']['median']
    print(name or 'initial',*[round(median([v[key]['median'] for v in data.values()]),5)for key in ['independent','shared']])
