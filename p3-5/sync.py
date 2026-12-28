"""Three simultaneous views plus a north-locked vehicle diagnostic, same 480 instants."""
from pathlib import Path
import sys,subprocess as sp,cv2 as c,numpy as np,math
c.setNumThreads(1)
src=Path(sys.argv[1]);out=Path(sys.argv[2])
vs=[c.VideoCapture(str(src/(n+'.mp4')),c.CAP_FFMPEG,[c.CAP_PROP_N_THREADS,2])for n in sys.argv[3:6]]
data=np.loadtxt(Path(__file__).resolve().parents[1]/'motion/6.csv',delimiter=',',skiprows=1)[::10]
data[:,1]+=.168*np.cos(data[:,3]);data[:,2]+=.168*np.sin(data[:,3])
cmd=['ffmpeg','-hide_banner','-loglevel','error','-f','rawvideo','-pix_fmt','bgr24','-s','1280x720','-framerate','120','-i','-','-c:v','libx264','-preset','veryfast','-crf','17','-pix_fmt','yuv420p','-threads','3','-movflags','faststart','-y',str(out)]
pipe=sp.Popen(cmd,stdin=sp.PIPE)
def label(a,x,y,text,color=(239,240,238),sz=.48):
 c.putText(a,text,(x,y),c.FONT_HERSHEY_SIMPLEX,sz,(8,12,16),3,c.LINE_AA);c.putText(a,text,(x,y),c.FONT_HERSHEY_SIMPLEX,sz,color,1,c.LINE_AA)
teal=(177,223,84);amber=(64,177,250);white=(226,226,222)
for i,(T,X,Y,h,v,w,r,s,*_) in enumerate(data[:-1]):
 imgs=[]
 for j,camera in enumerate(vs):
    ret,img=camera.read();assert ret
    tile=c.resize(img,(640,360),interpolation=3)
    label(tile,15,26,['01    FRONT','02    SIDE','03    REAR'][j]);imgs.append(tile)
 tile=np.full((360,640,3),[26,22,19],np.uint8)
 def uv(x,y):return np.int32(np.round(np.array([310-(x-X)*36,182+(y-Y)*36]))).T
 def vehicle(l,d):return uv(X+l*math.cos(h)-d*math.sin(h),Y+l*math.sin(h)+d*math.cos(h))
 def segment(u,v,col=white,k=1):c.line(tile,tuple(u),tuple(v),col,k,c.LINE_AA)
 for j in range(-6,7):
    u=uv(2*(X//2+j),Y)[0];segment((u,51),(u,294),(49,44,39))
    y=uv(X,2*(Y//2+j))[1]
    if 51<y<294:segment((0,y),(640,y),(49,44,39))
 for side in [-.86,.86]:
    path=data[max(i-90,0):i+1];a=path[:,3]
    trail=uv(path[:,1]-1.4*np.cos(a)-side*np.sin(a),path[:,2]-1.4*np.sin(a)+side*np.cos(a))
    c.polylines(tile,[trail],False,(86,127,142),2,c.LINE_AA)
 poly=np.array([vehicle(l,d)for l,d in [(2.29,-.7),(2.29,.7),(1.9,.9),(-2.23,.9),(-2.23,-.9),(1.9,-.9)]])
 c.fillConvexPoly(tile,poly,(73,66,58),c.LINE_AA);c.polylines(tile,[poly],True,white,1,c.LINE_AA)
 for l in [1.4,-1.4]:
    for side in [-.86,.86]:
        rot=h+(math.atan2(math.sin(s),math.cos(s)-side/2.8*math.sin(s)) if l>0 else 0.)
        ctr=vehicle(l,side);dist=np.int32([-14*math.cos(rot),14*math.sin(rot)])
        segment(ctr-dist,ctr+dist,white,7)
 c.arrowedLine(tile,vehicle(0,0),vehicle(4.96,0),teal,2,c.LINE_AA,tipLength=.06)
 b=math.atan2(w,v)
 c.arrowedLine(tile,vehicle(0,0),vehicle(5.67*math.cos(b),5.67*math.sin(b)),amber,2,c.LINE_AA,tipLength=.06)
 tile[:47]=[26,22,19];tile[296:]=[26,22,19]
 label(tile,16,29,'04    WORLD AXES    /    2 m',white);label(tile,409,29,f'F {i:03d}      {T:05.3f} s')
 label(tile,18,316,'HEADING',teal,.4);label(tile,121,316,'VELOCITY',amber,.4)
 label(tile,18,344,f'{math.hypot(v,w)*3.6:5.1f} km/h       STEER {math.degrees(s):+05.1f} deg       SLIP {math.degrees(b):+05.1f} deg',white,.51)
 frame=np.vstack([np.hstack(imgs[:2]),np.hstack([imgs[2],tile])])
 if i==204:c.imwrite(str(out.with_suffix('.jpg')),frame,[1,95])
 pipe.stdin.write(frame.tobytes())
pipe.stdin.close();assert pipe.wait()==0
