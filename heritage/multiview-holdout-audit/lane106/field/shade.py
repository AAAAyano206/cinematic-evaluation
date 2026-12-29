"""Support ablation on refine.py. Build the coverage before sampling the appearance field."""
from pathlib import Path
def surface_support(a):
    import cv2 as cv,numpy as np
    # Soft edge around the supported body, including a narrow strip of contact and paint spill.
    support=(a>.04).astype('uint8')
    dist=cv.distanceTransform(1-support,cv.DIST_L2,5)
    f=((14-dist)/10).clip(0,1)
    return f*f*(3-2*f)
"""Six-camera neural atlas and one canonical face, jointly optimized on observed views."""
import torch as t, torch.nn as nn, torch.nn.functional as F
from pathlib import Path
import sys,runpy,time,json,numpy as np,hashlib
from PIL import Image
root=Path(__file__).resolve().parent
start=time.monotonic()
t.set_num_threads(1);t.backends.cudnn.allow_tf32=True
seed=int(sys.argv[1]);t.manual_seed(seed)
out=Path(sys.argv[2]);out.mkdir(exist_ok=True,parents=True)
cal=json.loads((root/'lane-camera.json').read_text())
geom=runpy.run_path(str(root/'audit-wheel.py'))
device='cuda'
def gpu(x):return t.as_tensor(x,device=device,dtype=t.float32)
class Atlas(nn.Module):
    def __init__(self,shapes):
        super().__init__()
        self.codes=nn.ParameterList([nn.Parameter(t.randn(1,6,h,w)*.02) for h,w in shapes])
        self.decode=nn.Sequential(nn.Linear(len(shapes)*6,32),nn.SiLU(),nn.Linear(32,3))
    def forward(self,uv):
        v=uv.view(1,1,-1,2)
        f=t.cat([F.grid_sample(p,v,mode='bilinear',align_corners=False)[0,:,0].T for p in self.codes],1)
        return self.decode(f).sigmoid()
import cv2 as cv
cv.setNumThreads(1)
records=[]
support=[]
for i in range(1,7):
    buf=np.load(root.parent/f'pack/lane-{i:02}.npz')
    obs=np.array(Image.open(root/f'lane/{i:02}.png').convert('RGB').resize((800,600),Image.Resampling.LANCZOS))
    a=buf['alpha'].astype('f')/255
    old=a.copy()
    # Estimate occupancy of the opaque panel, not the transparency of the glass.
    closed=cv.morphologyEx(a,cv.MORPH_CLOSE,cv.getStructuringElement(cv.MORPH_ELLIPSE,(13,13)))
    a=np.maximum(a,closed)
    for j,h in enumerate(cal[str(i)]['hubs']):
        M,g=geom['wheel_plane'](cal[str(i)],np.array(h),.239)
        if g['incidence_cos']<.3 or g['minor_diameter_px']<16:continue
        boundary=geom['project'](M,geom['RING']*1.09)
        cv.fillConvexPoly(a,np.rint(boundary).astype(np.int32),1.)
    # Estimate exposure mismatch at the receiver, never using vehicle samples.
    dist=cv.distanceTransform((a<=.04).astype('uint8'),cv.DIST_L2,5)
    ring=((dist>=8)&(dist<=19)).astype('f')
    den=cv.GaussianBlur(ring,(0,0),9)
    diff=(buf['rgb'].astype('f')-obs.astype('f'))*ring[:,:,None]
    numer=cv.GaussianBlur(diff,(0,0),9)
    shift=(numer/np.maximum(.035,den[:,:,None])).clip(-56,56)
    # Apply radiometric compensation to the training target only outside the core.
    blend=np.clip((dist-.15)/5,0,1)
    obs=np.clip(obs.astype('f')+shift*blend[:,:,None],0,255)
    a=surface_support(a)
    support.append(dict(view=i,extended=int(np.sum((old==0)&(a>0)))))
    y,x=np.nonzero(a>.001)
    jacobian=np.zeros((len(x),4))
    uv=np.stack([(x+.5)/800*2-1,((y+.5-300)/300+i-1)/3-1],-1)
    qu=np.full((len(y),2),5.)
    idx=np.full(len(y),-1)
    params=cal[str(i)]
    for j,h in enumerate(params['hubs']):
        M,g=geom['wheel_plane'](params,np.array(h),.239)
        if g['incidence_cos']<.3 or g['minor_diameter_px']<16:continue
        z=np.stack((x,y,np.ones_like(x)),1)@np.linalg.inv(M).T
        local=z[:,:2]/z[:,2:]
        use=np.linalg.norm(local,axis=1)<1.04
        qu[use]=local[use];idx[use]=j
        for k in range(2):
            z2=z+np.linalg.inv(M)[:,k]
            delta=z2[:,:2]/z2[:,2:]-local
            jacobian[use,2*k:2*k+2]=delta[use]
    records.append((buf['rgb'],y,x,np.column_stack((uv,qu,idx,obs[y,x]/255,a[y,x],np.full(len(x),i),jacobian))))
allp=gpu(np.vstack([r[3]for r in records]))
# Train the high resolution 2D appearance on every observed camera and a separate
# canonical coordinate function on the near-normal front face from camera 03.
canonical=allp[(allp[:,9]==3)&(allp[:,4]==0)]
assert len(canonical)>1000 and allp[:,1].max()<1 and allp[:,1].min()>-1
body=Atlas([(96,48),(384,168),(1152,512),(1800,800)]).cuda()
rim=Atlas([(12,12),(32,32),(56,56)]).cuda()
opt=t.optim.Adam([*body.parameters(),*rim.parameters()],lr=.014,fused=True)
losses=[]
for step in range(650):
    pts=allp[t.randint(len(allp),(12288,),device=device)]
    e=body(pts[:,:2])-pts[:,5:8]
    w=rim(canonical[:,2:4])-canonical[:,5:8]
    loss=(e.square()+.00001).sqrt().mean()+(w.square()+.00001).sqrt().mean()
    opt.zero_grad(set_to_none=True);loss.backward();opt.step()
    if step in (449,574):opt.param_groups[0]['lr']*=.25
    if step in (0,199,449,649):losses.append([step+1,loss.item()])
def u8(x):return (255*x.clamp(0,1)).round().byte().cpu().numpy()
rows=[]
with t.no_grad():
    for i,(base,y,x,d) in enumerate(records,1):
        pts=gpu(d)
        body_color=body(pts[:,:2])
        active=pts[:,4]>=0
        shared=body_color.clone()
        r=pts[active,2:4]
        if len(r):
            t0=((1.025-r.norm(dim=1))/.12).clamp(0,1)[:,None]
            # Keep a single shared field. Exposure derived per projected wheel.
            for j in pts[active,4].unique():
                m=pts[:,4]==j
                uv=pts[m,2:4]
                off=t.linspace(-.45,.45,5,device=device)
                xoff,yoff=t.meshgrid(off,off,indexing='ij')
                points=uv[:,None,:]+pts[m,10:12][:,None,:]*xoff.reshape(1,-1,1)+pts[m,12:14][:,None,:]*yoff.reshape(1,-1,1)
                radiance=rim(points.reshape(-1,2)).reshape(len(uv),-1,3).mean(1)
                gain=(body_color[m].mean()/radiance.mean()).clamp(.65,1.25)
                fade=((1.025-uv.norm(dim=1))/.12).clamp(0,1)[:,None]
                shared[m]=body_color[m].lerp(radiance*gain,fade)
        for key,color in [('independent',body_color),('shared',shared)]:
            result=base.copy()
            result[y,x]=u8((gpu(base[y,x])/255).lerp(color,pts[:,8:9]))
            file=out/f'{key}-{i:02}.png'
            Image.fromarray(result).save(file)
            rows.append(dict(file=file.name,sha256=hashlib.sha256(file.read_bytes()).hexdigest(),mae_to_observed=float(255*(color-pts[:,5:8]).abs().mean())))
log=dict(support=support,seed=seed,elapsed_s=time.monotonic()-start,torch=str(t.__version__),gpu=t.cuda.get_device_name(),reference_pixels=len(canonical),losses=losses,outputs=rows)
(out/'report.json').write_text(json.dumps(log,indent=2)+'\n')
print(seed,len(canonical),losses[-1],log['elapsed_s'])
