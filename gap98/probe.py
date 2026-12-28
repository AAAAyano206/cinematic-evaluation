"""Isolate dependence on neighbouring cameras in the source texture pool.

The original Gaussian shell is frozen and may have used excluded neighbours.
This is a colour-source intervention, not a fresh scene split.
"""
import sys,os,time,json,hashlib
from pathlib import Path
sys.path.insert(1,'code')
from base import *
from surface import source,corrected

def allowed(degrees,gap,train,test):
    if set(train)&set(test) or not np.isfinite(degrees).all():
        raise ValueError('train/test mix or invalid angles')
    choose=np.flatnonzero(degrees>=gap)
    if len(choose)<14:raise ValueError('insufficient angular support')
    return choose

@t.no_grad()
def run(fold,root):
    t.set_num_threads(1);cv.setNumThreads(1);t.manual_seed(9801)
    start=time.monotonic()
    root.mkdir(parents=True,exist_ok=True)
    l=np.load(ROOT/'cache/pts.npz')
    i=int(l['test'][fold]);ids=l['train']
    xyz,op,g,c=scene(CAR,ROOT/'out/arc')
    labels=F.one_hot(t.load('out/data.pt',weights_only=True,map_location='cpu')[-1].cuda(),6).float()
    v=gpu(np.linalg.inv(l['pose'][i]));k=gpu(l['K'][i])
    poses=gpu(np.linalg.inv(l['pose']));delta=gpu(np.load(CAR/'model.npz')['correction'])
    vs=t.stack([corrected(poses[j],delta[j]) for j in ids])
    origins=-(vs[:,:3,3,None]*vs[:,:3,:3]).sum(1)
    ctr=gpu([0,.75,0]);eye=-v[:3,3]@v[:3,:3]
    angle=t.rad2deg(t.acos((unit(origins-ctr)*unit((eye-ctr)[None])).sum(-1).clamp(-1,1))).cpu().numpy()
    buf=buffers(c,v,k,640,480,labels)
    raw,m,z,parts=buf
    dz=smooth_depth(z,m,parts)
    y,x=t.where(m[...,0]>.1)
    shots=[]
    for gap in (0,12,25):
        pick=allowed(angle,gap,ids,l['test'])
        choose=pick[np.argsort(angle[pick])[:14]]
        src=ids[choose]
        os.chdir(ROOT)
        try: bundle=(src,source(CAR,l,c,src))
        finally: os.chdir(HOME)
        images={p:t.zeros_like(raw) for p in ('soft','robust')}
        support=t.zeros_like(z,dtype=t.bool)
        for a,b in zip(y.split(8192),x.split(8192)):
            feat,col,cost,valid,_=sample(bundle,v,k,(raw,m,dz,parts),(a,b))
            # Fixed fallback: no spherical harmonic colour in unsupported pixels.
            base=t.full_like(col[:,0],.18)
            band=parts[a,b].argmax(-1)
            logits=-cost*gpu([6,12,16,16,10,13])[band,None]-feat[...,15].abs()*3
            def fuse(weights):
                return (col*weights.masked_fill(~valid,-1e6).softmax(-1)[...,None]).sum(1)
            soft=fuse(logits)
            delta=(col-soft[:,None]).abs().mean(-1)
            robust=fuse(logits-(delta/.075).square().log1p())
            support[a,b]=valid.any(1)
            for name,field in [('soft',soft),('robust',robust)]:
                images[name][a,b]=t.where(support[a,b,None],field,base)*m[a,b]
        # Keep all image creation above independent of the reference.
        rec=dict(gap=gap,index=i,source=src.tolist(),degrees=angle[choose].tolist(),
                 support=float(support[y,x].float().mean()),scores={})
        for name,im in images.items():
            savepng(root/f'{gap}-{name}.png',im.cpu().numpy())
            row=[]
            score(row,im,m,parts,i)
            rec['scores'][name]=row[0]
        shots.append(rec)
    record=dict(views=shots,test=l['test'].tolist(),seed=9801,seconds=time.monotonic()-start,
                gpu=t.cuda.get_device_name(),torch=str(t.__version__),train_count=len(ids))
    (root/'result.json').write_text(json.dumps(record,indent=2,allow_nan=False)+'\n')
    print(i,[round(row['support'],3)for row in shots])
if __name__=='__main__':run(int(sys.argv[1]),Path(sys.argv[2]).resolve())
