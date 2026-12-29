import hashlib,sys,json,runpy,cv2 as cv,numpy as np,itertools
from pathlib import Path
here=Path(__file__).resolve().parent
q=here.parents[2]
cal=json.loads((here.parent/'lane-camera.json').read_text())
geom=runpy.run_path(str(here.parents[1]/'identity/audit-wheel.py'))
series=sys.argv[2] if len(sys.argv)>2 else 'run'
assert series in ('run','fix','edge','shade','photo')
prefix='' if series=='run' else series+'-'
results={}
for seed in (1061,1062,1063):
    root=here/f'{series}{seed}'
    records=json.loads((root/'report.json').read_text())
    pairs={};band=[]
    for part in ('independent','shared'):
        obs={};tiles=[];rings=[]
        for i in range(1,7):
            view=cal[str(i)]
            ref=cv.imread(str(q/f'2026-12-28-paired98/road/final/lane/{i:02}.png'))
            if series=='photo':
                from PIL import Image
                im0=Image.open(here.parent/f'lane/{i:02}.png').convert('RGB').resize((800,600),Image.Resampling.LANCZOS)
                ref=np.asarray(im0)[:,:,::-1]
            file=root/f'{part}-{i:02}.png'
            assert geom['digest'](file)==next(x['sha256']for x in records['outputs'] if x['file']==file.name)
            im=cv.imread(str(file))
            if len(sys.argv)>1:
                a=np.load(Path(sys.argv[1])/f'lane-{i:02}.npz')['alpha']
                if series!='run':
                    old=a.copy()
                    a=cv.morphologyEx(a,cv.MORPH_CLOSE,cv.getStructuringElement(cv.MORPH_ELLIPSE,(13,13)))
                    for h in view['hubs']:
                        mat,gg=geom['wheel_plane'](view,np.array(h),.239)
                        if gg['incidence_cos']<.3 or gg['minor_diameter_px']<16:continue
                        points=geom['project'](mat,geom['RING']*1.09)
                        cv.fillConvexPoly(a,np.rint(points).astype(np.int32),255)
                    if series in ('edge','shade','photo'):
                        dist=cv.distanceTransform((a<=10).astype('uint8'),cv.DIST_L2,5)
                        a=(dist<14).astype('uint8')
                    assert ((old==0)&(a>0)).sum()==records['support'][i-1]['extended']
                assert not np.any(im[a==0]!=ref[a==0])
                if series in ('edge','shade','photo') and part=='shared':
                    original=np.load(Path(sys.argv[1])/f'lane-{i:02}.npz')['alpha']
                    delta=np.abs(im.astype('f')-ref.astype('f'))
                    area=(dist>=5)&(dist<11)
                    band.append(dict(view=i,outer_mae=float(delta[area].mean()),changed_outside_original=int(np.sum((original==0)&(delta.max(-1)>0))),permitted=int((a>0).sum())))

            clip=im[330:587,0:560].copy()
            cv.putText(clip,f'{i:02}   {part}',(9,20),cv.FONT_HERSHEY_SIMPLEX,.5,(225,230,230),1,cv.LINE_AA)
            tiles.append(clip)
            for j,h in enumerate(view['hubs']):
                M,g=geom['wheel_plane'](view,np.array(h),.239)
                if g['incidence_cos']<.30 or g['minor_diameter_px']<16:continue
                x,y=np.rint(g['center_px']).astype(int)
                rings.append(cv.resize(im[y-38:y+38,x-38:x+38],(152,152)))
                obs[j,i]=geom['measurements'](im,M)[0]
        values=[geom['compare'](obs[j,i],obs[k,l])['d_phase'] for (j,i),(k,l) in itertools.combinations(obs,2) if j==k]
        assert len(values)==6
        pairs[part]=dict(median=float(np.median(values)),distances=values)
        if seed==1061:
            cv.imwrite(str(here/(prefix+part+'.jpg')),np.vstack([np.hstack(tiles[i:i+2])for i in (0,2,4)]),[cv.IMWRITE_JPEG_QUALITY,97])
            if part=='independent':stack=[np.hstack(rings)]
            else:cv.imwrite(str(here/(prefix+'compare.jpg')),np.vstack(stack+[np.hstack(rings)]),[cv.IMWRITE_JPEG_QUALITY,97])
    print(seed,[round(pairs[k]['median'],4)for k in pairs])
    if band:pairs['boundary_checks']=band
    results[seed]=pairs
(here/(prefix+'metrics.json')).write_text(json.dumps(results,indent=2)+'\n')
