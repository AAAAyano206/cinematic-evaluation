"""Recheck RGB-D evidence without requiring the non-distributable capture."""
from pathlib import Path
from statistics import mean
import json, hashlib

def verify(record):
    fit, test = record['fit'], record['targets']
    fit_ids={x['frame'] for x in fit}
    targets={x['frame'] for x in test}
    legacy=set(record['legacy'])
    if not fit or not test or len(fit_ids)!=len(fit) or len(targets)!=len(test):
        raise ValueError('empty or duplicated cameras')
    if (targets & fit_ids) or ((targets|fit_ids)&legacy):
        raise ValueError('split collision')
    fields=['camera','rgb','depth','confidence']
    if fields!=record['hash_fields']:
        raise ValueError('unknown artifact order')
    for i,key in enumerate(fields):
        a={r['sha256'][i] for r in fit}
        b={r['score_sha256'][i] for r in test}
        if a & b:
            raise ValueError('content overlap in '+key)
    for row in test:
        if row['score_sha256'][0]!=row['camera_sha256']:
            raise ValueError('camera change')
        for field, size in [('sources',record['source_count']),('revised_sources',record['revised_source_count'])]:
            src={s['frame'] for s in row[field]}
            if not src <= fit_ids or len(src)!=size or len(row[field])!=size:
                raise ValueError('source outside training set or duplicate')
        if row['common_score_pixels']<=0:
            raise ValueError('no common pixels')
    return {method:dict(common_mae=mean(x['common_mae_rgb'][method] for x in test),
                        **{key:mean(x['metrics'][method][key] for x in test)
                           for key in ('coverage','depth_consistent','predicted_in_front')})
            for method in ('near','multi','revised')}

if __name__=='__main__':
    root=Path(__file__).parent/'examples'
    data=json.loads((root/'r91.json').read_text())
    if hashlib.sha256((root/'r91.png').read_bytes()).hexdigest()!=data['predicted_depth_png_sha256']:
        raise ValueError('depth sheet changed')
    print(json.dumps(verify(data),indent=2))
