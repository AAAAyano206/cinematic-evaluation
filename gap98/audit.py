"""Offline check of angular gaps, paired sources and equal-view aggregation."""
from pathlib import Path
import json,statistics,sys
def summarize(folder):
    rows={}
    for path in sorted(Path(folder).glob('*/v*/result.json')):
        item=json.loads(path.read_text())
        for frame in item['views']:
            key=frame['index'],frame['gap']
            source=frame['source']
            if frame['index'] not in item['test'] or len(set(source))!=14 or set(source)&set(item['test']):
                raise ValueError('bad camera set')
            if len(frame['degrees'])!=14 or not all(frame['gap']<=x<=180 for x in frame['degrees']):
                raise ValueError('angle violation')
            old=rows.setdefault(key,dict(src=source,scores={}))
            if old['src']!=source or set(frame['scores'])&set(old['scores']):
                raise ValueError('unpaired or repeated')
            for name,metrics in frame['scores'].items():
                old['scores'][name]=dict(mae=metrics['masked_mae'],gradient=metrics['gradient'],coverage=frame['support'])
    if set(rows)!={(i,g)for i in [1,40,34,74,24,14] for g in [0,12,25]}:
        raise ValueError('incomplete grid')
    out=[]
    for gap in [0,12,25]:
        for name in ['soft','robust','plane','broad']:
            data=[v['scores'][name] for k,v in rows.items() if k[1]==gap]
            out.append(dict(gap=gap,method=name,**{k:statistics.mean(r[k] for r in data)for k in data[0]}))
    return out
if __name__=='__main__':print(json.dumps(summarize(sys.argv[1]),indent=2))
