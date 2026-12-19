from inspect_faces import *
from points import land
import subprocess,sys
v=Path(os.environ['S'])/'scripts/video.py'
for i,r in enumerate(data):
 k=r['编号']
 path=b/'任务记录/视频'/k/'manman-video/进度.json'
 if not path.exists():subprocess.run(['python3',v,'EP03','begin','--id',k],check=True,stdout=subprocess.DEVNULL)
 d=Path(json.load(open(path))['目录'])
 pts=[]
 for role,p in marks(i):
  a,y,z,w,u,h,radius=land.pop(0)
  x0,y0=map(int,p[2]-[60,64])
  pts.append([role,a+x0,y+y0,z+x0,w+y0,u+x0,h+y0,radius])
 (d/'定位.json').write_text(json.dumps(pts,ensure_ascii=False))
print(len(land))
