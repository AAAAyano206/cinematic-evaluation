"""Local inverse-depth surface fits without looking at the reference photo."""
from probe import *

def regularize(z,m,parts):
    # Fit a local plane to inverse depth with a 3-D distance guard.
    h,w=z.shape
    yy,xx=t.meshgrid(t.arange(h,device=z.device),t.arange(w,device=z.device),indexing='ij')
    yy=yy.float();xx=xx.float()
    label=parts.argmax(-1)
    good=m[...,0]>.10
    inv=1/z.clamp_min(.1)
    acc=z.clone()
    for stripe in t.where(good.flatten())[0].split(4096):
        y,x=stripe//w,stripe%w
        radius=gpu([6.,12.,10.,7.,6.,6.])[label[y,x]]
        off=t.arange(-6,7,device=z.device)/6
        dy,dx=t.meshgrid(off,off,indexing='ij')
        u=(x[:,None]+dx.flatten()*radius[:,None]).round().long().clamp(0,w-1)
        v=(y[:,None]+dy.flatten()*radius[:,None]).round().long().clamp(0,h-1)
        delta=z[v,u]-z[y,x,None]
        ok=(good[v,u] & (label[v,u]==label[y,x,None]) & (delta.abs()<.22))
        weights=ok.float()*m[v,u,0]**2*t.exp(-delta.square()/.032)
        D=t.stack([(u-x[:,None])/radius[:,None],(v-y[:,None])/radius[:,None],t.ones_like(delta)],-1)
        W=D.transpose(1,2)*weights[:,None]
        lhs=W@D+.001*t.eye(3,device=z.device)
        rhs=W@((inv[v,u]-inv[y,x,None])[...,None])
        diff=t.linalg.solve(lhs,rhs)[:,2,0]
        estimate=(inv[y,x]+diff).clamp_min(.05).reciprocal()
        acc[y,x]+=t.where(ok.sum(1)>45,(estimate-z[y,x]).clamp(-.085,.085),0)
    return acc

@t.no_grad()
def retry(fold,root):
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
    raw,m,z,parts=buffers(c,v,k,640,480,labels)
    dz=regularize(smooth_depth(z,m,parts),m,parts)
    y,x=t.where(m[...,0]>.1)
    shots=[]
    for gap in (0,12,25):
        pick=allowed(angle,gap,ids,l['test'])
        choose=pick[np.argsort(angle[pick])[:14]]
        src=ids[choose]
        os.chdir(ROOT)
        try:bundle=(src,source(CAR,l,c,src))
        finally:os.chdir(HOME)
        images={p:t.zeros_like(raw) for p in ('plane','broad')}
        support=t.zeros_like(z,dtype=t.bool)
        for a,b in zip(y.split(8192),x.split(8192)):
            feat,col,cost,valid,_=sample(bundle,v,k,(raw,m,dz,parts),(a,b))
            band=parts[a,b].argmax(-1)
            logits=-cost*gpu([6,12,16,16,10,13])[band,None]-feat[...,15].abs()*3
            support[a,b]=valid.any(1)
            for method,beta in [('plane',1.),('broad',.18)]:
                prob=(logits*beta).masked_fill(~valid,-1e6).softmax(-1)
                rgb=(col*prob[...,None]).sum(1)
                images[method][a,b]=t.where(support[a,b,None],rgb,.18)*m[a,b]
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
if __name__=='__main__':retry(int(sys.argv[1]),Path(sys.argv[2]).resolve())
